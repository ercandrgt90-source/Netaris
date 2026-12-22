"""Ceviride KORUNAN TERIM -- kaynak terimi ceviride karsiliksiz kalmasin.

OLCULDU (2026-12-22, FinancialJuice):
  "Israeli military: interceptor fired at decoy"
      -> "İsrail ordusu: Paravan hedefe atış yapıldı"   (yayindaydi)
  "An Anthropic founder will make a Trump Accounts gift"
      -> "bir Anthropic kurucusu Trump'a bir hesap hediye edecek"
  "THAAD and patriot interceptor programs" -> "vatansever önleme"
  "US 3-Month Bill High Yield" -> "ABD 3 Aylık Fatura Yüksek Verimi"

AG'A CIKMAZ: servis yaniti `httpx.get` yerine taklit ediliyor.

    python test_korunan_terim.py
"""

from __future__ import annotations

import json
import pathlib
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone

_BU = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(_BU), str(_BU / "kaynak"), str(_BU / "analiz")]
import ceviri as C        # noqa: E402
import uret_gundem as G   # noqa: E402

KALDI: list[str] = []
GECTI = 0


def es(ad, bulunan, beklenen):
    global GECTI
    if bulunan == beklenen:
        GECTI += 1
        print(f"  gecti  {ad}")
    else:
        KALDI.append(ad)
        print(f"  KALDI  {ad}\n         beklenen: {beklenen!r}\n"
              f"         bulunan : {bulunan!r}")


# --------------------------------------------------------- onarim
for ad, kaynak, ceviri_, beklenen in (
    ("Trump Hesapları buyuk harf",
     "Treasury proposes eligible investments for Trump accounts.",
     "Hazine, Trump hesapları için uygun yatırımlar öneriyor",
     "Hazine, Trump Hesapları için uygun yatırımlar öneriyor"),
    ("Trump'ın hesapları -> Trump Hesapları",
     "Trump accounts receive first SpaceX shares",
     "Trump'ın hesaplarına ilk SpaceX hisseleri geldi",
     "Trump Hesaplarına ilk SpaceX hisseleri geldi"),
    ("engelleyici -> önleyici",
     "Kyiv tests four possible interceptors for jet-powered drones",
     "Kiev, jetle çalışan İHA'lar için 4 olası engelleyiciyi test ediyor",
     "Kiev, jetle çalışan İHA'lar için 4 olası önleyiciyi test ediyor"),
    ("vatansever -> Patriot (askeri baglam)",
     "Pentagon deals cover THAAD and patriot interceptor programs",
     "Pentagon anlaşmaları THAAD ve vatansever önleme programlarını kapsıyor",
     "Pentagon anlaşmaları THAAD ve Patriot önleme programlarını kapsıyor"),
    ("hazine bonosu + getiri",
     "US 3-Month Bill High Yield Actual 3.735%",
     "ABD 3 Aylık Fatura Yüksek Verimi: %3,73",
     "ABD 3 Aylık Bono En Yüksek Getirisi: %3,73"),
    ("bono eki korunuyor",
     "China finance ministry offers 3-month bills at 1.0787% yield",
     "Çin maliye bakanlığı %1,0787 getiri ile 3 aylık faturalar sunuyor",
     "Çin maliye bakanlığı %1,0787 getiri ile 3 aylık bonolar sunuyor"),
    ("Bund verimi -> getirisi", "German 10-Year Bund Yield",
     "Alman 10 Yıl Bund Verimi", "Alman 10 Yıl Bund Getirisi"),
):
    es(ad, C.terim_onar(kaynak, ceviri_), beklenen)
    es(ad + " (sonra temiz)", C.terim_kusuru(kaynak, beklenen), "")

# Baglam disinda DOKUNULMUYOR.
for ad, kaynak, ceviri_ in (
    ("vatansever: askeri degil", "A patriot speech by the president",
     "Başkanın vatansever konuşması"),
    ("verim: tahvil degil",
     "Iran's top official: time to yield to the seven conditions",
     "İran: yedi şarta boyun eğme zamanı"),
    ("fatura: hazine bonosu degil", "Energy bills rise in Europe",
     "Avrupa'da enerji faturaları arttı"),
):
    es(ad, C.terim_onar(kaynak, ceviri_), ceviri_)
    es(ad + " (kusur yok)", C.terim_kusuru(kaynak, ceviri_), "")

# Kurtarilamayanlar kusur.
es("decoy/interceptor kayboldu",
   C.terim_kusuru("Israeli military: interceptor fired at decoy",
                  C.terim_onar("Israeli military: interceptor fired at decoy",
                               "İsrail ordusu: Paravan hedefe atış yapıldı")),
   "önleyici")
es("Trump'a bir hesap -> kusur",
   C.terim_kusuru("An Anthropic founder will make a Trump Accounts gift",
                  "bir Anthropic kurucusu Trump'a bir hesap hediye edecek"),
   "Trump Hesapları")
es("terim cevrilmeden kaldiysa kusur degil",
   C.terim_kusuru("US 4-Week Bill Bid-to-Cover Actual 2.77",
                  "US 4-Week Bill Bid-to-Cover: 2,77"), "")


# ---------------------------------------------- Cevirmen.cevir yolu
class _Yanit:
    def __init__(self, metin):
        self.metin = metin

    def raise_for_status(self):
        pass

    def json(self):
        return {"responseData": {"translatedText": self.metin}}


_sira: list[str] = []


def _sahte_get(*_a, **_k):
    return _Yanit(_sira.pop(0))


C.httpx.get = _sahte_get
C.BEKLEME_SN = 0
with tempfile.TemporaryDirectory() as _d:
    cv = C.Cevirmen(pathlib.Path(_d) / "o.json")
    KAY = "Israeli military: interceptor fired at decoy"
    _sira[:] = ["İsrail ordusu: Paravan hedefe atış yapıldı"]
    es("kusurlu ceviri: orijinal donuyor", cv.cevir(KAY), KAY)
    es("kusurlu ceviri onbellege yazilmiyor", cv.onbellek, {})
    es("terim reddi ayri sayiliyor, basarisiz DEGIL",
       (cv.terim_reddi, cv.basarisiz), (1, 0))
    _sira[:] = ["İsrail ordusu: Füze savunma sistemi tuzak hedefe ateş etti"]
    _iyi = cv.cevir(KAY)
    es("dogru ceviri kabul", _iyi,
       "İsrail ordusu: Füze savunma sistemi tuzak hedefe ateş etti")
    # Onbellekte ESKI kusurlu kayit: atilip yeniden isteniyor.
    cv.onbellek[cv._anahtar(KAY)] = "İsrail ordusu: Paravan hedefe atış yapıldı"
    _sira[:] = ["İsrail ordusu: Önleyici füze sahte hedefe ateşlendi"]
    es("onbellekteki kusurlu kayit yeniden isteniyor", cv.cevir(KAY),
       "İsrail ordusu: Önleyici füze sahte hedefe ateşlendi")
    # Onbellekte onarilabilir kayit: ag istegi YOK, onariliyor.
    K2 = "Treasury proposes eligible investments for Trump accounts."
    cv.onbellek[cv._anahtar(K2)] = "Hazine, Trump hesapları için uygun"
    _sira[:] = []
    es("onbellekteki kayit agsiz onariliyor", cv.cevir(K2),
       "Hazine, Trump Hesapları için uygun")


# ------------------------------------------------- depo telafisi
def _depo(satirlar):
    b = sqlite3.connect(":memory:")
    b.execute("CREATE TABLE haber (adres TEXT, baslik_kaynak TEXT,"
              " baslik_tr TEXT, kurum TEXT, sayfa_veri TEXT,"
              " yayimlandi INT, ilk_gorulme TEXT)")
    b.executemany("INSERT INTO haber VALUES (?,?,?,?,?,?,?)", satirlar)
    return b


class _Cev:
    def __init__(self, sozluk):
        self.sozluk, self.basarisiz, self.istenen = sozluk, 0, []

    def cevir(self, m):
        self.istenen.append(m)
        return self.sozluk.get(m, m)


_simdi = datetime.now(timezone.utc).isoformat()
_eski = "2026-01-01T00:00:00+00:00"
_yuk = json.dumps({"baslik": "İsrail ordusu: Paravan hedefe atış yapıldı",
                   "cevrildi": True}, ensure_ascii=False)
b = _depo([
    ("a1", KAY, "İsrail ordusu: Paravan hedefe atış yapıldı", "FinancialJuice",
     _yuk, 1, _simdi),
    ("a2", K2, "Hazine, Trump hesapları için uygun yatırımlar öneriyor",
     "FinancialJuice", None, 0, _eski),
    ("a3", "An Anthropic founder will make a Trump Accounts gift",
     "bir Anthropic kurucusu Trump'a bir hesap armağan edecek",
     "FinancialJuice", None, 1, _simdi),
    ("a4", "Rates steady", "Faizler sabit", "FinancialJuice", None, 0, _eski),
    # Kurtarilamaz ama ESKI ve yayinda degil: ag istegi yok, dokunulmuyor.
    ("a5", "Old: interceptor fired at decoy", "Eski: paravan atış",
     "FinancialJuice", None, 0, _eski),
])
cev = _Cev({KAY: "İsrail ordusu: Önleyici füze sahte hedefe ateşlendi"})
say = G.terim_telafi(b, cev, {"FinancialJuice": "en"})
_t = dict(b.execute("SELECT adres, baslik_tr FROM haber"))
es("depo: onarilabilir kayit agsiz onariliyor", _t["a2"],
   "Hazine, Trump Hesapları için uygun yatırımlar öneriyor")
es("depo: yayindaki kusurlu kayit yeniden cevriliyor", _t["a1"],
   "İsrail ordusu: Önleyici füze sahte hedefe ateşlendi")
_j = json.loads(b.execute("SELECT sayfa_veri FROM haber WHERE adres='a1'")
                .fetchone()[0])
es("depo: sayfa yukundeki baslik da", _j["baslik"],
   "İsrail ordusu: Önleyici füze sahte hedefe ateşlendi")
es("depo: kurtarilamayan kaynak diline donuyor", _t["a3"],
   "An Anthropic founder will make a Trump Accounts gift")
es("depo: terimsiz kayda dokunulmuyor", _t["a4"], "Faizler sabit")
es("depo: eski ve yayinda olmayan kusurlu kayda dokunulmuyor", _t["a5"],
   "Eski: sahte hedef atış".replace("sahte hedef", "paravan"))
es("depo: sayim", say, {"onarilan": 1, "yeniden": 1, "kaynak_diline": 1})
es("depo: ag istegi yalnizca kusurlu ve yayinda/penceredekine",
   sorted(cev.istenen), sorted([KAY, "An Anthropic founder will make a "
                                     "Trump Accounts gift"]))

# PROGRAM HABERI: eski ve yayinda degil AMA `insa` onu arsiv sinirindan
# bagimsiz yeniden yayimliyor -- kapi onu da yeniden cevirmeli, yoksa
# kaynak diline doner ve sayfa Ingilizce baslikla geri gelir.
_K6 = "Bessent: An Anthropic founder will make a Trump Accounts gift"
b6 = _depo([("a6", _K6, "Bessent: Anthropic kurucusu Trump'a bir hesap armağan"
             " edecek", "FinancialJuice", None, 0, _eski)])
cev6 = _Cev({_K6: "Bessent: Bir Anthropic kurucusu Trump Hesaplarına bağış"
                  " yapacak"})
G.terim_telafi(b6, cev6, {"FinancialJuice": "en"})
es("program: eski/yayimsiz program haberi yeniden cevriliyor",
   b6.execute("SELECT baslik_tr FROM haber").fetchone()[0],
   "Bessent: Bir Anthropic kurucusu Trump Hesaplarına bağış yapacak")

# BESSENT KALIBI: MyMemory iki kosuda da ayni yanlis ceviriyi verdi
# ("Trump'a bir hesap hediye edecek"); dar onarim kurali onu kurtariyor.
_KB = ("US Treasury Secretary Bessent: An Anthropic founder will make a "
       "Trump Accounts gift in the coming weeks. $ANT")
_TB = ("ABD Hazine Bakanı Bessent: Önümüzdeki haftalarda bir Anthropic "
       "kurucusu Trump'a bir hesap hediye edecek. $ANT")
_OB = C.terim_onar(_KB, _TB)
es("bessent: onarim Trump Hesaplarina bagis", "Trump Hesaplarına bağışta "
   "bulunacak" in _OB, True)
es("bessent: onarilan ceviri kusursuz", bool(C.terim_kusuru(_KB, _OB)), False)


# PENCERE DISI PROGRAM HABERI cevrilmemis telafisine giriyor: terim
# telafisi onu kaynak diline dondurdukten sonra TEK geri donus yolu.
class _Cev7(_Cev):
    yeni_ceviri = 0

    def cevir(self, m):
        self.yeni_ceviri += 1
        return super().cevir(m)


_ing, _ = G.baslik_kur(_KB, "en", lambda m: m)
b7 = _depo([("a7", _KB, _ing, "FinancialJuice", None, 1, _eski),
            ("a8", "Rates steady", G.baslik_kur("Rates steady", "en",
                                               lambda m: m)[0],
             "FinancialJuice", None, 1, _eski)])
cev7 = _Cev7({_KB: _TB.replace("Trump'a bir hesap hediye edecek",
                               "Trump Hesaplarına bağışta bulunacak")})
G.cevrilmemisleri_telafi(b7, cev7, {"FinancialJuice": "en"})
_t7 = dict(b7.execute("SELECT adres, baslik_tr FROM haber"))
es("program: pencere disi Ingilizce program basligi cevriliyor",
   "Trump Hesaplarına" in _t7["a7"], True)
es("program: pencere disi siradan basliga dokunulmuyor",
   "Rates steady" in str(cev7.istenen), False)

# Akis: ana dongu telafiyi cagiriyor.
_kod = (_BU / "uret_gundem.py").read_text(encoding="utf-8")
es("ana dongu terim telafisini cagiriyor",
   "terim_telafi(b, cevirmen, dil_haritasi())" in _kod, True)

print()
if KALDI:
    print(f"{len(KALDI)} TEST KALDI, {GECTI} gecti")
    sys.exit(1)
print(f"TUM TESTLER GECTI ({GECTI})")
