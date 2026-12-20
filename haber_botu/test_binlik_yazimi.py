"""Binlik ayraci sitenin her yerinde NOKTA mi; kapi gruplu sayiyi okuyor mu?

OLCULEN KUSUR (2026-12-20, 3.476 sayfa)
--------------------------------------
Uc ayri yazim yan yana basiliyordu:

    193 000 kişi   gosterge paneli / takvim / grafik  (bosluk, 60 sayi)
    45796,20 $     acilis cumlesi / bulgular          (ayracsiz)
    1.459 mn $     cari islemler                      (nokta)

Zarari yalnizca gorunum degildi. Model "45 796,20 $" yazdi, kapi bunu
"45" ve "796,20" diye bolup sayfada bulamadi, yorum silindi ve sonraki
kosu ayni yorumu yeniden yazdi.

Bu sinama dort halkayi birden tutar:
  1. tek bicimleyici (`bicim.binlikli`) dogru yaziyor,
  2. gorunum bicimleyicilerinin HEPSI onu kullaniyor,
  3. kayitli AI metni bosluklu binligi noktaliya ceviriyor,
  4. kapinin deseni gruplu sayiyi butun okuyor.
"""

from __future__ import annotations

import ast
import pathlib
import re
import sys

KOK = pathlib.Path(__file__).resolve().parent
SITE = KOK.parent / "site"
sys.path[:0] = [str(KOK / "analiz"), str(KOK / "ai"), str(KOK),
                str(KOK / "kaynak"), str(SITE)]

gecti = kaldi = 0


def es(ad, gercek, beklenen):
    global gecti, kaldi
    if gercek == beklenen:
        gecti += 1
        print(f"  gecti  {ad}")
    else:
        kaldi += 1
        print(f"  KALDI  {ad}\n         gercek  : {gercek!r}\n"
              f"         beklenen: {beklenen!r}")


print("1. bicim.binlikli")
import bicim  # noqa: E402

for d, b, beklenen in ((193000, 0, "193.000"), (75817.7, 2, "75.817,70"),
                       (-1216.6, 1, "-1.216,6"), (999, 0, "999"),
                       (1000, 0, "1.000"), (0.25, 2, "0,25"),
                       (1234567.891, 2, "1.234.567,89")):
    es(f"binlikli({d}, {b})", bicim.binlikli(d, b), beklenen)


print("2. gorunum bicimleyicileri")
import insa  # noqa: E402
import grafik  # noqa: E402
import takvim_gerceklesen as tg  # noqa: E402
import dosya  # noqa: E402

es("insa.olcum_bicimi sayim", insa.olcum_bicimi(193000, "kişi"),
   "193.000 kişi")
es("insa.olcum_bicimi para", insa.olcum_bicimi(45796.2, "$"),
   "45.796,20 $")
es("insa._olcum_bicimi sayim", insa._olcum_bicimi(1309, "bin adet"),
   "1.309")
es("grafik._tr_sayi", grafik._tr_sayi(4286.4), "4.286")
es("takvim_gerceklesen._tr", tg._tr(181000.0), "181.000")
es("takvim_gerceklesen geri okuma", tg.metin_sayisi(tg._tr(181000.0)),
   181000.0)
es("takvim_gerceklesen geri okuma ondalik",
   tg.metin_sayisi(tg._tr(7543.59, 2)), 7543.59)
es("dosya._vir", dosya._vir(45796.2, 2), "45.796,20")
es("dosya._vir kucuk", dosya._vir(3.627, 2), "3,63")

# BOSLUKLU GRUPLAMA KAYNAKTA KALMAMALI.
#
# Bu kusur ALTI ayri bicimleyicide ayni satirla yaziliydi; birini
# duzeltmek digerlerini birakiyordu. Kaynak taramasi yeni bir kopyayi da
# yakalar. Desen: `.replace(",", " ")` -- Python'un binlik virgulunu
# bosluga cevirmek.
_KOPYA = re.compile(r"""\.replace\(\s*(['"]),\1\s*,\s*(['"])[ \u00a0\u202f]\2\s*\)""")
kopyalar = []
for kok in (KOK, SITE):
    for p in kok.rglob("*.py"):
        if p.name.startswith("test_") or "cikti" in p.parts:
            continue
        for i, satir in enumerate(p.read_text(encoding="utf-8",
                                              errors="replace")
                                  .splitlines(), 1):
            if _KOPYA.search(satir):
                kopyalar.append(f"{p.relative_to(KOK.parent)}:{i}")
es("kaynakta bosluklu binlik yazan satir yok", kopyalar, [])

# SABLONDA ELLE SAYI BICIMI YOK. `"%.1f"|format(d)|replace(".", ",")`
# binlik ayracini atliyordu (seyir cizelgesi "4578,0"). Sablon sayiyi
# `binlik` ya da `olcum` suzgeciyle basmali.
_SABLON_KOPYA = re.compile(r'"%[.0-9]*f"\s*\|\s*format')
sablon_kopya = [f"{p.name}:{i}"
                for p in (SITE / "sablonlar").rglob("*.html")
                for i, s in enumerate(p.read_text(encoding="utf-8")
                                      .splitlines(), 1)
                if _SABLON_KOPYA.search(s)]
es("sablonda elle sayi bicimi yok", sablon_kopya, [])
es("binlik suzgeci kayitli",
   'ortam.filters["binlik"] = _binlikli'
   in (SITE / "insa.py").read_text(encoding="utf-8"), True)


print("3. kayitli AI metni")
import yorumcu  # noqa: E402

g = "Bitcoin 45796,20 $; kazanc 107,500; 27156 BTC"
es("bosluklu -> noktali",
   yorumcu.binligi_noktala("Bitcoin 45 796,20 $ seviyesinde", g),
   "Bitcoin 45.796,20 $ seviyesinde")
es("dar bosluk", yorumcu.binligi_noktala("27\u202f156 BTC", g), "27.156 BTC")
es("girdide yoksa dokunulmuyor (iki ayri sayi olabilir)",
   yorumcu.binligi_noktala("75 100 iki sayi", g), "75 100 iki sayi")
es("noktali metin denetimden geciyor",
   yorumcu.sayi_denetimi("Bitcoin 45.796,20 $", g), [])

# `yorumla` denetimden SONRA noktaliyor ve depoya giden `metin` o.
agac = ast.parse((KOK / "ai" / "yorumcu.py").read_text(encoding="utf-8"))
yorumla = next(d for d in ast.walk(agac)
               if isinstance(d, ast.FunctionDef) and d.name == "yorumla")
satir_denetim = satir_nokta = None
for d in ast.walk(yorumla):
    if isinstance(d, ast.Call) and isinstance(d.func, ast.Name):
        if d.func.id == "sayi_denetimi":
            satir_denetim = d.lineno
        if d.func.id == "binligi_noktala":
            satir_nokta = d.lineno
es("yorumla binligi_noktala cagiriyor", satir_nokta is not None, True)
es("noktalama sayi denetiminden SONRA",
   bool(satir_denetim and satir_nokta and satir_nokta > satir_denetim), True)
atanan = [d for d in ast.walk(yorumla) if isinstance(d, ast.Assign)
          and isinstance(d.value, ast.Call)
          and isinstance(d.value.func, ast.Name)
          and d.value.func.id == "binligi_noktala"]
es("sonuc `metin`e ataniyor",
   [t.id for a in atanan for t in a.targets if isinstance(t, ast.Name)],
   ["metin"])


print("4. kapinin deseni")
import yorum_denetimi as yd  # noqa: E402

es("gruplu sayi butun", yd.SAYI.findall("75.817,70"), ["75.817,70"])
es("ayni sayi iki yazim, ayni anahtar",
   {yd._sayi_anahtari(x) for x in yd.SAYI.findall("45.796,20 ve 45796,20")},
   {"45796.20"})
es("ingilizce gruplu", [yd._sayi_anahtari(x)
                        for x in yd.SAYI.findall("15,000 feet")], ["15000"])
es("basit ondalik", yd.SAYI.findall("%1,25 ve 0,21"), ["1,25", "0,21"])
es("cok gruplu", [yd._sayi_anahtari(x)
                  for x in yd.SAYI.findall("1.234.567")], ["1234567"])

print(f"\ngecti={gecti} KALDI={kaldi}")
sys.exit(1 if kaldi else 0)
