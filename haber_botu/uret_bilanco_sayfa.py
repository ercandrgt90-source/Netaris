"""Sirket basina bilanco analiz sayfasi -- olculmus tablo + AI yorumu.

    sektor_ozet.json -> Donem -> tablo (deterministik) -> AI yorumu -> sayfa

    python uret_bilanco_sayfa.py --sinir 3 --kuru-calis
    python uret_bilanco_sayfa.py            # kosu basina 60

YORUMSUZ SAYFA YAYIMLANMIYOR
----------------------------
Karar acik: "her bilanco yapay zeka yorumundan gececek". Yorum
uretilemezse (anahtar yok, model bos dondu, dogrulama dusurdu) o
sirket icin sayfa YAZILMIYOR. Yarim bir sayfa yayimlamak, sozu
tutmadigini sessizce ilan etmek olurdu.

TABLO DETERMINISTIK, YORUM MODELDEN
-----------------------------------
Sayfadaki her rakam `oranlar.py` ve `sektor_ozet.py` tarafindan
hesaplaniyor; model yalnizca onlari cumleye ceviriyor ve ciktisi
`yorumcu` tarafindan dogrulaniyor (girdide olmayan sayi -> metin
tamamen atilir).

SINIR VAR -- TOPLU URETIMDE DE
------------------------------
Kosu basina `--sinir 60`. Sinirsiz yapilmadi ve sebebi teknik: 324
model cagrisi tek bir CI kosusuna sigmaz, is zaman asimina ugrar ve o
kosuda uretilenlerin HICBIRI yazilmaz. Sinirli kosu yarim kalsa bile
yazdigini koruyor.

AMA 60 BIR DENEME SINIRI, KAPASITE DEGIL. Bu docstring uzun sure
"324 sirket ~6 CI kosusunda tamamlaniyor" diyordu; olculdu
(2026-10-21) ve gercek bunun yaklasik kirkta biri:

    13-20 Ekim   12 kosu, 16 yeni analiz   (~1,3 / kosu)
    20 Ekim      denenen 324, YAZILAN 0
                 180 zaten yayimlanmis
                 141 yorum yok: ucretsiz saglayici kotasi doldu

Gercek darbogaz UCRETSIZ AI KOTASI. Kosu yesil doner, dokum dogruyu
yazar, yalnizca sayfa cikmaz. Olcum: 2026-06-30 donemini bildiren
337 sirketin 221'inin sayfasi var, 116'sinin YOK.

Bu bir ariza degil -- yukaridaki "yorumsuz sayfa yayimlanmiyor"
kararinin ucretsiz kotayla carpimi. Ama yanlis bir kapasite modeli,
"neden bitmiyor" sorusunu yanlis yerde aratir.

TEKRAR URETMIYOR: sayfasi zaten olan sirket atlaniyor. Hat yeniden
kosturuldugunda ayni sayfayi yeniden yazmak, ayni model cagrisini
ikinci kez odemek demek.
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

import bicim              # noqa: E402
import bilanco_ag         # noqa: E402
import bilanco_defteri    # noqa: E402
import bilanco_yorum      # noqa: E402
import guvenlik           # noqa: E402
import oranlar            # noqa: E402
import one_cikan          # noqa: E402
import sektor_okuma       # noqa: E402
import sektor_ozet        # noqa: E402
import uret_bilanco        # noqa: E402
import yayin              # noqa: E402

OZET = _KOK / "kaynak" / "sektor_ozet.json"
DEFTER = _KOK / "kaynak" / "sirketler.json"
SITE = _KOK.parent / "site" / "icerik" / "analizler"

#: Tek kosuda en fazla kac sayfa.
#:
#: TOPLU URETIM: 5'ten 60'a cikarildi. 324 sirket bu hizla ~6 CI
#: kosusunda (yaklasik uc saat) tamamlaniyor.
#:
#: SINIRSIZ YAPILMADI ve sebebi teknik: 324 model cagrisi TEK bir CI
#: kosusuna sigmaz, is zaman asimina ugrar ve o kosuda uretilen
#: sayfalarin hicbiri yazilmaz. Sinirli kosu, yarim kalsa bile
#: yazdigini KORUYOR -- her sirket kendi sayfasi yazilir yazilmaz
#: kaliciya geciyor.
#:
#: Sayfasi olan sirket atlandigi icin hat kendini adim adim
#: dolduruyor; kosu sayisi arttikca kalan is azaliyor.
VARSAYILAN_SINIR = 60

#: Sayfadaki UC tabloyu birden besliyor: yillik degisim, donem
#: olcumleri ve son dort donem. Bir kalemi buraya eklemek ucunde
#: birden gostermek demek.
#:
#: ISLETME SERMAYESI KALEMLERI EKLENDI -- EK ISTEK YOK.
#:
#: `bilanco_ag.ESLESME` ticari alacaklari, stoklari ve finansman
#: giderini HER SIRKET ICIN cekiyor; ucu de paylasilan kaynak
#: butcesinden odeniyor. Ama sayfaya hic baglanmamislardi.
#:
#: OLCULDU (2026-10-31), 331 yayimlanmis bilanco sayfasinda:
#:
#:     Hasilat / Net kar / Ozkaynak / Aktif   329-331  (%99-100)
#:     Yatirim harcamasi                          272  (%82)
#:     Ticari alacaklar                             0
#:     Stoklar                                      0
#:     Finansman gideri                             0
#:
#: Uretici icin bedeli SIFIR, okur icin karsiligi gercek: stok
#: hasilat artmadan birikiyorsa uyari, alacaklar hasilattan hizli
#: buyuyorsa tahsilat sorunu, finansman gideri FAVOK'u yiyorsa
#: borclulugun faturasi. Veri zaten elimizdeydi.
#:
#: BANKA VE GYO'DA SATIR CIKMIYOR: deger None ise satir yazilmiyor,
#: yani kalem yalnizca onu GERCEKTEN bildiren sirkette goruluyor.
#:
#: FINANSMAN GIDERI ISARETI KAYNAKTAN DOGRULANDI, tahmin edilmedi.
#: Capex negatif geliyor ve `donemi_kur` onu `abs()` ile cevriyor;
#: faiz icin boyle bir cevrim YOK, yani soru "kaynak faizi negatif
#: mi veriyor" idi. Olculdu (EREGL, 2026-10-31):
#:
#:     Cash Interest Paid    +4,281 mlr   (POZITIF)
#:     Capital Expenditures  -5,191 mlr   (negatif)
#:
#: Yani `oranlar.Donem`in "pozitif sayi" sozlesmesi zaten tutuyor ve
#: cevrim eklemek isareti TERSINE dondururdu.
KALEMLER = (
    # Gelir tablosu
    ("hasilat", "Hasılat"), ("brut_kar", "Brüt kâr"),
    ("faaliyet_kari", "Faaliyet kârı"), ("favok", "FAVÖK"),
    ("net_kar", "Net kâr"),
    # Bilanco
    ("ozkaynak", "Özkaynak"), ("aktif_toplami", "Aktif toplamı"),
    ("ticari_alacaklar", "Ticari alacaklar"), ("stoklar", "Stoklar"),
    ("net_borc", "Net borç"),
    # Nakit akis tablosu
    ("faaliyet_nakit_akisi", "Faaliyet nakit akışı"),
    ("yatirim_harcamasi", "Yatırım harcaması"),
    # SERBEST NAKIT AKISI TURETILMIS: faaliyet nakit akisi eksi
    # yatirim harcamasi. `oranlar.Donem`in OZELLIGI oldugu icin
    # `getattr` onu dogrudan veriyor -- ek alan, ek istek, ikinci bir
    # hesap YOK. Iki girdisinden biri eksikse `None` donuyor, yani
    # satir kendiliginde yazilmiyor.
    #
    # OLCULDU: 331 sayfada 0 kez geciyordu, oysa `skor.py` ve
    # `yazar.py` yillardir ayni ozelligi okuyor. Okur icin tasidigi
    # soru sayfanin geri kalaninda cevapsiz: sirket faaliyetinden
    # kazandigi nakdi yatirima verdikten SONRA elinde ne kaliyor.
    ("serbest_nakit_akisi", "Serbest nakit akışı"),
    ("finansman_gideri", "Finansman gideri"),
)


#: "Son dort donem" bolumunun basligi -- TEK YERDE.
#:
#: `bilanco_tazele` bu bolumu TASIMAYAN sayfalari bulmak icin ayni
#: sabiti okuyor. Iki yerde ayri yazilsaydi, baslik degistigi gun
#: goc kuyrugu sessizce BUTUN sayfalari eksik sayar ve her kosuda
#: hepsini yeniden kurardi -- bu depo o sinif kusuru kumulatif
#: gocunde bir kez yasadi.
SERI_BASLIGI = "## Son dört dönem"

#: AI OZETININ BASLIGI -- TEK YERDE.
#:
#: `bilanco_tazele` iki yerde bu basligi ariyor: ozeti okuyup
#: yeniden kullanmak icin ve kirpma oniricisinin ozete
#: DOKUNMAMASI icin. Iki yerde ayri yazilsaydi baslik
#: degistigi gun onarici sessizce AI metnini de kirpardi.
OZET_BASLIGI = "## Özet"

#: DEGISIM TABLOSUNUN BASLIK PARCASI -- TEK YERDE.
#:
#: Baslik donemi tasidigi icin tam dizge sabit degil;
#: degismeyen parca bu. `bilanco_tazele` kirpma onaricisi
#: anlamsiz yuzdeyi YALNIZCA bu bolumde ariyor.
#:
#: NEDEN BOLUMLE SINIRLI: `-%150,0` gibi bir deger ORAN
#: tablosunda MESRU (kucuk ozkaynakta buyuk zarar,
#: ozkaynak karliligi -%150). Sayfa genelinde aramak o
#: mesru oranlari kirpardi. Degisim tablosundaki ayni
#: deger ise anlamsiz: azalisin alt siniri %100.
DEGISIM_BASLIGI = "— bir yıl öncesine göre"

#: ESKI bir cikti bicimi: seri tablosunun YER TUTUCU kolon basligi.
#:
#: Uretici artik boyle bir baslik YAZMIYOR (bkz.
#: `bilanco_ag.donem_getir` -- bitis tarihi olmayan adim seriye hic
#: girmiyor). Bu desen YAYINDAKI sayfalari bulmak icin duruyor:
#: kurali sikilastirmak depodaki eski icerigi temizlemiyor, bu
#: depoda yazili bir kusur sinifi.
#:
#: OLCULDU (2026-11-24): `2026-3-ceyrek-karcl.md` yayindaydi ve
#: tablosunun basligi "-0 dönem | -1 dönem | -2 dönem" idi. Hicbir
#: kuyruga girmiyordu: seri bolumu VAR (yani "bolum yok" olcutu
#: gormuyor) ve yuzdeleri duzgun (yani "anlamsiz yuzde" olcutu de
#: gormuyor). Kuyruksuz kalan sayfa kendiliginden duzelmez.
#:
#: Yer tutucu bir hucrenin SONU: "-0 dönem", "-1 dönem"...
#: Modul `re` ice almiyor; karar duz dizge islemleriyle veriliyor.
SERI_YER_TUTUCU_SONU = " dönem"


def seri_yer_tutuculu(metin: str) -> bool:
    """Sayfa, seri tablosunu YER TUTUCU baslikla mi yayimlamis?

    AG ISTEGI YOK: karar sayfanin kendi metninden veriliyor.

    YALNIZCA BOLUMUN BASLIK SATIRI OKUNUYOR: yer tutucu orada
    duruyor ve govdeye bakmak, gelecekte bir deger satirinin
    sessizce eslesmesine yol acardi.
    """
    if SERI_BASLIGI not in metin:
        return False
    for satir in metin.split(SERI_BASLIGI, 1)[1].splitlines():
        if not satir.startswith("|"):
            continue
        for hucre in satir.strip("|").split("|"):
            h = hucre.strip()
            if (h.startswith("-") and h.endswith(SERI_YER_TUTUCU_SONU)
                    and h[1:-len(SERI_YER_TUTUCU_SONU)].isdigit()):
                return True
        return False
    return False

#: Sektor kiyas bolumunun basligi.
#:
#: BU BASLIK SAYFANIN BILANCO ANALIZI OLUP OLMADIGINI SOYLEMEZ.
#: Medyani olmayan sirketin sayfasi kiyas bolumu OLMADAN
#: yaziliyor (bkz. "KIYASSIZ SAYFA ARTIK YAZILIYOR"). Ayrim
#: `_bilanco_sayfasi` ile KATEGORIDEN yapiliyor.
KIYAS_BASLIGI = "## Sektör içindeki konum"


def turetilmis_kalemler() -> dict[str, tuple[str, ...]]:
    """TURETILMIS kalem -> girdileri. AST'DEN, elle yazilmadan.

    `KALEMLER` icinde `oranlar.Donem` uzerinde ALAN degil OZELLIK
    (property) olan her kalem turetilmistir; girdileri o ozelligin
    govdesinde gectigi `self.<ad>` adlarindan okunuyor.

    NEDEN ELLE LISTE DEGIL
    ----------------------
    Bu depodaki en sik tekrarlayan kusur sinifi "varlik eklendi,
    kurali yazilmadi". Turetilmis kalemlerin listesini elle tutmak,
    besinci turetme eklendigi gun goc olcutunun onu sessizce
    atlamasi demekti -- ve belirtisi olmazdi: sayfa uretilir, dogru
    gorunur, yalnizca bir satiri eksik olur.

    Bugun tek turetme var (`serbest_nakit_akisi` = faaliyet nakit
    akisi eksi yatirim harcamasi) ama olcut SAYIYA degil YAPIYA
    bagli.
    """
    import ast                                        # noqa: PLC0415
    import inspect                                    # noqa: PLC0415

    adlar = {ad for ad, _e in KALEMLER}
    cikti: dict[str, tuple[str, ...]] = {}
    for ad, _etiket in KALEMLER:
        ozellik = getattr(oranlar.Donem, ad, None)
        if not isinstance(ozellik, property) or ozellik.fget is None:
            continue
        try:
            kaynak = inspect.getsource(ozellik.fget)
        except (OSError, TypeError):                  # pragma: no cover
            continue
        agac = ast.parse(inspect.cleandoc(kaynak))
        girdi = tuple(sorted(
            {d.attr for d in ast.walk(agac)
             if isinstance(d, ast.Attribute) and d.attr in adlar
             and isinstance(d.value, ast.Name) and d.value.id == "self"}))
        if girdi:
            cikti[ad] = girdi
    return cikti


def eksik_turetilmis(metin: str) -> list[str]:
    """Sayfanin GIRDILERINI gosterip KENDISINI yazmadigi kalemler.

    AG ISTEGI YOK: karar sayfanin kendi satirlarindan veriliyor.

    NEDEN GEREKLI -- OLCULDU (2026-11-01)
    -------------------------------------
    `serbest_nakit_akisi` `KALEMLER`e eklendi ve o gunden sonra
    URETILEN sayfalarda goruluyor. Ama YAYINDAKI sayfalar eski
    haliyle duruyor ve hicbir kuyruga girmiyorlar:

        bilanco sayfasi                                326
        seri bolumu YOK  -> `goc_kuyrugu` zaten aliyor  169
        seri bolumu VAR  -> hicbir kuyrukta             157
          bunlardan girdileri tam, satiri eksik olan    141

    Yani olculup cozulmus bir eksiklik, 141 sayfada OLDUGU GIBI
    kalacakti. Ayni kusur sinifi bu depoda daha once de goruldu:
    bir yerde kanitlanan desen benzer yerlere yayilmadi.

    OLCUT GIRDILERIN VARLIGI. Satirin yoklugu tek basina kusur
    DEGIL -- bankada yatirim harcamasi yok, `serbest_nakit_akisi`
    None doner ve satir hakli olarak yazilmaz. Kuyruga yalnizca
    turetmenin MUMKUN oldugu sayfalar giriyor; yoksa adim asla
    tukenmez.
    """
    etiket = dict(KALEMLER)
    eksik = []
    for ad, girdiler in sorted(turetilmis_kalemler().items()):
        if f"| {etiket[ad]} |" in metin:
            continue
        if all(f"| {etiket[g]} |" in metin for g in girdiler):
            eksik.append(etiket[ad])
    return eksik


def _mlr(d):
    return f"{bicim.sayi(d / 1e9, 2)} milyar TL" if d is not None else "—"


def _degisim(simdi, once) -> float | None:
    """Reel yuzde degisim. TMS 29 nedeniyle TUFE ile ARITILMIYOR.

    KAP tablolari enflasyon muhasebesine gore duzenleniyor; iki donem
    de RAPOR TARIHI alim gucuyle ifade ediliyor. Uzerine TUFE
    uygulamak ayni duzeltmeyi ikinci kez yapmak -- cift sayim olur.

    HESAP `oranlar.py`NIN KORUMALI ISLEVIYLE YAPILIYOR
    --------------------------------------------------
    Burada satir ici bolme vardi ve paydada `abs(once)` kullaniyordu:
    yani ONCEKI DEGER NEGATIFKEN de bir yuzde uretiyordu.
    `oranlar._yuzde_degisim` bunu reddediyor ve gerekcesi orada
    yazili: "Eski deger sifir ya da negatifse anlamsizdir. Zarardan
    kara gecis gibi durumlarda yuzde degisim yaniltici oldugu icin
    hesaplanmaz."

    OLCULDU, YAYINDAYDI (2026-10-15): FENER'in ozkaynagi -0,04
    milyardan 8,79 milyara cikmisti ve sayfada **%21391,8** yaziyordu.
    Negatiften pozitife gecis onemli bir haber ama YUZDE olarak
    anlamsiz; o gecis ayri bir sinyal olarak anlatilmali.

    Bu, ayni sinifin UCUNCU ornegi: kural `oranlar.py` icinde yazili,
    ikinci bir yer onu tasimadan yeniden hesapliyor (oncekiler
    `_oranlari` ve ara donem ceyrek sayisi).
    """
    # SIFIRA COK YAKIN TABAN AYRICA ELENIYOR. `_yuzde_degisim`
    # yalnizca `eski <= 0` bakiyor; 1e-9 gibi kucuk ama POZITIF bir
    # taban oradan gecer ve milyonluk bir yuzde uretir. Eski
    # koddaki bu koruma korunuyor.
    if once is not None and 0 < once < 1e-6:
        return None
    return oranlar._yuzde_degisim(simdi, once)


#: Kural `oranlar`da -- "Öne çıkan ölçümler" de ayni kurali kullaniyor.
KARSILASTIRILAMAZ_YUZDE = oranlar.KARSILASTIRILAMAZ_YUZDE
SIFIRA_YAKIN_TL = oranlar.SIFIRA_YAKIN_TL
karsilastirilamaz_mi = oranlar.karsilastirilamaz_mi


def karsilastirilamaz_kalemler(simdi, once) -> frozenset:
    """Modele ve tabloya "karsilastirilamaz" diye gidecek alanlar."""
    if once is None:
        return frozenset()
    return frozenset(
        ad for ad, _e in KALEMLER
        if karsilastirilamaz_mi(getattr(simdi, ad, None),
                                getattr(once, ad, None)))


#: Kota tukendiginde kac kez, kac dakika beklensin.
#:
#: OLCULEN ARALIK ~50 DAKIKA (gerekce uretim dongusunde, tabloyla).
#: Iki bekleme x 20 dakika olculen araligin uzerini kapsiyor.
#: Actions dakikasi bu depoda SINIRSIZ (`bilanco.yml` basinda
#: yazili), yani UZUN kosu maliyet degil -- BOS kosu maliyet.
KOTA_BEKLEME_DK = 20
KOTA_BEKLEME_HAKKI = 2

_kota_bekleme_kalan = KOTA_BEKLEME_HAKKI


def kota_bekleme_sifirla() -> None:
    """Bekleme hakkini basa alir (sinamalar icin)."""
    global _kota_bekleme_kalan
    _kota_bekleme_kalan = KOTA_BEKLEME_HAKKI


def _uyu(saniye: float) -> None:
    """Bekleme TEK YERDEN -- sinamalar bunu yamaliyor."""
    import time                                        # noqa: PLC0415
    time.sleep(saniye)


def _kota_bekle() -> bool:
    """Kota icin bekler ve mandali sifirlar. Hak kalmadiysa False.

    MANDAL SIFIRLANMADAN beklemek anlamsiz olurdu: `cf_kota_doldu`
    kosu boyunca acik kalir ve bekleyisin ardindan yine kapali
    gorunurdu -- yani bekleme hicbir sey degistirmezdi.
    """
    global _kota_bekleme_kalan
    if _kota_bekleme_kalan <= 0:
        return False
    _kota_bekleme_kalan -= 1
    print(f"  kota tukendi -- {KOTA_BEKLEME_DK} dk bekleniyor "
          f"(kalan hak {_kota_bekleme_kalan})")
    _uyu(KOTA_BEKLEME_DK * 60)
    try:
        import yorumcu                                 # noqa: PLC0415
        yorumcu.cf_kotasini_sifirla()
    except ImportError:                                # pragma: no cover
        return False
    return True


def _saglayici_kapandi() -> bool:
    """Ucretsiz saglayici BU KOSUDA kapandi mi.

    AYRI ISLEV, ICE AKTARMA ICERIDE: `yorumcu` modulu ag ve ortam
    degiskeni okuyor; modul basinda ice aktarmak sinamalari ona
    bagimli kilardi. Ice aktarilamazsa KAPALI DEGIL sayiliyor --
    bilinmezlik yuzunden uretimi durdurmak, calisan bir kosuyu
    bosuna kesmek olurdu.

    Anthropic yolunda mandal yok; o zaman da False donuyor ve hat
    eskisi gibi isliyor.
    """
    try:
        import yorumcu                                # noqa: PLC0415
    except ImportError:                                # pragma: no cover
        return False
    return bool(getattr(yorumcu, "cf_kota_doldu", lambda: False)())


def degisim_haritasi(simdi, once) -> dict:
    """{alan: reel yuzde degisim} -- modele verilecek hazir hesaplar.

    NEDEN AYRI ISLEV
    ----------------
    Satir ici bir sozluk kurulumuydu ve MUTASYON KACTI: `{}` yazmak
    sinamayi gecip alani OLU birakiyordu. Cagrinin `degisimler=`
    anahtarini TASIDIGINI gormek yetmiyor; icinde gercekten deger
    OLDUGU da sinanmali. Adi olan bir islev dogrudan sinanabiliyor.

    HESAP BURADA YAPILMIYOR: `_degisim`e devrediliyor, cunku o
    `oranlar._yuzde_degisim`e EK olarak sifira cok yakin tabani da
    eliyor. Sayfadaki tablo da ayni cagriyi kullaniyor -- modele
    giden yuzde ile okura basilan yuzde AYNI hesabin sonucu.
    """
    # KARSILASTIRILAMAZ KALEM MODELE YUZDE OLARAK GITMIYOR -- tablo
    # ayni karari `govde_kur`da veriyor. `_degisim` SAF kaliyor:
    # `oranlar._yuzde_degisim`in aynasi olmasi ayrica sinaniyor.
    return {ad: (None if karsilastirilamaz_mi(
                getattr(simdi, ad, None),
                getattr(once, ad, None) if once else None)
                 else _degisim(getattr(simdi, ad, None),
                               getattr(once, ad, None) if once else None))
            for ad, _etiket in KALEMLER}


def govde_kur(kod, unvan, sektor, donem, d, oran, medyan, n, yorum,
              mali_not="", alt_sektor="",
              once=None, seri=None) -> str:
    """Sayfanin govdesi. TABLO deterministik, YORUM modelden."""
    s = []

    # OZET EN BASTA -- meta aciklama da buradan okunuyor.
    #
    # Onceden govde TABLOYLA basliyordu ve `_ozet_ayikla` ilk
    # paragraf olarak ham tabloyu aliyordu; arama sonucunda ve kart
    # ozetinde boru isaretleri gorunuyordu. Ozet bir CUMLE olmali.
    if yorum:
        s += [OZET_BASLIGI, "", yorum, ""]

    # YILLIK DEGISIM -- SEVIYE DEGIL, HAREKET.
    #
    # Bu bolum olmadan sayfa yalnizca "hasilat 662 milyar TL"
    # diyebiliyordu. Okurun sordugu soru ise degisim. Onceki yil
    # AYNI CEKIMDEN geliyor, ek istek yok.
    #
    # Yoksa bolum HIC yazilmiyor -- bos bir tablo, veri oldugunu
    # sanmaya yol acar.
    if once is not None:
        satir = []
        for ad, etiket in KALEMLER:
            sv, ov = getattr(d, ad, None), getattr(once, ad, None)
            if karsilastirilamaz_mi(sv, ov):
                satir.append(f"| {etiket} | karşılaştırılamaz |")
                continue
            y = _degisim(sv, ov)
            if y is not None:
                satir.append(f"| {etiket} | {bilanco_yorum._yuzde(y)} |")
        if satir:
            s += [f"## {donem} {DEGISIM_BASLIGI}", "",
                  "| Kalem | Reel değişim |", "| --- | ---: |", *satir, "",
                  "*Finansal tablolar TMS 29 enflasyon muhasebesine göre "
                  "düzenlenmiştir; yukarıdaki değişimler **reeldir**, "
                  "ayrıca enflasyondan arındırmak gerekmez.*", ""]

    s += [f"## {donem} dönemi ölçümleri", "",
         "| Kalem | Değer |", "| --- | ---: |"]
    for ad, etiket in KALEMLER:
        v = getattr(d, ad, None)
        if v is not None:
            s.append(f"| {etiket} | {_mlr(v)} |")

    # SON DORT DONEM -- EGILIM, TEK NOKTA DEGIL.
    #
    # Yukaridaki iki bolum "su an ne kadar" ve "gecen yila gore ne
    # kadar degisti" sorularini cevapliyor. Ikisi de IKI NOKTA, yani
    # egilim gostermiyor: tek seferlik bir sicrama ile surekli bir
    # yukselis ayni gorunuyor.
    #
    # Dort donem bir TAM yillik dongu: mevsimsel bir isletmede inis
    # mevsimden mi egilimden mi, ancak boyle ayirt ediliyor.
    #
    # EK ISTEK YOK: seri `donem_getir(seri=True)` ile AYNI cekimden
    # geliyor (olculdu: CIMSA icin 3 HTTP istegi, seri oncesiyle
    # ayni). Ayri bir cekim 325 sirkette ~975 fazladan istek olurdu.
    #
    # IKIDEN AZ DONEMDE BOLUM YAZILMIYOR: tek sutunluk bir "egilim"
    # tablosu, yukaridaki olcum tablosunu tekrar etmekten baska bir
    # sey yapmaz ve egilim oldugu izlenimi verir.
    if seri and len(seri) >= 2:
        basliklar = [ad for ad, _iso, _dd in seri]
        s += ["", SERI_BASLIGI, "",
              "| Kalem (milyar TL) | " + " | ".join(basliklar) + " |",
              "| --- |" + " ---: |" * len(basliklar)]
        for ad, etiket in KALEMLER:
            hucre = [getattr(dd, ad, None) for _a, _i, dd in seri]
            # SATIRIN TAMAMI BOSSA YAZILMIYOR -- tire dizisi, veri
            # oldugu izlenimi verir.
            if all(v is None for v in hucre):
                continue
            yazi = [bicim.sayi(v / 1e9, 2) if v is not None else "—"
                    for v in hucre]
            s.append(f"| {etiket} | " + " | ".join(yazi) + " |")
        s += ["", "*Dönemler **ardışık** çeyreklerdir ve her biri "
              "TMS 29 enflasyon muhasebesine göre düzenlenmiş "
              "tablolardan alınmıştır; aralarındaki fark **reeldir**. "
              "Yukarıdaki \"bir yıl öncesine göre\" bölümü ise aynı "
              "dönemi bir yıl öncesiyle kıyaslar — mevsimselliği "
              "dışarıda bırakmak için.*"]

    if oran and not medyan:
        # KIYAS KUMESI YOKSA BOLUM HIC YAZILMIYOR -- BOS SUTUNLA DEGIL.
        #
        # Olculdu (2026-10-14): spor kulupleri mali yillari ayni olsa
        # da AYNI UC AYI bildirmiyor. GSRAY ve BJKAS haziran-agustos
        # bilancosunu acikladi, FENER ve TSPOR hala mart-mayista. Her
        # grup IKI sirket, yani `sektor_ozet.EN_AZ_SIRKET` esigi
        # altinda ve medyan URETILMIYOR.
        #
        # Onceki kural sayfayi tumden ATLIYORDU. Ama sayfanin geri
        # kalani gercek: olcum tablosu, bir yil oncesine gore degisim
        # ve AI yorumu kiyasa bagli degil. GSRAY'in aciklanmis
        # bilancosunu haftalarca yayimlamamak, okura hicbir sey
        # vermemek demekti.
        #
        # Bos bir medyan sutunu da yazilmiyor: her satirda tire
        # gormek, kiyas yapilmis izlenimi verirdi.
        #
        # SEBEP SOYLENIYOR. "Karsilastirma yok" demek yetmez; okur
        # neden olmadigini bilmeli.
        s += ["", "## Sektör karşılaştırması bu dönem yapılmadı", "",
              f"{sektor} sektöründe **aynı dönemi bildiren** en az "
              f"{sektor_ozet.EN_AZ_SIRKET} şirket yok, bu yüzden sektör "
              f"medyanı üretilmedi ve karşılaştırma tablosu yazılmadı. "
              f"İki şirketin ortasını \"sektör medyanı\" diye sunmak, "
              f"ölçülmemiş bir şeyi ölçülmüş gibi göstermek olurdu."]
        if mali_not:
            s += ["", mali_not]
        # YON DOGRU YAZILIYOR. Ilk yazim "Aşağıdaki" diyordu ama o
        # bolumler sayfada YUKARIDA: sira "bir yil oncesine gore" ->
        # "donem olcumleri" -> bu bolum.
        s += ["", "Yukarıdaki **bir yıl öncesine göre** değişim ve ölçüm "
              "tablosu şirketin kendi geçmişine dayanıyor; onlar için "
              "kıyas kümesi gerekmiyor."]
    elif oran:
        # "AYNI DONEMI BILDIREN" IBARESI BILEREK -- OLCULDU, YAYINDAYDI.
        #
        # Medyan eskiden sektorun TAMAMINDAN kuruluyordu ve sektorde
        # baska bir uc ayi bildiren sirket varsa sonuc bozuluyordu.
        # İletişim sektorunun brut marj medyani -%32,03 cikiyordu;
        # ucu futbol kulubuydu ve donemleri mart-mayisti. Yalnizca
        # ayni donemi bildirenlerle medyan +%24,94 -- 57 puan fark.
        #
        # Kume degisti, cumle de degisti: okura kiyasin NEYE gore
        # yapildigi dogru soylenmeli.
        s += ["", KIYAS_BASLIGI, "",
              f"Karşılaştırma {sektor} sektöründe **aynı dönemi bildiren** "
              f"{n} şirketin **medyanına** göre yapılıyor. Medyan seçildi "
              f"çünkü tek bir şirketin uç değeri ortalamayı tek başına "
              f"taşıyabiliyor."]
        if mali_not:
            s += ["", mali_not]
        s += ["", "| Oran | Şirket | Sektör medyanı |",
              "| --- | ---: | ---: |"]
        for anahtar, ad in sektor_ozet.ORANLAR:
            v = oran.get(anahtar)
            if v is None:
                continue
            katsayi = anahtar in ("cari_oran", "borc_ozkaynak")
            b = ((lambda x: bicim.sayi(x, 2)) if katsayi
                 else bilanco_yorum._yuzde)
            m = medyan.get(anahtar)
            s.append(f"| {ad} | {b(v)} | {b(m) if m is not None else '—'} |")
        s += ["", "*Medyana göre konum bir sıralamadır, değerlendirme "
              "değildir. Hangi oranın yüksek olmasının iyi olduğu iş "
              "modeline göre değişir.*"]


    # ONE CIKAN OLCUMLER -- lehte / aleyhte, KURALDAN turetilmis.
    #
    # Okurun sordugu soru gercek: bu tabloda ne lehte, ne aleyhte
    # isliyor? Bunu yazmak, "iyi/kotu" demekten farkli -- fark
    # KAYNAKTA. Bir yargi kaynagini gostermez ("bu sirket guclu");
    # bir bulgu gosterir ("faaliyet nakit akisi net karin %38'i").
    # Her madde olcumunu YANINDA tasiyor.
    #
    # Sektore gore BASTIRMA var: yuksek borcluluk bankada olagan,
    # sanayide degil. Her sektorde ayni sinyali eksi saymak,
    # `sektor_okuma`da "bu olagandir" deyip burada tersini yazmak
    # olurdu -- okuru kendi sayfamiz icinde celiskiye dusururdu.
    s += one_cikan.markdown(d, once, oran, medyan, sektor)

    # SEKTOR OKUMA KILAVUZU -- DETERMINISTIK, MODELDEN DEGIL.
    #
    # TERA sayfasini zengin yapan sey model cikarimi degildi; kritik
    # cumle bir SEKTOR BILGISIYDI ("araci kurumda sirkete kalan tutar
    # brut kardir"). Sirkete gore degismeyen bir bilgiyi her sirket
    # icin ayri ayri uretmek, ayni seyi 325 kez satin almak olurdu.
    #
    # Sektor basina bir kez yazildi: marjinal maliyet SIFIR, ayni
    # sektordeki iki sayfa ayni seyi ayni sekilde soyluyor ve gelecek
    # ceyreklerde de calisiyor -- cunku bilgi KODDA, model ciktisinda
    # degil.
    #
    # Sektor taninmiyorsa bolum HIC yazilmiyor. Yanlis bir okuma
    # kilavuzu kilavuzsuzluktan kotudur: okur ona guvenip yanlis
    # kalemi okur.
    # ALT SEKTOR DE VERILIYOR -- kilavuz yanlis sirkete yazilmasin.
    # Olculdu: İletişim kilavuzu telekom icin yazilmis ama sektordeki
    # alti sirketin ucu futbol kulubu, ikisi yayinci. Gerekce
    # `sektor_okuma.ALT_KAPSAM` uzerinde yazili.
    s += sektor_okuma.markdown(sektor, alt_sektor)

    # YASAL UYARI GOVDEDE OLMAK ZORUNDA.
    #
    # OLCULDU, PAHALIYA MAL OLDU. 2026-08-20 kosusunda 277 sirket
    # `guvenlik: [YASAK] '(eksik)'` ile atlandi: `yayinlanabilir()`
    # uyariyi METNIN ICINDE ariyor, ben ise govdeye koymamistim.
    #
    # Haber tarafinda uyari sayfa sablonunun altbilgisinde duruyor ve
    # oradan geliyordu; bilanco govdesini SIFIRDAN ben kurdugum icin
    # o miras yoktu. Denetim dogru calisti, eksik olan govdeydi.
    #
    # Maliyeti sessiz degil GERCEKTI: 277 model cagrisi yapildi,
    # metinler uretildi ve HEPSI atildi. Uretimden SONRA yapilan bir
    # denetim, girdi maliyetini geri getirmiyor.
    #
    # Ayrica bu sayfa TAM OLARAK uyarinin gerekli oldugu yer: tek bir
    # sirketin mali tablosu, sektor siralamasiyla birlikte.
    s += ["", "---", "",
          "*Bu sayfa ölçülmüş mali tablo verisinden üretilmiştir ve "
          "**yatırım tavsiyesi değildir.** Sektör medyanına göre konum "
          "bir sıralamadır, değerlendirme değildir.*"]
    return "\n".join(s)


#: Ret kaydinin yazilacagi depo. Haber hatti ayni tabloyu kullaniyor.
VT = _KOK / "netaris.db"


def ret_yaz(kod: str, unvan: str, donem: str, neden: str,
            model: str, ham: str, girdi: str = "") -> None:
    """Reddedilen bilanco yorumunu `ai_ret`e yazar.

    NEDEN VAR
    ---------
    Olculdu (2026-08-28): bilanco kosusu 328 sirketten 287'sini
    atladi ve 286'sinin sebebi "girdide olmayan sayi" idi -- yani
    model, verilmeyen rakamlar uretti. O 286 kaydin TAMAMI gunluge
    basilip kayboldu; `ai_ret` tablosunda bilanco hattindan TEK
    SATIR yoktu (hepsi haber adresliydi).

    Sonucu su: hangi sayilarin uydurulduğu, hangi sektorde
    yogunlastigi, saglayici degisince duzelip duzelmedigi
    OLCULEMIYOR. Is akisindaki `saglayici` girdisi tam bu
    karsilastirma icin konmus ve olcecek verisi yok.

    Haber hatti bunu zaten yapiyor ve gerekcesi ayni satirlarla
    yazilmis: "Ilk calistirmada dokuz redden hicbirinin sebebi depoda
    yoktu ve gunluge bakmadan tani konamiyordu."

    HAM CIKTI DA SAKLANIYOR: "neden reddedildi" sorusu ancak metne
    bakarak cevaplanir. `_ham` daha once yakalanip ATILIYORDU.

    YAZAMAMAK ISI DUSURMEZ: uretim raporlamadan onemli. Depo kilitli
    ya da salt-okunursa sessizce geciliyor.
    """
    try:
        import contextlib                              # noqa: PLC0415
        import sqlite3                                 # noqa: PLC0415
        import beyin                                   # noqa: PLC0415
        # `closing` SART. `with sqlite3.connect(...)` yalnizca ISLEMI
        # kapatiyor, BAGLANTIYI degil -- dosya tanimlayicisi acik
        # kaliyor. Windows'ta bu, dosyanin silinememesine yol aciyor
        # (testte WinError 32 ile yakalandi); her yerde ise 328 sirketlik
        # bir kosuda 328 acik baglanti demek.
        with contextlib.closing(sqlite3.connect(VT)) as b, b:
            b.execute(
                "INSERT INTO ai_ret"
                " (adres, baslik, neden, model, ham, kayit_ani)"
                " VALUES (?,?,?,?,?,?)",
                (f"bilanco:{kod}:{donem}", (unvan or kod)[:200],
                 neden or "", model or "", (ham or "")[:2000],
                 beyin.simdi()))
    except Exception as e:                             # pragma: no cover
        print(f"    (ret kaydedilemedi: {e})")
    _ret_defterine_yaz(kod, unvan, donem, neden, model, ham, girdi)


#: Bu kadar ICERIK reddinden sonra eski sayfa model beklemeden, kural
#: ozetiyle yenileniyor -- bkz. `kural_ozeti`.
#:
#: IKI, UC DEGIL: olculdu (2026-12-23..25) -- bir kez reddedilip
#: ikinci gece gecen sayfalar oldu (ALKLC, RUBNS), ama iki kez
#: reddedilen yedi sayfanin HICBIRI ucuncude gecmedi. Her ek deneme
#: haber yorumlariyla paylasilan kotadan bir cagri.
ICERIK_RET_ESIGI = 2

#: Sayaca GIRMEYEN retler: icerikle ilgisi olmayan, saglayici/kota
#: kaynakli olanlar. Kota dolunca reddedilen sayfa "model bu sayfada
#: basarisiz" demek degil; saymak kotanin bedelini sayfaya odetirdi.
_ICERIK_DISI_RET = re.compile(r"^\s*(saglayici|sağlayıcı)|HTTP \d{3}",
                              re.IGNORECASE)


def icerik_ret_sayisi(kod: str, donem: str) -> int:
    """`ai_ret`te bu sayfanin ICERIK sebebiyle kac kez reddedildigi.

    Veritabani otomasyon akisinda geri yaziliyor, yani sayac geceler
    boyunca kaliyor. Okunamazsa 0 -- kural ozetine KARAR VERDIREMEZ,
    sayfa eskisi gibi modeli bekler.
    """
    try:
        import contextlib                              # noqa: PLC0415
        import sqlite3                                 # noqa: PLC0415
        with contextlib.closing(sqlite3.connect(VT)) as b:
            satirlar = b.execute(
                "SELECT neden FROM ai_ret WHERE adres = ?",
                (f"bilanco:{kod.upper()}:{donem}",)).fetchall()
    except Exception:                                  # noqa: BLE001
        return 0
    return sum(1 for (nd,) in satirlar
               if nd and not _ICERIK_DISI_RET.search(nd))


def kural_ozeti(d, once, oran, medyan, sektor: str,
                en_cok: int = 4) -> str:
    """Sayfanin kendi olcumlerinden, MODEL OLMADAN kurulan ozet.

    NEDEN VAR -- OLCULDU (2026-12-26)
    ---------------------------------
    Defter revizyonu 150 bilanco sayfasini bayatlatti ve yeniden
    uretim 135'ini yeniledi. YAPRK, KATMR, EYGYO, RTALB, DOFRB, RODRG
    ve EUKYO her gece reddedildi (oran yonu fiili sayilarla celisiyor).
    "Yorumsuz sayfa yayimlanmiyor" karari yuzunden bu sayfalar ESKI
    tablolariyla yayinda kaldi -- YAPRK hasilati defterden 26 puan
    farkli, "reel" etiketiyle. Yanlis tablo, kural ozetinden kotu.

    Ozet `one_cikan.bulgular`in maddeleri: sayfanin "Öne çıkan
    ölçümler" bolumuyle AYNI islev, ayni veri. Her madde dayandigi
    rakami tasiyor ve yon onun isaretinden okunuyor -- model fiil
    secmiyor, yani oran yonu kusuru yapisal olarak olusamiyor.

    YENI SAYFADA KULLANILMIYOR: yalnizca yayindaki eski sayfanin
    ICERIK_RET_ESIGI kez reddedildigi durumda (bkz. `main`). Bos
    donerse sayfa eskisi gibi atlanir.
    """
    lehte, aleyhte = one_cikan.bulgular(d, once, oran, medyan, sektor)
    yarim = max(1, en_cok // 2)
    secilen = lehte[:yarim] + aleyhte[:yarim]
    # Bir taraf bossa digerinin payi kullaniliyor.
    if len(secilen) < en_cok:
        secilen += (lehte[yarim:] + aleyhte[yarim:])[:en_cok - len(secilen)]
    metin = " ".join(b.metin.strip() for b in secilen).strip()
    return metin or karsilastirilamaz_cumlesi(d, once)


def karsilastirilamaz_cumlesi(d, once) -> str:
    """Bulgu yoksa: tablonun "karşılaştırılamaz" dedigi kalemler.

    OLCULDU (2026-12-30, EUKYO): Finans sektorunde marj, nakit,
    borc ve cari kurallari bastiriliyor (`one_cikan.BASTIRMA`); kalan
    tek kural ozkaynak karliligi ve sektor medyani 0,13 -- taban
    (1,0) altinda. Kural ozeti BOS cikti ve sayfa uc gece "kural
    özeti boş" diye atlandi; yayinda kalan eski ozet "Hasılatın %84,3
    düşmesi" diyordu, oysa hasilat bugun karsilastirilamaz.

    Bu cumle yeni bir iddia KURMUYOR: sayfanin kendi tablosunun
    soyledigini soyluyor, yon fiili tasimiyor.
    """
    k = karsilastirilamaz_kalemler(d, once)
    adlar = [e for a, e in KALEMLER if a in k]
    if not adlar:
        return ""
    # Ilk ad buyuk harfle; ardindakiler cumle icinde ("brüt kâr").
    # Kisaltma (FAVÖK) oldugu gibi kaliyor.
    adlar = adlar[:1] + [e if e.isupper() else e[0].lower() + e[1:]
                         for e in adlar[1:]]
    liste = (adlar[0] if len(adlar) == 1
             else ", ".join(adlar[:-1]) + " ve " + adlar[-1])
    return (f"{liste} bir yıl öncesiyle karşılaştırılamıyor: değerlerden "
            f"biri sıfıra çok yakın ya da değişim %1000'i aşıyor, yani "
            f"yüzde bir büyüklük ölçmüyor.")


#: Reddedilen yorumlarin GERI YAZILAN defteri.
RET_DEFTERI = _KOK / "kaynak" / "bilanco_ai_ret.json"

#: Defterde tutulan en fazla kayit. Sinirsiz liste bu depoda uc kez
#: isirdi (bkz. sayfa boyu kusuru): dosya buyudukce her kosu onu
#: yeniden yaziyor ve diff anlamsizlasiyor.
RET_DEFTERI_SINIRI = 80

#: Saklanan ham metnin tavani. Teshis icin ilk paragraf yetiyor.
RET_HAM_SINIRI = 700


def yakin_girdiler(neden: str, girdi: str, en_cok: int = 3) -> dict:
    """Reddedilen her sayi icin GIRDIDEKI en yakin degerleri dondurur.

    NEDEN GEREKLI
    -------------
    Defter "girdide olmayan sayi: 54" diyordu ve girdinin kendisini
    saklamiyordu. Yani defterin var olma sebebi olan soru --
    "model uydurdu mu, yoksa gercek bir girdiyi yuvarladi mi?" --
    deftere bakarak CEVAPLANAMIYORDU. Olculdu (2026-11-01, kosu
    #66): 78 denemenin 18'i atlandi, 12'si bu sebeple; hicbirinin
    girdisi kayitli degildi.

    Tum girdi saklanmiyor (kilobaytlarca metin, her kosuda diff'i
    anlamsizlastirir); karari veren SAYILAR saklaniyor. "54 ->
    [53.7, 51.2]" bir yuvarlama, "4600 -> [46.0, 12.3]" bir uydurma
    oldugunu tek bakista gosteriyor.
    """
    try:
        import sys as _sys                             # noqa: PLC0415
        if str(_KOK / "ai") not in _sys.path:
            _sys.path.insert(0, str(_KOK / "ai"))
        import yorumcu as _y                           # noqa: PLC0415
        degerler = sorted(_y._sayilar(girdi or ""))
    except Exception:                                  # noqa: BLE001
        return {}
    if not degerler:
        return {}
    cikti: dict[str, list[float]] = {}
    ham = (neden or "").split(":", 1)[-1]
    for parca in ham.split(","):
        p = parca.strip()
        try:
            s = float(p)
        except ValueError:
            continue
        yakin = sorted(degerler, key=lambda x: abs(x - s))[:en_cok]
        cikti[p] = [round(x, 4) for x in yakin]
    return cikti


def _ret_defterine_yaz(kod: str, unvan: str, donem: str, neden: str,
                       model: str, ham: str, girdi: str = "") -> None:
    """Reddi `bilanco_ai_ret.json`a ekler -- SQLite'in YANINA.

    NEDEN SQLITE YETMIYOR
    ---------------------
    `ret_yaz` kayitlari `haber_botu/netaris.db`ye yaziyor ve
    gerekcesi ustte yazili: "hangi sayilarin uydurulduğu ...
    OLCULEMIYOR". Ama BILANCO IS AKISI o dosyayi GERI YAZMIYOR --
    `bilanco.yml` yalnizca bes yolu asamaya aliyor ve veritabani
    onlardan biri degil. Yani kayitlar kosucu sonunce yok oluyor ve
    islevin varlik sebebi hic gerceklesmiyor.

    OLCULDU (2026-10-31): depodaki `ai_ret` tablosunda bilanco
    adresli 99 satir var ve HEPSI "saglayici yok" -- yani yalnizca
    yerel kosulardan. CI'nin urettigi "girdide olmayan sayi"
    redlerinden depoda TEK SATIR yok. Koşu #64'te dort sayfa bu
    sebeple yazilmadi (GARFA, ARCLK, AAGYO, AYES) ve ARCLK aylardir
    ayni sebeple sayfasiz.

    VERITABANI GERI YAZMA LISTESINE EKLENEMEZ. Haber hatti onu her
    ~50 dakikada bir yaziyor; 47 MB'lik ikili bir dosyayi iki akisin
    yazmasi, birinin otekinin satirlarini SESSIZCE ezmesi demek. Bu
    depoda geri yazma yarisi zaten uc kez yasandi. Bu defteri
    YALNIZCA bilanco hatti yaziyor, yani yarisacak kimse yok.

    YAZAMAMAK ISI DUSURMEZ: uretim raporlamadan onemli.
    """
    try:
        import datetime as _dt                          # noqa: PLC0415
        kayitlar = []
        if RET_DEFTERI.is_file():
            _d = json.loads(RET_DEFTERI.read_text(encoding="utf-8"))
            kayitlar = _d.get("kayitlar") or []
        kayitlar.append({
            "kod": kod,
            "unvan": (unvan or kod)[:200],
            "donem": donem,
            "neden": neden or "",
            "model": model or "",
            "ham": (ham or "")[:RET_HAM_SINIRI],
            "an": _dt.datetime.now(_dt.timezone.utc).isoformat(
                timespec="seconds"),
            # KARARI VEREN KANIT: reddedilen sayiya en yakin
            # girdi degerleri. Gerekcesi `yakin_girdiler` icinde.
            "yakin": yakin_girdiler(neden, girdi),
        })
        # EN YENILER KALIYOR: teshis son kosulara bakiyor.
        kayitlar = kayitlar[-RET_DEFTERI_SINIRI:]
        RET_DEFTERI.write_text(
            json.dumps({"aciklama": "Reddedilen bilanco AI yorumlari; "
                                    "en yeni kayitlar sonda.",
                        "sinir": RET_DEFTERI_SINIRI,
                        "kayitlar": kayitlar},
                       ensure_ascii=False, indent=1),
            encoding="utf-8")
    except Exception as e:                             # noqa: BLE001
        print(f"    (ret defterine yazilamadi: {e})")


def kiyas_kumesi(v: dict, kod: str,
                 bitisler: dict | None = None) -> tuple[dict, int, str, str]:
    """Sirketin KIYASLANACAGI medyan, sirket sayisi, donem adi, aciklama.

    NEDEN SEKTOR TEK BIR KUME DEGIL
    -------------------------------
    Olculdu (2026-10-13): sektordeki sirketler AYNI UC AYI
    bildirmiyor. Spor kuluplerinin mali yili 31 Mayis'ta bitiyor
    (GSRAY, FENER, BJKAS, TSPOR) ve son bildirdikleri donem
    mart-mayis; ayni sektordeki TTKOM'un donemi nisan-haziran.

    Iki ayri zaman araligini ayni medyanda toplamak, farki tek
    basina mevsimsellikten dogurur. Olculen sonuc: İletişim
    sektorunun brut marj medyani -%32,03 cikiyordu; yalnizca ayni
    donemi bildirenlerle +%24,94.

    OLCUT BITIS TARIHI, MALI YIL SONU DEGIL. ARENA'nin mali yili
    martta bitiyor ama bildirdigi uc ay nisan-haziran, yani TTKOM
    ile AYNI -- onu ayirmak gereksiz bir ayrim olurdu.

    Donem adi ay adlariyla yaziliyor: kaynagin "Q1 2027" etiketi
    Ekim 2026'da okuru yanlis yere goturur.

    BITISI COZULEMEYEN SIRKET ANA KUMEDE KALIYOR: ayrim yapmanin
    ispat yuku ayrim yapanda. Kaynaktaki gecici bir aksaklik sirketi
    sessizce kiyassiz birakmamali.
    """
    # MALI TAKVIM OKURA SOYLENIYOR.
    #
    # Mali yili aralikta bitmeyen sirkette "2026 mart-mayis donemi"
    # basligi dogru ama EKSIK: okur neden baska bir aralik gorduyunu
    # bilmiyor. Olculen bilgi sayfada kullanilmazsa olculmemis
    # sayilir.
    ay = (v.get("mali") or {}).get(kod)
    mali_not = ""
    if ay:
        mali_not = (f"Şirketin mali yılı {bilanco_ag.ay_adi(ay)} "
                    f"sonunda bitiyor, takvim yılıyla örtüşmüyor; "
                    f"bu yüzden dönemi ay adlarıyla yazılıyor.")
    # DONEM BITISI EN TAZE BILINEN KAYNAKTAN.
    #
    # NEDEN SEKTOR OZETI TEK BASINA YETMIYOR -- OLCULDU (2026-11-01)
    # -------------------------------------------------------------
    # Ozetteki `bitis[kod]` yalnizca o sektorun TAMAMI cekildiginde
    # guncelleniyor ve bu, kaynagin kosu basina verdigi ~82 istekle
    # buyuk sektorlerde MUMKUN DEGIL (Sanayi 70 sirket; yarim cekim
    # kapsam korumasina takilip atiliyor). Olculdu: veri adimi
    # #58-#64 arasinda 11 sektorun 11'ini "KAYNAK REDDEDIYOR" ile
    # atladi, yani ozet DONDU.
    #
    # Ozet donunca sirket yeni ceyrege GECEMIYOR: etiket buradan
    # geliyor ve `kuyruk_kur` bayatlik kararini da bu etiketle
    # veriyor. Kullanicinin gordugu "biz 3. ceyrek donemindeyiz ama
    # sayfalar 2. ceyrek" durumunun mekanizmasi tam olarak budur.
    #
    # NOBET DEFTERI AYNI BILGIYI SIRKET BASINA TEK ISTEKLE veriyor
    # ve o istek ZATEN yapiliyor (`bilanco_nobetci` her kosuda bir
    # dilim sirkete `mali_takvim` soruyor). Yani ek maliyet YOK --
    # olculmus ama kullanilmayan bir veri vardi.
    #
    # MEDYAN UYDURULMUYOR. Etiket ilerlerse ve o donemin kiyas
    # grubu henuz yoksa `donem_gruplari` bos doner, medyan bos
    # kalir ve sayfa KIYASSIZ yazilir -- hattin zaten var olan ve
    # gerekcesi yazili davranisi. Dort ay once bitmis bir donemi
    # anlatan sayfa, kiyas bolumu olmayan guncel bir sayfadan daha
    # kotudur; kiyas bolumu sektor tazelendiginde geliyor.
    #
    # DAHA ESKISI KAZANMIYOR: iki kaynaktan YENI olan aliniyor.
    # Defter bayatsa (sirkete sira gelmediyse) ozet aynen gecerli.
    # "YENI MI" KARARI TEK YERDEN: `bilanco_nobetci.daha_yeni`.
    # Ayni kiyasi burada yeniden yazmak, takvim disi mali yil
    # ayrimini (etiket yerine TARIH) ikinci kez tanimlamak olurdu.
    iso = (v.get("bitis") or {}).get(kod)
    _defter_iso = (bitisler or {}).get(kod.upper())
    if _defter_iso:
        import bilanco_nobetci as _nb                 # noqa: PLC0415
        if _nb.daha_yeni(_defter_iso, iso):
            iso = _defter_iso
    ana = v.get("ana_donem") or ""
    # ETIKET COGUNLUGA DEGIL TARIHE BAGLI -- OLCULDU (2026-10-13).
    #
    # Ilk surum ana gruba SEKTORUN takvim etiketini veriyordu.
    # İletişim sektoru bunu curuttu: yedi sirketin DORDU futbol
    # kulubu, yani ana donem 2026-05-31 oldu ve FENER "2026 2.
    # çeyrek" etiketini devraldi -- oysa donemi mart-mayis.
    #
    # `donem_etiketi` takvim ceyregiyse alisilmis adi ("2026 2.
    # çeyrek"), degilse ay adlarini veriyor. Hangi grubun cogunlukta
    # oldugu artik etiketi etkilemiyor.
    etiket = (bilanco_ag.donem_etiketi(iso, bilanco_ag.VARSAYILAN_CEYREK)
              if iso else v["donem"])
    if not iso or iso == ana:
        return (v.get("medyan") or {}, v.get("sirket_sayisi") or 0,
                etiket, mali_not)
    g = (v.get("donem_gruplari") or {}).get(iso) or {}
    return (g.get("medyan") or {}, g.get("sirket_sayisi") or 0,
            etiket, mali_not)


def donem_celiskisi(donem: str, seri: list) -> str:
    """Yayimlanacak ETIKET, cekilen verinin KENDI donemiyle celisiyor mu.

    Celiski varsa aciklama, yoksa bos dizge.

    NEDEN GEREKLI -- OLCULDU, YAYINDAYDI (2026-11-01)
    -------------------------------------------------
    ETIKET ile VERI iki ayri kaynaktan geliyor:

        etiket : `kiyas_kumesi` -> `sektor_ozet.json`daki `bitis[kod]`
        veri   : `donem_getir`  -> kaynak, HER ZAMAN en yeni donem

    Ikisi karsilastirilmiyordu. Ozet bir kosu geride kalinca sayfa
    bir donemi SOYLUYOR, baska bir donemi GOSTERIYOR:

        2026-2-ceyrek-akbnk.md
          baslik     AKBANK T.A.Ş. 2026 2. çeyrek bilanço analizi
          seri basi  2026 3. çeyrek          <- kendi tablosu
          ozet       Q2 yorumu               <- sakli AI metni

    Olculdu: 331 bilanco sayfasinin BESI boyleydi ve besinin de
    dogru etiketli bir IKIZI vardi (AGESA, AKBNK, ANHYT Q3 verisini
    Q2 basligiyla; ALGYO Q1 verisini Q2 basligiyla; MAVI
    mayis-temmuz verisini Q2 basligiyla).

    ALGYO YONU TERSINE CEVIRIYOR ve tani bu yuzden kesin: orada
    ozet veriden ILERIDEYDI. Yani kusur "kaynak ozetten yeni" degil,
    "ikisi hic karsilastirilmiyor".

    Ayni kusur sinifi bu depoda bir kez daha yayina cikti
    (`bilanco_tazele.sayfa_tazele` icindeki ASUZU olcumu) ve o zaman
    eklenen koruma SAYFA ile OZETI karsilastiriyor. O karsilastirma
    bunu yapisal olarak YAKALAYAMAZ: her ikisi de Q2 derken yanlis
    olan ucuncusu, yani verinin kendisidir.

    OLCUT CEKILEN SERININ ILK ADIMI. `donem_getir` onu kaynagin
    kendi bitis tarihinden turetiyor (`_seri_bitis`), yani etiketle
    AYNI islevden (`bilanco_ag.donem_etiketi`) geciyor --
    karsilastirma elma ile elma.

    YER TUTUCU ETIKET DIYE BIR SEY ARTIK YOK -- bu paragraf
    degisti (2026-11-24). Eski yazim soyle diyordu: "kaynak bitis
    tarihlerini vermediyse seri etiketi '-1 dönem' gibi bir yer
    tutucu olur; onu celiski saymak olcemedigimiz bir seyi kusur
    ilan etmek olurdu". O muafiyet SESSIZ BIR DELIKTI: yer tutucu
    etiketli sayfa buradan muaf gecti ve YAYINA CIKTI
    (`2026-3-ceyrek-karcl.md`, "-0 dönem | -1 dönem | -2 dönem").
    Celiskiyi yakalamayan koruma, yakalamadigi seyi onaylamis olur.

    `bilanco_ag.donem_getir` artik bitis tarihi olmayan adimi
    SERIYE HIC KOYMUYOR; yani `seri[0][1]` ya dolu ya da seri bos.
    Burada tarihe bakan muafiyet bu yuzden KALDIRILDI -- okuyani
    olmayan bir dalin yillarca sessiz kalmasi, bu depoda yazili
    bir kusur sinifi.
    """
    if not seri:
        return ""
    cekilen = (seri[0][0] or "").strip()
    if not cekilen or not donem:
        return ""
    if cekilen == donem.strip():
        return ""
    # BITIS TARIHI MESAJDA KALIYOR: "hangi donem cekildi" sorusunun
    # cevabi etiket degil TARIH. Tarihe BAKAN muafiyet kaldirildi,
    # tarihi RAPORLAYAN kisim kalmali -- onarim kuyrugundaki sebep
    # metni bu tarihle okunuyor.
    iso = (seri[0][1] or "").strip()
    return f"etiket {donem.strip()!r}, çekilen veri {cekilen!r} ({iso})"


#: Bu kosuda verisi DEFTERDEN okunan kodlar.
#:
#: Modul duzeyinde cunku iki ayri yer okuyor: `sirket_isle` yaziyor,
#: ana dongu nezaket beklemesini atlamak icin ve kosu gunlugu icin
#: okuyor. Donus degerine eklemek `sirket_isle`in demetini
#: degistirirdi ve onu cagiran sinamalar sessizce kirilirdi.
DEFTERDEN: set[str] = set()


def sirket_isle(kod, bilgi, sektor, donem, oran, medyan, n,
                kuru=False, mali_not="", bitis_iso="",
                kural: bool = False) -> tuple[bool, str]:
    # Ozet dosyasi eski hesabi tasiyabilir: marj tavani BURADA da.
    oran = oranlar.anlamli_oranlar(oran)
    alt_sektor = bilgi.get("alt_sektor") or ""
    # VERI ONCE DEFTERDEN, SONRA AGDAN.
    #
    # Bu adim veri adimiyla AYNI sayfalari cekiyordu ve veri
    # adimindan ONCE kosuyor; olculdu (kosu #117): 60 sirketlik
    # sinirda 180 istek, ardindan veri adimi basladiginda "KAYNAK
    # KAPANDI" ve on bir sektorun dokuzu tazelenmedi.
    #
    # DEFTER AGIN YERINE GECIYOR, TURETMENIN YERINE GECMIYOR: saklanan
    # sey ham cekim, `donem_getir` icindeki butun hesap aynen kosuyor.
    #
    # BITIS ESITLIGI BIRINCIL KORUMA. Ozet bu sirket icin hangi donem
    # bitisini gosteriyorsa defterin de onu tasimasi gerekiyor; yoksa
    # kayit YOK sayilir ve aga dusuluyor. Bu olmadan sayfa bir donemi
    # soyleyip baskasinin rakamlarini gosterebilirdi -- bu depoda
    # "etiket veriyle karsilastirilmali" diye yazili bir kusur sinifi.
    _defter = None
    try:
        _defter = bilanco_defteri.oku(
            kod, bilanco_ag.VARSAYILAN_CEYREK, bitis=bitis_iso or "")
    except OSError:
        _defter = None
    d, once, eksik, seri = bilanco_ag.donem_getir(
        kod, donem, sektor_tr=sektor, ciftli=True, seri=True,
        tablolar=_defter)
    if _defter is not None:
        DEFTERDEN.add(kod.upper())
    if d is None:
        return False, "eksik: " + ", ".join(eksik[:3])

    # ETIKETI VERISIYLE CELISEN SAYFA URETILMIYOR -- bkz.
    # `donem_celiskisi`.
    #
    # YENIDEN ETIKETLEMEK COZUM DEGIL: sayfanin AI yorumu ve sektor
    # medyani eski doneme ait. Yeni etiketi yazmak, Q2 yorumunu Q3
    # basligi altinda yayimlamak olurdu -- ayni kusurun ters yonu.
    #
    # ATLAMAK KUYRUGU TIKAMIYOR, TAM TERSI: sirket bu kosuda
    # yazilmiyor ama `kuyruk_kur` onu "sayfasi var, donemi eski"
    # sayarak oncelik 0'a aliyor. Ozet bir sonraki veri adiminda
    # ilerledigi an dogru etiketle, kendi yorumuyla uretilecek.
    celiski = donem_celiskisi(donem, seri)
    if celiski:
        return False, f"dönem çelişkisi: {celiski}"

    # SIRKETIN KENDI ORANI, SAYFANIN KENDI VERISINDEN.
    #
    # Oran eskiden `sektor_ozet.json`dan geliyordu; seviye tablosu
    # ise burada TAZE cekilen `d`den. Ikisi ayri kaynak oldugu icin
    # ayni sayfada IKI AYRI DONEM anlatilabiliyordu ve olculdu
    # (2026-10-13): 258 bilanco sayfasinin 203'u boyleydi.
    #
    # Ara donemin kac ceyrekten olustugunu tek kaynaga baglamak o
    # kusuru kapatti ama KURAL duzeyinde kapatti. Burada YAPISAL
    # olarak kapaniyor: oran, sayfanin gosterdigi tablonun ta
    # kendisinden turetiliyor, yani ayrilmasi imkansiz.
    #
    # MEDYAN YINE OZETTEN: o kesitsel bir istatistik, tek sirketin
    # verisinden uretilemez.
    kendi = uret_bilanco._oranlari(d)
    if kendi:
        oran = kendi
    # ONCEKI DONEMIN ORANI AYNI ISLEVDEN: tanim farki yon iddiasini
    # sahte bir celiskiye cevirirdi.
    oran_once = uret_bilanco._oranlari(once) if once is not None else {}

    # DEGISIMLER SAYFAYI KURAN HESAPTAN GELIYOR.
    #
    # `govde_kur` ayni `_degisim`i kullaniyor, yani modele verilen
    # yuzde ile sayfada basilan yuzde AYNI cagrinin sonucu. Ikisini
    # ayri hesaplamak, bu depoda uc kez yasanan kusur sinifi: kural
    # `oranlar.py`de yaziliyken ikinci bir yer onu tasimadan yeniden
    # hesapliyor.
    girdi = bilanco_yorum.girdi_kur(
        kod, bilgi["unvan"], sektor, donem, simdi=d, once=once,
        oranlar_kendi=oran, medyanlar=medyan, sirket_sayisi=n,
        degisimler=degisim_haritasi(d, once), oranlar_once=oran_once,
        karsilastirilamaz=karsilastirilamaz_kalemler(d, once))

    if kural:
        # MODEL CAGRILMIYOR -- bkz. `kural_ozeti`. Asagidaki suzgec,
        # oran yonu ve guvenlik kapilari AYNEN kosuyor.
        metin = kural_ozeti(d, once, oran, medyan, sektor)
        model, sebep, ham = "kural", "kural özeti boş", ""
    else:
        metin, model, sebep, ham = bilanco_yorum.yorum_uret(girdi)
    # CELISKILI YON CUMLELERI YAYINDAN ONCE ATILIYOR (2026-12-20).
    # Cumle duzeyinde: tek kotu cumle butun yorumu harcamasin. Hepsi
    # giderse yorum yok -- ve yorumsuz sayfa yayimlanmiyor.
    if metin:
        _ozgun = metin
        metin, _etiket, _birim, _atilan = ozet_suzgeci(
            metin, d, once, oran, oran_once, medyan)
        for _e in _etiket:
            print(f"  {kod}: etiket düzeltildi -- {_e}")
        for _e in _birim:
            print(f"  {kod}: birim düzeltildi -- {_e}")
        for _a in _atilan:
            # TAM CUMLE: 140 karakterde kesilen gunluk 2026-12-21'de
            # uc atmanin (TERA, GRNYO, OZATD) sebebini okunamaz kildi.
            print(f"  {kod}: cümle atıldı -- {_a}")
        if not metin:
            sebep = "çelişkili yön: " + _atilan[0][:120]
            ham = ham or _ozgun
    # ORAN YONU VERIYE KARSI. Sayi denetimi gecirir (her sayi girdide);
    # yanlis olan fiil. Ret ayni defterden gidiyor: "yorum yok" ile
    # ayni sonuc, ayri tani.
    if metin:
        _kusur = bilanco_yorum.oran_yonu_kusuru(metin, oran, oran_once)
        if _kusur:
            ret_yaz(kod, bilgi.get("unvan", ""), donem,
                    f"oran yönü: {_kusur}", model, metin, girdi)
            return False, f"oran yönü: {_kusur}"
    if not metin:
        # YORUMSUZ SAYFA YAYIMLANMIYOR -- bkz. modul basi.
        ret_yaz(kod, bilgi.get("unvan", ""), donem, sebep, model, ham,
                girdi)
        return False, f"yorum yok: {sebep}"

    govde = govde_kur(kod, bilgi["unvan"], sektor, donem, d, oran,
                      medyan, n, metin, mali_not=mali_not,
                      alt_sektor=alt_sektor, once=once, seri=seri)

    tamam, bulgular = guvenlik.yayinlanabilir(govde)
    if not tamam:
        # BU RET DE KAYDEDILIYOR. Ikinci basarisizlik bicimi ve
        # birincisinden AYRI bir tani gerektiriyor: sayi uydurma
        # modelin sorunu, guvenlik takilmasi SABLONUN ya da yonergenin
        # sorunu olabilir. Ayirt edebilmek icin ikisi de depoda.
        ret_yaz(kod, bilgi.get("unvan", ""), donem,
                f"güvenlik: {bulgular[0] if bulgular else '?'}",
                model, metin)
        return False, f"güvenlik: {bulgular[0] if bulgular else '?'}"

    if kuru:
        return True, "kuru çalışma"
    yol = yayin.yaz_sektorel(
        govde=govde, sirket=bilgi["unvan"], kod=kod, donem=donem,
        sektor=sektor,
        kaynak="Çeyreklik mali tablolardan türetildi; sektör medyanı "
               "Netaris hesabı")
    return True, str(yol.name)


def bitis_haritasi(ozet: dict) -> dict:
    """kod -> donem bitis tarihi (ISO). Iki kaynaktan birlestiriliyor.

    SEKTOR OZETI AUTORITE ama KAPSAMI DAR: `bitis` alani yalnizca
    yeni kodla tazelenmis sektorlerde var (olculdu 2026-10-16:
    324 sirketin 31'i).

    NOBET DEFTERI daha genis: nobetci her kosuda 60 sirkete bakiyor
    ve her birinin son donem bitisini yaziyor -- 234 kayit, ozetteki
    sirketlerin 214'u. Ek istek YOK, zaten toplanmis veri.

    Ozet once geliyor: o, sayfanin kuracagi veriyle AYNI kosuda
    olculdu; nobetci kaydi daha eski olabilir.
    """
    harita: dict[str, str] = {}
    try:
        import json                                  # noqa: PLC0415
        nobet = json.loads(
            (DEFTER.parent / "bilanco_nobet.json").read_text(
                encoding="utf-8"))
        for kod, iso in (nobet.get("sirket") or {}).items():
            if isinstance(iso, str) and iso:
                harita[kod.upper()] = iso
    except (OSError, ValueError):
        pass
    for v in ozet.values():
        if isinstance(v, dict):
            for kod, iso in (v.get("bitis") or {}).items():
                if iso:
                    harita[kod.upper()] = iso
    return harita


def _tazelik(iso: str) -> int:
    """Siralama anahtari: KUCUK = daha taze. Bilinmiyorsa en sona.

    BILINMEYEN NEDEN SONA: o sirketin ne zaman bildirdigini
    BILMIYORUZ ve bilmedigimizi one cikarmak, olculmemis bir
    tazeligi olculmus gibi sunmak olurdu. Nobetci her kosuda 60
    sirkete bakiyor, yani bilinmeyenlerin sayisi kendiliginden
    azaliyor.
    """
    if not iso:
        return 0
    try:
        return -int(iso.replace("-", ""))
    except ValueError:
        return 0


_DORT_HANE = re.compile(r"-?%\s?(\d{1,3}(?:\.\d{3})+|\d{4,})(?:,\d+)?")


#: Yuzdesi bir DEGISIM degil SEVIYE olan bolumler -- olculdu
#: (2026-12-27). Yeniden uretim bunlari degistiremez: sektor tablosu
#: oranin kendisi ("| Net kâr marjı | %12583,9 |", METRO), "Öne çıkan"
#: maddesi nakit/kar orani ("net kârın -%18519 kadarı", CWENE). Eski
#: olcut sayfanin tamamina bakiyordu; bu sayfalar her gece yeniden
#: uretildi ve kuyrugun basini tuttu: 22:30 ve 23:30 kosularinin
#: yazdigi 23'er sayfanin 20'si AYNI sayfalardi.
SEVIYE_BOLUMLERI = ("## Sektör içindeki konum", "## Öne çıkan ölçümler")


def _yuzde_sayisi(m) -> float | None:
    """`_DORT_HANE` eslesmesinin mutlak degeri (ondalik dahil)."""
    try:
        return float(m.group(0).lstrip("-%– ").replace("%", "").strip()
                     .replace(".", "").replace(",", "."))
    except ValueError:
        return None


def _bolumler(metin: str) -> list[str]:
    return metin.split("\n## ")


def _seviyesiz(metin: str) -> str:
    """Metin, SEVIYE_BOLUMLERI cikarilmis halde."""
    return "\n## ".join(
        b for b in _bolumler(metin)
        if not any(("\n" + "## " + b).startswith("\n" + s)
                   or b.startswith(s) for s in SEVIYE_BOLUMLERI))


def _seviye_degerleri(metin: str) -> set[float]:
    """Sektor tablosundaki yuzdelerin mutlak degerleri."""
    cikti: set[float] = set()
    for b in _bolumler(metin):
        if ("## " + b).startswith(SEVIYE_BOLUMLERI[0]):
            for m in _DORT_HANE.finditer(b):
                v = _yuzde_sayisi(m)
                if v is not None:
                    cikti.add(v)
    return cikti


def _seviye_mi(metin: str, m, seviye: set[float]) -> bool:
    """Bu yuzde bir SEVIYE mi (degisim degil).

    Iki olcut: sayfanin sektor tablosunda AYNEN duruyor, ya da hemen
    onunde "marj" geciyor. Ikincisi ozetteki ONCEKI donem marji icin
    ("net kâr marjının –%197.183,3'e (önceki –%165.872,7)", GOZDE):
    o deger hicbir tabloda yok ama marj bir seviyedir -- marjdaki
    DEGISIM puanla yaziliyor, yuzdeyle degil.
    """
    if _yuzde_sayisi(m) in seviye:
        return True
    return "marj" in metin[max(0, m.start() - 45):m.start()].lower()


def _ozet_bolumu(metin: str) -> str:
    if OZET_BASLIGI not in metin:
        return ""
    return metin.split(OZET_BASLIGI, 1)[1].split("\n## ", 1)[0]


def ozet_suzgeci(metin: str, d, once, oran: dict, oran_once: dict,
                 medyan: dict) -> tuple[str, list, list, list]:
    """AI ozetinin YAYIN SUZGECI: (metin, etiket, birim, atilan).

    Tek yerde, cunku iki tuketicisi var: ilk uretim (`sirket_isle`) ve
    defter yenilenince bayat ozeti onaran `bilanco_tazele --defter`.
    Onarilan metin ilk uretimin gecemeyecegi bir kapidan gecerse, ayni
    cumle bir yolda atilip otekinde yayimlanirdi (bkz. "denetleyen
    ureticinin olcutunu kullanmali").

    Sira olcutun parcasi:
      1. etiket (kar kalemine yazilmis marj degeri) yerinde duzelir;
      2. oran BIRIMI (2026-12-22: "cari oran %1,24", "%0,54 milyar TL")
         sayi dogruysa yerinde duzelir -- etiketten SONRA, cunku etiketi
         duzelen sayi ancak o zaman dogru orana baglanir;
      3. verideki reel degisimle celisen yon cumlesi atilir;
      4. degeri tablodaki hicbir bilinen degere esit olmayan ya da
         birimi hala yanlis cumle atilir. Uretimde butun degerler
         biliniyor (sayfayi kuran ayni `oran`, `oran_once`, `medyan`);
         onceki degeri verilmeyen oran icin metindeki baska sayi
         uydurmadir.
    """
    metin, etiket = bilanco_yorum.marj_etiketini_duzelt(
        metin, oran, oran_once)
    metin, birim = bilanco_yorum.birim_duzelt(metin, oran, oran_once, medyan)
    metin, atilan = bilanco_yorum.celiskileri_ayikla(
        metin, degisim_haritasi(d, once), karsilastirilamaz_kalemler(d, once))
    if metin:
        tut = []
        for c in re.split(r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ0-9%])", metin.strip()):
            k = bilanco_yorum.birim_kusuru(c, oran, oran_once, medyan)
            if k:
                atilan.append(f"{k}: {c}")
            else:
                tut.append(c)
        metin = " ".join(tut).strip()
    return metin, etiket, birim, list(atilan)


def ozet_kusuru(metin: str) -> bool:
    """AI OZETI okura yanlis bir sey soyluyor mu (tablo haric).

    Yeniden uretim kuyrugunda ONCELIK bunlarin: tablodaki dort haneli
    yuzde "karsilastirilamaz" yazilinca duzeliyor ama ozetteki
    "faaliyet kârının %7018 artmasına" cumlesi ancak yeni model
    cagrisiyla duzeliyor ve okurun ilk gordugu metin o.
    """
    ozet = _ozet_bolumu(metin)
    if not ozet.strip():
        return False
    # SAYFANIN KENDI TABLOSUNDAKI SEVIYE DEGISIM DEGIL. "net kâr marjı
    # –%4439,4" (KUYAS) sektor tablosundaki oranin aynisi; yeniden
    # uretim onu yine yazar ve sayfa her gece kuyruga geri girer
    # (bkz. `SEVIYE_BOLUMLERI`).
    seviye = _seviye_degerleri(metin)
    for m in _DORT_HANE.finditer(ozet):
        v = _yuzde_sayisi(m)
        if (v is not None and v > KARSILASTIRILAMAZ_YUZDE
                and not _seviye_mi(ozet, m, seviye)):
            return True
    if re.search(r"sıfıra\s+(yüksel|çık)", ozet, re.I):
        return True
    if bilanco_yorum.celiskili_cumleler(" ".join(ozet.split())):
        return True
    # ORAN BIRIMI/DEGERI (2026-12-22). Ucretsiz onarici (`bilanco_tazele
    # --birim`) cogunu yerinde duzeltiyor ya da tek cumleyi atiyor;
    # KAPATAMADIGINI (her cumle kusurlu) ancak yeni bir model cagrisi
    # duzeltir. Olcut duzelticinin kendisi -- ikinci kopya yok.
    import bilanco_tazele                                # noqa: PLC0415
    return bool(bilanco_tazele.birim_kalan_kusur(metin))


def karsilastirilamaz_izi(metin: str) -> bool:
    """Yayindaki sayfa 2026-12-20 kuralindan ONCEKI kusuru tasiyor mu.

    Uc iz: %1000'i asan yuzde (tablo ya da ozet), ozette "sıfıra
    yüksel/çık", ozette celiskili yon cumlesi. Yeni kural URETIMI
    duzeltiyor; yayindaki sayfa ancak yeniden uretimle duzeliyor
    (bkz. `anlamsiz_yuzde_sayfalari`).
    """
    seviye = _seviye_degerleri(metin)
    kalan = _seviyesiz(metin)
    for m in _DORT_HANE.finditer(kalan):
        v = _yuzde_sayisi(m)
        if (v is not None and v > KARSILASTIRILAMAZ_YUZDE
                and not _seviye_mi(kalan, m, seviye)):
            return True
    return ozet_kusuru(metin)


#: YENIDEN URETIM KOTA GUNUNUN SONUNDA -- olculdu (2026-12-21).
#:
#: Cloudflare Workers AI ucretsiz kotasi gunde 10.000 neuron ve
#: 00:00 UTC'de sifirlaniyor. Haber yorumlari da AYNI kotayi
#: kullaniyor. 01:23 UTC'deki bilanco kosusu 25 sayfalik yeniden
#: uretimle gunun hakkini sifirlanir sifirlanmaz harciyordu; haber
#: yorumlari ardindan butun gun HTTP 429 aldi:
#:
#:     12-17  11:13'ten   12-18  00:05'ten   12-19  03:50'ten
#:     12-21  04:20'den itibaren (gunluk: "daily free allocation")
#:
#: Sabah kosusu olmayan 12-20'de haber yorumlari gun boyu 429 almadi.
#: Birikmis kuyruk ZAMANA DUYARLI DEGIL; haber yorumu oyle. Kuyruk
#: gunun son saatlerinde, sifirlanmadan once ARTAN hakki kullaniyor.
#: Yeni bildirilen bilancolarin ILK uretimi bu kapiya tabi degil.
#:
#: 18 -> 22 (2026-12-23). 150 sayfalik defter kuyrugu onaylandi ve
#: haber akisinin gece kosularina baglandi; 18'de baslayan kuyruk
#: aksam haberlerinin (TR 21-24) kotasini yerdi. 22-24 UTC = TR
#: 01-03, haber yorumu ihtiyacinin en dusuk oldugu iki saat; o
#: saatte kalan hak zaten sifirlanmada yanacakti. Pencere 00:00'da
#: KAPANIYOR (saat < 22): gece yarisini asan kosu yeni gunun
#: kotasina girmesin diye dongu her sayfadan once yeniden soruyor.
YENIDEN_URETIM_UTC_SAATI = 22


def yeniden_uretim_saati_mi(simdi=None, saglayici=None,
                            once: str = "") -> bool:
    """Birikmis yeniden uretim kuyrugu bu saatte calissin mi."""
    import os                                        # noqa: PLC0415
    from datetime import datetime, timezone          # noqa: PLC0415
    if once.strip():
        return True        # elle istenen kod: bilerek, simdi
    saglayici = (saglayici if saglayici is not None
                 else os.environ.get("NETARIS_AI_SAGLAYICI", "cloudflare"))
    if (saglayici or "cloudflare").strip().lower() != "cloudflare":
        return True        # kota paylasimi yalnizca Cloudflare'de
    simdi = simdi or datetime.now(timezone.utc)
    return simdi.astimezone(timezone.utc).hour >= YENIDEN_URETIM_UTC_SAATI


def yeniden_sira_anahtari(kod: str, elle: set, acil: set, puan: dict,
                          esik: float) -> tuple:
    """Yeniden uretim kuyrugunda siralama anahtari (kucuk once).

    Sira (onay 2026-12-23): elle istenen kod; defter listesinde reel
    sapmasi `esik` ve ustu olanlar, sapma buyukten kucuge (enflasyona
    gore duzeltilmemis buyumeyi "reel" gosteren sayfa); defter
    listesinin kalani; sonra eski kuyruk, ozeti yanlis olan once.
    `puan` yalnizca defter listesindeki kodlari tasir.
    """
    k = kod.upper()
    p = puan.get(k)
    return (k not in elle,
            p is None or p < esik,
            -(p or 0.0),
            p is None,
            k not in acil)


def acil_yeniden_kodlar() -> set[str]:
    """Ozeti yanlis olan yayimlanmis bilanco sayfalarinin kodlari."""
    kodlar: set[str] = set()
    if not SITE.exists():
        return kodlar
    for yol in SITE.glob("*.md"):
        try:
            metin = yol.read_text(encoding="utf-8")
        except OSError:
            continue
        if not ozet_kusuru(metin):
            continue
        for satir in metin.splitlines()[:25]:
            if satir.startswith("kod:"):
                kodlar.add(satir[4:].strip().upper())
                break
    return kodlar


def anlamsiz_yuzde_sayfalari() -> set[tuple[str, str]]:
    """ISARET DEGISIMINDE ANLAMSIZ YUZDE tasiyan yayimlanmis sayfalar.

    Doner: {(KOD, donem)} -- `_yayimlanmis()` ile AYNI bicimde, cunku
    tek kullanim yeri o kumeden CIKARMAK.

    NEDEN VAR -- OLCULDU, YAYINDAYDI (2026-11-23)
    ---------------------------------------------
    `oranlar._yuzde_degisim` 2026-11-21'de duzeltildi: kardan zarara
    gecen kalemde yuzde URETILMIYOR, cunku "%1.897,5 geriledi" diye
    bir sayinin anlami yok. Kural URETIMI duzeltti, YAYINDAKI
    icerigi temizlemedi:

        2026-1 ceyrek sayfalari:    2
        2026-2 ceyrek sayfalari:   65
        2026-3 ceyrek sayfalari:  114   <- GUNCEL DONEM, ana yuzey
        toplam                    181

    Yani 114 CANLI sayfa hala "faaliyet karinin %143,9 gerilemesi"
    diyor. Bu depoda yazili sinif: suzgec uretimde degil YAYINDA
    calismali.

    IKI YERDE GECIYOR ve ikisi ayri maliyet:
      * `## Öne çıkan ölçümler`  -- URETILEN bolum, yeniden kurulunca
                                    duzeliyor, model cagrisi YOK
      * `## Özet` + on bilgi      -- AI metni, yalnizca YENI bir
                                    model cagrisiyla duzeliyor
    Yalnizca birincisini onarmak sayfayi KENDI ICINDE CELISKILI
    birakirdi: olcumler bolumu sayiyi kaldirmis, ozet hala soyluyor.
    Bu yuzden cozum yeniden uretim.

    MALIYETI DEFTER DUSURDU: yeniden uretim eskiden sirket basina uc
    AG ISTEGI demekti ve kaynak ~120 istekte kapaniyordu -- bu is
    yapilamazdi (bkz. `bilanco_defteri`). Defterden okunan sirkette
    ag istegi SIFIR; geriye yalnizca model kotasi kaliyor.

    OLCUT IKINCI KEZ TANIMLANMIYOR: desen `bilanco_tazele` icinde ve
    oradan okunuyor. Burada ikinci bir kopya yazmak, birini
    sikilastirip otekini unutmanin kestirme yolu olurdu.
    """
    import bilanco_tazele                                # noqa: PLC0415
    cikti: set[tuple[str, str]] = set()
    if not SITE.exists():
        return cikti
    for yol in sorted(SITE.glob("*.md")):
        try:
            metin = yol.read_text(encoding="utf-8")
        except OSError:
            continue
        # OZET DAHIL ARANIYOR -- DUZELTICININ KAPSAMI BU.
        #
        # Yeniden uretim sayfayi bastan yaziyor ve yeni bir model
        # cagrisi yapiyor; ozet dahil her sey duzeliyor. Dar olcutu
        # (ozet haric) kullansaydik, yalnizca ozette hatasi olan 24
        # sayfa HICBIR duzelticinin gorus alanina girmezdi: goc
        # kuyrugu onlari zaten gormuyor, cunku tazeleme onlari
        # duzeltemiyor.
        #
        # Bu depoda yazili kural: denetleyen, URETICININ (burada
        # duzelticinin) olcutunu kullanmali.
        if not (bilanco_tazele._anlamsiz_yuzde(metin, ozet_dahil=True)
                or karsilastirilamaz_izi(metin)):
            continue
        kod = donem = kat = ""
        for satir in metin.splitlines()[:25]:
            if satir.startswith("kod:"):
                kod = satir[4:].strip().upper()
            elif satir.startswith("donem:"):
                donem = satir[6:].strip()
            elif satir.startswith("kategori:"):
                kat = satir[9:].strip()
            elif satir == "---" and kod:
                break
        if kod and donem and _bilanco_sayfasi(kat):
            cikti.add((kod, donem))
    return cikti


def kuyruk_kur(ozet: dict, bekleyen: set, sektor_suzgeci: str = "",
               sayfasi_olan: set | None = None,
               bitisler: dict | None = None,
               yayimlanmis: set | None = None) -> list:
    """Uretim kuyrugu -- BEKLEYENLER basta.

    Doner: (oncelik, ilk_gorulme, sektor, sektor_verisi, kod, oran)
    demetlerinden olusan liste.

    NEDEN AYRI ISLEV
    ----------------
    Sira `main` icinde satir iciydi ve sinanamiyordu: ilk yazilan
    sinama mantigi YENIDEN YAZIYORDU, dolayisiyla uretim kodundaki
    oncelik kaldirildiginda KIRMIZI DONMEDI. Mantigi kopyalayan bir
    sinama, o mantigi olcmuyor.

    ONCELIK NEDEN VAR
    -----------------
    Uretim ceyreklige cevrildi ama bir kisim sirket hala ESKI
    (kumulatif) sayfayla duruyor; ceyrekligi uretilene kadar da
    silinemiyorlar. Site o sure boyunca IKI YONTEMI birden tasiyor.

    Sira alfabetikti ve `--sinir` kuyrugun sonunu kesiyordu. Olculdu
    (2026-09-15): bekleyen 28 sirketin 24'u ilk 60'ta, 4'u 141. siraya
    kadar dagilmisti -- gocu bitirmek icin gereksiz yere IKINCI bir
    kosu gerekiyordu.

    GERI KALANIN SIRASI DEGISMIYOR: ikincil anahtar ilk gorulme
    sirasi, yani ayni oncelikte alfabetik duzen korunuyor.
    """
    # HIC SAYFASI OLMAYAN SIRKET EN ONDE.
    #
    # Siralama "once kumulatif gocu bitir" diye kurulmustu ve o zaman
    # dogruydu. Ama olculdu (2026-10-14): ozetteki 324 sirketten
    # 109'unun HIC sayfasi yok -- dort futbol kulubu dahil. Okur o
    # sirketler icin HICBIR SEY goruyor; bicimi eski bir sayfa ise
    # yine okunabiliyor.
    #
    # Yani sira tersine kurulmus: once hic olmayani yaz, sonra
    # bicimini tazele.
    #
    # Kaynak kosu basina ancak birkac sirketi veriyor (olculdu: 324
    # sirkette 151 "eksik", cogu HTTP 429), yani sira dogrudan
    # "okurun ne zaman gorecegini" belirliyor.
    # EN TAZE BILDIRIM ONCE.
    #
    # Sayfasi olmayan sirketler arasinda sira ALFABETIKTI (sektor,
    # sonra kod) ve bu bir haber sitesinde yanlis olcut: iki ay once
    # bildiren sirketle BUGUN bildiren sirket ayni siraya giriyor.
    #
    # Olculdu (2026-10-16): 324 sirketin 227'si 2026-06-30 donemini
    # bildiriyor, DORT futbol kulubu ise 2026-08-31 -- yani tek
    # basina en yeni donem onlarda. Alfabetik sirada 69. siradaydilar
    # ve gunde ~3 sayfa yazilabildigi icin haftalar beklerlerdi.
    #
    # Ucretsiz AI kotasi gunde birkac sayfaya izin veriyor (bkz.
    # `bilanco-yayin-hizi`), yani SIRA dogrudan "okur neyi ne zaman
    # gorecek" demek. En taze bildirim once.
    # BOS KUME ILE "VERILMEDI" AYNI SEY DEGIL.
    #
    # Ilk yazim `sayfasi_olan or set()` yapiyordu ve `if
    # sayfasi_olan and ...` ile kullaniyordu; bos kume yanlis
    # ("hicbir sirketin sayfasi yok") degil "olcut uygulanmasin"
    # diye okunuyordu. Sinama bunu yakaladi: hicbir sayfa
    # yayimlanmamisken HICBIR sirket "sayfasi yok" sayilmiyordu ve
    # tazelik siralamasi hic calismiyordu.
    bitisler = bitisler or {}
    kuyruk: list = []
    for sektor, v in sorted(ozet.items()):
        if sektor_suzgeci and sektor != sektor_suzgeci:
            continue
        for kod, oran in sorted(v["sirket"].items()):
            k = kod.upper()
            # SAYFASI VAR AMA DONEMI ESKI -> EN ONE.
            #
            # Olculdu (2026-10-30, bilanco sezonunun ilk gunleri):
            # sayfasi olan bir sirket YENI CEYREK bildirdiginde
            # oncelik 2'ye, yani 324 kisilik kuyrugun DIBINE
            # dusuyordu. `--sinir 60` ilk 60'i aliyor ve o 60'in
            # tamami oncelik 0 (94 sirket sayfasiz). Sonuc:
            #
            #     42 bayat sirketin kuyruk sirasi 94, 95, 96...
            #     ilk 60 icinde olan: 0
            #
            # Yani sayfasi bir kez yazilmis sirket, bir daha ASLA
            # yeni doneme gecmiyordu. Agustosta calismis gorunmesi
            # tesaduftu: o gun sirketlerin cogunun HIC sayfasi yoktu,
            # yani ayni sirketler zaten oncelik 0'daydi. Sayfalar
            # dolduk ca kilit kendiliginden kapandi.
            #
            # Sessiz kusur: hicbir sey hata vermiyor, kosu yesil
            # donuyor, gunluk "zaten yayimlanmis" bile demiyor --
            # sirkete SIRA GELMIYOR.
            #
            # OLCUT IKINCI KEZ TANIMLANMIYOR: donem etiketi, uretim
            # dongusunun atlama kararinda kullandigi `kiyas_kumesi`
            # ile AYNI cagridan geliyor. Etiket kurali degisirse
            # ikisi birlikte degisir. `kiyas_kumesi` saf: yalnizca
            # `ozet` sozlugunu okuyor, ag istegi yok.
            _bayat = (yayimlanmis is not None
                      and sayfasi_olan is not None
                      and k in sayfasi_olan
                      and (k, kiyas_kumesi(v, kod, bitisler)[2]) not in yayimlanmis)
            if sayfasi_olan is not None and k not in sayfasi_olan:
                oncelik, ikincil = 0, 0   # hic sayfasi yok
            elif _bayat:
                oncelik, ikincil = 0, 1   # sayfa var, donemi eski
            elif k in bekleyen:
                oncelik, ikincil = 1, 0   # bicim gocu bekliyor
            else:
                oncelik, ikincil = 2, 0
            # Tazelik YALNIZCA sayfasi olmayanlarda sirayi
            # belirliyor. Bicim gocunde sira zaten tamamlanmis bir
            # listeyi bitirmek uzerine; orada tazelik anlamsiz.
            taze = _tazelik(bitisler.get(k, "")) if oncelik == 0 else 0
            # ESIT TAZELIKTE SAYFASIZ ONCE.
            #
            # Ikisi de bugun bildirdiyse okur acisindan fark var:
            # sayfasiz sirkette HICBIR SEY goruyor, bayat sayfada
            # bir onceki ceyregi goruyor. Once hicligi doldur.
            kuyruk.append((oncelik, taze, ikincil, len(kuyruk),
                           sektor, v, kod, oran))
    kuyruk.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
    # Cagiranlar besli bekliyor: tazelik ve ikincil anahtarlar
    # siralamadan sonra dusuruluyor.
    return [(a, c, s, v, k, o) for a, _b, _i, c, s, v, k, o in kuyruk]


def _bilanco_sayfasi(kategori: str) -> bool:
    """Bu sayfa bir bilanco analizi mi.

    Sabit `kumulatif_temizle`den okunuyor: ayni ayrimi iki yerde
    tanimlamak, birinin degisip otekinin unutulmasi demekti. O modul
    de ayni sebeple donem bicimi yerine KATEGORI alanina gecmisti.
    """
    try:
        from kumulatif_temizle import KATEGORI          # noqa: PLC0415
    except ImportError:                                 # pragma: no cover
        KATEGORI = "Bilanço Analizi"
    return kategori.strip() == KATEGORI


def _yayimlanmis() -> set[tuple[str, str]]:
    """Yayimlanmis (kod, donem) ciftleri -- ON BILGIDEN okunur.

    DOSYA ADINDAN OKUNMUYOR ve sebebi olculdu. Onceki surum
    `p.stem` tarayip `f"{kod}-{donem}"` damgasini ariyordu; ama
    `yayin.yaz_sektorel` dosyayi TERS sirada adlandiriyor:

        damga aranan : tera-2026-6
        dosya adi    : 2026-6-tera
        eslesme      : YOK

    Yani atlama HIC calismiyordu. Gorunur bir belirtisi de yoktu:
    hat sessizce ayni sirketi yeniden uretip AYNI MODEL CAGRISINI
    ikinci kez odeyecek, ustune ayni sayfayi ezecekti. 324 sirketlik
    toplu uretimde bu, kosu basina tekrarlanan bir maliyet demek.

    On bilgideki `kod:` ve `donem:` alanlari dosya adlandirma
    kuralindan BAGIMSIZ; adlandirma yarin degisse de bu okuma
    calisir.
    """
    if not SITE.exists():
        return set()
    cikti: set[tuple[str, str]] = set()
    for p in SITE.glob("*.md"):
        kod = donem = kat = ""
        for satir in p.read_text(encoding="utf-8").splitlines()[:25]:
            if satir.startswith("kod:"):
                kod = satir[4:].strip().upper()
            elif satir.startswith("donem:"):
                donem = satir[6:].strip()
            elif satir.startswith("kategori:"):
                kat = satir[9:].strip()
            elif satir == "---" and kod:
                break
        # BILANCO SAYFASI KATEGORIDEN ANLASILIYOR, DONEM BICIMINDEN DEGIL.
        #
        # Suzgec once `"/" in donem` idi ve gerekcesi soyleydi:
        # "bilanco donemi her zaman YIL/AY bicimi". O gerekce DONEMLER
        # KUMULATIFKEN dogruydu (2026/6). Uretim CEYREKLIGE cevrilince
        # etiket "2026 2. ceyrek" oldu -- icinde "/" YOK.
        #
        # Olculdu (2026-09-15): 230 ceyreklik sayfanin HICBIRI
        # "yayimlanmis" sayilmiyordu; yalnizca 29 kumulatif sayfa
        # sayiliyordu. Yani atlama yine calismiyordu ve bu islevin
        # varlik sebebi tam olarak buydu: "hat sessizce ayni sirketi
        # yeniden uretip AYNI MODEL CAGRISINI ikinci kez odeyecek".
        #
        # Sonucu somut: her kosu bastaki ayni sirketleri yeniden
        # uretiyor, sinira takiliyor ve KUYRUKTAKILERE HIC SIRA
        # GELMIYOR. Ceyreklik karsiligi bekleyen 29 kumulatif sayfa
        # haftalardir bu yuzden bekliyordu.
        #
        # Varsayim, sebebinden sonra yasadi. Artik ayrim KATEGORIYE
        # dayaniyor -- `kumulatif_temizle` de ayni sebeple ayni
        # alani kullaniyor ve sabit ORADAN okunuyor.
        if kod and donem and _bilanco_sayfasi(kat):
            cikti.add((kod, donem))
    return cikti


def sebep_turu(not_: str) -> str:
    """Atlama notunu DOKUMDE gruplanacak TURE indirger.

    Kural eskiden "ilk `:`e kadar al" idi ve gerekcesi dogruydu:
    `eksik: hasilat, net_kar` notunda iki nokta sonrasi SIRKETE OZEL
    ayrinti, onu saymak 325 ayri "sebep" uretirdi.

    Ama ayni kural `yorum yok: ...` icin YANLIS. Orada iki nokta
    sonrasi sirkete ozel degil, ARIZANIN TURU -- ve dokumun cevaplamasi
    gereken soru tam olarak o.

    Olculdu (2026-09-16): 15 Eylul kosusu "yazilan 1, atlanan 322" ile
    bitti ve dokum soyle diyordu:

        171  zaten yayimlanmis
        150  yorum yok          <- 150 kez NE OLDU?
          1  eksik

    Sebep URETILMISTI (`yorum_uret` donduruyor) ve `ai_ret` tablosuna
    da yaziliyor -- ama `bilanco.yml` geri yazma adimi `netaris.db`yi
    gondermiyor, yani o satirlar kosucuda kalip siliniyor. Iki ayri
    yoldan ayni cevap kayboluyordu. Bu depoda tekrarlayan sinif:
    cevap uretiliyor, okunabilir yerde durmuyor.

    Ikinci parca da kendi icinde `:` tasiyabiliyor
    (`girdide olmayan sayi: 300, 27`) ve ORASI yine degerdir; bu
    yuzden yalnizca ilk parcasi aliniyor ve uzunlugu kirpiliyor --
    "anthropic HTTP 400 -- Your credit balance is too low..." gibi
    uzun bir gerekce dokumu ikinci bir listeye cevirmesin.
    """
    parcalar = [p.strip() for p in not_.split(":")]
    bas = parcalar[0] or not_
    if bas != "yorum yok" or len(parcalar) < 2:
        return bas
    ayrinti = parcalar[1].strip()
    return f"{bas}: {ayrinti[:44]}" if ayrinti else bas


def _dokum(sebepler: dict[str, int], yazilan: int = -1,
           atlanan: int = -1) -> None:
    """Atlama sebeplerini SIKLIGA gore dok.

    Ozet satiri "kac tane" diyor, bu "neden" diyor -- ve ilki tek
    basina yaniltici olabiliyor. "atlanan 325" hem "hepsi zaten
    yayimlanmis" hem "hicbiri uretilemedi" anlamina gelebilir;
    aralarindaki fark ise her sey demek.

    2026-08-20'de tam bu yasandi: kosu "yazilan 0, atlanan 325" ile
    bitti ve sebebi 325 satiri tek tek okumadan anlasilmadi.

    KOSU OZETINE DE YAZILIYOR
    -------------------------
    Olculdu (2026-08-28): kosu 44 dakika calisti ve 149 adaydan
    yalnizca IKISINI yazdi. Sebep dokumu gunluge basilmisti ama
    gunluk 328 satir; ustelik Actions gunlukleri API'den kimlik
    dogrulamasi istiyor (403). Yani "neden 2 sayfa" sorusu, cevabi
    URETILMIS olmasina ragmen okunamadi.

    `GITHUB_STEP_SUMMARY` kosu sayfasinin EN USTUNDE gorunuyor.
    Ayni bilgi, aramadan.
    """
    if not sebepler and yazilan < 0:
        return
    if sebepler:
        print("sebep dökümü:")
        for tur, n in sorted(sebepler.items(), key=lambda x: -x[1]):
            print(f"  {n:>4}  {tur}")

    import os                                          # noqa: PLC0415
    yol = os.environ.get("GITHUB_STEP_SUMMARY", "").strip()
    if not yol:
        return
    satirlar = ["### Bilanço sayfaları", ""]
    if yazilan >= 0:
        satirlar.append(f"**yazılan {yazilan}, atlanan {atlanan}**")
        satirlar.append("")
    if sebepler:
        satirlar += ["| adet | sebep |", "|---:|---|"]
        satirlar += [f"| {n} | {tur} |"
                     for tur, n in sorted(sebepler.items(),
                                          key=lambda x: -x[1])]
    try:
        with open(yol, "a", encoding="utf-8") as f:
            f.write(chr(10).join(satirlar) + chr(10))
    except OSError as e:                               # pragma: no cover
        # Ozet yazilamamasi isi DUSURMEZ: sayfalar zaten uretildi.
        print(f"(kosu ozetine yazilamadi: {e})")


def gecikme_olc(ozet: dict, yayimlanmis: set, sayfasi_olan: set,
                bitisler: dict, bugun=None) -> tuple:
    """(sirket_sayisi, en_eski_gun, ornekler) -- BILDIRDI AMA YAYIMLANMADI.

    NEDEN OLCULUYOR
    ---------------
    `bilanco_nobetci` yeni donemi dogru goruyor ve bayragi aciyor;
    bayrak kosu sonunda KAPANIYOR -- sayfa yazilsa da yazilmasa da.
    Yani "uc sirket bildirdi, hicbirine sayfa yazilamadi" durumu
    HICBIR YERDE gorunmuyordu. Olculdu (2026-10-29/30, kosu
    #55-#59): bes kosu ust uste sifir sayfa yazdi ve kosular YESIL
    dondu.

    KIRMIZI KAPI DEGIL, OLCUM. Gecikmenin sebebi kodda degil
    ucretsiz AI tahsisatinda; mesru bir sifiri kusur sayan bir
    kontrol dagitimi durdururdu. Burada yalnizca GORUNUR kiliniyor.

    "Kac gundur" olcusu donemin BITIS tarihinden: sirket o donemi
    bildirdi, biz hala yayimlamadik.
    """
    import datetime as _dt                             # noqa: PLC0415
    bugun = bugun or _dt.date.today()
    bekleyen = []
    for _sektor, v in sorted(ozet.items()):
        if not isinstance(v, dict):
            continue
        for kod in (v.get("sirket") or {}):
            k = kod.upper()
            if k not in sayfasi_olan:
                continue            # hic sayfasi yok -- AYRI olculuyor
            if (k, kiyas_kumesi(v, kod, bitisler)[2]) in yayimlanmis:
                continue            # guncel
            iso = bitisler.get(k, "")
            try:
                gun = (bugun - _dt.date.fromisoformat(iso)).days
            except ValueError:
                gun = 0             # bitis bilinmiyor: yas iddia etmiyoruz
            bekleyen.append((gun, k))
    bekleyen.sort(reverse=True)
    en_eski = bekleyen[0][0] if bekleyen else 0
    return len(bekleyen), en_eski, [k for _g, k in bekleyen[:5]]


def _gecikme_bildir(ozet, yayimlanmis, sayfasi_olan, bitisler) -> None:
    """Gecikmeyi gunluge ve kosu ozetine yazar."""
    sayi, en_eski, ornek = gecikme_olc(ozet, yayimlanmis,
                                       sayfasi_olan, bitisler)
    if not sayi:
        return
    print(f"{sayi} şirket yeni dönemi bildirdi ama sayfası ESKİ "
          f"(en eskisi {en_eski} gündür): {', '.join(ornek)}")
    import os                                          # noqa: PLC0415
    yol = os.environ.get("GITHUB_STEP_SUMMARY", "").strip()
    if not yol:
        return
    try:
        with open(yol, "a", encoding="utf-8") as f:
            f.write(f"### Bilanço gecikmesi{chr(10)}{chr(10)}"
                    f"**{sayi} şirket** yeni dönemi bildirdi, sayfası hâlâ "
                    f"eski. En eskisi **{en_eski} gün**: "
                    f"{', '.join(ornek)}{chr(10)}{chr(10)}")
    except OSError as e:                               # pragma: no cover
        print(f"(koşu özetine yazılamadı: {e})")


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--sinir", type=int, default=VARSAYILAN_SINIR)
    a.add_argument("--sektor")
    a.add_argument("--kuru-calis", action="store_true")
    # YAYINDAKI ESKI KUSURU TEMIZLER -- bkz. `anlamsiz_yuzde_sayfalari`.
    #
    # VARSAYILAN KAPALI: bu bayrak YAYIMLANMIS sayfalari yeniden
    # uretiyor, yani mevcut AI yorumunun yerine YENISINI koyuyor.
    # Boyle bir sey varsayilan olamaz; acikca istenmeli.
    a.add_argument("--anlamsiz-yuzde", action="store_true",
                   help="işaret değişiminde anlamsız yüzde taşıyan "
                        "yayımlanmış sayfaları YENİDEN ÜRETİR")
    # ELLE ONCELIK: yeniden uretimde once bu kodlar (virgulle).
    # Bilanco is akisinin `once` girdisinden geliyor; bos varsayilan.
    a.add_argument("--once", default="",
                   help="yeniden üretimde önce bu kodlar: VBTYZ,OSTIM")
    n = a.parse_args()
    if n.anlamsiz_yuzde and not yeniden_uretim_saati_mi(once=n.once):
        print("yeniden üretim ERTELENDİ: haber yorumlarıyla aynı AI "
              f"kotası; kuyruk {YENIDEN_URETIM_UTC_SAATI}:00 UTC'den "
              "sonraki koşuda işlenir (bkz. YENIDEN_URETIM_UTC_SAATI)")
        return 0

    # SAGLAYICI DURUMU EN BASTA, TEK SATIRDA.
    #
    # NEDEN VAR. 2026-08-20'de kosu "yazilan 0, atlanan 325" ile bitti
    # ve sebebi log'dan OKUNAMADI: ozet satiri kac sayfa yazildigini
    # soyluyor ama NEDEN yazilmadigini soylemiyordu. Sebebi ogrenmek
    # icin 325 satirin arasindan tek tek okumak gerekiyordu.
    #
    # "Ne oldu" ile "neden oldu" ayri sorular; ozet yalnizca ilkini
    # cevapliyordu. Simdi ikisi de basta yaziyor.
    #
    # DEGER DEGIL VARLIK yaziliyor. Anahtarin kendisi log'a asla
    # dusmemeli -- log'lar paylasilir, ekran goruntusu alinir.
    import os                                          # noqa: PLC0415
    sys.path.insert(0, str(_KOK / "ai"))
    import yorumcu                                     # noqa: PLC0415
    s = yorumcu.saglayici()
    if s:
        print(f"AI sağlayıcı: {s}")
    else:
        eksik = [ad for ad in ("ANTHROPIC_API_KEY", "CLOUDFLARE_API_TOKEN",
                               "CLOUDFLARE_ACCOUNT_ID")
                 if not os.environ.get(ad, "").strip()]
        print("AI sağlayıcı: YOK -- hiçbir sayfa yazılmayacak.")
        print(f"  tanımsız değişken: {', '.join(eksik)}")
        print("  (Anthropic için ANTHROPIC_API_KEY; ya da Workers AI "
              "için CLOUDFLARE_API_TOKEN + CLOUDFLARE_ACCOUNT_ID)")

    # SABLON KAPISI -- TEK BIR MODEL CAGRISINDAN ONCE.
    #
    # NEDEN VAR. 2026-08-20'de govde yasal uyariyi icermiyordu ve 277
    # sirket `guvenlik: [YASAK]` ile atlandi. Ama once 277 MODEL
    # CAGRISI YAPILDI: metinler uretildi, odendi, sonra atildi.
    # Uretimden SONRA yapilan denetim girdi maliyetini geri getirmiyor.
    #
    # Kusur sirkete ozel degildi, SABLONA aitti -- yani ilk sirkette
    # de bellidir. Sahte bir govde kurup denetimden gecirmek, ayni
    # bilgiyi SIFIR maliyetle veriyor.
    #
    # Kapi kapaliysa hat DURUYOR. Devam etmek, bilerek para yakmak
    # olurdu.
    class _Sahte:
        hasilat = 1.0e9
        net_kar = 2.0e8
        ozkaynak = 5.0e8
        aktif_toplami = 9.0e8
        brut_kar = favok = faaliyet_kari = None
        net_borc = faaliyet_nakit_akisi = yatirim_harcamasi = None

    ornek = govde_kur("TEST", "Test A.Ş.", "Sanayi", "2026/6", _Sahte(),
                      {"net_marj": 20.0}, {"net_marj": 12.0}, 5,
                      "Örnek yorum cümlesi.")
    tamam, bulgular = guvenlik.yayinlanabilir(ornek)
    if not tamam:
        print("ŞABLON DENETIMDEN GEÇMIYOR -- hiç model çağrılmadı.")
        for b in bulgular[:3]:
            print(f"  {b.aciklama}")
        print("  Sebep şirkete özel değil, gövdeye ait; düzeltmeden "
              "çalıştırmak 325 çağrıyı boşa harcar.")
        return 1

    if not OZET.exists():
        print(f"{OZET} yok -- önce uret_bilanco.py çalışmalı.")
        return 1
    ozet = json.loads(OZET.read_text(encoding="utf-8"))
    defter = json.loads(DEFTER.read_text(encoding="utf-8"))["sirketler"]

    var = _yayimlanmis()
    _yenilenecek: set[tuple[str, str]] = set()

    yazilan = atlanan = 0
    #: `sirket_isle`in GERCEKTEN cagrildigi sirket sayisi.
    #:
    #: `atlanan`DAN AYRI OLMALI -- OLCULDU (kosu #123, 2026-11-23):
    #: gunluk "defterden okunan: 0 şirket (ağa düşülen: 389)" yazdi.
    #: O kosuda 389 sirketin 389'u "zaten yayımlanmış" diye
    #: `sirket_isle`e HIC girmeden elendi; tek bir istek atilmadi.
    #: Sayi `yazilan + atlanan - len(DEFTERDEN)` ile hesaplandigi
    #: icin, yapilmamis 389 ag istegini yapilmis gibi bildiriyordu.
    #:
    #: Kendi koydugum olcum, olcmedigi seyi raporluyordu. Bu depoda
    #: yazili sinif: olculen deger kullanilmazsa degil, OLCULMEYEN
    #: deger raporlanirsa -- ikincisi daha kotu, cunku sayi var ve
    #: inandirici.
    islenen = 0
    # SEBEP SAYIMI. Ozetin altinda "hangi sebepten kac tane" yaziyor.
    # 325 satiri okumak yerine uc satir okunuyor; ve sebepler
    # SIRALANIYOR, en cok goruleni once.
    sebepler: dict[str, int] = {}
    # GOCU BITIRMEK, YENI SAYFA URETMEKTEN ONCELIKLI.
    #
    # Uretim ceyreklige cevrildi ama bir kisim sirket hala ESKI
    # (kumulatif) sayfayla duruyor; ceyrekligi uretilene kadar da
    # silinemiyorlar. Site o sure boyunca IKI YONTEMI birden tasiyor --
    # okur ayni bolumde "2026/6" ve "2026 2. ceyrek" goruyor.
    #
    # Sira alfabetikti ve `--sinir` kuyrugun sonunu kesiyordu.
    # Olculdu (2026-09-15): bekleyen 28 sirketin 24'u ilk 60'ta, 4'u
    # 141. siraya kadar dagilmisti -- yani gocu bitirmek icin gereksiz
    # yere IKINCI bir kosu gerekiyordu.
    #
    # Bekleyenler one aliniyor; geri kalanin sirasi DEGISMIYOR.
    # Ayrim `kumulatif_temizle.tara` icinde yasiyor ve oradan
    # cagriliyor -- ikinci bir kopya, birinin duzeltilip otekinin
    # unutulmasi demekti.
    try:
        import kumulatif_temizle as _kt                # noqa: PLC0415
        _kum, _cey = _kt.tara()
        _bekleyen = {k.upper() for k in _kum if k not in _cey}
    except Exception:                                  # pragma: no cover
        _bekleyen = set()
    if _bekleyen:
        print(f"{len(_bekleyen)} şirket kümülatif karşılığını bekliyor")

    # HIC SAYFASI OLMAYAN SIRKETLER -- kuyrugun EN BASINA.
    # Gerekcesi `kuyruk_kur` uzerinde yazili.
    _sayfasi_olan = {k for (k, _d) in var}
    _hic = sum(1 for s, v in ozet.items() if isinstance(v, dict)
               for k in (v.get("sirket") or {})
               if k.upper() not in _sayfasi_olan)
    if _hic:
        print(f"{_hic} şirketin HİÇ sayfası yok -- kuyruğun başına alındı")

    _bitisler = bitis_haritasi(ozet)
    import bilanco_tazele as _bt                       # noqa: PLC0415
    _defter_ai: dict[tuple[str, str], float] = {}
    if n.anlamsiz_yuzde:
        # YENIDEN URETILECEK SAYFALAR -- DEFTER KAPSAMIYLA SINIRLI.
        #
        # `var`DAN CIKARILMIYOR, AYRI TUTULUYOR: `var` ayni zamanda
        # "hic sayfasi yok" sayimini ve onceligini besliyor.
        # Kumeden cikarmak, sayfasi OLAN bir sirketi sayfasiz gibi
        # gosterip kuyrugun basina atardi.
        #
        # DEFTER SARTI -- BU ADIMIN AG BUTCESI YOK.
        #
        # Is akisinda bu adim VERI ADIMINDAN SONRA kosuyor, yani
        # kaynak butcesi o noktada zaten tukenmis oluyor. Defteri
        # olmayan bir sirket icin `sirket_isle` aga duser, uc istek
        # harcar ve buyuk olasilikla "KAYNAK VERMEDI" ile doner --
        # tam olarak goc kuyrugunu olduren kusur (kosu #117: 145
        # sayfa denendi, 0 tazelendi).
        #
        # Defteri olan sirkette ag istegi SIFIR. Kapsam disi kalan
        # sirket KAYBOLMUYOR: defter her veri adiminda doluyor ve
        # sonraki kosularda kapsama giriyor. Sayi gunluge basiliyor
        # ki duzenegin ilerlemedigi ilk kosuda gorulsun.
        _aday = anlamsiz_yuzde_sayfalari()
        for _k, _d in sorted(_aday):
            try:
                if bilanco_defteri.oku(
                        _k, bilanco_ag.VARSAYILAN_CEYREK,
                        bitis=_bitisler.get(_k, "")) is not None:
                    _yenilenecek.add((_k, _d))
            except OSError:
                continue
        print(f"işaret değişiminde anlamsız yüzde: {len(_aday)} "
              f"yayımlanmış sayfa taşıyor")
        print(f"  defter kapsamında olan {len(_yenilenecek)} tanesi "
              f"yeniden üretim kuyruğuna giriyor (ağ isteği YOK)")
        # DEFTERLE BAYAT, OZETI KURALLA ONARILAMAYAN SAYFALAR (onay:
        # 2026-12-23). `bilanco_tazele --defter` bunlari yazmiyor ve
        # listeliyor; yeniden uretim burada. Hepsi defterden kurulmus,
        # yani defter sarti zaten saglaniyor. Uretilen sayfa defterle
        # ayni veriyi gosterdigi icin bir sonraki kosuda listeden dusuyor.
        _defter_ai = _bt.defter_ai_kuyrugu()
        _yenilenecek |= set(_defter_ai)
        _reel = sum(1 for v in _defter_ai.values()
                    if v >= _bt.REEL_SAPMA_ESIGI)
        print(f"defterle bayat, özeti kuralla onarılamayan: "
              f"{len(_defter_ai)} sayfa ({_reel} tanesi enflasyona göre "
              f"düzeltilmemiş büyümeyi 'reel' gösteriyor -- önce onlar)")
        # KOTA BEKLEMESI YOK: gunun sonunda kota kapandiysa gunluk hak
        # bitmistir; beklemek gece yarisini asip YENI gunun kotasini
        # (sabah haber yorumlarini) yerdi. Kalan sayfa yarin.
        global _kota_bekleme_kalan
        _kota_bekleme_kalan = 0
    kuyruk = kuyruk_kur(ozet, _bekleyen, n.sektor, _sayfasi_olan,
                        _bitisler, var)
    # Ayri degisken: `main` icindeki `_yenilenecek`e bakan TEK `if`
    # atlama kosulu olmali (bkz. test_bilanco_tazele, AST sinamasi).
    _yeniden_kuyruk = len(_yenilenecek) > 0
    if _yeniden_kuyruk:
        # OZETI YANLIS OLAN SAYFA ONCE (2026-12-20). Kararli siralama:
        # geri kalan duzen `kuyruk_kur`unki.
        _elle = {k.strip().upper() for k in n.once.split(",") if k.strip()}
        _acil = ((acil_yeniden_kodlar() | _elle)
                 & {k for k, _d in _yenilenecek})
        # SIRA (onay 2026-12-23): elle istenen; enflasyona gore
        # duzeltilmemis buyumeyi "reel" gosteren defter sayfalari (sapma
        # buyukten kucuge); defter listesinin KALANI; sonra eski kuyruk
        # (ozeti yanlis olan once). Onaylanan 150 sayfa once bitiyor.
        _puan = {k: v for (k, _d), v in _defter_ai.items()}
        kuyruk.sort(key=lambda t: yeniden_sira_anahtari(
            t[4], _elle, _acil, _puan, _bt.REEL_SAPMA_ESIGI))
        if _acil:
            print(f"  özeti yanlış {len(_acil)} sayfa defter listesinden sonra")
    _gecikme_bildir(ozet, var, _sayfasi_olan, _bitisler)

    for _oncelik, _sira, sektor, v, kod, oran in kuyruk:
        if yazilan >= n.sinir:
            print(f"\nsınıra ulaşıldı ({n.sinir})")
            print(f"yazılan {yazilan}, atlanan {atlanan}")
            _dokum(sebepler, yazilan, atlanan)
            return 0
        # SAGLAYICI KAPANDIYSA MALI TABLO DA CEKILMIYOR.
        #
        # `sirket_isle` ONCE tabloyu cekiyor, SONRA yorum istiyor.
        # Yorum kapisi kapandiginda kalan sirketlerin hepsi yine de
        # cekiliyordu -- yazilamayacagi KESIN olan sayfalar icin.
        #
        # OLCULDU (kosu #56, 2026-10-29): kota ilk sirkette kapandi,
        # hat 324 sirketi cekmeye DEVAM etti (~970 istek) ve
        # stockanalysis 8 ardisik redden sonra kapandi. Bedelini bir
        # sonraki adim odedi: "bölüm göçü" 186 sayfanin SIFIRINI
        # tasiyabildi, hepsi "eksik: hasilat, net_kar" dedi.
        #
        # BASKASININ SUNUCUSU: yazilamayacak bir sayfa icin istek
        # atmak, kendi isimize yaramadigi gibi kaynaga da yuk.
        # KOTA TUKENDIYSE BEKLE -- CIKMADAN ONCE.
        #
        # OLCULDU (2026-10-30, ardisik kosu gunlukleri):
        #
        #     06:13  haber   18 yorum      kota ACIK
        #     06:41  haber    0 yorum 429  kota DOLU
        #     06:45  bilanco        429    kota DOLU
        #     07:33  haber   24 yorum      kota ACIK yine
        #
        # Yani 'daily free allocation' mesaji YANILTICI: butce
        # ~50 dakikada kendini yeniliyor. Dogru tepki 'dogru saati
        # secmek' degil, TUKENDIGINDE BEKLEMEK.
        #
        # Model icindeki 5/15 SANIYELIK bekleme bu olcek icin cok
        # kisa; burasi DAKIKA olceginde bekliyor, mandali
        # sifirliyor ve AYNI sirketten devam ediyor.
        # GUN DONDU MU -- her sayfadan once (bkz. YENIDEN_URETIM_UTC_SAATI).
        if n.anlamsiz_yuzde and not yeniden_uretim_saati_mi(once=n.once):
            print("\nyeniden üretim penceresi kapandı (00:00 UTC) -- kalan "
                  "sayfalar bir sonraki gecenin artan kotasıyla")
            print(f"yazılan {yazilan}, atlanan {atlanan}")
            _dokum(sebepler, yazilan, atlanan)
            return 0
        while _saglayici_kapandi() and _kota_bekle():
            pass
        if _saglayici_kapandi():
            print(f"\nsağlayıcı kapandı -- kalan {len(kuyruk) - yazilan - atlanan}"
                  f" şirket için mali tablo ÇEKİLMİYOR")
            print(f"yazılan {yazilan}, atlanan {atlanan}")
            _dokum(sebepler, yazilan, atlanan)
            return 0
        bilgi = defter.get(kod)
        if not bilgi:
            continue
        # DONEME GORE ATLIYOR, SONSUZA DEK DEGIL.
        #
        # Once yalnizca koda bakiyordu: sirketin bir sayfasi varsa
        # bir daha HIC uretilmiyordu. Yeni ceyrek geldiginde de
        # atlanacakti -- yani "bir sonraki bilancolar" hic
        # yayimlanmazdi. Sessiz bir kilit: hata vermeden, hicbir
        # sey yapmadan.
        #
        # Artik kod VE donem birlikte, ON BILGIDEN araniyor
        # (bkz. `_yayimlanmis`).
        # KIYAS KUMESI SIRKETE GORE -- bkz. `kiyas_kumesi`.
        # Takvim disi mali yila sahip sirket kendi takvimindekilerle
        # kiyaslaniyor ve donem adini ay adlariyla aliyor.
        _medyan, _n, _donem, _mali_not = kiyas_kumesi(
            v, kod, _bitisler)
        if ((kod.upper(), _donem) in var
                and (kod.upper(), _donem) not in _yenilenecek):
            atlanan += 1
            sebepler["zaten yayımlanmış"] = \
                sebepler.get("zaten yayımlanmış", 0) + 1
            continue
        # KIYASSIZ SAYFA ARTIK YAZILIYOR -- bolum olmadan.
        #
        # Onceki kural sayfayi tumden atliyordu. Olculdu
        # (2026-10-14): spor kuluplerinin her donem grubu IKI sirket,
        # yani esik altinda ve medyan hic uretilmiyor. GSRAY'in
        # aciklanmis bilancosu bu yuzden haftalarca yayimlanmadan
        # kalirdi.
        #
        # Sayfanin geri kalani kiyasa bagli DEGIL: olcum tablosu, bir
        # yil oncesine gore degisim ve AI yorumu. Bolum yazilmiyor ve
        # NEDENI soyleniyor; bkz. `govde_kur`.
        # TEKRAR TEKRAR REDDEDILEN ESKI SAYFA KURAL OZETIYLE -- bkz.
        # `kural_ozeti`. Yalnizca defterle bayat, YAYINDAKI sayfa;
        # yeni sayfa ve elle istenen sayfa modeli bekliyor.
        _kural = False
        if (kod.upper(), _donem) in _defter_ai:
            _ret = icerik_ret_sayisi(kod, _donem)
            if _ret >= ICERIK_RET_ESIGI:
                _kural = True
                print(f"  {kod}: {_ret} içerik reddi -- kural özetiyle "
                      f"yazılıyor (model çağrısı yok)")
        islenen += 1
        ok, not_ = sirket_isle(kod, bilgi, sektor, _donem, oran,
                               _medyan, _n, kuru=n.kuru_calis,
                               mali_not=_mali_not,
                               bitis_iso=_bitisler.get(kod.upper(), ""),
                               kural=_kural)
        # KAYNAGA NAZIK DAVRANMAK BU ADIMDA DA GECERLI.
        #
        # OLCULDU (2026-10-31, kosu #61): bu adim 20 sayfa yazdiktan
        # sonra kaynak 429 vermeye basladi, `istek araligi 2.0 -> 4.0
        # -> 8.0 sn` satirlari dustu ve "KAYNAK KAPANDI -- 8 ardisik
        # red" geldi. Kalan 131 sirket "eksik: hasilat, net_kar,
        # aktif_toplami" diye atlandi -- yani kaynak degil BIZ
        # kapatmisiz. AYNI KOSUDA veri adimi 333 sirketi sonuna
        # kadar cekti.
        #
        # Fark tek bir seydi: bu adim istekler arasinda HIC
        # BEKLEMIYORDU. `bilanco_ag.ARA_SN` tam bu is icin var ve
        # kaynak "yavasla" dediginde `_yavasla()` onu buyutuyor --
        # ama bekleyen kimse olmadigi icin UYARLAMA ETKISIZDI:
        # gunluge "istek araligi 8.0 sn" yaziliyor ve hicbir sey
        # beklemiyordu. Olculen bir degerin kullanilmamasi, hic
        # olculmemesinden daha sinsi: gunluk tedbirin alindigini
        # soyluyor.
        #
        # ARALIK HER TURDA YENIDEN OKUNUYOR, basta bir kez degil:
        # deger kosu sirasinda degisiyor ve bir kez yakalamak
        # uyarlamayi yine etkisiz kilardi.
        #
        # KAYNAK KAPANDIYSA BEKLEMEK YOK: `cek` o durumda istek
        # atmadan donuyor, yani beklenecek bir sey yok. Kalan ~130
        # sirket icin 8 saniye beklemek 17 dakikayi hicbir seye
        # harcamak olurdu.
        # BEKLEME KOSULSUZ KALIYOR -- DEFTERDEN OKUNSA BILE.
        #
        # Ilk yazim `if kod.upper() not in DEFTERDEN:` diyordu ve
        # gerekcesi makuldu: istek atilmadiysa beklenecek bir sey
        # yok. `test_bilanco_penceresi.py` bunu REDDETTI ve haklıydi
        # -- o kuralin olcutu "kaynaga giden dongude KOSULSUZ
        # bekleme", ve kosul eklemek uc ayri mutasyonla kazanilmis
        # bir korumayi gevsetmek olurdu. Korumanin gerekcesi kendi
        # uzerinde yazili: dala saklanmis bir tedbir, bir sonraki
        # dalda yine unutuluyor.
        #
        # MALIYET OLCULDU, BUYUK DEGIL: bu adim kosu basina en cok
        # 60 sirket isliyor (`--sinir 60`) ve taban aralik 0,5 sn --
        # yani ~30 saniye. Aralik ancak KAYNAK yavaslattiginda
        # buyuyor; defterden okunan kosuda bu adim kaynaga hic
        # dokunmadigi icin aralik taban degerinde kaliyor.
        #
        # Otuz saniye icin bir korumayi zayiflatmak dogru takas
        # degil.
        bilanco_ag.ara_ver()      # bkz. bilanco_ag.ara_ver
        if ok:
            yazilan += 1
            print(f"  {kod:<8}{not_}")
        else:
            atlanan += 1
            # Sebebi TURUNE gore topla -- bkz. `sebep_turu`.
            # `eksik:` icin ":" sonrasi sirkete ozel ayrinti ve
            # atiliyor; `yorum yok:` icin ARIZANIN TURU ve
            # korunuyor. Ikisine ayni kurali uygulamak, dokumun
            # cevaplamasi gereken soruyu goturuyordu.
            _tur = sebep_turu(not_)
            sebepler[_tur] = sebepler.get(_tur, 0) + 1
            print(f"  {kod:<8}ATLANDI -- {not_}")

    print(f"\nyazılan {yazilan}, atlanan {atlanan}")
    # DEFTER KULLANIMI HER KOSUDA BASILIYOR -- SIFIR DA BIR SONUC.
    #
    # Defter sessizce bos kalirsa bu adim eskisi gibi aga duser,
    # kaynagi tuketir ve veri adimi yine dokuz sektoru atlar. O gun
    # gunlukte hicbir sey degismis gorunmezdi. Sayi burada duruyor
    # ki duzenegin olu oldugu ilk kosuda gorulsun.
    print(f"defterden okunan: {len(DEFTERDEN)}/{islenen} işlenen şirket "
          f"(ağa düşülen: {islenen - len(DEFTERDEN)})")
    _dokum(sebepler, yazilan, atlanan)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
