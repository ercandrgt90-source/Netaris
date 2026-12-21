"""Oranin ADI hesabiyla ayni olmali: borc_ozkaynak NET borc / ozkaynak.

Olculdu (2026-12-21): ALCTL sayfasi ve mobil uygulama ozkaynak 3,59
milyar TL iken "Borç / özkaynak -0,35x" gosteriyordu. Hesap
`uret_bilanco._oranlari`da (finansal borc - nakit) / ozkaynak; negatif
deger net nakit demek. Brut borc adiyla okura IMKANSIZ bir sayi.
"""
import ast
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent
sys.path.insert(0, str(KOK))
sys.path.insert(0, str(KOK / "analiz"))

_g = _k = 0


def dogru(a, c):
    global _g, _k
    if c:
        _g += 1
        print(f"  gecti  {a}")
    else:
        _k += 1
        print(f"  KALDI  {a}")


# Hesap gercekten net borc mu -- ad ona bagli.
_agac = ast.parse((KOK / "uret_bilanco.py").read_text(encoding="utf-8"))
_hesap = [ast.unparse(d) for d in ast.walk(_agac)
          if isinstance(d, ast.Tuple) and len(d.elts) == 2
          and isinstance(d.elts[0], ast.Constant) and d.elts[0].value == "borc_ozkaynak"]
dogru(f"borc_ozkaynak hesabi net_borc'tan ({_hesap})",
      bool(_hesap) and all("net_borc" in h for h in _hesap))

import sektor_ozet  # noqa: E402
_ad = dict(sektor_ozet.ORANLAR)["borc_ozkaynak"]
dogru(f"oran adi 'Net borç' ile basliyor ({_ad})", _ad.startswith("Net borç"))

import bilanco_tazele  # noqa: E402
for _satir in ("| Net borç / özkaynak | -0,35 | 0,04 |", "| Borç / özkaynak | -0,35 | 0,04 |"):
    _o = bilanco_tazele.sayfa_oranlari("## Sektör içindeki konum\n\n| Oran | Şirket | Medyan |\n|---|---|---|\n" + _satir + "\n")
    dogru(f"tazele iki adi da okuyor: {_satir[:24]}", abs(_o.get("borc_ozkaynak", 9) + 0.35) < 1e-9)

_eski = [f.name for f in (KOK.parent / "site/icerik/analizler").glob("*.md")
         if "\n| Borç / özkaynak |" in f.read_text(encoding="utf-8")]
dogru(f"yayindaki sayfalarda eski ad yok ({len(_eski)}: {_eski[:3]})", not _eski)

print(f"\n{_g} gecti, {_k} kaldi")
sys.exit(1 if _k else 0)
