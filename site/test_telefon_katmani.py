"""Telefon katmani (2026-12-20) ve yazmaya cagri karti.

Uc sey tutuluyor:

1. YAZMAYA CAGRI her haber ve analiz sonunda VAR; senaryo bolumu
   acik haberde YOK (orada kendi cagrisi var, ikisi ust uste binmesin).
2. SERIT ILK KARTI SIFIR GENISLIKTE KALMASIN: `.onem-izgara` dar ekranda
   tanimli `1fr` sutun veriyor, `.serit-yatay` ortuk sutunlara diziyor;
   ilk kart tanimli sutuna dusup 0 px aliyordu. Kural kaldirilirsa
   kirmizi.
3. Telefon jetonlari `:root`ta DEGIL: `tema_yedek_yaz.py` kok jetonlarini
   mobil uygulamaya kopyaliyor; ekran olcusu uygulamanin paletine
   sizmasin.
"""

from __future__ import annotations

import pathlib
import re
import sys

import jinja2

SITE = pathlib.Path(__file__).resolve().parent
SABLON = SITE / "sablonlar"
CSS = (SITE / "statik" / "stil.css").read_text(encoding="utf-8")
CIKTI = SITE / "cikti"

hata = 0
gecen = 0


def sina(ad, kosul, ayrinti=""):
    global hata, gecen
    if kosul:
        gecen += 1
        print(f"  gecti  {ad}")
    else:
        hata += 1
        print(f"  DUSTU  {ad} {ayrinti}")


ortam = jinja2.Environment(loader=jinja2.FileSystemLoader(str(SABLON)))
makro = ortam.get_template("_yaz_cagri.html").module

acik = str(makro.cagri(True))
kapali = str(makro.cagri(False))
sina("senaryo acikken kart basilmiyor", "yaz-cagri" not in acik)
sina("senaryo kapaliyken kart basiliyor", kapali.count('class="yaz-cagri"') == 1)
sina("kart /panel/ ve /topluluk/ bagli",
     'href="/panel/"' in kapali and 'href="/topluluk/"' in kapali)
sina("kart baslik hiyerarsisine girmiyor (h2/h3 yok)",
     not re.search(r"<h[1-6]", kapali))
sina("kart mobil beslemeden haric (data-bolum=hayir)",
     'data-bolum="hayir"' in kapali)

for ad, cagri in (("haber.html", "yc.cagri(senaryo_acik)"),
                  ("analiz.html", "yc.cagri()")):
    m = (SABLON / ad).read_text(encoding="utf-8")
    sina(f"{ad} makroyu ice aktariyor", '{% import "_yaz_cagri.html" as yc %}' in m)
    sina(f"{ad} cagriyi bir kez, Telegram'dan once basiyor",
         m.count(cagri) == 1 and m.find(cagri) < m.find("tg.davet(site)"))

sina("serit: dar ekranda tanimli sutun kaldiriliyor",
     re.search(r"@media \(max-width: 899px\)\s*\{\s*\.onem-izgara\.serit-yatay"
               r"\s*\{\s*grid-template-columns:\s*none", CSS) is not None)

tel = CSS[CSS.find("TELEFON KATMANI -- 2026-12-20"):]
blok = re.search(r"@media \(max-width: 640px\) \{(.*?)\n\}", tel, re.S)
sina("telefon katmani bulundu", blok is not None)
if blok:
    sina("telefon jetonlari body'de, :root'ta degil",
         re.search(r"\n  body \{[^}]*--p-l:", blok.group(1)) is not None
         and ":root {" not in blok.group(1))

sina("telefon katmani yapiskan basligi kirmiyor (.ust'e position yok)",
     re.search(r"header\.ust\s*\{[^}]*position", tel) is None
     and re.search(r"\n  \.ust\s*\{[^}]*position", tel) is None)
for ad in ("haber.html", "analiz.html"):
    m = (SABLON / ad).read_text(encoding="utf-8")
    sina(f"{ad} okuma cubugu bir kez", m.count('class="okuma-cubugu"') == 1)
sina("okuma cubugu desteksiz tarayicida gorunmez (scaleX(0) temel)",
     re.search(r"\.okuma-cubugu \{[^}]*transform: scaleX\(0\)", CSS) is not None)

# Cikti katmani -- yalnizca uretilmis site varsa.
if (CIKTI / "analiz").is_dir() and (CIKTI / "haber").is_dir():
    analiz = [p for p in (CIKTI / "analiz").glob("*/index.html")
              if 'class="kaynak-not"' in p.read_text(encoding="utf-8")]
    eksik = [p.parent.name for p in analiz
             if p.read_text(encoding="utf-8").count('class="yaz-cagri"') != 1]
    sina(f"cikti: {len(analiz)} analizin her birinde tek cagri",
         analiz and not eksik, eksik[:3])
    haber = [p for p in (CIKTI / "haber").glob("*/index.html")
             if 'class="kaynak-not"' in p.read_text(encoding="utf-8")]
    bozuk = []
    for p in haber:
        t = p.read_text(encoding="utf-8")
        n = t.count('class="yaz-cagri"') + t.count('<div class="senaryo-cagri">')
        if n != 1:
            bozuk.append(p.parent.name)
    sina(f"cikti: {len(haber)} haberin her birinde tam bir yazma cagrisi",
         haber and not bozuk, bozuk[:3])
    v1 = CIKTI / "v1"
    sizan = [p for p in v1.rglob("*.json")
             if "yaz-cagri" in p.read_text(encoding="utf-8")] if v1.is_dir() else []
    sina("cikti: kart mobil beslemeye sizmiyor", not sizan, sizan[:3])

print(f"\n{gecen} gecti, {hata} dustu")
sys.exit(1 if hata else 0)
