"""Kontrol raporu duzeltmeleri (2026-12-20) -- her madde bir sinama.

Rapor: son dakika seridi eski haber donduruyordu; takvimde sonucu
gelmeyen gecmis kalemler duruyordu; hafta sonu serit tarihi eski
gorunuyordu; "DXY" etiketi Fed'in genis endeksini ICE DXY sandiriyordu;
cerez bandi Cloudflare Web Analytics'i soylemiyordu; kartlarda tek
haneli sayaclar vardi; 1.272 haber sayfasinda 33 farkli "Bu neden
kritik?" paragrafi donuyordu; 404 sayfasi JS'siz bos kaliyordu.

URETIM CIKTISINA BAKILMIYOR: CI sinamalari insadan ONCE kosuyor ve
`site/cikti` orada bos (bkz. bellekteki "CI cikti korlugu").

Calistirma:  python site/test_rapor_duzeltmeleri.py
"""

from __future__ import annotations

import pathlib
import sys
from datetime import datetime, timedelta, timezone

_SITE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(_SITE)]

import insa  # noqa: E402

_kaldi = 0


def iddia(kosul: bool, aciklama: str) -> None:
    global _kaldi
    print(("  gecti  " if kosul else "  KALDI  ") + aciklama)
    if not kosul:
        _kaldi += 1


def oku(yol: str) -> str:
    return (_SITE / yol).read_text(encoding="utf-8")


# --- Madde 2: son dakika ---
H = [
    {"yorumlanir": True, "katman": "kritik", "tarih": "2026-12-20", "b": 1},
    {"yorumlanir": True, "katman": "kritik", "tarih": "2026-12-17", "b": 2},
    {"yorumlanir": True, "katman": "onemli", "tarih": "2026-12-20", "b": 3},
    {"yorumlanir": False, "katman": "kritik", "tarih": "2026-12-20", "b": 4},
]
iddia([h["b"] for h in insa.son_dakika_sec(H, "2026-12-20")] == [1],
      "son dakika: yalnizca bugunun kritik ve yorumlanir haberi")
iddia(insa.son_dakika_sec(H, "2026-12-21") == [],
      "son dakika: bugun haber yoksa bos")
iddia(len(insa.son_dakika_sec(
    [dict(H[0]) for _ in range(10)], "2026-12-20")) <= 6,
    "son dakika: en cok 6 kalem")
temel = oku("sablonlar/temel.html")
iddia("{% if son_dakika" in temel, "bos son dakika seridi basilmiyor")

# --- Madde 3: takvim ---
simdi = datetime(2026, 12, 20, 12, tzinfo=timezone.utc)


def kutu(saat_once: float, aciklandi: bool = False) -> dict:
    an = simdi - timedelta(hours=saat_once)
    return {"an": an.isoformat(), "aciklandi": aciklandi}


kalan = insa.takvim_tazele(
    [kutu(48), kutu(48, True), kutu(5), kutu(-24)], simdi)
iddia(len(kalan) == 3 and all(k.get("aciklandi") or
                              datetime.fromisoformat(k["an"]) > simdi
                              - timedelta(hours=24) for k in kalan),
      "takvim: 24 saati gecmis sonucsuz kalem dusuyor, digerleri kaliyor")
iddia(len(insa.takvim_tazele([kutu(-i) for i in range(20)], simdi))
      == insa.TAKVIM_EN_COK, "takvim: kesme elemeden SONRA")
sys.path.insert(0, str(_SITE.parent / "haber_botu" / "kaynak"))
import yayin_takvimi as yt  # noqa: E402

anket = [y for y in yt.yerli_uret(
    datetime(2026, 9, 1, tzinfo=yt._TR), 3) if y.kod == "TP.ENFBEK.PKA12ENF"]
iddia([y.yerel.day for y in anket] == [23, 23, 23, 23],
      "anket: seri ayin 23'unde bekleniyor (depodaki kayit anlari)")
iddia(all(y.yerel.hour == 10 for y in anket), "anket: saat 10:00")

# --- Madde 6 ve 7: serit ---
iddia(insa.SERIT_GORUNEN_AD.get("DXY") == "Dolar endeksi (Fed, geniş)",
      "DXY gorunen adi")
iddia("serit_ad.get(k.ad, k.ad)" in temel, "serit gorunen adi kullaniyor")
iddia(insa.son_is_gunu_mu("2026-12-18", "2026-12-20"),
      "pazar + cuma verisi -> son is gunu")
iddia(insa.son_is_gunu_mu("2026-12-18", "2026-12-19"),
      "cumartesi + cuma verisi -> son is gunu")
iddia(not insa.son_is_gunu_mu("2026-12-17", "2026-12-20"),
      "persembe verisi son is gunu sayilmiyor")
iddia(not insa.son_is_gunu_mu("2026-12-18", "2026-12-18"),
      "hafta ici etiket yok")
iddia("son iş günü" in temel, "serit etiketi sablonda")

# --- Madde 8: cerez bandi ---
onay = oku("statik/onay.js")
iddia("Cloudflare Web Analytics" in onay, "bant Cloudflare'i soyluyor")

# --- Madde 9: kart sayaci ---
sayac = oku("statik/sayac.js")
iddia("KART_ESIGI = 50" in sayac and "data-sayac-birincil" in sayac,
      "kartta 50 alti sayac gizleniyor, birincil sayac haric")

# --- Madde 10: Bu neden kritik? ---
haber = oku("sablonlar/haber.html")
iddia("{% if neden_ozel %}<p>{{ h.neden_onemli }}</p>{% endif %}" in haber,
      "genel neden paragrafi yalnizca habere ozelse basiliyor")
iddia("neden_ozel=" in oku("insa.py"), "insa neden_ozel'i hesapliyor")

# --- Madde 11: 404 ---
dort = oku("sablonlar/bulunamadi.html")
iddia("{% if son_haberler %}" in dort and "Son haberler" in dort,
      "404 sayfasi JS'siz de son haberleri listeliyor")
iddia("son_haberler=[" in oku("insa.py"), "insa 404'e son haberleri veriyor")

# --- Gun: Istanbul takvimi, kosucunun UTC'si degil ---
# OLCULDU (2026-12-20 21:20 UTC): haber haritasi 19-20-21 Aralik'i
# birlikte tasiyordu; pencere UTC gununden sayiliyordu.
import inspect  # noqa: E402

beklenen = (datetime.now(timezone.utc) + timedelta(hours=3)).date()
iddia(insa.istanbul_bugun() == beklenen, "istanbul_bugun UTC+3")
for _f in (insa.news_sitemap_uret, insa.son_is_gunu_mu, insa.son_dakika_sec):
    iddia("date.today()" not in inspect.getsource(_f),
          f"{_f.__name__} kosucunun gununu kullanmiyor")

print(f"\n{'TAMAM' if not _kaldi else f'{_kaldi} KALDI'}")
sys.exit(1 if _kaldi else 0)
