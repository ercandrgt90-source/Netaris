"""Var olan bilanco sayfalarini SIFIR MODEL MALIYETIYLE yeniden kurar.

    python bilanco_tazele.py --sinir 60
    python bilanco_tazele.py --onarim          # yalnizca BOZUK sayfalar
    python bilanco_tazele.py --kuru-calis      # yazmadan goster

NEDEN AYRI BIR KIP
------------------
Sayfa yapisi degistiginde (yillik degisim tablosu eklendi, ozet basa
alindi) iki secenek vardi:

  1. Her sirketi YENIDEN URETMEK -- 60 model cagrisi, ikinci kez odenir
  2. Yalnizca OLCULEN kismi tazelemek -- sifir model cagrisi

Ikincisi secildi ve sebebi kesin: yorum GIRDIYE bagli, girdi ise
degismedi. Ayni girdiyle ikinci kez odemek, ayni seyi iki kez satin
almak olurdu.

NE YENIDEN HESAPLANIYOR, NE SAKLANIYOR
--------------------------------------
YENIDEN: yillik degisim, olcum tablosu, sektor konumu, yasal uyari.
         Hepsi deterministik -- ayni veriden ayni sonuc.
SAKLANAN: AI yorumu. Sayfanin kendisinden okunup aynen geri konuyor.

Ag istegi var (mali tablo yeniden cekiliyor) ama o UCRETSIZ; maliyet
model cagrisinda.

YORUMSUZ SAYFA URETILMIYOR -- BURADA DA
---------------------------------------
Sakli yorum bulunamazsa sayfaya DOKUNULMUYOR. Yorumsuz bir sayfa
uretmek, "her bilanco AI yorumundan gecer" kuralini tazeleme
kapisindan delmek olurdu.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

_KOK = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(_KOK), str(_KOK / "kaynak"), str(_KOK / "analiz"),
                str(_KOK / "ai")]

import bilanco_ag              # noqa: E402
import bilanco_yorum           # noqa: E402
import bilanco_defteri         # noqa: E402
import bilanco_denetim as bd   # noqa: E402
import guvenlik                # noqa: E402
import uret_bilanco as UB      # noqa: E402
import uret_bilanco_sayfa as U  # noqa: E402
import yayin                   # noqa: E402

#: Yorumun sayfada bulunabilecegi bolum basliklari.
#:
#: Iki bicim var: eski sayfalarda sonda "## Netaris yorumu",
#: yeni yapida basta "## Özet". Tazeleme ESKI sayfalar icin
#: yazildigi icin ikisi de araniyor.
BASLIKLAR = ("Özet", "Netaris yorumu")

_ON_DESEN = re.compile(r"(---\n)(.*?)(\n---\n)(.*)", re.S)
_KOD_DESEN = re.compile(r"^kod:\s*(\S+)", re.M)
#: Sayfanin ILK yayim tarihi. Tazeleme onu KORUMALI.
_TARIH_DESEN = re.compile(r"^tarih:\s*(\S+)", re.M)
#: Sayfanin KENDI donemi. Ozetin donemiyle ayni olmak ZORUNDA.
_DONEM_DESEN = re.compile(r"^donem:\s*(.+?)\s*$", re.M)


def yorumu_al(govde: str) -> str:
    """Sayfada SAKLI duran AI yorumunu cikarir.

    Bulamazsa bos doner ve cagiran taraf sayfaya dokunmaz -- yanlis
    bir yorum uretmektense hic dokunmamak dogru.
    """
    for baslik in BASLIKLAR:
        desen = re.compile(
            r"^##\s*" + re.escape(baslik) + r"\s*$\n+(.+?)(?=\n\n|\n##|\Z)",
            re.M | re.S)
        m = desen.search(govde)
        if m:
            return " ".join(m.group(1).split())
    return ""


def baglam_kur() -> tuple[dict, dict, dict]:
    """kod -> (sektor, oran, medyan, n, donem, mali_not), unvan defteri,
    donem bitisleri.

    UCUNCU DEGER (`bitisler`) BILANCO DEFTERI ICIN: tazeleme de artik
    mali tabloyu agdan degil defterden okuyabiliyor ve defter kaydinin
    GECERLILIK olcutu donem bitisinin esitligi. Harita zaten burada
    kuruluyor; ikinci kez kurmak ayni karari iki yerde vermek olurdu.

    Oranlar ve medyanlar YENIDEN HESAPLANMIYOR: `sektor_ozet.json`
    ne diyorsa o. Ikinci bir hesap, iki farkli dogru demek olurdu.

    KIYAS KUMESI SAYFA URETICISININ ISLEVINDEN OKUNUYOR
    ---------------------------------------------------
    Hangi medyanla kiyaslanacagi `U.kiyas_kumesi` ile belirleniyor --
    yani tazeleme ile ilk uretim AYNI kurali kullaniyor. Burada ayni
    karari ikinci kez yazmak, mali takvim ayrimi degistiginde birinin
    guncellenip otekinin unutulmasi demekti. Bu depoda ayni sinif
    kusur (iki yerde ayni seye karar veren kod) ceyrek sayisinda
    zaten bir kez yayina cikti.
    """
    ozet = json.loads(U.OZET.read_text(encoding="utf-8"))
    defter = json.loads(U.DEFTER.read_text(encoding="utf-8"))["sirketler"]
    # DONEM BITISLERI URETIMLE AYNI HARITADAN.
    #
    # `kiyas_kumesi` etiketi ozet ile nobet defterinden YENI olana
    # gore veriyor. Burada haritayi vermemek, tazelemenin ozete gore
    # Q2 derken uretimin defterden Q3 demesi olurdu -- ve
    # `sayfa_tazele` sayfa donemini bu etiketle karsilastirdigi icin
    # uretimin yeni yazdigi her sayfayi "donem uyusmuyor" diye
    # REDDEDERDI. Ayni karari iki yerde ayri vermek, bu depoda en sik
    # tekrarlayan kusur sinifi.
    _bitisler = U.bitis_haritasi(ozet)
    baglam: dict[str, tuple] = {}
    for sektor, v in ozet.items():
        for kod, oran in v["sirket"].items():
            oran = U.oranlar.anlamli_oranlar(oran)
            medyan, n, donem, mali_not = U.kiyas_kumesi(v, kod, _bitisler)
            # KIYASSIZ SAYFA DA TAZELENIYOR. Medyan yoksa `govde_kur`
            # bolumu yazmiyor ve sebebini soyluyor; sayfayi hic
            # tazelememek o aciklamayi eski sayfalara ulastirmazdi.
            baglam[kod.upper()] = (sektor, oran, medyan, n, donem,
                                   mali_not)
    return baglam, defter, _bitisler


#: kod -> (donem, once, eksik). KOSU SURESINCE gecerli.
#:
#: AYNI SIRKETIN IKI SAYFASI AYNI VERIYI ISTIYOR.
#:
#: Onarim kuyrugunda bir sirketin hem 1. hem 2. ceyrek sayfasi
#: bulunabiliyor ve `donem_getir` her ikisi icin ayri ayri UC tablo
#: cekiyordu -- oysa donen veri birebir ayni (kaynak her zaman EN
#: YENI donemi veriyor, etiket yalnizca gosterim icin).
#:
#: Olculdu (2026-10-13): 187 sayfalik kuyrukta 169 benzersiz sirket,
#: yani 18 sayfa ikinci kez geciyordu -- 54 gereksiz istek.
#:
#: Bu onemli cunku DARBOGAZ KAYNAGIN IZNI. Kaynak kosu basina
#: yaklasik 17 sayfalik veri veriyor, sonra reddetmeye basliyor
#: (olculdu: bir CI kosusunda 25 denemenin 17'si gecti, ardindan
#: sekiz ardisik red -> `bilanco_ag.KAPANDI`). Tasarruf edilen her
#: istek, o pencerede onarilan sayfa sayisini artiriyor.
#: Bu kosuda verisi DEFTERDEN okunan kodlar -- kosu gunlugu icin.
#:
#: SIFIR DA BIR SONUC: defter sessizce bos kalirsa bu adim eskisi
#: gibi aga duser, kaynagi tuketir ve tazeleme yine 0,2 sayfa/kosu
#: verime iner. Sayi her kosuda basiliyor ki duzenegin olu oldugu
#: ilk kosuda gorulsun.
DEFTERDEN: set[str] = set()

_BELLEK: dict[str, tuple] = {}


def bellegi_bosalt() -> None:
    """Kosu belleğini siler. Sinamalar icin."""
    _BELLEK.clear()
    ONARIM.clear()
    AI_GEREKLI.clear()
    AI_PUAN.clear()


def _sayfa_basi(yol: pathlib.Path, baglam: dict):
    """Cekimden ONCEKI denetimler. Doner: (m, kod, yorum) ya da (None, sebep).

    `sayfa_tazele` ve `defterden_tazele` ayni kapilardan geciyor; ikinci
    bir kopya, birinde sikilasan kuralin otekinde gevsek kalmasi olurdu.
    """
    m = _ON_DESEN.match(yol.read_text(encoding="utf-8"))
    if not m or "kategori: Bilanço Analizi" not in m.group(2):
        return None, ""                      # bilanco sayfasi degil
    k = _KOD_DESEN.search(m.group(2))
    if not k:
        return None, "kod alanı yok"
    kod = k.group(1).upper()
    if kod not in baglam:
        return None, "sektör özetinde yok"

    yorum = yorumu_al(m.group(4))
    if not yorum:
        return None, "saklı yorum bulunamadı"

    donem = baglam[kod][4]

    # SAYFANIN DONEMI OZETIN DONEMIYLE AYNI OLMALI.
    #
    # OLCULDU, YAYINDAYDI (2026-10-13). `donem` OZETTEN geliyor ama
    # tazelenen dosya baska bir doneme ait olabiliyor. O zaman
    # `yaz_sektorel` kanonik yolu `kod + OZETIN donemi` ile kuruyor
    # ve BASKA BIR DOSYAYA yaziyor:
    #
    #   okunan : 2026-1-ceyrek-asuzu.md   (Q1)
    #   yazilan: 2026-2-ceyrek-asuzu.md   (Q2)  <- YENI DOSYA
    #
    # Sonuc uc katli:
    #   1. Okunan sayfa DEGISMIYOR -- onarim kuyrugundan hic
    #      dusmuyor, her kosuda ayni isi yapan bir saat bombasi.
    #   2. Istenmeyen YENI sayfa doguyor (bir kosuda sekiz tane).
    #   3. En kotusu: sakli AI yorumu Q1'i anlatiyor ama sayfa
    #      "2026 2. çeyrek" diyor. `2026-2-ceyrek-asuzu.md`
    #      "brüt kâr marjının %8,8'e gerilemesi" cumlesini Q1
    #      sayfasindan AYNEN tasidi. Sayfa bir donemi soyluyor,
    #      yorumu baskasini anlatiyor.
    #
    # Ozet baska bir donemdeyse DOKUNULMUYOR: o donemin medyani
    # elimizde yok ve olmayan bir kiyasla sayfa kurmak, duzeltmek
    # degil yeni bir hata uretmek olurdu.
    _d = _DONEM_DESEN.search(m.group(2))
    sayfa_donemi = _d.group(1) if _d else ""
    if sayfa_donemi and sayfa_donemi != donem:
        return None, f"dönem uyuşmuyor (sayfa {sayfa_donemi}, özet {donem})"
    return m, kod, yorum


def sayfa_tazele(yol: pathlib.Path, baglam: dict, defter: dict,
                 kuru: bool, bitisler: dict | None = None
                 ) -> tuple[bool, str]:
    """Tek sayfa. Doner: (tazelendi_mi, aciklama)."""
    bas = _sayfa_basi(yol, baglam)
    if bas[0] is None:
        return False, bas[1]
    m, kod, yorum = bas
    sektor, oran, medyan, n, donem, mali_not = baglam[kod]
    # SERI BURADA DA ISTENIYOR -- YOKSA TAZELEME BOLUMU SILER.
    #
    # Tazeleme govdeyi SIFIRDAN kuruyor. `seri` istenmezse
    # `govde_kur` "Son dört dönem" bolumunu hic yazmaz ve tazelenen
    # her sayfa bolumu KAYBEDER. CI her kosuda `--onarim` calistirdigi
    # icin bu, yeni uretilen sayfalari da zamanla silerdi.
    #
    # Bedeli yok: seri zaten AYNI cekimden geliyor (olculdu, sirket
    # basina 3 istek -- seri oncesiyle ayni).
    if kod in _BELLEK:
        d, once, eksik, seri, okunamayan = _BELLEK[kod]
    else:
        # BU CEKIMDE KAYNAK NE DEDI -- AYRICA SAKLANIYOR.
        #
        # `bilanco_ag.OKUNAMAYAN` kosu boyunca birikiyor; bu sirkete
        # ait olanlari ayirmanin yolu cekimden ONCE ve SONRA boyuna
        # bakmak. Sayfa basina tek karar, tek yer.
        _n = len(bilanco_ag.OKUNAMAYAN)
        # VERI ONCE DEFTERDEN.
        #
        # BU ADIMIN TIKANDIGI YER TAM BURASIYDI. Olculdu (kosu #117):
        # goc kuyrugundaki 145 sayfanin 145'i "KAYNAK VERMEDI" ile
        # dondu ve adimin gercek verimi ~0,2 sayfa/kosu olarak
        # olculdu. Sebep veri eksikligi degildi: kaynak, ayni kosuda
        # iki kez istenen sayfalar yuzunden zaten kapanmisti.
        #
        # Defter o ikinci istegi ortadan kaldiriyor. `bitisler`
        # verilmediginde (eski cagri bicimi, sinamalar) davranis
        # AYNEN eskisi gibi: aga cikilir.
        _defter = None
        if bitisler is not None:
            try:
                _defter = bilanco_defteri.oku(
                    kod, bilanco_ag.VARSAYILAN_CEYREK,
                    bitis=(bitisler or {}).get(kod, ""))
            except OSError:
                _defter = None
        d, once, eksik, seri = bilanco_ag.donem_getir(
            kod, donem, sektor_tr=sektor, ciftli=True, seri=True,
            tablolar=_defter)
        if _defter is not None:
            DEFTERDEN.add(kod)
        okunamayan = list(bilanco_ag.OKUNAMAYAN[_n:])
        # BASARISIZLIK DA SAKLANIYOR: kaynak bu sirketi vermediyse
        # ikinci sayfasi icin tekrar sormak, kapali kapiya ikinci
        # kez vurmaktir.
        _BELLEK[kod] = (d, once, eksik, seri, okunamayan)
    if d is None:
        # SEBEP DOGRU ADIYLA. "eksik: hasilat, net_kar" VERIDE bir
        # eksiklik varmis gibi okunuyor; oysa alanlar bos cunku
        # kaynak istegi REDDETTI.
        #
        # OLCULDU (2026-11-10, kosu #78): goc kuyrugundaki 28
        # sayfanin 28'i "ATLANDI -- eksik: hasilat, net_kar" dondu.
        # Ustteki uc satir gercek sebebi soyluyordu ("istek araligi
        # 2.0 -> 4.0 -> 8.0 sn", "KAYNAK KAPANDI") ama sayfa basina
        # yazilan satir bunu tasimiyordu. Gunluge bakan biri 28
        # sirketin verisinin bozuk oldugu sonucuna varirdi.
        #
        # AYNI KUSUR BIR KEZ DUZELTILMISTI: `uret_bilanco.main`
        # icinde "donem belirlenemedi" yerine "KAYNAK REDDEDIYOR
        # (veri eksikligi degil)" yaziliyor ve gerekcesi orada
        # "Yanlis teshis, dogru teshisten daha pahali" diye duruyor.
        # Buraya tasinmamisti. Bu dosyanin KENDI yorumu (asagida,
        # `ara_ver` yaninda) yanlis etiketi 2026-10-31'de ALINTILIYOR
        # ama duzeltmemis -- semptomu kaydedip sebebi birakmak.
        #
        # OLCUT CEKIMIN KENDISI: `bilanco_ag.KAPANDI`ya bakmak
        # yetmezdi, cunku kapiyi KAPATAN ilk sekiz istek daha kapi
        # acikken basarisiz oluyor ve onlar da yanlis etiketlenirdi.
        if okunamayan:
            _sebep = sorted({s for _k, s in okunamayan})
            return False, ("KAYNAK VERMEDI (veri eksikliği DEĞİL): "
                           + ", ".join(_sebep[:2]))
        return False, "eksik: " + ", ".join(eksik[:2])
    return _sayfa_kur(yol, m, kod, yorum, baglam, defter, kuru,
                      d, once, seri)


def defterden_tazele(yol: pathlib.Path, baglam: dict, defter: dict,
                     kuru: bool, tablolar: dict) -> tuple[bool, str]:
    """`sayfa_tazele` -- ama veri DEFTERDEN ve ozet yeni veriye onarilir.

    AG ISTEGI YOK, yapisal olarak: kaynaga ulasabilen hicbir arayuz
    cagrilmiyor (`bilanco_ag.tablolardan_donem` saf turetme). Yalnizca
    VERISI DEGISEN sayfa yazilir (`veri_farki`); sakli ozet
    `bayat_ozet_onar` ile tasinir. Onarilamayan ozet yazilmaz, sayfa
    `AI_GEREKLI`ye girer. Gerekce `defter_gecisi` uzerinde.
    """
    bas = _sayfa_basi(yol, baglam)
    if bas[0] is None:
        return False, bas[1]
    m, kod, yorum = bas
    sektor, _o, _m, _n, donem, _mn = baglam[kod]
    d, once, eksik, seri = bilanco_ag.tablolardan_donem(
        donem, tablolar, ceyrek=bilanco_ag.VARSAYILAN_CEYREK,
        sektor_tr=sektor, ciftli=True, seri=True)
    if d is None:
        return False, "eksik: " + ", ".join(eksik[:2])
    return _sayfa_kur(yol, m, kod, yorum, baglam, defter, kuru,
                      d, once, seri, defter_onar=True)


def _sayfa_kur(yol, m, kod, yorum, baglam, defter, kuru, d, once, seri,
               defter_onar: bool = False) -> tuple[bool, str]:
    """Cekilmis veriden sayfayi kurar ve yazar. AG ISTEGI YOK."""
    sektor, oran, medyan, n, donem, mali_not = baglam[kod]

    # ETIKETI VERISIYLE CELISEN SAYFA TAZELENMIYOR.
    #
    # BU SATIRIN YOKLUGU BES SAYFAYI YAYINA CIKARDI (olculdu
    # 2026-11-01; gerekce ve olcum `U.donem_celiskisi` uzerinde).
    #
    # Yukaridaki SAYFA-OZET karsilastirmasi bunu yakalamiyor ve
    # yakalayamaz: AKBNK'de sayfa Q2, ozet Q2, yani o kapi aciliyor.
    # Celisen ucuncu taraf CEKILEN VERI -- kaynak her zaman en yeni
    # donemi veriyor. Sonuc: Q3 tablosu Q2 basligi altinda, ustune
    # Q2 yorumu aynen geri konarak.
    #
    # ORADAKI KARAR BURADA DA GECERLI: dokunulmuyor. Sayfa eski
    # haliyle kaliyor, yani kendi doneminin verisini gostermeye
    # devam ediyor; ozet ilerledigi an sirket "bayat" sayilip
    # dogru etiketle, YENI yorumla uretiliyor.
    celiski = U.donem_celiskisi(donem, seri)
    if celiski:
        return False, f"dönem çelişkisi: {celiski}"

    # ORAN SAYFANIN KENDI VERISINDEN -- gerekcesi
    # `uret_bilanco_sayfa.sirket_isle` uzerinde yazili.
    #
    # ONARIM ICIN AYRICA SART: tazeleme oranlari ozetten okursa,
    # ozetteki bozuk bir oran sayfaya YENIDEN yazilir ve sayfa
    # onarim kuyrugundan HIC dusmez -- her kosuda ayni isi yapan
    # bir saat bombasi olurdu. Olculdu: negatif ozkaynakla
    # hesaplanmis alti ROE tam bu durumdaydi.
    kendi = UB._oranlari(d)
    if kendi:
        oran = kendi

    unvan = (defter.get(kod) or {}).get("unvan", kod)
    govde = U.govde_kur(kod, unvan, sektor, donem, d, oran, medyan,
                        n, yorum, mali_not=mali_not,
                        alt_sektor=(defter.get(kod) or {}).get(
                            "alt_sektor") or "",
                        once=once, seri=seri)

    if defter_onar:
        degisen = veri_farki(m.group(4), govde)
        if not degisen:
            return False, ""                 # veri ayni: dokunulmuyor
        oran_once = UB._oranlari(once) if once is not None else {}
        girdi = bilanco_yorum.girdi_kur(
            kod, unvan, sektor, donem, simdi=d, once=once,
            oranlar_kendi=oran, medyanlar=medyan, sirket_sayisi=n,
            degisimler=U.degisim_haritasi(d, once), oranlar_once=oran_once,
            karsilastirilamaz=U.karsilastirilamaz_kalemler(d, once))
        yeni, duzelen, atilan = bayat_ozet_onar(yorum, degisen, girdi, govde)
        if yeni:
            yeni, _e, _b, _a = U.ozet_suzgeci(yeni, d, once, oran,
                                              oran_once, medyan)
            duzelen += _e + _b
            atilan += _a
        if yeni:
            # ORAN YONU -- uretim butun metni reddediyor; burada cumle
            # atiliyor (`oran_yonu_onar` ile ayni kural ve pay).
            _tut = []
            for _c in _CUMLE.split(yeni):
                _k = bilanco_yorum.oran_yonu_kusuru(
                    _c, oran, oran_once,
                    pay={a: _YUVARLAMA.get(a, 0.051) for a in oran})
                if _k and "önceki değeri olmadan" not in _k:
                    atilan.append(f"oran yönü: {_k}: {_c}")
                else:
                    _tut.append(_c)
            yeni = " ".join(_tut).strip()
        if yeni:
            yeni, _g = gondermeyi_ayikla(yorum, yeni)
            atilan += _g
        ONARIM[kod] = {"sayfa": yol.name, "degisen": degisen,
                       "duzelen": duzelen, "atilan": atilan, "ozet": yeni}
        if not yeni:
            # YORUMSUZ SAYFA YAYIMLANMIYOR; eski sayfa kendi verisiyle
            # tutarli kaliyor. Yeniden uretim MODEL CAGRISI -- kota
            # paylasimli, onay bekliyor (listeleniyor, uretilmiyor).
            AI_GEREKLI[kod] = yol.name
            AI_PUAN[kod] = reel_sapma(m.group(4), govde)
            return False, "AI GEREKLİ: " + (atilan[0][:90] if atilan else "?")
        govde = U.govde_kur(kod, unvan, sektor, donem, d, oran, medyan,
                            n, yeni, mali_not=mali_not,
                            alt_sektor=(defter.get(kod) or {}).get(
                                "alt_sektor") or "",
                            once=once, seri=seri)

    tamam, bulgular = guvenlik.yayinlanabilir(govde)
    if not tamam:
        return False, "güvenlik: " + (bulgular[0].aciklama[:40]
                                      if bulgular else "?")
    if not kuru:
        # SAYFANIN KENDI TARIHI KORUNUYOR.
        #
        # Tazeleme yeniden YAYIMLAMA degil; icerigin olculdugu gun
        # degismiyor. Bu satir olmadan onarim kosusu butun eski
        # analizleri "bugun" damgaliyordu -- olculdu, EGEGY'nin
        # 2026-08-27 tarihli analizi 2026-10-13 oldu.
        _t = _TARIH_DESEN.search(m.group(2))
        yayin.yaz_sektorel(
            govde=govde, sirket=unvan, kod=kod, donem=donem, sektor=sektor,
            tarih_ustu=_t.group(1) if _t else "",
            kaynak="Çeyreklik mali tablolardan türetildi; sektör medyanı "
                   "Netaris hesabı")
    return True, "+yıllık değişim" if once is not None else "yenilendi"


def onarim_kuyrugu(defter: dict, baglam: dict | None = None) -> list:
    """Sayfalari ONARIM IHTIYACINA gore siralar: bozuk olanlar basa.

    NEDEN SIRA ONEMLI -- BU DEPODA YASANDI
    --------------------------------------
    Alfabetik sira + `--sinir`, kuyrugun sonuna HIC ulasmiyor: her
    kosu ayni ilk N sayfayi yeniden kuruyor. Ayni tuzaga sektor
    sirasinda da dusulmustu (olculdu 2026-09-14: 11 sektorun hep
    ayni ilk ucu cekiliyordu).

    Onarim ihtiyaci YERELDE olculuyor -- ag istegi yok. Kuyruk
    onarilan sayfa sayisinca KISALIYOR; bitince adim kendiliginden
    etkisiz hale geliyor.
    """
    miras = bd.miras_sayfalar()
    kuyruk = []
    for yol in sorted(U.SITE.glob("*.md")):
        metin = yol.read_text(encoding="utf-8")
        k = _KOD_DESEN.search(metin)
        bilgi = defter.get(k.group(1).upper()) if k else None
        sebep = bd.onarim_gereken(metin, bilgi)
        if not sebep:
            continue
        # BASLIGI KENDI TABLOSUYLA CELISEN SAYFA ONARILAMAZ.
        #
        # `sayfa_tazele` ayni celiskiyi gorup DOKUNMUYOR (gerekcesi
        # orada yazili), yani bu sayfa kuyrukta kalsa her kosuda
        # denenip her kosuda atlanirdi -- adim asla tukenmez ve
        # "onarim bekleyen" sayisi hic sifirlanmaz. Ayni gerekceyle
        # donemi ozetten farkli sayfalar da asagida dusuyor.
        #
        # Koruma (`site/test_bilanco_sayfa_saglam.py`) onlari
        # SAYMAYA devam ediyor: cozum tazeleme degil, dogru etiketli
        # ikizi varsa sayfanin silinmesi.
        if bd.donem_etiketi_celiskisi(metin):
            continue
        # ONARILAMAYAN SAYFA KUYRUKTA DURMAZ.
        #
        # Ozet baska bir donemdeyse o sayfa yeniden kurulamiyor:
        # kendi doneminin sektor medyani elimizde yok (gerekcesi
        # `sayfa_tazele` icinde yazili). Kuyrukta tutmak, her kosuda
        # denenip her kosuda atlanan bir kalem demek -- adim asla
        # tukenmez ve "onarim bekleyen" sayisi hic sifirlanmaz.
        #
        # Bu sayfalar miras listesinde KALIYOR, yani koruma onlari
        # tolere etmeye devam ediyor ve durum gorunur kaliyor.
        if baglam is not None:
            kayit = baglam.get(k.group(1).upper()) if k else None
            # Sektor ozetinde HIC OLMAYAN sirket de onarilamiyor:
            # oranlari ve medyani yok. Ayni gerekce.
            if not kayit:
                continue
            _d = _DONEM_DESEN.search(metin)
            if _d and _d.group(1) != kayit[4]:
                continue
        kuyruk.append((yol, sebep))
    # MIRAS LISTESINDE OLMAYAN BOZUK SAYFA ONCE.
    #
    # O sayfa korumanin tolere ETMEDIGI sayfadir, yani CI'i kirmizi
    # tutan sayfadir. Miras sayfalari zaten tolere ediliyor; onlari
    # onden gecirmek, kirmizi kosuyu bir dilim daha beklettirir.
    #
    # Ikincil anahtar dosya adi: ayni oncelikte duzen degismiyor.
    kuyruk.sort(key=lambda p: (p[0].name in miras, p[0].name))
    return kuyruk


#: %100'u asan AZALIS deseni. ARTIS tarafi BU KURALIN KONUSU DEGIL:
#: %500 ARTIS pekala olabilir (dusuk tabandan kata cikis), ama %500
#: AZALIS olamaz -- azalisin alt siniri %100'dur.
_ANLAMSIZ_YUZDE = re.compile(
    r'%([0-9][0-9.,]*)\s*(azal|geril|düş|daral)',
    re.IGNORECASE)


def _anlamsiz_yuzde(metin: str, ozet_dahil: bool = False) -> bool:
    """Sayfa, %100'u asan bir AZALIS yuzdesi tasiyor mu?

    GOC KUYRUGUNA BAGLI DEGIL -- OLCULDU VE CALISMIYOR.

    Bir sure `goc_kuyrugu`na uclncu sebep olarak bagliydi. Uretimde
    olculdu (kosu #117): kuyruk 145 sayfa buldu, TAZELENEN 0.
    Sebep, tazelemenin "sifir MODEL cagrisi" yapmasi ama AGDAN VERI
    CEKMESI: kaynak uretim adiminda zaten tukenmisti (HTTP 429) ve
    kesici sekiz redden sonra acildi.

    Son bes bilanco kosusunda goc adiminin tazeledigi TOPLAM sayfa:
    1 (#115). Yani ~0,2 sayfa/kosu. 145 sayfa bu hizla ~725 kosu,
    yani YILLAR. Kuyruk tukenmez; ustelik her kosuda sekiz istegi
    kapali kaynaga harcar ve kaynak butcesi PAYLASIMLI -- 109
    sirketin hic sayfasi yokken onlarin onune gecemez.

    BU SONUC 2026-11-23'TE GECERSIZ KALDI -- ENGEL KALKTI.
    Yukaridaki olcum DOGRUYDU ama sebebi bir doga kanunu degil,
    BIZIM ordugumuz bir duvardi: tazeleme agdan veri cekiyordu
    cunku ayni veri kosu icinde ikinci kez isteniyordu.
    `bilanco_defteri` o ikinci istegi kaldirdi; defterden okunan
    sirkette tazeleme SIFIR ag istegi yapiyor. Olculdu (kosu #123):
    "2026-3-ceyrek-surgy yenilendi / defterden okunan: 1 şirket".

    Islev artik HEM olcum araci HEM kuyruk olcutu: `goc_kuyrugu`
    ucuncu sebep olarak bunu da sayiyor.

    IKI OLCUT, IKI DUZELTICI -- `ozet_dahil` BUNUN ICIN
    ---------------------------------------------------
    Denetleyen, DUZELTENIN olcutunu kullanmali:

      ozet_dahil=False  -> TAZELEMENIN duzeltebildigi yer.
                           `sayfa_tazele` sifir model cagrisi yapiyor,
                           AI ozetini sayfadan OKUYUP yeniden
                           kullaniyor. Ozetteki sayiyi duzeltemez,
                           o yuzden ozet olcute girmiyor -- girse
                           kuyruk hic tukenmezdi.
      ozet_dahil=True   -> YENIDEN URETIMIN duzeltebildigi yer.
                           `uret_bilanco_sayfa --anlamsiz-yuzde`
                           sayfayi bastan yaziyor ve yeni bir model
                           cagrisi yapiyor; ozet dahil her sey
                           duzeliyor. Olcut daha dar olsaydi,
                           yalnizca ozette hatasi olan 24 sayfa
                           HICBIR duzelticinin gorus alanina
                           girmezdi.

    BINLIK AYRACI NOKTA OLABILIYOR ("%1.897,5"), bu yuzden desen
    sayiyi BUTUN OLARAK yakaliyor ve esik Python'da uygulaniyor.

    ILK YAZIM BUNU IDDIA EDIP YAPMIYORDU. Desen, yuzde
    isaretinden hemen sonra UC HANE bekliyordu, yani
    "%1.897,5" dizgisinde `1` tek haneli oldugu icin HIC
    ESLESMIYORDU -- docstring'in ornek olarak verdigi degerin ta
    kendisi. Birim sinamasi yakaladi; aksi halde kural "calisiyor"
    gorunup en buyuk degerleri kaciracakti. Ayni ders bu depoda
    yazili: yorum iddia eder, akis uygulamaz.

    ARTIS TARAFI KONUMUZ DEGIL: %500 ARTIS olabilir (dusuk tabandan
    kata cikis), ama %500 AZALIS olamaz -- azalisin alt siniri
    %100'dur. Tam %100 de MESRU: deger sifira inmistir.
    """
    # YALNIZCA TAZELEMENIN YENIDEN URETTIGI BOLUMLERE BAKILIYOR.
    #
    # `sayfa_tazele` SIFIR MODEL CAGRISI yapiyor: AI ozetini
    # sayfadan OKUYUP yeniden kullaniyor, YENIDEN YAZMIYOR. Yani
    # yaniltici yuzde "## Ozet" icindeyse tazeleme onu DUZELTEMEZ.
    #
    # OLCULDU (2026-11-21), 220 sayfanin dagilimi:
    #
    #     yalnizca deterministik bolumde : 107   tazeleme duzeltir
    #     ikisinde birden                :  89   deterministik yani duzelir
    #     yalnizca AI ozetinde           :  24   TAZELEME DUZELTEMEZ
    #
    # Ozeti de saysaydik o 24 sayfa (ve ozet yani duzelmeyen 89)
    # HER KOSUDA denenip HER KOSUDA ayni halde kalirdi: kuyruk asla
    # tukenmez ve kosu basina 60 sayfalik butceyi kalici olarak
    # yerdi -- tamamlanabilen bolum gocunu da ac birakarak.
    #
    # Bu, bu dosyanin iki ayri yerinde zaten belgelenen kural:
    # ONARILAMAYAN SAYFA KUYRUKTA DURMAZ. Ozet metnini duzeltmek
    # tazeleme degil YENIDEN URETIM isi ve AI kotasina bagli; bu
    # kuyrugun konusu degil.
    # ON BILGI DE CIKARILIYOR -- OZETTEN TURETILMIS KOPYA.
    #
    # OLCULDU: bir sayfa GERCEKTEN tazelendi ve olcut HALA True
    # donuyordu. Sebep, ayni cumlenin IKI kez gecmesiydi:
    #
    #     konum 331  ->  on bilgideki `aciklama` alani (kirpilmis)
    #     konum 905  ->  "## Ozet" bolumu
    #
    # On bilgi ozetten TURETILIYOR, yani ozet yeniden yazilmadikca
    # o da degismiyor. Yalnizca "## Ozet"i cikarmak, sayfayi
    # kuyrukta BIRAKIYORDU -- tam olarak onlemeye calistigim
    # tukenmeyen kuyruk.
    #
    # DERS: "kirptim" demek yetmiyor; kirpmadan SONRA gercekten
    # dustugunu olcmek gerekiyor. Kuru kosu bunu gostermedi, ancak
    # GERCEK tazeleme gosterdi.
    if metin.startswith("---"):
        _k = metin.find(chr(10) + "---", 3)
        if _k > 0:
            metin = metin[_k + 4:]
    if not ozet_dahil:
        _i = metin.find("## Özet")
        if _i >= 0:
            _j = metin.find(chr(10) + "## ", _i + 5)
            metin = metin[:_i] + (metin[_j:] if _j > 0 else "")
    for ham, _fiil in _ANLAMSIZ_YUZDE.findall(metin):
        try:
            if float(ham.replace(".", "").replace(",", ".")) > 100:
                return True
        except ValueError:
            continue
    return False


def goc_kuyrugu(defter: dict, baglam: dict | None = None) -> list:
    """GUNCEL BICIMDE OLMAYAN sayfalar -- iki sebep, tek kuyruk.

    Sebepler: "son dort donem" bolumunun yoklugu ve girdileri
    sayfada duran bir TURETILMIS kalemin satirinin yoklugu. Olcum
    ve gerekce `sayfa` dongusunun icinde yazili.

    NEDEN ONARIM KUYRUGUNDAN AYRI
    -----------------------------
    `bilanco_denetim.onarim_gereken` iki isi birden yapiyor: onarim
    kuyrugunu besliyor VE `site/test_bilanco_sayfa_saglam.py`
    korumasini besliyor. Yeni bolumu oraya bir "eksiklik" olarak
    eklemek, var olan 275 sayfayi BIR ANDA bozuk ilan eder ve CI
    kirmiziya doner -- yani site dagitilmaz.

    Bolumun yoklugu bir KUSUR degil, bir GOC. Ayni ayrim kumulatif
    -> ceyreklik gocunde de yapilmisti (`kumulatif_temizle`).

    Kuyruk tazelendikce KISALIYOR; bitince adim kendiliginden
    etkisiz hale geliyor ve hicbir sey yapmadan doner.

    ONARILAMAYANLAR AYNI OLCUTLE ELENIYOR: sakli yorumu olmayan ya
    da donemi ozetin doneminden farkli olan sayfa yeniden
    kurulamiyor. Kuyrukta tutmak, her kosuda denenip her kosuda
    atlanan bir kalem demek -- kuyruk asla tukenmez.
    """
    kuyruk = []
    for yol in sorted(U.SITE.glob("*.md")):
        metin = yol.read_text(encoding="utf-8")
        if not bd.bilanco_sayfasi(metin):
            continue
        # IKI GOC SEBEBI, TEK KUYRUK.
        #
        # Baslangicta olcut yalnizca "son dort donem bolumu yok"tu.
        # OLCULDU (2026-11-01): o olcut 326 sayfanin 169'unu goruyor;
        # bolumu OLAN 157 sayfa hicbir kuyruga girmiyor ve bunlarin
        # 141'i, girdileri sayfada DURAN bir turetilmis kalemi
        # (serbest nakit akisi) gostermiyor.
        #
        # Yani bolum gocu tamamlandiginda adim kendini kapatacak ve
        # 141 sayfa eksik satirla kalacakti. Kuyruk bu yuzden
        # "GUNCEL BICIMDE OLMAYAN sayfa" olcutune genisliyor.
        #
        # OLCUT URETICIDEN: hangi kalemin turetilmis oldugu
        # `U.turetilmis_kalemler` ile `oranlar.Donem`in kendi
        # yapisindan okunuyor. Besinci bir turetme eklendigi gun bu
        # kuyruk onu kendiliginden kapsiyor.
        _eksik = []
        if U.SERI_BASLIGI not in metin:
            _eksik.append("son dört dönem bölümü yok")
        # DORDUNCU SEBEP: SERI BASLIGI YER TUTUCU.
        #
        # Bolum VAR ama kolonlari "-0 dönem | -1 dönem" diyor. Okur
        # icin anlamsiz ve sayfa saglik korumasi onu "donem etiketi
        # celiskili" diye dusuruyor -- kosu #124 bu yuzden KIRMIZI
        # dondu (2026-11-24).
        #
        # Uretici artik boyle bir baslik yazmiyor; kok sebep
        # `bilanco_ag._tablo` kolon hizalamasinda duzeltildi. Ama
        # YAYINDAKI sayfa hicbir kuyruga girmiyordu: bolumu VAR
        # (birinci olcut gormuyor) ve yuzdeleri duzgun (ucuncu olcut
        # gormuyor). Kurali sikilastirmak yayindaki icerigi
        # temizlemez -- bu depoda yazili bir kusur sinifi.
        #
        # TUKENIYOR: defter artik `_seri_bitis` tasimayan kaydi
        # sunmuyor, yani tazeleme bu sirket icin aga cikip duzeltilmis
        # ayristiriciyla gercek tarihleri aliyor. Olculdu: yayinda
        # boyle TEK sayfa var.
        if U.seri_yer_tutuculu(metin):
            _eksik.append("seri başlığı yer tutucu")
        _eksik += [f"{a} satırı yok" for a in U.eksik_turetilmis(metin)]
        # UCUNCU SEBEP: ISARET DEGISIMINDE ANLAMSIZ YUZDE.
        #
        # BIR KEZ BAGLANDI, GERI ALINDI, SIMDI YENIDEN BAGLANIYOR --
        # ve aradaki fark olculdu.
        #
        # 2026-11-21: baglandi. Uretimde cokmedi, HICBIR SEY YAPMADI:
        # kosu #117'de kuyruk 145 sayfa buldu, TAZELENEN 0. Sebep
        # tazelemenin agdan veri cekmesi ve kaynagin ayni kosuda
        # zaten tukenmis olmasiydi (HTTP 429). Geri alindi; gerekce
        # "verim ~0,2 sayfa/kosu, kuyruk tukenmez" idi ve dogruydu.
        #
        # 2026-11-23: engel kalkti. `bilanco_defteri` ayni kosudaki
        # ikinci cekimi ortadan kaldirdi; `sayfa_tazele` defterden
        # okuyor ve defter kapsamindaki sirkette SIFIR ag istegi
        # yapiyor. Kosu #123 bunu gosterdi:
        #
        #     2026-3-ceyrek-surgy yenilendi
        #     tazelenen 1, atlanan 0
        #     defterden okunan: 1 şirket
        #
        # Yani olcum dogruydu, SONUCU eskidi. "Verim sifir" bir doga
        # kanunu degilse, verimi sifirlayan seyi kaldirmak da bir
        # secenektir.
        #
        # OLCUT OZETI DISLIYOR (`ozet_dahil` varsayilan False):
        # tazeleme AI ozetini yeniden YAZMIYOR, sayfadan okuyup
        # yeniden kullaniyor. Ozet de sayilsaydi, yalnizca ozette
        # hatasi olan sayfalar her kosuda denenip her kosuda ayni
        # halde kalirdi -- tukenmeyen kuyruk, bu dosyanin iki ayri
        # yerinde yazili kuralin ihlali.
        if _anlamsiz_yuzde(metin):
            _eksik.append("işaret değişiminde anlamsız yüzde")
        k = _KOD_DESEN.search(metin)
        if not k:
            continue
        if baglam is not None:
            kayit = baglam.get(k.group(1).upper())
            if not kayit:
                continue
            _d = _DONEM_DESEN.search(metin)
            if _d and _d.group(1) != kayit[4]:
                continue
            # KIYASSIZ YAZILMIS SAYFA, MEDYAN GELDIGINDE TAMAMLANIR.
            #
            # `kiyas_kumesi` donem etiketini nobet defterinden de
            # alabiliyor; o donemin kiyas grubu henuz yoksa sayfa
            # BILEREK kiyas bolumu olmadan yaziliyor (gerekcesi
            # `uret_bilanco_sayfa` icinde). Ama sektor tazelenip
            # medyan OLUSTUGUNDA o sayfaya bir daha dokunan hicbir
            # sey yoktu: `yayimlanmis` kontrolu onu "guncel"
            # sayiyor, onarim kuyrugu kiyas yoklugunu kusur
            # saymiyor (hakli olarak -- kiyassiz sayfa mesru).
            #
            # Yani sayfa kalici olarak kiyassiz kalirdi. Bu, bugun
            # iki kez duzeltilen kusurun aynisi: mekanizma eklendi,
            # onu besleyen kural yazilmadi.
            #
            # OLCUT MEDYANIN VARLIGI: yoksa eklenecek bir sey yok ve
            # sayfa kuyruga GIRMIYOR -- yoksa her kosuda denenip her
            # kosuda ayni sonucu veren bir kalem olurdu.
            if U.KIYAS_BASLIGI not in metin and kayit[2]:
                _eksik.append("sektör karşılaştırması eklenebilir")
        if not _eksik:
            continue
        # SEBEP OLCULEN SEBEP -- sabit metin DEGIL.
        #
        # Onceki hali her kalem icin "son dort donem bolumu yok"
        # yaziyordu. Olcut genisledikten sonra bu YANLIS bir teshis
        # olurdu: bolumu olan ama satiri eksik sayfa icin gunluk
        # var olan bir bolumu yok gosterirdi. Yanlis teshis, dogru
        # teshisten daha pahali.
        kuyruk.append((yol, _eksik))
    return kuyruk


#: DEGISIM TABLOSUNDAKI anlamsiz hucre: `| Net kâr | -%282,7 |`.
#:
#: MEVCUT OLCUT BUNU GORMUYORDU -- OLCULDU (2026-11-26).
#: `_ANLAMSIZ_YUZDE` deseni yuzdeden sonra bir FIIL bekliyor
#: (`azal|geril|düş|daral`), yani yalnizca DUZYAZI bicimini
#: yakaliyor. Tablo hucresinde fiil yok.
#:
#: Olcum, `_anlamsiz_yuzde`nin iddiasiyla yaptigi arasindaki farki
#: gosterdi -- docstring "sayfa %100'u asan bir AZALIS yuzdesi
#: tasiyor mu" diyor:
#:
#:     duzyazi biciminde (gorulen)      :  78 sayfa
#:     DEGISIM TABLOSUNDA               : 182 sayfa, 299 hucre
#:     tabloda var, olcut GORMUYOR      : 112 sayfa
#:
#: Yani kusurun ucte ikisi olculmuyordu. Bu depoda "yorum iddia
#: eder, akis uygulamaz" diye yazili kusur sinifi.
_ANLAMSIZ_HUCRE = re.compile(r"\|\s*-%([0-9][0-9.]*,[0-9]+)\s*\|")


def _hucre_anlamsiz(satir: str) -> bool:
    """Tablo satiri %100'u asan bir AZALIS tasiyor mu?

    Esik `_anlamsiz_yuzde` ile AYNI ve ayni gerekceye dayaniyor:
    azalisin alt siniri %100'dur, tam %100 mesrudur (deger sifira
    inmistir).
    """
    for ham in _ANLAMSIZ_HUCRE.findall(satir):
        try:
            if float(ham.replace(".", "").replace(",", ".")) > 100:
                return True
        except ValueError:
            continue
    return False


#: AI OZETINDEKI anlamsiz yuzde belirteci: isaret + yuzde + bosluk,
#: ardindan bir AZALIS fiili. Fiil TUKETILMIYOR (ileriye bakis), yani
#: yalnizca SAYI dusuyor, cumle oldugu gibi kaliyor.
_OZET_YUZDE = re.compile(
    r"[-−]?%([0-9][0-9.,]*)\s*(?=(?:azal|geril|düş|daral))")

#: Guvensiz baglam: SAYISAL SIRALAMA. Silmek bagi koparir.
#:
#: OLCULDU (2026-11-28), 59 gecisin 10'u boyle:
#:
#:     "FAVÖK ve net kârda sırasıyla %61,2, %61,0 ve %190,9
#:      düşüşe neden olarak"
#:
#: Ucuncu sayiyi silmek "... ve düşüşe neden olarak" biraktiriyor:
#: uc ozne, iki sayi -- hem dilbilgisi hem esleme bozuluyor.
#: Bu baglamda DOKUNULMUYOR.
_SIRALAMA_IZI = 48


def _ozet_yuzdesi_guvenli(metin: str, bas: int) -> bool:
    """Bu konumdaki yuzdeyi silmek cumleyi bozar mi?

    Olcut, sayinin SAYISAL BIR SIRALAMANIN parcasi olup olmadigi:
    hemen oncesinde "ve" ya da "," var VE yakin gecmiste baska bir
    yuzde geciyor; ya da "sirasiyla" sozcugu var.
    """
    onu = metin[max(0, bas - _SIRALAMA_IZI):bas]
    if "sırasıyla" in onu:
        return False
    return not (onu.rstrip().endswith(("ve", ",")) and "%" in onu)


def anlamsiz_yuzdeyi_dus(metin: str) -> tuple[str, int]:
    """AI ozetindeki ANLAMSIZ yuzde sayisini siler. (yeni metin, sayi).

    NEDEN CUMLE DEGIL SAYI
    ----------------------
    `anlamsiz_satirlari_kirp` deterministik bolumleri onariyor ama
    `## Özet` ve ondan TURETILMIS `ozet:` on bilgi alanina
    bilerek DOKUNMUYOR: bir cumleyi kesmek dilbilgisini bozar.

    OLCULDU (2026-11-28): o karar 31 sayfayi onarilmamis birakti ve
    17'sinde yanlis sayi ON BILGIDEKI `ozet:` alanindaydi -- yani
    listelerde, arama sonucunda ve meta aciklamada GORUNUYOR.

    Yeniden uretim cozum olurdu ama eski ceyrek sayfasinin verisi
    elimizde yok; yuzdeden tersine cevirip onceki seviyeyi
    TURETMEK ise yuvarlanmis bir sayidan olculmus deger uydurmak
    olurdu.

    COZUM EN KUCUK DOGRU MUDAHALE: yalnizca SAYI dusuyor, cumle
    kaliyor.

        "net kârın %164,9 gerilemesine paralel olarak"
     -> "net kârın gerilemesine paralel olarak"

    Kalan cumle DILBILGISEL ve DOGRU: net kâr gerçekten geriledi
    (kardan zarara gecti). Dusen tek sey ANLAMSIZ olan buyukluk --
    azalisin alt siniri %100'dur.

    YON KESIN BILINIYOR. Yayimlanmis her >%100 azalis ESKI koddan
    geliyor ve o kod yalnizca "kardan zarara" yonunde hesapliyordu
    (`oranlar._yuzde_degisim` docstring'i: "zarardan kara ->
    hesaplanmiyordu DOGRU / kardan zarara -> HESAPLANIYORDU
    YANLIS"). Yani cumlenin "geriledi" demesi dogru.

    SIRALAMA BAGLAMINDA DOKUNULMUYOR -- gerekcesi `_SIRALAMA_IZI`
    uzerinde. Olculdu: 59 gecisin 49'u guvenli, 10'u siralama.
    Guvenli olmayan 10 gecis 6 sayfada; 3 sayfa YALNIZCA onlardan
    olusuyor ve bu onaricidan etkilenmiyor. Sayi burada yazili,
    kapatilmis gibi yapilmiyor.
    """
    cikti = []
    son = 0
    dusen = 0
    for mm in _OZET_YUZDE.finditer(metin):
        try:
            if float(mm.group(1).replace(".", "").replace(",", ".")) <= 100:
                continue
        except ValueError:
            continue
        if not _ozet_yuzdesi_guvenli(metin, mm.start()):
            continue
        cikti.append(metin[son:mm.start()])
        son = mm.end()
        dusen += 1
    # ESDEGER MUTANT: bu erken donus bir OPTIMIZASYON.
    # Kaldirildiginda 710 gercek sayfada cikti BIREBIR AYNI
    # (49 sayi, ayni sha256) -- sinama boslugu DEGIL.
    # Ayni not `anlamsiz_satirlari_kirp` icinde de var.
    if not dusen:
        return metin, 0
    cikti.append(metin[son:])
    return "".join(cikti), dusen


def anlamsiz_satirlari_kirp(metin: str) -> tuple[str, int]:
    """Uretici bugun BASMAYACAGI satirlari siler. (yeni metin, sayi).

    NEDEN KIRPMA, YENIDEN KURMA DEGIL
    ---------------------------------
    Yayinda yuzlerce bilanco sayfasi %100'u asan bir AZALIS yuzdesi
    tasiyor ("Net kâr reel olarak -%282,7 geriledi",
    "| Net kâr | -%282,7 |"). Uretici bunu 2026-11-21'de duzeltti;
    ama sayfalarin cogu ESKI ceyrege ait ve her iki onarici da eski
    donem sayfasini disliyor -- `sayfa_tazele` govdeyi BASTAN
    kuruyor, bu da o donemin sektor medyanini gerektiriyor ve
    elimizde yok.

    ONCE YANLIS VARSAYDIM: sayfanin dogru halinde yuzde yerine
    ONCEKI SEVIYE yazdigini sanmistim ("önce -1,12 milyar TL") ve
    onu getirmek icin kaynaktan eski ceyregi cekmek gerekiyordu.
    OLCTUM VE YANLISTI -- o sunum MOBIL beslemeye ait. Web
    ureticisi satiri HIC YAZMIYOR:

        uret_bilanco_sayfa.govde_kur:  if y is not None: satir.append(..)
        one_cikan.bulgular:            if y is not None and ..: cikti.append

    Kanit, ayni sirketin iki sayfasi (A1CAP):

        2026-2-ceyrek   | Faaliyet kârı | -%102,1 |  | Net kâr | -%282,7 |
        2026-3-ceyrek   iki satir da YOK -- isaret yine degisik

    Yani "dogru deger" bir sayi degil, SATIRIN OLMAMASI. Onarim
    hicbir veri gerektirmiyor: ag istegi YOK, model cagrisi YOK.

    OLCUT BIR TEOREM, SEZGI DEGIL
    -----------------------------
    `oranlar._yuzde_degisim` isaret degisiminde ya da taban pozitif
    degilken None donuyor. %100'u asan bir AZALIS her zaman bu
    kumeye dusuyor:

        yeni - eski < -|eski|
        eski > 0  ->  yeni < 0           yani ISARET DEGISTI
        eski <= 0 ->  zaten None doner

    Yani "azalis > %100" ile "uretici basmaz" AYNI KUME.

    IKI BICIM, IKI YER
    ------------------
    Duzyazi (`-%282,7 geriledi`) ve tablo hucresi
    (`| Net kâr | -%282,7 |`). Ikincisini mevcut olcut GORMUYORDU;
    olcum `_ANLAMSIZ_HUCRE` uzerinde yazili.

    TABLO TARAMASI YALNIZCA DEGISIM BOLUMUNDE. `-%150,0` ORAN
    tablosunda MESRU (kucuk ozkaynakta buyuk zarar). Sayfa genelinde
    aramak o mesru oranlari kirpardi.

    OZETE DOKUNULMUYOR
    ------------------
    `## Özet` AI metni; bir cumleyi kesmek dilbilgisini bozar ve
    kalan metnin iddiasini degistirir. Ozetteki sayi ancak yeniden
    uretimle duzelir.

    BOS KALAN TABLO BOLUMU SILINIYOR -- URETICI DE OYLE YAPIYOR
    (`if satir:`). Basligi ve bos govdeyi birakmak, uretilmis bir
    sayfada ASLA olusmayacak bir bicim uretirdi.
    """
    nl = chr(10)
    cikti: list[str] = []
    kirpilan = 0
    ozette = False
    degisimde = False
    # ON BILGIYE DOKUNULMUYOR -- OLCULDU, YAKIN KACIS.
    #
    # Ilk yazim ozeti yalnizca `## Özet` basligiyla koruyordu.
    # Ama on bilgideki `ozet:` alani AI metninden TURETILMIS bir
    # kopya ve hicbir `## ` basligindan ONCE geliyor, yani o
    # koruma onu kapsamiyordu. Butun sayfalarda kuru kosu 18
    # sayfada `ozet:` SATIRININ SILINECEGINI gosterdi -- yani
    # on bilgi bozulacakti.
    #
    # `_anlamsiz_yuzde` on bilgiyi kendisi kirpiyor ama bu
    # onarici ona TEK SATIR veriyor, yani o koruma devreye
    # girmiyordu. Sinir burada acikca yonetiliyor.
    on_bilgi = False
    for sira, satir in enumerate(metin.split(nl)):
        if satir.rstrip() == "---":
            # Ilk `---` on bilgiyi acar, ikincisi kapatir.
            if sira == 0:
                on_bilgi = True
                cikti.append(satir)
                continue
            if on_bilgi:
                on_bilgi = False
                cikti.append(satir)
                continue
        if on_bilgi:
            cikti.append(satir)
            continue
        if satir.startswith("## "):
            ozette = satir.strip() == U.OZET_BASLIGI
            degisimde = U.DEGISIM_BASLIGI in satir
        if ozette:
            cikti.append(satir)
            continue
        if _anlamsiz_yuzde(satir, ozet_dahil=True):
            kirpilan += 1
            continue
        if degisimde and satir.startswith("|") and _hucre_anlamsiz(satir):
            kirpilan += 1
            continue
        cikti.append(satir)
    # ESDEGER MUTANT UYARISI -- OLCULDU (2026-11-26).
    #
    # Bu erken donus bir OPTIMIZASYON, koruma degil:
    # `_bos_tablolari_at` dokunulmamis metni aynen yeniden
    # kuruyor. Kaldirildiginda 710 gercek sayfada cikti
    # BIREBIR AYNI (360 satir, ayni sha256). Yani bu satiri
    # silen mutasyon sinamayi YESIL birakiyor ve bu bir
    # sinama BOSLUGU DEGIL -- mutant davranisi degistirmiyor.
    #
    # Satir NIYETI yazdigi icin duruyor: dokunulmayan sayfa
    # yeniden birlestirilmesin. Ayni desen `kaynak/bundesbank.py`
    # icinde de belgelenmis.
    if not kirpilan:
        return metin, 0
    return _bos_tablolari_at(nl.join(cikti)), kirpilan


#: "Öne çıkan ölçümler" maddesi -> tablodaki kalem etiketi.
_MADDE_KALEMI = re.compile(
    r"^- (Hasılat|Net kâr) reel olarak (-?%)([\d.]+(?:,\d+)?) ")


def karsilastirilamaz_maddeyi_kirp(metin: str) -> tuple[str, int]:
    """Tablonun "karşılaştırılamaz" dedigi kalemin maddesini siler.

    OLCULDU (2026-12-27): `one_cikan.bulgular` tablonun kuralini
    (`oranlar.karsilastirilamaz_mi`) tasimiyordu; 73 sayfada tablo
    "| Net kâr | karşılaştırılamaz |" derken madde "Net kâr reel
    olarak %17580,0 arttı" diyordu (DGATE). Uretici duzeldi; bu,
    YAYINDAKI sayfalar icin. Veri gerekmiyor -- ayni sayfanin kendi
    tablosu ya da maddenin kendi sayisi yetiyor:

      * tablo satiri "karşılaştırılamaz"  -> madde gider;
      * maddedeki yuzde > KARSILASTIRILAMAZ_YUZDE -> tanim geregi
        ayni kume (eski bicimli sayfada tablo hucresi sayi olabilir).

    Bos kalan alt baslik ("**Dikkat gerektirenler**") ve tamamen
    bos kalan bolum de gidiyor: uretici bulgusuz bolumu YAZMIYOR
    (`one_cikan.markdown` bos liste doner).
    """
    import oranlar                                    # noqa: PLC0415
    nl = chr(10)
    satirlar = metin.split(nl)
    kapali = set()
    degisimde = False
    for s in satirlar:
        if s.startswith("## "):
            degisimde = U.DEGISIM_BASLIGI in s
        elif degisimde and s.startswith("|"):
            h = [x.strip() for x in s.strip().strip("|").split("|")]
            if len(h) >= 2 and h[1] == "karşılaştırılamaz":
                kapali.add(h[0])
    cikti, kirpilan, bolumde = [], 0, False
    for s in satirlar:
        if s.startswith("## "):
            bolumde = s.strip() == "## Öne çıkan ölçümler"
        m = _MADDE_KALEMI.match(s) if bolumde else None
        if m:
            y = float(m.group(3).replace(".", "").replace(",", "."))
            if m.group(1) in kapali or y > oranlar.KARSILASTIRILAMAZ_YUZDE:
                kirpilan += 1
                continue
        cikti.append(s)
    if not kirpilan:
        return metin, 0
    return _bos_maddeleri_at(nl.join(cikti)), kirpilan


def _bos_maddeleri_at(metin: str) -> str:
    """Maddesi kalmayan alt basligi ve bolumu siler."""
    nl = chr(10)
    bas = metin.find(nl + "## Öne çıkan ölçümler" + nl)
    if bas < 0:
        return metin
    son = metin.find(nl + "## ", bas + 1)
    son = len(metin) if son < 0 else son
    govde = metin[bas:son].split(nl)
    # Yalnizca bos alt baslik ve ONU IZLEYEN bos satirlar gidiyor;
    # sayfanin geri kalan bos satir duzenine dokunulmuyor (kirpilan
    # sayfa uretilen sayfadan ancak silinen satirlarla ayrilsin).
    temiz, atla = [], False
    for i, s in enumerate(govde):
        if atla and not s.strip():
            continue
        atla = False
        if s.startswith("**") and s.endswith("**"):
            j = i + 1
            while j < len(govde) and not govde[j].strip():
                j += 1
            if j >= len(govde) or not govde[j].startswith("- "):
                atla = True
                continue
        temiz.append(s)
    if not any(s.startswith("- ") for s in temiz):
        return metin[:bas] + metin[son:]
    return metin[:bas] + nl.join(temiz) + metin[son:]


#: Ozette %1000 ustu DEGISIM: sayi + bosluk + degisim fiili. Fiil
#: TUKETILMIYOR (ileriye bakis) -- yalnizca SAYI dusuyor.
_BUYUK_DEGISIM = re.compile(
    r"[-−–]?%(\d[\d.]*(?:,\d+)?)\s+"
    r"(?=(?:art|yüksel|azal|geril|düş|daral|değiş|büyü))")


def buyuk_degisimi_onar(metin: str) -> tuple[str, int]:
    """%1000 ustu degisimi uretecinin BUGUN yazdigi bicime getirir.

    OLCULDU (2026-12-30): yeniden uretim kuyrugundaki 76 sayfanin
    74'u ESKI CEYREK sayfasiydi ve yeniden uretim yalnizca sirketin
    SON donemini yazar -- bu sayfalar hicbir gece islenmeyecekti.
    57'sinin degisim tablosunda %1000 ustu hucre vardi (ADGYO
    "Yatırım harcaması | %92112,5"), 23'unun ozetinde ayni buyukluk
    ("brüt kârın %2781,7 yükselmesine").

    Iki onarim, ikisi de VERI GEREKTIRMIYOR:

      * degisim tablosu hucresi > KARSILASTIRILAMAZ_YUZDE ->
        "karşılaştırılamaz" (uretici `karsilastirilamaz_mi` ile
        AYNISINI yaziyor; %1000 ustu tanim geregi o kumede);
      * ozette o buyuklukteki DEGISIM sayisi duser, cumle kalir
        ("brüt kârın yükselmesine") -- `anlamsiz_yuzdeyi_dus` ile
        ayni ilke ve ayni siralama korumasi. Yon dogru: iki deger
        de pozitifken hesaplanan bir yuzde, isaretini tasiyor.

    SEVIYEYE DOKUNULMUYOR: sektor tablosundaki ya da "marj" ile
    anilan yuzde degisim degil (`U._seviye_mi`).
    """
    import oranlar                                    # noqa: PLC0415
    esik = oranlar.KARSILASTIRILAMAZ_YUZDE
    nl = chr(10)
    satirlar, n, degisimde = [], 0, False
    for s in metin.split(nl):
        if s.startswith("## "):
            degisimde = U.DEGISIM_BASLIGI in s
        elif degisimde and s.startswith("|"):
            h = s.strip().strip("|").split("|")
            if len(h) == 2:
                m = re.fullmatch(r"\s*-?%([\d.]+(?:,\d+)?)\s*", h[1])
                if m and float(m.group(1).replace(".", "")
                               .replace(",", ".")) > esik:
                    s = f"| {h[0].strip()} | karşılaştırılamaz |"
                    n += 1
        satirlar.append(s)
    metin = nl.join(satirlar)
    seviye = U._seviye_degerleri(metin)
    cikti, son = [], 0
    for mm in _BUYUK_DEGISIM.finditer(metin):
        try:
            v = float(mm.group(1).replace(".", "").replace(",", "."))
        except ValueError:
            continue
        if v <= esik or U._seviye_mi(metin, mm, seviye):
            continue
        if not _ozet_yuzdesi_guvenli(metin, mm.start()):
            continue
        cikti.append(metin[son:mm.start()])
        son = mm.end()
        n += 1
    if son:
        cikti.append(metin[son:])
        metin = "".join(cikti)
    return metin, n


#: Konum tablosunda marj olan satirlar.
_MARJ_SATIRLARI = ("Brüt kâr marjı", "Net kâr marjı")


def anlamsiz_marji_at(metin: str) -> tuple[str, int]:
    """Konum tablosundan marj tavanini asan SIRKET satirini siler.

    OLCULDU (2026-12-31): 13 sayfa "Net kâr marjı | %12583,9" gibi
    bir satir tasiyordu (METRO, GOZDE -%197183,3). Uretec artik bu
    orani hic yazmiyor (`oranlar.marj_anlamli`) ve oran olmayinca
    satir tablodan dusuyor -- onarim ayni bicimi uretiyor: satir
    silinir, hucre doldurulmaz. Veri gerektirmiyor; esik uretecle
    AYNI islevden.
    """
    nl = chr(10)
    satirlar = metin.split(nl)
    bas = next((i for i, x in enumerate(satirlar)
                if x.strip() == U.KIYAS_BASLIGI), None)
    if bas is None:
        bas = son = -1
    else:
        son = next((i for i in range(bas + 1, len(satirlar))
                    if satirlar[i].startswith("## ")), len(satirlar))
    n, tutulan = 0, []
    for i, s in enumerate(satirlar):
        if bas < i < son and s.startswith("|"):
            h = [x.strip() for x in s.strip().strip("|").split("|")]
            if len(h) >= 2 and h[0] in _MARJ_SATIRLARI:
                v = bilanco_yorum._metin_sayisi(h[1])
                if v is not None and not U.oranlar.marj_anlamli(v):
                    n += 1
                    continue
        if s.startswith("- Brüt marj ") and " puan " in s:
            # One cikan maddesi "(%8,9 → -%5100,0)": uretec artik
            # anlamsiz uc ile bu maddeyi KURMUYOR (`one_cikan._marj`).
            # GUNDG 2026 Q2 tasiyordu.
            uc = re.findall(r"\(([^()→]+)→([^()]+)\)", s)
            # Okunamayan uc SILME GEREKCESI DEGIL: yalnizca okunup
            # tavani astigi gorulen deger.
            vs = [bilanco_yorum._metin_sayisi(x.strip())
                  for x in (uc[-1] if uc else ())]
            if any(v is not None and not U.oranlar.marj_anlamli(v)
                   for v in vs):
                n += 1
                continue
        tutulan.append(s)
    if not n:
        return metin, 0
    return _bos_maddeleri_at(nl.join(tutulan)), n


def _bos_tablolari_at(metin: str) -> str:
    """Govdesi kalmayan tablo bolumunu basligiyla birlikte siler."""
    nl = chr(10)
    bloklar = metin.split(nl + "## ")
    tutulan = [bloklar[0]]
    for blok in bloklar[1:]:
        gov = blok.split(nl)
        # VERI SATIRLARI AYIRACTAN SONRA BASLIYOR.
        #
        # Ilk yazim butun `|` satirlarini veri sayiyordu ve
        # TABLO BASLIGI (`| Kalem | Reel değişim |`) de o
        # kumeye giriyordu; govdesi bosalmis tablo "dolu"
        # gorunup silinmiyordu. Sinama yakaladi.
        ayirac = next((i for i, x in enumerate(gov)
                       if x.lstrip().startswith("| ---")), None)
        if ayirac is None:
            tutulan.append(blok)
            continue
        veri = [x for x in gov[ayirac + 1:] if x.startswith("|")]
        if not veri:
            continue
        tutulan.append(blok)
    return (nl + "## ").join(tutulan)


#: Sayfanin KENDI oran tablosundaki satir adi -> `_oranlari` anahtari.
_ORAN_SATIRI = {"Brüt kâr marjı": "brut_marj", "Net kâr marjı": "net_marj",
                "Özkaynak kârlılığı": "roe", "Cari oran": "cari_oran",
                "Net borç / özkaynak": "borc_ozkaynak",
                # 2026-12-21 oncesi sayfalarin adi -- ayni oran.
                "Borç / özkaynak": "borc_ozkaynak"}
#: Cumle siniri: noktadan sonra BUYUK harf. "3. çeyrek" (kucuk harf)
#: ve "A.Ş. 2026" (rakam) bolunmuyor; ondalik virgul zaten nokta degil.
_CUMLE = re.compile(r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ])")
#: Ust sinir: oranin sayfadaki yuvarlanmis hali ile defterden yeniden
#: hesaplanan arasindaki fark. Yuzdeler bir ondalikla, katsayilar iki.
_YUVARLAMA = {"cari_oran": 0.006, "borc_ozkaynak": 0.006}


def sayfa_oranlari(metin: str) -> dict[str, float]:
    """Sayfanin 'Sektör içindeki konum' tablosundaki SIRKET oranlari."""
    cikti: dict[str, float] = {}
    for satir in metin.splitlines():
        h = [x.strip() for x in satir.strip().strip("|").split("|")]
        if len(h) >= 2 and h[0] in _ORAN_SATIRI:
            d = bilanco_yorum._metin_sayisi(h[1])
            if d is not None:
                cikti[_ORAN_SATIRI[h[0]]] = d
    return cikti


def sayfa_medyanlari(metin: str) -> dict[str, float]:
    """'Sektör içindeki konum' tablosundaki SEKTOR MEDYANI sutunu."""
    cikti: dict[str, float] = {}
    for satir in metin.splitlines():
        h = [x.strip() for x in satir.strip().strip("|").split("|")]
        if len(h) >= 3 and h[0] in _ORAN_SATIRI:
            d = bilanco_yorum._metin_sayisi(h[2])
            if d is not None:
                cikti[_ORAN_SATIRI[h[0]]] = d
    return cikti


def defter_sayfayla_uyumlu(sayfa: dict, defter: dict) -> bool:
    """Defterden hesaplanan oranlar sayfadakilerle AYNI donemi mi anlatiyor.

    Defter yeniden cekilir; sayfa eski bir cekimden kalmis olabilir
    (olculdu: AKSA sayfasi net kâr marji %7,1 diyor, bugunku defter
    3,14 veriyor). Uyusmuyorsa yon DOGRULANAMAZ -- dokunulmuyor.
    """
    ortak = [k for k in sayfa if k in defter]
    if len(ortak) < 2:
        return False
    return all(abs(sayfa[k] - defter[k]) <= _YUVARLAMA.get(k, 0.051)
               for k in ortak)


def oran_yonu_onar(metin: str, simdi: dict, once: dict
                   ) -> tuple[str, list[str]]:
    """Ozetten oran yonu VERIYLE CELISEN cumleleri siler.

    (yeni metin, silinen cumlelerin sebepleri). Dokunulmadiysa metin
    aynen ve liste bos.

    NEDEN CUMLE, SAYI DEGIL
    -----------------------
    `anlamsiz_yuzdeyi_dus` SAYIYI dusuruyor cunku orada kalan cumle
    dogru ("net kârın gerilemesine"). Burada yanlis olan FIIL: "net
    kâr marjı %4,9'a yükseldi" -- marj dustu. Fiili ters cevirmek
    cumlenin geri kalanini ("…tersine dönmesine yol açtı") yanlis
    birakir; yeniden yazmak elimizde olmayan bir model cagrisi.
    Yanlis bir iddia, eksik bir cumleden kotudur.

    YALNIZCA KANITLANAN SILINIYOR: yon veriyle celisiyor ya da gecis
    kendi icinde celisiyor. Onceki degeri olmadigi icin
    DOGRULANAMAYAN iddia kaliyor -- dogru olabilir; silmek olculmemis
    bir kusuru olculmus gibi islemek olurdu.

    BUTUN CUMLELER GIDECEKSE DOKUNULMUYOR: yorumsuz bilanco sayfasi
    yayimlanmiyor (`uret_bilanco_sayfa`), bunu bir onarici kendi
    basina degistirmemeli. Sebep yine donuyor, sayiliyor.

    ON BILGIDEKI `ozet:` AYNI ISLEVLE yeniden kuruluyor -- ama
    yalnizca bugunku hali o islevle uretilmis gibiyse (806 sayfanin
    801'i). Degilse sayfa atlanir: silinen cumle ozette kalirdi.
    """
    m = _ON_DESEN.match(metin)
    if not m:
        return metin, []
    govde = m.group(4)
    bas = govde.find(U.OZET_BASLIGI + "\n")
    if bas < 0:
        return metin, []
    ic_bas = bas + len(U.OZET_BASLIGI) + 1
    son = govde.find("\n## ", ic_bas)
    son = len(govde) if son < 0 else son
    paragraf = govde[ic_bas:son].strip()
    cumleler = _CUMLE.split(paragraf)
    tutulan, sebep = [], []
    for c in cumleler:
        # GOSTERIM YUVARLAMASININ ALTINDAKI DEGISIM YONSUZ SAYILIYOR:
        # sayfa "0,05 -> 0,05" gosterirken "düştü" demek kanitlanmis bir
        # yanlis degil (olculdu: HATSN).
        k = bilanco_yorum.oran_yonu_kusuru(
            c, simdi, once, pay={a: _YUVARLAMA.get(a, 0.051) for a in simdi})
        if k and "önceki değeri olmadan" not in k:
            sebep.append(k)
        else:
            tutulan.append(c)
    if not sebep:
        return metin, []
    if not tutulan:
        return metin, ["HEPSI " + x for x in sebep]
    on = m.group(2)
    eski_ozet = re.search(r"^ozet: (.*)$", on, re.M)
    if not eski_ozet or eski_ozet.group(1) != yayin._kisalt(
            yayin._ozet_ayikla(govde)):
        return metin, ["ÖZET ALANI " + x for x in sebep]
    yeni_govde = (govde[:ic_bas] + "\n" + " ".join(tutulan) + "\n"
                  + govde[son:])
    yeni_ozet = yayin._kisalt(yayin._ozet_ayikla(yeni_govde))
    yeni_on = (on[:eski_ozet.start(1)] + yeni_ozet
               + on[eski_ozet.end(1):])
    return m.group(1) + yeni_on + m.group(3) + yeni_govde, sebep


def birim_onar(metin: str, simdi: dict, once: dict, medyan: dict,
               dogrula_deger) -> tuple[str, list[str], list[str]]:
    """Ozette oran BIRIMI/ADI/bayat medyan duzeltir, kalan kusuru atar.

    (yeni metin, duzeltmeler, atilan cumle sebepleri). Iki adim:

      1. `bilanco_yorum.birim_duzelt` -- sayi dogru, birim ya da ad
         yanlis: yerinde duzelt (model cagrisi yok).
      2. `bilanco_yorum.birim_kusuru` hala kusur goruyorsa O CUMLE
         atilir (`oran_yonu_onar` ile ayni kural: yanlis bir iddia
         eksik bir cumleden kotudur).

    Butun cumleler gidecekse DOKUNULMUYOR (yorumsuz bilanco sayfasi
    yayimlanmaz); sebep "HEPSI " onekiyle doner ve sayfa
    `uret_bilanco_sayfa.ozet_kusuru` uzerinden yeniden uretime girer.
    On bilgideki `ozet:` ayni islevle (`yayin._kisalt`) yeniden kurulur.
    """
    import turkce_yazim                              # noqa: PLC0415
    m = _ON_DESEN.match(metin)
    if not m:
        return metin, [], []
    govde = m.group(4)
    bas = govde.find(U.OZET_BASLIGI + "\n")
    if bas < 0:
        return metin, [], []
    ic_bas = bas + len(U.OZET_BASLIGI) + 1
    son = govde.find("\n## ", ic_bas)
    son = len(govde) if son < 0 else son
    paragraf = govde[ic_bas:son].strip()
    yeni, duzelen = bilanco_yorum.birim_duzelt(paragraf, simdi, once, medyan)
    # KAR KALEMINE ORAN DEGERI ("Net kâr ise -%23,2'den -%1,9'a" --
    # VBTYZ, yayinda): uretimdeki ayni onarici. Iki deger de marjin
    # onceki ve simdiki degerine esit degilse dokunmuyor.
    yeni, etiket = bilanco_yorum.marj_etiketini_duzelt(yeni, simdi, once)
    duzelen += etiket
    yeni, ekler = turkce_yazim.sayi_eki_duzelt(yeni)
    duzelen += ekler
    tutulan, atilan = [], []
    for c in _CUMLE.split(yeni):
        k = bilanco_yorum.birim_kusuru(c, simdi, once, medyan,
                                       dogrula_deger=dogrula_deger)
        (atilan if k else tutulan).append(k or c)
    if atilan and not tutulan:
        return metin, duzelen, ["HEPSI " + x for x in atilan]
    if not duzelen and not atilan:
        return metin, [], []
    on = m.group(2)
    eski_ozet = re.search(r"^ozet: (.*)$", on, re.M)
    yeni_govde = (govde[:ic_bas] + "\n" + " ".join(tutulan) + "\n"
                  + govde[son:])
    if not eski_ozet:
        return metin, duzelen, ["ÖZET ALANI " + x for x in atilan or duzelen]
    if eski_ozet.group(1) != yayin._kisalt(yayin._ozet_ayikla(govde)):
        # On bilgi bu islevle uretilmemis (3 sayfa, 2026-12-22). Cumle
        # atilacaksa ozet alanindan da atilmasi gerekir ve hangi
        # parcasi oldugu bilinemez: dokunulmuyor. Yalnizca yerinde
        # DUZELTME varsa ayni duzeltici ozet alanina da uygulanir.
        if atilan:
            return metin, duzelen, ["ÖZET ALANI " + x for x in atilan]
        o = eski_ozet.group(1)
        o, _ = bilanco_yorum.birim_duzelt(o, simdi, once, medyan)
        o, _ = bilanco_yorum.marj_etiketini_duzelt(o, simdi, once)
        yeni_ozet = turkce_yazim.sayi_eki_duzelt(o)[0]
    else:
        yeni_ozet = yayin._kisalt(yayin._ozet_ayikla(yeni_govde))
    yeni_on = (on[:eski_ozet.start(1)] + yeni_ozet
               + on[eski_ozet.end(1):])
    return m.group(1) + yeni_on + m.group(3) + yeni_govde, duzelen, atilan


def _birim_baglami(metin: str):
    """(simdi, once, medyan, dogrula) -- sayfanin tablosu + defter."""
    simdi = sayfa_oranlari(metin)
    medyan = sayfa_medyanlari(metin)
    once_o, dogrula = {}, False
    k = _KOD_DESEN.search(metin)
    kayit = bilanco_defteri.kayit_oku(k.group(1).upper()) if k else None
    d, once = _defter_donemleri(kayit)
    if d is not None and defter_sayfayla_uyumlu(simdi, UB._oranlari(d)):
        once_o = UB._oranlari(once) if once is not None else {}
        # Yalnizca onceki degeri BILINEN oranlarin degeri denetlenir.
        dogrula = frozenset(once_o)
    return simdi, once_o, medyan, dogrula


def birim_kalan_kusur(metin: str) -> str:
    """`birim_onar`in KAPATAMADIGI kusur (her cumle kusurlu / ozet alani
    farkli) -- yeniden uretim kuyrugu bunu okuyor. Bos: temiz."""
    if not bd.bilanco_sayfasi(metin) or U.OZET_BASLIGI not in metin:
        return ""
    simdi, once_o, medyan, dogrula = _birim_baglami(metin)
    _y, _d, atilan = birim_onar(metin, simdi, once_o, medyan, dogrula)
    if atilan and atilan[0].startswith(("HEPSI ", "ÖZET ALANI ")):
        return atilan[0]
    return ""


def birim_gecisi(yaz: bool) -> dict:
    """Butun bilanco sayfalarinda `birim_onar`. Ag YOK, model YOK.

    Degerler SAYFANIN KENDI TABLOSUNDAN (sirket ve medyan sutunu);
    onceki donem orani defterden, YALNIZCA defter sayfayla ayni donemi
    anlatiyorsa. Anlatmiyorsa deger dogrulanamaz, yalnizca birim
    denetlenir -- olculmemis bir uyumsuzlugu olculmus gibi islememek
    icin.
    """
    say = {"sayfa": 0, "duzeltilen": 0, "duzeltme": 0, "atilan_cumle": 0,
           "hepsi_yanlis": 0, "ozet_alani": 0}
    for p in sorted(U.SITE.glob("*.md")):
        metin = p.read_text(encoding="utf-8")
        if not bd.bilanco_sayfasi(metin):
            continue
        say["sayfa"] += 1
        simdi, once_o, medyan, dogrula = _birim_baglami(metin)
        yeni, duzelen, atilan = birim_onar(metin, simdi, once_o, medyan,
                                           dogrula)
        if atilan and atilan[0].startswith("HEPSI "):
            say["hepsi_yanlis"] += 1
            print(f"  {p.stem:<28} DOKUNULMADI (her cümle): {atilan[0][6:90]}")
            continue
        if atilan and atilan[0].startswith("ÖZET ALANI "):
            say["ozet_alani"] += 1
            print(f"  {p.stem:<28} DOKUNULMADI (özet alanı): {atilan[0][11:90]}")
            continue
        if yeni == metin:
            continue
        say["duzeltilen"] += 1
        say["duzeltme"] += len(duzelen)
        say["atilan_cumle"] += len(atilan)
        for a in atilan:
            print(f"  {p.stem:<28} cümle atıldı: {a[:100]}")
        if yaz:
            p.write_text(yeni, encoding="utf-8", newline="\n")
    return say


#: `defter_onar` kosusunun kaydi: {KOD: {...}} ve yeniden uretim
#: gerektiren sayfalar {KOD: dosya}. Kosuya ait; `bellegi_bosalt` sifirlar.
ONARIM: dict[str, dict] = {}
AI_GEREKLI: dict[str, str] = {}
#: {kod: reel sapma puani} -- `AI_GEREKLI` ile ayni anda dolar; yeniden
#: uretim kuyrugunun SIRASI buradan (bkz. `reel_sapma`).
AI_PUAN: dict[str, float] = {}

#: Yillik degisim bolumunun basligindaki iz ("2026 3. çeyrek — bir yıl
#: öncesine göre"). Sutun basligi "Reel değişim".
_YILLIK_BOLUM = "bir yıl öncesine göre"

#: Bu kadar puan ve ustu sapma: sayfa enflasyona gore DUZELTILMEMIS
#: buyumeyi "reel" diye gosteriyor -- yeniden uretimde ONCE gelir.
#: Olculdu (2026-12-23): defterden onceki sayfalarda BIMAS hasilat
#: %36,8 / defter %5,4 (31 puan), AKSA %339,4 / %11,1. Kaynak
#: revizyonundan gelen olagan farklar birkac puan.
REEL_SAPMA_ESIGI = 10.0


#: Olcut satiri. Enflasyon izi en temiz hasilatta: kalem isaret
#: degistirmez ve yuzdesi oynak degil. TUM tablonun en buyuk farki
#: OLCUT DEGIL -- olculdu: net kar gibi kucuk tabanli kalemler
#: (KFEIN 2.227 puan) siralamayi enflasyondan degil oynaklıktan
#: kuruyordu.
_SAPMA_SATIRI = "Hasılat"


def reel_sapma(eski: str, yeni: str) -> float:
    """Yillik "reel degisim" tablosunda hasilatin eski ile yeni farki (puan).

    Hasilat satiri yoksa (banka, sigorta) ya da okunamiyorsa 0: sayfa
    kuyrukta kalir, yalnizca oncelik almaz.
    """
    e, y = _hucreler(eski), _hucreler(yeni)
    for k, h in e.items():
        if (_YILLIK_BOLUM not in k[0] or k[1] != _SAPMA_SATIRI
                or k not in y):
            continue
        a, b = _deger(h), _deger(y[k])
        if a is not None and b is not None:
            return round(abs(a - b), 1)
    return 0.0


def defter_ai_kuyrugu() -> dict[tuple[str, str], float]:
    """{(KOD, donem): reel sapma} -- ozeti kuralla onarilamayan bayat sayfalar.

    `defter_gecisi`nin KURU hali (ag yok, model yok, yazma yok);
    gunlugu kirletmemek icin ciktisi yutuluyor. Donem SAYFANIN on
    bilgisinden -- `uret_bilanco_sayfa._yayimlanmis` ile ayni bicim.
    Liste her kosuda yeniden turetiliyor: yeniden uretilen sayfa
    defterle ayni veriyi gosterdigi icin bir sonraki kosuda dusuyor.
    """
    import contextlib                                  # noqa: PLC0415
    import io                                          # noqa: PLC0415
    with contextlib.redirect_stdout(io.StringIO()):
        defter_gecisi(yaz=False)
    cikti: dict[tuple[str, str], float] = {}
    for kod, ad in AI_GEREKLI.items():
        try:
            metin = (U.SITE / ad).read_text(encoding="utf-8")
        except OSError:
            continue
        d = _DONEM_DESEN.search(metin)
        if d:
            cikti[(kod.upper(), d.group(1))] = AI_PUAN.get(kod, 0.0)
    return cikti

#: Ondalikli sayi cekirdegi ("34,5", "1.234,56"). Tam sayilar (yil,
#: adet) bilerek disarida: veriyle eslesmeleri tesadufi.
_SAYI_OZU = re.compile(r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+,\d+|\d+,\d+)(?![\d,])")


def _hucreler(govde: str) -> dict:
    """{(bolum, satir etiketi, sutun): hucre} -- govdedeki butun tablolar."""
    bolum, cikti = "", {}
    for s in govde.splitlines():
        if s.startswith("## "):
            bolum = s[3:].strip()
            continue
        if not s.startswith("|") or not s.strip("|-: "):
            continue
        h = [x.strip() for x in s.strip().strip("|").split("|")]
        for i, x in enumerate(h[1:], 1):
            cikti[(bolum, h[0], i)] = x
    return cikti


def _oz(hucre: str):
    """(cekirdek, isaret) ya da None. Isaret hucredeki eksiden."""
    m = _SAYI_OZU.search(hucre)
    if not m:
        return None
    sifir = not m.group(1).replace("0", "").replace(",", "").replace(".", "")
    eksi = ("-" in hucre[:m.start()] or "−" in hucre[:m.start()]) and not sifir
    return m.group(1), (0 if sifir else (-1 if eksi else 1))


#: Yerinde yazilacak sayinin buyuklugu en fazla bu kat degisebilir.
#: Otesinde cumlenin niteligi ("yalnizca küçük bir artış", "sert
#: düşüş") yeni sayiyla celisebilir; cumle atilir.
_KAT_SINIRI = 2.0


def _deger(hucre: str) -> float | None:
    """Hucrenin isaretli sayisi ("-%9,9", "120,00 milyar TL", "5,28")."""
    o = _oz(hucre)
    if not o:
        return None
    return float(o[0].replace(".", "").replace(",", ".")) * (o[1] or 1)


def _yazilabilir(k: tuple, eski: str, yeni: str, y: dict) -> str:
    """Hucrenin yeni degeri metne YERINDE yazilabilir mi; degilse sebep."""
    a, b = _deger(eski), _deger(yeni)
    if a is None or b is None:
        return "sayı okunamadı"
    if a and b and not (1 / _KAT_SINIRI <= abs(b) / abs(a) <= _KAT_SINIRI):
        return "büyüklük değişti"
    # MEDYAN: `bilanco_yorum.birim_duzelt`deki bayat medyan kuraliyla
    # ayni -- sirketin medyana gore KONUMU degismemis olmali ve arali
    # yarisindan fazla kapanmamis olmali ("çok üzerinde").
    if k[2] == 2 and (k[0], k[1], 1) in y:
        s = _deger(y[(k[0], k[1], 1)])
        if s is None or (s - a) * (s - b) <= 0:
            return "medyana göre konum değişti"
        if abs(s - b) < 0.5 * abs(s - a):
            return "medyanla aralık kapandı"
    return ""


def veri_farki(eski_govde: str, yeni_govde: str) -> dict:
    """Iki govdenin ORTAK hucrelerinde SAYISI degisenler.

    {eski cekirdek: {(yeni cekirdek, eski isaret, yeni isaret, engel)}}
    `engel` bos degilse sayi metne yerinde yazilamaz (`_yazilabilir`).
    Bicim farki (yeni bolum, kalkan satir) sayilmiyor: ortak olmayan
    hucre veri degisimi soylemez. Bos sozluk = veri ayni.
    """
    e, y = _hucreler(eski_govde), _hucreler(yeni_govde)
    cikti: dict[str, set] = {}
    for k in e.keys() & y.keys():
        a, b = _oz(e[k]), _oz(y[k])
        if a and b and a != b:
            cikti.setdefault(a[0], set()).add(
                (b[0], a[1], b[1], _yazilabilir(k, e[k], y[k], y)))
    return cikti


#: Onceki cumleye dayanan acilis. Oncesi atilmis boyle bir cumle okura
#: "Bu dinamikler, ..." diye bos bir gondermeyle baslar (ADESE, 2026-12-23
#: kuru kosu).
_GONDERME = re.compile(
    r"^(?:Bu|Bunun|Buna|Bununla|Bunlar\w*|Söz konusu|Ayrıca|Ancak|Öte yandan"
    r"|Aynı dönemde|Sonuç olarak|Dolayısıyla|Yine|Diğer yandan)\b")


def _iskelet(c: str) -> str:
    """Sayisi ve sayi eki silinmis cumle -- onarim oncesi/sonrasi eslesir."""
    return re.sub(r"[-+%]*\d[\d.,]*(?:['’]\w+)?", "", c).strip()


def gondermeyi_ayikla(orijinal: str, yeni: str) -> tuple[str, list[str]]:
    """Orijinalde ONCESI atilan gonderme cumlesini de atar."""
    orj = [_iskelet(c) for c in _CUMLE.split(orijinal.strip())]
    kalan = _CUMLE.split(yeni.strip()) if yeni.strip() else []
    tut, atilan = [], []
    tutulan_iskelet = set()
    for c in kalan:
        isk = _iskelet(c)
        i = orj.index(isk) if isk in orj else -1
        if _GONDERME.match(c) and (i <= 0 or orj[i - 1] not in tutulan_iskelet):
            atilan.append(f"öncesi atılan gönderme: {c}")
            continue
        tut.append(c)
        tutulan_iskelet.add(isk)
    return " ".join(tut).strip(), atilan


def bayat_ozet_onar(yorum: str, degisen: dict, girdi: str,
                    yeni_govde: str = "") -> tuple[str, list[str], list[str]]:
    """Defter yenilenince ESKI veriyle yazilmis ozeti yeni veriye tasir.

    (yeni metin, duzeltmeler, atilan cumle sebepleri). Model YOK.

    OLCULDU (2026-12-23): son donem sayfalarinin 78/524'u defterle
    uyusmuyordu; 48'i defterin git'teki ESKI bir surumuyle birebir
    tutuyor. Kaynak ayni donemin verisini sonradan revize ediyor
    (KAREL net borc/ozkaynak 5,28 -> 5,37; ALBRK net borc -39,65 ->
    +22,7 milyar TL), sayfa ve ozet eski cekimde kaliyordu.

    Cumle basina kural -- en kucuk dogru mudahale:
      * sayi degisen bir hucrenin eski degeriyse ve tek bir yeni
        degere karsilik geliyorsa, isaret ayniysa, buyuklugu en fazla
        `_KAT_SINIRI` kat degistiyse ve (medyansa) sirketin medyana
        gore konumu korunuyorsa: yerinde yazilir;
      * isaret dondu (artis -> azalis, kar -> zarar): fiil yanlis
        kalir, cumle ATILIR;
      * ayni eski sayi iki farkli yeni degere gidiyor ya da yeni
        girdide BASKA bir anlamla da geciyor: belirsiz, ATILIR;
      * sayi ne degisen hucrelerde ne yeni girdide var (eski onceki
        donem orani gibi, sayfada basilmayan): dogrulanamaz, ATILIR.
    Girdi, modelin BUGUN gorecegi metnin tamami (`girdi_kur`): oradaki
    her sayi mesru bir deger.
    """
    import turkce_yazim                              # noqa: PLC0415
    gecerli = {m.group(1) for m in _SAYI_OZU.finditer(girdi)}
    # Yeni sayfanin KENDI hucreleri de mesru (medyan sutunu, seri).
    gecerli |= {o[0] for o in map(_oz, _hucreler(yeni_govde).values()) if o}
    duzelen, atilan, tutulan = [], [], []
    for c in _CUMLE.split(yorum.strip()):
        parcalar, son, sebep, duz = [], 0, "", []
        for m in _SAYI_OZU.finditer(c):
            oz = m.group(1)
            if oz in degisen:
                hedef = degisen[oz]
                if len({h[:3] for h in hedef}) != 1:
                    sebep = f"belirsiz: {oz} -> " + "/".join(sorted(h[0] for h in hedef))
                    break
                yc, ei, yi, engel = next(iter(hedef))
                engel = next((h[3] for h in hedef if h[3]), engel)
                if ei != yi:
                    sebep = f"işaret döndü: {oz} -> {'-' if yi < 0 else ''}{yc}"
                    break
                if engel:
                    sebep = f"{engel}: {oz} -> {yc}"
                    break
                if oz in gecerli and oz != yc:
                    sebep = f"belirsiz: {oz} yeni veride de geçiyor"
                    break
                parcalar += [c[son:m.start()], yc]
                son = m.end()
                duz.append(f"{oz} -> {yc}")
            elif oz not in gecerli:
                sebep = f"doğrulanamaz: {oz} yeni veride yok"
                break
        if sebep:
            atilan.append(f"{sebep}: {c}")
            continue
        duzelen += duz
        tutulan.append("".join(parcalar) + c[son:])
    yeni = " ".join(tutulan).strip()
    if yeni:
        yeni, ekler = turkce_yazim.sayi_eki_duzelt(yeni)
        duzelen += ekler
    return yeni, duzelen, atilan


def defter_gecisi(yaz: bool) -> dict:
    """Defteri yenilenen son donem sayfalarini yeniden kurar. Ag YOK, model YOK.

    NEDEN AYRI GECIS: `--onarim` kuyrugu SAYFADAN okunan kusurlara
    bakiyor; veri revizyonu sayfada iz birakmiyor -- tablo ve ozet
    kendi aralarinda tutarli, yalnizca ikisi birden eski. Olcut bu
    yuzden sayfanin kendisi degil, ayni sayfanin GUNCEL defterden
    kurulmus hali: ortak hucrelerde sayi degistiyse sayfa bayat.

    Defterden okunamayan sirket atlanir (aga CIKILMAZ -- bu gecis her
    kosuda butun sayfalara bakiyor). Ozeti onarilamayan sayfa
    yazilmaz ve listelenir; yeniden uretim kota harcar, onay ister.
    """
    bellegi_bosalt()
    baglam, defter, bitisler = baglam_kur()
    say = {"sayfa": 0, "guncel": 0, "onarilan": 0, "duzeltme": 0,
           "atilan_cumle": 0, "ai_gerekli": 0, "defter_yok": 0, "atlanan": 0}
    for yol in sorted(U.SITE.glob("*.md")):
        metin = yol.read_text(encoding="utf-8")
        k = _KOD_DESEN.search(metin)
        d = _DONEM_DESEN.search(metin)
        if not k or not d or "kategori: Bilanço Analizi" not in metin:
            continue
        kod = k.group(1).upper()
        if kod not in baglam or baglam[kod][4] != d.group(1):
            continue                    # son donem sayfasi degil
        say["sayfa"] += 1
        try:
            _d = bilanco_defteri.oku(kod, bilanco_ag.VARSAYILAN_CEYREK,
                                     bitis=(bitisler or {}).get(kod, ""))
        except OSError:
            _d = None
        if _d is None:
            say["defter_yok"] += 1
            continue
        ok, not_ = defterden_tazele(yol, baglam, defter, kuru=not yaz,
                                    tablolar=_d)
        bilgi = ONARIM.get(kod) or {}
        if ok:
            say["onarilan"] += 1
            say["duzeltme"] += len(bilgi.get("duzelen", ()))
            say["atilan_cumle"] += len(bilgi.get("atilan", ()))
            print(f"  {yol.stem:<28} onarıldı: {len(bilgi.get('duzelen', ()))} "
                  f"sayı, {len(bilgi.get('atilan', ()))} cümle atıldı")
            for a in bilgi.get("atilan", ())[:3]:
                print(f"      atıldı -- {a[:150]}")
        elif kod in AI_GEREKLI:
            say["ai_gerekli"] += 1
            print(f"  {yol.stem:<28} AI GEREKLİ (yazılmadı): {not_[12:120]}")
        elif not_:
            say["atlanan"] += 1
            print(f"  {yol.stem:<28} ATLANDI -- {not_[:100]}")
        else:
            say["guncel"] += 1
    if AI_GEREKLI:
        # Model cagrisi sayisi = sayfa sayisi (sirket basina bir yorum).
        print(f"yeniden üretim bekleyen ({len(AI_GEREKLI)} model çağrısı, "
              "gece 22-24 UTC kuyrukta, artan kotayla): "
              + ", ".join(sorted(AI_GEREKLI)))
    return say


def _defter_donemleri(kayit: dict | None):
    """Defter kaydindan (simdi, onceki yil) Donem ikilisi; ag YOK.

    `bilanco_ag.donem_getir` ile AYNI saf adimlar (`donemi_kur`, onceki
    yil kosulu) -- ama o arayuz kaynaga ULASABILEN bir arayuz ve
    `test_bilanco_penceresi` onu beklemesiz bir dongude haklı olarak
    reddediyor. Burada `tablolar` her zaman defterden geliyor; sayfa
    basina aralik beklemesi 800 sayfada bos yere dakikalar harcardi.
    """
    if not kayit:
        return None, None
    import oranlar                                    # noqa: PLC0415
    tablolar = kayit.get("tablolar") or {}
    try:
        d = oranlar.Donem(etiket="defter", **bilanco_ag.donemi_kur(tablolar))
    except (TypeError, ValueError, KeyError):
        return None, None
    once = None
    try:
        o = bilanco_ag.donemi_kur(tablolar, onceki=True)
        if o.get("hasilat") or o.get("aktif_toplami"):
            once = oranlar.Donem(etiket="önceki yıl", **o)
    except (TypeError, ValueError, KeyError):
        once = None
    return d, once


def oran_yonu_gecisi(yaz: bool) -> dict:
    """Butun bilanco sayfalarinda `oran_yonu_onar`. Ag YOK, model YOK.

    Veri defterden, oranlar uretimle AYNI islevden (`_oranlari`)."""
    say = {"sayfa": 0, "iddiasiz": 0, "defter_yok": 0, "uyumsuz": 0,
           "dogru": 0, "onarilan": 0, "silinen_cumle": 0,
           "hepsi_yanlis": 0, "ozet_alani": 0}
    for p in sorted(U.SITE.glob("*.md")):
        metin = p.read_text(encoding="utf-8")
        if not bd.bilanco_sayfasi(metin):
            continue
        say["sayfa"] += 1
        if not bilanco_yorum.oran_yonu_kusuru(metin, {}, {}):
            say["iddiasiz"] += 1
            continue
        k = _KOD_DESEN.search(metin)
        kayit = bilanco_defteri.kayit_oku(k.group(1).upper()) if k else None
        d, once = _defter_donemleri(kayit)
        if d is None:
            # Defter yoksa yalnizca KENDI ICINDE celisen gecis
            # dogrulanabilir; veri gerektirmiyor.
            simdi_o, once_o = {}, {}
            say["defter_yok"] += 1
        else:
            simdi_o = UB._oranlari(d)
            once_o = UB._oranlari(once) if once is not None else {}
            if not defter_sayfayla_uyumlu(sayfa_oranlari(metin), simdi_o):
                simdi_o, once_o = {}, {}
                say["uyumsuz"] += 1
        yeni, sebep = oran_yonu_onar(metin, simdi_o, once_o)
        if not sebep:
            say["dogru"] += 1
            continue
        if sebep[0].startswith("HEPSI "):
            say["hepsi_yanlis"] += 1
            print(f"  {p.stem:<28} DOKUNULMADI (her cümle): {sebep[0][6:80]}")
            continue
        if sebep[0].startswith("ÖZET ALANI "):
            say["ozet_alani"] += 1
            print(f"  {p.stem:<28} DOKUNULMADI (özet alanı): {sebep[0][11:80]}")
            continue
        say["onarilan"] += 1
        say["silinen_cumle"] += len(sebep)
        if say["onarilan"] <= 12:
            print(f"  {p.stem:<28} {len(sebep)} cümle: {sebep[0][:70]}")
        if yaz:
            p.write_text(yeni, encoding="utf-8")
    return say


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--sinir", type=int, default=60)
    a.add_argument("--kuru-calis", action="store_true")
    a.add_argument("--onarim", action="store_true",
                   help="yalnizca BOZUK sayfalari yeniden kurar")
    a.add_argument("--anlamsiz-yuzde", action="store_true",
                   help="isaret degisiminde uretilmis %100 ustu "
                        "AZALIS tasiyan sayfalari SAYAR (yazmaz)")
    a.add_argument("--yuzde-kirp", action="store_true",
                   help="uretici bugun BASMAYACAGI anlamsiz "
                        "yuzde satirlarini siler (ag istegi ve "
                        "model cagrisi YOK)")
    a.add_argument("--bolum-gocu", action="store_true",
                   help="yalnizca 'son dort donem' bolumu OLMAYAN "
                        "sayfalari yeniden kurar (sifir model cagrisi)")
    a.add_argument("--kod", nargs="+", metavar="KOD",
                   help="yalnizca bu sirketlerin sayfasi (kuyrugu "
                        "beklemeden)")
    a.add_argument("--oran-yonu", action="store_true",
                   help="ozetten oran yonu VERIYLE CELISEN cumleleri "
                        "siler (defterden; ag istegi ve model cagrisi "
                        "YOK; --kuru-calis ile yalnizca sayar)")
    a.add_argument("--birim", action="store_true",
                   help="ozette oran birimi/adi/bayat medyani duzeltir, "
                        "tabloyla uyusmayan cumleyi atar (ag istegi ve "
                        "model cagrisi YOK; --kuru-calis ile yalnizca "
                        "sayar)")
    a.add_argument("--defter", action="store_true",
                   help="defteri yenilenen son donem sayfalarini yeniden "
                        "kurar, ozetteki eski sayilari yeni veriye tasir; "
                        "onarilamayani LISTELER (ag istegi ve model cagrisi "
                        "YOK; --kuru-calis ile yalnizca sayar)")
    n = a.parse_args()

    if n.defter:
        say = defter_gecisi(yaz=not n.kuru_calis)
        print(f"defter tazeliği ({'KURU' if n.kuru_calis else 'yazıldı'}): "
              + ", ".join(f"{k} {v}" for k, v in say.items()))
        return 0

    if n.birim:
        say = birim_gecisi(yaz=not n.kuru_calis)
        print(f"oran birimi ({'KURU' if n.kuru_calis else 'yazıldı'}): "
              + ", ".join(f"{k} {v}" for k, v in say.items()))
        return 0

    if n.oran_yonu:
        say = oran_yonu_gecisi(yaz=not n.kuru_calis)
        print(f"oran yönü ({'KURU' if n.kuru_calis else 'yazıldı'}): "
              + ", ".join(f"{k} {v}" for k, v in say.items()))
        return 0

    if n.anlamsiz_yuzde:
        # YALNIZCA OLCUM -- hicbir sey yazmiyor, aga cikmiyor.
        #
        # Kuyruga baglanmadi; gerekce `_anlamsiz_yuzde` icinde.
        # Sayi, eski sayfalar yeni ceyrekle yenilendikce dusecek.
        bulunan = [p for p in sorted(U.SITE.glob("*.md"))
                   if _anlamsiz_yuzde(p.read_text(encoding="utf-8"))]
        print(f"işaret değişiminde anlamsız yüzde: {len(bulunan)} sayfa")
        for p in bulunan[:10]:
            print(f"  {p.stem}")
        if len(bulunan) > 10:
            print(f"  ... ve {len(bulunan) - 10} sayfa daha")
        return 0

    if n.yuzde_kirp:
        # HICBIR BAGLAM GEREKTIRMIYOR: ozet dosyasi, defter ya da
        # ag yok. Bu yuzden `U.OZET` denetiminden ONCE duruyor --
        # ozet uretilmemis olsa bile eski sayfalar onarilabilir.
        _degisen = _satir = 0
        for _p in sorted(U.SITE.glob('*.md')):
            _m = _p.read_text(encoding='utf-8')
            if not bd.bilanco_sayfasi(_m):
                continue
            # IKI ONARICI, TEK GECIS.
            #
            # Kirpici deterministik bolumlerin SATIRLARINI
            # siliyor; ozet onaricisi AI metnindeki SAYIYI
            # dusuruyor. Ikisi ayri yerlere dokunuyor ve
            # sirasi onemsiz (sinamayla tutuluyor), ama ayni
            # gecisde kosmalari sart: iki ayri adim olsaydi
            # biri eklenip oteki unutulabilirdi.
            _y, _n = anlamsiz_satirlari_kirp(_m)
            _y, _n2 = anlamsiz_yuzdeyi_dus(_y)
            _n += _n2
            _y, _n3 = karsilastirilamaz_maddeyi_kirp(_y)
            _n += _n3
            _y, _n4 = buyuk_degisimi_onar(_y)
            _n += _n4
            _y, _n5 = anlamsiz_marji_at(_y)
            _n += _n5
            if not _n:
                continue
            _degisen += 1
            _satir += _n
            if not n.kuru_calis:
                _p.write_text(_y, encoding='utf-8', newline='\n')
            if _degisen <= 8:
                print(f'  {_p.stem:<26}{_n} satır')
        _kip = 'KURU' if n.kuru_calis else 'yazıldı'
        print(f'anlamsız yüzde kırpma ({_kip}): {_degisen} sayfa, '
              f'{_satir} satır')
        if not _degisen:
            print('kırpma TAMAMLANDI -- hiçbir şey yapılmadı')
        return 0

    if not U.OZET.exists():
        print(f"{U.OZET} yok -- önce uret_bilanco.py çalışmalı.")
        return 1
    # BELLEK KOSUYA AIT. Uzun yasayan bir surecte ikinci cagri bayat
    # veri gormemeli; acikca bosaltiliyor.
    bellegi_bosalt()
    baglam, defter, _bitisler = baglam_kur()

    if n.kod:
        # BELIRLI SAYFA -- KUYRUGU BEKLEMEDEN.
        #
        # Bazi kusurlar sayfadan OKUNARAK tespit edilemiyor. Ornek
        # (2026-10-15): yuzde degisim negatif tabandan hesaplanmisti
        # (FENER ozkaynagi -0,04 -> 8,79, sayfada %21391,8). Sayfa
        # onceki degeri yazmadigi icin negatif taban ile cok kucuk
        # pozitif taban ayirt edilemiyor; esik uydurmak da
        # dagilimlar cakisirken yalnizca hangi hatayi yapacagini
        # secmek olurdu.
        #
        # Boyle durumlarda hedefi ELLE vermek dogrusu. Kural AYNEN
        # duruyor: sakli yorum yoksa dokunulmuyor, donem uyusmuyorsa
        # dokunulmuyor.
        istenen = {k.upper() for k in n.kod}
        yollar = []
        for yol in sorted(U.SITE.glob("*.md")):
            k = _KOD_DESEN.search(yol.read_text(encoding="utf-8"))
            if k and k.group(1).upper() in istenen:
                yollar.append(yol)
        print(f"hedefli tazeleme: {len(yollar)} sayfa "
              f"({', '.join(sorted(istenen))})")
    elif n.bolum_gocu:
        kuyruk = goc_kuyrugu(defter, baglam)
        # DOKUM SEBEBE GORE: iki ayri goc sebebi var ve hangisinin
        # kac sayfa oldugunu gunluge bakan biri gorebilmeli.
        _say: dict[str, int] = {}
        for _y, _s in kuyruk:
            for _n in _s:
                _say[_n] = _say.get(_n, 0) + 1
        print(f"göç kuyruğu: {len(kuyruk)} sayfa güncel biçimde değil")
        for _n, _c in sorted(_say.items(), key=lambda x: -x[1]):
            print(f"  {_c:>4}  {_n}")
        if not kuyruk:
            print("göç TAMAMLANDI -- hiçbir şey yapılmadı")
            return 0
        for yol, sebep in kuyruk[:8]:
            print(f"  {yol.stem:<24}{', '.join(sebep)}")
        yollar = [y for y, _s in kuyruk]
    elif n.onarim:
        kuyruk = onarim_kuyrugu(defter, baglam)
        print(f"onarım kipi: {len(kuyruk)} sayfa onarım bekliyor")
        # ONARILAMAYANLAR AYRICA SOYLENIYOR.
        #
        # Kuyruk sifirlandiginda miras listesinde sayfa KALIYOR ve
        # "koruma neden hala bunlari sayiyor" sorusu soruluyor.
        # Cevap burada, sorunun soruldugu yerde duruyor: o sayfalar
        # kendi doneminin sektor medyani olmadigi icin yeniden
        # kurulamiyor ve bilerek tolere ediliyor.
        _olmaz = len(onarim_kuyrugu(defter)) - len(kuyruk)
        if _olmaz:
            print(f"  ({_olmaz} sayfa ONARILAMAZ -- dönemi özetin "
                  f"döneminden farklı, o dönemin sektör medyanı yok; "
                  f"miras listesinde kalıyorlar)")
        if not kuyruk:
            print("onarılacak sayfa YOK -- hiçbir şey yapılmadı")
            return 0
        for yol, sebep in kuyruk[:8]:
            print(f"  {yol.stem:<24}{', '.join(sebep)}")
        if len(kuyruk) > 8:
            print(f"  ... ve {len(kuyruk) - 8} sayfa daha")
        yollar = [y for y, _ in kuyruk]
    else:
        yollar = sorted(U.SITE.glob("*.md"))

    tazelenen = atlanan = 0
    #: Atlama sebeplerinin dokumu. SON SATIR NE DIYORSA O OKUNUYOR:
    #: sayfa basina satirlar yuzlerce satirlik gunlugun icinde
    #: kayboluyor ve "tazelenen 0, atlanan 28" tek basina SEBEP
    #: soylemiyor -- kaynak mi vermedi, veri mi eksik, donem mi
    #: uyusmuyor? Ucu tamamen farkli isler gerektiriyor.
    _dokum: dict[str, int] = {}
    for yol in yollar:
        if tazelenen >= n.sinir:
            print(f"\nsınıra ulaşıldı ({n.sinir})")
            break
        ok, not_ = sayfa_tazele(yol, baglam, defter, n.kuru_calis,
                                bitisler=_bitisler)
        # KAYNAGA NAZIK DAVRANMA -- bkz. `bilanco_ag.ara_ver`.
        #
        # OLCULDU (2026-10-31, kosu #61): bolum gocu 128 sayfanin
        # HICBIRINI tasiyamadi. Gunluk once "istek araligi 2.0 ->
        # 4.0 -> 8.0 sn", sonra "KAYNAK KAPANDI -- 8 ardisik red"
        # yazdi; kalan her sayfa "ATLANDI -- eksik: hasilat,
        # net_kar" dondu. Bu dongu de istekler arasinda hic
        # beklemiyordu.
        bilanco_ag.ara_ver()
        if ok:
            tazelenen += 1
            print(f"  {yol.stem:<20}{not_}")
        elif not_:
            atlanan += 1
            print(f"  {yol.stem:<20}ATLANDI -- {not_}")
            # Ayrinti degil TUR sayiliyor: "eksik: hasilat, net_kar"
            # ile "eksik: ozkaynak" ayni ise isaret ediyor.
            _dokum[not_.split(":")[0].strip()] = (
                _dokum.get(not_.split(":")[0].strip(), 0) + 1)

    print(f"\ntazelenen {tazelenen}, atlanan {atlanan}")
    # DEFTER KULLANIMI HER KOSUDA BASILIYOR -- SIFIR DA BIR SONUC.
    print(f"defterden okunan: {len(DEFTERDEN)} şirket")
    if _dokum:
        print("atlama sebebi dökümü:")
        for _s, _c in sorted(_dokum.items(), key=lambda x: -x[1]):
            print(f"  {_c:>4}  {_s}")
    print("model çağrısı: 0 — saklı yorumlar aynen yeniden kullanıldı")
    if n.onarim and not n.kuru_calis:
        kalan = onarim_kuyrugu(defter, baglam)
        print(f"onarım bekleyen: {len(kalan)} sayfa "
              f"(sonraki koşuda sürer)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
