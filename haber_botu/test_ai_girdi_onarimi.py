"""AI yorum hatti, veri basligini sayfayla AYNI onarimdan geciriyor mu?

OLCULEN KUSUR (2026-12-19, art arda iki kosu)
--------------------------------------------
Arsiv kaydi "Acıklanan deger 181,00." diyordu; sayfa ayni kaydi yayin
aninda "181 bin" diye onariyordu. AI hatti ham kaydi okudugu icin model
"181,00" yazdi, kapi sayfada bulamadi, yorum silindi, site yeniden
uretildi -- ve sonraki kosuda ayni girdi ayni yorumu yeniden uretti.

Bu sinama uc seyi tutar:
  1. `kaydi_onar` depodaki GERCEK ornegi onariyor,
  2. `insa.tazele` ve `uret_ai_yorum` AYNI islevi cagiriyor (ikinci bir
     elle kopya ayrisirsa bu kusur geri gelir),
  3. tazele sonrasi adres ESKI basliktan kalmaya devam ediyor.
"""

from __future__ import annotations

import ast
import pathlib
import sys

KOK = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(KOK / "analiz"), str(KOK), str(KOK / "kaynak"),
                str(KOK.parent / "site")]

import veri_basligi as V  # noqa: E402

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


def kayit():
    # Depodaki kaydin birebir kopyasi (haber.sayfa_veri, 2026-12-19).
    return {
        "baslik": 'İlk işsizlik talepleri<g id="1"/>: 181,00',
        "baslik_kaynak": ("US Initial Jobless Claims Actual 181k "
                          "(Forecast 195k, Previous 193k, Revised 195K)"),
        "ozet": "Açıklanan değer 181,00.",
        "adres": "https://www.financialjuice.com/News/9898812/x.aspx",
    }


print("1. kaydi_onar")
h = kayit()
es("degisti dondu", V.kaydi_onar(h), True)
es("baslikta eski bicim yok", "181,00" in h["baslik"], False)
es("baslikta yeni bicim", "181 bin" in h["baslik"], True)
es("ceviri artigi yok", "<g" in h["baslik"], False)
es("ozette eski bicim yok", "181,00" in h["ozet"], False)
es("ozette yeni bicim", "181 bin" in h["ozet"], True)
es("onar ile ayni sonuc",
   (h["baslik"], h["ozet"]),
   V.onar(kayit()["baslik"], kayit()["baslik_kaynak"]))
h2 = dict(h)
es("ikinci kez: sonuc degismiyor",
   (V.kaydi_onar(h2), h2["baslik"], h2["ozet"]),
   (True, h["baslik"], h["ozet"]))

h = {"baslik": "Fed faizi sabit tuttu", "baslik_kaynak": "Fed holds",
     "ozet": "Fed toplantisi."}
es("veri basligi degil: dokunulmuyor",
   (V.kaydi_onar(h), h["baslik"], h["ozet"]),
   (False, "Fed faizi sabit tuttu", "Fed toplantisi."))
h = kayit()
h["ozet"] = "Muhabirin kendi ozeti 181,00."
V.kaydi_onar(h)
es("kendi ozeti olan habere ozet yazilmiyor", h["ozet"],
   "Muhabirin kendi ozeti 181,00.")
h = kayit()
del h["baslik_kaynak"]
es("kaynak baslik yoksa onarim yok", V.kaydi_onar(h), False)


print("2. iki tuketici ayni islevi cagiriyor")


def cagrilar(yol: pathlib.Path) -> set[str]:
    agac = ast.parse(yol.read_text(encoding="utf-8"))
    c = set()
    for d in ast.walk(agac):
        if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute):
            if isinstance(d.func.value, ast.Name):
                c.add(f"{d.func.value.id}.{d.func.attr}")
    return c


ai = cagrilar(KOK / "uret_ai_yorum.py")
es("uret_ai_yorum kaydi_onar cagiriyor",
   "veri_basligi.kaydi_onar" in ai, True)

insa_c = cagrilar(KOK.parent / "site" / "insa.py")
es("insa kaydi_onar cagiriyor", "_vb.kaydi_onar" in insa_c, True)
es("insa onar'i dogrudan CAGIRMIYOR (elle kopya yok)",
   "_vb.onar" in insa_c, False)

# Onarim, model girdisi kurulmadan ONCE yapilmali: `dosya.kur` ve
# `secilenler` cagrisindan once.
kaynak = (KOK / "uret_ai_yorum.py").read_text(encoding="utf-8")
i_onar = kaynak.find("veri_basligi.kaydi_onar(")
i_kur = kaynak.find("dosyalar[h[\"adres\"]] = dosya.kur(")
i_sec = kaynak.find("aday = secilenler(")
es("onarim dosya.kur'dan once", 0 < i_onar < i_kur, True)
es("onarim aday seciminden once", 0 < i_onar < i_sec, True)


print("3. tazele: sayfa ayni metni basiyor, adres eski basliktan")
try:
    import insa  # noqa: E402
except Exception as e:  # pragma: no cover
    es(f"insa ice aktarilamadi: {e}", True, False)
else:
    h = kayit()
    h.update({"konu": "İstihdam ve ücret", "tarih": "2026-12-17",
              "kurum": "FinancialJuice", "dil": "en"})
    beklenen = kayit()
    V.kaydi_onar(beklenen)
    try:
        insa.tazele(h, None)
    except Exception as e:
        es(f"tazele calismadi: {type(e).__name__}: {e}", True, False)
    else:
        es("tazele basligi = AI girdisi basligi",
           h["baslik"], insa._bicim.manset_kisalt(beklenen["baslik"])
           if insa._bicim else beklenen["baslik"])
        es("tazele ozeti = AI girdisi ozeti", h["ozet"], beklenen["ozet"])
        eski = kayit()["baslik"]
        es("adres eski basliktan",
           h.get("baslik_adres"),
           insa._bicim.manset_kisalt(eski) if insa._bicim else eski)

print(f"\ngecti={gecti} KALDI={kaldi}")
sys.exit(1 if kaldi else 0)
