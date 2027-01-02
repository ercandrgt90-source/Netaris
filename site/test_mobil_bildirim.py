# -*- coding: utf-8 -*-
"""UYGULAMA BILDIRIMLERI: SUNULAN HER SECENEK GERCEKTEN CALISMALI.

BU DOSYA NEDEN VAR
------------------
Bildirim uc parcadan olusuyor ve uc ayri dilde yaziliyor:

* `site/worker.js`            -- `BILDIRIM_TURLERI`, cihaz kaydi
* `haber_botu/bildirim_gonder.py` -- olay ureten ve gonderen hat
* `mobil/src/bildirim.ts`     -- izin, jeton, tercih, dokunma

Aralarindaki her bag SESSIZCE kopabilir ve hicbiri hata vermez:

1. Uygulama bir tur sunar, worker onu tanimaz: worker tanimadigi
   anahtari yazmiyor, okurun sectigi tercih kaybolur.
2. Uygulama bir tur sunar, hat o turu hic uretmez: okur anahtari
   acar ve HICBIR SEY gelmez. Worker dort tur taniyor, hat bugun
   ikisini uretiyor -- ilk tasarimda dordu de sunulacakti.
3. Hat bir yol gonderir, uygulama onu bir ekrana ceviremez: okur
   bildirime dokunur ve hicbir sey olmaz.
4. Acilista kayit tazelenirken izin penceresi acilir: okur uygulamayi
   her acista izin sorusuyla karsilasir.
5. "Kapat" sunucudaki kaydi silmez: okur "istemiyorum" demistir ama
   jetonu bizde durur.
"""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

KOK = pathlib.Path(__file__).resolve().parent.parent
WORKER = (KOK / "site" / "worker.js").read_text(encoding="utf-8")
HAT = (KOK / "haber_botu" / "bildirim_gonder.py").read_text(encoding="utf-8")
MOBIL = KOK / "mobil"
API = (MOBIL / "src" / "api.ts").read_text(encoding="utf-8")
BILDIRIM = (MOBIL / "src" / "bildirim.ts").read_text(encoding="utf-8")
PROFIL = (MOBIL / "app" / "(sekmeler)" / "profil.tsx").read_text(
    encoding="utf-8")
YERLESIM = (MOBIL / "app" / "_layout.tsx").read_text(encoding="utf-8")
UYGULAMA = json.loads((MOBIL / "app.json").read_text(encoding="utf-8"))

gecen = 0
dusen: list[str] = []


def esit(gercek, beklenen, aciklama: str) -> None:
    global gecen
    if gercek == beklenen:
        gecen += 1
        print(f"  gecti  {aciklama}")
    else:
        dusen.append(aciklama)
        print(f"  DUSTU  {aciklama}\n         beklenen: {beklenen!r}\n"
              f"         gercek:   {gercek!r}")


def _liste(desen: str, metin: str) -> list[str]:
    m = re.search(desen, metin, re.S)
    return re.findall(r'"([a-z]+)"', m.group(1)) if m else []


def _islev(ad: str, metin: str) -> str:
    """`export function ad(...)` govdesini kapanan `}`e kadar alir."""
    m = re.search(rf"export (?:async )?function {ad}\(", metin)
    if not m:
        return ""
    bas = m.start()
    i = metin.index("{", metin.index(")", bas))
    derinlik = 0
    for j in range(i, len(metin)):
        if metin[j] == "{":
            derinlik += 1
        elif metin[j] == "}":
            derinlik -= 1
            if derinlik == 0:
                return metin[bas:j + 1]
    return ""


print("1. Tur listeleri")
worker_turleri = _liste(r"const BILDIRIM_TURLERI = \[(.*?)\]", WORKER)
api_turleri = _liste(r"export const BILDIRIM_TURLERI = \[(.*?)\]", API)
esit(len(worker_turleri) > 0, True, "worker tur listesi okundu")
esit(api_turleri, worker_turleri, "uygulama ile worker ayni turleri taniyor")

sunulan = re.findall(r'tur: "([a-z]+)"', BILDIRIM.split("export const SUNULAN")[1]
                     .split("];")[0]) if "export const SUNULAN" in BILDIRIM else []
uretilen = sorted(set(re.findall(r'"tur": "([a-z]+)"', HAT)))
esit(len(sunulan) > 0, True, "uygulama en az bir tur sunuyor")
esit(sorted(set(sunulan) - set(uretilen)), [],
     "sunulan HER turun gonderim hattinda bir ureticisi var")
esit(sorted(set(sunulan) - set(worker_turleri)), [],
     "sunulan her turu worker yaziyor")

print("\n2. Bildirim yolu -> uygulama ekrani")
rota = _islev("rota", BILDIRIM)
esit(bool(rota), True, "rota islevi bulundu")
# Tipleri at, islevi node'da kostur. Ayni kaynagi calistiriyoruz --
# beklentiyi koddan okumak yerine GIRDI-CIKTI olarak sinamak icin.
js = re.sub(r"export function rota\(yol: unknown\): string \| null",
            "function rota(yol)", rota)
ornek_yollar = sorted(set(re.findall(r'"yol": f?"([^"]+)"', HAT))
                      | set(re.findall(r'yol = f"([^"]+)"', HAT)))
esit(len(ornek_yollar) >= 2, True,
     f"hattin urettigi yol kaliplari okundu ({len(ornek_yollar)})")
# f-dizgedeki yer tutucuya gercekci bir slug konuyor.
somut = [re.sub(r"\{[^}]+\}", "thyao-2026-q3-bilanco-analizi", y)
         for y in ornek_yollar]
vakalar = somut + [
    "/analiz/thyao-2026-q3/", "/takvim/", "/varlik/boe_faiz/",
    "/bilanco/THYAO/", "https://kotu.example/", "/../etc", "", None,
    "/analiz/", "/gizli-sayfa/",
]
betik = js + "\nconsole.log(JSON.stringify(" + json.dumps(vakalar) + \
    ".map(rota)));"
try:
    c = subprocess.run(["node", "-e", betik], capture_output=True,
                       text=True, timeout=60)
    sonuc = json.loads(c.stdout.strip())
except (OSError, ValueError, subprocess.SubprocessError) as h:
    sonuc = None
    print("  node kosmadi:", h, c.stderr[:300] if "c" in dir() else "")
esit(sonuc is not None, True, "rota islevi calisti")
if sonuc is not None:
    harita = dict(zip(map(str, vakalar), sonuc))
    for y in somut:
        r = harita[y]
        var = r is not None and (
            (MOBIL / "app" / (r.strip("/") + ".tsx")).is_file()
            or (MOBIL / "app" / (r.strip("/").split("/")[0])).is_dir())
        esit(var, True, f"hattin yolu {y} gercek bir ekrana acilıyor ({r})")
    esit(harita["/analiz/thyao-2026-q3/"], "/analiz/thyao-2026-q3",
         "analiz yolu detay ekranina")
    esit(harita["/takvim/"], "/takvim", "takvim yolu takvim ekranina")
    esit(harita["/varlik/boe_faiz/"], "/varlik/boe_faiz",
         "alt cizgili varlik kodu kabul ediliyor")
    esit(harita["/bilanco/THYAO/"], "/bilanco/thyao",
         "bilanco kodu kucuk harfe")
    for kotu in ["https://kotu.example/", "/../etc", "", "None",
                 "/analiz/", "/gizli-sayfa/"]:
        esit(harita[kotu], None, f"bilinmeyen yol acilmiyor: {kotu!r}")

print("\n3. Davranis sozleri")
tazele = _islev("tazele", BILDIRIM)
esit(bool(tazele), True, "tazele bulundu")
esit("requestPermissionsAsync" in tazele, False,
     "acilista tazeleme izin penceresi ACMIYOR")
esit("cihazKaydet" in tazele, True, "tazeleme kaydi sunucuda yeniliyor")
kapat = _islev("kapat", BILDIRIM)
esit("api.cihazSil" in kapat, True, "kapat sunucudaki kaydi siliyor")
kaydet = _islev("kaydet", BILDIRIM)
esit(bool(re.search(r"some\(\(t\) => tercihler\[t\]\)\)\s*return kapat\(\)",
                    kaydet)), True,
     "hicbir tur secili degilse kayit tutulmuyor, siliniyor")
esit(bool(re.search(r'"cihaz" && m === "DELETE"', WORKER)), True,
     "worker DELETE /api/cihaz ucunu yonlendiriyor")
esit('"DELETE"' in API.split("export const cihazSil")[1][:400], True,
     "uygulama silmeyi DELETE ile istiyor")
esit("bildirim.tazele(" in YERLESIM and "bildirim.dokunmaDinle(" in YERLESIM,
     True, "kok yerlesim tazeleme ve dokunma dinleyicisini bagliyor")

print("\n4. Yapilandirma ve durust liste")
eklentiler = UYGULAMA["expo"]["plugins"]
esit(any((e == "expo-notifications") or
         (isinstance(e, list) and e[0] == "expo-notifications")
         for e in eklentiler), True, "app.json expo-notifications eklentisi")
bekleyen = re.search(r"const BEKLEYEN[^=]*=\s*\[(.*?)\n\];", PROFIL, re.S)
esit("Bildirim" in (bekleyen.group(1) if bekleyen else ""), False,
     "ekrani olan bildirimler BEKLEYEN listesinde degil")
esit('router.push("/bildirimler")' in PROFIL, True,
     "profil bildirim ayarlarina goturuyor")
esit((MOBIL / "app" / "bildirimler.tsx").is_file(), True,
     "bildirim ekrani var")

print()
if dusen:
    print(f"DUSEN {len(dusen)} / {gecen + len(dusen)}")
    sys.exit(1)
print(f"TUM TESTLER GECTI ({gecen})")
