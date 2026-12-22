"""Bilanco icin AI yorumu -- olculmus kalemlerden cikarim.

    Donem + sektor medyani  ->  girdi metni  ->  yorumcu  ->  dogrulama

TEMEL KURAL, HABER TARAFIYLA AYNI
---------------------------------
MODEL RAKAM BULMAZ, VERILEN RAKAMI CUMLEYE CEVIRIR.

Butun sayilar `oranlar.py` ve `sektor_ozet.py` tarafindan
deterministik hesaplaniyor; modelin isi onlari baglama oturtmak.
Bu ayrim uydurmayi KAPATIYOR -- modelin arayacagi bir sey yok. Ayni
`ai/yorumcu.sayi_denetimi` ciktidaki her sayinin girdide de gectigini
dogruluyor; gecmiyorsa metin TAMAMEN atiliyor.

SEKTOR MEDYANI GIRDIYE GIRIYOR ama YARGI OLARAK DEGIL.
Medyan bir OLCUM; "sektorun uzerinde" bir SIRALAMA. Hangi oranin
yuksek olmasinin iyi oldugu is modeline gore degisir, o yuzden
yonerge modele "daha iyi / guclu / cazip" dedirtmiyor.

NEDEN AYRI YONERGE
------------------
Haber yonergesi "en onemli tek OLCUMU sec" diyor; bilancoda on bes
kalem var ve hepsi olculmus. Burada istenen sey farkli: KALEMLER
ARASINDAKI ILISKIYI kurmak -- kar artarken nakit akisi dusuyorsa
onu soylemek.
"""

from __future__ import annotations

import pathlib
import re
import sys

_KOK = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(_KOK), str(_KOK / "kaynak"), str(_KOK / "analiz"),
                str(_KOK / "ai")]

import bicim           # noqa: E402
import sektor_ozet     # noqa: E402

SISTEM = """Sen bir finans veri editörüsün. Sana bir şirketin ÖLÇÜLMÜŞ
bilanço kalemleri ve sektörünün medyanları veriliyor.

GÖREV: Rakamları TEKRARLAMA. Okur onları tabloda zaten gördü. Sen
kalemler ARASINDAKİ İLİŞKİYİ kur: hangi kalem hangisiyle birlikte
hareket ediyor, biri artarken diğeri neden düşüyor.

KURALLAR — hepsi zorunlu:
- YALNIZCA sana verilen sayıları kullan. Yeni sayı, oran ya da tarih
  EKLEME.
- HESAP YAPMA. Değişim yüzdeleri sana HAZIR veriliyor ("reel değişim
  %34,6" gibi). Kendin bölme, çıkarma ya da yuvarlama yapma: senin
  hesabın bizimkinden 0,1 puan şaşarsa metnin TAMAMEN atılır.
- Sayıyı VERİLDİĞİ ANLAMDA ve VERİLDİĞİ BİRİMLE kullan. Her satırda
  birim yazılı:
    * "(yüzde)" yazan oranlar (brüt kâr marjı, net kâr marjı, özkaynak
      kârlılığı) yüzde işaretiyle yazılır: %23,8.
    * "(kat)" yazan oranlar (cari oran, net borç / özkaynak) YÜZDE
      DEĞİLDİR; yüzde işareti KOYMA: "cari oran 1,24'ten 2,32'ye".
    * TL tutarlarının önüne yüzde işareti KOYMA: "0,54 milyar TL".
- Oranı TAM ADIYLA an. "Net kâr marjı"nı "net kâr" diye yazma: net kâr
  bir TL tutarıdır, marj bir yüzdedir. "Net borç / özkaynak"ı
  "borç/özkaynak" diye kısaltma: hesap NET borçtur ve eksi olabilir.
- Eksi değeri eksi işaretiyle yaz (-%1,9; -0,35). İşareti düşürme.
- DEĞERLENDİRME YAPMA. "İyi", "güçlü", "zayıf", "cazip", "riskli",
  "başarılı" gibi sözcükler YASAK. Sektör medyanına göre konum bir
  SIRALAMADIR, yargı değil — hangi oranın yüksek olmasının iyi olduğu
  iş modeline göre değişir.
- Tahmin, öngörü, yatırım tavsiyesi YASAK.
- Hedef fiyat, olasılık, "alım fırsatı" YASAK.
- Süren eğilim iddiası YASAK. Elinde iki dönem var; "artıyor" değil
  "arttı" yaz.
- Bir ORANIN (marj, özkaynak kârlılığı, cari oran, borç/özkaynak)
  yükseldiğini ya da gerilediğini YALNIZCA "önceki dönem" değeri
  verilmişse yaz ve o iki değeri karşılaştırarak yaz. Önceki değeri
  verilmeyen oranın yönünü YAZMA; yalnızca bugünkü değerini ve sektör
  medyanına göre konumunu söyle.
- "karşılaştırılamaz" yazan kalemin değişimine YÜZDE ya da YÖN
  yazma; o kalemi değişim üzerinden anlatma.
- Bir kalemin artışını başka bir kâr kalemindeki DÜŞÜŞÜN sebebi
  (ya da tersi) olarak yazma; aynı cümlede iki kâr kalemi zıt yönde
  hareket ediyorsa nedensellik kurma.
- EN FAZLA 3 CÜMLE. Madde işareti yok, tek paragraf.
- Türkçe yaz. Yüzde işareti sayıdan ÖNCE gelir: %19,3. Ondalık ayracı
  virgüldür."""


def _sayi(d, basamak=2, birim=""):
    return f"{bicim.sayi(d, basamak)}{birim}" if d is not None else None


def _yuzde(d, basamak=1) -> str:
    """Turkce yuzde: isaret YUZDE ISARETINDEN ONCE.

    Ilk yazimda "%-0,7" cikiyordu; dogrusu "-%0,7". Sitenin kendi
    bicim kurali yuzde isaretini sayidan ONCE koyuyor ve eksi de
    sayinin degil IFADENIN onune geliyor. Modelin girdisinde bozuk
    bicim gormesi, ciktida da bozuk bicim uretmesi demek.
    """
    m = bicim.sayi(abs(d), basamak)
    return f"-%{m}" if d < 0 else f"%{m}"


def girdi_kur(kod: str, unvan: str, sektor_tr: str, donem_etiketi: str,
              simdi, once=None, oranlar_kendi=None,
              medyanlar=None, sirket_sayisi=0,
              degisimler=None, oranlar_once=None,
              karsilastirilamaz=frozenset()) -> str:
    """Modele gidecek metin -- SAYFADA NE VARSA O.

    Girdi sayfanin kendisinden turetiliyor. Ikisi ayri kaynaktan
    gelseydi metin sayfada OLMAYAN bir seyi anlatabilirdi ve okur
    dogrulayamazdi.
    """
    p = [f"Şirket: {unvan} ({kod})",
         f"Sektör: {sektor_tr or 'bilinmiyor'}",
         f"Dönem: {donem_etiketi}"]

    ALAN = (("hasilat", "Hasılat"), ("brut_kar", "Brüt kâr"),
            ("faaliyet_kari", "Faaliyet kârı"), ("favok", "FAVÖK"),
            ("net_kar", "Net kâr"), ("ozkaynak", "Özkaynak"),
            ("aktif_toplami", "Aktif toplamı"),
            ("net_borc", "Net borç"),
            ("faaliyet_nakit_akisi", "Faaliyet nakit akışı"),
            ("yatirim_harcamasi", "Yatırım harcaması"))
    for ad, etiket in ALAN:
        d = getattr(simdi, ad, None)
        if d is None:
            continue
        # KARSILASTIRILAMAZ KALEM (2026-12-20). Taban ya da bugunku
        # deger sifira cok yakin, ya da degisim %1000'i asiyor. Model
        # "0,00 milyar" gorunce "faaliyet karinin sifira yukselmesi",
        # %7018 gorunce "faaliyet karinin %7018 artmasi" yaziyordu
        # (OSTIM, VBTYZ 2026 3. ceyrek). Seviye de degisim de verilmiyor;
        # yalnizca neden anlatilamayacagi.
        if ad in karsilastirilamaz:
            p.append(f"{etiket}: önceki dönemle karşılaştırılamaz "
                     "(değer ya da taban sıfıra çok yakın)")
            continue
        satir = f"{etiket}: {_sayi(d / 1e9)} milyar TL"
        # DEGISIM YUZDESI DE VERILIYOR -- model kendisi HESAPLAMASIN.
        #
        # Buradaki yorum yillardir "degisim de veriliyor" diyordu ama
        # AKIS yalnizca ONCEKI SEVIYEYI veriyordu. Model, degisimi
        # anlatmasi istendigi icin yuzdeyi KENDI hesapliyordu ve
        # `sayi_denetimi` onu hakli olarak reddediyordu: girdide
        # olmayan bir sayi.
        #
        # OLCULDU (kosu #55, 2026-10-29): 78 atlamanin ~45'i
        # "girdide olmayan sayi" idi -- kotadan DAHA buyuk bir engel.
        # Reddedilen sayilar deterministik degisimlerin ta kendisiydi:
        #
        #     EREGL  reddedilen 32.7  -> FAVOK degisimi  %32,7
        #            reddedilen  240  -> net kar          %239,4
        #     AKCNS  reddedilen 28.1  -> ozkaynak         %28,2
        #            reddedilen 52.1  -> net borc         %52,4
        #
        # Model yalnizca kendi yuvarlamasiyla yeniden hesapliyordu.
        #
        # HESAP BURADA YAPILMIYOR, DISARIDAN GELIYOR. `_degisim`
        # `oranlar._yuzde_degisim`e EK olarak sifira cok yakin tabani
        # da eliyor; ayni hesabi burada tekrar yazmak o korumayi
        # kaybetmek olurdu. Sayfadaki tablo ile bu girdi boylece AYNI
        # hesaptan besleniyor -- ayrismalari yapisal olarak imkansiz.
        eski = getattr(once, ad, None) if once else None
        if eski:
            satir += f" (önceki dönem {_sayi(eski / 1e9)} milyar TL"
            y = (degisimler or {}).get(ad)
            if y is not None:
                satir += f", reel değişim {_yuzde(y)}"
            satir += ")"
        p.append(satir)

    for anahtar, ad in sektor_ozet.ORANLAR:
        d = (oranlar_kendi or {}).get(anahtar)
        if d is None:
            continue
        katsayi = anahtar in KATSAYI_ORANLARI
        bicimle = (lambda x: bicim.sayi(x, 2)) if katsayi else _yuzde
        # BIRIM GIRDIDE YAZILI (2026-12-22). Yazilmadigi icin model kat
        # oranlarini yuzdeyle yaziyordu -- yayindaki 831 ozetin 393'u
        # ("cari oran %1,24'den %2,32'ye", VBTYZ).
        satir = f"{ad} ({'kat' if katsayi else 'yüzde'}): {bicimle(d)}"
        # ONCEKI DONEMIN ORANI DA VERILIYOR. Verilmedigi icin model
        # oranlarin YONUNU uyduruyordu -- olculdu (2026-12-18, VBTYZ):
        # "net kâr marjı -%1,9'dan -%1,9'a geriledi" (gercek: -%23,2'den
        # yukseldi), "borç/özkaynak 0,44'e yükseldi" (gercek: 0,62'den
        # dustu). Sayi denetimi bunlari GECIRIYORDU: her sayi girdideydi.
        # Yon artik `oran_yonu_kusuru` ile veriye karsi denetleniyor.
        o = (oranlar_once or {}).get(anahtar)
        if o is not None:
            satir += f" (önceki dönem {bicimle(o)})"
        m = (medyanlar or {}).get(anahtar)
        if m is not None:
            # MEDYAN OLCUM OLARAK veriliyor, yargi olarak degil.
            satir += (f" (sektör medyanı {bicimle(m)},"
                      f" {sirket_sayisi} şirket)")
        p.append(satir)

    return "\n".join(p)


#: Oran adlari METINDE nasil geciyor. Ek ("marjının", "kârlılığı")
#: ve sapkali/sapkasiz "kâr" yaziminin ikisi de.
ORAN_ADI = {
    "brut_marj": r"brüt\s+k[âa]r\s+marj",
    "net_marj": r"net\s+k[âa]r\s+marj",
    "roe": r"özkaynak\s+k[âa]rlılı",
    "cari_oran": r"cari\s+oran",
    "borc_ozkaynak": r"borç\s*/\s*özkaynak",
}
_SAYI_DESEN = r"[-−]?%?\s?[-−]?\d[\d.,]*"
#: "X'in %V'ye gerilemesi", "V seviyesine yükseltti": hedef deger +
#: yonelme eki + fiil. Arada cumle/yan cumle siniri yok.
_HEDEF = re.compile(
    r"^[^.;]{0,70}?(" + _SAYI_DESEN + r")\s*(?:['’]y?[ae]|\s+seviyesine)"
    r"\s+(\w+)")
#: "%A'dan %B'ye <fiil>" -- metnin KENDI ICINDE celisebilecegi kalip.
_GECIS = re.compile(
    r"(" + _SAYI_DESEN + r")\s*['’][dt][ae]n\s+(" + _SAYI_DESEN
    + r")\s*['’]y?[ae]\s+(\w+)")
_YUKARI = re.compile(r"^(yüksel|art|çık|iyileş)", re.I)
#: Fiil YALNIZCA hedef degerin ("%V'ye") hemen ardinda araniyor; o
#: yuvaya "düşük" gibi bir sifat dilbilgisel olarak gelemiyor.
_ASAGI = re.compile(r"^(geril|düş|azal|in(?:di|er|me))", re.I)


def _yon(fiil: str) -> int:
    if _YUKARI.match(fiil):
        return 1
    if _ASAGI.match(fiil):
        return -1
    return 0


def _metin_sayisi(t: str) -> float | None:
    # "–" (en dash) da eksi: model "–0,93'ten –0,91'e" yaziyor (ETYAT,
    # yayinda) ve isaretsiz okunca dogru deger "uyusmuyor" gorunuyordu.
    t = (t.replace("−", "-").replace("–", "-").replace("%", "")
         .replace(" ", "").replace("\u202f", "").replace("\u00a0", ""))
    eksi = t.count("-") % 2 == 1
    t = t.replace("-", "")
    # Turkce bicim: binlik nokta, ondalik virgul.
    t = t.replace(".", "").replace(",", ".")
    try:
        d = float(t)
    except ValueError:
        return None
    return -d if eksi else d


def oran_yonu_kusuru(metin: str, simdi: dict | None,
                     once: dict | None, pay: dict | None = None) -> str:
    """Metindeki ORAN YONU iddiasi veriyle celisiyorsa sebebi, yoksa "".

    Uc durum kusur:
      * yon iddiasi var ama o oranin ONCEKI degeri yok -- dogrulanamaz,
        model uydurmus olmali (girdide yalnizca bugunku deger vardi);
      * iddia edilen yon gercek degisimin TERSI;
      * "%A'dan %B'ye <fiil>" kalibinda fiil A->B yonuyle celisiyor ya
        da A ile B ayni (metin kendi icinde tutarsiz -- veriye bakmadan).

    Sayi denetimi bunlari YAKALAMAZ: her sayi girdide var, yanlis olan
    sayi degil FIIL.

    `pay`: oran -> bu kadar ya da daha kucuk degisim "yonsuz" sayilir
    (yayindaki sayfalarin onariminda gosterim yuvarlamasi; uretimde
    bos -- model iki degeri de goruyor).
    """
    simdi, once = simdi or {}, once or {}
    for m in _GECIS.finditer(metin):
        a, b = _metin_sayisi(m.group(1)), _metin_sayisi(m.group(2))
        y = _yon(m.group(3))
        if a is None or b is None or not y:
            continue
        if a == b:
            return f"aynı değerden aynı değere yön iddiası: {m.group(0)[:60]}"
        if (b - a) * y < 0:
            return f"geçiş yönü sayılarla çelişiyor: {m.group(0)[:60]}"
    kucuk = metin.lower()
    for anahtar, desen in ORAN_ADI.items():
        for m in re.finditer(desen, kucuk):
            h = _HEDEF.match(metin[m.end():])
            if not h:
                continue
            y = _yon(h.group(2))
            if not y:
                continue
            s, o = simdi.get(anahtar), once.get(anahtar)
            if s is None or o is None:
                return (f"{anahtar}: önceki değeri olmadan yön iddiası "
                        f"({h.group(2)})")
            if abs(s - o) <= (pay or {}).get(anahtar, 0.0):
                continue
            if (s - o) * y <= 0:
                return (f"{anahtar}: yön yanlış ({h.group(2)}; "
                        f"önceki {o:.2f}, şimdi {s:.2f})")
    return ""


#: Ozetteki KALEM adlari (oranlar degil -- "brüt kâr marjı" haric).
KALEM_ADI = {
    "hasilat": r"hasılat",
    "brut_kar": r"brüt\s+k[âa]r(?!\s+marj)",
    "faaliyet_kari": r"faaliyet\s+k[âa]r(?!\s+marj)",
    "favok": r"fav[öo]k",
    "net_kar": r"net\s+k[âa]r(?!\s+marj)",
    # "borç/özkaynak" ORAN, kalem degil -- olculdu (CI 2026-12-20):
    # "borç/özkaynak 0,44'e düştü" ozkaynak yonu sanilip DOGRU cumleler
    # ("Özkaynak %23,2 artışı ...") atiliyordu.
    # "özkaynak getirisi" da ROE'nin adi (CI gunlugu, 2026-12-20 ikinci kosu).
    "ozkaynak": r"(?<!/)(?<!/\s)özkaynak(?!\s*(?:k[âa]rl|getiri))",
    "aktif_toplami": r"aktif\s+toplam",
    "net_borc": r"net\s+borç",
    "stoklar": r"stok",
    "ticari_alacaklar": r"ticari\s+alacak",
    "faaliyet_nakit_akisi": r"faaliyet\s+nakit\s+akış",
    "yatirim_harcamasi": r"yatırım\s+harcama",
    "finansman_gideri": r"finansman\s+gider",
}
#: Kar kalemleri: ayni cumlede biri digerinin NEDENI gosterilip zit
#: yonde hareket edemezler (bkz. `celiskili_cumleler`). HASILAT YOK:
#: "hasılat arttı, maliyet yüzünden net kâr düştü" mesru bir karsitlik
#: ve yayindaki 164 ozetin cogu bu kalipta -- olculdu, genis kural
#: onlari da atiyordu.
KAR_KALEMLERI = ("brut_kar", "faaliyet_kari", "favok", "net_kar")
#: Yalnizca DOGRUDAN nedensellik fiilleri. "yansıdı", "ile birlikte"
#: eszamanlilik da anlatabiliyor; onlar celiski sayilmiyor.
_NEDEN = re.compile(r"yol\s+aç|neden\s+ol", re.I)
#: Yan cumle sinirlari: ";" ve "-ken" zarf-fiili ("yol açarken, ...")
#: -- iki ayri nedensellik zinciri tek cumlede birlesebiliyor.
# -KEN BUTUN CEKIMLERIYLE: yalnizca "-arken/-erken" taniniyordu ve
# "gösterirken", "kalırken" iki ayri zinciri birlestiriyordu -- olculdu
# (DESA, 2026-12-21: dogru cumle "brüt kâr artışı net kârı düşürdü"
# diye okundu). "çeken" gibi -ken ile BITEN kokler eslesmiyor: once
# zaman/kip eki (-r, -yor, -mış, -dır) araniyor.
_YAN_CUMLE = re.compile(
    r";|\b\w+(?:[aeıiuü]r|yor|m[ıiuü]ş|d[ıiuü]r)ken\b", re.I)
# "ancak": ayni nedenin IKI sonucu ("faaliyet kârının düşmesine, ancak
# net kârın artmasına yol açtı" -- ATAKP); biri digerinin nedeni degil.
_KARSITLIK = re.compile(r"rağmen|karşın|zarar|negatif|\bancak\b", re.I)
# YON BILDIRMEYEN KOMSULAR DISARIDA -- olculdu (2026-12-21, yayindaki
# butun ozetler): "büyük/büyüklüğü" ~180, "düşük" 132, "gerilim" 1,
# "nakit çıkışı" ~55 kez yon sanilmisti. "Faaliyet kârı ve FAVÖK büyük
# düşüşler" (ULUSE) ve "yatırım harcamasının büyük ölçüde azalması"
# (RALYH) DOGRU cumlelerdi ve "artış" diye okunup atildilar.
_YON_YUKARI = re.compile(r"^(art|yüksel|iyileş|büyü(?!k)|çıkm|çıkt|"
                         r"çıkar[ak]|pozitifleş)", re.I)
_YON_ASAGI = re.compile(r"^(düş(?!ük)|geril(?!im)|azal|daral|kötüleş|"
                        r"in(?:di|er|me)|negatifleş|zayıfla)", re.I)
#: Olumsuz cekim: "artmadığını", "iyileşmemiştir", "yükseltemediğini".
#: Kokten SONRA araniyor; yayindaki 341 yon sozcugunde tam olarak 10
#: olumsuzu yakaliyor, olumlu hicbirine dokunmuyor (olculdu).
_OLUMSUZ = re.compile(r"m[ae](?:d[ıi]|m[ıi]ş|m[ae]|z)|[ae]m[ae]d")
_CUMLE = re.compile(r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ0-9%])")


def _olumsuz_yon(kelime: str) -> bool:
    """Yon fiili OLUMSUZ cekilmis mi ("artmadığını")."""
    return bool((_YON_YUKARI.match(kelime) or _YON_ASAGI.match(kelime))
                and _OLUMSUZ.search(kelime[3:]))


def _kelime_yonu(kelime: str) -> int:
    if _olumsuz_yon(kelime):
        return 0
    if _YON_YUKARI.match(kelime):
        return 1
    if _YON_ASAGI.match(kelime):
        return -1
    return 0


def _kalem_yonleri(cumle: str) -> list[tuple[str, int]]:
    """Cumledeki (kalem, iddia edilen yon) ciftleri, gecis sirasiyla.

    Yon, kalem adindan SONRA ve bir SONRAKI kalem adindan ONCE gelen
    ilk yon sozcugu. "brüt kârdaki bu artış" -> (brut_kar, +1).
    """
    kucuk = cumle.lower()
    anmalar = []
    for ad, desen in KALEM_ADI.items():
        for m in re.finditer(desen, kucuk):
            anmalar.append((m.start(), m.end(), ad))
    anmalar.sort()
    sonuc = []
    for i, (bas, son, ad) in enumerate(anmalar):
        bitis = anmalar[i + 1][0] if i + 1 < len(anmalar) else len(kucuk)
        bitis = min(bitis, son + 70)
        for kelime in re.findall(r"\w+", kucuk[son:bitis]):
            # Model kurala uyup "karşılaştırılamaz" yazdiysa bu bir yon
            # iddiasi degil; pencerenin geri kalanina bakilmiyor.
            if kelime.startswith("karşılaştırılama"):
                break
            # "net kârın artmadığını" bir yon iddiasi degil; ilerideki
            # baska bir fiili bu kaleme baglamak da yanlis olurdu.
            if _olumsuz_yon(kelime):
                break
            y = _kelime_yonu(kelime)
            if y:
                sonuc.append((ad, y))
                break
    return sonuc


#: KAR KALEMINE ORAN DEGERI YAZILMIS: "Net kâr ise -%23,2'den -%1,9'a"
#: (VBTYZ, 2026-12-20; dogrusu net kâr MARJI). Kalem TL ile olculur;
#: "%A'dan %B'ye" gecisi ancak bir orana ait olabilir. Sayi denetimi
#: GECIRIR -- iki sayi da girdide var, yanlis olan AD. Olculdu
#: (2026-12-21): yayinda 18 sayfada 18 cumle, incelenen 12'sinin 12'si
#: gercek kusur.
_ORAN_SAYISI = r"[-−]?%\s?[-−]?\d[\d.,]*"
_KALEM_GECISI = re.compile(
    r"(?P<ad>(?:brüt|net)\s+k[âa]r|faaliyet\s+k[âa]r|fav[öo]k)"
    r"(?!l[ıi])(?P<ek>['’]?\w*)(?!\s*marj)"
    r"(?P<ara>[^.;%]{0,25}?)(?:\bise\s+|\s|\()"
    r"(?P<a>" + _ORAN_SAYISI + r")\s*['’]?[dt][ae]n\s+"
    r"(?P<b>" + _ORAN_SAYISI + r")", re.I)
#: Kalemin marji -- girdide (`uret_bilanco._oranlari`) YALNIZCA bu ikisi
#: var. Faaliyet kâri ve FAVÖK icin marj modele verilmiyor; onlara
#: yazilmis gecis dogrulanamaz, onarilmaz, atilir.
_KALEM_MARJI = {"brüt": "brut_marj", "net": "net_marj"}
#: Kâr kelimesinin ekine gore "marj" cekimi: kârın -> kâr marjının.
_MARJ_EKI = {"": "marjı", "ın": "marjının", "in": "marjının",
             "ı": "marjını", "i": "marjını", "ını": "marjını",
             "a": "marjına", "e": "marjına",
             "da": "marjında", "de": "marjında", "ta": "marjında",
             "dan": "marjından", "den": "marjından", "tan": "marjından"}


def _yuvarlama_payi(t: str) -> float:
    """Metinde yazili sayinin gosterim hassasiyetinin yarisi."""
    t = t.replace(".", "")
    hane = len(t.split(",", 1)[1]) if "," in t else 0
    return 0.5 * 10 ** -hane + 1e-9


def marj_etiketini_duzelt(metin: str, simdi: dict | None,
                          once: dict | None) -> tuple[str, list[str]]:
    """"net kârın -%2,6'dan -%0,6'ya" -> "net kâr marjının ...".

    YALNIZCA iki deger de o marjin ONCEKI ve SIMDIKI degerine
    (gosterim yuvarlamasi icinde) esitse. Esit degilse ya da kalemin
    marji girdide yoksa dokunulmuyor -- `celiskili_cumleler` o
    cumleyi atiyor. Ad yanlis ama sayi dogru: en kucuk dogru mudahale
    adi duzeltmek, cumleyi atmak bilgi kaybi olurdu.
    Doner: (metin, ["eski -> yeni", ...]).
    """
    simdi, once = simdi or {}, once or {}
    degisen = []

    def _degistir(m):
        ilk = m.group("ad").split()[0].lower()
        anahtar = _KALEM_MARJI.get(ilk)
        ek = m.group("ek").lower()
        if not anahtar or ek not in _MARJ_EKI:
            return m.group(0)
        a, b = _metin_sayisi(m.group("a")), _metin_sayisi(m.group("b"))
        o, s = once.get(anahtar), simdi.get(anahtar)
        if None in (a, b, o, s):
            return m.group(0)
        if (abs(a - o) > _yuvarlama_payi(m.group("a"))
                or abs(b - s) > _yuvarlama_payi(m.group("b"))):
            return m.group(0)
        yeni = m.group("ad") + " " + _MARJ_EKI[ek]
        degisen.append(f"{m.group('ad')}{m.group('ek')} -> {yeni}")
        return yeni + m.group(0)[m.end("ek") - m.start():]

    return _KALEM_GECISI.sub(_degistir, metin), degisen


#: KAT CINSINDEN ORANLAR. Geri kalanlar (marjlar, ozkaynak kârlılığı)
#: yuzdedir. Tek tanim: girdi de denetim de buradan okuyor.
KATSAYI_ORANLARI = frozenset({"cari_oran", "borc_ozkaynak"})
#: Oranin metindeki ANMASI -- "net borç/özkaynak" da "borç/özkaynak"
#: da ayni oran (`uret_bilanco._oranlari`: net_borc / ozkaynak).
_ORAN_ANMA = dict(ORAN_ADI, borc_ozkaynak=r"(?:net\s+)?borç\s*/\s*özkaynak")
#: Oran penceresinde sayi. "%" ve eksi ikisi de yakalaniyor; ardindaki
#: "puan", "şirket" gibi birimler o sayinin oran DEGERI olmadigini
#: gosteriyor.
_PENCERE_SAYISI = re.compile(
    r"(?<![\w,.])(?P<eksi>[-−–]?)(?P<yuzde>%?)\s?(?P<eksi2>[-−–]?)"
    # Ince bosluklu binlik ayraci: "%21 401,8" (ASTOR), "-%13 213,1".
    r"(?P<sayi>\d[\d.]*(?:[ \u202f\u00a0]\d{3})*(?:,\d+)?)(?![\d,])"
    r"(?P<arka>\s*(?:puan|şirket|milyar|milyon|kat\b|yıl|çeyrek|"
    r"\.\s*çeyrek))?", re.I)
#: TL TUTARININ ONUNDE YUZDE: "%0,54 milyar TL" (VBTYZ, yayinda).
#: Bir tutar hicbir zaman yuzde degildir; duzeltme kosulsuz.
_YUZDE_TUTAR = re.compile(
    r"(?<![\w,.])([-−–]?)%\s?([-−–]?\d[\d.]*(?:,\d+)?)"
    # "TL" her tutarda yazilmiyor: "%0,91 milyar, %1,48 milyar ve %1,43
    # milyar TL'ye" (FENER, yayinda).
    r"(\s+(?:milyar|milyon)(?:\s+TL)?)(?!\w)")
_CUMLE_SONU = re.compile(r"[.;!?](?=\s|$)")


def _anmalar(kucuk: str) -> list[tuple[int, int, str]]:
    """Metindeki (bas, son, ad) -- oranlar ve kalemler, sirali.

    Oran anmasinin icindeki kalem adi ("net borç/özkaynak"daki "net
    borç" ve "özkaynak") kalem sayilmiyor: pencereyi orada kesmek
    oranin kendi sayisini disarida birakirdi.
    """
    oran = [(m.start(), m.end(), "oran:" + a)
            for a, d in _ORAN_ANMA.items() for m in re.finditer(d, kucuk)]
    # Ic ice oran anmalari ("net borç/özkaynak" ve "borç/özkaynak"):
    # en uzunu kaliyor.
    oran.sort(key=lambda x: (x[0], -x[1]))
    tek = []
    for o in oran:
        if tek and o[0] < tek[-1][1]:
            continue
        tek.append(o)
    # "net borcun": unsuz yumusamasi (ç -> c). KALEM_ADI bunu tanimiyor
    # ve pencere net borcun degisimini ("net borcun %44,4 azalması" --
    # CCOLA) orana yaziyordu. Yalnizca SINIR olarak ekleniyor; KALEM_ADI
    # yon denetiminde de kullaniliyor, orada kapsam degismiyor.
    sinir = dict(KALEM_ADI, net_borc_ek=r"net\s+borc")
    kalem = [(m.start(), m.end(), "kalem:" + a)
             for a, d in sinir.items() for m in re.finditer(d, kucuk)
             if not any(b <= m.start() < s for b, s, _ in tek)]
    return sorted(tek + kalem)


def _oran_pencereleri(metin: str):
    """(oran anahtari, pencere bas, pencere son) -- oranin sayilari.

    Pencere, oranin adindan SONRA baslar; bir sonraki oran ya da kalem
    adinda, cumle sonunda ya da 90 karakterde biter.
    """
    kucuk = metin.lower()
    anma = _anmalar(kucuk)
    for i, (bas, son, ad) in enumerate(anma):
        if not ad.startswith("oran:"):
            continue
        bitis = anma[i + 1][0] if i + 1 < len(anma) else len(metin)
        c = _CUMLE_SONU.search(metin, son)
        if c and c.start() < bitis:
            bitis = c.start()
        yield ad[5:], son, min(bitis, son + 90)


#: Sayinin hemen oncesinde "medyan" -- deger o oranin SEKTOR MEDYANI.
_MEDYAN_ONU = re.compile(r"medyan\w*\s*(?:olan\s+|değeri\s+)?\(?\s*$", re.I)
#: Liste bicimi: "sektör medyanları (%9,0, %0,7, 1,07 ve 0,05)".
_MEDYAN_LISTESI = re.compile(r"medyan\w*\s*\([^()]*$", re.I)


#: "sektörel %16,5 medyanının" (BAGFS), "1,48 medyanın üzerindeki"
#: (BOSSA): medyan sozcugu sayinin ARKASINDA.
_MEDYAN_ARDI = re.compile(r"\s*(?:['’]\w+\s+)?medyan", re.I)
#: Isaret SOZLE: "negatif %0,5'e", "%81,2 negatif kaldı", "negatif 0,27".
_NEGATIF_ONU = re.compile(r"negatif\s*$", re.I)
_NEGATIF_ARDI = re.compile(r"\s+negatif\b", re.I)


def _medyan_sayisi(metin: str, bas: int, liste: bool = False,
                   son: int | None = None) -> bool:
    on = metin[max(0, bas - 40):bas]
    if son is not None and _MEDYAN_ARDI.match(metin, son):
        return True
    return bool(_MEDYAN_ONU.search(on[-30:])
                or (liste and _MEDYAN_LISTESI.search(on)))


def _sozle_negatif(metin: str, m: re.Match) -> bool:
    return bool(_NEGATIF_ONU.search(metin[max(0, m.start() - 12):m.start()])
                or _NEGATIF_ARDI.match(metin, m.end()))


def _isaretli(metin: str, m: re.Match) -> float | None:
    """Pencere sayisinin degeri; isaret sozle yazildiysa o da."""
    d = _metin_sayisi(m.group("eksi") + m.group("eksi2") + m.group("sayi"))
    if d is not None and d > 0 and _sozle_negatif(metin, m):
        return -d
    return d


def _oran_yazisi(anahtar: str, d: float) -> str:
    """Sayfa tablosundaki bicim (`girdi_kur` ile ayni)."""
    import bicim                                     # noqa: PLC0415
    if anahtar in KATSAYI_ORANLARI:
        return bicim.sayi(d, 2)
    return _yuzde(d)


#: "%69,7'lik net kâr marjının" (ISFIN): sayi ADINDAN ONCE gelen
#: orana ait; bir onceki oranin penceresine dusse de onun degil.
_LIK = re.compile(r"\s*['’]?l[ıiuü]k\s+", re.I)


def _sonraki_orana_ait(metin: str, son: int) -> bool:
    m = _LIK.match(metin, son)
    if not m:
        return False
    kalan = metin[m.end():m.end() + 40].lower()
    return any(re.match(d, kalan) for d in _ORAN_ANMA.values())


def _cumledeki_oranlar(metin: str, konum: int) -> set[str]:
    """`konum`u iceren cumlede adi gecen oranlar."""
    bas = 0
    for c in _CUMLE_SONU.finditer(metin):
        if c.start() >= konum:
            break
        bas = c.end()
    son_m = _CUMLE_SONU.search(metin, konum)
    cumle = metin[bas:son_m.start() if son_m else len(metin)].lower()
    return {a for a, d in _ORAN_ANMA.items() if re.search(d, cumle)}


def _baska_oranin_degeri(metin: str, s: re.Match, anahtar: str,
                         bilinen: dict) -> bool:
    """Sayi, AYNI CUMLEDE adi gecen, birimi sayininkiyle ayni BASKA bir
    oranin bilinen degeri mi. "Net kâr marjı ve özkaynak kârlılığı da
    %53,4 ve %13,8 seviyelerine" (SMART): sira ile eslesen liste."""
    d = _isaretli(metin, s)
    if d is None:
        return False
    yuzde = bool(s.group("yuzde"))
    for a in _cumledeki_oranlar(metin, s.start()) - {anahtar}:
        if (a not in KATSAYI_ORANLARI) == yuzde and _deger_tutuyor(
                d, s.group("sayi"), bilinen.get(a, ())):
            return True
    return False


def _deger_tutuyor(d: float, yazi: str, bilinen) -> bool:
    pay = _yuvarlama_payi(yazi) + 1e-6
    return any(b is not None and abs(d - b) <= pay for b in bilinen)


def _bilinen_degerler(*kaynak: dict | None) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    for k in kaynak:
        for a, v in (k or {}).items():
            if isinstance(v, (int, float)):
                out.setdefault(a, []).append(float(v))
    return out


def birim_duzelt(metin: str, simdi: dict | None = None,
                 once: dict | None = None, medyan: dict | None = None
                 ) -> tuple[str, list[str]]:
    """Oran BIRIMI ve ADI yanlis ama SAYI dogruysa duzeltir.

    OLCULDU (2026-12-22, yayindaki 831 ozet): 393'unde kat cinsinden
    oran yuzdeyle ("cari oran %1,24'ten"), 26'sinda TL tutari yuzdeyle
    ("%0,54 milyar TL") yazilmis. Sayi denetimi GECIRIYOR: sayi girdide
    var, yanlis olan birim.

    En kucuk dogru mudahale: sayi o oranin bilinen bir degerine
    (simdi, onceki donem, sektor medyani) gosterim yuvarlamasi icinde
    esitse birimi duzelt. Esit degilse dokunma -- `birim_kusuru`
    soyler, sayfa yeniden uretilir.

    "borç/özkaynak" -> "net borç/özkaynak": hesap net borc (2026-12-21);
    eski ad eksi degeri ("-0,35") okura anlamsiz gosteriyordu.
    """
    degisen: list[str] = []

    def _tutar(m):
        yeni = m.group(1) + m.group(2) + m.group(3)
        degisen.append(f"{m.group(0)} -> {yeni}")
        return yeni
    metin = _YUZDE_TUTAR.sub(_tutar, metin)

    bilinen = _bilinen_degerler(simdi, once, medyan)
    # Sondan basa: duzeltme konumlari kaydirmasin.
    duzeltme = []
    for anahtar, bas, son in _oran_pencereleri(metin):
        kat = anahtar in KATSAYI_ORANLARI
        for m in _PENCERE_SAYISI.finditer(metin, bas, son):
            if m.group("arka") or _sonraki_orana_ait(metin, m.end()):
                continue
            if bool(m.group("yuzde")) != kat:
                continue                    # birim zaten dogru
            if not kat:
                continue                    # yuzdesiz marj: asagida kusur
            d = _metin_sayisi(m.group("eksi") + m.group("eksi2")
                              + m.group("sayi"))
            if d is None:
                continue
            # IKI ONDALIK = ORAN DEGERI. Kat oranlari modele 2 ondalikla
            # (`girdi_kur`), degisim yuzdeleri 1 ondalikla veriliyor;
            # "cari oranın %15,2 artması" mesru ve dokunulmuyor. Sayfa
            # oran tablosu tasimiyorsa (eski bicim) deger dogrulanamaz
            # ama birim yine kesin yanlis.
            iki_ondalik = len(m.group("sayi").split(",", 1)[-1]) == 2 \
                and "," in m.group("sayi")
            if not (iki_ondalik or _deger_tutuyor(
                    d, m.group("sayi"), bilinen.get(anahtar, ()))):
                continue
            eksi = "-" if d < 0 else ""
            duzeltme.append((m.start(), m.end(),
                             eksi + m.group("sayi"), m.group(0)))
    # Birim duzeltmeleri ONCE uygulaniyor: bayat medyan "%0,05" gibi
    # yuzdeli yazilmis olabilir ve ancak birimi duzeldikten sonra
    # medyan olarak taninir (AKENR).
    for b, s, yeni, eski in sorted(duzeltme, reverse=True):
        metin = metin[:b] + yeni + metin[s:]
        degisen.append(f"{eski} -> {yeni}")
    duzeltme = []

    # BAYAT MEDYAN (2026-12-22). Sektor medyani, ayni donemi bildiren
    # sirket sayisi arttikca yeniden hesaplaniyor; tablo tazeleniyor,
    # AI metni ilk yazildigi medyani soyluyor (BASCM: metin "sektör
    # medyanı 0,19", tablo 0,20). Tablodaki degerle degistiriliyor --
    # YALNIZCA sirketin medyana gore KONUMU degismemisse ve fark
    # kucukse. Konum degistiyse cumlenin iddiasi ("üzerinde") yanlis
    # olur; o cumle `birim_kusuru`na kalir.
    for anahtar, bas, son in _oran_pencereleri(metin):
        yeni_m, simdi_d = (medyan or {}).get(anahtar), (simdi or {}).get(anahtar)
        if yeni_m is None or simdi_d is None:
            continue
        kat = anahtar in KATSAYI_ORANLARI
        for m in _PENCERE_SAYISI.finditer(metin, bas, son):
            if m.group("arka") or _sozle_negatif(metin, m) \
                    or not _medyan_sayisi(metin, m.start(), son=m.end()):
                continue
            if bool(m.group("yuzde")) == kat:
                continue                    # birim kusuru: dokunma
            if any(b <= m.start() < s for b, s, _, _ in duzeltme):
                continue
            d = _metin_sayisi(m.group("eksi") + m.group("eksi2")
                              + m.group("sayi"))
            if d is None or _deger_tutuyor(d, m.group("sayi"),
                                           bilinen.get(anahtar, ())):
                continue
            # Baska bir oranin medyani olabilir ("borç/özkaynak ...
            # likiditeyi sektör medyanı 5,25'in üzerine" -- AHSGY, cari
            # oranin medyani): dokunulmuyor.
            if any(_deger_tutuyor(d, m.group("sayi"), (v,))
                   for a, v in (medyan or {}).items()
                   if (a in KATSAYI_ORANLARI) == kat):
                continue
            if (simdi_d - d) * (simdi_d - yeni_m) <= 0:
                continue                    # konum degisti
            # Arali yarisindan fazla kapandiysa "çok üzerinde" gibi bir
            # nitelik yanlis kalabilir: dokunulmuyor.
            if abs(simdi_d - yeni_m) < 0.5 * abs(simdi_d - d):
                continue
            duzeltme.append((m.start(), m.end(),
                             _oran_yazisi(anahtar, yeni_m), m.group(0)))
    # BAYAT SIRKET DEGERI. Veri revize olunca tablo tazeleniyor, metin
    # eski degeri soyluyor (TAVHL: metin 0,93, tablo 0,94). Yalnizca
    # ONCEKI DONEM biliniyorsa (sayi onceki deger olabilirdi), fark
    # kucukse ve onceki doneme gore YON ayniysa.
    for anahtar, bas, son in _oran_pencereleri(metin):
        s_d, o_d = (simdi or {}).get(anahtar), (once or {}).get(anahtar)
        if s_d is None or o_d is None:
            continue
        kat = anahtar in KATSAYI_ORANLARI
        for m in _PENCERE_SAYISI.finditer(metin, bas, son):
            if m.group("arka") or bool(m.group("yuzde")) == kat \
                    or _sozle_negatif(metin, m):
                continue
            if _medyan_sayisi(metin, m.start(), liste=True, son=m.end()):
                continue
            if any(b <= m.start() < s for b, s, _, _ in duzeltme):
                continue
            d = _metin_sayisi(m.group("eksi") + m.group("eksi2")
                              + m.group("sayi"))
            if d is None or _deger_tutuyor(d, m.group("sayi"),
                                           bilinen.get(anahtar, ())):
                continue
            if abs(d - s_d) > (0.02 if kat else 0.5) + 1e-9:
                continue
            if (d - o_d) * (s_d - o_d) <= 0:
                continue
            duzeltme.append((m.start(), m.end(),
                             _oran_yazisi(anahtar, s_d), m.group(0)))
    for b, s, yeni, eski in sorted(duzeltme, reverse=True):
        metin = metin[:b] + yeni + metin[s:]
        degisen.append(f"{eski} -> {yeni}")
    if duzeltme:
        # Sayi degisince eki de ("0,19'un" -> "0,20'nin" degil; ilgi
        # eki denetlenmiyor, ayrilma/yonelme/bulunma ekleri duzeliyor).
        import turkce_yazim                          # noqa: PLC0415
        metin = turkce_yazim.sayi_eki_duzelt(metin)[0]

    def _ad(m):
        yeni = ("Net b" if m.group(1) == "B" else "net b") + m.group(2)
        degisen.append(f"{m.group(0)} -> {yeni}")
        return yeni
    metin = re.sub(r"(?<![\w])(?<!net )(?<!Net )([Bb])(orç\s*/\s*özkaynak)",
                   _ad, metin)
    return metin, degisen


def birim_kusuru(metin: str, simdi: dict | None = None,
                 once: dict | None = None, medyan: dict | None = None,
                 dogrula_deger: bool | frozenset = True) -> str:
    """Oranin metindeki DEGERI ya da BIRIMI tabloyla uyusmuyorsa sebebi.

    Uc durum:
      * TL tutarinin onunde "%";
      * kat oranina "%", yuzde oranina "%"siz deger;
      * oranin yanindaki deger onun bilinen hicbir degerine (simdi,
        onceki donem, sektor medyani) esit degil -- model ya baska bir
        sayiyi o orana yazdi ya da sayfa veriden geri kaldi.
    `dogrula_deger=False`: onceki donem bilinmiyorsa (yayindaki sayfa,
    defter uyumsuz) yalnizca birim denetlenir. Bir KUME verilirse deger
    yalnizca o oranlarda denetlenir: yayindaki sayfada onceki degeri
    defterde OLMAYAN oranin metindeki sayisi o onceki deger olabilir
    (FENER: "borç/özkaynak 0,37 ... hafif yükseldi").
    """
    m = _YUZDE_TUTAR.search(metin)
    if m:
        return f"TL tutarı yüzdeyle yazılmış: {m.group(0)}"
    bilinen = _bilinen_degerler(simdi, once, medyan)
    for anahtar, bas, son in _oran_pencereleri(metin):
        kat = anahtar in KATSAYI_ORANLARI
        for s in _PENCERE_SAYISI.finditer(metin, bas, son):
            if s.group("arka") or _sonraki_orana_ait(metin, s.end()):
                continue
            if _baska_oranin_degeri(metin, s, anahtar, bilinen):
                continue
            # Medyan listesinde BASKA birimden bir medyan ("cari oranın
            # (1,22) sektör medyanlarının (-%1,3 ve 4,05)" -- LIDFA).
            _d = _isaretli(metin, s)
            if _d is not None and _medyan_sayisi(metin, s.start(), liste=True,
                                                 son=s.end()) \
                    and any(_deger_tutuyor(_d, s.group("sayi"), (v,))
                            for a, v in (medyan or {}).items()
                            if (a not in KATSAYI_ORANLARI) == bool(s.group("yuzde"))):
                continue
            yazi = s.group("sayi")
            if "," not in yazi and not s.group("yuzde"):
                continue                    # tam sayi: yil, adet
            if kat and s.group("yuzde"):
                return f"{anahtar}: kat oranı yüzdeyle yazılmış ({s.group(0).strip()})"
            if not kat and not s.group("yuzde"):
                return f"{anahtar}: yüzde oranı yüzde işaretsiz ({s.group(0).strip()})"
            if not dogrula_deger or anahtar not in bilinen:
                continue
            if not isinstance(dogrula_deger, bool) and anahtar not in dogrula_deger:
                continue
            d = _isaretli(metin, s)
            # "borç/özkaynak -0,09'a çekerek likiditeyi sektör medyanı
            # 5,25'in üzerine" (AHSGY): medyan baska bir oranin; ayni
            # birimden herhangi bir medyana esitse uydurma degil.
            if d is not None and _medyan_sayisi(metin, s.start(), liste=True,
                                                son=s.end()) and any(
                    _deger_tutuyor(d, yazi, (v,))
                    for a, v in (medyan or {}).items()
                    if (a in KATSAYI_ORANLARI) == kat):
                continue
            if d is not None and not _deger_tutuyor(d, yazi, bilinen[anahtar]):
                return (f"{anahtar}: değer tabloyla uyuşmuyor "
                        f"({s.group(0).strip()}; bilinen "
                        + ", ".join(f"{b:.2f}" for b in bilinen[anahtar])
                        + ")")
    return ""


def celiskili_cumleler(metin: str, degisimler: dict | None = None,
                       karsilastirilamaz=frozenset()) -> list[str]:
    """Yayindan ONCE atilacak cumleler -- sebebiyle birlikte.

    Uc durum:
      * kalemin iddia edilen yonu verideki reel degisimin TERSI;
      * karsilastirilamaz kalem icin yon iddiasi;
      * nedensellik kuran cumlede iki KAR kalemi zit yonde ("brüt
        kârdaki artış ... FAVÖK'ün düşmesine yol açtı" -- OLCULDU,
        VBTYZ 2026 3. ceyrek).
    Doner: ["sebep: cumle", ...]; bos liste temiz demek.
    """
    degisimler = degisimler or {}
    atilan = []
    for cumle in _CUMLE.split(metin.strip()):
        yonler = _kalem_yonleri(cumle)
        sebep = ""
        for ad, y in yonler:
            if ad in karsilastirilamaz:
                sebep = f"{ad} karşılaştırılamaz ama yön iddiası var"
                break
            d = degisimler.get(ad)
            if d is not None and abs(d) >= 0.5 and d * y < 0:
                sebep = f"{ad} yönü veriyle çelişiyor (reel {d:+.1f})"
                break
        if not sebep and _KALEM_GECISI.search(cumle):
            sebep = "kâr kalemine oran değeri yazılmış"
        # NEDENSELLIK YAN CUMLE ICINDE araniyor (";" ayiriyor) ve
        # "rağmen/karşın" varsa aranmiyor: "brüt kâr artışına rağmen
        # faaliyet kârı düştü" dogru bir karsitlik (olculdu, yayinda).
        # PARANTEZ ICI ATILIYOR: "(net kâr marjı sabit kalırken)" bir
        # ara not; -ken onu bolerse "net kârın düşmesine ... neden oldu"
        # zinciri koparsin (MEGMT -- olculdu).
        for yan in _YAN_CUMLE.split(re.sub(r"\([^()]*\)", " ", cumle)):
            if sebep or not _NEDEN.search(yan) or _KARSITLIK.search(yan):
                continue
            kar = {y for ad, y in _kalem_yonleri(yan) if ad in KAR_KALEMLERI}
            if len(kar) > 1:
                sebep = "kâr kalemleri zıt yönde, nedensellik kurulmuş"
        if sebep:
            atilan.append(f"{sebep}: {cumle}")
    return atilan


def celiskileri_ayikla(metin: str, degisimler: dict | None = None,
                       karsilastirilamaz=frozenset()) -> tuple[str, list[str]]:
    """Celiskili cumleleri cikarir: (kalan metin, atilanlar)."""
    atilan = celiskili_cumleler(metin, degisimler, karsilastirilamaz)
    if not atilan:
        return metin, []
    kotu = {a.split(": ", 1)[1] for a in atilan}
    kalan = [c for c in _CUMLE.split(metin.strip()) if c not in kotu]
    return " ".join(kalan).strip(), atilan


def yorum_uret(girdi: str):
    """Yorumcuyu cagirir. Anahtar yoksa (girdi, "", sebep) doner.

    Anahtar YOKKEN sessizce bos yorum yazmiyoruz: sebep raporlaniyor,
    cunku "yorum uretilmedi" ile "yorum bos" ayri seyler.
    """
    import yorumcu                                   # noqa: PLC0415
    # `yorumla` DOGRULAMA ZINCIRININ tamamini kosturuyor: cop cikti,
    # sayi denetimi, yasak kalip, guvenlik taramasi. Yalnizca yonerge
    # bize ait.
    return yorumcu.yorumla(girdi, sistem_ozel=SISTEM)
