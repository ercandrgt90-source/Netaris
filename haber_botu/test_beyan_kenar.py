"""Kenarda eklenen olcum betigi (Cloudflare Web Analytics) beyan denetimi.

Beacon'u depo degil Cloudflare ekliyor; uretilen sayfalarda izi yok.
Bu yuzden denetim beyani kosulsuz istiyor. Bu sinama uc durumu
sentetik bir cikti klasorunde deniyor:

  - beyan yok             -> EKSIK BEYAN
  - "degistirildi" diyor  -> BEYAN CELISKISI (2026-08..12 arasi yayindaki metin)
  - dogru beyan           -> temiz

Bir de gercek kaynak metnine bakiliyor: `gizlilik.md` araci ve
cerezsizligini yaziyor, eski "degistirildi" cumlesi geri gelmemis.
"""

from __future__ import annotations

import pathlib
import sys
import tempfile

BURASI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(BURASI))

import beyan_denetimi as bd  # noqa: E402

KOK = BURASI.parent
MD = KOK / "site" / "icerik" / "sayfalar" / "gizlilik.md"

ESKI = ("Site Google Analytics 4 kullanır (ölçüm kimliği G-X). Daha önce "
        "Cloudflare Web Analytics kullanılıyordu; 25 Ağustos 2026'da "
        "değiştirildi. TradingView. _ga")
YENI = ("Site ziyaretleri saymak için iki araç kullanır. Cloudflare Web "
        "Analytics çerez kullanmaz. Google Analytics onay moduyla. "
        "TradingView. _ga")
HIC = "Google Analytics onay moduyla. TradingView. _ga"

basarisiz = 0


def dene(ad: str, kosul: bool) -> None:
    global basarisiz
    print(("  ok   " if kosul else "  HATA ") + ad)
    if not kosul:
        basarisiz += 1


def kenar_bulgulari(metin: str) -> list[str]:
    with tempfile.TemporaryDirectory() as d:
        cikti = pathlib.Path(d)
        (cikti / "gizlilik").mkdir()
        (cikti / "gizlilik" / "index.html").write_text(
            f"<html><body><p>{metin}</p></body></html>", encoding="utf-8")
        eski_cikti, eski_giz = bd.CIKTI, bd.GIZLILIK
        bd.CIKTI, bd.GIZLILIK = cikti, cikti / "gizlilik" / "index.html"
        try:
            return [b for b in bd.denetle() if "Cloudflare Web" in b]
        finally:
            bd.CIKTI, bd.GIZLILIK = eski_cikti, eski_giz


b = kenar_bulgulari(HIC)
dene("beyan yoksa EKSIK BEYAN", len(b) == 1 and "EKSIK BEYAN" in b[0])

b = kenar_bulgulari(ESKI)
dene("eski 'degistirildi' metni CELISKI", len(b) == 1 and "CELISKISI" in b[0])

b = kenar_bulgulari(YENI)
dene("dogru beyan temiz", b == [])

md = MD.read_text(encoding="utf-8")
dene("gizlilik.md araci adiyla yaziyor", "Cloudflare Web Analytics" in md)
dene("gizlilik.md cerezsiz oldugunu yaziyor", "Çerez kullanmaz" in md)
dene("gizlilik.md sayfa goruntuleme ve ziyaret sayisini yaziyor",
     "sayfa görüntüleme ve ziyaret sayısı" in md)
dene("gizlilik.md beacon adresini yaziyor",
     "static.cloudflareinsights.com" in md)
dene("eski 'degistirildi' cumlesi yok",
     not bd.KENAR_BETIKLERI[0][2].search(md.replace("\n", " ")))

print(f"\n{basarisiz} hata")
sys.exit(1 if basarisiz else 0)
