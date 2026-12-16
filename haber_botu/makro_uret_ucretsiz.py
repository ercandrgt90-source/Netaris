"""Ucretsiz makro uretim hatti -- API cagrisi yok, maliyet sifir.

    FRED / EVDS -> hareket hesabi -> KOD ILE YAZI -> tarama -> site

Bilanco hattindan farki veri kaynagi: burada rakamlar resmi istatistik
kurumlarindan otomatik cekilir. Bilanco tarafinda KAP otomatik cekilemedigi
icin elle giris gerekiyor; makro tarafinda boyle bir engel yok, o yuzden bu
hat bastan sona otomatiktir.

MALIYET
-------
FRED anahtar istemiyor ve ticari kullanima aciktir. TCMB EVDS ucretsiz ama
kayit ister; anahtar yoksa Turkiye serileri atlanir, yazi kuresel
gostergelerle uretilir.

Kullanim:
    python makro_uret_ucretsiz.py
    python makro_uret_ucretsiz.py --yayinla     # dogrudan site icerigine
"""

from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import sys
from dataclasses import replace

_KOK = pathlib.Path(__file__).parent
sys.path.insert(0, str(_KOK / "analiz"))
sys.path.insert(0, str(_KOK / "ai"))
sys.path.insert(0, str(_KOK / "kaynak"))

sys.path.insert(0, str(_KOK))

import beyin  # noqa: E402
import guvenlik  # noqa: E402
import makro  # noqa: E402
import makro_analiz  # noqa: E402
import prompt_makro  # noqa: E402
import yayin  # noqa: E402
import yazar_makro  # noqa: E402

ARSIV = _KOK / "ciktilar"

#: Yaziya giren gostergeler -- yorum bunlar uzerinden kuruluyor
SERILER = ("DCOILBRENTEU", "DFF", "DGS2", "DGS10")

#: Sitenin serit ve piyasa ozeti panelinde gorunecek genis set.
#: Yazidan ayri tutuluyor: panelde 13 gosterge olmasi iyi, yazida 13
#: gostergeyi yorumlamaya calismak metni dagitir.
PANEL_SERILERI = (
    # ENDEKSLER CIKARILDI -- LISANSI BIZDE DEGIL.
    #
    #     SP500, DJIA      S&P Dow Jones Indices LLC
    #     NASDAQCOM        Nasdaq, Inc.
    #     VIXCLS           Cboe Global Markets
    #
    # Dordu de FRED uzerinden geliyordu ama FRED bunlari KENDI
    # verisi olarak degil, saglayicinin izniyle dagitiyor. O izin
    # bize gecmiyor: seriyi FRED'den almak, yeniden yayimlama
    # hakkini da aldigimiz anlamina gelmiyor.
    #
    # Olculdu: dordu de fiyat seridindeydi ve serit `temel.html`de --
    # yani SITEDEKI 1.707 SAYFANIN HEPSINDE gorunuyorlardi. En genis
    # maruziyet, en az fark edilen yerdeydi.
    #
    # KOD SILINMEDI: `PANEL_ADLARI`, `SERIT_ADLARI` ve depo gecmisi
    # duruyor. Lisans alinirsa tek satirla geri gelir. Ayni yaklasim
    # DEXUSEU icin de kullanildi (asagida).
    #
    # GERIYE KALAN ONU KAMU KAYNAKLI: Fed (DFF, DGS*, T10Y2Y, DTWEXBGS),
    # EIA (petrol), ECB (EUR/USD), TCMB (kurlar). Bunlarin yeniden
    # yayimlanmasinda kisitlama yok.
    "DCOILBRENTEU", "DCOILWTICO",
    "DFF", "DGS2", "DGS10", "T10Y2Y",
    # DEXUSEU CIKARILDI: ayni buyuklugu ECB anahtarsiz ve AYNI IS GUNU
    # veriyor, FRED serisi ise alti is gunu geride geliyordu. Kod
    # tamamen silinmedi -- `PANEL_ADLARI` ve depo gecmisi duruyor,
    # yalnizca seride/panele girmiyor.
    "DTWEXBGS",
)

#: YALNIZCA DEPOYA yazilan seriler -- panele ve seride GIRMEZ.
#:
#: NEDEN AYRI LISTE
#: ----------------
#: Bu seriler `/varlik/` sayfalarindaki grafigi besliyor, piyasa
#: ozetini DEGIL. Panele koymak iki ayri sorun uretirdi:
#:
#:   1. Panel GUNLUK degisim hesapliyor (`_bicimle`). Aylik bir
#:      seriyi oraya koymak, bir ayi "gunluk degisim" diye yazdirir --
#:      sayi dogru, etiketi yanlis.
#:   2. Panel secilmis 13 kalemlik bir ozet; genisletmek okunurlugunu
#:      dusurur ve ana sayfadaki DOM yukunu artirir.
#:
#: OLCULDU (2026-10-29): grafta 13 kuresel varlik `seri_kodu` TASIMIYOR
#: ve sayfalarinda ne grafik ne haber vardi. Bu ikisi dogrulandi:
#:
#:     ECB_FAIZ  ECBDFR               gunluk   son 2026-10-28
#:     EA_TUFE   CP0000EZ19M086NEST   aylik    son 2026-09-01
#:
#: DIGERLERI BILINCLI OLARAK YOK -- hepsi olculdu:
#:
#:   BOJ_FAIZ, BOE_FAIZ  FRED'in IRSTCI01* serileri "politika faizi"
#:                       DEGIL, gecelik bankalar arasi faiz. Adini
#:                       politika faizi yazmak `politika_faizi.py`de
#:                       belgelenen hatanin aynisi olurdu.
#:   CN_BUYUME           CHNGDPNQDSMEI'nin son gozlemi 2023-07-01;
#:                       uc yil bayat seri yayimlanmaz.
#:   DE10Y               FRED yalnizca OECD kaynakli AYLIK seri
#:                       veriyor. Bundesbank'in kendi ucu GUNLUK ve
#:                       calisiyor (olculdu: 10.681 gozlem, son
#:                       2026-10-28) -- birincil kaynak oldugu icin
#:                       dogru yol o, ama kendi modulunu istiyor.
#:   JGB                 Japonya MoF'un CSV ucu 404 donuyor; baska
#:                       dogrulanmis ucretsiz kaynak bulunamadi.
#:   DAX, NIKKEI,        Hisse endeksi verisi LISANSLI. SP500 ve
#:   FTSE, STOXX         VIXCLS ayni sebeple cikarildi; ayni kurali
#:                       delmek icin sebep yok.
#:   USDJPY, GBPUSD      ECB capraz kurundan hesaplanabilir
#:                       (olculdu 2026-10-28: USD/JPY 157,96,
#:                       GBP/USD 1,3288) ama `ecb_kur` tek para
#:                       birimi yaziyor; capraz kur kendi isi.
DEPO_SERILERI = ("ECBDFR", "CP0000EZ19M086NEST")

#: LISANSI BIZDE OLMAYAN SERILER -- yayindan cikarildi.
#:
#: Liste kod icinde duruyor ki "neden yok" sorusunun cevabi kaybolmasin
#: ve bir gun lisans alinirsa hangi kodlarin geri gelecegi belli olsun.
#: `test_lisans.py` bunlarin YAYIN YOLLARINA girmedigini siniyor.
LISANSSIZ_SERILER = frozenset({
    "SP500",      # S&P Dow Jones Indices LLC
    "DJIA",       # S&P Dow Jones Indices LLC
    "NASDAQCOM",  # Nasdaq, Inc.
    "VIXCLS",     # Cboe Global Markets
})

#: Kac gozlemlik pencere. 14 islem gunu iki haftalik bir hareketi gosterir;
#: daha uzun pencere gunluk yorumu bulaniklastirir.
PENCERE = 14

#: DEPOYA yazilan pencere. Panelden bagimsiz ve cok daha derin.
#:
#: 14 gozlemle 200 gunluk ortalama hesaplanamaz. Haber sayfalarindaki
#: piyasa kutusu EMA20/50/200 gosteriyor ve bunun icin en az 200 islem
#: gunu gerekiyor; 260 bir yillik pay birakiyor.
#:
#: Ek maliyet yok: FRED'in CSV ucu zaten serinin TAMAMINI donduruyor,
#: `son_n` yalnizca kirpiyor. Derin cekmek ayni istek demek.
DEPO_PENCERE = 260


def _cek() -> dict:
    """Serileri ceker. Cekilemeyen seri None olarak isaretlenir.

    Tek bir seri cekilemedi diye butun yayin durmaz, ama sessizce de
    atlanmaz -- rapora not olarak duser ve yazida gorunur.
    """
    sonuc: dict = {}
    for kod in SERILER:
        try:
            sonuc[kod] = makro.fred(kod, son_n=PENCERE)
            s = sonuc[kod]
            print(f"  {kod:<14} {len(s.gozlemler):>3} gozlem, son {s.son.tarih}")
        except Exception as e:
            sonuc[kod] = None
            print(f"  {kod:<14} CEKILEMEDI: {type(e).__name__}: {e}")
    return sonuc


#: Seritte gorunecek kisa adlar
SERIT_ADLARI = {
    "SP500": "S&P 500",
    "NASDAQCOM": "NASDAQ",
    "DJIA": "DOW",
    "DCOILBRENTEU": "BRENT",
    "DCOILWTICO": "WTI",
    "DGS10": "ABD 10Y",
    "DGS2": "ABD 2Y",
    "DGS30": "ABD 30Y",
    "T10Y2Y": "10Y-2Y",
    "DFF": "FED",
    "VIXCLS": "VIX",
    "DTWEXBGS": "DXY",
    "DEXUSEU": "EUR/USD",
}

#: Panelde gosterilecek ad (seritteki kisaltmadan daha acik)
PANEL_ADLARI = {
    "SP500": "S&P 500",
    "NASDAQCOM": "Nasdaq",
    "DJIA": "Dow Jones",
    "DCOILBRENTEU": "Brent",
    "DCOILWTICO": "WTI",
    "DFF": "Fed politika faizi",
    "DGS2": "ABD 2 yıllık",
    "DGS10": "ABD 10 yıllık",
    "T10Y2Y": "10Y − 2Y farkı",
    "VIXCLS": "VIX",
    "DTWEXBGS": "Dolar endeksi",
    "DEXUSEU": "EUR/USD",
    "ECB_EURUSD": "EUR/USD",
    "TP.DK.USD.S.YTL": "USD/TRY",
    "TP.DK.EUR.S.YTL": "EUR/TRY",
}

#: Panel gruplari -- (baslik, kod listesi)
PANEL_GRUPLARI = (
    ("Endeksler", ("SP500", "NASDAQCOM", "DJIA")),
    ("Emtia", ("DCOILBRENTEU", "DCOILWTICO")),
    ("Faiz", ("DFF", "DGS2", "DGS10", "T10Y2Y")),
    ("Risk ve kur", ("VIXCLS", "DTWEXBGS", "ECB_EURUSD")),
)

SERIT_DOSYASI = _KOK.parent / "site" / "icerik" / "gostergeler.json"


def _tr(d: float, basamak: int = 2) -> str:
    """Turkce sayi: binlik nokta, ondalik virgul."""
    return f"{d:,.{basamak}f}".replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def fiyat_basamak(d: float) -> int:
    """Fiyat/endeks/kur icin ondalik basamak -- buyukluge gore.

    OLCULDU (2026-12-16): serit EUR/USD'yi "1,07" basiyordu (sabit iki
    basamak). Kur dort haneyle kotelenir; iki basamakta gunluk -%0,20
    hareket degerde HIC gorunmuyor (1,0712 -> 1,0691, ikisi de "1,07").
    Sitenin teknik kutusu (`site/piyasa_kutusu._basamak`) bunu zaten
    biliyordu; ayni kural burada eksikti. Iki kuralin ayni kaldigini
    `site/test_mobil_besleme.py` sinar.
    """
    a = abs(d)
    if a < 10:
        return 4
    if a < 1000:
        return 2
    return 0


def _bicimle(h, ad: str) -> dict:
    """Bir hareketi serit/panel kalemine cevirir."""
    fark = h.son_degisim

    if h.oran_mi:
        # Faiz ve getirilerde gunluk degisim BAZ PUAN ile yazilir.
        # "%4,23'ten %4,68'e yuzde 10,6 artti" teknik olarak dogru ama
        # piyasa dilinde yanlistir; dogrusu "45 baz puan".
        deger = "%" + _tr(h.son)
        fark_metin = (
            f"{fark * 100:+.0f} bp"
            if fark is not None and abs(fark) >= 0.005
            else "0 bp"
        )
    elif h.birim == "puan":
        # Getiri farki ve kredi primi zaten puan cinsinden
        deger = _tr(h.son)
        fark_metin = (
            f"{fark * 100:+.0f} bp" if fark is not None else "—"
        )
    else:
        # Fiyat ve endekslerde yuzde degisim anlamli.
        # Endeksler binlik basamakli, ondalik gerekmez; kur dort hane.
        deger = _tr(h.son, fiyat_basamak(h.son))
        if fark is not None and h.onceki:
            yuzde = (h.son / h.onceki - 1) * 100
            # TURKCE YUZDE: isaret sayidan ONCE. Bkz. piyasa_kutusu._yuzde.
            fark_metin = ("+" if yuzde >= 0 else "-") + "%" + f"{abs(yuzde):.2f}".replace(".", ",")
        else:
            fark_metin = "—"

    yon = "yatay"
    if fark is not None and fark > 0:
        yon = "artis"
    elif fark is not None and fark < 0:
        yon = "azalis"

    return {
        "kod": h.kod, "ad": ad, "deger": deger, "fark": fark_metin,
        "yon": yon, "tarih": h.son_tarih, "birim": h.birim,
    }

#: Serit kalemlerinin TCMB'den gelen bolumu -- (seri kodu, gorunen ad).
#:
#: NEDEN AYRI: serit yalnizca FRED'den besleniyordu ve FRED'in gunluk
#: KUR serileri bu makineden olculdugunde ON GUN geride geliyordu
#: (DEXUSEU 2026-07-31, DTWEXBGS 2026-07-31). Ustelik Turk okurun en cok
#: baktigi USD/TRY seritte HIC YOKTU.
#:
#: Veri zaten elimizdeydi: EVDS hatti TP.DK.USD.S.YTL ve
#: TP.DK.EUR.S.YTL serilerini AYNI GUN depoya yaziyor. Yani eksik olan
#: kaynak degil, seridin o kaynagi kullanmasiydi.
#: (birincil kod, yedek kod, ad)
#:
#: BIRINCIL TCMB BULTENI, YEDEK EVDS. Ikisi ayni buyuklugu olcuyor ama
#: TARIHI FARKLI ANLAMDA kullaniyor:
#:
#:     EVDS `TP.DK.*.S.YTL`  tarih = kurun GECERLI OLDUGU gun
#:     `TCMB_*TRY`           tarih = bultenin ACIKLANDIGI gun
#:
#: Olculdu (2026-11-21, Cumartesi): EVDS tarihi okura OLMAMIS BIR GUN
#: gosteriyordu -- "23 Kasim 2026", 2.973 yayimlanmis sayfada. Gerekce
#: ve dogrulamanin tamami `kaynak/tcmb_kur.py` basinda.
#:
#: YEDEK BIRAKILDI, SILINMEDI: bulten cekilemezse serit kalem
#: KAYBETMEMELI. Yedege dusuldugunde tarih yine bir is gunu ileri
#: olur; bu, kalemi hic gostermemekten iyidir ve `gosterge_yaz`
#: gelecek tarihli satiri zaten yazmiyor.
KUR_KALEMLERI = (
    ("TCMB_USDTRY", "TP.DK.USD.S.YTL", "USD/TRY"),
    ("TCMB_EURTRY", "TP.DK.EUR.S.YTL", "EUR/TRY"),
    # EUR/USD ECB'den. FRED'in `DEXUSEU` serisi ayni olcumde ALTI IS
    # GUNU geride geliyordu; ECB kendi referans kurunu her is gunu
    # yayimliyor ve son tarihi en son is gunuydu. FRED serisi seritten
    # cikariliyor (asagida), depoda gecmis olarak duruyor.
    ("ECB_EURUSD", "", "EUR/USD"),
)


def _kur_kalemleri() -> list[dict]:
    """TCMB kurlarini serit kalemine cevirir. Depo yoksa bos doner."""
    cikti: list[dict] = []
    try:
        with beyin.baglan() as b:
            for kod, yedek, ad in KUR_KALEMLERI:
                satir = b.execute(
                    "SELECT tarih, deger FROM gosterge WHERE kod=?"
                    " ORDER BY tarih DESC LIMIT 2", (kod,)).fetchall()
                if not satir and yedek:
                    # Bulten cekilememis. Kalemi dusurmek yerine eski
                    # kaynaga donuluyor -- gerekce KUR_KALEMLERI'nde.
                    kod = yedek
                    satir = b.execute(
                        "SELECT tarih, deger FROM gosterge WHERE kod=?"
                        " ORDER BY tarih DESC LIMIT 2", (kod,)).fetchall()
                if not satir:
                    continue
                son = float(satir[0][1])
                onceki = float(satir[1][1]) if len(satir) > 1 else None
                yuzde = ((son / onceki - 1) * 100
                         if onceki else None)
                cikti.append({
                    "kod": kod, "ad": ad, "deger": _tr(son, fiyat_basamak(son)),
                    "fark": (("+" if yuzde >= 0 else "-") + "%"
                             + f"{abs(yuzde):.2f}".replace(".", ",")
                             if yuzde is not None else "—"),
                    "yon": ("artis" if yuzde and yuzde > 0
                            else "azalis" if yuzde and yuzde < 0 else "yatay"),
                    # Birim KOTASYON para birimi: EUR/USD "TL" yaziyordu
                    # (olculdu 2026-12-16, gostergeler.json).
                    "tarih": satir[0][0],
                    "birim": ("TL" if ad.endswith("/TRY")
                              else ad.rsplit("/", 1)[-1]),
                })
    except Exception as e:                                # noqa: BLE001
        print(f"  kur kalemleri okunamadi: {type(e).__name__}")
    return cikti


#: Bu kadar gunden eski kalem BAYAT sayilir ve sayfada tarihi GORUNUR.
#:
#: Serit "canli fiyat" izlenimi veriyor ama kalemlerin tarihleri birbirini
#: tutmuyordu: S&P uc gunluk, Brent yedi gunluk, EUR/USD ON gunluk --
#: hepsi ayni gri noktayla, ayni satirda. Okur hangisinin ne kadar eski
#: oldugunu goremiyordu.
#:
#: Kalem DUSURULMUYOR: Brent yedi gun gecikmeli de olsa bu sitenin en
#: merkezi fiyati ve onu gizlemek, okuru bilgiden mahrum birakir.
#: Gosterilen sey degismiyor, YANINDA KAC GUNLUK OLDUGU yaziliyor.
SERIT_BAYAT_GUN = 3

#: Serinin YAYIN RITMI -- bayat gorunen kalemin neden bayat oldugu.
#:
#: Olculdu: Brent ve WTI seritte bes is gunu geride gorunuyor ve bu
#: BIZIM gecikmemiz sanilabilir. Degil -- EIA bu iki gunluk spot
#: seriyi HAFTALIK yayimliyor (sayfasinda "Release Date: 8/5/2026,
#: Next Release Date: 8/12/2026" yaziyor, ikisi de carsamba).
#:
#: Ucretsiz ve anahtarsiz daha taze bir kaynak arandi ve BULUNAMADI:
#:   EIA API      anahtar istiyor VE ayni haftalik ritmi tasiyor
#:   OPEC sepeti  403 (bot engeli)
#:   Stooq        engelli (dogrulama duvari)
#:   Kanada MB    emtia serisi ucta yok
#:   Dunya Bankasi aylik
#: Gunluk ham petrol fiyati vadeli piyasadan gelir ve ucretsiz,
#: anahtarsiz, kullanim sartlarina uygun bir ucu yok.
#:
#: Yapilabilecek sey sayiyi taze GOSTERMEK degil, neden oyle oldugunu
#: SOYLEMEK. Bu metin kalemin baloncuguna giriyor.
YAYIN_RITMI = {
    "DCOILBRENTEU": "EIA bu seriyi haftalık yayımlıyor (çarşamba)",
    "DCOILWTICO": "EIA bu seriyi haftalık yayımlıyor (çarşamba)",
    "DTWEXBGS": "Fed bu endeksi haftalık yayımlıyor",
}


def _is_gunu_farki(eski: datetime.date, yeni: datetime.date) -> int:
    """Iki tarih arasindaki IS GUNU sayisi (hafta sonu sayilmaz).

    TAKVIM GUNU YANLIS OLCUYOR. Pazartesi gunu bakildiginda S&P 500'un
    CUMA kapanisi elde olan EN GUNCEL veridir -- borsa hafta sonu
    kapali. Takvim gunuyle olculunce o kalem "3 gun eski" cikiyor ve
    seritte bayat isaretleniyordu; olculdu, 14 kalemin 12'si bayat
    gorundu. Oysa gercekten geride olan dorttu.

    Ters yonde yanlis isaretlemek, hic isaretlememekten kotudur: okur
    dogru veriyi de suphelenerek okur.
    """
    if yeni <= eski:
        return 0
    n = 0
    g = eski
    while g < yeni:
        g += datetime.timedelta(days=1)
        if g.weekday() < 5:            # 5=cumartesi, 6=pazar
            n += 1
    return n


#: Seri -> bir sonraki yayin tarihi. `_panel_yaz` dolduruyor; aga
#: erisilemezse BOS kaliyor ve baloncukta yalnizca ritim yaziyor.
_sonraki_yayin: dict[str, str] = {}


def _bayat_isaretle(kalemler: list[dict]) -> int:
    """Eski kalemlere `bayat` ve `gun` alani ekler. Bayat sayisini doner."""
    bugun = datetime.date.today()
    n = 0
    for k in kalemler:
        try:
            gun = _is_gunu_farki(datetime.date.fromisoformat(k["tarih"]), bugun)
        except (ValueError, KeyError, TypeError):
            continue
        k["gun"] = gun
        k["bayat"] = gun >= SERIT_BAYAT_GUN
        if k["bayat"] and k.get("kod") in YAYIN_RITMI:
            k["ritim"] = YAYIN_RITMI[k["kod"]]
            # SONRAKI YAYIN TARIHI de yaziliyor. "Bu veri eski" ile
            # "bu veri carsamba yenilenecek" ayni sey degil; ikincisi
            # okurun ne yapacagini biliyor.
            sonraki = _sonraki_yayin.get(k["kod"])
            if sonraki:
                # "sonraki bugün" bozuk Turkce. Yakin gunlerde cumle
                # degisiyor: "· bugün yenileniyor" / "· sonraki 19
                # Ağustos". Tarih dili `eia_takvim._tr_tarih`ten
                # geliyor.
                k["ritim"] += (
                    f" · {sonraki} yenileniyor"
                    if sonraki in ("bugün", "yarın")
                    else f" · sonraki {sonraki}")
        n += k["bayat"]
    return n


def _panel_yaz(panel_gorunum) -> None:
    """Serit ve piyasa ozeti panelinin verisini siteye yazar.

    Bu CANLI bir akis DEGIL: her kalem kendi son gozlem tarihini tasir ve
    sayfada gri noktayla "son veri" olarak isaretlenir. Canli olanlar
    (kripto, altin) tarayicida `canli.js` tarafindan eklenir ve yesil
    noktayla ayrilir.
    """
    # KUR KALEMLERI EN BASTA.
    #
    # Turk okur serite once USD/TRY icin bakiyor; S&P 500 ondan sonra
    # gelir. Ustelik bu ikisi seridin AYNI GUN olan tek kalemleri.
    kalemler = _kur_kalemleri() + [
        _bicimle(h, SERIT_ADLARI.get(h.kod, h.ad)) for h in panel_gorunum.hareketler
    ]
    # EIA yayin takvimi: anahtarsiz, sayfadan okunuyor. Erisilemezse
    # sessizce atlaniyor -- serit yine kuruluyor.
    try:
        import eia_takvim  # noqa: PLC0415
        _sonraki_yayin.update({k: v for k, v in eia_takvim.hepsi().items() if v})
    except Exception as e:                                # noqa: BLE001
        print(f"  EIA yayin takvimi okunamadi: {type(e).__name__}")

    n_bayat = _bayat_isaretle(kalemler)
    if n_bayat:
        print(f"  {n_bayat}/{len(kalemler)} kalem {SERIT_BAYAT_GUN} gunden "
              f"eski -- seritte tarihi gorunecek")
    bul = {k["kod"]: k for k in kalemler}

    gruplar = []
    for baslik, kodlar in PANEL_GRUPLARI:
        icerik = []
        for kod in kodlar:
            k = bul.get(kod)
            if k is None:
                continue
            icerik.append({**k, "ad": PANEL_ADLARI.get(kod, k["ad"])})
        if icerik:
            gruplar.append({"baslik": baslik, "kalemler": icerik})

    SERIT_DOSYASI.parent.mkdir(parents=True, exist_ok=True)
    SERIT_DOSYASI.write_text(
        json.dumps(
            {
                # DOSYANIN DAMGASI EN TAZE KALEMDEN.
                #
                # `en_son_tarih` yalnizca FRED serilerine bakiyordu ve
                # serit artik TCMB kurlarini da tasiyor. Olculdu: kur
                # kalemleri 2026-08-11 iken dosya "2026-08-10" diyordu,
                # yani serit kendi icerdiginden eski gorunuyordu.
                "guncelleme": max(
                    [k["tarih"] for k in kalemler if k.get("tarih")]
                    or [panel_gorunum.en_son_tarih]),
                "kaynak": "FRED (St. Louis Fed)",
                "kalemler": kalemler,
                "gruplar": gruplar,
            },
            ensure_ascii=False, indent=2,
        ),
        encoding="utf-8",
    )
    print(f"panel verisi: {len(kalemler)} gosterge, {len(gruplar)} grup "
          f"-> {SERIT_DOSYASI.relative_to(_KOK.parent)}")


def main() -> int:
    a = argparse.ArgumentParser(description="Ucretsiz makro yorum hatti")
    a.add_argument("--yayinla", action="store_true",
                   help="site icerik klasorune de yaz")
    args = a.parse_args()

    print("=" * 66)
    print("MAKRO GORUNUM  (ucretsiz hat)")
    print("=" * 66)

    seriler = _cek()
    gorunum = makro_analiz.hesapla(seriler)

    if not gorunum.hareketler:
        print("\nHicbir gosterge cekilemedi -- yazi uretilmedi.")
        return 1

    print(f"\n{len(gorunum.hareketler)} gosterge yaziya girecek")
    for h in gorunum.hareketler:
        print(f"  {h.ad}: {h.son} {h.birim} ({h.son_tarih})")

    # Panel icin genis set ayrica cekilir -- yazi 4 gostergeyi yorumluyor,
    # panel 12'sini gosteriyor
    print("\npanel gostergeleri")
    panel_seriler: dict = {}
    # Derin cekiliyor, panele KIRPILARAK veriliyor.
    #
    # Panel iki haftalik hareketi gostermeli -- 260 gozlemle beslenirse
    # "gunluk degisim" 260 gun oncesine gore hesaplanir ve rakam anlamsiz
    # cikar. Depo ise derin seriyi oldugu gibi aliyor.
    derin_seriler: dict = {}
    for kod in PANEL_SERILERI:
        try:
            derin_seriler[kod] = makro.fred(kod, son_n=DEPO_PENCERE)
        except Exception as e:
            derin_seriler[kod] = None
            print(f"  {kod:<14} CEKILEMEDI: {type(e).__name__}")

    for kod, seri in derin_seriler.items():
        panel_seriler[kod] = (
            None if seri is None
            else replace(seri, gozlemler=seri.gozlemler[-PENCERE:])
        )
    panel_gorunum = makro_analiz.hesapla(panel_seriler)
    _panel_yaz(panel_gorunum)

    # Depoya butun gozlemleri yaz -- panel yalnizca SON degeri gosterir,
    # depo GECMISI biriktirir. Zamanla kendi zaman serimiz olusur ve
    # FRED'e gitmeden "gecen ay Brent kacti" sorulabilir.
    # DEPOYA OZEL SERILER -- panele girmedikleri icin `derin_seriler`
    # yerine ayri bir sozlukte tutuluyor. `panel_gorunum` yukarida
    # zaten hesaplandi; buraya karismiyorlar.
    print("")
    print("varlik sayfasi serileri (panele girmez)")
    depo_seriler: dict = {}
    for kod in DEPO_SERILERI:
        try:
            depo_seriler[kod] = makro.fred(kod, son_n=DEPO_PENCERE)
            s = depo_seriler[kod]
            print(f"  {kod:<22} {len(s.gozlemler):>3} gozlem,"
                  f" son {s.son.tarih}")
        except Exception as e:
            depo_seriler[kod] = None
            print(f"  {kod:<22} CEKILEMEDI: {type(e).__name__}")

    gozlemler = []
    for kod, seri in list(derin_seriler.items()) + list(
            depo_seriler.items()):
        if seri is None:
            continue
        for g in seri.gozlemler:
            gozlemler.append({
                "kod": kod, "tarih": g.tarih, "deger_ham": g.deger,
                "birim": seri.birim, "ad": seri.ad, "kaynak": seri.kaynak,
            })
    with beyin.baglan() as b:
        with beyin.calisma_kaydi(b, "makro") as ozet:
            n = beyin.gosterge_yaz(b, gozlemler)
            ozet.update({"yeni_gozlem": n, "seri": len(panel_seriler)})
    print(f"depo: {n} yeni gozlem ({len(gozlemler)} okundu)")

    govde = yazar_makro.yaz(gorunum)
    # Tarama yayimlanan sayfanin hali uzerinden; uyari metni altbilgide
    # zaten var, govdeye ikinci kez yazilmiyor
    metin = f"{govde}\n\n{prompt_makro.UYARI_METNI}\n"

    print(f"\nyazi uretildi: {len(govde.split())} kelime, maliyet $0.00")
    print("\nifade taramasi")
    print("-" * 66)
    print(guvenlik.rapor(metin))
    tamam, _ = guvenlik.yayinlanabilir(metin)

    ARSIV.mkdir(exist_ok=True)
    arsiv_yolu = ARSIV / f"makro-{gorunum.en_son_tarih}-ucretsiz.md"
    arsiv_yolu.write_text(metin, encoding="utf-8")
    print(f"\narsiv: {arsiv_yolu.relative_to(_KOK)}")

    if not tamam:
        print("DURUM: ENGELLENDI -- site icerigine yazilmadi")
        return 1

    if args.yayinla:
        # Gorsel, yazidaki EN BUYUK hareketi yapan serinin gercek
        # gozlemlerinden cizilir -- temsili bir grafik degil, verinin kendisi
        cizilecek = seriler.get("DCOILBRENTEU") or next(
            (s for s in seriler.values() if s is not None), None
        )
        grafik = birim = kod = ""
        if cizilecek is not None:
            grafik = ";".join(
                f"{g.deger:.2f}".replace(".", ",") for g in cizilecek.gozlemler
            )
            kod, birim = cizilecek.ad, cizilecek.birim

        dosya = yayin.yaz_makro(
            govde,
            konu="Küresel göstergeler",
            kaynak="FRED (St. Louis Fed)",
            grafik=grafik,
            grafik_kod=kod,
            grafik_birim=birim,
            kaynaklar="FRED",
            sayimlar=";".join([
                f"{len(gorunum.hareketler)}|yorumlanan gösterge",
                f"{sum(len(s.gozlemler) for s in seriler.values() if s)}|gözlem noktası",
                f"{PENCERE}|işlem günü penceresi",
                f"{len(panel_seriler)}|panelde izlenen seri",
            ]),
        )
        print(f"site icerigi: {dosya.relative_to(_KOK.parent)}")
        print("DURUM: taslak hazir -- 'python site/yayinla.py'")
    else:
        print("DURUM: yalnizca arsive yazildi (--yayinla ile site icerigine gider)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
