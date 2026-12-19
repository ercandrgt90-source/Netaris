"""Makro veri baglayicilari -- ucretsiz ve ticari kullanima acik kaynaklar.

TASARIM ILKESI, BILANCO MOTORUYLA AYNI
--------------------------------------
Butun rakamlar ve degisimler burada hesaplanir; modele hazir verilir.
Model yalnizca yorumlar. Makro icerikte de tek uydurma rakam guveni bitirir.

KAYNAK SECIMI -- lisans onemli
------------------------------
* **FRED** (St. Louis Fed): 800 binden fazla seri, gunluk sinir yok,
  **ticari kullanim acikca serbest**, grafik CSV ucu icin anahtar bile
  gerekmiyor. ABD ve kuresel gostergeler icin ana kaynak.

* **TCMB EVDS**: Turkiye verisi icin resmi kaynak. Kayit ucretsiz, API
  anahtari gerekiyor. Turkiye pazari icin vazgecilmez -- TUFE, politika
  faizi, kur, rezervler.

* **Dunya Bankasi**: cok serbest sartlar, yeniden dagitima izin veriyor.
  Yavas olabiliyor; yedek kaynak.

Bilincli olarak KULLANILMAYANLAR: "ucretsiz katman" sunan haber API'leri
(NewsAPI vb.) genellikle ticari kullanimi yasaklar. isyatirimhisse'de
gordugumuz tuzagin aynisi -- kod serbest, veri kullanimi degil.
"""

from __future__ import annotations

import io
import os
from dataclasses import dataclass
from datetime import date

import httpx

# Kimlik TEK yerden gelir; 20 dosyada elle yazilinca surukledi.
# Iki bicim de kullaniliyor: `import makro` (kaynak/ sys.path'te)
# ve `from kaynak import makro` (haber_botu/ sys.path'te).
try:
    from kimlik import ajan
except ImportError:  # pragma: no cover -- paket bicimiyle cagrildi
    from kaynak.kimlik import ajan

BASLIKLAR = {"User-Agent": ajan("makro seriler")}
ZAMAN_ASIMI = 40.0


@dataclass(frozen=True)
class Gozlem:
    tarih: str
    deger: float


@dataclass
class Seri:
    kod: str
    ad: str
    birim: str
    kaynak: str
    gozlemler: list[Gozlem]

    @property
    def son(self) -> Gozlem | None:
        return self.gozlemler[-1] if self.gozlemler else None

    def onceki(self, geri: int = 1) -> Gozlem | None:
        i = len(self.gozlemler) - 1 - geri
        return self.gozlemler[i] if i >= 0 else None

    def degisim(self, geri: int = 1) -> float | None:
        """Puan cinsinden degisim. Oran serilerinde dogru olcu budur.

        Faiz %3,63'ten %4,00'a ciktiginda "yuzde 10 artti" demek yaniltir;
        dogru ifade "37 baz puan artti"dir.
        """
        s, o = self.son, self.onceki(geri)
        if s is None or o is None:
            return None
        return s.deger - o.deger

    def bicimle(self) -> str:
        if self.son is None:
            return f"{self.ad}: veri yok"
        satir = f"{self.ad}: {self.son.deger:,.2f} {self.birim} ({self.son.tarih})"
        d = self.degisim()
        if d is not None:
            satir += f"  onceki gozleme gore {d:+.2f} {self.birim}"
        return satir


# ---------------------------------------------------------------------------
# FRED -- anahtar gerektirmeyen CSV ucu
# ---------------------------------------------------------------------------

# Adlar sayfada aynen gorunuyor -- duzgun Turkce yazilmalari sart.
# Hepsi FRED'in anahtarsiz CSV ucundan geliyor ve ticari kullanima acik.
FRED_SERILER = {
    # Faiz
    # AD "POLITIKA FAIZI" ILE BASLAMIYOR.
    #
    # Fed'in KARAR VERDIGI sey bir ARALIK (target range, orn.
    # %3,50-%3,75); DFF ise o aralik icinde piyasada olusan EFEKTIF
    # orandir. Ad "ABD politika faizi (efektif fed fonu)" iken sayfada
    # parantez kirpilarak "ABD politika faizi %3,63" gorunuyordu ve
    # okur bunu Fed'in acikladigi karar sanabilirdi.
    #
    # Adin bas kismi ne OLDUGUNU soylemeli; kategori degil.
    "DFF": ("ABD efektif fed fonu oranı", "%"),
    "DGS2": ("ABD 2 yıllık tahvil getirisi", "%"),
    "DGS10": ("ABD 10 yıllık tahvil getirisi", "%"),
    "DGS30": ("ABD 30 yıllık tahvil getirisi", "%"),
    "T10Y2Y": ("10Y-2Y getiri farkı", "puan"),
    # Endeksler
    "SP500": ("S&P 500", "endeks"),
    "NASDAQCOM": ("Nasdaq Composite", "endeks"),
    "DJIA": ("Dow Jones Sanayi", "endeks"),
    # Risk ve kur
    "VIXCLS": ("VIX oynaklık endeksi", "endeks"),
    "DTWEXBGS": ("Dolar endeksi (geniş)", "endeks"),
    "DEXUSEU": ("EUR/USD", "USD"),
    "BAMLH0A0HYM2": ("Yüksek getirili tahvil primi", "puan"),
    # Emtia
    "DCOILBRENTEU": ("Brent petrol", "USD/varil"),
    "DCOILWTICO": ("WTI petrol", "USD/varil"),
    # Enflasyon
    "CPIAUCSL": ("ABD TÜFE (endeks)", "endeks"),
    # --- Euro Bolgesi: VARLIK SAYFALARI ICIN, PANELE GIRMEZ ---
    #
    # Ikisi de `makro_uret_ucretsiz.DEPO_SERILERI` uzerinden yalnizca
    # DEPOYA yaziliyor; gerekcesi orada yazili.
    #
    # LISANS: ECBDFR'nin kaynagi ECB'nin KENDISI, CP0000EZ19M086NEST'in
    # kaynagi Eurostat. Ikisi de kamu kurumu verisi ve yeniden
    # yayimlanmasinda kisitlama yok -- SP500/VIXCLS'ten ayrildiklari
    # nokta tam bu (bkz. `LISANSSIZ_SERILER`).
    "ECBDFR": ("ECB mevduat faizi", "%"),
    "CP0000EZ19M086NEST": ("Euro Bölgesi TÜFE (endeks)", "endeks"),
}

#: Ana sayfadaki piyasa ozeti panelinde gruplama.
#: BIST 100 BILINCLI OLARAK YOK: BIST endeks verisi lisansli, ucretsiz ve
#: ticari kullanima acik bir kaynagi bulunmuyor. Uydurmak yerine yok.
PANEL_GRUPLARI = (
    # "ENDEKSLER" GRUBU KALDIRILDI -- lisansi bizde degil.
    #
    #     SP500, DJIA   S&P Dow Jones Indices LLC
    #     NASDAQCOM     Nasdaq, Inc.
    #     VIXCLS        Cboe Global Markets
    #
    # Dordu de FRED uzerinden geliyordu ama FRED bunlari kendi verisi
    # olarak degil, saglayicinin IZNIYLE dagitiyor ve o izin bize
    # gecmiyor. Ayrintili gerekce `makro_uret_ucretsiz.LISANSSIZ_SERILER`
    # yaninda yazili.
    #
    # BIST de ayni sebeple yok (asagidaki nota bakin) -- yani panelde
    # hisse endeksi HIC gorunmuyor. Eksik bir grup, lisanssiz bir
    # gruptan iyidir.
    ("Emtia", ("DCOILBRENTEU", "DCOILWTICO")),
    ("Faiz", ("DFF", "DGS2", "DGS10", "T10Y2Y")),
    # EUR/USD ICIN DEXUSEU DEGIL ECB.
    #
    # FRED'in DEXUSEU serisi alti is gunu geride geliyor (bkz.
    # kaynak/ecb_kur.py). Panel bir donem once ECB'ye tasindi ama BU
    # LISTE cevrilmemisti; tazelik olcumu onu 22 gunluk gosterdi ve
    # varligin grafigi hala oradan besleniyordu.
    #
    # Bir kaynak degistirilirken ona bagli her yer taranmali: iki deger
    # de "gercek" oldugu icin hata sessiz kaliyor, yalnizca ayni gune
    # ait olmuyorlar.
    # VIXCLS CIKARILDI (Cboe lisansi). Grup adi "Risk ve kur" kaldi
    # cunku dolar endeksi de bir risk gostergesi olarak okunuyor.
    ("Risk ve kur", ("DTWEXBGS", "ECB_EURUSD")),
)


#: FRED'IN RESMI API'SI -- anahtar `FRED_API_ANAHTARI` ortam degiskeninden.
#:
#: Olculdu (2026-12-19): `fredgraph.csv` 18 Aralik'tan beri Akamai bot
#: korumasinin arkasinda. CI'dan 403 + `_abck` cerezi donuyor, bu
#: makineden yanit hic gelmiyor. Etkisi: DFF, DGS2, DGS10, Brent ve
#: takvimdeki butun ABD serileri (PAYEMS, PCE, perakende...) dondu.
#: Bot korumasini atlatmak dogru yol degil; FRED'in kendi sundugu yol
#: ucretsiz anahtarli API.
#:
#: Anahtar yoksa eski uca dusuluyor: davranis anahtar eklenene kadar
#: DEGISMIYOR, yani bu kod dagitilmasi risksiz.
FRED_API = "https://api.stlouisfed.org/fred/series/observations"


def fred_anahtari() -> str:
    return os.environ.get("FRED_API_ANAHTARI", "").strip()


def _fred_api(kod: str, anahtar: str) -> list[tuple[str, str]]:
    """(tarih, ham deger) ciftleri. HATA MESAJI ADRESI TASIMIYOR.

    `raise_for_status` mesaji tam adresi, yani ANAHTARI icerir; cagiran
    taraflar `{e}` basiyor ve CI gunlugu herkese acik olabilir. Bu
    yuzden durum kodu kendi mesajimizla yeniden firlatiliyor.
    """
    with httpx.Client(headers=BASLIKLAR, timeout=ZAMAN_ASIMI) as c:
        try:
            y = c.get(FRED_API, params={"series_id": kod, "api_key": anahtar,
                                        "file_type": "json"})
        except httpx.HTTPError as e:
            raise RuntimeError(f"FRED API'ye ulasilamadi: "
                               f"{type(e).__name__}") from None
    if y.status_code != 200:
        raise RuntimeError(f"FRED API {y.status_code} dondu ({kod})")
    return [(o.get("date", ""), o.get("value", ""))
            for o in (y.json().get("observations") or [])]


def _fred_csv(kod: str) -> list[tuple[str, str]]:
    with httpx.Client(headers=BASLIKLAR, timeout=ZAMAN_ASIMI) as c:
        y = c.get("https://fred.stlouisfed.org/graph/fredgraph.csv", params={"id": kod})
        y.raise_for_status()
    ciftler: list[tuple[str, str]] = []
    okuyucu = io.StringIO(y.text)
    next(okuyucu, None)  # baslik satiri
    for satir in okuyucu:
        parcalar = satir.strip().split(",")
        if len(parcalar) >= 2:
            ciftler.append((parcalar[0], parcalar[1]))
    return ciftler


def fred(kod: str, son_n: int = 60) -> Seri:
    """FRED'den seri ceker. Anahtar varsa resmi API, yoksa fredgraph.csv.

    Iki yol AYNI (tarih, ham) ciftlerini veriyor; ayristirma tek yerde.
    """
    ad, birim = FRED_SERILER.get(kod, (kod, ""))
    a = fred_anahtari()
    ciftler = _fred_api(kod, a) if a else _fred_csv(kod)

    gozlemler: list[Gozlem] = []
    for tarih, ham in ciftler:
        # FRED eksik gozlemi "." ile isaretler -- sifir degil, veri yok
        if ham in (".", ""):
            continue
        try:
            gozlemler.append(Gozlem(tarih, float(ham)))
        except ValueError:
            continue

    return Seri(kod, ad, birim, "FRED (St. Louis Fed)", gozlemler[-son_n:])


# ---------------------------------------------------------------------------
# TCMB EVDS -- Turkiye verisi, anahtar gerekiyor
# ---------------------------------------------------------------------------

EVDS_SERILER = {
    "TP.FG.J0": ("TÜFE (2003=100)", "endeks"),
    "TP.FE.OKTG01": ("Politika faizi", "%"),
    "TP.DK.USD.A.YTL": ("USD/TRY (alış)", "TL"),
    "TP.AB.A01": ("Brüt rezervler", "milyon USD"),
}


class EvdsAnahtariYok(RuntimeError):
    pass


def evds(kod: str, baslangic: str = "01-01-2024", bitis: str | None = None) -> Seri:
    """TCMB EVDS'den seri ceker.

    Anahtar: evds2.tcmb.gov.tr adresinden ucretsiz kayitla alinir, sonra
    EVDS_API_ANAHTARI ortam degiskenine yazilir.
    """
    anahtar = os.environ.get("EVDS_API_ANAHTARI")
    if not anahtar:
        raise EvdsAnahtariYok(
            "EVDS_API_ANAHTARI ayarlanmamis.\n"
            "  1. evds2.tcmb.gov.tr adresinden ucretsiz kayit olun\n"
            "  2. Profilim sayfasindan 'API Key Kopyala'\n"
            '  3. PowerShell:  $env:EVDS_API_ANAHTARI = "..."'
        )

    ad, birim = EVDS_SERILER.get(kod, (kod, ""))
    bitis = bitis or date.today().strftime("%d-%m-%Y")

    with httpx.Client(headers={**BASLIKLAR, "key": anahtar}, timeout=ZAMAN_ASIMI) as c:
        y = c.get(
            "https://evds2.tcmb.gov.tr/service/evds/",
            params={
                "series": kod,
                "startDate": baslangic,
                "endDate": bitis,
                "type": "json",
            },
        )
        y.raise_for_status()
        veri = y.json()

    alan = kod.replace(".", "_")
    gozlemler = []
    for satir in veri.get("items", []):
        ham = satir.get(alan)
        if ham in (None, "", "null"):
            continue
        try:
            gozlemler.append(Gozlem(satir.get("Tarih", ""), float(ham)))
        except (ValueError, TypeError):
            continue

    return Seri(kod, ad, birim, "TCMB EVDS", gozlemler)


# ---------------------------------------------------------------------------
# Gorunum
# ---------------------------------------------------------------------------

def kuresel_gorunum(kodlar: tuple[str, ...] = ("DFF", "DGS10", "DGS2", "DCOILBRENTEU")) -> str:
    """Modele verilecek makro anlik goruntu.

    Rakamlari kod hesaplar; modelin isi bunlarin BIST sirketlerinin
    bilancolarina ne yapacagini acikamak.
    """
    satirlar = ["KURESEL GOSTERGELER", "-" * 62]
    for kod in kodlar:
        try:
            s = fred(kod)
        except httpx.HTTPError as e:
            satirlar.append(f"{kod}: cekilemedi ({type(e).__name__})")
            continue
        satirlar.append("  " + s.bicimle())

        # 30 gozlem oncesine gore degisim -- yon tayini icin
        d30 = s.degisim(30)
        if d30 is not None:
            satirlar.append(f"      30 gozlem oncesine gore: {d30:+.2f} {s.birim}")
    return "\n".join(satirlar)


if __name__ == "__main__":
    print(kuresel_gorunum())
    print()
    try:
        print("  " + evds("TP.FG.J0").bicimle())
    except EvdsAnahtariYok as e:
        print(f"TURKIYE VERISI\n{'-' * 62}\n{e}")
