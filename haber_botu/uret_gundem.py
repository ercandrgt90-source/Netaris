"""Gundem akisi -- resmi kurum duyurulari, otomatik.

    RSS beslemeleri -> tekille -> konuya gore ayir -> site verisi

NE YAPAR
--------
TCMB, Fed, ECB, SEC ve EIA duyurularini toplar; yabanci olanlari Turkce'ye
cevirir, konuya gore siniflandirir, fotograf esler, tarihe gore sirlar ve
siteye yazar. Ozgun baslik her maddede saklanir.

DILE GORE AYRIM
---------------
TCMB beslemeleri zaten Turkce -- ceviri katmanina hic ugramazlar. Bu bir
eniyileme degil, dogruluk meselesi: Turkce bir basligi Ingilizce sanan bir
ceviri motoru metni bozar.

Kullanim:
    python uret_gundem.py
    python uret_gundem.py --yayinla
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
import pathlib
import sys

_KOK = pathlib.Path(__file__).parent
sys.path.insert(0, str(_KOK / "kaynak"))
sys.path.insert(0, str(_KOK / "analiz"))

sys.path.insert(0, str(_KOK))

import besleme
import bicim  # noqa: E402
import beyin  # noqa: E402
import ceviri  # noqa: E402
import foto  # noqa: E402
import gundem_yorum  # noqa: E402
import veri_basligi  # noqa: E402

HEDEF = _KOK.parent / "site" / "icerik" / "gundem.json"

#: Gundem penceresine girecek en fazla oge.
#:
#: 40 -> 120. Sebep olculdu: FinancialJuice tek cagrida 100 baslik
#: veriyor ve sadece bu besleme 40'lik pencereyi tek basina doldurabilir.
#: Pencere darken calistirmalar arasindaki gelismeler KALICI olarak
#: kayboluyordu -- bir sonraki calistirmada besleme zaten yeni basliklara
#: gecmis oluyor.
#:
#: Pencere buyudu diye ana sayfa uzamiyor: ana sayfa artik puanla
#: seciyor (bkz. onem.py) ve canli akis kendi sinirini kendi koyuyor.
#: Burasi yalnizca "elimizde ne var" -- neyin gorunecegi ayri karar.
SINIR = 120


def baslik_kur(baslik: str, dil: str, cevir) -> tuple[str, bool]:
    """Kaynak basligindan yayin basligi: (baslik, cevrildi).

    TEK YOL: ana dongu de telafi adimi da bunu cagiriyor. Iki ayri
    kurulum, veri basligini birinde yeniden kurup otekinde makine
    cevirisine verirdi (asagidaki yorum: bu kalibi bozuyordu).

    `cevir` metin -> metin; basarisizsa ORIJINALI dondurur
    (`ceviri.Cevirmen.cevir` sozlesmesi). Baslik SADELESTIRILMIS
    doner -- depoya yazilan bicim.
    """
    # VERI ACIKLAMASI BASLIGI CEVRILMEZ, YENIDEN KURULUR.
    #
    # Makine cevirisi bu kalibi bozuyordu -- olculdu:
    #   "Italian Industrial Production MoM Actual -1.0% (Forecast 0.3%)"
    #   -> "Italyan Sanayi Uretimi Gerceklesen Aylik % -1.0 (Tahmin %0.3"
    # Sayilar Ingilizce bicimde kaliyor, yuzde isareti yer
    # degistiriyor. Cozum sayilari CEVIRMEMEK: yalnizca gosterge
    # ADI ceviriye giriyor, rakamlar bizim bicimimizle yaziliyor.
    v = veri_basligi.coz(baslik)
    if v:
        ad, donem_eki = veri_basligi.ad_ayir(v.ad)
        ad_tr = ad if dil == "tr" else cevir(ad)
        tr = veri_basligi.turkce_baslik(v, ad_tr + donem_eki)
        cevrildi = dil != "tr"
    # TCMB zaten Turkce yayimliyor. Bu basligi ceviri motoruna vermek
    # iki sekilde zarar verir: motor onu Ingilizce sanip metni bozar
    # ("Kurul" -> "Board"), ve bosuna kota harcar.
    elif dil == "tr":
        tr, cevrildi = baslik, False
    else:
        tr = cevir(baslik)
        cevrildi = tr.strip() != baslik.strip()
    return bicim.baslik_sadelestir(tr), cevrildi


#: Korunan terim telafisinde kosu basina en cok bu kadar yeniden ceviri.
TERIM_SINIR = 20


def terim_telafi(b, cevirmen, dil_haritasi: dict[str, str],
                 gun: int | None = None, sinir: int = TERIM_SINIR) -> dict:
    """Depodaki ceviride KORUNAN TERIM kaybolmussa onarir ya da yeniden cevirir.

    OLCULDU (2026-12-22): "Israeli military: interceptor fired at decoy"
    -> "İsrail ordusu: Paravan hedefe atış yapıldı" YAYINDAYDI; "Trump
    Accounts" (program adi) 12 basligin 7'sinde "Trump'ın hesapları",
    "Trump'a bir hesap"; hazine bonosu "fatura", tahvil getirisi "verim".
    Kural `ceviri.KORUNAN_TERIMLER`de; burada DEPODAKI eski kayitlara
    uygulaniyor -- suzgec uretimde degil yayinda calismali.

    Uc yol, ucretsizden pahaliya:
      1. `ceviri.terim_onar` bilinen yanlis karsiligi duzeltiyorsa yaz
         (ag istegi yok; butun depo).
      2. Hala kusurluysa ve kayit yayinda ya da telafi penceresindeyse
         YENIDEN cevir (`cevir` kusurlu onbellegi atip yeniden istiyor).
      3. Yeni ceviri de kusurluysa basligi KAYNAK DILINE dondur: yanlis
         bir olay anlatan baslik, cevrilmemis basliktan kotudur ve
         `cevrilmemisleri_telafi` onu pencere boyunca yeniden dener.
    """
    gun = TELAFI_GUN if gun is None else gun
    esik = (datetime.now(timezone.utc) - timedelta(days=gun)).isoformat()
    say = {"onarilan": 0, "yeniden": 0, "kaynak_diline": 0}
    satirlar = b.execute(
        "SELECT adres, baslik_kaynak, baslik_tr, kurum, sayfa_veri,"
        " yayimlandi, ilk_gorulme FROM haber"
        " WHERE baslik_tr IS NOT NULL AND baslik_tr != baslik_kaynak"
    ).fetchall()
    ag = 0

    def _yaz(adres, kayitli, yeni, yuk, cevrildi):
        b.execute("UPDATE haber SET baslik_tr=? WHERE adres=?", (yeni, adres))
        if yuk:
            try:
                j = json.loads(yuk)
            except ValueError:
                j = None
            if isinstance(j, dict) and j.get("baslik") == kayitli:
                j["baslik"], j["cevrildi"] = yeni, cevrildi
                b.execute("UPDATE haber SET sayfa_veri=? WHERE adres=?",
                          (json.dumps(j, ensure_ascii=False), adres))

    for adres, kaynak, kayitli, kurum, yuk, yayinda, ilk in satirlar:
        if not kaynak or dil_haritasi.get(kurum, "tr") == "tr":
            continue
        if not any(k.search(kaynak) for _a, k, _t, _o in
                   ceviri.KORUNAN_TERIMLER):
            continue
        onarilmis = bicim.baslik_sadelestir(ceviri.terim_onar(kaynak, kayitli))
        if not ceviri.terim_kusuru(kaynak, onarilmis):
            if onarilmis != kayitli:
                _yaz(adres, kayitli, onarilmis, yuk, True)
                say["onarilan"] += 1
            continue
        # PROGRAM HABERI YAYINA DONECEK: `insa` onu arsiv sinirindan
        # bagimsiz yayimliyor (`gundem_yorum.PROGRAM_DEPO_DESENI`). Kapi
        # yalnizca "yayinda ya da pencerede" olsaydi kusurlu basligi
        # kaynak diline dondurur, sayfa Ingilizce baslikla geri gelirdi.
        _program = any(d.strip("%") in kaynak.lower()
                       for d in gundem_yorum.PROGRAM_DEPO_DESENI)
        if not (yayinda or _program or (ilk or "") >= esik) \
                or ag >= sinir or cevirmen.basarisiz:
            continue
        ag += 1
        yeni, cevrildi = baslik_kur(kaynak, "en", cevirmen.cevir)
        if cevrildi and not ceviri.terim_kusuru(kaynak, yeni):
            _yaz(adres, kayitli, yeni, yuk, True)
            say["yeniden"] += 1
            print(f"  terim telafisi: {kayitli[:60]} -> {yeni[:60]}")
        else:
            basarisiz_hali, _ = baslik_kur(kaynak, "en", lambda m: m)
            _yaz(adres, kayitli, basarisiz_hali, yuk, False)
            say["kaynak_diline"] += 1
            print(f"  terim telafisi: çeviri güvenilmez, kaynak dilinde"
                  f" bırakıldı: {kaynak[:70]}")
    if any(say.values()):
        print("  terim telafisi: " + ", ".join(f"{k} {v}" for k, v in
                                              say.items()))
    return say


#: Telafi penceresi. Akis kaynagi (FinancialJuice) saatte onlarca baslik
#: uretiyor ve RSS penceresi kisa: ceviri bir kosuda dusen baslik
#: sonraki kosuda cogu zaman ARTIK YOK. Uc gun, yayimlanan akisin
#: okundugu sureyi kapsiyor.
TELAFI_GUN = 3
#: Kosu basina en cok bu kadar AG istegi. Onbellekte olan deneme ag
#: istemiyor ve sayilmiyor.
TELAFI_SINIR = 60


def cevrilmemisleri_telafi(b, cevirmen, dil_haritasi: dict[str, str],
                           gun: int = TELAFI_GUN,
                           sinir: int = TELAFI_SINIR) -> int:
    """Depoda kaynak dilinde KALMIS basliklari yeniden cevirir.

    OLCULDU (2026-12-18): son 40 kosunun 6'sinda ceviri servisine hic
    ulasilamadi ("0 ceviri", 95 baslik). Basliklar Ingilizce depolandi
    ve hicbir adim onlara geri donmedi -- depoda dort gunde 122
    FinancialJuice basligi Ingilizce duruyordu, mobil akisin ilk sayfasi
    tamamen Ingilizceydi. Depo yazimi ayni basligi tekrar gorurse
    guncelliyor, ama akis basligi bir sonraki kosuda RSS'ten cikmis
    oluyor.

    OLCUT METIN DEGIL, KURULUM: "basarisiz ceviriyle ne yazilirdi"
    hesaplanip depodakiyle karsilastiriliyor (kimlik cevirici). Turkce
    harf aramak Turkce harfsiz basliklari (BloombergHT, Ekonomist)
    yanlis yakalardi; `baslik_tr == baslik_kaynak` ise sadelestirmenin
    degistirdigi basliklari kacirirdi.

    ILK BASARISIZLIKTA DURUR: servis dusukse her istek 25 sn zaman
    asimi bekler; 60 deneme kosuyu 25 dakika uzatirdi. Ana dongude
    basarisizlik olduysa hic baslamiyor.
    """
    if cevirmen.basarisiz:
        print("  telafi: bu kosuda ceviri zaten basarisiz -- atlandi")
        return 0
    esik = (datetime.now(timezone.utc) - timedelta(days=gun)).isoformat()
    # PROGRAM HABERI PENCEREDEN BAGIMSIZ: `insa` onu arsiv sinirindan
    # bagimsiz yayimliyor; `terim_telafi` guvenilmez ceviriyi kaynak
    # diline dondurunce burasi tek geri donus yolu. Olculdu (2026-12-22):
    # Bessent/Anthropic basligi Ingilizce yayinda kaldi, ilk_gorulme
    # 2026-11-20 oldugu icin uc gunluk pencere onu hic gormuyordu.
    _pd = tuple(gundem_yorum.PROGRAM_DEPO_DESENI)
    satirlar = b.execute(
        "SELECT adres, baslik_kaynak, baslik_tr, kurum, sayfa_veri"
        " FROM haber WHERE ilk_gorulme >= ?"
        + "".join(" OR lower(baslik_kaynak) LIKE ?" for _ in _pd)
        + " ORDER BY ilk_gorulme DESC",
        (esik, *_pd)).fetchall()
    duzelen = ag = 0
    for adres, kaynak, kayitli, kurum, yuk in satirlar:
        # Bilinmeyen kurum DOKUNULMAZ: dili bilinmeyen bir basligi
        # ceviriye vermek Turkceyi bozabilir (yukaridaki TCMB yorumu).
        if not kaynak or dil_haritasi.get(kurum, "tr") == "tr":
            continue
        basarisiz_hali, _ = baslik_kur(kaynak, "en", lambda m: m)
        if kayitli != basarisiz_hali:
            continue
        if ag >= sinir:
            break
        once = cevirmen.basarisiz
        once_yeni = cevirmen.yeni_ceviri
        yeni, cevrildi = baslik_kur(kaynak, "en", cevirmen.cevir)
        if cevirmen.yeni_ceviri != once_yeni or cevirmen.basarisiz != once:
            ag += 1
        if cevirmen.basarisiz != once:
            print("  telafi: servis yine basarisiz -- durdu")
            break
        if not cevrildi or yeni == kayitli:
            continue
        b.execute("UPDATE haber SET baslik_tr=? WHERE adres=?", (yeni, adres))
        # Sayfasi olan haberin YUKUNDEKI baslik da ayni hatayi tasiyor.
        if yuk:
            try:
                j = json.loads(yuk)
            except ValueError:
                j = None
            if isinstance(j, dict) and j.get("baslik") == kayitli:
                j["baslik"], j["cevrildi"] = yeni, True
                b.execute("UPDATE haber SET sayfa_veri=? WHERE adres=?",
                          (json.dumps(j, ensure_ascii=False), adres))
        duzelen += 1
    if duzelen or ag:
        print(f"  telafi: {duzelen} kaynak dilinde kalmis baslik cevrildi"
              f" ({ag} ag istegi)")
    return duzelen


def dil_haritasi() -> dict[str, str]:
    """Kurum -> dil, besleme tablosundan (elle kopya yok)."""
    return {t[1]: t[5] for t in besleme.BESLEMELER}


def main() -> int:
    a = argparse.ArgumentParser(description="Resmi duyuru akisi")
    a.add_argument("--yayinla", action="store_true",
                   help="site icerigine yaz (yoksa yalnizca ekrana basar)")
    a.add_argument("--sinir", type=int, default=SINIR)
    args = a.parse_args()

    print("=" * 70)
    print("GUNDEM AKISI -- resmi kurum duyurulari")
    print("=" * 70)

    haberler = besleme.cek()
    if not haberler:
        print("Hicbir besleme okunamadi.")
        return 1

    # OKUNAMAYAN BESLEME EKRANA YAZILIR.
    #
    # Hata sessizdi ve olculdu: FinancialJuice bir calistirmada hic
    # gelmedi, gundemde o kaynaktan tek haber yoktu ve hicbir uyari
    # basilmadi. Bir kaynagin COKMESI ile o kaynakta HABER OLMAMASI
    # ayni sey degil; ikisi ayirt edilemedigi surece "haber az geliyor"
    # sikayetinin sebebi bulunamaz.
    if besleme.OKUNAMAYAN:
        print(f"\n  UYARI: {len(besleme.OKUNAMAYAN)} besleme okunamadi")
        for _kod, _hata in besleme.OKUNAMAYAN:
            print(f"    {_kod:<16} {_hata}")

    # Kurum ve konu dagilimi
    kurumlar: dict[str, int] = {}
    konular: dict[str, int] = {}
    for h in haberler:
        kurumlar[h.kurum] = kurumlar.get(h.kurum, 0) + 1
        konular[h.konu] = konular.get(h.konu, 0) + 1

    print(f"\n{len(haberler)} duyuru, {len(kurumlar)} kurum\n")
    for kurum, n in sorted(kurumlar.items(), key=lambda x: -x[1]):
        print(f"  {n:>3}  {kurum}")
    print()
    for konu, n in sorted(konular.items(), key=lambda x: -x[1]):
        print(f"  {n:>3}  {konu}")

    tarihsiz = sum(1 for h in haberler if not h.tarih)
    if tarihsiz:
        print(f"\n  {tarihsiz} duyurunun tarihi cozulemedi -- bugun YAZILMADI,"
              f"\n  tarihsiz olarak isaretlendi")

    print("\nEN YENI 8")
    for h in haberler[:8]:
        print(f"  [{h.konu:<18}] {h.tarih or '     ?    '}  {h.baslik[:78]}")

    if not args.yayinla:
        print("\nDURUM: yalnizca ekrana basildi (--yayinla ile siteye yazilir)")
        return 0

    # --- Resmi kaynaklara ayrilmis kontenjan ---
    #
    # Ticari akis gunde 100+ baslik uretiyor, TCMB gunde iki uc duyuru.
    # Saf tarih siralamasinda resmi kaynak PENCERENIN TAMAMEN DISINDA
    # kaliyor: olculdu, 40 ogenin 40'i ticariydi, TCMB ve Fed hic yoktu.
    #
    # Sitenin omurgasi resmi veri; ticari akis onun uzerine geliyor. Bu
    # yuzden resmi kaynaklara sabit kontenjan ayriliyor, kalani ticari
    # dolduruyor. Ikisi de kendi icinde tarihe gore sirali.
    # --- AKIS BESLEMESININ KENDI KONTENJANI ---
    #
    # Ucuncu bir kova gerekti. Once iki kova vardi (resmi / ticari) ve
    # FinancialJuice, yirmi dort kaynagin paylastigi ticari kovada
    # yarisiyordu. Olculdu: besleme 73 baslik verdigi HALDE gundeme
    # giren FinancialJuice haberi sayisi SIFIRDI -- kova, besleme
    # sirasinda onunde duran kaynaklarla dolmustu.
    #
    # Canli akis sayfanin bir katmani ve o katmanin tek kaynagi bu
    # besleme; kontenjansiz birakmak, katmani bos birakmak demek.
    akis = [h for h in haberler if h.kaynak_kodu in besleme.AKIS_BESLEMELERI]
    resmi = [h for h in haberler if not h.ticari]
    ticari = [h for h in haberler
              if h.ticari and h.kaynak_kodu not in besleme.AKIS_BESLEMELERI]

    resmi_kota = min(len(resmi), max(1, args.sinir // 4))
    akis_kota = min(len(akis), max(1, args.sinir // 2))
    kalan = args.sinir - resmi_kota - akis_kota
    secili = resmi[:resmi_kota] + akis[:akis_kota] + ticari[:max(0, kalan)]
    secili.sort(key=lambda h: h.tarih or "0000-00-00", reverse=True)
    haberler = secili
    print(f"\n  secim: {resmi_kota} resmi + {akis_kota} akis + "
          f"{len(secili) - resmi_kota - akis_kota} ticari")

    # --- Fotograf havuzu ---
    print("\nFOTOGRAF HAVUZU")
    # VARLIK HAVUZLARI DA DOLDURULUYOR.
    #
    # Haber sayfasi fotografi varliga gore seciyor (bkz. insa.py); havuz
    # bos kalirsa secim her zaman konu havuzuna duser ve varlik bazli
    # secim hic devreye girmez.
    foto_kayit = foto.hazirla([h.konu for h in haberler]
                              + list(foto.VARLIK_ARAMA))

    # --- Ceviri ve baglam ---
    print("\nCEVIRI VE BAGLAM")
    cevirmen = ceviri.Cevirmen()

    # Sozluge yeni terim eklendiginde onbellekteki eski ceviriler
    # kendiliginden duzelmez -- onbellekten geldikleri icin duzeltme
    # katmani hic calismaz. Her calistirmada bastan geciriliyor; kota
    # harcamaz cunku yeniden ceviri yapilmiyor.
    tazelenen = ceviri.onbellek_tazele(cevirmen.onbellek)
    if tazelenen:
        print(f"  {tazelenen} eski ceviri sozluge gore duzeltildi")

    kayitlar = []
    yorumlanan = 0

    for h in haberler:
        # VERI ACIKLAMASI BASLIGI CEVRILMEZ, YENIDEN KURULUR.
        #
        # Makine cevirisi bu kalibi bozuyordu -- olculdu:
        #   "Italian Industrial Production MoM Actual -1.0% (Forecast 0.3%)"
        #   -> "Italyan Sanayi Uretimi Gerceklesen Aylik % -1.0 (Tahmin %0.3"
        # Sayilar Ingilizce bicimde kaliyor, yuzde isareti yer
        # degistiriyor. Cozum sayilari CEVIRMEMEK: yalnizca gosterge
        # ADI ceviriye giriyor, rakamlar bizim bicimimizle yaziliyor.
        v = veri_basligi.coz(h.baslik)
        tr, cevrildi = baslik_kur(h.baslik, h.dil, cevirmen.cevir)
        # Baslik ORIJINALIYLE siniflandirilir, cevirisiyle degil: makine
        # cevirisi "policy rate"i "politika orani" yapabilir ve isaret
        # eslesmez. Kurum bilgisi yerli/yabanci baglam ayrimi icin.
        baglam = gundem_yorum.siniflandir(h.baslik, h.konu, h.kurum, h.ticari)
        if baglam.yorumlanir:
            yorumlanan += 1

        # Fotograf: konudan, haberin adresine gore belirlenimci secim.
        # Ayni haber her zaman ayni fotografi alir.
        f = foto_kayit.sec(h.konu, h.adres)

        # VERI ACIKLAMASI KALIBI -- "Actual X (Forecast Y, Previous Z)".
        #
        # Bu kalipta gelen baslik BEKLENTIYI de tasiyor. Ucretsiz
        # konsensus verisi bulunamadigi icin veri haberlerinde "beklenti
        # neydi" sorusu cevapsiz kaliyordu; kaynak basligin kendisinde
        # veriyor. Cozulen basliklarda ozet, kaynagin metni yerine
        # OLCUMDEN kuruluyor:
        #
        #   "Beklenti %1,00; beklentinin altinda (0,30 puan).
        #    Onceki donem %1,60; geriledi (0,90 puan)."
        # KIRPMA CUMLE SINIRINDA.
        #
        # `h.ozet[:320]` kelimeyi ortadan kesiyordu ve sayfada "Ne
        # oldu?" satiri soyle bitiyordu: "...ve 2 milyon TL'nin 32 gü".
        # Okur bunu hakli olarak bir sayfa hatasi sayiyor.
        #
        # Ayni hata `besleme.cek` icinde de vardi (400 karakter) ve
        # orada da duzeltildi -- iki ayri yerde ayni sert kirpma.
        ozet_metni = (veri_basligi.ozet(v) if v
                      else besleme._ozet_kirp(h.ozet, 320))

        kayitlar.append({
            # BAGIRAN BASLIK SADELESTIRILIYOR.
            #
            # Kaynaklarin bir kismi tiklama icin yazilmis baslik veriyor:
            # "BENZINE NE KADAR, KAC TL ZAM GELECEK?", "...aciklama!".
            # Olculdu: 313 basligin 17'sinde unlem var. Bu bir arastirma
            # platformu; baslik bagirmaz.
            #
            # Kaynagin kendi basligi `baslik_kaynak`ta duruyor ve sayfada
            # kunyeyle birlikte gosteriliyor -- ne dedigi gizlenmiyor.
            "baslik": tr,
            "baslik_kaynak": h.baslik,
            # Kaynagin KENDI ozeti. Bunu toplayip sayfaya hic tasimiyorduk:
            # her haber sayfasinda o habere dair TEK ozgul icerik buydu ve
            # cope gidiyordu. Kisa alinti + kunye + baglanti, RSS'in
            # zaten davet ettigi kullanim; tam metin alinmiyor.
            "ozet": ozet_metni,
            "cevrildi": cevrildi,
            "dil": h.dil,
            # Sayfada kunye basilacak mi -- ticari kaynakta ZORUNLU
            "ticari": h.ticari,
            # Ana sayfadaki Türkiye / Dünya sekmesi
            "bolge": besleme.bolge_bul(h.baslik, h.dil),
            "adres": h.adres,
            "kurum": h.kurum,
            "kurum_tam": h.kurum_tam,
            "konu": h.konu,
            "tarih": h.tarih,
            "tarih_gorunur": h.tarih_gorunur,
            "yorumlanir": baglam.yorumlanir,
            "neden_onemli": baglam.neden_onemli,
            "kanallar": list(baglam.kanallar),
            "kanal_basligi": baglam.kanal_basligi,
            "foto": f.dosya if f else "",
            # CC BY atfi zorunlu kilar -- gorselin altinda basilir
            "foto_atif": f.kisa_atif if f else "",
        })

    cevirmen.kaydet()
    print(f"  {cevirmen.ozet()}")
    print(f"  {yorumlanan} haber yoruma acik, "
          f"{len(kayitlar) - yorumlanan} rutin (yalnizca cevrildi)")

    # Turkce kaynaklari "cevrilemedi" diye saymak yanlis alarm olurdu --
    # onlar cevrilmesi GEREKMEYEN basliklar.
    ozgun_turkce = sum(1 for k in kayitlar if k["dil"] == "tr")
    cevrilemeyen = sum(1 for k in kayitlar
                       if k["dil"] != "tr" and not k["cevrildi"])
    print(f"  {ozgun_turkce} baslik zaten Turkce -- ceviriye girmedi")
    if cevrilemeyen:
        print(f"  {cevrilemeyen} baslik CEVRILEMEDI -- kaynak dilinde birakildi")

    veri = {
        "guncelleme": besleme.bugun(),
        "kaynaklar": sorted(kurumlar),
        "ceviri_notu": (
            "Başlıklar makine çevirisiyle Türkçeleştirilmiştir. "
            "Özgün başlık ve kaynak bağlantısı her maddede yer alır."
        ),
        "yorumlanan": yorumlanan,
        "haberler": kayitlar,
        "sinir_notu": gundem_yorum.SINIR_NOTU,
    }
    HEDEF.parent.mkdir(parents=True, exist_ok=True)
    HEDEF.write_text(json.dumps(veri, ensure_ascii=False, indent=2),
                     encoding="utf-8")
    print(f"\nsite verisi: {HEDEF.relative_to(_KOK.parent)}")
    print(f"{len(veri['haberler'])} duyuru yazildi")

    # Depoya yaz -- JSON dosyasi her calistirmada uzerine yaziliyor,
    # depo ise birikiyor. Bir duyuruyu ilk ne zaman gordugumuz orada kalir.
    # Depoya "yayimlandi" bilgisini yazmak icin: yorumlanan her habere
    # sayfa uretilir, bu kural burada biliniyor. Gercek adres insa aninda
    # olusuyor; burada yalnizca yayimlanacagini isaretliyoruz.
    for k in kayitlar:
        if k["yorumlanir"]:
            k["yol"] = "/haber/"

    with beyin.baglan() as b:
        with beyin.calisma_kaydi(b, "gundem") as ozet:
            yeni, tekrar = beyin.haber_yaz(b, kayitlar)
            telafi = cevrilmemisleri_telafi(b, cevirmen, dil_haritasi())
            terim_telafi(b, cevirmen, dil_haritasi())
            cevirmen.kaydet()
            n_ceviri = beyin.ceviri_yaz(b, cevirmen.onbellek, "MyMemory")
            ozet.update({"yeni": yeni, "tekrar": tekrar, "telafi": telafi,
                         "yorumlanan": yorumlanan, "ceviri": n_ceviri})
    print(f"depo: {yeni} yeni haber, {tekrar} daha once gorulmus, "
          f"{n_ceviri} ceviri")
    return 0


if __name__ == "__main__":
    sys.exit(main())
