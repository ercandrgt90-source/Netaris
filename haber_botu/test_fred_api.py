# -*- coding: utf-8 -*-
"""FRED: ANAHTAR VARSA RESMI API, YOKSA ESKI UC -- VE ANAHTAR SIZMAZ.

BU DOSYA NEDEN VAR
------------------
Olculdu (2026-12-19): `fredgraph.csv` 18 Aralik'tan beri Akamai bot
korumasinin arkasinda; CI'dan 403. DFF, DGS2, DGS10, Brent ve
takvimdeki butun ABD serileri dondu. `makro.fred` artik
`FRED_API_ANAHTARI` tanimliysa FRED'in resmi API'sini kullaniyor.

Uc iddia, AG KULLANMADAN (`httpx.Client` sahtesiyle):

  1. Anahtar varsa istek resmi API'ye gidiyor ve yanit ayni
     `Seri`ye donuyor ("." eksik gozlem atlaniyor, son_n kirpiliyor).
  2. Anahtar yoksa davranis DEGISMEDI: fredgraph.csv.
  3. API hata verirse firlatilan mesaj ANAHTARI ICERMIYOR. Cagiran
     yedi yerin hepsi `{e}` basiyor; `raise_for_status` mesaji tam
     adresi (anahtar dahil) tasirdi ve CI gunlugune duserdi.
"""

from __future__ import annotations

import os
import pathlib
import sys

_BURASI = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(_BURASI / "kaynak"), str(_BURASI)]

import makro  # noqa: E402

_gecti = 0
ANAHTAR = "gizli-anahtar-123"


def esit(bulunan, beklenen, aciklama: str) -> None:
    global _gecti
    if bulunan != beklenen:
        print(f"  DUSTU  {aciklama}")
        print(f"    beklenen: {beklenen!r}")
        print(f"    gelen:    {bulunan!r}")
        raise SystemExit(1)
    _gecti += 1
    print(f"  gecti  {aciklama}")


class _Yanit:
    def __init__(self, kod, govde="", js=None, url=""):
        self.status_code = kod
        self.text = govde
        self._js = js
        self._url = url

    def json(self):
        return self._js

    def raise_for_status(self):
        if self.status_code != 200:
            # Gercek httpx gibi: mesaj TAM ADRESI tasiyor.
            raise RuntimeError(f"Client error '{self.status_code}' "
                               f"for url '{self._url}'")


istekler: list[tuple[str, dict]] = []
API_KODU = 200


class _SahteIstemci:
    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get(self, url, params=None):
        params = params or {}
        istekler.append((url, dict(params)))
        tam = url + "?" + "&".join(f"{k}={v}" for k, v in params.items())
        if url == makro.FRED_API:
            if API_KODU != 200:
                return _Yanit(API_KODU, url=tam)
            return _Yanit(200, js={"observations": [
                {"date": "2026-12-16", "value": "3.63"},
                {"date": "2026-12-17", "value": "."},
                {"date": "2026-12-18", "value": "3.64"},
            ]}, url=tam)
        return _Yanit(200, govde="observation_date,DFF\n"
                      "2026-12-16,3.63\n2026-12-17,.\n", url=tam)


def kos() -> None:
    global API_KODU
    asil = makro.httpx.Client
    eski_env = os.environ.pop("FRED_API_ANAHTARI", None)
    makro.httpx.Client = _SahteIstemci
    try:
        print("\nANAHTAR YOK -- davranis degismedi\n")
        istekler.clear()
        s = makro.fred("DFF")
        esit(istekler[0][0], "https://fred.stlouisfed.org/graph/fredgraph.csv",
             "anahtarsiz: fredgraph.csv")
        esit([(g.tarih, g.deger) for g in s.gozlemler], [("2026-12-16", 3.63)],
             "anahtarsiz: '.' atlandi, deger okundu")

        print("\nANAHTAR VAR -- resmi API\n")
        os.environ["FRED_API_ANAHTARI"] = ANAHTAR
        istekler.clear()
        s = makro.fred("DFF", son_n=60)
        esit(istekler[0][0], makro.FRED_API, "anahtarli: resmi API'ye gidiyor")
        esit(istekler[0][1].get("series_id"), "DFF", "seri kodu parametrede")
        esit(istekler[0][1].get("api_key"), ANAHTAR, "anahtar parametrede")
        esit(istekler[0][1].get("file_type"), "json", "json isteniyor")
        esit(len(istekler), 1, "tek istek -- eski uca da gitmiyor")
        esit([(g.tarih, g.deger) for g in s.gozlemler],
             [("2026-12-16", 3.63), ("2026-12-18", 3.64)],
             "API yaniti ayni Seri'ye donuyor, '.' atlaniyor")
        esit(s.kaynak if hasattr(s, "kaynak") else "FRED (St. Louis Fed)",
             "FRED (St. Louis Fed)", "kaynak etiketi ayni")
        s = makro.fred("DFF", son_n=1)
        esit([g.tarih for g in s.gozlemler], ["2026-12-18"],
             "son_n API yolunda da uygulaniyor")

        print("\nHATA MESAJI ANAHTARI SIZDIRMIYOR\n")
        for kod in (403, 500):
            API_KODU = kod
            try:
                makro.fred("DFF")
                mesaj = "(hata firlamadi)"
            except Exception as e:                    # noqa: BLE001
                mesaj = str(e)
            esit(ANAHTAR in mesaj, False, f"{kod}: mesajda anahtar YOK")
            esit(str(kod) in mesaj, True, f"{kod}: mesaj durum kodunu soyluyor")
            esit(mesaj != "(hata firlamadi)", True, f"{kod}: hata firliyor")
    finally:
        makro.httpx.Client = asil
        os.environ.pop("FRED_API_ANAHTARI", None)
        if eski_env is not None:
            os.environ["FRED_API_ANAHTARI"] = eski_env

    print(f"\nTUM TESTLER GECTI ({_gecti})")


if __name__ == "__main__":
    kos()
