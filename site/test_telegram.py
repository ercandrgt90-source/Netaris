"""Telegram kanali baglantisi: alt bilgi + her haber/analiz sonundaki davet.

Iki katman:
  1. SABLON (her zaman kosar): makro adresi ve metni dogru basiyor, iki
     yazi sablonu makroyu cagiriyor, alt bilgi baglantiyi tasiyor.
  2. CIKTI (yalnizca uretimden sonra, `cikti_sinamalari` tekrar kosturur):
     uretilen HER haber ve analiz sayfasinda davet TAM BIR KEZ var, her
     HTML sayfanin alt bilgisinde baglanti var, mobil beslemeye sizmiyor.

Ikinci katman sart: sablonda dogru duran bir satir `bolumle` suzgeci ya
da bir kosul dali yuzunden sayfaya hic ulasmayabilir.
"""
import pathlib
import sys

import jinja2

KOK = pathlib.Path(__file__).parent
sys.path.insert(0, str(KOK))
CIKTI = KOK / "cikti"
SABLON = KOK / "sablonlar"

ADRES = "https://t.me/netarispiyasa"

hata = 0
gecen = 0


def sina(ad, kosul):
    global hata, gecen
    if kosul:
        gecen += 1
        print(f"  gecti  {ad}")
    else:
        hata += 1
        print(f"  DUSTU  {ad}")


# --- 1. SITE AYARI: tek kaynak ---
import insa  # noqa: E402

sina("kanal adresi insa.SITE'te", insa.SITE.get("telegram") == ADRES)
sina("kanal adi Netaris Piyasa", insa.SITE.get("telegram_ad") == "Netaris Piyasa")

# --- 2. MAKRO ---
ortam = jinja2.Environment(loader=jinja2.FileSystemLoader(str(SABLON)),
                           autoescape=True)
makro = ortam.get_template("_telegram.html").module
html = str(makro.davet({"telegram": ADRES, "telegram_ad": "Netaris Piyasa"}))
sina("davet metni", "Günün piyasa özeti ve yeni analizler için Telegram "
     "kanalımıza katıl" in " ".join(html.split()))
sina("davet baglantisi", f'href="{ADRES}"' in html and ">Netaris Piyasa</a>" in html)
sina("dis baglanti noopener + yeni sekme",
     'rel="noopener"' in html and 'target="_blank"' in html)
sina("kenar seritte bolum sayilmiyor", 'data-bolum="hayir"' in html)
sina("kanal bossa hicbir sey basilmiyor",
     str(makro.davet({"telegram": ""})).strip() == "")

# --- 3. SABLONLAR makroyu cagiriyor (yeni yazilara otomatik gelsin) ---
for ad in ("haber.html", "analiz.html"):
    k = (SABLON / ad).read_text(encoding="utf-8")
    i_davet = k.find("tg.davet(site)")
    i_kaynak = k.rfind('<p class="kaynak-not">')
    sina(f"{ad} _telegram.html'i ice aliyor", '{% import "_telegram.html" as tg' in k)
    sina(f"{ad} daveti kaynak notundan hemen once cagiriyor",
         0 <= i_davet < i_kaynak and k.count("tg.davet(site)") == 1)
temel = (SABLON / "temel.html").read_text(encoding="utf-8")
_alt = temel[temel.find("<footer"):temel.find("</footer>")]
sina("alt bilgide 'Telegram'da takip et' baglantisi",
     "Telegram'da takip et" in _alt and "site.telegram" in _alt)
sina("stil tanimli", ".telegram-davet" in
     (KOK / "statik" / "stil.css").read_text(encoding="utf-8"))

# --- 4. URETILEN CIKTI ---
if not (CIKTI / "index.html").exists():
    print("  ATLANDI  site/cikti yok -- cikti katmani uretimden sonra kosar")
else:
    def _sayfalar(bolum):
        return sorted((CIKTI / bolum).glob("*/index.html"))

    for bolum in ("haber", "analiz"):
        sayfalar = _sayfalar(bolum)
        eksik = [p.parent.name for p in sayfalar
                 if p.read_text(encoding="utf-8").count('class="telegram-davet"') != 1]
        sina(f"{bolum}: {len(sayfalar)} sayfanin hepsinde davet tam bir kez "
             f"(eksik/fazla: {eksik[:3]})", sayfalar and not eksik)

    htmller = [p for p in CIKTI.rglob("*.html")]
    alt_eksik = [p.relative_to(CIKTI).as_posix() for p in htmller
                 if "<footer" in (t := p.read_text(encoding="utf-8", errors="replace"))
                 and "Telegram'da takip et" not in t
                 and "Telegram&#39;da takip et" not in t]
    sina(f"alt bilgisi olan her sayfada Telegram baglantisi "
         f"(eksik: {alt_eksik[:3]})", not alt_eksik)

    # Mobil besleme makale govdesini tasiyor; davet satiri oraya bir
    # yazi paragrafi olarak sizarsa uygulamada baglamsiz bir reklam
    # cumlesi olur. Uygulama kendi yuzeyinde karar vermeli.
    sizan = [p.relative_to(CIKTI).as_posix() for p in (CIKTI / "v1").rglob("*.json")
             if "telegram-davet" in p.read_text(encoding="utf-8", errors="replace")]
    sina(f"mobil beslemeye sizmiyor (sizan: {sizan[:3]})", not sizan)

if hata:
    print(f"\ntest_telegram: {hata} DUSTU, {gecen} gecti")
    sys.exit(1)
print(f"\nTUM TESTLER GECTI ({gecen})")
