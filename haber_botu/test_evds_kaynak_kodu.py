# -*- coding: utf-8 -*-
"""KAYNAKTA YENIDEN KODLANAN SERI, IC KODUYLA DONMELI.

BU DOSYA NEDEN VAR
------------------
Olculdu (2026-12-19): TUIK serileri EVDS'te yeni kodlara tasindi ve
eski kodlar HATAYA dustu ("400 An error occurred."). `evds.cek` bunu
None'a ceviriyor, hat yesil kaliyordu:

    Issizlik  TP.YISGUCU2.G8 -> TP.TOPLAM.TIG08     Ekim verisi gelmedi
    Yi-UFE    TP.TUFE1YI.T1  -> TP.YURTICIUFE.BE36  Aralik verisi gelmeyecekti

Cozum `evds.KAYNAK_KODU`: istek yeni koda gidiyor, seri ESKI ic kodla
donuyor (takvim, beklenti, grafik ve depodaki gecmis o kodu kimlik
olarak kullaniyor).

Bu sinama AG KULLANMIYOR: `httpx.get` sahtesiyle istenen adres ve
alan adi denetleniyor. Iki kusur sinifi yakalaniyor:

  1. istek hala eski koda gidiyor            -> veri hic gelmez
  2. alan adi eski koddan turetiliyor        -> yanit gelir ama
     `TP_TOPLAM_TIG08` yerine `TP_YISGUCU2_G8` aranir; geri dusus
     "ilk sayisal alan" UNIXTIME'i atlasa da bu sansa birakilmamali
  3. donen seri yeni kodla etiketleniyor     -> depoya YENI bir kod
     olarak yazilir, gecmis ikiye bolunur, sayfalar eski koda bakar
"""

from __future__ import annotations

import pathlib
import sys

_BURASI = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(_BURASI / "kaynak"), str(_BURASI)]

import evds  # noqa: E402

_gecti = 0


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
    def __init__(self, govde):
        self._g = govde
        self.status_code = 200

    def raise_for_status(self):
        pass

    def json(self):
        return self._g


istenen: list[str] = []


def _sahte_get(yol, **_):
    """EVDS gibi davranir: YALNIZCA yeni kodlari tanir, alan adini
    yeni koddan turetir. Eski koda gelen istek bos doner (gercekte 400)."""
    istenen.append(yol)
    for yeni in evds.KAYNAK_KODU.values():
        if f"series={yeni}&" in yol:
            alan = yeni.replace(".", "_")
            # UNIXTIME ONDE: alan adi yanlis turetilirse geri dusus
            # tarih disindaki ilk alani secer -- burada bilerek sayisal
            # olmayan bir alan koyuyoruz ki sans eseri gecmesin.
            return _Yanit({"items": [
                {"Tarih": "2026-9", "ACIKLAMA": "x", alan: "8.5"},
                {"Tarih": "2026-10", "ACIKLAMA": "x", alan: "8.1"},
            ]})
    return _Yanit({"items": []})


def kos() -> None:
    print("\nEVDS -- yeniden kodlanan seriler\n")
    esit(evds.KAYNAK_KODU.get("TP.YISGUCU2.G8"), "TP.TOPLAM.TIG08",
         "issizlik yeni koda yonlendiriliyor")
    esit(evds.KAYNAK_KODU.get("TP.TUFE1YI.T1"), "TP.YURTICIUFE.BE36",
         "Yi-UFE yeni koda yonlendiriliyor")
    # Yonlendirilen her ic kod gercekten SERILER'de olmali; yoksa
    # yonlendirme olu satirdir ve asil seri hala eski koddan cekilir.
    ic = {s[0] for s in evds.SERILER}
    esit(sorted(set(evds.KAYNAK_KODU) - ic), [],
         "yonlendirilen her kod SERILER'de tanimli")

    asil = evds.httpx.get
    evds.httpx.get = _sahte_get
    try:
        for ic_kod, yeni in evds.KAYNAK_KODU.items():
            istenen.clear()
            s = evds.cek(ic_kod, "ad", "%", api_anahtari="sahte")
            esit(len(istenen), 1, f"{ic_kod}: tek istek")
            esit(f"series={yeni}&" in istenen[0], True,
                 f"{ic_kod}: istek YENI koda ({yeni}) gidiyor")
            esit(f"series={ic_kod}&" in istenen[0], False,
                 f"{ic_kod}: istek eski koda gitmiyor")
            esit(s is not None, True, f"{ic_kod}: seri dondu")
            esit(s.kod, ic_kod,
                 f"{ic_kod}: seri IC kodla etiketli (gecmis bolunmuyor)")
            esit([g.deger for g in s.gozlemler], [8.5, 8.1],
                 f"{ic_kod}: degerler yeni koddan turetilen alandan okundu")
        # Yonlendirilmeyen seri dokunulmadan gidiyor.
        istenen.clear()
        evds.cek("TP.HARICCARIACIK.K1", api_anahtari="sahte")
        esit("series=TP.HARICCARIACIK.K1&" in istenen[0], True,
             "yonlendirilmeyen seri kendi koduyla isteniyor")
    finally:
        evds.httpx.get = asil

    print(f"\nTUM TESTLER GECTI ({_gecti})")


if __name__ == "__main__":
    kos()
