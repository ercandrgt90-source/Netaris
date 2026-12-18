"""Kaynak dilinde KALMIS basliklarin telafisi -- AG'A CIKMAZ.

Olculdu (2026-12-18): son 40 kosunun 6'sinda ceviri servisine hic
ulasilamadi; o kosularin basliklari Ingilizce depolandi ve hicbir adim
geri donmedi. Depoda dort gunde 122 FinancialJuice basligi Ingilizceydi
ve mobil akisin ilk sayfasi tamamen Ingilizceydi.
"""

import ast
import json
import pathlib
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

_BU = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(_BU), str(_BU / "kaynak"), str(_BU / "analiz")]
import uret_gundem as U  # noqa: E402

hata = 0


def bak(kosul, mesaj):
    global hata
    if not kosul:
        hata += 1
        print("  HATA:", mesaj)


class SahteCevirmen:
    """`ceviri.Cevirmen` sozlesmesi: basarisizsa ORIJINALI dondurur."""

    def __init__(self, sozluk, dusuk=False, basarisiz=0):
        self.sozluk, self.dusuk = sozluk, dusuk
        self.basarisiz, self.yeni_ceviri = basarisiz, 0
        self.istenen = []

    def cevir(self, m):
        self.istenen.append(m)
        if self.dusuk or m not in self.sozluk:
            self.basarisiz += 1
            return m
        self.yeni_ceviri += 1
        return self.sozluk[m]


def depo(satirlar):
    b = sqlite3.connect(":memory:")
    b.execute("CREATE TABLE haber (adres TEXT PRIMARY KEY, baslik_kaynak"
              " TEXT, baslik_tr TEXT, kurum TEXT, ilk_gorulme TEXT,"
              " sayfa_veri TEXT)")
    for s in satirlar:
        b.execute("INSERT INTO haber VALUES (?,?,?,?,?,?)", s)
    return b


def basarisiz(kaynak):
    return U.baslik_kur(kaynak, "en", lambda m: m)[0]


simdi = datetime.now(timezone.utc)
yeni = (simdi - timedelta(hours=2)).isoformat()
eski = (simdi - timedelta(days=U.TELAFI_GUN + 1)).isoformat()
DIL = {"FinancialJuice": "en", "Ekonomist": "tr", "Fed": "en"}

FJ = "Trump: Xi and I really didn't talk about Taiwan"
FJ_TR = "Trump: Xi ile Tayvan hakkında gerçekten konuşmadık"
VERI = "US Initial Jobless Claims Actual 193k (Forecast 193.5k, Previous 181k)"
TR_HARFSIZ = "Borsa gune yukselisle basladi"
CEVRILMIS = "Fed faizi sabit tuttu"
ESKI = "Old headline stays"

yuk = json.dumps({"baslik": basarisiz(FJ), "cevrildi": False})
b = depo([
    ("a1", FJ, basarisiz(FJ), "FinancialJuice", yeni, yuk),
    ("a2", VERI, basarisiz(VERI), "FinancialJuice", yeni, None),
    ("a3", TR_HARFSIZ, TR_HARFSIZ, "Ekonomist", yeni, None),
    ("a4", "Fed holds rates", CEVRILMIS, "Fed", yeni, None),
    ("a5", "FRED series", "FRED series", "FRED", yeni, None),
    ("a6", ESKI, basarisiz(ESKI), "FinancialJuice", eski, None),
])
# Gosterge adi URETICIDEN: "US" oneki adda mi kaliyor, elle tahmin edilmiyor.
VERI_AD = U.veri_basligi.ad_ayir(U.veri_basligi.coz(VERI).ad)[0]
c = SahteCevirmen({FJ: FJ_TR, VERI_AD: "İlk işsizlik talepleri"})
n = U.cevrilmemisleri_telafi(b, c, DIL)
tr = dict(b.execute("SELECT adres, baslik_tr FROM haber"))
bak(n == 2, f"iki baslik duzelmeli, {n}")
bak(tr["a1"] == U.baslik_kur(FJ, "en", c.cevir)[0] and "Tayvan" in tr["a1"],
    f"Ingilizce kalan baslik cevrildi: {tr['a1']!r}")
bak("İlk işsizlik talepleri" in tr["a2"] and "193" in tr["a2"],
    f"veri basligi AYNI yoldan yeniden kuruldu: {tr['a2']!r}")
bak(tr["a3"] == TR_HARFSIZ, "Turkce kaynak (Turkce harfsiz) DOKUNULMADI")
bak(TR_HARFSIZ not in c.istenen, "Turkce kaynak ceviriye HIC verilmedi")
bak(tr["a4"] == CEVRILMIS and "Fed holds rates" not in c.istenen,
    "zaten cevrilmis baslik ne degisti ne istendi")
bak(tr["a5"] == "FRED series" and "FRED series" not in c.istenen,
    "dili bilinmeyen kurum dokunulmadi")
bak(tr["a6"] == basarisiz(ESKI) and ESKI not in c.istenen,
    "pencere disindaki eski baslik dokunulmadi")
j = json.loads(dict(b.execute("SELECT adres, sayfa_veri FROM haber"))["a1"])
bak(j["baslik"] == tr["a1"] and j["cevrildi"] is True,
    "sayfa yukundeki baslik da duzeldi")

# SERVIS DUSUKSE ILK BASARISIZLIKTA DURUR (her istek 25 sn bekler).
b = depo([("x%d" % i, f"Headline {i}", f"Headline {i}", "FinancialJuice",
           yeni, None) for i in range(5)])
c = SahteCevirmen({}, dusuk=True)
U.cevrilmemisleri_telafi(b, c, DIL)
bak(len(c.istenen) == 1, f"dusuk serviste tek deneme, {len(c.istenen)}")

# ANA DONGUDE BASARISIZLIK VARSA HIC BASLAMAZ.
c = SahteCevirmen({"Headline 0": "Başlık 0"}, basarisiz=3)
U.cevrilmemisleri_telafi(b, c, DIL)
bak(c.istenen == [], "kosuda ceviri zaten dusmusse telafi denemiyor")

# AG SINIRI.
c = SahteCevirmen({f"Headline {i}": f"Başlık {i}" for i in range(5)})
n = U.cevrilmemisleri_telafi(b, c, DIL, sinir=2)
bak(len(c.istenen) == 2 and n == 2, f"sinir 2 istek, {len(c.istenen)}")

# TEK YOL: ana dongu basligi `baslik_kur` ile kuruyor, kendi ceviri
# cagrisi yok -- iki kurulum birbirinden kayardi ve telafinin "basarisiz
# hali" olcutu ana dongunun yazdigiyla eslesmezdi.
agac = ast.parse((_BU / "uret_gundem.py").read_text(encoding="utf-8"))
ana = next(f for f in agac.body
           if isinstance(f, ast.FunctionDef) and f.name == "main")
cagri = [n.func for n in ast.walk(ana) if isinstance(n, ast.Call)]
adlar = {getattr(f, "id", getattr(f, "attr", "")) for f in cagri}
bak("baslik_kur" in adlar, "ana dongu baslik_kur'u cagiriyor")
bak("cevrilmemisleri_telafi" in adlar, "main telafiyi cagiriyor")
dogrudan = [f for f in cagri if isinstance(f, ast.Attribute)
            and f.attr == "cevir"]
bak(not dogrudan, "ana dongude dogrudan cevirmen.cevir(...) cagrisi yok")
bak(not any(isinstance(f, ast.Attribute) and f.attr == "baslik_sadelestir"
            for f in cagri),
    "sadelestirme yalnizca baslik_kur'da (ikinci kez uygulanmiyor)")

print(f"test_ceviri_telafi: {'TUM TESTLER GECTI' if not hata else str(hata) + ' HATA'}")
sys.exit(1 if hata else 0)
