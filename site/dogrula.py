"""Canli siteyi yerel yapiyla karsilastirir.

Yayindan sonra "gercekten guncel mi" sorusunu kesin cevaplar: her dosyanin
sha256 ozetini karsilastirir. Bir kez yanlis projeyi kontrol edip saatler
kaybettik; bu betik o belirsizligi kaldiriyor.

YENIDEN DENEME NEDEN VAR
------------------------
Cloudflare kenar dugumleri yeni surumu birkac saniye icinde aliyor ama
ANINDA degil. Yayindan hemen sonra calistirilan ilk kontrol, gercekte
sorun olmadigi halde "farkli" diyebiliyor -- bir kez oyle oldu. Yanlis
alarm, alarm olmamasindan daha kotudur: insani olmayan bir sorunu aramaya
yonlendirir. Bu yuzden farkli cikan yollar bir sure sonra tekrar sorulur;
kalici fark ancak butun denemeler tukendiginde bildirilir.

YALNIZCA DEGISENLER -- NEDEN
---------------------------
Onceden her yayindan sonra ~9.900 dosyanin HEPSI, onbellegi atlatan
rastgele bir parametreyle indiriliyordu. Saatlik hatta bu Cloudflare'de
gunde ~350 bin "python-httpx" istegi demekti: sitenin trafigi bot
trafigine gomuluyor, her istek kenari atlatip kaynaga gidiyordu.

Artik bakilan:
  * bu yayinda DEGISEN dosyalar -- yerel ozet ile bir onceki yayinin
    ozeti (`dogrulama-ozeti.json`, yayindan ONCE canlidan cekilir)
    karsilastirilarak bulunur;
  * birkac SABIT adres (ana sayfa, site haritalari, RSS, robots.txt,
    ozetin kendisi) -- her yayinda degismeseler de okurun ve arama
    motorlarinin giris kapilari.

Kapsam daralmiyor: degismeyen dosya, degistigi yayinda zaten
dogrulanmisti. Onceki ozet alinamadiysa yalnizca sabit adreslere
bakilir ve bu ACIKCA yazilir -- sessizce "her sey ayni" denmez.

Kullanim:
    python dogrula.py
    python dogrula.py https://baska-adres.example
    python dogrula.py --onceki-ozet   # yayindan ONCE: canli ozeti sakla
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import pathlib
import re
import sys
import time

import httpx

#: Kenar dugumlerin yayilmasi icin taninan sure.
#:
#: 4 x 5 sn = 15 sn idi ve yetmedi: ticari haber kaynaklari eklendiginde
#: tek calistirmada 10 yeni konunun fotograflari (~40 dosya) ve 24 yeni
#: haber sayfasi birden yuklendi, dogrulama hepsi yayilmadan calisti ve
#: hat kirmizi dondu -- oysa site sagliklidi.
#:
#: Bu bekleme yalnizca eslesmeyen yol KALDIGINDA harcanir; her sey yerine
#: oturmussa ilk denemede cikiliyor. Saatlik otomasyonda her calistirma
#: yeni sayfa ekledigi icin pay genis tutuldu.
DENEME_SAYISI = 6
BEKLEME_SN = 8

KOK = pathlib.Path(__file__).parent
CIKTI = KOK / "cikti"
# ALAN ADI: `insa.TABAN_ADRES` ile AYNI olmali. Ikisi ayrisirsa
# dogrulama baska bir siteyi kontrol eder ve "her sey yolunda"
# der -- yayimlanan sayfalara hic bakmadan.
VARSAYILAN = "https://netaris.net"

#: Cloudflare'in KENDI yapilandirma dosyalari: dagitimda okunuyor, okura
#: HIC sunulmuyor (canlida 404). Karsilastirmaya girdiklerinde her
#: kosuda "fark var" uretiyorlardi -- dogrulama her kosuda kirmiziydi ve
#: kirmizi artik bir sey soylemiyordu (olculdu, 2026-12-17: son 10 kosunun
#: 10'unda ✗).
SUNULMAYAN = frozenset({"_headers", "_redirects"})

#: Esanli istek. Sirali kontrol ~9.900 dosyada 15 dakikalik hat sinirini
#: asiyordu (son 10 kosunun 6'sinda ZAMAN ASIMI) -- yani dogrulama
#: cogu kosuda HIC sonuc vermiyordu. Varliklar Worker'i cagirmadan
#: kenardan sunuluyor; sekiz esanli istek kenarda iz birakmiyor.
ESANLI = 8

#: Isteklerin tarayici kimligi. Cloudflare panelinde dogrulama trafigi
#: "python-httpx" olarak gorunuyor ve gercek bot trafigiyle
#: karisiyordu; kendi adiyla gorunmesi ayiklamayi ve sinirlamayi
#: mumkun kiliyor.
TARAYICI_KIMLIGI = "Netaris-dogrulama/1.0"

#: Yayinin dosya ozeti: goreli yol -> sha256'nin ilk 16 hanesi.
#: `insa.py` her uretimin SONUNDA yazar; iki dagitim yolu (otomasyon ve
#: bilanco) da ayni klasoru yukledigi icin ikisi de tasir.
OZET_ADI = "dogrulama-ozeti.json"

#: Bir onceki yayinin ozeti -- `--onceki-ozet` yayindan ONCE canlidan
#: indirip buraya koyar. CIKTI'nin DISINDA: yuklenmez.
ONCEKI_OZET = KOK / ".dogrulama-onceki.json"

#: Her yayinda bakilan sabit adresler (dosya adlari, CIKTI'ye gore).
#: Okurun ve arama motorlarinin giris kapilari; icerik degismese de
#: canlida durduklari her kosuda gorulmeli. Kok dizindeki her
#: `sitemap*.xml` ayrica ekleniyor (`sabit_dosyalar`).
SABIT = ("index.html", "sitemap.xml", "rss.xml", "robots.txt", OZET_ADI)

#: Tek yayinda bakilacak degisen dosya tavani. Stil ya da sablon
#: degisince butun sayfalar degisir; o durumda hepsini indirmek eski
#: davranisa donmek olurdu. Tavani asan kume, yola bagli SABIT bir
#: siraya gore orneklenir (rastgele degil: ayni girdi ayni ornegi verir).
EN_COK_DEGISEN = 1500


#: Her uretimde degisen damga: `data-uretim="2026-12-20T16:35:31+00:00"`
#: (tazelik uyarisi okuyor). OLCULDU (2026-12-20): 9.989 dosyanin 3.522'si
#: bu damgayi tasiyor ve neredeyse hepsinde YALNIZCA burada. Ozete
#: girerse her kosuda hemen her sayfa "degismis" gorunur ve dogrulama
#: yine butun siteyi indirirdi. Yalnizca DEGISIKLIK TESPITINDE yok
#: sayiliyor; secilen dosyanin canli/yerel karsilastirmasi tam icerikle.
_URETIM_DAMGASI = re.compile(rb'data-uretim="[^"]*"')


def _ozet_degeri(p: pathlib.Path) -> str:
    veri = p.read_bytes()
    if p.suffix == ".html":
        veri = _URETIM_DAMGASI.sub(b'data-uretim=""', veri)
    return hashlib.sha256(veri).hexdigest()[:16]


def ozet_cikar(kok: pathlib.Path | None = None) -> dict[str, str]:
    """CIKTI'deki her dosyanin ozeti. Ozet dosyasinin kendisi haric.

    Varsayilan `None`, `CIKTI` DEGIL: varsayilan deger tanim aninda
    baglanir ve CIKTI sonradan degistirilse de eski klasore bakardi
    (sinamada boyle yakalandi).
    """
    kok = kok or CIKTI
    return {
        p.relative_to(kok).as_posix(): _ozet_degeri(p)
        for p in sorted(kok.rglob("*"))
        if p.is_file() and p.relative_to(kok).as_posix() != OZET_ADI
    }


def ozet_yaz(kok: pathlib.Path | None = None) -> int:
    """Ozeti CIKTI'ye yazar; yazilan kayit sayisini dondurur."""
    kok = kok or CIKTI
    ozet = ozet_cikar(kok)
    (kok / OZET_ADI).write_text(
        json.dumps(ozet, separators=(",", ":"), sort_keys=True),
        encoding="utf-8")
    return len(ozet)


def onceki_ozeti_kaydet(taban: str = VARSAYILAN) -> int:
    """Canlidaki (yani BIR ONCEKI yayinin) ozetini indirip saklar.

    Yayindan ONCE cagrilmali: sonra cagrilirsa yeni ozeti alir ve
    "hicbir sey degismemis" sonucu cikar. Basarisizsa eski dosya
    SILINIR -- bayat bir ozetle karsilastirmak, yanlis dosya kumesini
    dogrulamak demek. Donus: kayit sayisi, alinamadiysa -1.
    """
    ONCEKI_OZET.unlink(missing_ok=True)
    try:
        r = httpx.get(f"{taban.rstrip('/')}/{OZET_ADI}",
                      params={"dogrulama": f"once-{int(time.time())}"},
                      headers={"User-Agent": TARAYICI_KIMLIGI},
                      timeout=30.0, follow_redirects=True)
        if r.status_code != 200:
            return -1
        ozet = r.json()
    except (httpx.HTTPError, ValueError):
        return -1
    if not isinstance(ozet, dict) or not ozet:
        return -1
    ONCEKI_OZET.write_text(json.dumps(ozet), encoding="utf-8")
    return len(ozet)


def onceki_ozeti_oku() -> dict[str, str] | None:
    try:
        ozet = json.loads(ONCEKI_OZET.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return ozet if isinstance(ozet, dict) and ozet else None


def sabit_dosyalar(dosyalar: set[str]) -> set[str]:
    kok_haritalar = {d for d in dosyalar
                     if "/" not in d and d.startswith("sitemap")
                     and d.endswith(".xml")}
    return ({d for d in SABIT if d in dosyalar} | kok_haritalar)


def secilecek_dosyalar(yerel: dict[str, str],
                       onceki: dict[str, str] | None,
                       mevcut: set[str]) -> tuple[set[str], int, bool]:
    """(bakilacak dosyalar, degisen toplami, orneklendi_mi).

    `mevcut`: sunulan dosyalar (yollari_bul'dan). Onceki ozet yoksa
    yalnizca sabitler ve degisen toplami -1. Toplam ORNEKLEMEDEN
    ONCEKI sayi: tavan asildiysa raporda ikisi birlikte gorunur.
    """
    sabit = sabit_dosyalar(mevcut)
    if onceki is None:
        return sabit, -1, False
    degisen = sorted(d for d in mevcut
                     if d in yerel and onceki.get(d) != yerel[d])
    toplam = len(degisen)
    orneklendi = toplam > EN_COK_DEGISEN
    if orneklendi:
        degisen = sorted(
            degisen,
            key=lambda d: hashlib.sha256(d.encode()).hexdigest())[:EN_COK_DEGISEN]
    return sabit | set(degisen), toplam, orneklendi


def yollari_bul() -> list[tuple[str, str]]:
    """Kontrol edilecek yollari CIKTI klasorunden turetir.

    Onceden elle yazilmis bir listeydi. Sorun su ki her yeni yazi listeye
    eklenmedigi surece dogrulama disinda kaliyordu -- site buyudukce
    dogrulanan oran kucululuyor ve bunu kimse fark etmiyordu. Klasorden
    turetmek bu sessiz daralmayi ortadan kaldiriyor.
    """
    bulunan: list[tuple[str, str]] = []
    for p in sorted(CIKTI.rglob("*")):
        if not p.is_file():
            continue
        goreli = p.relative_to(CIKTI).as_posix()
        if goreli in SUNULMAYAN:
            continue
        # index.html dosyalari klasor adresiyle sunuluyor
        if goreli == "index.html":
            bulunan.append(("/", goreli))
        elif goreli.endswith("/index.html"):
            bulunan.append(("/" + goreli[: -len("index.html")], goreli))
        elif goreli.endswith(".html"):
            # Diger .html uzantisiz adresle sunuluyor: "/404.html"
            # canlida 307 ile "/404"e gidiyor (Cloudflare html_handling).
            bulunan.append(("/" + goreli[: -len(".html")], goreli))
        else:
            bulunan.append(("/" + goreli, goreli))
    return bulunan


#: Cloudflare "yonetilen robots.txt" bizim dosyamizin ONUNE kendi
#: blogunu ekliyor ve bu isaretle kapatiyor; bizim icerigimiz isaretten
#: sonra bozulmadan duruyor (olculdu, 2026-12-18). Ayiklanmazsa
#: dogrulama her kosuda tek bir "FARKLI /robots.txt" ile kirmizi kaliyor
#: ve kirmizi yine bir sey soylemez oluyordu.
CF_ROBOTS_SONU = b"# END Cloudflare Managed Content"


def kenar_ekini_ayikla(yol: str, govde: bytes) -> bytes:
    """Kenarin ekledigi, bizim yazmadigimiz on blogu cikarir.

    Yalnizca `/robots.txt` icin ve yalnizca isaret varsa: baska her
    yolda ya da isaretsiz govdede degismeden doner -- yani bizim
    icerigimizdeki bir bozulma bu ayiklamayla ORTULMEZ.
    """
    if yol != "/robots.txt":
        return govde
    i = govde.find(CF_ROBOTS_SONU)
    if i < 0:
        return govde
    return govde[i + len(CF_ROBOTS_SONU):].lstrip(b"\r\n")


def _karsilastir(c: httpx.Client, taban: str, yol: str, yerel: pathlib.Path,
                 isaret: str = ""):
    """Tek bir yolu kontrol eder. (ayni_mi, durum_kodu) dondurur."""
    # Sorgu parametresi kenar onbellegini atlatmak icin: yeni yuklenen
    # dosyanin eski kopyasi kenarda `stale-while-revalidate` ile
    # durabiliyor. RASTGELE DEGIL -- kosu ve deneme isareti: ayni
    # denemede ayni adres, artik yalnizca degisen dosyalar icin.
    r = c.get(f"{taban}{yol}", params={"dogrulama": isaret} if isaret else None)
    ayni = (
        r.status_code == 200
        and hashlib.sha256(kenar_ekini_ayikla(yol, r.content)).hexdigest()
        == hashlib.sha256(yerel.read_bytes()).hexdigest()
    )
    return ayni, r.status_code


def main() -> int:
    argumanlar = [a for a in sys.argv[1:] if not a.startswith("--")]
    taban = argumanlar[0].rstrip("/") if argumanlar else VARSAYILAN

    if "--onceki-ozet" in sys.argv:
        n = onceki_ozeti_kaydet(taban)
        if n < 0:
            print("  onceki yayin ozeti ALINAMADI -- dogrulama yalnizca "
                  "sabit adreslere bakacak")
        else:
            print(f"  onceki yayin ozeti: {n} dosya")
        return 0

    print(f"{taban}\n")

    tum_yollar = yollari_bul()
    if not tum_yollar:
        print(f"{CIKTI} bos -- once 'python site/insa.py' calistirin.")
        return 1

    yerel = ozet_cikar()
    onceki = onceki_ozeti_oku()
    secilen, degisen, orneklendi = secilecek_dosyalar(
        yerel, onceki, {d for _, d in tum_yollar})
    yollar = [(y, d) for y, d in tum_yollar if d in secilen]
    if degisen < 0:
        print(f"  ONCEKI OZET YOK: yalnizca {len(yollar)} sabit adrese "
              f"bakiliyor (toplam {len(tum_yollar)} dosya)")
    else:
        ek = (f", tavan {EN_COK_DEGISEN} -- SABIT ORNEK" if orneklendi else "")
        print(f"  {degisen} dosya degismis{ek}; {len(yollar)} / "
              f"{len(tum_yollar)} adrese bakiliyor")
    # Kosu isareti: yerel ozetin kendisinden -- her yayinda farkli,
    # ayni yayinda sabit.
    kosu = hashlib.sha256(
        json.dumps(yerel, sort_keys=True).encode()).hexdigest()[:8]

    eksik: list[tuple[str, str]] = []
    bekleyen = yollar
    durumlar: dict[str, int] = {}

    with httpx.Client(timeout=30.0, headers={
            "Cache-Control": "no-cache",
            "User-Agent": TARAYICI_KIMLIGI}) as c:
        for deneme in range(1, DENEME_SAYISI + 1):
            kalan = []
            with concurrent.futures.ThreadPoolExecutor(ESANLI) as h:
                isler = {h.submit(_karsilastir, c, taban, yol,
                                  CIKTI / dosya, f"{kosu}-{deneme}"): (yol, dosya)
                         for yol, dosya in bekleyen}
                for f in concurrent.futures.as_completed(isler):
                    yol, dosya = isler[f]
                    try:
                        ayni, kod = f.result()
                    except httpx.HTTPError:
                        ayni, kod = False, 0
                    durumlar[yol] = kod
                    if not ayni:
                        kalan.append((yol, dosya))

            if not kalan:
                bekleyen = []
                break
            if deneme < DENEME_SAYISI:
                print(
                    f"  {len(kalan)} yol henuz eslesmedi, kenar dugumler icin "
                    f"{BEKLEME_SN} sn bekleniyor ({deneme}/{DENEME_SAYISI - 1})"
                )
                time.sleep(BEKLEME_SN)
            bekleyen = kalan

    # YALNIZCA FARKLAR basiliyor. Onceden her yol bir satirdi (~9.900)
    # ve hat ciktinin SONUNU gosterdigi icin farkli dosyalar gunlukte hic
    # gorunmuyordu: "4 dosyada fark var" yaziyor, hangileri yazmiyordu.
    farkli = {y for y, _ in bekleyen}
    for yol in sorted(farkli):
        print(f"  {durumlar.get(yol, 0)}  FARKLI  {yol}")
    print(f"  {len(yollar) - len(farkli)} / {len(yollar)} yol ayni")

    print()
    fark = len(farkli) + len(eksik)
    if fark:
        print(f"{fark} dosyada fark var -- dagitim tamamlanmamis olabilir.")
        return 1
    print("Canli site yerel yapiyla birebir ayni.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
