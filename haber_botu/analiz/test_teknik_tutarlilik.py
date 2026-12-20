"""Teknik gorunum: grafik, tablo ve seviye metni AYNI SERIDEN mi.

OLCULDU (2026-12-20, BTC 20 Aralik): grafik "zirve 86.510 / dip 43.028"
(kapanis), tablo "87.274 $ / 40.703 $" (gun ici yuksek/dusuk). Uc yer,
iki seri. Bu sinama gun ici fitili kapanistan belirgin uzak bir seri
kuruyor: tablo gun ici degere kayarsa ayrisma gorunur.

Calistirma:  python analiz/test_teknik_tutarlilik.py
"""

from __future__ import annotations

import math
import pathlib
import sys

_BURA = pathlib.Path(__file__).parent
sys.path.insert(0, str(_BURA))
sys.path.insert(0, str(_BURA.parent / "kaynak"))

import teknik  # noqa: E402
import yazar_teknik  # noqa: E402
from kraken import Mum, Seri  # noqa: E402

_kaldi = 0


def iddia(kosul: bool, aciklama: str) -> None:
    global _kaldi
    print(("  gecti  " if kosul else "  KALDI  ") + aciklama)
    if not kosul:
        _kaldi += 1


def _seri(n: int = 220) -> Seri:
    mumlar = []
    for i in range(n):
        k = 60000 + 15000 * math.sin(i / 9.0) + 40 * i
        # Fitiller kapanistan %4 uzakta: gun ici ile kapanis ayrisiyor.
        mumlar.append(Mum(zaman=1_700_000_000 + i * 86400, acilis=k,
                          yuksek=k * 1.04, dusuk=k * 0.96, kapanis=k,
                          hacim=1.0))
    return Seri(sembol="BTCUSDT", ad="Bitcoin", kisa="BTC", tur="kripto",
                aralik="1d", mumlar=mumlar)


s = _seri()
r = teknik.hesapla(s)
son90 = s.kapanislar[-teknik.DONEM_GUN:]

iddia(r.grafik_serisi == son90, "grafik serisi son 90 kapanis")
iddia(r.donem_zirve == max(son90), "tablo zirvesi = grafik zirvesi (kapanis)")
iddia(r.donem_dip == min(son90), "tablo dibi = grafik dibi (kapanis)")
iddia(teknik.tutarsizlik(r) == [], "tutarlilik kapisi bos donuyor")
iddia(all(min(son90) <= d <= max(son90) for d in r.destek + r.direnc),
      "seviyeler grafik araliginda")

# Kapinin kendisi isliyor mu: gun ici degere kaydirilmis rapor yakalanmali.
bozuk = teknik.hesapla(s)
bozuk.donem_zirve = max(m.yuksek for m in s.mumlar[-90:])
iddia(any("zirve" in h for h in teknik.tutarsizlik(bozuk)),
      "gun ici zirve kapida yakalaniyor")
bozuk2 = teknik.hesapla(s)
bozuk2.destek = [min(m.dusuk for m in s.mumlar[-90:])]
iddia(any("seviye" in h for h in teknik.tutarsizlik(bozuk2)),
      "gun ici dip seviyesi kapida yakalaniyor")

# Metin olcuyu soyluyor: kapanis.
govde = yazar_teknik.yaz(r)
iddia("en yüksek kapanışı" in govde and "en düşük kapanışı" in govde,
      "tablo etiketi kapanis esasini yaziyor")
iddia("90 günlük zirve |" not in govde, "eski belirsiz etiket yok")
iddia("kapanışlarından" in govde, "seviye paragrafi kapanis esasini yaziyor")

# Uretim yolu kapiyi cagiriyor ve grafik icin rapordaki seriyi kullaniyor.
uret = (_BURA.parent / "uret_teknik.py").read_text(encoding="utf-8")
iddia("teknik.tutarsizlik(r)" in uret, "uret_teknik yayin oncesi kapiyi cagiriyor")
iddia("r.grafik_serisi" in uret, "grafik rapordaki seriden yaziliyor")

print(f"\n{'TAMAM' if not _kaldi else f'{_kaldi} KALDI'}")
sys.exit(1 if _kaldi else 0)
