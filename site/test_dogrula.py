"""dogrula.py: canli ile yerel kiyasinin kenar eklerine dayanikliligi.

Ag kullanmaz; cikti klasoru CI'da yok, o yuzden sabit govdelerle.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import dogrula  # noqa: E402

BIZIM = (
    b"User-agent: *\nAllow: /\n\n"
    b"Sitemap: https://netaris.net/sitemap.xml\n"
)
CF = (
    b"# As a condition of accessing this website...\n"
    b"# BEGIN Cloudflare Managed content\n\nUser-agent: GPTBot\nDisallow: /\n\n"
    b"# END Cloudflare Managed Content\n\n"
)

hata = 0


def bak(kosul, mesaj):
    global hata
    if not kosul:
        hata += 1
        print("  HATA:", mesaj)


# Kenar blogu ayiklaninca bizim govdemiz birebir kaliyor.
bak(dogrula.kenar_ekini_ayikla("/robots.txt", CF + BIZIM) == BIZIM,
    "Cloudflare on blogu ayiklanmiyor")
# Isaret yoksa dokunulmuyor (bizim bozulmamiz ortulmesin).
bak(dogrula.kenar_ekini_ayikla("/robots.txt", b"bozuk") == b"bozuk",
    "isaretsiz robots.txt degistiriliyor")
# Baska yollarda hic dokunulmuyor -- sayfa icinde ayni metin gecse bile.
bak(dogrula.kenar_ekini_ayikla("/x.txt", CF + BIZIM) == CF + BIZIM,
    "ayiklama robots.txt disina tasiyor")
# Ayiklanmis govdedeki bir bozulma hala fark olarak gorunuyor.
bak(dogrula.kenar_ekini_ayikla("/robots.txt", CF + b"Disallow: /\n") != BIZIM,
    "ayiklama bizim icerikteki farki ortuyor")


# ---------------------------------------------------------------------
# YALNIZCA DEGISENLER (2026-12-20)
#
# Onceden her yayindan sonra ~9.900 dosyanin HEPSI rastgele parametreyle
# indiriliyordu: Cloudflare'de gunde ~350 bin "python-httpx" istegi.
# Asagidaki sinamalar sahte bir sunucuyla `main`in GERCEKTEN kac adrese,
# hangi kimlikle gittigini SAYIYOR -- kaynak metnine bakmak yetmezdi.
import ast  # noqa: E402
import json  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402

import httpx  # noqa: E402

_gecici = pathlib.Path(tempfile.mkdtemp())
_kok = _gecici / "cikti"
(_kok / "haber" / "a").mkdir(parents=True)
(_kok / "haber" / "b").mkdir(parents=True)
_dosyalar = {
    "index.html": b"<html>ana</html>",
    "sitemap.xml": b"<urlset/>",
    "sitemap-haber.xml": b"<urlset>h</urlset>",
    "rss.xml": b"<rss/>",
    "robots.txt": BIZIM,
    "haber/a/index.html": b"<html>a</html>",
    "haber/b/index.html": b"<html>b</html>",
    "stil.css": b"body{}",
}
for _ad, _icerik in _dosyalar.items():
    (_kok / _ad).write_bytes(_icerik)

_eski = dict(CIKTI=dogrula.CIKTI, ONCEKI_OZET=dogrula.ONCEKI_OZET,
             Client=dogrula.httpx.Client, argv=sys.argv,
             tavan=dogrula.EN_COK_DEGISEN, get=dogrula.httpx.get)
dogrula.CIKTI = _kok
dogrula.ONCEKI_OZET = _gecici / ".onceki.json"


def _sunucu(istekler, govdeler):
    def isle(istek: httpx.Request) -> httpx.Response:
        istekler.append(istek)
        yol = istek.url.path
        ad = "index.html" if yol == "/" else (
            yol.lstrip("/") + ("index.html" if yol.endswith("/") else ""))
        if ad in govdeler:
            return httpx.Response(200, content=govdeler[ad])
        return httpx.Response(404)
    return isle


def _kos(govdeler):
    istekler: list = []
    tasima = httpx.MockTransport(_sunucu(istekler, govdeler))
    dogrula.httpx.Client = lambda **k: _eski["Client"](transport=tasima, **k)
    sys.argv = ["dogrula.py", "https://ornek.test"]
    kod = dogrula.main()
    return kod, istekler


try:
    # 1. Ozet yaziliyor, kendisini icermiyor.
    n = dogrula.ozet_yaz(_kok)
    _ozet = json.loads((_kok / dogrula.OZET_ADI).read_text(encoding="utf-8"))
    bak(n == len(_dosyalar) and dogrula.OZET_ADI not in _ozet,
        "ozet her dosyayi (kendisi haric) icermiyor")

    canli = {d: (_kok / d).read_bytes() for d in list(_dosyalar) + [dogrula.OZET_ADI]}

    # 2. Onceki ozet YOK -> yalnizca sabit adresler, ve bu yaziliyor.
    dogrula.ONCEKI_OZET.unlink(missing_ok=True)
    kod, ist = _kos(canli)
    _yollar = {i.url.path for i in ist}
    bak(kod == 0, "onceki ozet yokken sabitler esit ama kod 0 degil")
    bak("/haber/a/" not in _yollar and "/stil.css" not in _yollar,
        "onceki ozet yokken degismeyen sayfalar da indiriliyor")
    bak({"/", "/sitemap.xml", "/sitemap-haber.xml", "/rss.xml",
         "/robots.txt", "/" + dogrula.OZET_ADI} <= _yollar,
        f"sabit adreslerden biri eksik: {_yollar}")

    # 3. Onceki ozet VAR -> degisen + sabitler; degismeyen yok.
    _onceki = dict(_ozet)
    _onceki["haber/a/index.html"] = "eskiozet"          # degismis
    dogrula.ONCEKI_OZET.write_text(json.dumps(_onceki), encoding="utf-8")
    kod, ist = _kos(canli)
    _yollar = [i.url.path for i in ist]
    bak("/haber/a/" in _yollar, "degisen sayfa dogrulanmiyor")
    bak("/haber/b/" not in _yollar and "/stil.css" not in _yollar,
        "degismeyen dosya indiriliyor")
    bak(len(_yollar) == 7, f"beklenen 7 istek (6 sabit + 1 degisen), {len(_yollar)}")

    # 4. Kimlik ve onbellek parametresi.
    bak(all(i.headers.get("user-agent") == "Netaris-dogrulama/1.0" for i in ist),
        "tarayici kimligi Netaris-dogrulama/1.0 degil")
    _param = {i.url.params.get("dogrulama") for i in ist}
    bak(len(_param) == 1 and None not in _param,
        f"ayni denemede onbellek isareti sabit degil: {_param}")

    # 5. Degisen sayfa canlida ESKI ise fark yakalaniyor (kapsam
    #    daraldi ama koruma zayiflamadi).
    _bozuk = dict(canli)
    _bozuk["haber/a/index.html"] = b"<html>eski</html>"
    _beklet = dogrula.BEKLEME_SN, dogrula.DENEME_SAYISI
    dogrula.BEKLEME_SN, dogrula.DENEME_SAYISI = 0, 2
    kod, _ = _kos(_bozuk)
    dogrula.BEKLEME_SN, dogrula.DENEME_SAYISI = _beklet
    bak(kod == 1, "degisen sayfanin canlidaki eski hali yakalanmiyor")

    # 6. Tavan: hepsi degisince SABIT ornek, tavan kadar.
    dogrula.EN_COK_DEGISEN = 1
    _hepsi = {d: "x" for d in _ozet}
    sec1, top1, orn1 = dogrula.secilecek_dosyalar(_ozet, _hepsi, set(_ozet))
    sec2, _, _ = dogrula.secilecek_dosyalar(_ozet, _hepsi, set(_ozet))
    _sabit = dogrula.sabit_dosyalar(set(_ozet))
    bak(orn1 and top1 == len(_ozet) and len(sec1 - _sabit) <= 1,
        "tavan asilinca orneklenmiyor")
    bak(sec1 == sec2, "ornek her kosuda ayni degil")
    dogrula.EN_COK_DEGISEN = _eski["tavan"]

    # 7. Onceki ozet alinamazsa BAYAT dosya silinir.
    dogrula.ONCEKI_OZET.write_text('{"eski": "x"}', encoding="utf-8")
    dogrula.httpx.get = lambda *a, **k: httpx.Response(404)
    bak(dogrula.onceki_ozeti_kaydet("https://ornek.test") == -1
        and not dogrula.ONCEKI_OZET.exists(),
        "alinamayan ozette bayat dosya kaliyor")
    _gelen = {}
    dogrula.httpx.get = lambda url, **k: (_gelen.update(k) or httpx.Response(
        200, json={"index.html": "abc"}))
    bak(dogrula.onceki_ozeti_kaydet("https://ornek.test") == 1
        and (_gelen.get("headers") or {}).get("User-Agent") == "Netaris-dogrulama/1.0",
        "onceki ozet kimlikle alinmiyor")
finally:
    dogrula.CIKTI = _eski["CIKTI"]
    dogrula.ONCEKI_OZET = _eski["ONCEKI_OZET"]
    dogrula.httpx.Client = _eski["Client"]
    dogrula.httpx.get = _eski["get"]
    dogrula.EN_COK_DEGISEN = _eski["tavan"]
    sys.argv = _eski["argv"]
    shutil.rmtree(_gecici, ignore_errors=True)

# 9. Uretim damgasi degisikligi "degismis" saymaz; icerik degisikligi sayar.
_g2 = pathlib.Path(tempfile.mkdtemp())
try:
    (_g2 / "a.html").write_bytes(b'<b data-uretim="2026-12-20T16:29:28+00:00">x</b>')
    (_g2 / "b.html").write_bytes(b'<b data-uretim="2026-12-20T17:29:28+00:00">x</b>')
    (_g2 / "c.html").write_bytes(b'<b data-uretim="2026-12-20T17:29:28+00:00">y</b>')
    _o = dogrula.ozet_cikar(_g2)
    bak(_o["a.html"] == _o["b.html"], "yalnizca uretim damgasi farki degisiklik sayiliyor")
    bak(_o["b.html"] != _o["c.html"], "icerik farki damga normallestirmesinde kayboluyor")
finally:
    shutil.rmtree(_g2, ignore_errors=True)

# 8. Kaynak: rastgele parametre geri gelmesin; ozet uretimin SONUNDA
#    yaziliyor; onceki ozet yuklemeden ONCE aliniyor.
_SITE = pathlib.Path(__file__).parent
bak("random" not in (_SITE / "dogrula.py").read_text(encoding="utf-8"),
    "dogrula.py yeniden rastgele parametre kullaniyor")

_insa = ast.parse((_SITE / "insa.py").read_text(encoding="utf-8"))
_fn = next(n for n in _insa.body
           if isinstance(n, ast.FunctionDef) and n.name == "insa")
_son = _fn.body[-2:]
bak(any("ozet_yaz" in ast.unparse(s) for s in _son)
    and isinstance(_fn.body[-1], ast.Return),
    "insa() ozeti en sonda (return'den hemen once) yazmiyor")

_yay = ast.parse((_SITE / "yayinla.py").read_text(encoding="utf-8"))
_main = next(n for n in _yay.body
             if isinstance(n, ast.FunctionDef) and n.name == "main")
_kaynak = ast.unparse(_main)
bak(0 <= _kaynak.find("onceki_ozeti_kaydet") < _kaynak.find("dagit(args.kuru)"),
    "yayinla onceki ozeti yuklemeden ONCE almiyor")

if hata:
    print(f"test_dogrula: {hata} hata")
    sys.exit(1)
print("test_dogrula: tamam (23)")
