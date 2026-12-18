"""Kayitli veri basliklari YAYIN aninda onariliyor, ADRES degismiyor.

Olculdu (2026-12-18): depodaki 961 veri basliginin 937'si eski
kurallarla yazilmisti ("181,00", onceki deger eksik, bir baslikta
"<g id="1"/>"). Uretici duzeldi ama baslik depoda bir kez yaziliyor;
onarim `tazele` icinde. Slug basliktan uretildigi icin onarim adresi
degistirseydi yayimlanmis her veri haberinin baglantisi kirilirdi.
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import insa  # noqa: E402

hata = 0


def bak(kosul, mesaj):
    global hata
    if not kosul:
        hata += 1
        print("  HATA:", mesaj)


def _kayit():
    return {"adres": "https://www.financialjuice.com/News/1/x.aspx",
            "baslik": 'İlk işsizlik talepleri<g id="1"/>: 193,00 — '
                      'beklenti 193,50, önceki 181,00',
            "baslik_kaynak": "US Initial Jobless Claims Actual 193k "
                             "(Forecast 193.5k, Previous 181k)",
            "ozet": "Açıklanan değer 193,00.",
            "kurum": "FinancialJuice", "tarih": "2026-12-11", "dil": "en"}


if insa._vb is None:
    print("test_veri_basligi_yayin: veri_basligi yuklenemedi")
    sys.exit(1)

h = _kayit()
eski_yol = insa.haber_yolu(dict(h))
insa.tazele(h, None)
bak(h["baslik"] == "İlk işsizlik talepleri: 193 bin — beklenti 193,5 bin, "
                   "önceki 181 bin", f"baslik onarilmadi: {h['baslik']!r}")
bak("<" not in h["baslik"], "ceviri artigi etiket basliKta kaldi")
bak(h["ozet"].startswith("Açıklanan değer 193 bin."),
    f"olcum ozeti onarilmadi: {h['ozet']!r}")
bak(insa.haber_yolu(h) == eski_yol,
    f"ADRES DEGISTI: {eski_yol} -> {insa.haber_yolu(h)}")

# Iki kez tazelemek adresi kaydirmiyor (gundem + arsiv iki kez gecebilir).
insa.tazele(h, None)
bak(insa.haber_yolu(h) == eski_yol, "ikinci tazelemede adres kaydi")

# Kaynak ozeti olan (olcum ozeti olmayan) kayitta ozet ELLENMIYOR.
k = _kayit()
k["ozet"] = "Kaynagin kendi ozeti."
insa.tazele(k, None)
bak(k["ozet"] == "Kaynagin kendi ozeti.", "kaynak ozeti ezildi")

# Veri basligi olmayan kayit: baslik ve adres eskisi gibi.
d = {"adres": "a", "baslik": "Fed faizi sabit tuttu",
     "baslik_kaynak": "Fed holds rates", "ozet": "", "kurum": "Reuters",
     "tarih": "2026-12-11", "dil": "en"}
y = insa.haber_yolu(dict(d))
insa.tazele(d, None)
bak("baslik_adres" not in d and insa.haber_yolu(d) == y,
    "veri basligi olmayan kayda dokunuldu")

if hata:
    print(f"test_veri_basligi_yayin: {hata} hata")
    sys.exit(1)
print("test_veri_basligi_yayin: tamam (7)")
