"""turkce_yazim: unlu uyumu ve ozel ad kesmesi.

Iki yon de sinaniyor: yanlisi duzeltiyor mu, DOGRUYA dokunmuyor mu.
Ikincisi daha onemli -- dogru metni bozan bir duzeltici, hic
olmamasindan kotu.

Calistirma:  python haber_botu/ai/test_turkce_yazim.py
"""

from __future__ import annotations

import pathlib
import sys

_BURA = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(_BURA))

import turkce_yazim as t  # noqa: E402

_kaldi = 0


def es(girdi: str, beklenen: str, aciklama: str) -> None:
    global _kaldi
    bulunan = t.duzelt(girdi)[0]
    ok = bulunan == beklenen
    print(("  gecti  " if ok else "  KALDI  ") + aciklama
          + ("" if ok else f"\n         {bulunan!r} != {beklenen!r}"))
    if not ok:
        _kaldi += 1


# Yayinda olculen iki hata (2026-12-20).
es("reeskont faizının sadece", "reeskont faizinin sadece", "faizının")
es("İrağın petrol ihracatı", "Irak'ın petrol ihracatı", "İrağın")
es("Irağın kuzeyinde", "Irak'ın kuzeyinde", "Irağın")
es("İrak hükümeti", "Irak hükümeti", "İrak tek başına")
es("İranla görüşmeler", "İran'la görüşmeler", "İranla")
es("Çinin ihracatı", "Çin'in ihracatı", "Çinin")
es("Rusyanın gazı", "Rusya'nın gazı", "Rusyanın")
es("Türkiyede enflasyon", "Türkiye'de enflasyon", "Türkiyede")
es("ekonominın", "ekonominin", "ekonominın")

# DOGRUYA DOKUNMA.
for dogru in (
    "Irak'ın petrol ihracatı", "Çinli üreticiler", "Iraklı yetkililer",
    "saatin ilerlemesi", "kontrolünü kaybetti", "petrolün fiyatı",
    "faizinin artması", "piyasaların düşüşü", "altında kaldı",
    "sayimlar", "altinda", "fiyatlarinda",   # ASCII'ye cevrilmis metin
    "traderların pozisyonu", "hackerların saldırısı",
    "tokenların arzı", "Rusya'nın", "ABD'nin", "Fed'in",
    "geliyor", "bugünkü", "yükselirken",
):
    es(dogru, dogru, f"dokunulmuyor: {dogru}")

iddia_metni = "faizının ve İrağın"
iddia = t.denetle(iddia_metni)
print(("  gecti  " if len(iddia) == 2 else "  KALDI  ") + "denetle iki bulgu")
_kaldi += len(iddia) != 2

# Akis: uretim ve insa duzelticiyi cagiriyor.
yorumcu = (_BURA / "yorumcu.py").read_text(encoding="utf-8")
insa = (_BURA.parent.parent / "site" / "insa.py").read_text(encoding="utf-8")
for ad, kaynak, desen in (("yorumcu", yorumcu, "turkce_yazim.duzelt("),
                          ("insa", insa, "_ty.duzelt(")):
    ok = desen in kaynak
    print(("  gecti  " if ok else "  KALDI  ") + f"{ad} duzelticiyi cagiriyor")
    _kaldi += not ok

print(f"\n{'TAMAM' if not _kaldi else f'{_kaldi} KALDI'}")
sys.exit(1 if _kaldi else 0)
