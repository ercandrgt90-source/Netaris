"""Statik site ureteci.

    site/icerik/*.md  ->  site/cikti/**/index.html

Calistirmak icin:
    python insa.py            # siteyi uret
    python insa.py --sun      # uret ve yerel sunucuda ac (http://localhost:8000)

Tasarim notlari
---------------
* **Harici bagimlilik yok.** Yazi tipleri sistemden, CSS tek dosya, JavaScript
  yok. Sayfa hizli acilir; ucuncu parti istegi olmadigi icin KVKK/GDPR
  tarafinda cerez/izleyici sorunu cikmaz.

* **URL yapisi WordPress'e tasinabilir.** /analiz/<slug>/ bicimi hem statik
  hem WordPress'te ayni sekilde kurulabilir. Faz 2'de CMS'e gecilirse
  adresler korunur, SEO otoritesi yanmaz.

* **Kurgusal icerik isaretlenir.** Frontmatter'da `kurgusal: evet` varsa
  sayfada uyari bandi cikar. Ornek icerigin gercek analiz gibi gorunmesi
  kabul edilemez.
"""

from __future__ import annotations

import anasayfa_secim
import argparse
import hashlib
from functools import lru_cache
import html

#: Jinja ile birlikte geliyor; `bolumle` suzgeci islenmis HTML
#: donduruyor ve sablonda yeniden kacislanmamali.
import markupsafe
import json
import os
import pathlib
import re
import shutil
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import markdown
from jinja2 import Environment, FileSystemLoader, select_autoescape

import grafik
import amblem as _amblem
import mobil_besleme
import tema_belirtec


#: Gercek sirket logolari -- kamu mali, Commons'tan.
#: Bir kez okunuyor; yoksa bos sozluk ve her sirket uretilmis amblemle
#: kaliyor. Kayit dosyasi olmadan da insa CALISMALI.
#: Elle onaylanmis logo kodlari -- kaynak `haber_botu/kaynak/logo.py`.
#: Iki yerde tutmamak icin ORADAN okunuyor; okunamazsa bos kume ve
#: her sirket uretilmis amblemle kaliyor (guvenli taraf).
def _onayli_logolar() -> frozenset:
    try:
        import sys as _s
        _s.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent
                              / "haber_botu"))
        from kaynak.logo import ONAYLI
        return ONAYLI
    except Exception:
        return frozenset()


_ONAYLI_LOGO = _onayli_logolar()


def _logo_diskte(yol: str) -> bool:
    """`/statik/logo/x.svg` diskte gercekten var mi?"""
    ad = (yol or "").rsplit("/", 1)[-1]
    return bool(ad) and (STATIK / "logo" / ad).exists()


def _logo_kayit() -> dict:
    global __LOGO
    try:
        return __LOGO
    except NameError:
        pass
    yol = (pathlib.Path(__file__).resolve().parent.parent
           / "haber_botu" / "kaynak" / "logo_kayit.json")
    try:
        __LOGO = json.loads(yol.read_text(encoding="utf-8"))
    except Exception:
        __LOGO = {}
    return __LOGO


#: Dosyaya yazilmis amblemler -- icerik ozetine gore tekillestiriliyor.
_AMBLEM_DOSYA: dict[str, str] = {}


#: Bu kurulumun ani -- TEK KAYNAK.
#:
#: Once yalnizca `site_istatistigi()` icinde, kurulumun SONUNDA
#: hesaplaniyordu. Sayfalar ondan once yaziliyor, yani sayfadaki an ile
#: istatistikteki an ayri iki olcum olurdu. Tek degisken ikisini de
#: besliyor.
URETIM_ANI = datetime.now(timezone.utc).isoformat(timespec="seconds")

#: Okura "veri akisi durdu" denmeden once beklenecek saat.
#:
#: NEDEN 12. Haber hatti hafta ici yarim saatte bir, gece ve hafta sonu
#: saatte bir kosuyor -- yani normal isleyiste sayfa EN COT bir saat
#: geride kalir. On iki saat, hangi gun olursa olsun ACIKCA anormal;
#: hafta sonu ya da gece sessizligiyle karistirilamaz.
#:
#: Nobetci esigi (1,5 saat) BILEREK farkli: o, makineye "tetikle" diyor
#: ve yanlis alarmi ucuz. Bu ise OKURA gorunuyor; gereksiz cikan bir
#: uyari, gercek olanini da inandiriciliktan dusurur.
BAYAT_UYARI_SAAT = 12


def _yuz_kapsam_denetimi() -> None:
    """Basilan her karakter, yazi tiplerinin kapsadigi aralikta mi.

    NEDEN INSA ANINDA, SINAMADA DEGIL
    ---------------------------------
    Sinamalar CI'da insadan ONCE kosuyor ve `site/cikti/` depoda
    tutulmuyor; yani bir sinama bu soruyu soramaz -- bakacagi sayfa
    henuz yok. Soru ancak sayfalar uretildikten sonra anlamli.

    NE YAKALIYOR
    ------------
    Yazi tipleri Unicode bloklarina gore kesildi (bkz.
    `site/yuz_kes.py`). Kapsam disinda bir karakter basilirsa sayfa
    KIRILMAZ: tarayici o tek harfi yedek yazi tipiyle cizer. Kelimenin
    ortasinda yuz degisir, kimse sebebini anlamaz ve kimse bildirmez.
    Tam da sessiz kaldigi icin olculmesi gerekiyor.

    Bulgu insayi DURDURMUYOR. Yarin Yunanca bir sembol ya da bir emoji
    iceren tek bir haber yuzunden butun yayinin durmasi, kusurdan
    buyuk bir zarar olurdu. Ekrana yaziliyor; karar insana kaliyor.
    """
    kapsam_yolu = STATIK / "yuz" / "kapsam.json"
    if not kapsam_yolu.exists():
        print("  yazi tipi kapsami: kapsam.json yok, denetim ATLANDI")
        return
    try:
        araliklar = [tuple(x) for x in
                     json.loads(kapsam_yolu.read_text(encoding="utf-8"))
                     ["araliklar"]]
    except (ValueError, KeyError, OSError) as hata:
        print(f"  yazi tipi kapsami: kapsam.json okunamadi ({hata})")
        return

    kapsanan = set()
    for bas, son in araliklar:
        kapsanan.update(range(bas, son + 1))

    # Etiketler, betikler ve stil bloklari HARIC: oralardaki metin
    # okura cizilmiyor. Ayrica kacis dizileri (&nbsp; gibi) coz.
    # DESEN BIR KEZ BOZULDU, SESSIZCE.
    #
    # Kaynakta uzun sure su yaziyordu (gorunmez hali):
    #
    #     r"<(script|style)\x08.*?</\x01>|<[^>]+>"
    #
    # Yazilmak istenen `\b` (kelime siniri) ve `\1`
    # (geri basvuru) idi; ikisi de yazim sirasinda GERCEK denetim
    # karakterine (0x08 ve 0x01) donmustu. Sonuc: ilk secenek HICBIR
    # zaman eslesmedi, yani betik ve stil bloklarinin ICERIGI
    # metne karisti ve okura cizilmeyen karakterler "kapsam disi"
    # diye raporlandi. Kod dogru GORUNUYORDU.
    #
    # Ayni tuzak bu depoda birkac kez isledi; bkz. `test_kacis.py`,
    # artik butun kaynak dosyalari denetim karakterine karsi
    # taraniyor ve boylesi bir desen bir daha sessizce giremiyor.
    etiket = re.compile(r"<(script|style)\b.*?</\1>|<[^>]+>", re.S | re.I)
    disarida: dict[str, int] = {}
    ornek: dict[str, str] = {}
    for sayfa in CIKTI.rglob("*.html"):
        metin = html.unescape(etiket.sub(" ", sayfa.read_text(
            encoding="utf-8", errors="replace")))
        for karakter in set(metin):
            kod = ord(karakter)
            if kod in kapsanan or karakter.isspace():
                continue
            disarida[karakter] = disarida.get(karakter, 0) + 1
            ornek.setdefault(karakter, str(sayfa.relative_to(CIKTI)))

    # BULGULAR IKIYE AYRILIYOR -- yoksa rapor gurultuye doner.
    #
    # Ilk kosuda 22 karakter cikti. Yedisi SEMBOLDU (gezinme ikonlari
    # ve yildizlar, 1959 ve 869 sayfada) ve duzeltilebilirdi: SVG'ye
    # cevrildiler. Geri kalani Rusca, Cince ve Vietnamca METINDI --
    # haberin kendi icerigi.
    #
    # Ikisini ayni listede birakmak en kotu secenekti: her insada
    # degismeyen 15 satirlik bir uyari basilir, birkac gun sonra
    # kimse bakmaz, ve ICINE DUSEN gercek bir bulgu da gorulmezdi.
    # Okunmayan bir rapor, olmayan rapordan beterdir -- "bakiyoruz"
    # hissi verir.
    #
    # AYRIM HARF / SEMBOL uzerinden: Latin disi bir HARF, hicbir Latin
    # yazi tipiyle kapatilamaz ve yedek yuz dogru davranistir. Harf
    # OLMAYAN bir isaret ise neredeyse her zaman arayuz susudur ve
    # SVG'ye cevrilmelidir.
    # EMOJI de BEKLENEN tarafta. Hicbir METIN yazi tipi emoji
    # tasimaz; onlari isletim sisteminin kendi emoji yuzu cizer ve
    # dogru davranis budur. Haber metninde gecen bir bayrak ya da
    # kamera isareti, duzeltilecek bir sey degil.
    def _emoji(k: str) -> bool:
        kod = ord(k)
        return (0x1F000 <= kod <= 0x1FAFF      # emoji blogu
                or 0x1F1E6 <= kod <= 0x1F1FF   # bayrak harfleri
                or 0x2600 <= kod <= 0x27BF     # cesitli semboller/dingbat
                or kod in (0xFE0F, 0x200D, 0x20E3))

    harfler = {k: v for k, v in disarida.items()
               if k.isalpha() or _emoji(k)}
    isaretler = {k: v for k, v in disarida.items()
                 if not k.isalpha() and not _emoji(k)}

    if isaretler:
        print(f"  YAZI TIPI KAPSAMI: {len(isaretler)} ISARET yedek yuze"
              f" dusuyor -- SVG'ye cevrilmeli:")
        for karakter, kac in sorted(isaretler.items(), key=lambda t: -t[1]):
            print(f"    U+{ord(karakter):04X} {karakter!r} {kac} sayfa"
                  f"   ornek: {ornek[karakter]}")
    if harfler:
        # Hangi yazi sistemi oldugu, tek tek harf listesinden daha
        # bilgilendirici: "17 sayfada Kiril" okunur, "й и р К Д Ю" degil.
        import unicodedata as _ud
        sistemler: dict[str, int] = {}
        for karakter, kac in harfler.items():
            ad = _ud.name(karakter, "BILINMEYEN").split(" ")[0]
            sistemler[ad] = max(sistemler.get(ad, 0), kac)
        ozet = ", ".join(f"{a.lower()} ({n} sayfa)"
                         for a, n in sorted(sistemler.items(),
                                            key=lambda t: -t[1]))
        print(f"  yazi tipi kapsami: {len(harfler)} Latin disi"
              f" harf/emoji -- yedek yuzle ciziliyor, BEKLENEN: {ozet}")
    if not isaretler and not harfler:
        print(f"  yazi tipi kapsami: temiz ({len(kapsanan)} kod nokta)")


#: Bilanco nobetci defteri -- hattin KALP ATISI buradan okunuyor.
BILANCO_NOBET = (pathlib.Path(__file__).resolve().parent.parent
                 / "haber_botu" / "kaynak" / "bilanco_nobet.json")


def bilanco_nobet_ozeti() -> dict:
    """Bilanco hattinin son BAKIS ani ve pencere durumu.

    NEDEN `istatistik.json` ICINE
    ----------------------------
    Worker nobetcisi bu dosyayi ZATEN cekiyor (`icerikYasiSaat`).
    Bilanco icin ikinci bir uc ya da ikinci bir istek eklemek,
    ayni bilgiyi ikinci bir yoldan tasimak olurdu; alan eklemek
    hicbir maliyet getirmiyor.

    NEDEN "URETIM" DEGIL "BAKIS"
    ---------------------------
    Olculdu (2026-12-16): bilanco hatti 2026-12-04'ten beri HIC
    kosmamisti -- 12 gun. Haber akisi ayni aralikta gunde ~35 kez
    kostu, cunku onu Worker `repository_dispatch` ile tetikliyor;
    bilancoyu tetikleyen kimse yoktu.

    Olcut "son bilanco sayfasi ne zaman uretildi" OLAMAZ: bildirim
    sezonu disinda uretilecek sayfa yoktur ve mesru bir sifir
    kusur sayilirsa nobetci bosuna tetikler durur. Dogru soru
    "hat en son NE ZAMAN BAKTI": bakmak sirket basina tek istek ve
    her zaman anlamli.

    Dosya yoksa ya da bozuksa alan HIC EKLENMIYOR -- "bilinmiyor"
    ile "bayat" ayri seyler; Worker alani goremezse TETIKLEMIYOR.
    """
    try:
        g = json.loads(BILANCO_NOBET.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(g, dict):
        return {}
    bakis = g.get("son_bakis") or g.get("acilis_ani")
    if not isinstance(bakis, str) or not bakis:
        return {}
    return {"bilanco_bakis": bakis, "bilanco_acik": bool(g.get("acik"))}


def site_istatistigi() -> None:
    """Site geneli sayilari `cikti/statik/istatistik.json`a yazar.

    NEDEN DERLEME ANINDA
    --------------------
    Panel D1'den besleniyor ve D1 yalnizca UYELIK verisini goruyor:
    goruntulenme, begeni, uye, senaryo. Icerik sayilari ise
    `netaris.db` icinde ve Worker o dosyayi HIC GORMUYOR.

    Kullanicinin sorunu su: panelde dort kisisel sayac var ve uc tanesi
    sifir (olculdu 2026-08-24: bes uyenin en yuksegi 1 senaryo, 2
    begeni). Dort sifir bir gosterge tablosu gibi gorunmuyor -- duzeni
    ne kadar iyi olursa olsun.

    Oysa sitenin GERCEK sayilari buyuk: 5.786 toplanan haber, 1.277
    yayimlanan, 461 analiz, 6.464 gosterge gozlemi. Bunlar yonetici
    icin "senin 1 senaryon"dan kat kat degerli ve ZATEN VARLAR --
    yalnizca panelin gorebilecegi yerde degillerdi.

    Statik dosya secildi, yeni bir uc degil: sayi gunde birkac kez
    degisiyor ve sayfa zaten her uretimde yeniden yaziliyor. Canli bir
    uc, hicbir tazelik kazandirmadan bir bagimlilik daha eklerdi.
    """
    if _beyin is None:
        return
    try:
        with _beyin.baglan() as b:
            def say(sorgu: str) -> int:
                try:
                    return int(b.execute(sorgu).fetchone()[0])
                except Exception:
                    return 0
            veri = {
                "haber_toplanan": say("select count(*) from haber"),
                "haber_yayimlanan":
                    say("select count(*) from haber where yayimlandi=1"),
                "analiz": len(list((KOK / "icerik" / "analizler").glob("*.md"))),
                "gosterge": say("select count(*) from gosterge"),
                "varlik": say("select count(*) from varlik"),
                "ai_yorum": say("select count(*) from ai_yorum"),
                "olay": say("select count(*) from olay"),
                "sayfa": len(list((CIKTI).rglob("index.html"))),
                "uretim": URETIM_ANI,
                **bilanco_nobet_ozeti(),
            }
    except Exception:
        return
    hedef = CIKTI / "statik" / "istatistik.json"
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")


def amblem_dosyasi(svg: str) -> str:
    """Saf SVG amblemi dosyaya yazar, adresini doner. Degilse bos.

    NEDEN DOSYA -- ONCEKI KARAR OLCUMLE DEGISTI
    -------------------------------------------
    `amblem.py` belgesi "384 ayri dosya uretmek, hicbir sey
    kazandirmadan depoyu sisirirdi" diyordu. Olcum bunun aksini
    gosterdi (2026-08-24):

        /bilancolar/  530 KB HTML  ->  166 KB'i satir ici amblem (%31)
        /arastirmalar/ 516 KB      ->  benzer

    Yani "hicbir sey kazandirmiyor" degil, TEK SAYFADA 166 KB.
    Ustelik bedel yalnizca bayt degil IS: tarayici 184 ayri SVG'yi
    ayristirip DOM'a ekliyor.

    Belgedeki ikinci gerekce -- "`currentColor` ve tema degiskenleri
    calisiyor" -- bu uretim icin GECERLI DEGIL: `amblem()` ciktisi
    sabit onaltilik renkler tasiyor, CSS degiskeni ve sinif bagimliligi
    YOK (olculdu). Dis dosya olarak gorunumu birebir ayni.

    YALNIZCA LISTE KARTLARINDA KULLANILIYOR. Detay sayfasinda tek
    amblem var ve orada satir ici kalmasi dogru: ek istek yapmadan
    ilk boyamada hazir oluyor. Kazanc kalabalikta.

    `logolu()` ciktisi DISARIDA: o saf SVG degil, sayfa CSS'iyle
    biçimlenen bir `<div>` sarmalayici (`.amblem-logo`, `.amblem-yazi`).
    Dosyaya yazilsa stilini kaybederdi.
    """
    if not svg or not svg.lstrip().startswith("<svg"):
        return ""
    ozet = hashlib.sha1(svg.encode("utf-8")).hexdigest()[:12]
    varsa = _AMBLEM_DOSYA.get(ozet)
    if varsa:
        return varsa
    klasor = CIKTI / "statik" / "amblem"
    klasor.mkdir(parents=True, exist_ok=True)
    (klasor / f"{ozet}.svg").write_text(svg, encoding="utf-8")
    yol = f"/statik/amblem/{ozet}.svg"
    _AMBLEM_DOSYA[ozet] = yol
    return yol


def sirket_gorseli(kod: str, sirket: str, sektor: str, donem: str) -> str:
    """Once GERCEK LOGO, yoksa uretilmis amblem.

    Sira bilincli: gercek isaret, uretilmis isaretten once gelir --
    ayni oncelik fotograf ve kavram cizimi arasinda da gecerli.
    """
    kd = (kod or "").strip().upper()
    # YALNIZCA ELLE ONAYLANMIS LOGOLAR.
    # Otomatik esleme uc kat suzgecten sonra bile yanlis logo
    # uretiyordu (bkz. `kaynak/logo.ONAYLI`). Yanlis logo, alakasiz
    # fotograftan daha kotudur: okur onu sirketin kendi isareti sanar.
    if kd not in _ONAYLI_LOGO:
        return _amblem.amblem(kod, sirket, sektor, donem)
    k = (_logo_kayit().get(kd) or {})
    # KAYIT DEFTERI DEGIL, DISK BELIRLIYOR.
    #
    # Olculdu (2026-08-27): `logo_kayit.json` 15 logo listeliyordu ama
    # `site/statik/logo/` icinde 13 dosya vardi. Eksik ikisi
    # (`forte.svg`, `fzlgy.png`) sekiz sayfada KIRIK GORSEL olarak
    # basiliyordu -- kirik resim simgesi, sirketin isareti yerine.
    #
    # Kayit dosyaya YAZILDIGINDA guncelleniyor; dosya sonradan
    # kaybolursa (basarisiz indirme, temizlik, depoya girmemis dosya)
    # kaydi kimse duzeltmiyor. Yani defter dogru olmayabilir.
    #
    # Ayni ilke bu dosyada zaten iki yerde uygulaniyor: `_boy_foto`
    # ve kavram gorselleri "yalnizca diskte hazir olani" okuyor.
    # Logo yolu bunun disinda kalmisti.
    #
    # Dusus zararsiz: amblem her zaman uretilebiliyor, yani logo
    # bulunamayan sirket gorselsiz kalmiyor.
    if k.get("yol") and _logo_diskte(k["yol"]):
        return _amblem.logolu(k["yol"], kod, sirket, sektor, donem)
    return _amblem.amblem(kod, sirket, sektor, donem)
import gorsel
import kivilcim
# Uretilen kavram gorselleri. Site YALNIZCA diskte hazir olani okuyor;
# uretim ayri bir adimda (`haber_botu/kaynak/gorsel_uret.py`) yapiliyor
# ki hicbir cizim goz onunden gecmeden yayina cikmasin.
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "haber_botu"))
try:
    from kaynak import gorsel_uret
except ImportError:      # kavram cizimi olmadan da site kurulur
    gorsel_uret = None
import piyasa_kutusu
import takvim_gerceklesen

# Arastirma dosyasi motoru haber_botu/analiz altinda; site buradan
# YALNIZCA OKUYOR (depoya salt-okunur baglaniyor).
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent
                       / "haber_botu" / "analiz"))
try:
    import dosya as _dosya
except ImportError:
    _dosya = None
try:
    import varlik as _varlik
except ImportError:
    _varlik = None
try:
    import baglam as _baglam
except ImportError:
    _baglam = None
try:
    import tazelik as _tazelik
except ImportError:
    _tazelik = None
try:
    import olay_grubu as _olay_grubu
except ImportError:      # olay sayfalari uretilmez, site kurulur
    _olay_grubu = None
try:
    import yerel_etki as _yerel_etki
except ImportError:
    _yerel_etki = None

# Depo. Site buraya YAZIYOR (yalnizca iki alan: haberin gercek adresi ve
# varlik baglari) -- ikisi de ancak site kurulurken belli oluyor.
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "haber_botu"))
try:
    import beyin as _beyin
except ImportError:      # depo yoksa site varlik indeksi olmadan kurulur
    _beyin = None

# Fotograf havuzu ve konu siniflandirici haber hattinda yasiyor. Buradan
# YALNIZCA OKUNUYOR -- `Kayit()` var olan defteri aciyor, indirme yapmaz.
# Site uretimi sirasinda ag istegi olmamali: hat coktugunde site yine
# kurulabilmeli.
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent
                       / "haber_botu" / "kaynak"))
try:
    import besleme as _besleme
    import foto as _foto
except ImportError:      # haber_botu yoksa site fotografsiz kurulur
    _besleme = None
    _foto = None

# Manset bicimi. `tazele()` uzun basliklari burada kisaltiyor -- kural
# degistiginde arsivin tamami kendiliginden yeniden hesaplaniyor.
try:
    import bicim as _bicim
except ImportError:
    _bicim = None

# Binlik ayraci: TEK KAYNAK `bicim.binlikli`. `bicim` yoksa ayni kural.
def _binlikli(d: float, b: int = 0) -> str:
    if _bicim is not None:
        return _bicim.binlikli(d, b)
    return (f"{d:,.{b}f}".replace(",", "\x00").replace(".", ",")
            .replace("\x00", "."))


# Veri basligi ("X Actual 181k (Forecast ...)") -- kayitli basliklar
# bugunku kurallarla yeniden kuruluyor; bkz. `tazele()`.
try:
    import veri_basligi as _vb
except ImportError:
    _vb = None

# Haber baglami (neden onemli / aktarim kanallari). Arsiv sayfalari
# yeniden uretilirken bu da yeniden hesaplaniyor -- bkz. `tazele()`.
try:
    import gundem_yorum as _yorum
except ImportError:
    _yorum = None

# Olay motoru. Senaryo bolumu YALNIZCA esigi gecen haberlerde aciliyor.
try:
    import olay as _olay
except ImportError:
    _olay = None

# Veri yayin takvimi + beklenti motoru. Ikisi de yoksa bolum basilmaz.
try:
    import yayin_takvimi as _yt
except ImportError:
    _yt = None
try:
    import beklenti as _beklenti
except ImportError:
    _beklenti = None

# Onem puani. Hangi haber one cikar, hangisi akista kalir.
try:
    import onem as _onem
except ImportError:
    _onem = None

# Veri aciklamasi hatti. Bu haberler seriden uretiliyor; konusu ve
# gerekcesi baslikten degil serinin tanimindan geliyor.
try:
    import takvim as _takvim
except ImportError:
    _takvim = None

#: Veri aciklamasi haberlerinin adres oneki (bkz. `takvim.Aciklama.adres`)
_VERI_ONEK = "netaris:veri/"

KOK = pathlib.Path(__file__).parent
ICERIK = KOK / "icerik"
SABLON = KOK / "sablonlar"
STATIK = KOK / "statik"
CIKTI = KOK / "cikti"


def css_kucult(dosya: pathlib.Path) -> None:
    """Yayimlanan CSS'ten yorumlari cikarir. KAYNAK DOSYAYA DOKUNMAZ.

    Olculdu: `stil.css` 95 KB ve bunun dortte biri yorum. Yorumlar
    kaynakta KALMALI -- her kuralin gerekcesi yazili ve o gerekceler
    bir siniftan digerini ayirt etmemi saglayan sey. Ama okura
    gitmeleri gereksiz: CSS render'i bloklar.

    Yalnizca YORUM ve GEREKSIZ BOSLUK cikariliyor. Secici birlestirme,
    renk kisaltma, birim yeniden yazma YOK -- kazanci kucuk, sessiz
    bozma riski buyuk.

    Dizge farkindaligi sart: `content: "/*"` gecerli CSS'tir ve naif bir
    yorum sokucu oradan baslayip dosyanin yarisini yutar. Ayni tuzaga
    olu-kural temizliginde dusmustum: secici metnine karisan bir
    yorumu virgulde bolunce KAPANMAMIS yorum kaldi ve sonrasindaki her
    sey yok oldu (`/*` 158, `*/` 157 diye olculdu).
    """
    ham = dosya.read_text(encoding="utf-8")
    # DIZGELER YER TUTUCUYA CEKILIYOR. Boslugu ezen regexler dizgenin
    # ICINE de girer: `content: ", "` -> `content:","` sayfada gorunen
    # ayraci degistirir. Ilk yazimda tam bunu yapiyordum.
    dizgeler: list[str] = []
    parcalar: list[str] = []
    i = 0
    n = len(ham)
    while i < n:
        c = ham[i]
        if c in "\"'":
            j = i + 1
            while j < n and ham[j] != c:
                j += 2 if ham[j] == "\\" else 1
            dizgeler.append(ham[i:j + 1])
            parcalar.append(f"\x00{len(dizgeler) - 1}\x00")
            i = j + 1
        elif ham.startswith("/*", i):
            k = ham.find("*/", i + 2)
            i = n if k < 0 else k + 2
        else:
            parcalar.append(c)
            i += 1
    yeni = "".join(parcalar)
    yeni = re.sub(r"[ \t]+", " ", yeni)
    yeni = re.sub(r"\s*([{};:,>])\s*", r"\1", yeni)
    yeni = re.sub(r";}", "}", yeni).strip()
    yeni = re.sub(r"\x00(\d+)\x00", lambda m: dizgeler[int(m[1])], yeni)

    # DOGRULAMA: kucultme sessizce bozarsa insa DURMALI. Yayimlanmis
    # bozuk bir stil dosyasi, kazandirdigi 10 KB'nin cok otesinde zarar.
    for ad, olc in (
        ("suslu parantez", lambda s: s.count("{") - s.count("}")),
        ("bildirim sayisi", lambda s: s.count(":")),
        ("kural sayisi", lambda s: s.count("{")),
    ):
        onceki = olc(re.sub(r"/\*.*?\*/", "", ham, flags=re.S))
        if ad == "suslu parantez":
            if olc(yeni) != 0 or onceki != 0:
                raise SystemExit(f"css_kucult: {ad} dengesizligi")
        elif olc(yeni) != onceki:
            raise SystemExit(
                f"css_kucult: {ad} {onceki} -> {olc(yeni)} degisti")
    dosya.write_text(yeni, encoding="utf-8")
    print(f"  stil.css {len(ham) / 1024:.0f} KB -> "
          f"{len(yeni.encode()) / 1024:.0f} KB")

# ---------------------------------------------------------------------------
# Site ayarlari
# ---------------------------------------------------------------------------

#: Sitenin KENDI adresi. Tek kaynak: kanonik baglantilar, `og:url`,
#: `sitemap.xml`, `robots.txt` ve RSS'in tamami buradan uretiliyor --
#: olculdu, yayimlanan ciktida 2402 yerde geciyor.
#:
#: NEDEN CEVRE DEGISKENI, NEDEN BU VARSAYILAN
#: ------------------------------------------
#: Burada `https://netaris.com` YAZILIYDU ve o alan adi HIC
#: cozumlenmiyordu (DNS `gaierror`). Yani site, arama motoruna
#: "asil surumum su adreste" diyor, o adreste ise hicbir sey yok.
#: Var olmayan bir alan adina kanonik vermek, sayfayi dizine
#: girdirmemenin en etkili yoludur -- sitenin gorunmezligi bir
#: eksiklik degil, ETKIN olarak yayimlanan bir talimatti.
#:
#: Varsayilan artik GERCEKTEN YAYIN YAPAN adres. Kusurlu ama dogru:
#: `*.workers.dev` Turk Telekom'un "Guvenli Internet" suzgeci
#: tarafindan engelleniyor (olculdu: TLS el sikismasi
#: `Via: 1.0 middlebox` ile kesiliyor ve engel sayfasina
#: yonlendiriliyor; ust alan adi `workers.dev` de ayni sekilde
#: engelli, yani icerigimizle ilgisi olmayan bir KATEGORI engeli).
#:
#: ALAN ADI BAGLANDI, VARSAYILAN GUNCELLENDI.
#:
#: Yukaridaki not "alan adi baglandiginda tek is bu" diyordu ve o adim
#: ATLANMISTI. Olculdu (2026-08-23): sitedeki HER SAYFANIN canonical,
#: og:url ve og:image adresi `workers.dev`i gosteriyordu -- 1.713
#: adres.
#:
#: Sonuclari:
#:   * Google netaris.net'i degil workers.dev'i asil adres sayiyordu;
#:     alan adina yazilan hicbir SEO degeri birikmiyordu.
#:   * Paylasilan her baglanti workers.dev acaiyordu.
#:   * Ve o alan adi bazi aglarda ENGELLI (bkz. yukaridaki not) --
#:     yani erisilemeyen bir adresi asil adres ilan ediyorduk.
#:
#: Hicbir hata gorunmuyordu: sayfalar uretiliyor, adresler gecerli,
#: site calisiyordu. Yalnizca YANLIS ALAN ADINI gosteriyordu.
#:
#: `NETARIS_ADRES` hala okunuyor -- onizleme dagitimlarinda baska bir
#: adres verilebilsin diye. Sonunda egik cizgi OLMAYACAK.
TABAN_ADRES = os.environ.get(
    "NETARIS_ADRES", "https://netaris.net").rstrip("/")

SITE = {
    "ad": "Netaris",
    # Marka adi TEK PARCA yaziliyor. Onceden "Net" ve "aris" iki ayri renkti;
    # kelimeyi ikiye bolunmus gosteriyordu. Renk gecisi artik kelimenin
    # tamamina uygulaniyor (stil.css .marka), yani ad bitisik okunuyor.
    "ad_html": '<span class="marka">Netaris</span>',
    "slogan": "Yapay zekâ destekli finans araştırma platformu",
    #: Telegram kanali -- TEK KAYNAK. Alt bilgi ve her yazi/analiz
    #: sonundaki davet satiri (`_telegram.html`) buradan okuyor; kanal
    #: degisirse yalnizca burasi degisir. Bos birakilirsa ikisi de
    #: basilmaz (kirik baglanti yerine hic baglanti).
    "telegram": "https://t.me/netarispiyasa",
    "telegram_ad": "Netaris Piyasa",
    #: Hero altindaki tek satirlik konumlandirma
    "hero_satirlar": (
        "Bilançoları okur.",
        "Merkez bankalarını takip eder.",
        "Makro verileri yorumlar.",
        "Küresel gelişmeleri ilişkilendirir.",
    ),
    # Ana sayfadaki giris metni. Arama sonuclarinda ve paylasim onizlemesinde
    # de bu gorunur, o yuzden tek yerde tutuluyor.
    "aciklama": (
        "Netaris; şirket bilançolarını, ekonomik verileri, merkez bankası "
        "kararlarını ve küresel gelişmeleri yapay zekâ destekli analiz "
        "motoruyla bir araya getirir. Her içerik; doğrulanmış veriler, resmî "
        "kaynaklar ve neden-sonuç ilişkileriyle hazırlanır. Amacımız yalnızca "
        "haber sunmak değil; yatırımcıların, araştırmacıların ve içerik "
        "üreticilerinin daha doğru kararlar almasını sağlayacak kapsamlı bir "
        "finansal bilgi ekosistemi oluşturmaktır."
    ),
    # Meta aciklama icin kisa surum -- arama sonucunda uzun metin kirpilir
    "meta_aciklama": (
        "Şirket bilançoları, ekonomik veriler ve küresel gelişmeler; "
        "doğrulanmış verilere ve neden-sonuç ilişkilerine dayanan analizlerle."
    ),
    "adres": TABAN_ADRES,
    "yil": datetime.now().year,
    "yasal_uyari": (
        "Bu içerik yalnızca bilgilendirme amaçlıdır, yatırım tavsiyesi "
        "değildir. Kullanılan veriler şirketin KAP'ta yayımlanan finansal "
        "tablolarından alınmıştır; hesaplamalar ve skor tarafımızca "
        "yapılmıştır. Bilanço Kalitesi Skoru finansal tabloların sağlığını "
        "ölçer; hissenin fiyatı, değerlemesi veya getirisi hakkında bir "
        "değerlendirme içermez."
    ),
}

AYLAR = [
    "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık",
]

#: Kategori sayfasinda, acikamanin ALTINA basilan not.
#:
#: NICIN ACIKLAMANIN ICINDE DEGIL: `kategori_aciklama` ayni zamanda
#: `<meta name="description">` ve JSON-LD aciklamasi. Oraya uzun bir
#: metin koymak arama sonucundaki ozeti kirptirir.
#:
#: NICIN SAYI YOK: "227 / 794" bugun dogru, bir ay sonra degil. Eskiyen
#: bir sayi, hic yazmamaktan kotudur -- okur onu guncel sanir.
KATEGORI_NOTU = {
    # KAPSAM SINIRI YAZILMALI.
    #
    # Olculdu (2026-10-21): sayfa "BIST sirketlerinin finansal
    # tablolari" diyor ve ustte "Tümü 227" yaziyor. BIST'te 794 sirket
    # var; okur bu sayfayi TAMAM sanabilir.
    #
    # Sebep bir eksiklik degil, bir KARAR: sektor siniflandirmasi
    # (stockanalysis.com) her BIST kodunu tasimiyor -- olculdu, AKCVR
    # kaynakta 404 donuyor. Sektoru bilinmeyen sirket "Diger" kovasina
    # ATILMIYOR, cunku yanlis sektore koymak sektor medyanini da
    # bozardi (bkz. `kaynak/sektor.py`).
    #
    # IKINCI SINIR: sektoru BILINEN her sirketin de sayfasi yok.
    # Olculdu (2026-10-21): nobetci 346 sirkette bildirim gormus, 227'si
    # yayimlanmis -- 122'si kuyrukta. Yalnizca ilk siniri yazmak,
    # okura "sektoru olan her sirket burada" dedirtirdi.
    #
    # Site bu ayrimi baska yerlerde zaten yaziyor ("Eksik bir grup,
    # lisanssiz bir gruptan iyidir"); burada da yazmali.
    "bilancolar":
        "Liste BIST'in tamamını kapsamaz; iki sınır var. Sektör "
        "sınıflandırması bulunmayan şirket hiçbir sektöre atanmıyor "
        "ve analiz edilmiyor — yanlış sektöre koymak sektör "
        "medyanını da bozardı. Bilançosunu yeni açıklamış şirketler "
        "ise sırayla işleniyor. Eksik bir liste, yanlış "
        "yerleştirilmiş bir şirketten iyidir.",
}

#: (slug, menu basligi, frontmatter kategorisi, sayfa aciklamasi)
#: Bos kategori sayfasi URETILMEZ -- tiklayinca bos sayfa cikan bir menu
#: sekmesi, o sekmenin hic olmamasindan kotudur.
KATEGORILER = (
    (
        "bilancolar", "Bilançolar", "Bilanço Analizi",
        "BIST şirketlerinin finansal tabloları. Her analizde oranlar ve "
        "sinyaller koddan hesaplanır; sektöre göre farklı motor çalışır.",
    ),
    (
        "makro", "Makro", "Makro",
        "Küresel göstergeler, faiz kararları ve emtia fiyatları; bunların "
        "Türkiye'ye hangi kanallardan geçtiği.",
    ),
    (
        "yorum", "Yorum", "Analist Yorumu",
        "İmzalı analist değerlendirmeleri. Otomatik analizlerimizden farklı "
        "olarak yorum, neden-sonuç ilişkisi ve gelecek senaryoları içerir; "
        "sorumluluk yazarına aittir.",
    ),
    (
        "teknik", "Teknik", "Teknik Görünüm",
        "Kripto varlıklar ve altın için hareketli ortalamalar, RSI, MACD, "
        "oynaklık ve fiyat seviyeleri. Göstergelerin durumu bildirilir; "
        "işlem önerisi içermez.",
    ),
)

#: Kaynak rozetlerinin acik adlari -- kisaltma tek basina anlam tasimayabilir
KAYNAK_ADLARI = {
    "KAP": "Kamuyu Aydınlatma Platformu",
    "FRED": "FRED — St. Louis Fed",
    "TCMB": "Türkiye Cumhuriyet Merkez Bankası",
    "ECB": "Avrupa Merkez Bankası",
    "TUIK": "Türkiye İstatistik Kurumu",
}

# Turkce harfleri URL'de guvenli karsiliklarina cevir. unicodedata tek
# basina "ı" harfini dogru cozmez, bu yuzden elle esleme yapiyoruz.
_SLUG_ESLEME = str.maketrans(
    {
        "ı": "i", "İ": "i", "I": "i",
        "ş": "s", "Ş": "s",
        "ğ": "g", "Ğ": "g",
        "ü": "u", "Ü": "u",
        "ö": "o", "Ö": "o",
        "ç": "c", "Ç": "c",
        "â": "a", "î": "i", "û": "u",
    }
)


#: ADRESI DEGISEN SAYFALAR -- (eski, yeni). `_redirects` ile 301.
#:
#: Olculdu (2026-09-14): ticari bir kaynagin anahtar kelime yigilmis
#: basligindan 214 karakterlik bir slug uretildi. Cikti yolu
#: `site/cikti/analiz/<slug>/index.html` Windows'un 260 karakterlik
#: yol sinirini asiyor ve SITE YERELDE HIC KURULAMIYORDU; `git pull`
#: da "Filename too long" ile dusuyordu. Yani depo Windows'ta
#: kullanilamaz hale gelmisti.
#:
#: Slug kisaltildi. Sayfa yayimlanmis oldugu icin eski adres silinmiyor,
#: yenisine yonlendiriliyor -- disaridan gelen bag kirilmasin.
#: Tekrar temizliginin biraktigi "eski adres -> kalan adres" haritasi.
#: `haber_botu/tekrar_temizle.py` yaziyor, `_redirects` okuyor.
YONLENDIRME = KOK / "site" / "yonlendirme.json"

ESKI_ADRESLER = (
    ("/analiz/piyasa-tepkisi-eylul-ayi-kira-artis-orani-hesaplama-2026-eylul-ayi-kira-artis-orani-belli-oldu-eylul-kira-zammi-ne-kadar-gozler-tuik-te-iste-tuik-aciklamasina-gore-tefe-tufe-ve-kira-artis-orani-hesaplama-2026-09-14/",
     "/analiz/piyasa-tepkisi-eylul-ayi-kira-artis-orani-hesaplama-2026-eylul-ayi-kira-32f843-2026-09-14/"),
)


def _yonlendirme_oku() -> dict:
    """`yonlendirme.json` -- yoksa ya da bozuksa BOS sozluk.

    Dosyayi uretim disinda bir arac yaziyor; okunamamasi siteyi
    kurulamaz hale getirmemeli.
    """
    try:
        return json.loads(YONLENDIRME.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return {}


def yonlendirme_satirlari(harita: dict, yollar) -> tuple[list[str], int]:
    """Tekrar temizliginin haritasini `_redirects` satirlarina cevirir.

    BU BAGLANTI YOKTU. `haber_botu/tekrar_temizle.py` kendi bas
    yorumunda "silinen adres 404 vermiyor; her silinen adres icin
    kalan adrese yonlendirme yaziliyor ve worker onu 301 olarak
    sunuyor" diyor. OLCULDU (2026-10-07):

      site/yonlendirme.json      duruyor -- 2 bayt, yani BOS
      onu okuyan satir           YOK (butun depoda sifir)
      worker.js "yonlendirme"    bos bir basliktan ibaret

    Yani araci biri calistirsaydi silinen her sayfa DOGRUDAN 404
    verecekti. Belgelenen guvence gercek degildi -- bu depodaki en
    pahali kusur sinifi: yazilmis ama uygulanmamis kural.

    DORT DOGRULAMA, dordu de ayri bir yanlisi kesiyor:

      bolum koku        "/haber/" bir haber degil, liste sayfasi;
                        okuru oraya atmak aradigini bulamayacagi
                        yere atmaktir
      hedef uretilmemis 301, 404'e giden bir zincir olur ve okur
                        iki kez carpar
      kaynak uretilmis  duran bir sayfayi yonlendirmek, yayimdaki
                        icerigi gizlemek demek
      zincir            A -> B ve B -> C varsa A DOGRUDAN C'ye;
                        zincir hem okuru yorar hem arama motoru
                        icin ayri bir adres sayilir

    Dongu (A -> B -> A) derinlik siniriyla kesiliyor.
    """
    uretilen = set(yollar)
    atlanan = 0
    satir: list[str] = []

    def son_hedef(h: str) -> str:
        for _ in range(8):
            if h not in harita or harita[h] == h:
                break
            h = harita[h]
        return h

    for kaynak in sorted(harita):
        hedef = son_hedef(kaynak)
        if (kaynak == hedef
                or kaynak.strip("/").count("/") < 1
                or hedef.strip("/").count("/") < 1
                or kaynak in uretilen
                or hedef not in uretilen):
            atlanan += 1
            continue
        satir.append(f"{kaynak}  {hedef}  301")
    return satir, atlanan



def slugla(metin: str) -> str:
    metin = unicodedata.normalize("NFC", metin).translate(_SLUG_ESLEME).lower()
    metin = re.sub(r"[^a-z0-9]+", "-", metin)
    return metin.strip("-")


def tarih_tr(iso: str) -> str:
    try:
        d = datetime.strptime(iso, "%Y-%m-%d")
    except ValueError:
        return iso
    return f"{d.day} {AYLAR[d.month - 1]} {d.year}"


# ---------------------------------------------------------------------------
# Frontmatter ayristirma
# ---------------------------------------------------------------------------

@dataclass
class Kriter:
    ad: str
    puan: str
    tam: str

    @property
    def yuzde(self) -> float:
        """Olcer genisligi. Kayan nokta gurultusu HTML'e sizmasin diye
        yuvarlaniyor -- "57.99999999999999%" gibi degerler ciktiyi kirletir."""
        try:
            oran = float(self.puan.replace(",", ".")) / float(self.tam.replace(",", "."))
        except (ValueError, ZeroDivisionError):
            return 0.0
        return round(min(1.0, max(0.0, oran)) * 100, 1)


@dataclass
class Belge:
    alanlar: dict[str, str] = field(default_factory=dict)
    kriterler: list[Kriter] = field(default_factory=list)
    govde_md: str = ""

    def al(self, anahtar: str, varsayilan: str = "") -> str:
        return self.alanlar.get(anahtar, varsayilan)


def ayristir(yol: pathlib.Path) -> Belge:
    """--- ile sinirlandirilmis basit anahtar: deger blogunu okur.

    YAML kullanmiyoruz: tek bir kucuk bagimlilik daha eklemeye degmez ve
    ihtiyacimiz olan bicim bu kadar basit. `kriter:` satiri tekrarlanabilir
    ve `ad|puan|tam` bicimindedir.

    `utf-8-sig` bilincli bir secim: Windows araclari (PowerShell'in
    Set-Content'i, Not Defteri) dosya basina gorunmez bir BOM isareti
    ekliyor. Duz utf-8 ile okunursa dosya "---" ile baslamiyor gorunur,
    frontmatter sessizce yok sayilir ve sayfa meta aciklamasiz cikar.
    Hicbir hata mesaji da vermez -- bu yuzden tam burada engelliyoruz.
    """
    ham = yol.read_text(encoding="utf-8-sig")
    # YUZDE EKLERI YAYINDA DUZELTILIYOR (`bicim.yuzde_eklerini_duzelt`):
    # depodaki sayfalar sabit "'i" ekiyle uretilmisti ("%40'i").
    if _bicim is not None:
        ham = _bicim.yuzde_isaretini_duzelt(ham)
        ham = _bicim.yuzde_eklerini_duzelt(ham)
    belge = Belge()

    if not ham.startswith("---"):
        belge.govde_md = ham
        return belge

    _, on, govde = ham.split("---", 2)
    belge.govde_md = govde.lstrip("\n")

    for satir in on.strip().splitlines():
        satir = satir.strip()
        if not satir or satir.startswith("#"):
            continue
        if ":" not in satir:
            continue
        anahtar, deger = satir.split(":", 1)
        anahtar, deger = anahtar.strip(), deger.strip()
        if anahtar == "kriter":
            parcalar = [p.strip() for p in deger.split("|")]
            if len(parcalar) == 3:
                belge.kriterler.append(Kriter(*parcalar))
        else:
            belge.alanlar[anahtar] = deger
    return belge


#: `attr_list` OLMADAN "## Baslik {#capa}" yazimi calismaz: capa
#: uretilmez ve "{#capa}" metni sayfada AYNEN gorunur. Bu sessiz bir
#: bicimlendirme hatasiydi -- yayin ilkelerinde "{#skor}" ekranda yaziyordu.
MD_EKLENTILER = ["tables", "sane_lists", "attr_list", "toc"]

#: `toc` KENDI slug uretecini KULLANMIYOR.
#:
#: Varsayilani ASCII disini atiyor: "Ozet" -> "zet", "Oncu gostergeler"
#: -> "ncu-gostergeler". Turkce bir sitede bu, capalarin yarisini bozuk
#: ve bir kismini CAKISIK yapardi (iki baslik ayni bos sluga duserse
#: ikincisi "_1" alir ve baglanti yanlis bolume gider).
#:
#: Ikinci bir slug ureteci YAZMIYORUZ: `slugla` zaten var, adres
#: uretiminde kullaniliyor ve Turkce esleme tablosunu tasiyor. Ayni
#: karari iki yerde vermek bu depoda en pahaliya mal olan kusur sinifi
#: (bkz. tema paleti, ceviri istemcisi, iki kapi).
MD_YAPILANDIRMA = {"toc": {"slugify": lambda deger, ayrac: slugla(deger),
                           "toc_depth": "2-3",
                           "anchorlink": False,
                           "permalink": False}}


def ozet_govdede_tekrarlaniyor(ozet: str, govde_html: str) -> bool:
    """Ust ozet cumlesi, govdenin "Ozet" bolumunu TEKRARLIYOR mu.

    OLCULDU (2026-10-04, uretilen 772 analiz sayfasi):

        ozet cumlesi = Ozet bolumunun ilk paragrafi
          TAM AYNI    120
          BASI AYNI   259        -> toplam 379, yani sayfalarin %49'u
          farkli       86
          biri yok    307

    Iki metin ~200 piksel arayla ust uste duruyordu ve USTTEKI
    KIRPIKTI: 772 ozetin 306'si "..." ile bitiyor. Yani okur ayni
    cumleyi iki kez okuyor, ilkinde de yarim birakilmis halde.

    Silinen USTTEKI olmali: govdedeki surum TAM ve kendi basligi
    altinda duruyor. Ters yonde silmek okuru eksik cumleye mahkum
    ederdi.

    KARAR SABLONDA DEGIL BURADA VERILIYOR: Jinja icinde etiket
    temizleyip bosluk normallestirmek kirilgan olurdu ve ayni mantik
    bir gun ikinci bir sablonda tekrar yazilirdi.
    """
    import re as _re
    if not ozet or not govde_html:
        return False

    def sade(x: str) -> str:
        x = _re.sub(r"<[^>]+>", " ", x)
        x = _re.sub(r"&[a-zA-Z#0-9]+;", " ", x)
        return _re.sub(r"\s+", " ", x).strip().strip(".… ").lower()

    m = _re.search(r'<h2 id="ozet"[^>]*>.*?</h2>\s*<p>(.*?)</p>',
                   govde_html, _re.S)
    if not m:
        return False
    ust, alt = sade(ozet), sade(m.group(1))
    if not ust or not alt:
        return False
    # Esik 60 karakter: iki metnin ayni cumleyle BASLADIGINI soylemeye
    # yeter, ama kisa ve rastlanti eseri benzeyen acilislari elemez.
    kisa = min(len(ust), len(alt), 60)
    return ust == alt or ust[:kisa] == alt[:kisa]


_H2 = re.compile(r"<h2(?P<nitelik>[^>]*)>(?P<ic>.*?)</h2>", re.S)


def bolumle(govde: str) -> dict[str, object]:
    """Islenmis yazidan bolum basliklarini cikarir ve capa verir.

    NEDEN ISLENMIS HTML UZERINDE
    ----------------------------
    Haber sayfasindaki yirmi kadar `<h2>` SABLONDAN geliyor ve her
    biri kendi kosuluna bagli ("Kim etkilenir?" yalnizca duyarlilik
    tablosu varsa basiliyor). Hangilerinin gercekten cizildigini
    bilmenin tek dogru yolu, cizilmis sayfaya bakmak.

    Listeyi sablonda ELLE yazmak, ayni yirmi kosulu ikinci kez
    yazmak olurdu -- bu depoda en pahaliya mal olan kusur sinifi
    (bkz. tema paleti, ceviri istemcisi, iki kapi). Kosul bir yerde
    degisip digerinde degismeyince, kenar serit var olmayan bir
    bolume baglanir ve kimse fark etmez.

    OLCULDU (2026-10-04): haber sayfalarinda h2 ortancasi 11
    (en az 6, en cok 18) ve metin ortancasi 5.829 karakter --
    analiz sayfalarindan (8 h2 / 3.642 karakter) DAHA uzun. Kenar
    serit burada daha da gerekli.

    CAPA URETIMI `slugla` ILE: ikinci bir Turkce slug ureteci
    yazmamak icin. Ayni baslik iki kez gecerse sonuna sayi
    ekleniyor -- yoksa iki bolum ayni capayi paylasir ve baglanti
    hep ilkine gider.

    ZATEN `id` TASIYAN BASLIGA DOKUNULMUYOR: bir sablon bilerek capa
    vermisse (paylasim bolumu gibi) o korunuyor.
    """
    bolumler: list[dict[str, str]] = []
    gorulen: dict[str, int] = {}

    def _duzelt(m: re.Match) -> str:
        nitelik, ic = m.group("nitelik"), m.group("ic")
        # ACIK DISLAMA. Bazi `<h2>` ogeleri icerik bolumu degil,
        # bir aracin etiketi (paylasim paneli). Onlar kendilerini
        # `data-bolum="hayir"` ile isaretliyor. Tahmine dayali bir
        # kural -- ornegin "id tasiyan basligi atla" -- burada yanlis
        # olurdu: `id` erisilebilirlik icin de veriliyor.
        if 'data-bolum="hayir"' in nitelik:
            return m.group(0)
        ad = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", ic)).strip()
        if not ad:
            return m.group(0)
        # Desen bosluk ya da satir basiyla BASLAMALI: yoksa
        # `data-id="..."` gibi baska nitelikleri de yakalar ve
        # capayi oradan alirdi.
        var = re.search(r'(?:^|\s)id="([^"]+)"', nitelik)
        if var:
            capa = var.group(1)
            yeni_nitelik = nitelik
        else:
            kok = slugla(ad) or "bolum"
            gorulen[kok] = gorulen.get(kok, 0) + 1
            capa = kok if gorulen[kok] == 1 else f"{kok}-{gorulen[kok]}"
            yeni_nitelik = f'{nitelik} id="{html.escape(capa, quote=True)}"'
        bolumler.append({"capa": capa, "ad": ad})
        return f"<h2{yeni_nitelik}>{ic}</h2>"

    yeni = _H2.sub(_duzelt, govde)
    return {"html": markupsafe.Markup(yeni), "bolumler": bolumler}


def md_html_bolumlerle(metin: str) -> tuple[str, list[dict[str, str]]]:
    """HTML ve yazinin KENDI bolum basliklarini birlikte dondurur.

    Bolum listesi, masaustunde yazinin yanindaki kenar seridini
    besliyor. Basliklari ikinci kez ayristirmak yerine `toc`
    eklentisinin zaten urettigi agac okunuyor -- ayni seyi iki yerde
    hesaplamamak icin.
    """
    md = markdown.Markdown(extensions=MD_EKLENTILER,
                           extension_configs=MD_YAPILANDIRMA)
    cikti = md.convert(metin)
    # Genis tablolar dar ekranda sayfayi degil kendi kutusunu kaydirmali
    cikti = cikti.replace("<table>", '<div class="tablo-kaydir"><table>').replace(
        "</table>", "</table></div>"
    )
    bolumler = [{"capa": d.get("id", ""), "ad": d.get("name", "")}
                for d in getattr(md, "toc_tokens", [])
                if d.get("id") and d.get("name")]
    return cikti, bolumler


def md_html(metin: str) -> str:
    return md_html_bolumlerle(metin)[0]


def _basliklari_indir(metin: str) -> str:
    """Markdown baslik seviyelerini bir kademe asagi ceker.

    Birlestirilmis sayfada her kaynak dosya bir <h2> bolumu oluyor; kendi
    icindeki "##" basliklari da "###" olmali ki belge hiyerarsisi bozulmasin.
    Satir basindaki diyezler hedeflenir, metin icindekilere dokunulmaz.
    """
    return re.sub(r"(?m)^(#{1,5})(\s)", r"#\1\2", metin)


# ---------------------------------------------------------------------------
# Icerik yukleme
# ---------------------------------------------------------------------------

@dataclass
class Analiz:
    slug: str
    baslik: str
    ozet: str
    sirket: str
    kod: str
    donem: str
    kategori: str
    tarih: str
    tarih_tr: str
    veri_kaynagi: str
    kurgusal: bool
    skor: str | None
    kapsam: str
    kriterler: list[Kriter]
    govde: str
    sektor: str = ""
    gorsel_svg: str = ""
    kelime: int = 0
    #: ("KAP", "FRED") gibi -- sayfada kaynak rozeti olarak gorunur
    kaynaklar: tuple[str, ...] = ()
    #: (sayi, etiket) ciftleri -- "nasil uretildi" kutusunu besler
    sayimlar: tuple[tuple[str, str], ...] = ()
    #: Imzali yorumlarda dolu; otomatik analizlerde bos
    yazar: str = ""
    unvan: str = ""
    #: Kartlarda ve yazi basinda kullanilan gercek fotograf. Havuzda konuya
    #: uygun gorsel yoksa bos kalir ve SVG grafige dusulur.
    foto: str = ""
    foto_atif: str = ""
    #: Yazinin KENDI bolum basliklari -- masaustunde yan seridi besler.
    #: `md_html_bolumlerle` dolduruyor; basliklari ikinci kez
    #: ayristirmak yerine `toc` eklentisinin agaci okunuyor.
    bolumler: tuple[dict[str, str], ...] = ()
    #: Ust ozet cumlesi govdedeki "Ozet" bolumunu tekrarliyorsa
    #: sablon onu BASMIYOR -- gerekce `ozet_govdede_tekrarlaniyor`.
    ozet_yineli: bool = False
    #: Sirket amblemi (SVG). Bilanco sayfalarinda stok fotografin
    #: YERINE geciyor -- bkz. `amblem.py`. DETAY sayfasinda satir ici
    #: basiliyor: tek amblem var ve ek istek yapmadan ilk boyamada
    #: hazir oluyor.
    amblem_svg: str = ""
    #: Ayni amblemin DOSYA adresi -- liste kartlari icin.
    #: Olculdu: `/bilancolar/` sayfasinin 530 KB'inin 166 KB'i satir
    #: ici amblemdi (%31). Kalabalikta dosya kazaniyor; tekil
    #: sayfada satir ici. Bkz. `amblem_dosyasi`.
    amblem_yol: str = ""
    #: YALNIZCA PAYLASIM KARTI ICIN fotograf. Sayfada GORUNMEZ.
    #:
    #: NEDEN AYRI BIR ALAN
    #: Olculdu (2026-08-24): 439 analiz sayfasinin HICBIRINDE
    #: `og:image` yoktu. Sebep `foto=""`: sirket analizlerinde sayfa
    #: fotograf yerine amblem gosteriyor ve amblem SATIR ICI SVG.
    #: Sosyal medya kaziyicilari ne satir ici SVG'yi ne de SVG
    #: dosyasini karta basiyor -- yani bir bilanco analizi
    #: paylasildiginda kartta gorsel HIC cikmiyordu.
    #:
    #: `foto` alanini doldurmak yanlis olurdu: o alan SAYFADA
    #: gosteriliyor ve amblem tam olarak "384 sayfada alakasiz
    #: fotograf duruyordu" sorununu cozmek icin konmustu. Sayfadaki
    #: karari geri almadan kartin gorselsiz kalmasini engellemek
    #: gerekiyordu; iki farkli yerin iki farkli alani var.
    #:
    #: Secim rastgele degil: `analiz_fotografi` basliktan konuyu
    #: cikarip havuzdan seciyor -- haber sayfalarindaki olcutun
    #: aynisi.
    og_foto: str = ""

    @property
    def imzali(self) -> bool:
        return bool(self.yazar)

    @property
    def gun_yasi(self) -> int:
        """Yayin tarihinden bu yana gecen gun."""
        try:
            d = datetime.strptime(self.tarih, "%Y-%m-%d").date()
        except ValueError:
            return 0
        return (datetime.now().date() - d).days

    @property
    def eskimis(self) -> bool:
        """Piyasa yorumunun tazeligini yitirdigi esik.

        Bir haftadan eski bir piyasa yorumunda "su an", "bugun", "surduruyor"
        gibi ifadeler okuru yanilir: yazildiginda dogruydu ama artik oyle
        olmayabilir. Ornegin 23 Temmuz'da zirvede olan Brent, dort gun sonra
        %12,8 asagidaydi. Yaziyi degistirmek yerine tarihini one cikarmak
        dogru olan -- yazar o gun yazdigini yazdi.
        """
        return self.gun_yasi >= 7

    @property
    def yol(self) -> str:
        return f"/analiz/{self.slug}/"

    @property
    def okuma_dk(self) -> int:
        """Tahmini okuma suresi. Dakikada ~200 kelime kabul edilir."""
        return max(1, round(self.kelime / 200))

    @property
    def skor_yuzde(self) -> float:
        """Skor halkasi icin doldurma orani."""
        try:
            return round(min(100.0, max(0.0, float(str(self.skor).replace(",", ".")))), 1)
        except (TypeError, ValueError):
            return 0.0


#: (slug, sablon adi, sayfa basligi, aciklama)
#:
#: Uculu de arama motoruna KAPALI ve site haritasina girmiyor: giris formu
#: ve panel dizine girecek icerik degil, ayrica indekslenmis bir panel
#: adresi gereksiz bot trafigi ceker.
UYELIK_SAYFALARI = (
    ("giris", "giris", "Giriş yap",
     "Netaris hesabınıza giriş yapın."),
    ("kayit", "kayit", "Üye ol",
     "Netaris'te yazı yazmak için hesap oluşturun."),
    ("panel", "panel", "Panel",
     "Yazılarınızı buradan yazar ve incelemeye gönderirsiniz."),
)


#: Analiz kategorisi -> fotograf konusu. Baslikta bir konu bulunamazsa
#: buraya dusulur. Anahtarlar `foto.KONU_ARAMA` ile ayni olmali.
KATEGORI_FOTO = {
    "Bilanço Analizi": "Şirket haberleri",
    "Makro": "Para politikası",
    "Analist Yorumu": "Para politikası",
    "Teknik Görünüm": "Kripto varlıklar",
}


#: Sayfada karsiligi bulunamayan yorumlarin basliklari. `insa` sonunda
#: ekrana yaziliyor -- sessizce dusurulen icerik, olculemeyen icerik
#: demek.
_dogrulanamayan: list[str] = []

#: Elenen yorumun HANGI sayilari kacirdigi -- esigi
#: tartisabilmek icin sayinin kendisi gerekiyor.
_kacak_detay: list = []

#: Yorumda gecen ve sayfada aranacak sayi kalibi. Binlik ayraci ve
#: ondalik virgul dahil.
_SAYI = re.compile(r"\d[\d.]*,\d+|\d{1,3}(?:\.\d{3})+|\d+")

#: Bu uzunluktan kisa sayilar aranmiyor. Tek haneli sayilar ("3 ay",
#: "2 katina") metnin dogal parcasi; onlari veri sanip yorumu dusurmek
#: cozdugunden cok sorun uretir.
_EN_KISA_SAYI = 2


def _yorum_dogrulanabilir(metin: str, h: dict, d) -> bool:
    """Yorumdaki her sayinin sayfada karsiligi var mi?

    Karsilastirma sayfanin SABLONA GIDEN verisi uzerinden yapiliyor --
    uretilmis HTML uzerinden degil. Sebep sira: sayfa bu noktada henuz
    basilmadi, ve zaten sablonun bastigi seyler bunlar.

    Turetilmis sayilara IZIN VERILIYOR: yorum "35 baz puan" diyebilir
    ve o sayi hicbir yerde yazmaz, iki degerin farkidir. O yuzden olcut
    "her sayi birebir sayfada olacak" degil; sayilarin COGU sayfada
    varsa yorum dogrulanabilir sayiliyor. Tek bir uydurma sayi da bu
    esigi asagi cekiyor cunku uydurma sayilar tek basina gelmiyor --
    olculdu, dusen yorumlarda ortalama iki-uc kacak sayi vardi.
    """
    kaynak = [h.get("baslik", ""), h.get("ozet", "") or "",
              h.get("baslik_kaynak", "") or ""]
    if d is not None:
        # ACILIS SABLONDA KOSULLU BASILIYOR.
        #   {% if dosya and dosya.acilis and not (dosya and dosya.dolu) %}
        # Burada KOSULSUZ aliniyordu. Olculdu: iki sayfada yorumun
        # andigi %9,5 ve %12,5 yalnizca `acilis` icinde vardi ve o
        # sayfalarda `dolu` dogru oldugu icin acilis HIC basilmamisti.
        # Sayilar yorumun disinda hicbir yerde gorunmuyordu.
        # Kosul `dosya.acilis_basilir` icinde -- sablon ve AI girdisi de
        # ayni ozelligi soruyor. Buraya elle kopyalanmis hali ayristi ve
        # 104 yorumun elenmesine yol acti (bkz. dosya.py).
        if getattr(d, "acilis_basilir", False):
            kaynak.append(getattr(d, "acilis", "") or "")
        # BULGULAR artik kendi kosulunda basiliyor (bkz. `haber.html`);
        # once seyir grafiginin kosuluna hapsolmustu.
        kaynak += list(getattr(d, "bulgular", ()) or ())
        # SABLONUN GERCEKTEN BASTIGI GOSTERGELER.
        # ---------------------------------------
        # Burada `turkiye` ve `dunya` KOSULSUZ birlikte aliniyordu ve
        # dosyanin belgesi "zaten sablonun bastigi seyler bunlar"
        # diyordu. O varsayim YANLIS: `haber.html` icinde
        #
        #     {% if dosya and dosya.dunya and not dosya.turkiye %}
        #
        # yaziyor -- yani ikisi birden varsa DUNYA HIC BASILMIYOR.
        #
        # Sonucu olculdu: iki sayfada yorum "%9,5 yukselis" ve "%12,5
        # gerileme" diyordu; ikisi de gercek olcum ama sayfada
        # basilmayan `dunya` gostergesinden geliyordu. Okur yorumdaki
        # sayiyi sayfada arayip bulamiyordu.
        #
        # Koruma artik sablonun kosulunu AYNEN tasiyor. Ayrisma
        # ihtimali duruyor (iki yerde bir kural) ve bu yuzden kosul
        # buraya birebir yazildi -- degisirse ikisi birden degismeli.
        _turkiye = list(getattr(d, "turkiye", ()) or ())
        _dunya = list(getattr(d, "dunya", ()) or ())
        _basilan = _turkiye if _turkiye else _dunya
        for g in _basilan:
            kaynak += [str(getattr(g, "son", "")),
                       str(getattr(g, "onceki", "")),
                       getattr(g, "degisim", "") or ""]
    havuz = " ".join(kaynak)
    havuz_sayilari = set(_SAYI.findall(havuz))
    # Sayfadaki sayilar nokta/virgul bicimiyle de, ham float olarak da
    # gecebiliyor ("47.6085" ve "47,61"). Ilk iki basamak esitse ayni
    # sayi kabul ediliyor.
    kisa = {s.replace(".", "").replace(",", "")[:4] for s in havuz_sayilari}

    yorum_sayilari = [s for s in _SAYI.findall(metin)
                      if len(s) >= _EN_KISA_SAYI]
    if not yorum_sayilari:
        return True

    def _var(s: str) -> bool:
        return (s in havuz_sayilari
                or s.replace(".", "").replace(",", "")[:4] in kisa)

    kacaklar = [s for s in yorum_sayilari if not _var(s)]
    bulunan = len(yorum_sayilari) - len(kacaklar)
    tamam = bulunan * 2 >= len(yorum_sayilari)
    if not tamam:
        # HANGI SAYININ KACTIGI YAZILIYOR.
        #
        # Once yalnizca "N yorum basilmadi" deniyordu ve o sayi tek
        # basina hicbir seye yaramiyordu: elenen yorum fazla mi
        # eleniyor yoksa dogru mu eleniyor, bakan kisi goremiyordu.
        # Kacan sayiyi gormeden esigi tartismak tahmin olur.
        _kacak_detay.append({"adres": h.get("adres", ""),
                             "kacak": kacaklar[:6],
                             "toplam": len(yorum_sayilari)})
    return tamam


def _boy_foto(yol: str, klasor: str) -> str:
    """Buyuk gorselin baska boydaki esini dondurur; yoksa BOS."""
    if not yol or "/statik/foto/" not in yol:
        return ""
    ad = yol.rsplit("/", 1)[-1]
    hedef = STATIK / "foto" / klasor / ad
    return f"/statik/foto/{klasor}/{ad}" if hedef.exists() else ""


#: Google'in `NewsArticle.headline` icin verdigi ust sinir.
#: Asan basliklar zengin sonucta kirpilabiliyor ya da alan tumuyle
#: yok sayilabiliyor.
LD_BASLIK_SINIRI = 110


def ld_baslik(baslik: str) -> str:
    """Yapisal veriye giden basligi 110 karakterin altina indirir.

    Olculdu (2026-08-28): 1711 `NewsArticle` kaydinin 150'si (%9)
    siniri asiyordu; en uzunu 231 karakter. Medyan 67, yani sorun
    genel degil bir azinlikta -- ama o azinlik uzun aktarim
    basliklarindan olusuyor ve tam da arama sonucunda gorunmesi
    gereken haberler.

    KELIME SINIRINDA kesiliyor. Ham kirpma "enflasyon istik" gibi
    yarim kelimeler birakiyor; uc nokta ise kirpildigini SOYLUYOR.
    Sayfadaki `<title>` ve `<h1>` TAM basligi tasimaya devam ediyor:
    kisalan sey yalnizca arama motoruna giden alan.
    """
    b = (baslik or "").strip()
    if len(b) <= LD_BASLIK_SINIRI:
        return b
    kes = b[:LD_BASLIK_SINIRI - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    # Tek kelimelik devasa baslik: bosluk yoksa ham kirpma kaliyor.
    if not kes:
        kes = b[:LD_BASLIK_SINIRI - 1]
    return kes + "…"


@lru_cache(maxsize=2048)
def foto_genisligi(yol: str) -> int:
    """Uretilen gorselin GERCEK piksel genisligi; okunamazsa 0.

    OLCU TAHMIN EDILMIYOR. `foto.YAZI_GENISLIK` 800 yazar ama uretilen
    dosyalar olculdu ve 960 cikti; `COMMONS_GENISLIK` 1600 yazar,
    kok dosyalarin 276'si 1920. Yani sabitler HEDEFI soyluyor,
    dosyanin kendisi GERCEGI. `srcset` yanlis bir `w` degeriyle
    yazilirsa tarayici bile bile yanlis adayi secer.

    OLCER KOPYALANMADI: `foto._olc` zaten JPEG SOF ve PNG IHDR
    basliklarini okuyor (Pillow'suz, birkac bayt). Ayni isi yapan
    ikinci bir olcer, bu depoda tekrarlayan "iki kod yolu ayni soruya
    iki cevap veriyor" kusuru olurdu.
    """
    if _foto is None or not yol.startswith("/statik/"):
        return 0
    try:
        return int(_foto._olc(STATIK / yol[len("/statik/"):])[0])
    except Exception:                            # noqa: BLE001
        return 0


def foto_kaynak_kumesi(*adaylar: str, yuva: str = "") -> dict:
    """`srcset` + `sizes` -- GENISLIK TANIMLAYICIYLA, GERCEK OLCUYLE.

    NEDEN `x` DEGIL `w`
    -------------------
    Haber gorseli `srcset="{kucuk} 1x, {buyuk} 2x"` yaziyordu. `x`
    tanimlayicisi YERLESIM GENISLIGINI BILMEZ; tarayici yalnizca ekran
    yogunluguna bakar. Olculdu (2026-10-07, dort cerceve):

      mobil       yuva 356 px, dpr 2  -> 1920 px / 606 KB   YANLIS
      tablet      yuva 670 px, dpr 2  -> 1920 px            dogru
      masa        yuva 798 px, dpr 1  ->  960 px            dogru
      masa retina yuva 798 px, dpr 2  -> 1920 px            dogru

    Telefonda 712 fiziksel piksel yetiyorken 1920 iniyordu. Duzeltme
    olculdu: LCP 6.580 ms -> 3.252 ms, aktarim 874 KB -> 445 KB.

    NEDEN GENISLIK SABITTEN OKUNMUYOR
    ---------------------------------
    Kart sablonlari `srcset="{orta} 400w, {buyuk} 800w"` yaziyordu ve
    IKI SAYI DA YANLISTI: `o/` dosyalari 500 piksel, kok dosyalarin
    276'si 1920. Sabitler HEDEFI soyluyor (`ORTA_GENISLIK = 400`,
    `COMMONS_GENISLIK = 1600`), dosyalar GERCEGI. Yanlis `w` degeri
    tarayiciyi bile bile yanlis adaya goturur.

    UCUNCU ADAY KARTLARDA ONEMLI: 500 ile 1920 arasindaki bosluk
    yuzunden 400 piksellik bir kart retina ekranda 800 fiziksel
    piksel isteyince 1920'ye atlamak zorunda kaliyordu. 960 piksellik
    `y/` esi zaten uretiliyor; arayi o dolduruyor.

    Adaylar GENISLIGE GORE TEKILLESIYOR: ayni genislikte iki aday
    yazmak tarayiciyi yaniltir, kucugu secerse kalite kaybi olur.
    """
    olculen: dict[int, str] = {}
    for a in adaylar:
        if not a:
            continue
        g = foto_genisligi(a)
        if g and g not in olculen:
            olculen[g] = a
    if len(olculen) < 2:
        return {}
    sirali = sorted(olculen.items())
    return {"srcset": ", ".join(f"{y} {g}w" for g, y in sirali),
            "sizes": yuva or YAZI_YUVASI}


#: Haber sayfasindaki gorsel yuvasinin genisligi -- OLCULDU, tahmin
#: edilmedi: 390 piksellik cercevede 356 (%91), 768'de 670 (%87),
#: 1440'ta 798 sabit. Kirilma noktasi `.yazi` kuralinin
#: `max-width: 800px` degerinin hemen ustunde.
YAZI_YUVASI = "(max-width: 860px) 92vw, 800px"

#: Kart gorselinin yuvasi. Sablonlarda yaziliydi ve ayni dize iki
#: sablonda tekrarliyordu; buraya tasindi.
KART_YUVASI = "(max-width: 760px) 92vw, 400px"

#: Ana sayfa basmanseti. OLCULDU (2026-10-07, uretimde):
#:   390 px cerceve -> 319 (%82) | 768 -> 277 (%36) | 1440 -> 829
#: Kirilma noktalari uydurulmadi; `stil.css` icinde gercekten
#: kullanilan degerler (560 ve 1100).
BASMANSET_YUVASI = "(max-width: 560px) 82vw, (max-width: 1100px) 36vw, 830px"

#: Ana sayfadaki "one cikan" blogu. OLCULDU:
#:   390 -> 296 (%76) | 768 -> 586 (%76) | 1440 -> 529 (%37)
ONE_CIKAN_YUVASI = "(max-width: 1100px) 76vw, 530px"

#: `/gundem/` akisindaki gorsel. OLCULDU:
#:   390 -> 356 (%91) | 768 -> 167 (%22) | 1440 -> 167 (%12)
#:
#: BURADA KUSUR TERS YONDEYDI: sablon her zaman 500 piksellik `o/`
#: esini basiyordu ve telefonda yuva 356, dpr 2 ile 712 fiziksel
#: piksel istiyordu. Yani okur BULANIK gorsel goruyordu. Artik
#: telefonda 960, masaustunde 500 iniyor.
#:
#: BU BIR TAKAS -- VE OLCULDU (uretim, 2026-10-07):
#:   /gundem/ telefonda  165 KB -> 519 KB   (keskinlik icin)
#:   LCP                 596 ms ->  628 ms  (fark yok denecek kadar)
#:   ana sayfa           763 KB -> 372 KB   (ayni turdeki oteki duzeltme)
#:
#: Agirlik ARTIYOR, hiz artmiyor; kazanilan sey netlik. Karar,
#: 2026-08-23'te alinan ve kullanicinin kendi geri bildirimine dayanan
#: "gorseller bir tik yumusak, hicbiri profesyonel gorunmuyor"
#: karariyla ayni yonde: belirsizlikte keskinlik seciliyor.
#:
#: 500 ile 960 arasinda bir es URETILSEYDI (orn. 720) takas
#: gerekmezdi; `foto.py` boy uretimi oraya bakmali. Bugun o es yok ve
#: tarayicinin elindeki tek dogru secim 960.
AKIS_YUVASI = "(max-width: 560px) 91vw, 170px"


def yazi_foto(yol: str) -> str:
    """HABER SAYFASI gorseli -- 800 piksel, 1x ekranlar icin.

    Kok dosya 1600 piksel: retina ekranda 800 piksellik yuva
    gercekten o kadar fiziksel piksel istiyor. 1x ekranda ise dort kat
    fazla veri demek.

    Olculdu (2026-08-28, 60 haber sayfasi): ortalama sayfa 356 KB ve
    bunun 315 KB'i (%89) tek bir fotograf.

    BOS DONMESI NORMAL: 800 piksellik es yalnizca Commons kaynakli
    gorsellerde uretilebiliyor. Sablon o durumda `srcset` yazmiyor ve
    kok dosyayi basiyor -- yani eksik boy, gorselsiz sayfa DEGIL.
    """
    return _boy_foto(yol, "y")


def orta_foto(yol: str) -> str:
    """KART gorseli -- 400 piksel.

    Olculdu: ana sayfa 1,88 MB iniyordu ve bunun 1,60 MB'i SEKIZ kart
    gorseliydi; hepsi 800 piksellik dosyaydi. Kart izgarada ~300
    piksel gorunuyor, yani yedi kat fazla bayt.

    BOS DONMESI NORMAL: orta boy yalnizca Commons kaynakli gorsellerde
    uretilebiliyor. Sablon o durumda BUYUGUNU basiyor -- gorselsiz kart
    izgarada delik birakirdi.
    """
    return _boy_foto(yol, "o")


def kucuk_foto(yol: str) -> str:
    """Buyuk gorselin 96 piksellik esini dondurur; yoksa BOS.

    Canli akista kirk satir var ve her satirin yanindaki kare gorsel
    yalnizca 40 piksel. Havuzdaki dosyalar haber sutunu genisliginde
    (800px, ortalama 165 KB) -- onlari CSS ile kucultmek okura yaklasik
    6 MB indirtir. Kucuk surumler ortalama 6 KB.

    BOS DONMESI NORMAL: kucuk surum yalnizca Commons kaynakli
    gorsellerde uretilebiliyor (olcekleme ucu orada). Sablon o satiri
    gorselsiz basiyor -- yer tutucu koymak "yuklenmemis gorsel"
    izlenimi verir, eksik gorsel ise sessizce dogru gorunur.
    """
    if not yol or "/statik/foto/" not in yol:
        return ""
    ad = yol.rsplit("/", 1)[-1]
    return f"/statik/foto/k/{ad}" if (STATIK / "foto" / "k" / ad).exists() else ""


#: Fotograf kullanim sayaci -- BUTUN hatlar (haber, analiz) ortak
#: kullaniyor. Tek havuzu iki ayri secim yontemiyle paylasmak dengeyi
#: bozuyordu; sayac ortak olunca "en az kullanilani al" kurali her yerde
#: ayni anlama geliyor.
_FOTO_SAYAC: dict[str, int] = {}


def _en_az_kullanilan(havuz: list, tohum: str):
    """Havuzdan o ana kadar EN AZ kullanilmis gorseli secer.

    Esitlikte tohuma gore belirlenimci: ayni yazi, havuz degismedigi
    surece ayni gorseli alir.
    """
    if not havuz:
        return None
    f = min(havuz, key=lambda x: (
        _FOTO_SAYAC.get(x.dosya, 0),
        hashlib.sha256((tohum + x.dosya).encode()).hexdigest()))
    _FOTO_SAYAC[f.dosya] = _FOTO_SAYAC.get(f.dosya, 0) + 1
    return f


def analiz_fotografi(kayit, baslik: str, kategori: str, kod: str) -> tuple[str, str]:
    """Analize gercek fotograf secer. (yol, atif) doner; yoksa ("", "").

    Konu once BASLIKTAN cikarilir -- haber hattindaki siniflandiricinin
    aynisi kullaniliyor, boylece "Brent %41,7 yukselip geri cekildi"
    enerji fotografi, "Altin (PAXG)" emtia fotografi aliyor. Baslik bir sey
    soylemezse kategori varsayilanina dusuluyor.
    """
    if kayit is None or _besleme is None:
        return "", ""
    varsayilan = KATEGORI_FOTO.get(kategori, "Para politikası")
    # Teknik yazilarda kodu da metne katiyoruz: "PAXG" gecince emtia,
    # "BTC/ETH" gecince kripto fotografi secilsin.
    konu = _besleme.konu_bul(f"{baslik} {kod}", varsayilan)
    # ANALIZLER DE AYNI SAYACI KULLANIYOR.
    #
    # Burasi `kayit.sec` ile bagimsiz hash aliyordu ve haber hattindaki
    # dengeli dagitimi GORMUYORDU. Denetim yakaladi: ana sayfada
    # `kripto-varliklar-2.jpg` iki kez, "Borsa" havuzunda kullanim
    # 13'e 10 dengesiz. Iki ayri secim yontemi tek havuzu paylasinca
    # dengeyi biri kuruyor digeri boziyordu.
    # `havuz` DEGIL `havuz_yayin`: lisans ve cozunurluk tercihi orada.
    # Ham havuzu kullanmak, analiz sayfalarini haber sayfalarindan
    # farkli bir olcute tabi tutardi -- ayni site, iki ayri kural.
    f = _en_az_kullanilan(kayit.havuz_yayin(konu), baslik)
    if f is None and konu != varsayilan:
        f = _en_az_kullanilan(kayit.havuz_yayin(varsayilan), baslik)
    if f is None or not (STATIK / f.dosya.split("/statik/", 1)[-1]).exists():
        # DOSYASI OLMAYAN GORSEL BASILMAZ. Defterde adi gecen bir dosya
        # diskte olmayabilir: editoryal suzgec siklastiginda 49 gorsel
        # cikarildi ve iki ANALIZ sayfasi silinmis dosyaya isaret etmeye
        # devam etti. Ayni koruma haber hattinda da var -- iki ayri
        # yoldan fotograf seciliyor ve ikisi de kendi kontrolunu yapmali.
        return "", ""
    # CC BY atfi zorunlu -- gorselin altinda basilir, kaldirilirsa lisans
    # ihlal edilir.
    return f.dosya, f.kisa_atif


#: Bir gorselin gorunebilecegi EN COK haber sayisi.
#:
#: SEKIZ, OLCULEREK secildi. Once dort yazdim ve kullanici hakli olarak
#: "fotograf gitti ve geri gelmedi" dedi. Olcum:
#:
#:     tavan  4 -> haberlerin %29'u gorselli
#:     tavan  6 -> %41
#:     tavan  8 -> %50
#:     tavan 12 -> %66
#:
#: Baslangictaki hata 38 tekrardi; asil dert ORADAYDI, dortte degil.
#: Sekiz, o hatayi bitiriyor (38 -> 8) ama kapsami yariya cikariyor.
#: Bir okurun tek oturumda ayni gorseli iki kez gormesi olasi, sekiz
#: kez gormesi degil.
#:
#: Tavani degistirmeden once dagilimi yeniden olcun: havuz genisledikce
#: ayni tavan daha az haberi gorselsiz birakir.
FOTO_TEKRAR_TAVANI = 8

#: Talep yuksek olsa bile bir gorsel bu sayidan fazla gorunmez.
#:
#: 18: 576 sayfalik Jeopolitik havuzu 40 gorsele cikinca 576/40 = 15
#: yeterli oluyor; ust sinir onun biraz uzerinde birakildi ki havuz
#: gecici olarak kucuk kaldiginda da sayfalar bos kalmasin.
#:
#: Ustte 18 diyoruz ama bu bir HEDEF DEGIL TAVAN: havuz buyudukce
#: gercek tekrar sayisi kendiliginden dusuyor.
FOTO_TAVAN_UST = 18

#: Dosya -> ait oldugu havuz. `foto_dagit` tavani havuz basina
#: hesaplayabilsin diye bir kez kuruluyor.
_FOTO_HAVUZU: dict[str, str] = {}

#: Govdedeki "Reel degisim" tablosu -- yazinin KENDI rakamlari.
_REEL_TABLO = re.compile(
    r"\|\s*Kalem\s*\|\s*Reel değişim\s*\|(.*?)(?:\n\s*\n|\Z)",
    re.S)
_REEL_SATIR = re.compile(r"\|\s*([^|]+?)\s*\|\s*(-?)%([\d.,]+)\s*\|")


def govdeden_grafik(govde_md: str) -> list:
    """Yazinin govdesindeki reel degisim tablosunu grafik noktalarina cevirir.

    NEDEN GEREKLI
    -------------
    Olculdu (2026-08-23): 384 bilanco analizinin 298'inde `grafik:`
    alani BOSTU ve `gorsel.uret` o durumda `genel()` cizimine
    dusuyordu -- kodunda "soyut ama duzenli bir dalga, veri iddiasi
    tasimaz" yaziyor.

    O gerekce yazarken dogru gorunmus olabilir ama SONUCU oyle degil:
    bir bilanco sayfasinda, sirket kodunun altinda duran zikzak bir
    cizgi okur icin FIYAT GRAFIGIDIR. Kullanici da tam bunu sordu --
    "grafige fiyatin gelmesi lazim". Yani cizgi, veri iddiasi olarak
    okunmus.

    Oysa veri ZATEN SAYFADA: govdedeki "Reel degisim" tablosu
    sirketin kendi raporundan turetilmis gercek rakamlar. Grafik
    artik ondan ciziliyor.

    BIST FIYATI CIZILEMEZ ve bu bilincli: fiyat verisi Borsa Istanbul
    dagitim lisansi istiyor, bizde yok. Ucretsiz TradingView widget'i
    da BIST vermiyor (olculdu). Bilanço sayfasinda zaten daha dogru
    olan sey fiyat degil, sirketin kendi kalemleri.
    """
    m = _REEL_TABLO.search(govde_md or "")
    if not m:
        return []
    noktalar = []
    for etiket, eksi, sayi in _REEL_SATIR.findall(m.group(1)):
        e = etiket.strip()
        if not e or set(e) <= set("- :"):
            continue
        try:
            d = float(sayi.replace(".", "").replace(",", "."))
        except ValueError:
            continue
        noktalar.append(gorsel.Nokta(e, -d if eksi else d))
    return noktalar


def _sektor_sekmeleri(analizler: list) -> list[dict]:
    """Sektor -> (kod, ad, adet). Anlamli degilse BOS liste.

    Bos liste donunce sablon serit basmiyor. Tek secenekli bir sekme
    seridi, secenek sunuyormus gibi gorunup hicbir sey secmez.
    """
    from collections import Counter
    say = Counter(a.sektor for a in analizler if getattr(a, "sektor", ""))
    if len(say) < 2 or len(analizler) < 8:
        return []
    return [{"kod": slugla(ad), "ad": ad, "adet": n}
            for ad, n in say.most_common()]


def foto_dagit(haberler: list[dict], varlik_haritasi: dict,
               kayit) -> dict[str, object]:
    """Butun haberlere fotografi TEK SEFERDE, birbirini gorerek dagitir.

    Neden tek tek secilemiyor: `Kayit.sec` her haber icin BAGIMSIZ bir
    hash aliyor (`hash(adres) % havuz`). Bagimsiz secim, havuz buyuse
    bile carpismayi engellemiyor -- dogum gunu problemi. Olculdu: dort
    fotograflik jeopolitik havuzunda 19 haber vardi ve dagilim 9/4/3/3
    cikti; duzgun dagitilsa 5/5/5/4 olurdu. Yani tekrarin bir kismi
    havuzun darligindan, bir kismi SECIM YONTEMINDEN geliyordu.

    Burada her haber, o ana kadar EN AZ KULLANILMIS gorseli aliyor.
    Havuz haber sayisindan buyukse tekrar SIFIR; kucukse tekrar esit
    dagiliyor.

    ESKIDEN YENIYE isleniyor. Ters sirada islenseydi her yeni haber
    listenin basina girip kendinden sonraki herkesin gorselini
    kaydirirdi; boyle, yayimlanmis bir haberin gorseli havuz degismedigi
    surece sabit kaliyor ve yeni haber arta kalani aliyor.
    """
    if kayit is None:
        return {}
    sonuc: dict[str, object] = {}
    onceki = ""          # bir onceki satirin gorseli
    # SAYFASI OLMAYAN OGELER DE DAGITIMA GIRIYOR: canli akista onlarin
    # da yaninda kucuk gorsel var ve o gorseller de tekrarsiz olmali.
    sirali = sorted(
        haberler, key=lambda h: (h.get("tarih", ""), h.get("adres", "")))
    for h in sirali:
        adres = h.get("adres", "")
        # Havuz anahtari: once varlik, yoksa konu. `varlik_sec` ile ayni
        # kural -- birden fazla varlik varsa tohuma gore biri seciliyor.
        adaylar = [v for v in
                   (varlik_haritasi.get(adres, {}).get("varliklar") or [])
                   if kayit.havuz_yayin(v["kod"])]
        # BASLIKTA GECEN VARLIK ONCELIKLI.
        #
        # Eskiden adaylardan biri TOHUMA gore, yani rastgele seciliyordu.
        # Olculdu ve gorunur hataya yol acti:
        #   "Altin fiyatlarinda yukselis suruyor"  -> Hurmuz Bogazi haritasi
        #   "Altinin kilogram fiyati ... yukseldi" -> New York borsasi
        #   "ABD'de tarife iadeleri ..."           -> Ankara sokak fotografi
        # Ucunde de haber birden fazla varliga baglanmis (altin haberinde
        # Iran da geciyor) ve gorsel YANLIS olani anlatmis.
        #
        # Basligin kendisi haberin NEYLE ILGILI oldugunun en dogrudan
        # isareti. Baslikta adi gecen varlik varsa gorsel ondan seciliyor.
        if _dosya is not None and adaylar:
            bas = _dosya.katla(h.get("baslik") or h.get("baslik_kaynak") or "")
            gecen = [v for v in adaylar if _dosya.katla(v["ad"]) in bas]
            if gecen:
                adaylar = gecen
        if adaylar:
            i = int(hashlib.sha256((adres + "v").encode()).hexdigest(),
                    16) % len(adaylar)
            anahtar = adaylar[i]["kod"]
        else:
            anahtar = h.get("konu", "")
        # ART ARDA AYNI GORSEL VERILMIYOR.
        #
        # Dagitim kullanim sayisini dengeliyor ama SIRAYI gormuyordu;
        # canli akista iki komsu satir ayni gorseli alabiliyordu ve
        # okurun ikisini birlikte gordugu tek durum bu. Bir onceki
        # atama adaylardan cikariliyor -- havuzda tek gorsel varsa
        # elbette kaliyor.
        # ATIFSIZ LISANSLAR ONCELIKLI -- bkz. `foto.havuz_yayin`.
        # Atif satirini SILMEK CC BY icin ihlal; onun yerine atif
        # GEREKTIRMEYEN gorsel seciliyor. Sonuc okur icin ayni.
        havuz = kayit.havuz_yayin(anahtar)
        if onceki and len(havuz) > 1:
            havuz = [x for x in havuz if x.dosya != onceki] or havuz
        f = _en_az_kullanilan(havuz, adres)
        if f is not None:
            sonuc[adres] = f
            onceki = f.dosya

    # TEKRAR TAVANI: bir gorsel TAVAN'dan fazla gorunemez.
    #
    # Olculdu (2026-08-21):
    #     Jeopolitik  454 haber / 12 gorsel  -> her gorsel ~37 kez
    #     Borsa       190 haber /  9 gorsel  -> her gorsel ~21 kez
    #
    # Yukaridaki dengeleme, gorseli havuz icinde ESIT dagitiyor ama
    # havuz yeterince genis degilse esit dagilim da cok tekrar demek.
    # 37 kez donen bir fotograf artik illustrasyon degil duvar kagidi.
    #
    # Havuzu buyutmek bunu COZMEZ, cunku ikinci sikayet ayriydi:
    # "alakasiz". Havuz KONU duzeyinde -- "Jeopolitik" havuzundaki
    # Moskova fotografi, Yemen'deki liman saldirisi haberinin gorseli
    # degil. Genel bir fotograf belirli bir haberin kendisi olamaz ve
    # bu, havuza kac fotograf eklenirse eklensin degismez.
    #
    # Tavani asan haberler GORSELSIZ kaliyor. Bloomberg ve NYT'in
    # gorsel bulunmayan haberlerde yaptigi da bu: manset onde,
    # tipografi tasiyor. Tekrar eden alakasiz bir fotograf,
    # fotografsizdan KOTUDUR -- okuru yanlis yere baglar.
    # DOSYA -> HAVUZ haritasi. Tavan havuz basina hesaplaniyor ve
    # bunun icin bir gorselin hangi havuzdan geldigini bilmek gerek.
    # Kayit zaten bellekte; harita bir kez kuruluyor.
    if not _FOTO_HAVUZU:
        for _ad, _liste in kayit.veri.items():
            for _f in _liste:
                _FOTO_HAVUZU.setdefault(_f.get("dosya", ""), _ad)

    # TAVAN SABIT DEGIL, TALEBE GORE.
    # --------------------------------
    # Sabit 8'di ve olculdu (2026-08-23): 846 haber gorselsiz kaliyordu.
    # Matematik ilk bakista tutmuyordu -- 306 gorsel x 8 = 2.448 yuva,
    # 1.250 sayfa. Sorun toplamda degil KONU BAZINDAYDI:
    #
    #     Jeopolitik  576 sayfa / 12 gorsel  -> kapasite 96, acik 480
    #     Borsa       218 sayfa /  6 gorsel  -> kapasite 48, acik 170
    #
    # Ustteki gerekce hala gecerli: cok tekrar eden bir fotograf
    # illustrasyon degil duvar kagidi olur. Ama SIFIR gorsel de bir
    # cozum degil ve kullanicinin sikayeti buydu.
    #
    # Denge: tavan havuz basina talebe gore yukseliyor ama UST SINIRI
    # var. Boylece havuzu genis olan konu tavani zorlamiyor, dar olan
    # konu da sayfalarini bos birakmiyor.
    #
    # Asil cozum havuzu buyutmek ve o da yapiliyor (bkz.
    # `foto.HAVUZ_OZEL`); tavan yalnizca aradaki farki kapatiyor.
    from math import ceil
    havuz_boyu: dict[str, int] = {}
    talep: dict[str, int] = {}
    for adres, f in sonuc.items():
        havuz_adi = _FOTO_HAVUZU.get(f.dosya, "")
        talep[havuz_adi] = talep.get(havuz_adi, 0) + 1
    for ad in talep:
        havuz_boyu[ad] = max(1, len(kayit.havuz_yayin(ad)) if ad else 1)

    def tavan(dosya: str) -> int:
        ad = _FOTO_HAVUZU.get(dosya, "")
        t = talep.get(ad, 0)
        h = havuz_boyu.get(ad, 1)
        return min(FOTO_TAVAN_UST, max(FOTO_TEKRAR_TAVANI, ceil(t / h)))

    # TAVAN ARSIVDEN KESIYOR, BUGUNDEN DEGIL.
    # ----------------------------------------
    # Atama ESKIDEN YENIYE yapiliyor (gerekce yukarida: yayimlanmis bir
    # haberin gorseli sabit kalsin). Ama tavan da ayni sirada
    # uygulaniyordu ve sonucu sudur: kota eski haberlerde doluyor,
    # BUGUNUN haberlerine sira gelmeden bitiyor.
    #
    # Olculdu (2026-08-23): sitenin %62'sinde gorsel varken `/gundem/`
    # sayfasindaki 35 guncel kartin yalnizca 12'sinde vardi. Yani
    # gorseller vardi, OKURUN GORDUGU YERDE yoktu.
    #
    # Tavan artik YENIDEN ESKIYE tarıyor: kota once bugunun haberlerine
    # gidiyor, tasan kisim arsivden dusuyor. Atama sirasi degismedi --
    # degisen yalnizca hangi ucun kesildigi.
    #
    # Bunun bedeli: arsiv sayfalari zamanla gorsellerini kaybedebilir.
    # Kabul edildi; bir arsiv sayfasinin gorseli, bugunun mansetinin
    # gorselinden daha az okur goruyor.
    tarih_haritasi = {h.get("adres", ""): h.get("tarih", "")
                      for h in haberler}
    sayim: dict[str, int] = {}
    tavan_asan = 0
    for adres in sorted(sonuc, key=lambda a: tarih_haritasi.get(a, ""),
                        reverse=True):
        d = sonuc[adres].dosya
        sayim[d] = sayim.get(d, 0) + 1
        if sayim[d] > tavan(d):
            del sonuc[adres]
            tavan_asan += 1
    if tavan_asan:
        print(f"foto: {tavan_asan} haber gorselsiz birakildi "
              f"(tavan {FOTO_TEKRAR_TAVANI}-{FOTO_TAVAN_UST}, talebe gore)")
    return sonuc


#: Imzasi olmayan yazilarin kunyesi.
#:
#: Bu yazilari bir insan yazmiyor: gostergeler cekiliyor, hesap koda gomulu
#: kurallarla yapiliyor, metin sablondan uretiliyor. Kunyeye uydurma bir
#: yazar adi koymak -- mockup'ta oldugu gibi bes ayri isim ve vesikalik --
#: okura yalan soylemek olurdu. Uretici neyse o yaziliyor.
KURUM_IMZASI = ("Netaris Analiz", "Kural tabanlı üretim")


def yorum_kartlari(analizler: list, en_fazla: int = 6) -> list[dict]:
    """Ana sayfadaki "Yorum ve kose yazilari" seridi.

    IMZALI yazilar once. Kalan yerler otomatik analizlerle doluyor ve
    onlar KURUM_IMZASI ile basiliyor.
    """
    imzali = [a for a in analizler if a.imzali]
    imzasiz = [a for a in analizler if not a.imzali]
    kartlar = []
    for a in (imzali + imzasiz)[:en_fazla]:
        ad = a.yazar or KURUM_IMZASI[0]
        kartlar.append({
            "yol": a.yol,
            "baslik": a.baslik,
            "ozet": a.ozet,
            "yazar_adi": ad,
            "yazar_unvani": a.unvan or (a.kategori if a.imzali
                                        else KURUM_IMZASI[1]),
            # Vesikalik yok -- var olmayan insanin fotografi olmaz.
            # Bas harf hem imzali hem kurumsal kunyede calisiyor.
            "bas_harf": bicim_buyut(ad[:1]),
            "imzali": a.imzali,
        })
    return kartlar


def bicim_buyut(harf: str) -> str:
    """Turkce'ye gore buyutur: "i" -> "İ", "ı" -> "I".

    `str.upper()` "islem"i "ISLEM" yapiyor ve bas harf "I" cikiyor;
    dogrusu "İ". Tek harf icin bile onemli, cunku kunye dairesinde
    tek basina duruyor.
    """
    return harf.translate(str.maketrans({"i": "İ", "ı": "I"})).upper()


def kunye_rakamlari(analizler: list) -> list[dict]:
    """Ana sayfadaki guven seridi -- HEPSI GERCEK SAYIM.

    Hicbiri elle yazilmis bir hedef ya da yuvarlanmis bir pazarlama rakami
    degil: analiz sayisi klasordeki dosyadan, sirket sayisi KAP'tan cekilen
    defterden, gosterge sayisi cekilen seri sayisindan geliyor. Sitede
    "12.450 analiz" yazip 2 analiz yayimlamak, kurmaya calistigimiz guveni
    ilk gun bitirirdi.
    """
    kayit = KOK.parent / "haber_botu" / "kaynak" / "sirketler.json"
    sirket_sayisi = 0
    if kayit.exists():
        try:
            sirket_sayisi = json.loads(kayit.read_text(encoding="utf-8"))["sirket_sayisi"]
        except (json.JSONDecodeError, KeyError, OSError):
            sirket_sayisi = 0

    g = gostergeleri_yukle()
    gosterge_sayisi = len(g.get("kalemler", []))

    rakamlar = [{"sayi": f"{len(analizler)}", "etiket": "yayımlanmış analiz"}]
    if sirket_sayisi:
        rakamlar.append({
            "sayi": f"{sirket_sayisi:,}".replace(",", "."),
            "etiket": "BIST şirketi izleniyor",
        })
    if gosterge_sayisi:
        rakamlar.append({"sayi": f"{gosterge_sayisi}", "etiket": "küresel gösterge"})
    rakamlar.append({"sayi": "%100", "etiket": "hesaplama koddan"})
    return rakamlar


#: Haber konusu -> o haberle ilgili gosterge kodlari.
#: Haber sayfasina KENDI verimizi ekliyoruz: petrol haberinin yaninda
#: bizim Brent serimiz, faiz haberinin yaninda bizim getiri serimiz durur.
#: Boylece sayfa yalnizca ceviri degil, veriyle desteklenmis bir ozet olur.
#: Lisansi bizde OLMAYAN seriler -- degerleri yayimlanmiyor.
#: Tek kaynak `makro_uret_ucretsiz.LISANSSIZ_SERILER`; burada yeniden
#: yazmak yerine ORADAN okunuyor ki ikisi ayrisamasin. Modul
#: bulunamazsa bos kume: site kurulur ama denetim (`test_lisans.py`)
#: uyusmazligi yakalar.
try:
    from makro_uret_ucretsiz import LISANSSIZ_SERILER as LISANSSIZ_SERI
except ImportError:      # pragma: no cover -- yalnizca eksik kurulumda
    LISANSSIZ_SERI = frozenset()


KONU_GOSTERGELERI = {
    # LISANSSIZ SERILER CIKARILDI (SP500, VIXCLS). Bunlar FRED
    # uzerinden geliyor ama FRED onlari saglayicinin IZNIYLE
    # dagitiyor ve o izin bize gecmiyor. Gerekce:
    # `makro_uret_ucretsiz.LISANSSIZ_SERILER`.
    #
    # "Piyasa duzenlemesi" ve "Duzenleme" konularinda geriye
    # gosterge KALMIYOR: ikisi de yalnizca SP500 ve VIXCLS
    # tasiyordu. Listeden dustuler ve o konularda bolum HIC
    # BASILMIYOR -- eksik bolum, lisanssiz veriden iyidir.
    "Para politikası": ("DFF", "DGS2", "DGS10", "T10Y2Y"),
    "Enflasyon": ("DGS10", "T10Y2Y"),
    "Enerji": ("DCOILBRENTEU", "DCOILWTICO"),
    "Jeopolitik": ("DCOILBRENTEU", "DTWEXBGS"),
    "Bankacılık": ("DGS10",),
}


def ilgili_gostergeler(konu: str, gostergeler: dict) -> list[dict]:
    """Haberin konusuyla ilgili kendi gosterge verimizi dondurur.

    Ilgili gosterge yoksa BOS liste doner ve sayfada o bolum hic basilmaz --
    konuyla alakasiz bir gosterge koymak, veriyle destekliyormus gibi
    gorunup aslinda gurultu eklemek olur.
    """
    kodlar = KONU_GOSTERGELERI.get(konu, ())
    if not kodlar:
        return []
    bul = {k.get("kod"): k for k in gostergeler.get("kalemler", [])}
    return [bul[k] for k in kodlar if k in bul]


def gundem_yukle() -> dict:
    """Resmi kurum duyuru akisini okur.

    Dosya yoksa gundem bolumu hic basilmaz -- bos bir akis, guncellenmeyen
    bir bolum izlenimi verir.
    """
    yol = ICERIK / "gundem.json"
    if not yol.exists():
        return {}
    try:
        return json.loads(yol.read_text(encoding="utf-8-sig"))
    except (json.JSONDecodeError, OSError):
        return {}


def konuya_gore_serpistir(haberler: list[dict]) -> list[dict]:
    """Ayni GUN icindeki haberleri konulara gore donusumlu dizer.

    NEDEN
    -----
    Olculdu (2026-08-23): `/gundem/` sayfasindaki "Piyasa etkisi
    olanlar" bolumunde 35 kalemin 21'i jeopolitikti ve ILK ONUN
    DOKUZU ard arda jeopolitikti. Okur ust uste ayni rozeti gorup
    "burasi yalnizca jeopolitik yaziyor" sonucuna variyor; makro,
    emtia ve para politikasi kalemleri katlanma cizgisinin altinda
    kaliyordu.

    Sebep icerik degil SIRA: akis tarihe gore diziliyor ve ayni gune
    dusen kalemler TOPLAYICININ YAZMA SIRASINDA kaliyor. Tek bir
    ajanstan (FinancialJuice) toplu gelen jeopolitik haberler de
    dogal olarak yan yana duruyor.

    NE KORUNUYOR
    ------------
    KRONOLOJI GUN DUZEYINDE AYNEN KALIYOR. Gunler arasi sira
    degismiyor; yalnizca AYNI GUN icinde konular donusumlu diziliyor.

    Bunun yapilabilmesinin sebebi: gun ici sira zaten bilgi
    tasimiyordu. Kartlarda saat degil GUN yaziyor (120 kalem, 11
    farkli tarih), yani okurun ayirt edebilecegi tek zaman birimi
    gun. Saat bilgisi yayimlansaydi bu duzenleme yanlis olurdu.

    Konu icindeki sira da korunuyor: bir konunun ilk haberi yine o
    konunun ilki. Yani hicbir kalem "one cikarilmiyor", yalnizca
    komsulari degisiyor.
    """
    if not haberler:
        return []

    sonuc: list[dict] = []
    i = 0
    while i < len(haberler):
        # 1) Ayni tarihli blogu al -- liste zaten tarihe gore sirali.
        gun = haberler[i].get("tarih")
        j = i
        while j < len(haberler) and haberler[j].get("tarih") == gun:
            j += 1
        blok = haberler[i:j]
        i = j

        # 2) Blogu konulara ayir. Sozluk EKLENME SIRASINI koruyor,
        #    yani en erken gorulen konu once basliyor.
        kume: dict[str, list[dict]] = {}
        for h in blok:
            kume.setdefault(h.get("konu") or "", []).append(h)

        # 3) Her kumeyi blogun TAMAMINA orantili olarak yay.
        #
        #    Ilk yazimda basit donusumlu dagitim vardi (sirayla her
        #    kumeden bir tane). Olculdu: 9 jeopolitik / 3 makro / 2
        #    enerji girdisinde kucuk kumeler once tukeniyor ve sonda
        #    ALTI KALEMLIK tek konulu bir kuyruk kaliyordu -- yani
        #    duzeltmek istedigimiz yigilma listenin sonuna tasinmis
        #    oluyordu.
        #
        #    Burada her kalem kendi kumesi icindeki oransal konumunu
        #    aliyor: n kalemlik bir kumenin k'inci kalemi
        #    (k + 0,5) / n noktasina dusuyor. Buyuk kume butun blok
        #    boyunca esit araliklarla, kucuk kume de kendi araliginda
        #    dagiliyor.
        #
        #    Esitlikte buyuk kume once: ayni noktaya dusen iki kalemde
        #    baskin konunun onde olmasi, kucuk kumenin araya girmesini
        #    engellemiyor -- yalnizca sirayi belirliyor ve sonuc
        #    yeniden uretilebilir kaliyor.
        yerlesim: list[tuple[float, int, int, dict]] = []
        for sira, grup in enumerate(sorted(kume.values(), key=len,
                                           reverse=True)):
            n = len(grup)
            for k, h in enumerate(grup):
                yerlesim.append(((k + 0.5) / n, sira, k, h))
        yerlesim.sort(key=lambda x: (x[0], x[1], x[2]))
        sonuc.extend(h for _konum, _s, _k, h in yerlesim)
    return sonuc


def gundem_sirasi(haberler: list[dict]) -> list[dict]:
    """Serpistirmeyi SUZULEN ALT KUMELERE ayri ayri uygular.

    NEDEN AYRI AYRI
    ---------------
    Ilk yazimda serpistirme tum listeye bir kez uygulaniyordu ve
    olcum "duzeldi" dedi. Ama sayfa listeyi SUZUYOR:

        yorumlu = gundem.haberler | selectattr("yorumlanir")

    Suzgec, iyi dagilmis bir listeden secim yaptiginda dagilimi
    KORUMAZ. Olculdu: tum listede 2026-08-22 gunu Sirket haberleri
    24, Dis ticaret 12, Jeopolitik 11 iken; "piyasa etkisi olanlar"
    suzgecinden gecen 35 kalemin 21'i jeopolitikti. Cunku yorum
    uretilen haberler agirlikli olarak o konudan.

    Yani duzeltme GORUNMEYEN bir listeye uygulaniyordu; okurun
    gordugu iki liste (yorumlu ve rutin) hala yigilmis haldeydi.

    NASIL
    -----
    Her alt kume kendi icinde serpistiriliyor, sonra KENDI ESKI
    YERLERINE geri yaziliyor. Boylece:

      * genel liste sirasi (tarih azalan) aynen kaliyor,
      * yorumlu/rutin ayrimi ayni yerlerde duruyor,
      * ama her iki suzgec sonucu da konu bakimindan dagilmis oluyor.

    Yerine geri yazmak guvenli: serpistirme kalemleri GUN ICINDE
    dolastiriyor, gunler arasinda tasimiyor. Bu yuzden bir yuvanin
    tarihi ile ona yazilan kalemin tarihi hep ayni.
    """
    if not haberler:
        return []

    sonuc = list(haberler)
    for deger in (True, False):
        yuvalar = [i for i, h in enumerate(haberler)
                   if bool(h.get("yorumlanir")) is deger]
        if len(yuvalar) < 2:
            continue
        dizilmis = konuya_gore_serpistir([haberler[i] for i in yuvalar])
        for yuva, h in zip(yuvalar, dizilmis):
            sonuc[yuva] = h
    return sonuc


def gostergeleri_yukle() -> dict:
    """Ust seritteki gosterge verisini okur.

    Dosya yoksa serit hic basilmaz -- bos ya da yer tutucu bir serit,
    olmayan bir veri akisi varmis izlenimi verir.
    """
    yol = ICERIK / "gostergeler.json"
    if not yol.exists():
        return {}
    try:
        return json.loads(yol.read_text(encoding="utf-8-sig"))
    except (json.JSONDecodeError, OSError):
        return {}


def serit_veri_tarihi(g: dict) -> str:
    """Serit kalemlerinin EN YENI veri tarihi -- gorunur etiket icin.

    NEDEN GEREKLI
    -------------
    Kullanici "fiyat hic islemedi, cektigimizden beri piyasa kapali"
    dedi. Serit dogru calisiyordu: eski kalemler `bayat` isaretli ve
    gun sayisi yaziyor. Ama TARIH yalnizca `title` ozniteligindeydi --
    yani fareyi uzerine getiren masaustu okuru goruyor, TELEFONDA
    KIMSE gormuyor.

    Sayi tek basina "canli fiyat" izlenimi veriyor. Tarih gorununce
    ayni sayi "21 Agustos kapanisi" oluyor ve yanlis anlama kalkiyor.

    NEDEN "PIYASA KAPALI" YAZMIYORUZ
    Sayfa statik ve gunde birkac kez uretiliyor; insa aninda dogru olan
    "kapali" bilgisi, okur sayfayi acinca yanlis olabilir. Veri tarihi
    ise NE ZAMAN OKUNURSA OKUNSUN dogru kalir.
    """
    # GELECEK TARIHLI KALEM ETIKETI BELIRLEMEZ.
    # ----------------------------------------
    # Olculdu (2026-08-23): TCMB kuru `2026-08-24` tarihliydi -- YARIN.
    # Sebep TCMB'nin bir sonraki is gunu icin gecerli kuru onceden
    # yayimlamasi; kalemin kendisi dogru. Ama seridin tamamini
    # "24 Ağustos verileri" diye etiketlemek, 18 Agustos tarihli
    # Brent'i de o gune aitmis gibi gostermek olurdu.
    #
    # Etiket BUGUNU ASMIYOR. Ileri tarihli kalemin kendi tarihi
    # `title` ozniteliginde duruyor ve orada da dogru.
    bugun = datetime.now().strftime("%Y-%m-%d")
    tarihler = [k.get("tarih") for k in (g.get("kalemler") or [])
                if k.get("tarih") and k["tarih"] <= bugun]
    return max(tarihler) if tarihler else ""


def istanbul_bugun():
    """Istanbul takvim gunu (UTC+3, yaz saati yok).

    `date.today()` CI kosucusunda UTC gunu veriyor; haber kayitlarinin
    `tarih`i ise Istanbul gunu. OLCULDU (2026-12-20 21:20 UTC = 21
    Aralik 00:20 TR): haber haritasi 19, 20 ve 21 Aralik'i birlikte
    tasiyordu -- pencere UTC'nin "bugun"unden sayildigi icin bir gun
    geride kaliyordu.
    """
    from datetime import datetime, timedelta, timezone  # noqa: PLC0415
    return (datetime.now(timezone.utc) + timedelta(hours=3)).date()


def son_dakika_sec(haberler: list[dict], bugun: str = "") -> list[dict]:
    """Son dakika seridi: KRITIK katman ve YALNIZCA BUGUNUN haberi.

    Kontrol raporu (2026-12-20): 20 Aralik'ta serit hala 17 Aralik
    tarihli PPK haberlerini "son dakika" diye donduruyordu -- kritik
    katman zamandan bagimsizdi, yeni kritik haber gelmedikce eski
    kaliyordu.

    Istek "son 12 saat" idi; haber kayitlari SAAT tasimiyor (yalnizca
    tarih), yani 12 saat olculemez. Olculebilen en siki pencere
    Istanbul saatiyle BUGUN. Hicbiri yoksa liste bos ve serit hic
    basilmiyor (bkz. temel.html).
    """
    if not bugun:
        from datetime import datetime, timedelta, timezone  # noqa: PLC0415
        bugun = (datetime.now(timezone.utc) + timedelta(hours=3)).strftime("%Y-%m-%d")
    return [
        h for h in haberler
        if h.get("yorumlanir") and h.get("katman") == "kritik"
        and (h.get("tarih") or "")[:10] == bugun
    ][:6]


def son_is_gunu_mu(veri_tarihi: str, bugun: str = "") -> bool:
    """Hafta sonu seridin tarihi "son is gunu" diye isaretlensin mi?

    Kontrol raporu (2026-12-20): pazar gunu serit "18 Aralik 2026
    verileri" diyordu -- dogru, ama okura ESKI gibi gorunuyordu. Hafta
    sonu yeni veri yok; etiketin bunu soylemesi yeter.

    Yalnizca insa gunu cumartesi/pazar VE veri o hafta sonundan hemen
    onceki cuma ise. "Piyasa kapali" yazilmiyor (bkz. yukaridaki
    gerekce): "son is gunu" ise ne zaman okunursa okunsun dogru.
    """
    from datetime import date, timedelta                # noqa: PLC0415
    if not veri_tarihi:
        return False
    b = date.fromisoformat(bugun) if bugun else istanbul_bugun()
    if b.weekday() < 5:
        return False
    cuma = b - timedelta(days=b.weekday() - 4)
    return veri_tarihi == cuma.isoformat()


#: Seritte GORUNEN ad -- veri anahtari degismiyor (`DXY` baska
#: eslemelerde anahtar). FRED `DTWEXBGS` Fed'in GENIS dolar endeksi;
#: piyasada bilinen ICE DXY (~100) degil, ~125'te. "DXY" yazmak okuru
#: yanlis karsilastirmaya itiyordu (kontrol raporu 2026-12-20).
SERIT_GORUNEN_AD = {
    "DXY": "Dolar endeksi (Fed, geniş)",
}


#: Fotograf defteri. BIR KEZ aciliyor -- her yazi icin yeniden okumak
#: ayni JSON'u onlarca kez ayristirmak olurdu. Hem analiz hem arsiv
#: sayfalari ayni defteri kullaniyor; `Kayit()` var olan defteri acar,
#: indirme YAPMAZ (site uretimi sirasinda ag istegi olmamali).
_foto_defteri = None


def foto_defteri():
    global _foto_defteri
    if _foto_defteri is None and _foto is not None:
        _foto_defteri = _foto.Kayit()
    return _foto_defteri


def analizleri_yukle() -> list[Analiz]:
    klasor = ICERIK / "analizler"
    liste: list[Analiz] = []
    _foto_kayit = foto_defteri()

    for yol in sorted(klasor.glob("*.md")):
        b = ayristir(yol)
        tarih = b.al("tarih", datetime.now().strftime("%Y-%m-%d"))
        baslik = b.al("baslik", yol.stem)
        skor = b.al("skor") or None

        kod = b.al("kod")
        kategori = b.al("kategori", "Bilanço Analizi")

        # Gorsel yazinin kendi rakamlarindan cizilir. Grafik verisi yoksa
        # sade zemin uretilir -- temsili/uydurma bir grafik CIZILMEZ.
        # GRAFIK VERISI YOKSA GOVDEDEN OKUNUYOR.
        # 298 analizde `grafik:` alani bostu ve yerine dekoratif bir
        # dalga ciziliyordu; oysa ayni sayfanin govdesinde gercek
        # rakamlar duruyor. Bkz. `govdeden_grafik`.
        _ham = b.al("grafik")
        _tur = b.al("grafik_tur")
        _govde_nokta = [] if _ham else govdeden_grafik(b.govde_md)
        if _govde_nokta:
            gorsel_svg = gorsel.sutun_grafik(
                b.al("grafik_kod") or (kod if kod and kod != "MAKRO" else ""),
                gorsel.kisa_unvan(b.al("sirket") or baslik), _govde_nokta)
        else:
            gorsel_svg = gorsel.uret(
                tur=_tur,
                ham=_ham,
                kod=b.al("grafik_kod") or (kod if kod and kod != "MAKRO"
                                            else ""),
                konu=b.al("sirket") or baslik,
                birim=b.al("grafik_birim"),
            )
        # Amblem BIR KEZ uretiliyor: hem satir ici (detay sayfasi)
        # hem dosya (liste kartlari) ayni ciktidan geliyor.
        _amb_svg = sirket_gorseli(
            b.al("kod"), b.al("sirket"), b.al("sektor"), b.al("donem"))
        foto_yol, foto_atif = analiz_fotografi(_foto_kayit, baslik, kategori, kod)

        # Govde ve bolum basliklari TEK gecisten geliyor. Basliklari
        # uretilmis HTML uzerinde ikinci kez aramak, ayni seyi iki
        # yerde hesaplamak olurdu.
        _govde_html, _bolumler = md_html_bolumlerle(b.govde_md)

        liste.append(
            Analiz(
                slug=b.al("slug") or slugla(yol.stem),
                baslik=baslik,
                ozet=b.al("ozet"),
                sirket=b.al("sirket"),
                kod=kod,
                donem=b.al("donem"),
                kategori=kategori,
                tarih=tarih,
                tarih_tr=tarih_tr(tarih),
                veri_kaynagi=b.al("veri_kaynagi", "KAP finansal tabloları"),
                kurgusal=b.al("kurgusal", "hayir").lower() in ("evet", "yes", "true"),
                skor=skor,
                kapsam=b.al("kapsam", "100"),
                kriterler=b.kriterler,
                govde=_govde_html,
                bolumler=tuple(_bolumler),
                ozet_yineli=ozet_govdede_tekrarlaniyor(
                    b.al("ozet"), _govde_html),
                sektor=b.al("sektor"),
                gorsel_svg=gorsel_svg,
                # STOK FOTOGRAF KALDIRILDI.
                # Olculdu: 384 bilanco analizinin hepsinde konu
                # havuzundan gelen bir fotograf vardi ve havuz KONUYA
                # gore seciyor, sirkete gore degil. "Gayrimenkul"
                # analizinin ustunde rastgele bir bina duruyordu;
                # okurun sorusu ("hangi sirket") ile gordugu sey
                # arasinda bag yoktu.
                #
                # Yerine sirket amblemi: BIST kodu + sektor rengi.
                # Uretilmis bir isaret oldugu icin lisans sorunu yok ve
                # HICBIR ZAMAN alakasiz olmuyor.
                #
                # `foto` alani BOS BIRAKILIYOR, silinmiyor: makro ve
                # sektor yazilari gibi sirketi olmayan analizlerde
                # fotograf hala anlamli olabilir.
                foto="",
                foto_atif="",
                # Sayfa amblemi gosteriyor; PAYLASIM KARTI gorselsiz
                # kalmasin diye ayni fotograf yalnizca `og:image`
                # icin tutuluyor (bkz. `og_foto`).
                og_foto=foto_yol,
                amblem_svg=_amb_svg,
                amblem_yol=amblem_dosyasi(_amb_svg),
                kelime=len(b.govde_md.split()),
                kaynaklar=tuple(
                    x.strip() for x in b.al("kaynaklar").split(",") if x.strip()
                ),
                sayimlar=tuple(
                    tuple(p.strip() for p in parca.split("|", 1))  # type: ignore[misc]
                    for parca in b.al("sayimlar").split(";")
                    if "|" in parca
                ),
                yazar=b.al("yazar"),
                unvan=b.al("unvan"),
            )
        )

    # En yeni en ustte
    liste.sort(key=lambda a: (a.tarih, a.slug), reverse=True)
    return liste


#: `kod` alaninda VARLIK degil TUR bildiren degerler.
#:
#: NEDEN AYRI DURUYOR -- olculdu 2026-09-16.
#:
#: `guncel_olanlar` ayni varligin ayni turdeki analizinden yalnizca
#: en gunceli birakiyor ve olcutu `(kategori, kod)`. Olcut `kod`un
#: bir KONUYU adlandirdigini varsayiyor -- BTC, ETH, AKBNK gibi.
#:
#: `uret_olay.py` ise her olay analizine sabit `kod="OLAY"` yaziyor
#: (satir 377). Yani 208 FARKLI olay ayni imzayi tasiyor:
#:
#:     UK Core CPI MoM Actual 0.3%
#:     Zcash climbs 6% as majors slide ahead of Fed rate decision
#:     Japonya Merkez Bankasi politika faizini 31 yilin zirvesine cikardi
#:
#: Olculdu: ('Makro','OLAY') altinda 208 sayfa var ve 208'i de FARKLI
#: baslik tasiyor -- %100. Karsilastirma icin ('Teknik Gorunum','BTC')
#: 34 sayfada 18 tekil baslik (%53), yani orada eleme dogru calisiyor.
#:
#: Sonuc agirdi: 207 ozgun analiz hem listelerden dusuyor hem
#: `noindex` aliyordu. Olculdu: elenen 380 analizin 380'ine site
#: icinden HIC baglanti yok. Dosya olarak varlar, deger olarak yoklar.
#:
#: Bir varsayimin sebebi olmus: `kod` bir zamanlar hep varlik koduydu.
YER_TUTUCU_KOD = frozenset({"OLAY"})


def gecersiz_kilindi(a: "Analiz", gorulen: set) -> bool:
    """Bu analizin yerini DAHA YENI bir surum aldi mi.

    "Gecersiz kilinma" bir KONU iliskisi: ayni konunun daha yeni
    olcumu yayimlandiysa eskisi tekrar sayilir. Konu kimligi `kod`tan
    geliyor ve `kod` bir konu adlandirmiyorsa (bkz. `YER_TUTUCU_KOD`)
    boyle bir iliski KURULAMAZ -- her olay kendi basina icerik, tipki
    elle yazilmis yazilar gibi.

    `gorulen` cagirandaki kumeyi GUNCELLIYOR: liste yeniden eskiye
    dogru geziliyor, ilk gorulen en yenisi.
    """
    if not a.kod or a.kod in YER_TUTUCU_KOD:
        return False
    imza = (a.kategori, a.kod)
    if imza in gorulen:
        return True
    gorulen.add(imza)
    return False


def guncel_olanlar(analizler: list[Analiz]) -> list[Analiz]:
    """Yinelenen otomatik analizlerden yalnizca EN GUNCELINI birakir.

    NEDEN GEREKLI -- misafir gozuyle olculdu:
    Ana sayfadaki 16 analizin 13'u birbirinin ayniydi.

        Bitcoin: 200 gunluk ortalamanin %10,0 altinda      (3 gun)
        Ethereum: 200 gunluk ortalamanin %10,1 altinda     (3 gun)
        Altin: 200 gunluk ortalamanin %11,6 altinda        (3 gun)
        Brent %41,7 yukselip geri cekildi: ...             (4 gun, AYNI baslik)

    Teknik gorunum ve makro ozet her gun yeniden uretiliyor; dun ile
    bugun arasindaki fark birkac ondalik. Okur icin bu bir arsiv degil,
    tekrar. Ustelik ayni baslik dort ayri adreste durdugu icin arama
    motoruna da yinelenen icerik sinyali gidiyor.

    ELEME LISTEDE, DOSYADA DEGIL: eski sayfalar yayimlanmaya devam
    ediyor, adresleri kirilmiyor. Yalnizca listelerde en guncel surum
    gorunuyor.

    Olcut `(kategori, kod)`: ayni varligin ayni turdeki analizi. Elle
    yazilmis yazilarda `kod` bos oldugu icin onlar HIC elenmez -- her
    biri kendi basina icerik.
    """
    gorulen: set[tuple[str, str]] = set()
    cikti: list[Analiz] = []
    for a in analizler:                       # liste zaten yeniden eskiye
        if not a.kod:
            cikti.append(a)
            continue
        imza = (a.kategori, a.kod)
        if imza in gorulen:
            continue
        gorulen.add(imza)
        cikti.append(a)
    return cikti


@dataclass
class Sayfa:
    slug: str
    baslik: str
    ozet: str
    govde: str

    @property
    def yol(self) -> str:
        return f"/{self.slug}/"


@dataclass
class Bolum:
    """Hakkimizda sayfasindaki tek bir alt bolum."""

    capa: str
    baslik: str
    ozet: str
    govde: str


#: Hakkimizda sayfasina EKLENEN alt bolumler.
#:
#: BOS BIRAKILDI (2026-08-28). Once yayin ilkeleri, kunye ve gizlilik
#: metinleri bu sayfanin ALTINA ekleniyordu ve sonuc, tek bir sayfada
#: toplanan bir hukuk dokumantasyonuydu: KVKK, cerezler, TradingView,
#: Google Analytics, IP adresleri ve yirmi satirlik skor metodolojisi
#: hep birlikte.
#:
#: Hakkimizda sayfasinin isi okura KIM OLDUGUMUZU ve NE YAPTIGIMIZI
#: anlatmak. Hukuki metinler kendi adreslerinde duruyor
#: (`BAGIMSIZ_SAYFALAR`) -- boylece hem bu sayfa okunabilir kaliyor
#: hem de o metinlere dogrudan baglanti verilebiliyor.
#:
#: Yapi SILINMEDI: birlestirme gerekirse buraya bir slug eklemek
#: yeterli.
HAKKIMIZDA_SIRASI: tuple[str, ...] = ()

#: Kendi adresinde yayimlanan bagimsiz sayfalar.
#:
#: `/hakkimizda/#gizlilik` gibi eski capalara verilen baglantilar
#: `_redirects` ile yeni adreslere yonlendiriliyor -- disaridan gelen
#: ve paylasilmis baglantilar kirilmasin.
BAGIMSIZ_SAYFALAR = ("yayin-ilkeleri", "metodoloji", "gizlilik", "kunye")

#: Sayfa ici gezinmede h2 basliklarini yakalar. Capalar markdown'da
#: "{#capa}" ile elle verilir; boylece baglantilar baslik metni degisse
#: bile kirilmaz.
_H2_DESEN = re.compile(r'<h2 id="([^"]+)">(.*?)</h2>', re.S)


@dataclass
class Hakkimizda:
    lead: str
    govde: str
    bolumler: list[Bolum]
    #: (capa, baslik) ciftleri -- sayfa ici gezinme icin
    gezinme: list[tuple[str, str]]


@dataclass
class DuzSayfa:
    """Kendi adresinde yayimlanan bagimsiz icerik sayfasi."""

    slug: str
    baslik: str
    ozet: str
    govde: str


def duz_sayfalar() -> list[DuzSayfa]:
    """`BAGIMSIZ_SAYFALAR` icindeki markdown dosyalarini okur.

    Basliklar INDIRILMIYOR: bu sayfalar kendi basina duruyor, yani
    `h2` gercekten ikinci seviye. Birlestirilirken indirmek gerekiyordu
    cunku sayfanin `h1`i zaten "Hakkimizda"ydi.
    """
    cikti: list[DuzSayfa] = []
    for ad in BAGIMSIZ_SAYFALAR:
        yol = ICERIK / "sayfalar" / f"{ad}.md"
        if not yol.exists():
            continue
        b = ayristir(yol)
        cikti.append(DuzSayfa(
            slug=b.al("slug") or slugla(yol.stem),
            baslik=b.al("baslik", yol.stem),
            ozet=b.al("ozet", ""),
            govde=md_html(b.govde_md),
        ))
    return cikti


def hakkimizda_yukle() -> Hakkimizda | None:
    """Giris metnini ve yasal bolumleri tek sayfada birlestirir.

    Dosyalar AYRI kaliyor -- birlestirme insa aninda yapiliyor. Elle
    kopyalamak, dort metni tek dosyaya yapistirmak demek olurdu ve sonraki
    duzenlemede hangisinin guncel oldugu karisirdi.
    """
    giris_yolu = ICERIK / "sayfalar" / "hakkimizda.md"
    if not giris_yolu.exists():
        return None

    g = ayristir(giris_yolu)
    giris_html = md_html(g.govde_md)

    # Giris icindeki h2'ler dogrudan gezinmeye girer
    gezinme = [
        (capa, re.sub(r"<[^>]+>", "", baslik).strip())
        for capa, baslik in _H2_DESEN.findall(giris_html)
    ]

    bolumler: list[Bolum] = []
    for ad in HAKKIMIZDA_SIRASI:
        yol = ICERIK / "sayfalar" / f"{ad}.md"
        if not yol.exists():
            continue
        b = ayristir(yol)
        capa = b.al("slug") or slugla(yol.stem)
        baslik = b.al("baslik", yol.stem)
        bolumler.append(
            Bolum(
                capa=capa,
                baslik=baslik,
                ozet=b.al("ozet", ""),
                govde=md_html(_basliklari_indir(b.govde_md)),
            )
        )
        gezinme.append((capa, baslik))

    return Hakkimizda(
        lead=g.al("lead", ""),
        govde=giris_html,
        bolumler=bolumler,
        gezinme=gezinme,
    )


# ---------------------------------------------------------------------------
# Yazma
# ---------------------------------------------------------------------------

#: Kart gorsellerinin toplu kunyesi bu isaretin yerine yaziliyor.
_KUNYE_ISARETI = "</footer>"

#: `<figure>` disinda basilan havuz gorseli -- HER BOY.
#:
#: ESKI HALI `/k/` BOYUNU DISLIYORDU ve gerekcesi su varsayimdi:
#: "onlar 40 piksel ve zaten ayni sayfada buyugu kunyeli basiliyor."
#:
#: VARSAYIM SEBEBINI ASTI. Olculdu (2026-10-03, uretilen ciktinin
#: tamami taranarak):
#:
#:   lisansli foto tasiyan sayfa          807
#:   yalnizca `/k/` tasiyan               1   -> /index.html
#:   o sayfadaki lisansli foto            48
#:   o sayfada kunye                      YOK
#:   hem `/k/` hem baska boy tasiyan      0
#:
#: Yani ana sayfadaki kart gorsellerinin TAMAMI `/k/` boyundan
#: geliyor ve buyuk surumleri o sayfada HIC basilmiyor -- dolayisiyla
#: 48 lisansli fotograf atifsiz yayimlaniyordu. CC BY atfi zorunlu ve
#: bu, sitenin en cok gorulen sayfasiydi.
#:
#: Fonksiyonun kendi yorumu ayni tuzagi daha once de yasamis:
#: "Kart gorselleri artik `/o/` yolundan basiliyor ama defterde
#: `/statik/foto/` yaziyor... eslesme kacinca kunye URETILMEDI."
#: Ayni sinif, bu kez `/k/` ile.
#:
#: DISLAMA KALDIRILDI, cift kunye riski YOK: hicbir sayfa hem `/k/`
#: hem baska boy tasimiyor (olculdu, 0) ve atiflar `kisa_atif`
#: uzerinden ZATEN tekilleniyor -- ayni fotografin iki boyu ayni
#: atfi uretir.
#:
#: Depoda bunu yakalayan sinama ZATEN vardi (`test_lisans_atfi.py`)
#: ve veri gizli kusuru gorunur kildigi anda KIRMIZI yandi. Bu satiri
#: daraltan bir degisiklik ayni sinamayi yine kirmizi yakar.
_KART_GORSELI = re.compile(r'src="(/statik/foto/[^"]+)"')


def _foto_kunyeleri(html_metni: str) -> str:
    """Sayfadaki kunyesiz kart gorselleri icin toplu atif satiri.

    NEDEN: CC BY atfi ZORUNLU ve bu projenin kendi kurali da oyle
    ("atifi dusuren bir kod degisikligi lisansi ihlal eder").
    Haber sayfasindaki buyuk gorsel `<figure>` icinde kunyesiyle
    basiliyor -- olculdu, 417'nin 417'si. Ama LISTE sayfalarindaki kart
    gorselleri figure disinda ve kunyesizdi: 48 gorsel.

    Kart basina kunye yazmak izgarayi bozar; kabul edilen yontem
    sayfanin altinda toplu atif. Tekrar edenler bir kez yaziliyor.

    BURADA, sablonda DEGIL: her liste sablonuna ayri ayri eklemek,
    birinde unutuldugunda sessizce ihlal demekti. `yaz` butun
    sayfalarin tek gecis noktasi.
    """
    if _foto is None:
        return ""
    yollar = set(_KART_GORSELI.findall(html_metni))
    # Zaten figure icinde kunyeli basilanlar cikariliyor.
    for m in re.finditer(r"<figure[^>]*>.*?</figure>", html_metni, re.S):
        if "figcaption" in m.group():
            yollar -= set(_KART_GORSELI.findall(m.group()))
    if not yollar:
        return ""
    kayit = foto_defteri()
    if kayit is None:
        return ""
    # BOY KLASORU AYRISTIRILIYOR.
    #
    # Kart gorselleri artik `/statik/foto/o/<ad>` (400 piksel) yolundan
    # basiliyor ama defterde `/statik/foto/<ad>` yaziyor. Ilk yazimda
    # birebir karsilastirma yapiyordum ve eslesme kacinca kunye
    # URETILMEDI -- denetim yakaladi: "bilancolar" ve "yorum"
    # sayfalarinda "1 gorsel ATIFSIZ basiliyor" hatasi. Ayni gorselin
    # farkli boyu ayni gorseldir; atif da aynidir.
    adlar = {y.rsplit("/", 1)[-1] for y in yollar}
    atiflar = []
    for f in (x for liste in kayit.veri.values() for x in liste):
        if f["dosya"].rsplit("/", 1)[-1] in adlar:
            k = _foto.Foto(**f).kisa_atif
            if k not in atiflar:
                atiflar.append(k)
    if not atiflar:
        return ""
    return ('<p class="foto-kunye-toplu">Görseller: '
            + " · ".join(html.escape(a) for a in sorted(atiflar))
            + "</p>\n")


def yaz(goreli: str, icerik: str) -> pathlib.Path:
    hedef = CIKTI / goreli.lstrip("/")
    hedef.parent.mkdir(parents=True, exist_ok=True)
    if goreli.endswith(".html") and _KUNYE_ISARETI in icerik:
        kunye = _foto_kunyeleri(icerik)
        if kunye:
            icerik = icerik.replace(
                _KUNYE_ISARETI, kunye + _KUNYE_ISARETI, 1)
    hedef.write_text(icerik, encoding="utf-8")
    return hedef


def arama_dizini(analizler: list[Analiz],
                 haberler: list[dict] | None = None,
                 sayfalar: list | None = None,
                 hakkimizda=None) -> str:
    """Istemci tarafi arama icin dizin.

    Sunucusuz bir sitede arama iki yolla yapilir: ucuncu parti arama
    hizmeti (harici istek, gizlilik yuku) ya da tarayicida calisan kucuk
    bir dizin. Ikincisi secildi -- hicbir sey disariya gitmiyor.

    HABERLER DE DIZINE GIRIYOR -- girmiyorlardi.
    -------------------------------------------
    Olculdu: dizinde 183 kayit vardi ve hepsi arastirmaydi. Sitenin
    1.251 HABER SAYFASI HIC ARANAMIYORDU. "Fed" arayan okur, Fed
    hakkinda 384 haber varken bos ekran goruyordu.

    Bu, eksik ozellik degil SESSIZ BIR BOSLUKTU: arama kutusu vardi,
    calisiyordu ve hicbir hata vermiyordu -- yalnizca icerigin dortte
    ucunu gormuyordu.

    ESLESME METNI ISTEMCIDE KURULUYOR
    ---------------------------------
    Once her kayitta hazir bir `a` alani vardi: baslik + ozet + konu,
    diakritiksiz. Haberler eklenince dizin 903 KB'a cikti ve o alanin
    neredeyse tamami AYNI KAYDIN diger alanlarinin kopyasiydi.

    `ara.js` icindeki `KATLAMA` tablosu ile buradaki `_SLUG_ESLEME`
    BIREBIR AYNI, yani istemci ayni metni kendisi uretebiliyor.
    Alan cikarilinca dizin ucte bir kuculdu.

    Iki tablonun ayrisma riski var ve bu gercek: birini duzeltip
    digerini unutmak bu depoda birkac kez yasandi. Bu yuzden
    `test_arama.py` ikisinin ayni oldugunu SINIYOR -- ayrisirsa
    "hurmuz" yazan okur "Hürmüz"u bulamaz ve hicbir hata gorunmez.

    HABER KAYDI DAHA YALIN
    ----------------------
    Dizin `/ara/` sayfasi acilinca indiriliyor (her sayfada degil), ama
    yine de gereksiz alan tasimasin: haberde `kod`, `sirket` ve okuma
    suresi yok. Eslesme metnine ozet DE giriyor, cunku okurun aradigi
    kelime cogu zaman baslikta degil.
    """
    kayitlar = [
        {
            "tur": "arastirma",
            "b": a.baslik,
            "o": a.ozet,
            "y": a.yol,
            "k": a.kategori,
            "kod": a.kod if a.kod not in ("MAKRO", "YORUM") else "",
            "s": a.sirket,
            "t": a.tarih_tr,
            "d": a.okuma_dk,
        }
        for a in analizler
    ]
    for h in (haberler or []):
        # SAYFASI OLMAYAN HABER DIZINE GIRMEZ: arama sonucu tiklanamayan
        # bir satir olurdu.
        if not h.get("yol"):
            continue
        ozet = (h.get("neden_onemli") or h.get("ozet") or "")[:180]
        kayitlar.append({
            "tur": "haber",
            "b": h.get("baslik", ""),
            "o": ozet,
            "y": h["yol"],
            "k": h.get("konu", ""),
            "t": h.get("tarih_gorunur") or h.get("tarih", ""),
            # Kurum aranabilir olmali ama kartta gorunmuyor: ayri alan.
            "kr": h.get("kurum", ""),
        })
    # SABIT SAYFALAR DA DIZINE GIRIYOR -- girmiyorlardi.
    #
    # Olculdu (2026-08-28): dizinde 1.484 kayit vardi; 214 arastirma,
    # 1.270 haber ve SIFIR sayfa. "Metodoloji", "gizlilik" ya da
    # "kunye" arayan okur bos ekran goruyordu.
    #
    # Bu, yukarida haberler icin anlatilan bosluğun aynisi: arama
    # kutusu var, calisiyor, hata vermiyor -- yalnizca aradiginiz
    # sayfayi gormuyor. Ustelik metodoloji sayfasi bugun ayrildi, yani
    # sitenin en yeni ve en aranabilir metinlerinden biri.
    #
    # Maliyet ihmal edilebilir: bes kayit, 628 KB'lik dizinde ~3 KB.
    for s in (sayfalar or []):
        kayitlar.append({
            "tur": "sayfa",
            "b": s.baslik,
            "o": s.ozet,
            "y": f"/{s.slug}/",
            "k": "Sayfa",
        })
    # HAKKIMIZDA AYRI YOLDAN URETILIYOR ve bu yuzden ilk eklemede
    # dizinin DISINDA kaldi: dort sayfa girdi, o girmedi. Ayri kod
    # yolu, ayri unutma -- bu depoda tanidik bir desen.
    if hakkimizda is not None:
        kayitlar.append({
            "tur": "sayfa",
            "b": "Hakkımızda",
            "o": hakkimizda.lead,
            "y": "/hakkimizda/",
            "k": "Sayfa",
        })
    return json.dumps(kayitlar, ensure_ascii=False, separators=(",", ":"))


def _ara_metni(metin: str) -> str:
    """Arama icin normalize eder: diakritik atilir, kucuk harfe cevrilir.

    Turkce'de kullanici "bilanco" yazip "bilanço" bulmayi bekler. Diakritigi
    her iki tarafta da atmadan bu eslesme olmaz -- ifade taramasinda
    yasadigimiz tuzagin aynisi.
    """
    return metin.translate(_SLUG_ESLEME).lower()


def opml_uret(beslemeler: list[dict]) -> str:
    """Butun beslemeleri TEK DOSYADA paketler.

    NEDEN VAR
    ---------
    Olculdu (2026-09-24): on iki konu beslemesi uretilmisti ve her
    biri YALNIZCA kendi hub'indan baglaniyordu -- on iki besleme,
    on iki bag, hepsi kendine. Zaten o sayfada olmayan kimse
    varliklarindan haberdar olamiyordu.

    Bu, depoda tekrarlayan bir kusur: CEVAP URETILIYOR AMA
    OKUNABILIR DEGIL. Beslemelerin kendisi dogruydu; eksik olan
    onlara giden yoldu.

    OPML, besleme okuyucularinin ortak ice aktarma bicimi (Feedly,
    Inoreader, NetNewsWire). Tek dosya, tek tik, hepsi ekleniyor --
    ve bir gazeteciye ya da toplayiciya verilecek TEK bag oluyor.
    """
    satir = []
    for b in beslemeler:
        satir.append(
            '    <outline type="rss" '
            f'text="{html.escape(b["ad"], quote=True)}" '
            f'title="{html.escape(b["ad"], quote=True)}" '
            f'xmlUrl="{SITE["adres"]}{b["yol"]}" '
            f'htmlUrl="{SITE["adres"]}{b.get("sayfa") or chr(47)}"/>'
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<opml version="2.0">\n'
        "  <head>\n"
        f"    <title>{html.escape(SITE['ad'])} beslemeleri</title>\n"
        f"    <ownerName>{html.escape(SITE['ad'])}</ownerName>\n"
        f"    <dateCreated>{datetime.now(timezone.utc).strftime('%a, %d %b %Y %H:%M:%S +0000')}</dateCreated>"
        + chr(10)
        + "  </head>\n  <body>\n"
        + "\n".join(satir)
        + "\n  </body>\n</opml>\n"
    )

#: Bir analiz sayfasinda gosterilecek en fazla sektor akrani.
#:
#: Dort: okurun tarayabilecegi kadar az, "ilgili" hissi verecek kadar
#: cok. Sinirsiz birakmak Gayrimenkul sektorunde 50 bag demekti ve o
#: liste bir gezinme araci degil, gurultu olurdu.
ILGILI_AKRAN_SINIRI = 4

#: Ayni gelismeye ait en fazla kac analiz gosterilir.
#:
#: Olculdu (2026-09-29): en buyuk olay grubu 31 uyeli
#: ("ABD faiz karari -- Eylul 2026"). Otuz bir bag bir gezinme araci
#: degil, bir dokum olurdu. Secim TARIHE EN YAKIN komsular: ayni
#: gelisme icinde okura en cok sey soyleyen, zamanda en yakin olandir.
ILGILI_OLAY_SINIRI = 4

#: UC KATMANI BU KADAR ESKI OGEYI TUTAR (saat).
#:
#: Uc katman yalnizca "insadan DAHA YENI" olani gosteriyor; daha
#: eskisini zaten basilmis sayfa tasiyor. Pencere, insa araligindan
#: (olculdu: ortanca ~4 saat, en kotu ~7) rahatca genis olmali ki
#: iki kaynak arasinda DELIK kalmasin.
TEL_SAKLAMA_SAAT = 36

#: Uc katmanin cektigi besleme basina en fazla oge.
TEL_OGE_SINIRI = 60


def tel_kurallari_uret(besleme) -> str:
    """Uc katmaninin (Cloudflare Worker) uyacagi kurallar -- VERI olarak.

    NEDEN BU DOSYA VAR
    ------------------
    Site yeniden kurulmadan taze baslik gosterebilmek icin Worker'in
    besleme adreslerini, konu eslemesini ve baslik onek temizligini
    BILMESI gerekiyor. Bunlari `worker.js` icine elle yazmak, ayni
    karari iki dilde iki kez yazmak olurdu -- bu depoda en pahaliya
    mal olan kusur sinifi tam olarak bu (bkz. tema paleti, 2026-09-30:
    ayni jetona karar veren dort blok birbirinden ayri dustu).

    Bu yuzden kurallar TEK YERDE, `haber_botu/kaynak/besleme.py`de
    yasiyor ve buradan JSON olarak yayiliyor. Worker dosyayi kendi
    varlik katmanindan okuyor. Python degisince Worker kendiliginden
    dogru davraniyor; ayrisma IMKANSIZ, hatirlanmasi gereken bir sey
    degil.

    NEDEN YALNIZCA `AKIS_BESLEMELERI`
    ---------------------------------
    Ticari bir ogede normalde POZITIF konu eslesmesi sart: `konu_bul`
    bir ekonomi konusu bulamazsa oge alinmaz, yoksa gundeme Super Loto
    sonuclari girer. `konu_bul` ise ince bir mantik -- Turkce diakritik
    normallestirme, yalnizca basa konan kelime siniri, kosullu
    isaretler, mecaz on-cozumu. Dosyanin kendi kaydi oradaki kucuk bir
    degisikligin 58 yayimlanmis sayfayi SESSIZCE dusurdugunu yaziyor.
    Onu JavaScript'e tasimak, en tehlikeli bicimiyle ayni kusuru
    uretmek olurdu.

    `AKIS_BESLEMELERI` tam olarak Python'un KENDISININ bu kuraldan
    MUAF tuttugu beslemeler: konu bulunamazsa beslemenin varsayilan
    konusu kullaniliyor. Yani uc katman hicbir KONU KARARI vermiyor;
    yalnizca duz bir alt dize tablosuna (`VERI_KONULARI`) bakiyor ve
    bulamazsa varsayilani yaziyor. Sinir keyfi degil, kodun kendi
    sinirinin aynisi.
    """
    akis = set(getattr(besleme, "AKIS_BESLEMELERI", ()) or ())
    sinirlar = getattr(besleme, "BESLEME_SINIRI", {}) or {}
    ogeler = []
    for kod, kisa, tam, adres, konu, dil, ticari in besleme.BESLEMELER:
        if kod not in akis:
            continue
        ogeler.append({
            "kod": kod,
            "kurum": kisa,
            "kurum_tam": tam,
            "besleme": adres,
            "konu": konu,
            "dil": dil,
            "ticari": bool(ticari),
            "sinir": min(int(sinirlar.get(kod, TEL_OGE_SINIRI)),
                         TEL_OGE_SINIRI),
        })

    # CEVIRI YAPILANDIRMASI DA BURADAN GELIYOR.
    #
    # Olculdu (2026-09-30): Worker'in ilk turu 60 oge yazdi ve
    # SIFIR ceviri yapti. Sebep, JS surumunun Python istemcisinden
    # DORT yerde ayrilmasiydi:
    #
    #   * `de` (iletisim adresi) gonderilmiyordu. O parametre kotayi
    #     1.000 kelimeden 50.000'e cikariyor; onsuz sinir IP BASINA
    #     1.000 ve Cloudflare'in paylasimli cikis IP'lerinde o kota
    #     coktan tukenmis oluyor.
    #   * `quotaFinished` bayragi kontrol edilmiyordu.
    #   * "MYMEMORY WARNING" ile baslayan yanit ceviri saniliyordu.
    #   * Istekler arasi bekleme yoktu (Python 0,35 sn bekliyor --
    #     "ucretsiz servise saygili davranmak").
    #
    # Yani ceviri istemcisini ikinci kez yazarken dordunde birden
    # ayristim. Cozum ayni cozum: KARARI TEK YERDE tut, digerine
    # VERI olarak gonder.
    try:
        from kimlik import ILETISIM as _iletisim   # noqa: PLC0415
    except ImportError:                            # pragma: no cover
        from kaynak.kimlik import ILETISIM as _iletisim  # noqa: PLC0415
    try:
        from ceviri import UC as _ceviri_uc        # noqa: PLC0415
    except ImportError:                            # pragma: no cover
        from kaynak.ceviri import UC as _ceviri_uc  # noqa: PLC0415

    return json.dumps({
        "surum": 2,
        "uretildi": datetime.now(timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"),
        "saklama_saat": TEL_SAKLAMA_SAAT,
        "ceviri": {
            # UC KATMANINDA CEVIRI KAPALI -- OLCULDU 2026-10-01.
            #
            # `de` parametresi eklendikten SONRA bile MyMemory
            # Cloudflare'in cikis IP'lerine 429 donuyor. Iki ardisik
            # cron turunda 12'ser istegin tamami reddedildi
            # (`tel_iz`: "ceviri: http 429").
            #
            # Kota sorunu DEGIL: ayni adres ve ayni parametrelerle
            # BIZIM IP'mizden bes ardisik istek 200 donuyor,
            # `quotaFinished: false` ve gercek ceviri geliyor
            # ("Fed holds rates" -> "Fed faizleri tutuyor"). Yani
            # servis calisiyor, kotamiz dolu degil; reddedilen sey
            # PAYLASIMLI CIKIS IP'LERI.
            #
            # Bu bir sinirin ASILMASI degil, saglayicinin koydugu bir
            # sinir. Bu depoda saglayicinin engelini asmaya calismamak
            # yerlesik ilke (bkz. bilanco_ag). Dolayisiyla uc
            # katmaninda ceviri DENENMIYOR: her oge icin bir alt-istek
            # harcayip kesin basarisiz olmak, hem bos is hem servise
            # saygisizlik.
            #
            # SONUC OKURA NE DEMEK: canli seritteki basliklar OZGUN
            # DILINDE gorunuyor ve sayfa bunu acikca yaziyor. Islenmis
            # Turkce surumu bir sonraki insa getiriyor; `ceviri.py`
            # GitHub Actions'tan calisiyor ve orada sorun yok.
            #
            # Jeton isteyen bir ceviri servisi cozerdi ama istek
            # acikca "jetonsuz" idi; o karar kullanicinin.
            "etkin": False,
            "uc": _ceviri_uc,
            "cift": "en|tr",
            # Kurumsal adres; kunyede ve dis isteklerin User-Agent
            # basliklarinda zaten geciyor (bkz. `kimlik.py`).
            "iletisim": _iletisim,
            # Tek turda en fazla bu kadar ceviri. Python 0,35 sn
            # bekliyor; uc katmaninda bekleme yerine SINIR var --
            # bekleme, cron turunu uzatip alt-istek butcesini yer.
            # Cevrilmeyen oge yine gosteriliyor, sonraki turlarda
            # tamamlaniyor.
            "tur_siniri": 12,
        },
        "beslemeler": ogeler,
        # Baslik onekleri: kunye sayfada ayrica basildigi icin
        # basliktaki "FinancialJuice:" tekrari siliniyor.
        "onekler": [d.pattern for d in getattr(besleme, "_ONEKLER", ())],
        # Duz alt dize tablosu -- karar degil, ARAMA.
        "veri_konulari": [[list(im), ko]
                          for im, ko in besleme.VERI_KONULARI],
    }, ensure_ascii=False, indent=1)


#: Beslemedeki toplam oge sayisi.
RSS_OGE_SAYISI = 40
#: Bu kadar slot ANALIZE ayrilir -- yeterli analiz varsa. Taban,
#: tavan degil: haber yetmezse analiz gerisini de doldurur.
RSS_ANALIZ_PAYI = 10


def _gun_farki(a: str, b: str) -> int:
    """Iki ISO tarih arasindaki gun farki. Cozulemezse BUYUK bir sayi.

    Buyuk deger bilincli: tarihi okunamayan kayit siralamada SONA
    duser, yani "en yakin komsu" secimine sizmaz.
    """
    try:
        return abs((datetime.strptime(a[:10], "%Y-%m-%d")
                    - datetime.strptime(b[:10], "%Y-%m-%d")).days)
    except (ValueError, TypeError):
        return 10_000


def rss_uret(analizler: list[Analiz],
             haberler: list[tuple[str, str, str, str]] | None = None,
             kanal_ad: str = "", kanal_aciklama: str = "",
             besleme_yolu: str = "/rss.xml") -> str:
    """Besleme: yayimlanan HABERLER ve ANALIZLER birlikte.

    NEDEN HABER DE GIRIYOR
    ----------------------
    Besleme uzun sure YALNIZCA analiz tasiyordu. Olculdu (2026-08-27):
    otuz ogenin otuzu `/analiz/` idi, haber SIFIR. Yani bir haber
    sitesinin RSS'ine abone olan okur hic haber almiyordu -- yalnizca
    bilanco analizleri.

    IKINCI SONUC, DAHA SINSI: `site/tazelik.py` "site guncelleniyor mu"
    sorusunu bu beslemeden olcuyordu. Besleme yalnizca analiz tasidigi
    icin arac ANALIZ tazeligini olcuyor, HABER tazeligi sanip alarm
    veriyordu. 27 Agustos'ta tam bu oldu: `/gundem/` bugunun
    haberlerini gosterirken arac "site 33 saattir bayat" dedi.

    Yanlis alarm zararsiz degil -- gercek bir durus oldugunda ayni
    satir okunmaz hale gelir. Besleme duzeltilince olcum de duzeliyor.

    SIRA TARIHE GORE: iki kaynak birlestirilip yeniden siralaniyor.
    Analizleri one almak, gunun haberini beslemenin dibine iterdi.
    """
    # BESINCI ALAN: DAMGA (`an`). Haberde var, analizde yok.
    #
    # Olculdu (2026-08-28): beslemedeki 40 ogenin 40'i da
    # "00:00:00 +0000" tasiyordu. `pubDate` yalnizca GUN bazli
    # `tarih`ten uretiliyordu.
    #
    # Bedeli iki tarafli: besleme okuyucu gun ICINDEKI sirayi
    # kuramiyor ve "yeni oge" tespiti guvenilmez oluyor -- ayni gunun
    # butun ogeleri ayni ana bakiyor.
    #
    # Ayrica bu, nobetcinin yanlis olcum yapmasinin da kokeniydi
    # (bkz. `worker.js`): "en yeni icerik" her zaman gece yarisi
    # gorunuyordu.
    #
    # ANALIZDE DAMGA UYDURULMUYOR: yayim saatini bilmiyoruz ve dosya
    # zamanini yayim ani gibi sunmak, bu depoda defalarca reddedilmis
    # bir sey. Damgasi olmayan kayit gunun basinda duruyor.
    # En yeni once. Damga varsa ona, yoksa tarihe gore.
    # ISO damga ("2026-08-28T09:12") ayni gunun duz tarihinden
    # ("2026-08-28") lexikografik olarak BUYUK, yani damgali kayit
    # dogru sirada one geciyor.
    def _sira(k: tuple) -> str:
        return k[4] or k[0] or ""

    analiz_kayit: list[tuple] = sorted(
        ((a.tarih, a.baslik, a.ozet, a.yol, "") for a in analizler),
        key=_sira, reverse=True)
    haber_kayit: list[tuple] = sorted(
        ((tuple(k) if len(k) == 5 else (*k, "")) for k in (haberler or [])),
        key=_sira, reverse=True)

    # ANALIZE AYRILMIS TABAN PAY -- SIRALAMA BIR TARAFI EZIYORDU.
    #
    # Olculdu (2026-09-24): `/rss.xml` 40 oge tasiyordu ve 40'i da
    # HABERDI. Sitenin 689 analizinden HICBIRI beslemede yoktu.
    #
    # Sebep durgunluk degil: son yedi gunde 72 analiz yayimlanmisti,
    # yalnizca dun 16 tane. Sebep SIRALAMA. Haberin ISO damgasi var
    # ("2026-09-24T06:09"), analizin yalnizca gunu ("2026-09-24").
    # Ayni gunde damgali kayit lexikografik olarak BUYUK, yani her
    # haber her analizi geciyor ve 40 slotu haber dolduruyor.
    #
    # Bu, Agustos'taki kusurun AYNISI ters yonde: o zaman besleme
    # yalnizca analiz tasiyordu, duzeltildi, ve kimse obur tarafi
    # olcmedi. Sarkac otekine gitti.
    #
    # Bedeli dogrudan: abone tam olarak herkeste bulunan haberi
    # aliyor, sitenin kendine ozgu urununu HIC almiyor.
    #
    # PAY BIR TABAN, TAVAN DEGIL: bir taraf az oge uretirse bosluk
    # bos kalmiyor, digerinden doluyor.
    _pay = min(RSS_ANALIZ_PAYI, len(analiz_kayit))
    kayitlar = analiz_kayit[:_pay] + haber_kayit[:RSS_OGE_SAYISI - _pay]
    if len(kayitlar) < RSS_OGE_SAYISI:
        artan = analiz_kayit[_pay:] + haber_kayit[RSS_OGE_SAYISI - _pay:]
        artan.sort(key=_sira, reverse=True)
        kayitlar += artan[:RSS_OGE_SAYISI - len(kayitlar)]
    # SIRA KRONOLOJIK KALIYOR: pay yalnizca KIMIN girecegini
    # belirliyor, NEREDE duracagini degil. Analizi tepeye tasimak
    # gunun haberini beslemenin dibine iterdi.
    kayitlar.sort(key=_sira, reverse=True)

    ogeler = []
    for tarih, baslik, ozet, yol, damga in kayitlar[:RSS_OGE_SAYISI]:
        pub = ""
        if damga:
            try:
                d = datetime.fromisoformat(str(damga).replace("Z", "+00:00"))
                if d.tzinfo is None:
                    d = d.replace(tzinfo=timezone.utc)
                pub = d.strftime("%a, %d %b %Y %H:%M:%S +0000")
            except (ValueError, TypeError):
                pub = ""
        if not pub:
            try:
                d = datetime.strptime(tarih, "%Y-%m-%d").replace(
                    tzinfo=timezone.utc)
                pub = d.strftime("%a, %d %b %Y %H:%M:%S +0000")
            except (ValueError, TypeError):
                pub = ""
        ogeler.append(
            "    <item>\n"
            f'      <title>{html.escape(baslik)}</title>\n'
            f'      <link>{SITE["adres"]}{yol}</link>\n'
            f'      <guid isPermaLink="true">{SITE["adres"]}{yol}</guid>\n'
            f'      <description>{html.escape(ozet)}</description>\n'
            f'      <pubDate>{pub}</pubDate>\n'
            "    </item>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
        "  <channel>\n"
        f"    <title>{html.escape(kanal_ad or SITE['ad'])}</title>\n"
        f"    <link>{SITE['adres']}/</link>\n"
        f"    <description>{html.escape(kanal_aciklama or SITE['aciklama'])}</description>\n"
        "    <language>tr-TR</language>\n"
        # `lastBuildDate`: beslemenin NE ZAMAN uretildigi. Okuyucular
        # bunu "degisti mi" sorusuna cevap olarak kullaniyor; yoksa
        # butun ogeleri yeniden okumak zorunda kaliyorlar.
        f"    <lastBuildDate>{datetime.now(timezone.utc).strftime('%a, %d %b %Y %H:%M:%S +0000')}</lastBuildDate>" + chr(10)
        # `atom:link` kendine isaret: beslemenin KENDI adresi.
        # Besleme baska bir yerde yeniden yayimlandiginda aslinin
        # nerede oldugunu soyluyor; dogrulayicilar da bunu ariyor.
        + f'    <atom:link href="{SITE["adres"]}{besleme_yolu}" rel="self" type="application/rss+xml"/>' + chr(10)
        + "\n".join(ogeler)
        + "\n  </channel>\n</rss>\n"
    )


#: Uretilen sayfada `noindex` var mi.
NOINDEX = re.compile(r'name="robots"[^>]*content="[^"]*noindex', re.I)


def haritaya_girer(yol: str, kok: pathlib.Path | None = None) -> bool:
    """Bu adres sitemap'e girmeli mi -- SAYFANIN KENDISINE soruluyor.

    NEDEN LISTEYE DEGIL SAYFAYA SORULUYOR
    -------------------------------------
    Iki ayri yer ayni karari veriyordu: hangi sayfanin `noindex`
    tasiyacagini sablon, hangisinin haritaya gireceğini `yollar`
    listesi. Ikisi ayrisinca harita "bunu dizine ekle", sayfa "ekleme"
    diyor ve arama motoru celiskili iki isaret aliyor.

    Olculdu (2026-08-28): 276 eskimis analiz sayfasi haritadaydi ve
    `noindex` tasiyordu -- haritanin %15'i. Google bunu "Submitted URL
    marked noindex" diye HATA raporluyor ve her biri icin TARAMA
    BUTCESI harciyor: guncel sayfalarin tarandigi butceden.

    O zaman analiz tarafi elle duzeltildi. Olculdu (2026-09-15): ayni
    celiski `/ara/` sayfasinda HALA duruyordu -- yani elle eslesmeyi
    korumak yeterli olmadi, bir sonraki sayfa yine gozden kacti.

    Artik karar TEK YERDE: sayfa kendi `noindex` etiketini basiyorsa
    haritaya girmiyor. Celiski yapisal olarak imkansiz.

    Dosya YOKSA harita disinda birakilmiyor: sayfa henuz yazilmamis
    olabilir ve "bilmiyorum" ile "dizine ekleme" ayni sey degil.
    """
    p = (kok or CIKTI) / yol.strip("/") / "index.html"
    if yol == "/":
        p = (kok or CIKTI) / "index.html"
    try:
        return not NOINDEX.search(p.read_text(encoding="utf-8"))
    except OSError:
        return True


def lastmod_kur(tarihler: dict, yol: str, tarih: str | None) -> None:
    """`yol` icin `lastmod` degerini yazar -- BILINIYORSA.

    NEDEN "BILINIYORSA" VURGULU
    ---------------------------
    Google `lastmod`u yalnizca TUTARLI DOGRU oldugunda kullaniyor;
    guvenilmez bulursa alani bastan yok sayiyor. Yani yanlis bir
    tarih, hic tarih vermemekten KOTU.

    En sik yapilan yanlis, her kurulumda "bugun" yazmak: site gunde
    birkac kez kuruluyor ve o zaman butun sayfalar her gun degismis
    gibi gorunurdu. Buradaki degerlerin hepsi ICERIKTEN turetiliyor
    -- hub icin listesindeki en yeni yazinin tarihi, olay icin
    grubun son haberi, varlik icin o varliga bagli en yeni haber.

    Tarih yoksa alan BASILMIYOR: "bilmiyorum" ile "bugun degisti"
    ayni sey degil. Yasal/statik sayfalar (kunye, gizlilik,
    metodoloji) bilerek tarihsiz kaliyor -- ne zaman degistiklerini
    uretim aninda bilmiyoruz.
    """
    if not tarih:
        return
    t = str(tarih)[:10]
    if len(t) == 10 and t[4] == "-" and t[7] == "-":
        tarihler[yol] = t


#: Google News haritasinin penceresi. Google'in kurali: yalnizca son
#: IKI GUNUN haberleri ve en fazla 1.000 adres.
#:
#: Olculdu (2026-09-16): son iki gunde 247 haber -- sinirin cok
#: altinda, yani pencereyi daraltmak gerekmiyor. Eski haberleri
#: sonsuza kadar tasimak ise Google'in acikca istemedigi sey.
#: 2026-12-20: 2 -> 1. Haber kayitlari yalnizca TARIH tasiyor (saat
#: yok); `>= bugun - 2 gun` takvimde UC gunu (bugun, dun, evvelsi gun)
#: yani 72 saate kadar haberi aliyordu -- canli haritada 18 Aralik
#: girdileri 20 Aralik aksaminda hala vardi. Tarih olceginde 48 saati
#: ASMAYAN pencere bugun + dun.
NEWS_GUN = 1
NEWS_SINIR = 1000


#: Bir konunun kendi sayfasini hak etmesi icin gereken en az haber.
#:
#: Brief'in kendi kurali: "yalnizca gercekten yeterli icerik varsa
#: indexlenebilir sayfa olustur; bos veya birkac icerikli konu sayfasi
#: uretme". Uc haberlik bir konu sayfasi, tam da yasaklanan ince
#: sayfadir.
#:
#: Olculdu (2026-09-16): 15 konu etiketi var; 13'u on haberi asiyor,
#: 11'i yirmiyi. Esik 10'da 13 sayfa uretiliyor -- hepsi gercek arsiv.
KONU_ESIGI = 10

#: Bir konu sayfasinda listelenen en fazla haber. Gerekce sayfa
#: agirligi: `/bilancolar/` 220 kartla 426 KB'ye cikiyor ve mobilde
#: LCP'yi zorluyor. Jeopolitik'te 515 haber var; hepsini basmak ayni
#: sorunu uretirdi. Toplam sayi yine yaziliyor, gizlenmiyor.
KONU_LISTE_SINIRI = 80

#: Kategori sayfasinda duracak EN FAZLA analiz (kart + arsiv satiri).
#: Asanlar `/<kategori>/arsiv/` sayfasina gidiyor.
#:
#: BU SABIT NEDEN VAR
#: ------------------
#: `/makro/` sayfasi UC KEZ DOM esigini asti ve her seferinde dagitim
#: durdu: 2026-09-18 (5.753 oge), 10-19 (3.417), 10-26 (3.401). Her
#: seferinde kart sayisi dusuruldu (48 -> 44 -> 40) ya da kart
#: hafifletildi, ve her seferinde icerik buyuyup esigi yeniden
#: yakaladi.
#:
#: Sebep olculdu: sayfa TUM kategoriyi listeliyordu. Kartlar 40'ta
#: sabit ama arsiv satirlari sinirsiz birikiyordu -- 474 analizin
#: 434'u satir olarak sayfadaydi, satir basina 4 oge.
#:
#: 2026-10-26 olcumu: 7,4 yeni oge/gun, satir basina 4 oge, kalan
#: pay 387 oge. Yani esik DOKUZ GUN sonra yine asilacakti. Kart
#: sayisini bir kez daha dusurmek bunu ERTELERDI; sayfanin
#: BUYUKLUGUNU ICERIKTEN BAGIMSIZ kilmak cozuyor.
#:
#: 240 NASIL SECILDI (olculdu, 2026-10-26)
#: ---------------------------------------
#:     sayfa           analiz   dugum
#:     /makro/            474    3013
#:     /arastirmalar/     240    1877
#:     /bilancolar/       234    1808
#:     /teknik/             3     297
#:     /yorum/              1     264
#:
#: Sabit yuk ~477 oge, kart ~20, arsiv satiri 4. 240'ta sayfa
#: 40*20 + 200*4 + 477 = 2.077 oge, yani 3.400 esiginin %39 altinda
#: VE artik buyumuyor.
#:
#: Daha kucuk bir sinir (200) secilmedi: `test_dom_agirligi.py`
#: hub iddiasi sayfanin en az 200 analiz baglantisi tasimasini
#: istiyor ve 200, o iddiayi TAM SINIRDA birakirdi. 240, iddiaya 40
#: baglanti pay veriyor.
#:
#: BAGLANTI KAYBI YOK: asan her analiz arsiv sayfasinda GERCEK
#: baglantiyla duruyor. Bu depoda arsivi kirpma bir kez denendi ve
#: `test_yetim_sayfa` 47 oksuz sayfa bildirdi -- o yol kapali.
#: ARSIV SAYFASINDA EN FAZLA KAC OGE -- ICERIKTEN BAGIMSIZLIK.
#:
#: OLCULDU (2026-11-28). `/konu/jeopolitik/arsiv/` 2917 ISLENMIS DOM
#: ogesine ulasti; sinir 3400, yani pay 483. Olcumler:
#:
#:     oge basina DOM          3,32   (653 oge, ham DOM 2167)
#:     sabit yuk               ~0     ham DOM'un tamami LISTE
#:     esige kalan oge         145
#:     Jeopolitik yayim hizi   22 haber/gun (son 10 gun ortancasi)
#:     ESIGE KALAN SURE        ~7 GUN
#:
#: Esik asilinca `test_dom_agirligi` KIRMIZI yaniyor ve DAGITIM
#: DURUYOR. Bu depoda ayni sey UC KEZ oldu (2026-09-18, 10-19,
#: 10-26) ve her seferinde kesinti saatler surdu.
#:
#: DOGRU CEVAP ESIGI YUKSELTMEK DEGIL. Esik LCP ve islenmis DOM
#: olcumlerine dayaniyor; yukseltmek okurun odedigi bedeli
#: artirmak olur. Cevap sayfa boyunu ICERIKTEN BAGIMSIZ kilmak --
#: bu depoda "sayfa boyu icerikten bagimsiz" diye yazili kural.
#:
#: ARSIV KIRPILMIYOR. Kirpmak bir kez denendi ve `test_yetim_sayfa`
#: 47 OKSUZ SAYFA bildirdi; arsiv tam bu yuzden var. Sayfalama
#: hicbir ogeyi DUSURMUYOR, yalnizca birden cok sayfaya dagitiyor
#: ve sayfalar birbirine baglaniyor.
#:
#: 200 SECILDI: 750 betik payi + 200 x 3,32 + baslik/gezinme ~ 1500
#: islenmis DOM, yani payin yaklasik dort kati guvenlik. Oge sayisi
#: ne olursa olsun sayfa boyu SABIT kaliyor.
ARSIV_SAYFA_BOYU = 200


def arsiv_sayfalari(ogeler: list, anahtar: str,
                    boy: int = 0) -> list[list[dict]]:
    """Sirali oge listesini SABIT BOYLU arsiv sayfalarina boler.

    Doner: her sayfa icin `[{"ad": ay etiketi, anahtar: [oge, ...]}]`.
    `anahtar` sablonun bekledigi alan adi ("haberler" / "analizler").

    AY GRUPLAMASI KORUNUYOR. Sablon ayliklara gore basliklandiriyor;
    boyle bir ay bir sayfanin sonunda kesilip otekinin basinda
    devam edebilir ve bu DOGRU davranis -- sayfa boyu sabit kalmali,
    ay uzunlugu degisken.
    """
    boy = boy or ARSIV_SAYFA_BOYU
    sayfalar: list[list[dict]] = []
    for bas in range(0, len(ogeler), boy):
        dilim = ogeler[bas:bas + boy]
        sira: list[str] = []
        aylar: dict[str, list] = {}
        for oge in dilim:
            et = oge["_ay"]
            if et not in aylar:
                aylar[et] = []
                sira.append(et)
            aylar[et].append({k: v for k, v in oge.items()
                              if k != "_ay"})
        sayfalar.append([{"ad": e, anahtar: aylar[e]} for e in sira])
    return sayfalar or [[]]


def arsiv_ay_etiketi(tarih) -> str:
    """Ay basligi -- iki arsiv ureticisi AYNI islevi kullaniyor.

    Ikisinde ayri yazilmisti ve ayni mantik iki kez duruyordu;
    sayfalama eklenirken tek yere alindi.
    """
    d = str(tarih or "")[:7]
    if len(d) == 7 and d[4] == "-":
        try:
            return f"{AYLAR[int(d[5:7]) - 1]} {d[:4]}"
        except (ValueError, IndexError):
            return "Tarihsiz"
    return "Tarihsiz"


def arsiv_yolu(kok: str, no: int) -> str:
    """Arsiv sayfasinin adresi. Ilk sayfa KOK adreste kaliyor.

    Ilk sayfanin adresi DEGISMIYOR: `/konu/<konu>/arsiv/` disaridan
    baglanti aliyor ve arama motorlarinda kayitli. Yeni adres
    uretmek, calisan adresleri kirmak olurdu.
    """
    return kok if no <= 1 else f"{kok}{no}/"


KATEGORI_LISTE_SINIRI = 240

#: `/arastirmalar/` hub'inda GORUNEN kart ve arsiv satiri sayisi.
#:
#: NEDEN SINIR GEREKIYOR -- OLCULDU (2026-11-13, CANLI SITE).
#:
#: Sablon kart sayisini 60'ta tutuyordu ama kalan her analizi AYNI
#: SAYFAYA satir olarak basiyordu (`analizler[kart_siniri:]`), yani
#: liste SINIRSIZDI. Canli olcum:
#:
#:     sayfa toplam        2289 etiket (+750 betik payi = 3039)
#:     arsiv listesi        288 satir, 1152 etiket
#:     satir basina        4,00 etiket  (kart basina 14,1)
#:     DOM_SINIRI          3400  ->  pay yalnizca 361
#:
#: Pay `UYARI_PAYI` (500) altinda oldugu icin kayit #14 ON IKI GUN
#: boyunca her kosuda uyardi (36 yorum). Esik asilirsa
#: `test_dom_agirligi` KIRMIZI yanar ve DAGITIM DURUR -- bu depoda
#: uc kez oldu (2026-09-18, 10-19, 10-26).
#:
#: SAYI OLCUMDEN SECILDI, tahminden degil:
#:
#:     arsiv  80 satir -> DOM 2207   pay 1193
#:     arsiv 120 satir -> DOM 2367   pay 1033
#:     arsiv 150 satir -> DOM 2487   pay  913   <- secilen
#:     arsiv 180 satir -> DOM 2607   pay  793
#:
#: SINIR PYTHON'DA, SABLONDA DEGIL: kart siniri sablonun icinde
#: `{% set %}` ile duruyordu ve oradan ne sinanabiliyor ne de
#: dilimleme Python tarafinda yapilabiliyordu.
ARASTIRMA_KART_SINIRI = 60
ARASTIRMA_SATIR_SINIRI = 150


def konu_yolu(ad: str) -> str:
    """Konu adindan adres. Slug uretimi TEK YERDE (`slugla`)."""
    return f"/konu/{slugla(ad)}/"


def uygun_konular(haberler: list, esik: int = 0) -> set:
    """Kendi sayfasini hak eden konular.

    KUME BIR KEZ HESAPLANIYOR ve iki yer onu kullaniyor: haber
    sayfasindaki kirinti baglantisi ve sayfa uretimi. Ayri ayri
    hesaplansalardi biri otekinden kayabilir ve kirinti OLMAYAN bir
    adrese baglanabilirdi -- kirik baglanti, hem de her haber
    sayfasinda.
    """
    say: dict[str, int] = {}
    for h in haberler:
        k = (h.get("konu") or "").strip()
        if k and k != "Şirket haberleri":
            say[k] = say.get(k, 0) + 1
    return {k for k, n in say.items() if n >= (esik or KONU_ESIGI)}


def news_sitemap_uret(haberler: list[tuple[str, str, str]],
                      bugun: str = "") -> str:
    """Google News site haritasi.

    `haberler`: (tarih, baslik, yol) -- YENIDEN ESKIYE sirali olmasi
    gerekmiyor, burada siralaniyor.

    NEDEN AYRI DOSYA
    ----------------
    Normal site haritasi butun sayfalari tasiyor ve Google onu kendi
    temposunda geziyor. Haber icin o tempo gec: bir gelisme yayimdan
    saatler sonra taranirsa haber olmaktan cikiyor. News haritasi
    yalnizca TAZE olani gosteriyor.

    `<news:title>` haberin KENDI basligi, sayfa basligi degil -- ikisi
    ayrisirsa Google "sayfayla uyusmuyor" diyor.
    """
    from datetime import date, timedelta                # noqa: PLC0415
    _b = date.fromisoformat(bugun) if bugun else istanbul_bugun()
    _esik = (_b - timedelta(days=NEWS_GUN)).isoformat()
    secilen = sorted((x for x in haberler if x[0] and x[0] >= _esik),
                     key=lambda x: x[0], reverse=True)[:NEWS_SINIR]
    satir = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"',
             '        xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">']
    for tarih, baslik, yol in secilen:
        satir += [
            "  <url>",
            f"    <loc>{SITE['adres']}{html.escape(yol)}</loc>",
            "    <news:news>",
            "      <news:publication>",
            f"        <news:name>{html.escape(SITE['ad'])}</news:name>",
            "        <news:language>tr</news:language>",
            "      </news:publication>",
            f"      <news:publication_date>{tarih}</news:publication_date>",
            f"      <news:title>{html.escape(baslik)}</news:title>",
            "    </news:news>",
            "  </url>",
        ]
    satir.append("</urlset>")
    return chr(10).join(satir) + chr(10)


def sitemap_uret(yollar: list[str],
                 tarihler: dict[str, str] | None = None) -> str:
    """Sitemap -- her adres BIR KEZ.

    Olculdu: 1774 girdi vardi ama yalnizca 1726'si tekildi. Ayni adres
    12 kez listelenmisti ("TCMB agirlikli ortalama fonlama maliyeti").

    Sebep bu depoda tekrarlayan sinif: duzenli yayimlanan icerik ayni
    basligi tasiyor, slug baslikтan turedigi icin AYNI YOL cikiyor ve
    liste onu her seferinde ekliyor.

    Yinelenen girdi arama motoruna "bu adres daha onemli" demiyor --
    yalnizca dosyayi sisiriyor ve tarama butcesini harciyor.

    SIRA KORUNUYOR: `dict.fromkeys` ilk gorulme sirasini tutuyor.
    `set` kullanmak sitemap'i her kosuda farkli sirada uretir ve
    depoda gereksiz fark olustururdu.
    """
    def _satir(y: str) -> str:
        # `lastmod` YALNIZCA GERCEKTEN BILINIYORSA basiliyor.
        #
        # Google bu alani yeniden tarama onceliginde kullaniyor --
        # ama yalnizca TUTARLI DOGRU oldugunda. Her adrese "bugun"
        # yazmak (kolay yol) alani degersizlestirir: her taramada
        # her sayfa degismis gorunur ve Google birkac turda alani
        # yok saymaya baslar. Tarihi bilinmeyen sayfada alan HIC
        # basilmiyor -- eksik bilgi, yanlis bilgiden iyidir.
        t = (tarihler or {}).get(y) or ""
        ek = f"<lastmod>{t}</lastmod>" if t else ""
        return f'  <url><loc>{SITE["adres"]}{y}</loc>{ek}</url>'

    # NOINDEX SAYFA HARITAYA GIRMIYOR -- karar sayfanin kendisinde.
    girdiler = "\n".join(_satir(y) for y in dict.fromkeys(yollar)
                         if haritaya_girer(y))
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{girdiler}\n"
        "</urlset>\n"
    )


def _cikti_temizle() -> None:
    """Cikti klasorunun ICINI bosaltir, klasorun kendisini silmez.

    Klasoru silmek, baska bir surec onu acik tuttugunda (yerel sunucu
    calisiyorsa, ya da kabuk o dizindeyse) Windows'ta PermissionError
    veriyor. Icerigi silmek ayni iso yapar ve bu tuzaga dusmez.
    """
    CIKTI.mkdir(parents=True, exist_ok=True)
    for oge in CIKTI.iterdir():
        if oge.is_dir():
            shutil.rmtree(oge)
        else:
            oge.unlink()


def haber_yolu(h: dict) -> str:
    """Haberin site adresi. Slug BASLIKTAN uretiliyor.

    Turkce baslik bosalirsa (nadir; ceviri dusmusse) kaynak basliga
    duser. Ikisi de bos kalirsa adres "/haber//" olurdu -- bu durumda
    adresten turetilen bir capa kullaniliyor.
    """
    # `baslik_adres`: `tazele` basligi onardiysa adres ESKI basliktan
    # kalir -- yayimlanmis baglanti kirilmasin.
    s = (slugla(h.get("baslik_adres") or h.get("baslik") or "")
         or slugla(h.get("baslik_kaynak") or ""))
    s = s[:70].strip("-")
    if not s:
        # `hash()` KULLANILMAZ: Python'da dizgi ozeti surec basina
        # rastgeleleniyor (PYTHONHASHSEED), yani ayni haber her kurulumda
        # BASKA bir adres alirdi ve arsiv her gun bastan kirilirdi.
        s = "haber-" + hashlib.sha1(
            (h.get("adres") or "").encode("utf-8")).hexdigest()[:10]
    return f"/haber/{s}/"


#: Arsivden yeniden uretilecek en fazla haber sayisi.
#:
#: Sinir var cunku kurulum suresi ve Cloudflare'e yuklenen dosya sayisi
#: bununla dogru orantili. 1500 haber ~2 yillik birikim demek; o noktaya
#: gelindiginde sayfalama gerekecek, bugun gereksiz karmasiklik olurdu.
ARSIV_SINIRI = 1500


#: Senaryonun HER HABERDE degil, yalnizca kritik olanlarda acilmasi.
#:
#: Gunde 130 haber geliyor; hepsine senaryo cagrisi koymak okuru
#: seyreltir. Bir sayfada bir senaryo, digerinde otuz senaryo olur ve
#: ikisi de kotudur -- ilki terk edilmis gorunur, ikincisi okunmaz.
#:
#: Olcut UYDURULMADI: olay motoru zaten "her haber olay degildir" diye
#: kurulmus ve siddet puani hesapliyor (`olay.ESIK`). Faiz karari,
#: enflasyon verisi, istihdam verisi, jeopolitik ve arz soku o esigi
#: geciyor; haftalik istatistik bulteni gecmiyor.
#:
#: Ayrica konu suzgeci: kullanicinin isaret ettigi "senaryo yazmaya
#: deger" alanlar. Ikisi BIRLIKTE araniyor -- tek basina konu yetmez,
#: cunku "Para politikasi" konulu bir duyuru takvimi de var.
#: Senaryo yazmaya elverisli konular.
#:
#: Dort konu EKLENDI (Borsa, Istihdam, Altin ve emtia, Bankacilik):
#: dordu de fiyatlanan bir buyukluge bagli ve okurun kosullu bir gorus
#: kurabilecegi alanlar. Disarida kalanlar (Konut ve kira, Tarim ve
#: gida, Vergi ve kamu maliyesi, Sirket haberleri) daha cok idari ya
#: da yerel; "su olursa su olur" kalibina oturmuyorlar.
SENARYO_KONULARI = frozenset({
    "Jeopolitik", "Para politikası", "Enflasyon", "Enerji",
    "Dış ticaret", "Döviz",
    "Borsa", "İstihdam ve ücret", "Altın ve emtia", "Bankacılık",
})

#: Olay esigini gecmeyen haberde senaryo icin gereken EN AZ varlik bagi.
#:
#: NEDEN IKI, BIR DEGIL
#: Tek varlik bagi gecerken deginilmis olabilir ("altin haberinde Iran
#: geciyor"). Iki bag, haberin gercekten bir KESISIMDE durdugunu
#: gosteriyor -- ve kosullu bir gorus tam orada kurulabiliyor.
#:
#: Olculdu (2026-08-22), yayimdaki 1291 haber uzerinden:
#:     yalniz olay esigi          86  (%6)   <- eski olcut
#:     esik | 2+ varlik          383  (%29)  <- secilen
#:     esik | 1+ varlik          769  (%59)
#: Ucuncusu "her haberde cagri" demeye yaklasiyor ve kodun kendi
#: gerekcesiyle celisiyor ("hepsine cagri koymak okuru seyreltir").
SENARYO_EN_AZ_VARLIK = 2


#: Baslikta OLCULMUS BIR ORAN var mi.
#:
#: Yalnizca yuzde ve baz puan. Tutar (TL, dolar) BILEREK disarida:
#: tutar da bir sayidir ama uzerine kosul kurulacak bir olcum degil.
SENARYO_OLCUM = re.compile(r"%\s?\d|y[uü]zde\s?\d|baz puan", re.I)


def senaryoya_acik(h: dict, varliklar=None) -> bool:
    """Bu haber senaryo yazmaya deger mi.

    IKI YOL, BIRI YETER:
      1. Olay esigini geciyor (faiz karari, enflasyon verisi...)
      2. En az iki varliga bagli -- yani olculen birden fazla seyin
         kesisiminde duruyor

    NEDEN IKINCI YOL EKLENDI
    Olculdu: eski olcut (konu + olay esigi) yayimdaki 1291 haberin
    yalnizca 86'sinda (%6) cagri gosteriyordu. Sebep de sanildigi gibi
    esigin yuksekligi degildi -- olay siniflandirici cogu baslikla HIC
    eslesmiyor: konu suzgecinden gecen 29 haberin 26'sinda siddet 0.
    Esigi 8'den 3'e indirmek yalnizca bir sayfa ekliyordu.

    Yani darbogaz esik degil, OLCUTUN KENDISIYDI. "Bu haber bir olay
    mi" sorusu ile "bu haber hakkinda kosullu gorus kurulabilir mi"
    sorusu ayni degil.

    Varlik bagi ikinci soruyu dogrudan cevapliyor: iki olculen buyukluk
    bagliysa okurun tutunacagi bir sey var.

    Olay motoru yoksa KONUYA duser: eksik bir suzgec, hic suzgec
    olmamasindan iyi.
    """
    if h.get("konu") not in SENARYO_KONULARI:
        return False
    if varliklar is not None and len(varliklar) >= SENARYO_EN_AZ_VARLIK:
        return True
    # UCUNCU YOL: BASLIK OLCULMUS BIR ORAN TASIYOR MU.
    #
    # Kullanici bildirdi (2026-08-25): "TCMB agirlikli ortalama
    # fonlama maliyeti: %37,00" haberinde senaryo secenegi yoktu.
    # Olculdu -- iki yolun ikisinde de takiliyordu: tek varliga bagli
    # (TCMB, esik 2) ve olay siniflandirici basligi HIC eslestiremiyor.
    #
    # Oysa bu, senaryo yazmaya en uygun haber turu: ortada somut,
    # olculmus bir sayi var. Yukaridaki gerekce zaten bunu soyluyor --
    # "iki olculen buyukluk bagliysa okurun tutunacagi bir sey var."
    # Basligin ICINDEKI oran da tam olarak o tutamak: okur "%37 uzerinde
    # kalirsa mevduat faizi..." diye kosul kurabiliyor.
    #
    # DESEN DAR: yalnizca YUZDE ve BAZ PUAN. "3.552 TL zam farki" gibi
    # bir tutar da sayidir ama kosul kurulacak bir OLCUM degil; genis
    # desen "Emekli maas farklari yatti mi" gibi hizmet haberlerini de
    # aciyordu. Olculdu: genis desen +141, dar desen +86 haber.
    if SENARYO_OLCUM.search(h.get("baslik_tr") or h.get("baslik_kaynak")
                            or h.get("baslik") or ""):
        return True
    if _olay is None:
        return True
    o = _olay.siniflandir(h.get("baslik_kaynak") or h.get("baslik", ""),
                          h.get("kurum", ""))
    return _olay.esigi_gecti(o)


#: "Bu haber hangi alanlari etkiliyor?" kutusundaki alanlar.
#:
#: Varlik kodu -> gorunen ad. Liste KISA tutuluyor: okurun bir bakista
#: sayabilecegi kadar. Alan, haberin bagli oldugu varliklardan ya da
#: konunun duyarlilik tablosundan geliyor.
#:
#: GUVEN SKORU YOK -- bilincli.
#: Kullanici "Guven Skoru %83" onerdi; yapilmadi. O sayinin arkasinda
#: bir hesap yok ve sitenin en temel ilkesi "hesaplamadigimizi olcum
#: gibi sunmayiz". Ayni gerekceyle daha once "Veri Gucu 97" kaldirildi.
#: Bu kutu ise TURETILMIS: her isaret, depodaki bir baga karsilik
#: geliyor.
ETKI_ALANLARI = (
    ("BIST100", "BIST"),
    ("USDTRY", "Dolar/TL"),
    ("US10Y", "Tahvil"),
    ("TCMB_FAIZ", "Faiz"),
    ("TUFE_TR", "Enflasyon"),
    ("SEK_BANKA", "Bankalar"),
    ("BRENT", "Petrol"),
    ("XAU", "Altın"),
    ("CARI_TR", "Cari denge"),
    ("DIS_TICARET_TR", "Dış ticaret"),
)

#: Konu -> o konunun her zaman etkiledigi alanlar.
#: Varlik indeksi haberin METNINDEN turetiyor; bu tablo KONUDAN.
#: Ikisi birlestiriliyor -- biri digerinin kacirdigini yakaliyor.
KONU_ETKISI = {
    "Enflasyon": ("TUFE_TR", "TCMB_FAIZ", "USDTRY", "SEK_BANKA"),
    "Para politikası": ("TCMB_FAIZ", "SEK_BANKA", "BIST100", "USDTRY"),
    "Dış ticaret": ("DIS_TICARET_TR", "CARI_TR", "USDTRY"),
    "Enerji": ("BRENT", "CARI_TR", "TUFE_TR"),
    "Jeopolitik": ("BRENT", "XAU", "USDTRY"),
    "Bankacılık": ("SEK_BANKA", "TCMB_FAIZ", "BIST100"),
    "Borsa": ("BIST100", "USDTRY"),
    "Altın ve emtia": ("XAU", "USDTRY"),
    "İstihdam ve ücret": ("TUFE_TR", "SEK_BANKA"),
}


def etki_alanlari(h: dict, varliklar) -> list[str]:
    """Haberin etkiledigi alanlar -- TURETILMIS, tahmin degil.

    Kaynak iki tane: haberin bagli oldugu varliklar (metinden) ve
    konunun sabit etki listesi (tablodan). Biri digerinin kacirdigini
    yakaliyor: "TCMB faiz kararini acikladi" metninde BIST gecmiyor
    ama para politikasi kararı BIST'i her zaman ilgilendiriyor.
    """
    kodlar = {v["kod"] for v in (varliklar or [])}
    kodlar |= set(KONU_ETKISI.get(h.get("konu", ""), ()))
    return [ad for kod, ad in ETKI_ALANLARI if kod in kodlar]


def _panel_kodlari() -> frozenset[str]:
    """Turkiye panelinde gosterilen seri kodlari.

    Piyasa kutusu bunlari tekrarlamiyor. Tek kaynak `dosya.TURKIYE_PANEL`
    -- listeyi iki yerde tutmak, birini guncelleyip digerini unutmaya
    davetiye olurdu.
    """
    if _dosya is None:
        return frozenset()
    return frozenset(k for k, _ad, _b, _bas in _dosya.TURKIYE_PANEL)


#: Makale sonunda kac baglanti. Az olursa bosluk kapanmiyor, cok
#: olursa liste okunmuyor ve secim degerini kaybediyor.
DEVAM_SAYISI = 5

#: Izleme listesi kalemi -> varlik kodu.
#:
#: "Bundan sonra izlenecekler" kutucuklari tiklanabilir olsun istendi:
#: "PPK karari"na basinca PPK gecmisi acilsin. Hedef, varlik arsiv
#: sayfasi (`/varlik/<kod>/`).
#:
#: TAM ESLESME ARANMIYOR, ONEK aranıyor: liste "TÜFE" de yaziyor
#: "TÜFE — gıda kalemi" de. Ikisi de TUFE_TR arsivine gitmeli.
#:
#: Eslesmeyen kalem DUZ METIN kaliyor. Tiklanip hicbir yere gitmeyen
#: ya da bos sayfaya goturen bir baglanti, baglanti olmamasindan
#: kotudur -- "Rekolte tahminleri" icin arsivimiz yok, oyle de duruyor.
IZLEME_VARLIK = (
    ("PPK", "TCMB_FAIZ"),
    ("Politika faizi", "TCMB_FAIZ"),
    ("Ortalama fonlama", "TCMB_FAIZ"),
    ("TCMB piyasa katılımcıları anketi", "TUFE_TR"),
    ("TCMB rezervleri", "TCMB"),
    ("Bir sonraki TÜFE açıklaması", "TUFE_TR"),
    ("TÜFE", "TUFE_TR"),
    ("Çekirdek", "TUFE_TR"),
    ("Yİ-ÜFE", "UFE_TR"),
    ("Cari işlemler dengesi", "CARI_TR"),
    ("Aylık dış ticaret verisi", "DIS_TICARET_TR"),
    ("Brent petrol", "BRENT"),
    ("Doğal gaz fiyatı", "DGAZ"),
    ("Ons altın", "XAU"),
    ("Dolar endeksi", "DXY"),
    ("ABD 10 yıllık", "US10Y"),
    ("BIST 100", "BIST100"),
    ("BIST işlem hacmi", "BIST100"),
    ("Bitcoin", "BTC"),
    ("EUR/TRY", "EURUSD"),
    ("USD/TRY", "USDTRY"),
    ("İşsizlik oranı", "ISSIZLIK_TR"),
    ("Konut kredisi faizi", "SEK_INSAAT"),
    ("Konut satış istatistikleri", "SEK_INSAAT"),
    ("Turizm geliri istatistikleri", "SEK_TURIZM"),
    ("Ziyaretçi sayısı", "SEK_TURIZM"),
    ("Kredi büyümesi", "SEK_BANKA"),
    ("SPK bülteni", "SPK"),
)


def izleme_baglantilari(izlenecekler, varlik_sayfalari_var: set[str]) -> list[dict]:
    """Izleme kalemlerini varlik arsivine baglar.

    Yalnizca SAYFASI URETILMIS varliga baglaniyor: eslesme tablosunda
    olup da sayfasi olmayan bir kod 404 verirdi.
    """
    cikti = []
    for i in izlenecekler or ():
        yol = ""
        for onek, kod in IZLEME_VARLIK:
            if i.startswith(onek) and kod in varlik_sayfalari_var:
                yol = varlik_yolu(kod)
                break
        cikti.append({"ad": i, "yol": yol})
    return cikti


def ayni_konu_haberleri(h: dict, hepsi: list[dict],
                       haric: set | None = None) -> list[dict]:
    """Ayni konudaki diger haberler, yeniden eskiye.

    Varlik indeksinden gelen "bununla ilgili gelismeler" METINDEN
    turetiliyor ve ortak varlik yoksa bos kaliyor. Bu liste KONUDAN
    turetiliyor, yani her haberde dolu -- ikisi birbirini tamamliyor.
    """
    # SEYIR CIZELGESINDEKILER HARIC.
    #
    # Olculdu: 151 sayfada ayni baslik HEM "Bu dosyanin seyri" HEM
    # "Bunu da okuyun" bolumunde duruyordu. Iki bolum ayni sayfada, on
    # santim arayla, ayni baglantiyi veriyordu -- okur icin ikinci
    # listenin hicbir degeri yok.
    #
    # Seyir once kuruluyor ve adresleri buraya geciyor; "Bunu da
    # okuyun" yalnizca cizelgede OLMAYANLARI gosteriyor.
    haric = haric or set()
    cikti = []
    # AYNI YOL IKI KEZ EKLENMIYOR.
    #
    # Suzgec `haric` kumesine bakiyordu ama LISTENIN KENDI ICINDEKI
    # tekrari gormuyordu. Olculdu: "Para politikasi basliginda son
    # gelismeler" blogunda ayni TCMB haberi iki kez yaziyordu -- iki
    # ayri kayit, ayni sayfa (slug baslikтan turuyor).
    #
    # Ayni hata sinifinin besinci tekrari; `tekilles`, `ai_akisi`,
    # `besleme.cek` ve `dosya_cizelgesi` ile ayni. Kural: tekilleme
    # OKURUN GORDUGU kimlige (sayfa yolu) gore yapilmali.
    eklenen: set[str] = set()
    for x in hepsi:
        if x.get("yol") in eklenen:
            continue
        if x is h or not x.get("yorumlanir") or not x.get("yol"):
            continue
        if x.get("yol") in haric:
            continue
        if x.get("konu") != h.get("konu"):
            continue
        eklenen.add(x["yol"])
        cikti.append({"baslik": x.get("baslik", ""), "yol": x["yol"],
                      "kurum": x.get("kurum", ""), "tarih": x.get("tarih", "")})
    cikti.sort(key=lambda x: x["tarih"], reverse=True)
    return cikti[:DEVAM_SAYISI]


def _seyir_adresleri(seyir: dict | None) -> set:
    """Cizelgede gecen haberlerin YOLLARI."""
    if not seyir:
        return set()
    return {a.get("yol") for a in seyir.get("adimlar", ()) if a.get("yol")}


def _seyir_basliklari(seyir: dict | None) -> set:
    """Cizelgede gecen BASLIKLAR.

    Yol yetmiyor: bir analiz o haberden URETILDIGI icin ayni basligi
    tasiyabiliyor ve yolu farkli oldugu icin yol suzgecinden geciyor.
    Olculdu: 151 sayfalik tekrar 18'e indi, kalan 18'in hepsi "Bu
    veriyi kullanan analizler" blogundandi -- ayni baslik, farkli yol.
    """
    if not seyir:
        return set()
    return {(a.get("baslik") or "").strip()
            for a in seyir.get("adimlar", ()) if a.get("baslik")}


#: Dosya zaman cizelgesinde en fazla kac gelisme.
#: Uzun liste sayfayi ikinci bir gundem listesine cevirir; kisa liste
#: dosyanin YASADIGINI gosteremez.
DOSYA_ADIM = 8

#: Dosya penceresi (gun). Bir gelisme zincirinin makul omru.
DOSYA_GUN = 14


def _ilgiliyi_ayikla(ilgili: list[dict], seyir) -> list[dict]:
    """Cizelgede zaten gorunen haberleri "ilgili" listesinden cikarir.

    Iki bolum ayni varlik indeksinden besleniyor; ayiklama olmadan ayni
    baslik sayfada iki kez cikiyor. Olculdu: bir Fed sayfasinda dort
    tekrar.

    Eleme YOLA gore -- okur icin kimlik sayfanin adresidir, bizim ic
    kaydimiz degil.
    """
    if not ilgili:
        return []
    # ERKEN CIKIS KALDIRILDI.
    #
    # `if not seyir: return ilgili` yaziyordu ve tekilleme O DURUMDA
    # HIC CALISMIYORDU. Olculdu: duzeltmeden sonra tekrarli sayfa sayisi
    # 139'da SABIT kaldi -- cunku cizelgesi olmayan sayfalarda liste
    # ham donuyordu.
    #
    # Tekilleme cizelgeden BAGIMSIZ bir gereklilik; yalnizca
    # cizelge-disi birakma ona bagli.
    adimlar = getattr(seyir, "adimlar", None) if seyir else None
    if adimlar is None and isinstance(seyir, dict):
        adimlar = seyir.get("adimlar")
    varolan = {a.get("yol") for a in (adimlar or ()) if a.get("yol")}
    # LISTE KENDI ICINDE DE TEKILLENIYOR.
    #
    # Ilk surumde yalnizca cizelgeyle karsilastirdim ve olculdu: 192
    # tekrar KALDI, hepsi "Ayni dosyadaki gelismeler" bolumunun KENDI
    # icindeydi. `varlik.ilgili_haberler` ayni sayfayi birden fazla
    # varlik uzerinden dondurebiliyor (haber hem BRENT hem IR'ye bagli
    # ise iki kez geliyor).
    #
    # Bu, ayni hata sinifinin altinci tekrari. Artik desen acik:
    # BU DEPODA HER LISTE, YOL BAZLI TEKILLEME ISTIYOR.
    cikti, gorulen = [], set(varolan)
    for x in ilgili:
        y = x.get("yol")
        if not y or y in gorulen:
            continue
        gorulen.add(y)
        cikti.append(x)
    return cikti


def dosya_cizelgesi(h: dict, hepsi: list[dict], ilgili: list[dict],
                    bugun: str, varlik_haritasi: dict | None = None) -> dict:
    """Bu haberin AIT OLDUGU DOSYANIN seyri.

    NE DEGISTI
    ----------
    Haber tek seferlik bir icerikti: yayimlanir, okunur, biter. Oysa bir
    gelisme tek haberde bitmiyor -- ABD enflasyonu bekleyis, aciklama,
    Fed uyesi yorumu, tahvil tepkisi olarak siraya diziliyor ve her biri
    ayri bir sayfada oksuz duruyordu.

    Cizelge bu siralamayi GORUNUR yapiyor: okur haberin zincirin
    neresinde durdugunu goruyor, oncesini ve sonrasini tek bakista
    okuyabiliyor.

    DOSYA NEDEN ISARETLENMIYOR, TURETILIYOR
    ---------------------------------------
    Ayri bir "dosya" tablosu acip haberleri elle bagLAMAK, 130 haberlik
    gunluk akista tutulamayacak bir is. Zincir zaten elimizdeki iki
    olcumden turetiliyor:

      varlik indeksi  -- haber METNINDEN cikan ortak varliklar
      konu            -- siniflandiricidan gelen ortak konu

    Ikisi birlestiriliyor: biri digerinin kacirdigini yakaliyor.

    METIN YENIDEN YAZILMIYOR -- ve bu bilincli. "Makale kendini
    guncelliyor" demek, yayimlanmis bir cumlenin sessizce degismesi
    demek olurdu; okurun dun okudugu metin bugun baska bir sey soylerdi.
    Bunun yerine metin sabit kaliyor, DOSYA buyuyor. Guncelleme
    gorunur ve tarihli.
    """
    kendi_an = h.get("an") or h.get("tarih") or ""
    # ELEME HEM ADRESE HEM YOLA BAKIYOR.
    #
    # Once yalnizca `adres` (kaynak baglantisi) olcut alinmisti ve
    # AYNI SAYFA cizelgede uc kez cikiyordu. Sebep: ayni olay birden
    # fazla kaynaktan giriyor, her kaydin `adres`i FARKLI ama slug
    # baslikтan turedigi icin `yol` AYNI.
    #
    # Bu, bu depoda ayni hata sinifinin dorduncu tekrari (bkz.
    # `insa.tekilles`, `ai_akisi`, `besleme.cek`): bir seyi tekilerken
    # OKURUN GORDUGU kimlige bakmak gerekiyor, bizim ic kaydimiza
    # degil. Okur icin kimlik sayfanin adresidir.
    gorulen = {h.get("adres", ""), h.get("yol", "")} - {""}
    adimlar: list[dict] = []

    def ekle(x: dict) -> None:
        adres = x.get("adres") or ""
        yol = x.get("yol") or ""
        if not yol or yol in gorulen or (adres and adres in gorulen):
            return
        gorulen.add(yol)
        if adres:
            gorulen.add(adres)
        adimlar.append({
            "baslik": x.get("baslik", ""),
            "yol": x["yol"],
            "kurum": x.get("kurum", ""),
            "tarih": x.get("tarih", ""),
            # GORUNUR TARIH -- JS KAPALIYKEN OKUNAN SEY.
            #
            # Cizelge `<time class="goreli">` kullaniyor ve `zaman.js`
            # onu "3 gun once"ye ceviriyor. Ama etiketin ICINDEKI metin
            # ham ISO idi ("2026-08-18") ve JS calismadiginda okurun
            # gordugu o oluyordu. Olculdu: 1481 sayfada ham ISO tarih.
            #
            # Betige bagli bir sunum, betigin calismadigi durumda da
            # OKUNUR olmali; bu bir erisilebilirlik meselesi.
            "tarih_gorunur": gun_etiketi(x.get("tarih", "")),
            "an": x.get("an", ""),
            "kendisi": False,
        })

    # 1) Varlik indeksinden -- metinden turetilmis, en guclu bag.
    for x in ilgili or []:
        ekle(x)
    # 2) Ayni konudan -- AMA ORTAK VARLIK SARTIYLA.
    #
    # Konu tek basina fazla gevsek ve olculdu: "Tarım ve gıda" konusu
    # findik fiyati haberiyle "Mutfaklara bereket getiren lezzetler:
    # 11-17 Ağustos" yazisini ayni dosyaya koyuyordu. Ikisi ayni konu
    # ama ayni GELISME degil.
    #
    # Ortak varlik sarti zinciri daraltiyor: iki haber ayni konudaysa
    # VE en az bir ortak varliga dokunuyorsa ayni dosyanin halkasi.
    # Varlik indeksi yoksa konu sarti tek basina kaliyor -- eksik bir
    # zincir, hic zincir olmamasindan iyi.
    kendi_varlik = set()
    if varlik_haritasi:
        kendi_varlik = {v["kod"] for v in
                        varlik_haritasi.get(h.get("adres", ""), {})
                        .get("varliklar", [])}
    for x in hepsi:
        if x is h or x.get("konu") != h.get("konu"):
            continue
        if gun_farki(x.get("tarih", ""), bugun) > DOSYA_GUN:
            continue
        if kendi_varlik and varlik_haritasi:
            o_varlik = {v["kod"] for v in
                        varlik_haritasi.get(x.get("adres", ""), {})
                        .get("varliklar", [])}
            if not (kendi_varlik & o_varlik):
                continue
        ekle(x)

    # OKUNAN HABERIN KENDI KAYDI. `ekle()` disinda eklendigi icin
    # `tarih_gorunur` ONA DA verilmeli -- verilmezse cizelgede tam
    # okurun bulundugu satirda ham ISO tarih kaliyor. Olculdu: 1269
    # sayfada `ds-burada` satiri "2026-08-22" yaziyordu.
    #
    # Ayni alani iki yerde kurmak, birini unutmayi davet ediyor; ama
    # bu kayit gercekten farkli (kendisi=True, baglantisiz) ve
    # `ekle()` icine sikistirmak orayi kosullu hale getirirdi.
    adimlar.append({
        "baslik": h.get("baslik", ""), "yol": h.get("yol", ""),
        "kurum": h.get("kurum", ""), "tarih": h.get("tarih", ""),
        "tarih_gorunur": gun_etiketi(h.get("tarih", "")),
        "an": kendi_an, "kendisi": True,
    })

    # Zaman sirasi: ESKIDEN YENIYE. Ters sirada olsaydi "once su oldu,
    # sonra bu" okumasi kurulamazdi -- cizelgenin tek isi o.
    adimlar.sort(key=lambda x: x.get("an") or x.get("tarih") or "")

    # Cizelge uzunsa BASTAN kirpiliyor: en yeni gelismeler ve haberin
    # kendisi mutlaka kalmali.
    if len(adimlar) > DOSYA_ADIM:
        kendi_yer = next((i for i, a in enumerate(adimlar) if a["kendisi"]), 0)
        bas = max(0, min(kendi_yer - 2, len(adimlar) - DOSYA_ADIM))
        adimlar = adimlar[bas:bas + DOSYA_ADIM]

    # Bu haberden SONRA gelen gelisme sayisi. Sayfadaki "dosya
    # guncellendi" isareti buna bakiyor.
    sonraki = sum(1 for a in adimlar
                  if not a["kendisi"]
                  and (a.get("an") or a.get("tarih") or "") > kendi_an)

    return {"adimlar": adimlar, "sonraki": sonraki,
            "yeter": len(adimlar) >= 2}


#: Varlik kodu -> takvimdeki seri kodu.
#:
#: Varlik indeksi haberin METNINDEN cikiyor ("tarim disi istihdam" ->
#: NFP); takvim ise seri koduyla calisiyor (PAYEMS). Ikisini
#: baglamadan, bekleyis haberini yaklasan aciklamayla eslestiremiyoruz.
VARLIK_SERI = {
    "NFP": "PAYEMS",
    "CPI_US": "CPIAUCNS",   # CPIAUCSL emekli (tazelik.EMEKLI_SEBEP)
    "TUFE_TR": "TP.TUKFIY2025.GENEL",
    "UFE_TR": "TP.TUFE1YI.T1",
    "ISSIZLIK_TR": "TP.YISGUCU2.G8",
    "TCMB_FAIZ": "TP.APIFON4",
    "CARI_TR": "TP.HARICCARIACIK.K1",
    "FED": "FED_FAIZ",
}

#: Brifing kac gun ileriye bakiyor. Iki haftadan uzagi "yaklasan"
#: sayilmaz; haberin bekledigi aciklama olmaktan cikar.
BRIFING_GUN = 14


def gosterge_brifingi(h: dict, h_varliklar, takvim: list[dict]) -> dict | None:
    """Haber yaklasan bir veri aciklamasini bekliyorsa brifing kutusu.

    NEDEN VAR
    ---------
    Bekleyis haberinde ("gözler ABD'de açıklanacak tarım dışı istihdam
    verisinde") sayfada su cikiyordu:

        "Verilen metinde sayisal bir olcum bulunmadigi icin, olculen bir
         degeri secip yorumlamak mumkun degildir."

    Aciklanmamis bir veri icin dogru ama ise yaramaz bir cumle. Oysa
    veri gelmeden once de soylenecek gercek seyler var ve hepsi
    elimizde:

        1. gosterge NEDIR        -> takvim.TANIM
        2. NEYI ETKILER          -> takvim.NEDEN
        3. ne zaman, beklenti ne -> yayin takvimi + konsensus
        4. iki dalda MEKANIZMA   -> beklenti motoru

    ESLEME HABERIN VARLIKLARINDAN. Baslikta kelime aramak yerine varlik
    indeksi kullaniliyor: indeks zaten ekleri ve diakritigi cozuyor,
    ikinci bir eslestirici yazmak ayni hatayi ikinci kez yapmak olurdu.
    """
    if _takvim is None or not takvim or not h_varliklar:
        return None

    # VERI ACIKLAMASININ KENDISINDE BRIFING BASILMAZ.
    #
    # Brifing "yaklasan aciklamada ne izlenecek" kutusu ve icindeki
    # "Son aciklanan" degeri DEPODAN geliyor. Ama haberin KENDISI o
    # aciklamaysa, depodaki deger haberden daha eski olabiliyor ve
    # sayfada ayni gosterge icin IKI FARKLI GUNCEL DEGER goruluyor.
    #
    # Olculdu ve yayimlandi: basligi "ABD TÜFE: yıllık %3,73" olan
    # sayfada kutu "Son açıklanan %3,5" diyordu. Ikisi de ABD TUFE
    # yillik; okur hangisinin guncel oldugunu secemez.
    #
    # Bekleyis haberinde ("gozler TUFE verisinde") kutu DOGRU ve
    # degerli; yalnizca aciklamanin kendisinde yeri yok.
    if (h.get("adres") or "").startswith(_VERI_ONEK):
        return None

    kodlar = {VARLIK_SERI.get(v["kod"]) for v in h_varliklar}
    kodlar.discard(None)
    if not kodlar:
        return None

    for k in takvim:
        seri = k.get("seri")
        if not seri or seri not in kodlar:
            continue
        tanim = _takvim.TANIM.get(seri, "")
        neden = (_takvim.YERLI_NEDEN.get(seri) or _takvim.NEDEN.get(seri, ""))
        if not tanim:
            # Tanimi olmayan gosterge icin brifing BASILMIYOR: kutunun
            # ilk sorusu "bu nedir" ve cevabi yoksa geri kalani havada
            # kalir.
            continue
        return {
            "ad": k["ad"], "gun": k["gun"], "saat": k["saat"],
            "ulke": k["ulke"], "kesin": k["kesin"],
            "tanim": tanim, "neden": neden,
            "beklenti": k.get("beklenti"),
        }
    return None


#: Seri kodu onekine gore kaynak kunyesi.
#:
#: Baglanti YALNIZCA gercekten cozulen adreslere veriliyor. FRED her
#: seri icin kalici bir sayfa yayimliyor; EVDS'de seri bazli kalici
#: adres YOK (tek sayfalik uygulama), o yuzden yalnizca kurum adi ve
#: kok adres yaziliyor. Cozmeyecek bir baglanti vermek, okuru
#: dogrulayamayacagi bir yere gondermek olurdu.
KAYNAK_KUNYE = (
    ("TP.", "TCMB EVDS", "https://evds2.tcmb.gov.tr/", False),
    ("TCMB_POLITIKA", "TCMB · PPK basın duyurusu",
     "https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Main+Menu/"
     "Duyurular/Basin", True),
    ("", "FRED · St. Louis Fed", "https://fred.stlouisfed.org/series/", True),
)


def _seri_kaynagi(kod: str) -> dict:
    """Seri kodundan kaynak kaydi. Kod bosluksa None."""
    if not kod:
        return {}
    for onek, ad, adres, seri_baglantisi in KAYNAK_KUNYE:
        if onek and not kod.startswith(onek):
            continue
        if onek == kod == "TCMB_POLITIKA":
            return {"ad": ad, "adres": adres, "not": "politika faizi kararı"}
        if onek == "TP.":
            return {"ad": ad, "adres": adres, "not": kod}
        # FRED: seri bazli kalici sayfa var
        return {"ad": ad, "adres": adres + kod, "not": kod}
    return {}


def kaynaklar(h: dict, d, brifing: dict | None) -> list[dict]:
    """Bu SAYFANIN gercekten kullandigi kaynaklar.

    NEDEN VAR
    ---------
    Sitenin butun iddiasi "dogrulanabilir olcum". Ama okur bir sayiyi
    dogrulamak istediginde nereye bakacagini bilmiyordu: kaynak adi
    sayfanin ustunde bir yerde, seri kodu baska bir kutuda, fotograf
    atfi baska yerde.

    Bu bolum hepsini tek yere topluyor -- ve SABIT BIR LISTE DEGIL,
    sayfanin O AN kullandigi kaynaklardan turetiliyor. Kullanilmayan
    bir kaynagi listelemek, dogrulanabilirlik iddiasini sahte bir
    genislikle sismek olurdu.
    """
    cikti: list[dict] = []
    gorulen: set = set()

    def ekle(kayit: dict) -> None:
        if not kayit or not kayit.get("ad"):
            return
        im = (kayit["ad"], kayit.get("not", ""))
        if im in gorulen:
            return
        gorulen.add(im)
        cikti.append(kayit)

    # 1. Haberin kendi kaynagi. TICARI KAYNAKTA ZORUNLU.
    if h.get("adres", "").startswith("http"):
        ekle({"ad": h.get("kurum_tam") or h.get("kurum", ""),
              "adres": h["adres"],
              "not": "haberin kaynağı"})

    # 2. Sayfada gosterilen seriler.
    if d is not None:
        for g in getattr(d, "turkiye", ()) or ():
            ekle(_seri_kaynagi(getattr(g, "kod", "")))

    # 3. Brifingdeki gosterge ve takvim kaynagi.
    if brifing:
        ekle({"ad": "BLS · ABD Çalışma İstatistikleri Bürosu",
              "adres": "https://www.bls.gov/schedule/news_release/",
              "not": "yayın takvimi"})
        b = brifing.get("beklenti")
        if b is not None and getattr(b, "esik_kaynak", "") == "beklenti":
            ekle({"ad": "ForexFactory", "adres": "https://www.forexfactory.com/calendar",
                  "not": "beklenti (konsensüs)"})

    return cikti


#: Haberin kendi yapisal baglarindan en fazla kac tanesi basilir.
DUZENEK_SAYISI = 4


def duzenek(h_varliklar) -> list[dict]:
    """Haberin KENDI varliklarinin yapisal baglari.

    NEDEN VAR
    ---------
    Olculdu: 204 haber sayfasinda "Bu neden kritik?" metni yalnizca 40
    farkli surumde vardi ve en siki 34 sayfada AYNIYDI. Sebep, o metnin
    KONU tablosundan gelmesi: ayni konudaki her haber ayni cumleyi
    tasiyor.

    Bu bolum konudan degil, HABERIN KENDI VARLIKLARINDAN kuruluyor.
    Ayni olcumde 149 haberin 59 farkli varlik kumesi vardi -- yani
    konuya gore uc kattan fazla ayrisiyor. Ustelik her satir depodaki
    bir baga karsilik geliyor, uydurulmuyor.

    YON IDDIA EDILMIYOR. Bag "etkiler" der, "dusurur" demez -- varlik
    sayfalarindaki kuralin aynisi. `dayanak` alani da basiliyor:
    muhasebe kimligi ile gozlem ayni sey degil.
    """
    if _varlik is None or _beyin is None or not h_varliklar:
        return []
    kodlar = [v["kod"] for v in h_varliklar]
    cikti: list[dict] = []
    gorulen: set = set()
    try:
        with _beyin.baglan() as b:
            for kod in kodlar:
                for g in _varlik.baglar(b, kod):
                    if not g.get("aciklama"):
                        # Aciklamasiz bag SATIR OLARAK basilmiyor:
                        # "A -> B" tek basina okura mekanizmayi
                        # anlatmiyor, yalnizca yer kapliyor.
                        continue
                    im = (g["kaynak"], g["hedef"])
                    if im in gorulen:
                        continue
                    gorulen.add(im)
                    cikti.append(g)
    except Exception:
        return []
    cikti.sort(key=lambda g: -(g.get("guc") or 0))
    return cikti[:DUZENEK_SAYISI]


#: Haber konusu -> analiz kategorisi. Makale sonunda "bu veriyi kullanan
#: analizler" bolumunu besliyor.
KONU_KATEGORI = {
    "Para politikası": "Makro", "Enflasyon": "Makro", "Döviz": "Makro",
    "Enerji": "Makro", "Altın ve emtia": "Makro", "Jeopolitik": "Makro",
    "Dış ticaret": "Makro", "Borsa": "Makro",
    "Kripto varlıklar": "Teknik Görünüm",
    "Şirket haberleri": "Bilanço Analizi",
    "Bankacılık": "Bilanço Analizi",
}


def ilgili_analizler(h: dict, analizler: list,
                    haric_baslik: set | None = None) -> list[dict]:
    """Haberin konusuyla ilgili yayimlanmis analizler.

    Kategori eslemesi kaba ama DOGRU yonde: makro haberin altina
    bilanco analizi koymak okuru bosa goturur. Eslesme yoksa bolum
    hic basilmaz -- alakasiz baglanti, baglanti olmamasindan kotudur.
    """
    kat = KONU_KATEGORI.get(h.get("konu", ""))
    if not kat:
        return []
    # SEYIR CIZELGESINDEKI BASLIKLAR HARIC.
    #
    # Bir analiz o haberden URETILDIGI icin ayni basligi tasiyabiliyor
    # ve yolu farkli oldugu icin yol suzgecinden geciyordu. Olculdu:
    # 151 sayfalik tekrar once 18'e indi, kalan 18'in hepsi "Bu veriyi
    # kullanan analizler" blogundandi -- ayni baslik, farkli yol.
    haric_baslik = haric_baslik or set()
    return [{"baslik": a.baslik, "yol": a.yol, "tarih": a.tarih}
            for a in analizler
            if a.kategori == kat
            and (a.baslik or "").strip() not in haric_baslik][:DEVAM_SAYISI]


def ai_yorum_oku() -> dict[str, str]:
    """Depodaki AI yorumlari: adres -> metin. GUVENLIK SUZGECINDEN GECER.

    Tablo yoksa BOS sozluk. Yorum hatti hic calismamis olabilir ve bu
    sitenin kurulmasini engellememeli.

    SUZGEC NEDEN BURADA DA CALISIYOR
    --------------------------------
    `haber_botu/ai/guvenlik.py` yorum URETILIRKEN calisiyor. Ama metin
    bir kez depoya yazildiktan sonra bir daha sorgulanmiyordu: kural
    sonradan SIKILASTIRILDIGINDA eski yorumlar yayinda kalmaya devam
    ediyordu.

    OLCULDU (2026-10-11): depodaki 2.576 yorum tarandi, yayimlanmis
    578 yorumdan BIRI bugunku kurala takiliyordu --

      "Bakir fiyatlari 2026 yili icin 12.000 dolar/ton seviyesine
       ulasacak."

    Kaynak haberin basligi tahminin BofA'ya ait oldugunu soyluyor;
    yorum atfi dusurup kesinlik olarak yazmis. Desen o gun eklendi ama
    METIN DEPODAYDI, yani desen tek basina hicbir sey degistirmezdi.

    Artik suzgec HER INSADA calisiyor: kural sikilastiginda eski
    icerik de kendiliginden temizleniyor.

    `yayinlanabilir()` DEGIL `tara()` KULLANILIYOR: birincisi yasal
    uyarinin METNIN ICINDE olmasini da sart kosuyor, oysa bu sitede
    uyari SABLONDA duruyor. Burada sorulan tek sey YASAK bulgu var mi.

    SESSIZ ATLAMA YOK: dusen yorum sayisi ekrana yaziliyor.
    """
    if _beyin is None:
        return {}
    try:
        with _beyin.baglan() as b:
            r = b.execute("SELECT adres, metin FROM ai_yorum").fetchall()
    except Exception:
        return {}
    return yorum_suz({x[0]: x[1] for x in r})


def yorum_suz(hepsi: dict) -> dict:
    """YASAK bulgu tasiyan yorumlari ayiklar. Gerekce `ai_yorum_oku`da.

    AYRI FONKSIYON, cunku `ai_yorum_oku` gercek depoyu okuyor ve ona
    bagli bir sinama her kosuda degisen veriye baglanirdi -- bu depoda
    bir kez yasandi ve sinama urunde kusur yokken kirmizi dondu.
    Burasi sentetik sozlukle sinanabiliyor.
    """
    try:
        sys.path.insert(0, str(KOK.parent / "haber_botu" / "ai"))
        import guvenlik as _g                    # noqa: PLC0415
    except Exception as e:                       # noqa: BLE001
        # Suzgec iceri alinamazsa SESSIZ GECILMIYOR: sebep yaziliyor.
        # Yorumlar yine basiliyor -- suzgecin kurulamamasi siteyi
        # yorumsuz birakmamali, ama bunu bilmeden gecmek de olmaz.
        print(f"  ai yorumu: guvenlik suzgeci yuklenemedi ({e}); "
              f"{len(hepsi)} yorum DENETLENMEDEN basiliyor")
        return dict(hepsi)
    # YAZIM DA HER INSADA (2026-12-20): kural depodaki eski yorumlari
    # da duzeltsin -- "suzgec uretimde degil yayinda calismali".
    try:
        import turkce_yazim as _ty               # noqa: PLC0415
    except Exception:                            # noqa: BLE001
        _ty = None
    temiz, dusen = {}, []
    for adres, metin in hepsi.items():
        if _ty is not None and metin:
            metin = _ty.duzelt(metin)[0]
        yasak = [x for x in _g.tara(metin) if x.seviye is _g.Seviye.YASAK]
        if yasak:
            dusen.append((adres, yasak[0].aciklama))
        else:
            temiz[adres] = metin
    if dusen:
        print(f"  ai yorumu: {len(dusen)} yorum guvenlik suzgecine takildi "
              f"ve BASILMADI")
        for _a, _n in dusen[:5]:
            print(f"    {_a[:58]}  <- {_n}")
    return temiz


def gun_farki(tarih: str, bugun: str) -> int:
    """Iki ISO tarih arasindaki gun. Cozulemezse 0 -- yani "taze" sayilir.

    Bilinmeyen tarihte uyari BASILMIYOR: yanlis uyari, uyarinin kendisini
    degersizlestirir.
    """
    try:
        a = datetime.strptime(tarih[:10], "%Y-%m-%d")
        b = datetime.strptime((bugun or "")[:10], "%Y-%m-%d")
    except (ValueError, TypeError):
        return 0
    return max(0, (b - a).days)


def tazele(h: dict, foto_kayit) -> dict:
    """Turetilmis alanlari BUGUNKU siniflandiricilarla yeniden hesaplar.

    Depoda yalnizca ham olgu saklaniyor (baslik, ozet, kurum, tarih).
    Konu, bolge, fotograf ve baglam burada uretiliyor.

    NEDEN BOYLE: turetilmis alanlar depoda saklandiginda, siniflandirici
    duzeldikten sonra bile ESKI degeri tasiyorlardi. Olculen sonuc --
    "Goldman Sachs'tan Turkiye icin faiz uyarisi: Indirim beklentisi
    OTELENEBILIR" haberi, "otel" kalibi "otelenebilir" icinde eslestigi
    icin Turizm sayilmis; siniflandirici duzeltildikten SONRA bile otel
    fotografiyla ve "Turizm geliri doviz kazandirir" cumlesiyle yeniden
    yayimlanmisti.

    Simdi tersi calisiyor: bir siniflandirma hatasi duzeltildiginde
    ARSIVIN TAMAMI kendiliginden duzeliyor.
    """
    # VERI ACIKLAMALARI BASLIKTAN SINIFLANDIRILMAZ.
    #
    # Bu haberler RSS'ten degil seriden uretiliyor; konusu, gerekcesi ve
    # bolgesi serinin KENDI tanimindan geliyor. Baslik siniflandiricisina
    # sokmak, "ABD cekirdek PCE: yillik %3,29" basligini yeniden tahmin
    # etmeye calismak olurdu -- ve `neden_onemli` alanini silerdi.
    #
    # Turetilmis alanlar yine YENIDEN hesaplaniyor, ama dogru kaynaktan:
    # adreste yazili seri kodundan.
    adres = h.get("adres", "")
    if adres.startswith(_VERI_ONEK) and _takvim is not None:
        kod = adres[len(_VERI_ONEK):].split("/")[0]
        # HER IKI TABLO da taraniyor. Yalnizca `SERILER` bakildiginda
        # yerli (TP.*) seriler eslesmiyor ve `konu` HIC atanmiyordu;
        # sablon `h["konu"]` bekledigi icin kurulum KeyError ile
        # duruyordu -- sessiz degil, ama gec fark edilen bir hata.
        for s in (_takvim.SERILER + _takvim.YERLI_SERILER):
            if s[0] == kod:
                h["konu"] = s[3]
                break
        # Seri tablodan kaldirilmis olabilir; konu yine de dolmali.
        h.setdefault("konu", "Şirket haberleri")
        h["neden_onemli"] = (_takvim.YERLI_NEDEN.get(kod)
                             or _takvim.NEDEN.get(kod)
                             or h.get("neden_onemli", ""))
        h["bolge"] = "TR" if kod.startswith("TP.") else "DUNYA"
        h["yorumlanir"] = True
        h.setdefault("kanallar", [])
        if foto_kayit is not None and not h.get("foto"):
            f = foto_kayit.sec(h.get("konu", ""), adres)
            h["foto"] = f.dosya if f else ""
            h["foto_atif"] = f.kisa_atif if f else ""
        return h

    # MANSET UZUNLUGU: turetilmis alan, depoda SAKLANMIYOR.
    #
    # Kisaltma burada yapiliyor cunku bir GORUNUM kararidir; depoda tam
    # baslik duruyor ve kural degisirse arsivin tamami kendiliginden
    # yeniden hesaplaniyor -- `tazele`nin var olma sebebi bu.
    #
    # Olculdu: yayimlanan 31 basligin uzunlugu 110 karakteri asiyordu,
    # en uzunu 231 karakterdi. Bunlar manset degil, tel-ajans
    # uyarisinin cumlesinin tamamiydi.
    #
    # BILGI KAYBOLMUYOR: sayfa govdesi basligin TAM metnini zaten
    # tekrar ediyor (olculdu, bire bir). Okur kisa manseti gorup tam
    # cumleyi hemen altinda buluyor.
    # VERI BASLIGI BUGUNKU KURALLARLA.
    #
    # Olculdu (2026-12-18): "181k" "181,00", "8.70B" "8,70" basiliyordu,
    # revizyonlu basliklarda onceki deger dusuyordu, bir baslikta ceviri
    # artigi "<g id="1"/>" yayimlandi. Uretici duzeldi ama baslik depoda
    # bir kez yaziliyor; onarim burada, yayin aninda.
    #
    # ADRES ESKI BASLIKTAN. Slug basliktan uretiliyor (`haber_yolu`);
    # onarilan baslik adresi degistirseydi yayimlanmis her veri haberinin
    # baglantisi kirilirdi. `baslik_adres` ILK gorulen basligi tutuyor --
    # tazele iki kez kossa da degismiyor.
    # Onarim `veri_basligi.kaydi_onar`da -- AI yorum hatti da AYNI islevi
    # cagiriyor; model okurun gordugu metni gormeli.
    if _vb is not None and h.get("baslik") and h.get("baslik_kaynak"):
        _eski_baslik = h["baslik"]
        if _vb.kaydi_onar(h):
            h.setdefault("baslik_adres", _bicim.manset_kisalt(_eski_baslik)
                         if _bicim is not None else _eski_baslik)
    if _bicim is not None and h.get("baslik"):
        h["baslik"] = _bicim.manset_kisalt(h["baslik"])

    baslik_ozgun = h.get("baslik_kaynak") or h.get("baslik") or ""
    # Siniflandirma ORIJINAL baslikla yapilir, cevirisiyle degil: makine
    # cevirisi "policy rate"i "politika orani" yapabilir ve isaret
    # eslesmez. (uret_gundem.py ayni kurali uyguluyor.)
    if _besleme is not None:
        # SINIFLANDIRMA ONCE ORIJINAL BASLIKTA, sonra CEVIRIDE.
        #
        # Kaliplar Turkce; orijinal baslik Ingilizce oldugunda hicbiri
        # tutmuyor ve her sey varsayilan kovaya duşuyor. Olculdu: ana
        # sayfadaki 40 akis kaleminin 23'u "Sirket haberleri"ndeydi ve
        # neredeyse hicbiri sirket haberi degildi. Ceviri uzerinden
        # bakilinca bu sayi 10'a iniyor.
        #
        # Orijinal ONCE kaliyor: makine cevirisi kurum adini
        # bozabiliyor ve dogru eslesmeyi kacirabiliyor. Ceviri
        # YEDEK -- yalnizca orijinal bir sey bulamadiginda.
        _vars = h.get("konu") or "Şirket haberleri"
        _konu = _besleme.konu_bul(baslik_ozgun, "")
        if not _konu and h.get("baslik"):
            _konu = _besleme.konu_bul(h["baslik"], "")
        h["konu"] = _konu or _vars
        h["bolge"] = _besleme.bolge_bul(baslik_ozgun, h.get("dil", "tr"))
    if _yorum is not None:
        baglam = _yorum.siniflandir(baslik_ozgun, h.get("konu", ""),
                                    h.get("kurum", ""), bool(h.get("ticari")))
        h["yorumlanir"] = baglam.yorumlanir
        h["neden_onemli"] = baglam.neden_onemli
        h["kanallar"] = list(baglam.kanallar)
        h["kanal_basligi"] = baglam.kanal_basligi

    # GURULTU SUZGECI CEVIRI UZERINDE DE KOSUYOR.
    #
    # Suzgec BESLEME aninda, ORIJINAL baslikta calisiyor -- ama
    # kaliplarin cogu TURKCE. Yabanci dilli kaynakta suzgec bu yuzden
    # fiilen kordu. Olculdu:
    #
    #   gurultu_mu("Drone strikes ... kill and injure civilians")  -> False
    #   gurultu_mu("... sivilleri ... oldurdu ve yaraladi")        -> True
    #
    # Sivil kayip haberi bir finans arastirma platformunda yayimlandi
    # cunku Ingilizce hali suzgece takilmadi. Yayimdaki 540 haberin
    # 1'i bu bosluktan gecmisti -- dar ama gercek.
    #
    # SIRA ONEMLI: bu blok `baglam.yorumlanir` ATAMASINDAN SONRA
    # gelmeli. Once yukariya koymustum ve hicbir sey olmadi --
    # siniflandirici bayragi yeniden hesaplayip GERI ACIYORDU. Sessiz
    # bir islemsizlikti: kod calisiyor, sayfa degismiyordu.
    #
    # Tazeleme aninda kosuyor, yani kalip listesine yeni bir sey
    # eklendiginde arsivin tamami kendiliginden yeniden suzuluyor.
    if _besleme is not None and h.get("yorumlanir") and h.get("baslik"):
        if _besleme.gurultu_mu(h["baslik"]):
            h["yorumlanir"] = False
    # TICARI KAYNAK OZETI KISA ALINTI SINIRINDA TUTULUYOR.
    # ----------------------------------------------------
    # Ticari bir ajansin kendi ozetini yayimlamak, kaynagi anip
    # baglanti vermekle mesru bir IKTIBAS olur (FSEK m.35): kisa,
    # kaynak gosterilmis ve kendi degerlendirmemizin yaninda.
    #
    # Olculdu (2026-08-23): basilan metin ortalama 172, medyan 158
    # karakter -- yani zaten kisa alinti olcusunde. Yalnizca 20 ornek
    # 300 karakteri asiyordu ve bir metnin "kisa" sayilmasi
    # uzunluguna bagli.
    #
    # Bu yuzden metin SILINMIYOR, TAVANLANIYOR. Silmek okurun olayin
    # ne oldugunu ogrenmesini engellerdi ve kaynagi anmak zaten
    # hakkin kullanim sarti.
    #
    # Kesme CUMLE SINIRINDA: yarim cumle, yanlis cumleden beter
    # okunur (ayni kural `kart_yorumu` icinde de yazili).
    if h.get("ticari") and h.get("ozet"):
        h["ozet"] = kart_yorumu(h["ozet"], 280, 4)

    if foto_kayit is not None:
        # Ayni haber her zaman ayni fotografi alir (adres belirleyici).
        f = foto_kayit.sec(h.get("konu", ""), h.get("adres", ""))
        h["foto"] = f.dosya if f else ""
        # CC BY atfi zorunlu -- gorselin altinda basiliyor.
        h["foto_atif"] = f.kisa_atif if f else ""
    return h


def arsiv_haberleri(guncel_adresler: set[str], foto_kayit) -> list[dict]:
    """Depoda sayfa yuku olan ama guncel pencerede olmayan haberler.

    Yalnizca `sayfa_veri` dolu olanlar donuyor: bu alan eklenmeden once
    kaydedilmis haberlerin ozeti hic saklanmadi, dolayisiyla sayfalari
    yeniden uretilemez. Onlari eksik veriyle basmak, bos kabuk sayfalar
    yayimlamak olurdu.
    """
    if _beyin is None:
        return []
    try:
        with _beyin.baglan() as b:
            # `yorumlanir` SARTI EKLENDI.
            #
            # Arsiv yalnizca `sayfa_veri`ye bakiyordu ve bayrak hic
            # okunmuyordu. Sonuc: bir oge sonradan "yayimlanmaz" diye
            # isaretlense bile sayfasi her insada YENIDEN uretiliyordu.
            # Olculdu -- gurultu suzgeci siklastirildiktan sonra alti
            # sayfa hala ayaktaydi: silahli saldiri, taziye mesaji,
            # market indirim katalogu.
            #
            # Bayragi indirmek artik gercekten sayfayi kaldiriyor.
            satirlar = b.execute(
                "SELECT adres, sayfa_veri FROM haber"
                " WHERE sayfa_veri IS NOT NULL AND yorumlanir = 1"
                " ORDER BY tarih DESC, ilk_gorulme DESC"
                " LIMIT ?", (ARSIV_SINIRI,)).fetchall()
            # ADI BELLI PROGRAMLAR SINIRDAN BAGIMSIZ.
            #
            # Sinir tarihe gore kesiyor; "Trump Hesaplari" haberlerinin
            # 12'sinin 8'i (Agustos-Kasim) pencerenin disindaydi ve
            # kendi sablonu yazilsa da geri gelemiyordu. Desen
            # `gundem_yorum.PROGRAM_DEPO_DESENI`nden okunuyor; burada
            # kopyasi yok. Yayim karari yine `tazele` -> `siniflandir`.
            _desenler = tuple(getattr(_yorum, "PROGRAM_DEPO_DESENI", ())
                              if _yorum is not None else ())
            if _desenler:
                _var = {a for a, _y in satirlar}
                satirlar = list(satirlar) + [
                    r for r in b.execute(
                        "SELECT adres, sayfa_veri FROM haber"
                        " WHERE sayfa_veri IS NOT NULL AND yorumlanir = 1"
                        " AND (" + " OR ".join(
                            "lower(baslik_kaynak) LIKE ?" for _ in _desenler)
                        + ") ORDER BY tarih DESC", _desenler).fetchall()
                    if r[0] not in _var]
    except Exception as e:
        print(f"  arsiv okunamadi: {e}")
        return []

    cikti: list[dict] = []
    dusen = 0
    for adres, yuk in satirlar:
        if adres in guncel_adresler:
            continue
        try:
            h = json.loads(yuk)
        except (TypeError, ValueError):
            continue
        h["adres"] = adres
        h["arsiv"] = True
        tazele(h, foto_kayit)
        # Yeniden siniflandirmada "yorumlanmaz" cikan haber sayfasiz
        # kaliyor. Bu, duzeltmenin CALISTIGI anlamina geliyor: eskiden
        # yanlislikla yorumlanan bir duyuru artik yorumlanmiyor.
        if not h.get("yorumlanir"):
            dusen += 1
            continue
        # Adres BASLIKTAN yeniden turetiliyor: tek dogru kaynak baslik.
        h["yol"] = haber_yolu(h)
        cikti.append(h)
    if dusen:
        print(f"  {dusen} arsiv haberi yeniden siniflandirmada elendi")
    return cikti


def tekilles(haberler: list[dict]) -> list[dict]:
    """Ayni olayin ikinci kaydini eler -- EN GUNCELI KALIR.

    NEDEN INSA ICINDE, TEK SEFERLIK BETIKTE DEGIL
    ---------------------------------------------
    Once bunu depoyu temizleyen ayri bir araca yazdim ve calisti: 187
    fazla kayit yayimdan dustu. Sonraki insa hepsini GERI YAYIMLADI.
    Sebep asagida, yayim dongusunun basinda: `UPDATE haber SET
    yayimlandi=0` ile bayrak sifirlaniyor ve liste bastan yaziliyor.
    Yani depoyu temizlemek, her kosuda kendini bozan bir isti.

    Eleme LISTEDE olmali, depoda degil. Depo neyi gordugumuzun kaydi;
    hangisini yayimladigimiz bir SECIM ve secim burada yapiliyor.

    "AYNI OLAY" = AYNI GUN + AYNI BASLIK
    ------------------------------------
    Yalnizca baslige bakmak yanlis olurdu: "Borsa gunu yukselisle
    tamamladi" her yukselis gununde yeniden yaziliyor ve bunlar ayri
    gunlerin ayri haberleri. Olculdu -- yalnizca baslikle 1003 kayit
    elenecekti, yani arsivin bes te biri. Gun olcutu de tek basina
    yetmez; ikisi BIRLIKTE ayni olayi isaret ediyor.

    Ayni olay birden fazla kaynaktan giriyor (ayni gun, ayni baslik,
    farkli adres) ve her biri ayri kart uretiyordu. Okur icin ayni
    haberi listede uc kez gormek demek.
    """
    gorulen: dict[tuple[str, str], dict] = {}
    sira: list[dict] = []
    for h in haberler:
        baslik = " ".join((h.get("baslik") or "").split()).casefold()
        gun = (h.get("tarih") or "")[:10]
        if not baslik or not gun:
            # Olcemedigimizi elemiyoruz: baslik ya da tarih yoksa
            # "ayni mi" sorusunu cevaplayamayiz ve tahminle silmek,
            # sessizce haber dusurmek olur.
            sira.append(h)
            continue
        anahtar = (baslik, gun)
        onceki = gorulen.get(anahtar)
        if onceki is None:
            gorulen[anahtar] = h
            sira.append(h)
            continue
        # EN GUNCEL KALIR. Damga yoksa elde olan korunuyor.
        yeni_an = h.get("an") or h.get("tarih") or ""
        eski_an = onceki.get("an") or onceki.get("tarih") or ""
        if yeni_an > eski_an:
            sira[sira.index(onceki)] = h
            gorulen[anahtar] = h
    return _yolla_tekilles(_benzer_tekilles(sira))


#: Iki haberin "ayni olay" sayilmasi icin gereken en az ortusme.
#:
#: OLCULDU (2026-10-07), yayimlanmis 1.060 haberin tamami ikili
#: karsilastirildi. Deger, baslik + ozet uzerinden Jaccard ortusmesi
#: (dort harften uzun kelimeler + butun sayilar).
#:
#:   >= 0,70  10 cift  -- HEPSI gercek tekrar
#:   >= 0,60  17 cift  -- hepsi gercek tekrar
#:   >= 0,50  24 cift  -- hala dogru
#:   >= 0,48           -- ILK YANLIS: "Kuresel piyasalar ABD tarim
#:                        disi istihdam verisine odaklandi" ile
#:                        "Kuresel piyasalar yogun veri gundemine"
#:   >= 0,44           -- "Borsa haftaya YUKSELISLE basladi" ile
#:                        "Borsa gune DUSUSLE basladi": zit haber
#:
#: Esik 0,70 secildi, 0,60 degil. Gerekce: bir haberi YANLISLIKLA
#: dusurmek, tekrari birakmaktan agir. En kotu yanlis 0,48'de
#: goruldugune gore 0,70 genis bir pay birakiyor. Esigi olculen en
#: kotu degerin hemen ustune koymak, bu depoda yazili bir tuzak --
#: bkz. `test_kontrast.py`, esik gercekte elemeli.
BENZER_ESIGI = 0.70

#: Esigin hemen altinda kalanlar BUYUYORSA gorunur olsun diye
#: sayiliyor; dusurulmuyor.
BENZER_ALT = 0.55

_BENZER_SAYI = re.compile(r"[0-9]+[.,]?[0-9]*")

#: Elenen sayfadan KALAN sayfaya yonlendirme. `_redirects` buradan da
#: besleniyor.
#:
#: NEDEN GEREKLI -- CANLIDA GORULDU (2026-10-07). Eleme yayina
#: cikarildi ve elenen sayfanin adresi denendi:
#:
#:   /haber/kuresel-piyasalar-yogun-veri-gundemine-odaklandi/  ->  404
#:
#: O sayfa daha once YAYINDAYDI: arama motoru biliyor, paylasilmis
#: olabilir. `tekrar_temizle.py` kendi bas yorumunda tam bunu
#: soyluyordu -- "silip birakmak, okuru bos sayfaya gondermek olurdu".
#: Ayni hatayi yeni bir yerde tekrarlamis olduk; fark, bu kez
#: yayindan once degil SONRA gorulmesiydi.
#:
#: Kayit `insa()` icinde harita ile birlesip `yonlendirme_satirlari`
#: dogrulamasindan geciyor: kaynak uretilmemis, hedef uretilmis
#: olmali. Eleme bu iki kosulu zaten sagliyor.
#:
#: KALICI DOSYAYA YAZILMIYOR -- VE BU BILINCLI. Harita her kosuda
#: yeniden hesaplaniyor, yani yonlendirme tam olarak HEDEFI YASADIGI
#: surece yasiyor. Arsiv `ARSIV_SINIRI` ile sinirli; bir haber
#: pencereden dustugunde AYNI GUNUN oteki surumu de dusuyor, cunku
#: ikisi komsu tarihli. Yani hedef kaybolunca yonlendirme de
#: kaybolmali -- var olmayan bir sayfaya 301 vermek, 404'ten iyi
#: degil. `yonlendirme_satirlari` zaten o kaydi atliyor.
BENZER_YONLENDIRME: dict[str, str] = {}


def _benzer_jeton(metin: str) -> set[str]:
    """Karsilastirma jetonlari: uzun kelimeler + BUTUN SAYILAR.

    SAYILAR SART. Ilk olcumde yalnizca kelimelere bakiliyordu ve
    "ABD MBA 30 Yillik Mortgage Orani: %7,12" ile ayni basligin
    %7,30'lu surumu 1,00 benzerlik veriyordu -- iki AYRI veri
    aciklamasi. Sayiyi jetona katmak bu ciftlerin tamamini ayirdi.

    Turkce katlama `varlik.katla` ile yapiliyor: ayni isi yapan
    ikinci bir katlayici yazmak, bu depoda yazili diakritik
    tuzaginin tam kendisi olurdu.
    """
    k = _varlik.katla(metin) if _varlik is not None else metin.lower()
    return ({w for w in re.findall("[a-z]+", k) if len(w) > 3}
            | set(_BENZER_SAYI.findall(k)))


def _sayi_uyusmazligi(a: str, b: str) -> bool:
    """Iki BASLIK sayi tasiyor ama hicbiri ortak degil mi?

    Bu durumda ayni sablonun iki ayri veri aciklamasidir ve ortusme
    ne kadar yuksek olursa olsun AYRI HABERDIR. Olculen ornekler:

      "TUFE: %29,73"                 ile "Yi-UFE: %27,38"      0,62
      "Isvicre Cekirdek TUFE %0,50"  ile "Euro Bolgesi %2,50"  0,62
      "ABD tuketici enflasyon %4,00" ile "guven (Michigan) 51,7" 0,59

    TEK TARAFLI eksiklik uyusmazlik SAYILMIYOR: "Pezeskiyan: ABD ile
    imzalanan mutabakata bagliyiz" basliginda sayi yok, ayni haberin
    oteki surumunde "17 Haziran" var -- ikisi ayni olay.
    """
    sa = set(_BENZER_SAYI.findall(_varlik.katla(a) if _varlik else a.lower()))
    sb = set(_BENZER_SAYI.findall(_varlik.katla(b) if _varlik else b.lower()))
    return bool(sa and sb and not (sa & sb))


#: Yon celiskisi ciftleri -- "zit haber ayni haber degildir".
#:
#: OLCULDU (2026-10-07): ilk kosuda "VIOP'ta endeks kontrati gune
#: DUSUSLE basladi" haberi, "VIOP endeks kontrati gune YUKSELISLE
#: basladi" haberiyle 0,77 benzerlik verip ELENDI. Ikisi zit haber.
#: Sebep: bu basliklarin ozeti sablon, yani kelimelerin neredeyse
#: tamami ortak ve ayiran TEK SEY yon kelimesi.
#:
#: Esigi yukseltmek cozmezdi -- yanlis 0,77'deydi, yani olculen
#: gercek tekrarlarin (0,72 ve 0,74) USTUNDE. Esik hangi degere
#: cekilse ya yanlisi birakir ya dogruyu keserdi. Olcut eksikti.
#:
#: Liste KAPALI bir kume: yon antonimleri. Sitenin butun konusu yon
#: oldugu icin bu, uydurma bir istisna listesi degil alanin kendi
#: ayrimi. Eslesme `varlik._tekil_esliyor` ile, yani kelime basi +
#: Turkce ek -- ikinci bir eslestirici YAZILMADI. Tuzak kelimeler
#: sinandi: "karar" -> kar DEGIL, "zaman" -> zam DEGIL,
#: "zarar" -> zarar olarak isaret URETMIYOR.
YON_CIFTLERI = (
    ("yukselis", "dusus"), ("yukseldi", "dustu"),
    ("yukseliyor", "dusuyor"), ("artis", "azalis"), ("artti", "azaldi"),
    ("alicili", "saticili"), ("pozitif", "negatif"),
    ("onayladi", "reddetti"), ("guclendi", "zayifladi"),
    ("indirim", "zam"),
)


def _yon_isaretleri(metin: str) -> set:
    if _varlik is None:
        return set()
    k = _varlik._aranacak(metin)
    isaret = set()
    for g, (a, b) in enumerate(YON_CIFTLERI):
        if _varlik._tekil_esliyor(k, a):
            isaret.add((g, 0))
        if _varlik._tekil_esliyor(k, b):
            isaret.add((g, 1))
    return isaret


def _yon_celiskisi(a: str, b: str) -> bool:
    """Iki baslik ZIT yon soyluyor mu?

    Yalnizca BIR taraf isaret tasiyorsa celiski YOK: eksik bilgi,
    celisen bilgi degil. Ayni cift icinde HEM yukselis HEM dusus
    gecen baslik ("yukselisten dususe dondu") da celiski saymiyor --
    o baslik iki yonu birden anlatiyor.
    """
    ya, yb = _yon_isaretleri(a), _yon_isaretleri(b)
    for grup in range(len(YON_CIFTLERI)):
        a0, a1 = (grup, 0) in ya, (grup, 1) in ya
        b0, b1 = (grup, 0) in yb, (grup, 1) in yb
        # IKI YONU BIRDEN ANAN BASLIK HICBIR YON IDDIA ETMIYOR.
        # "Enflasyon yukselisten dususe dondu" hem yukselis hem dusus
        # tasiyor; onu "yukselis" sayip oburuyle celiskili ilan etmek,
        # cumlenin anlamini tersine okumak olurdu.
        if (a0 and a1) or (b0 and b1):
            continue
        if (a0 and b1) or (a1 and b0):
            return True
    return False


def _benzer_tekilles(haberler: list[dict]) -> list[dict]:
    """AYNI OLAYIN FARKLI BASLIKLI ikinci kaydini eler.

    NEDEN YETMIYORDU
    ----------------
    Ustteki eleme "ayni gun + BIREBIR ayni baslik" diyor. Gercek
    tekrarlarin basligi ise farkli: ayni olayi iki kaynak iki ayri
    cumleyle yaziyor. Olculdu (2026-10-07), yayimlanmis 1.060 haber
    ikili karsilastirildi -- 10 cift ayni olayin iki sayfasiydi:

      "Kuresel piyasalar yogun veri gundemine odaklandi"      [AA]
      "Gelecek hafta kuresel piyasalar yogun veri gundemine"  [BloombergHT]

      "Hurmuz krizinde petrol ve gaz arzi kesintisi %14'u buldu"  [AA]
      "Hurmuz krizinde kuresel enerji arzinin %14'u kesintiye"    [Ekonomim]

    Ayni iki sayfa `/haber/` altinda ayri adreslerle duruyordu: okur
    icin ayni haberi iki kez gormek, arama motoru icin kendi
    kendimizle rekabet.

    `haber_botu/tekrar_temizle.py` BU SINIFI GORMUYOR -- olcutu
    birebir baslik ve olcum kipinde "kaldirilacak sayfa dosyasi: 0"
    diyor: buldugu gruplarin tamami zaten ayni dosyayi gosteriyor.

    ELEME LISTEDE, DEPODA DEGIL -- ustteki `tekilles` ile ayni
    gerekce: depo neyi gordugumuzun kaydi, hangisini yayimladigimiz
    bir secim.

    KOMSU GUN DE SAYILIYOR: ayni olay gece yarisini gecen iki
    kaynakta ayri gune dusebiliyor. Olculen ciftlerin ucu boyleydi.

    EN GUNCEL KALIR -- ustteki elemeyle ayni kural.
    """
    if not haberler:
        return haberler
    # Gune gore sirali gezinti: komsu olmayan gune ulasinca duruyoruz.
    sirali = sorted(range(len(haberler)),
                    key=lambda i: (haberler[i].get("tarih") or ""))
    jeton: dict[int, set[str]] = {}
    for i in sirali:
        h = haberler[i]
        jeton[i] = _benzer_jeton((h.get("baslik") or "") + " "
                                 + (h.get("ozet") or "")[:500])
    dusen: set[int] = set()
    yakin = 0
    for a in range(len(sirali)):
        i = sirali[a]
        if i in dusen:
            continue
        gi = (haberler[i].get("tarih") or "")[:10]
        for bidx in range(a + 1, len(sirali)):
            j = sirali[bidx]
            gj = (haberler[j].get("tarih") or "")[:10]
            if not gi or not gj or _gun_farki(gi, gj) > 1:
                break
            if j in dusen:
                continue
            ji, jj = jeton[i], jeton[j]
            if len(ji) < 8 or len(jj) < 8:
                # Olcemedigimizi elemiyoruz: cok kisa basliklarda
                # ortusme gurultuden ibaret.
                continue
            ortak = len(ji & jj) / len(ji | jj)
            if ortak < BENZER_ALT:
                continue
            if _sayi_uyusmazligi(haberler[i].get("baslik") or "",
                                 haberler[j].get("baslik") or ""):
                continue
            # ZIT YON = AYRI HABER. Sablonlu basliklarda ortusme
            # 0,77'ye cikiyor ve ayiran tek sey yon kelimesi.
            if _yon_celiskisi(haberler[i].get("baslik") or "",
                              haberler[j].get("baslik") or ""):
                continue
            if ortak < BENZER_ESIGI:
                yakin += 1
                continue
            # EN GUNCEL KALIR.
            ai = haberler[i].get("an") or haberler[i].get("tarih") or ""
            aj = haberler[j].get("an") or haberler[j].get("tarih") or ""
            _dusecek = j if aj <= ai else i
            _kalacak = i if _dusecek == j else j
            dusen.add(_dusecek)
            _dy = haberler[_dusecek].get("yol")
            _ky = haberler[_kalacak].get("yol")
            if _dy and _ky and _dy != _ky:
                BENZER_YONLENDIRME[_dy] = _ky
            if i in dusen:
                break
    if dusen or yakin:
        print(f"  benzer haber: {len(dusen)} elendi "
              f"(esik {BENZER_ESIGI}), {yakin} esige yakin birakildi")
    return [h for k, h in enumerate(haberler) if k not in dusen]


def _gun_farki(a: str, b: str) -> int:
    """Iki ISO gun arasindaki fark; okunamazsa BUYUK deger doner.

    Buyuk deger "komsu degil" demek, yani karsilastirma yapilmiyor --
    olcemedigimiz yerde elemiyoruz.
    """
    try:
        return abs((datetime.strptime(b[:10], "%Y-%m-%d")
                    - datetime.strptime(a[:10], "%Y-%m-%d")).days)
    except ValueError:
        return 99


def _yolla_tekilles(haberler: list[dict]) -> list[dict]:
    """AYNI ADRESE dusen kayitlardan EN YENISI kalir.

    NEDEN `tekilles`IN ICINDE, AYRI BIR ADIM DEGIL
    ----------------------------------------------
    Yukaridaki eleme "ayni gun + ayni baslik" diyor ve FARKLI GUNLERI
    bilerek ayri haber sayiyor -- dogru karar: "Borsa gunu yukselisle
    tamamladi" her yukselis gununun ayri haberi.

    Ama `haber_yolu` adresi YALNIZCA BASLIKTAN uretiyor. Yani iki kod
    yolu ayni soruya iki farkli cevap veriyordu:

        tekilles  -> "bunlar ayri haber"
        haber_yolu-> "bunlarin adresi ayni"

    Sonuc olculdu (2026-09-18): 13 adres 54 kaydi tasiyordu ve yazma
    dongusu tarih-azalan sirada ilerleyip her seferinde uzerine
    yazdigi icin SON yazilan, yani EN ESKI surum yayinda kaliyordu.
    On ucunde de. Okur bugunun akisindan "Akaryakit fiyatlarinda son
    durum"a tikladiginda 28 gun onceki yakit fiyatini goruyordu; bu
    eksik sayfa degil, YANLIS BILGI. O adreslere siteden ~512 ic
    baglanti gidiyordu (ana sayfa, /gundem/, 96 haber sayfasi).

    Eleme buraya kondu ki iki cevap bir daha ayrisamasin: `tekilles`in
    ciktisi artik "her kalem AYRI BIR SAYFA" garantisi veriyor.

    NEDEN TARIH EKLI AYRI ADRES DEGIL
    ---------------------------------
    Olculdu: 13 grubun 11'inde baslik BIREBIR ayni. Tarih eki 41 yeni
    adres uretirdi ve hepsi ozdes baslikli, ayni sablonlu, yalnizca
    rakamlari degisen sayfalar olurdu -- "ayni icerigi farkli adreslere
    dagitma" yasagina dogrudan giriyor. Dusen 41 kart zaten AYNI
    sayfaya gidiyordu; kaybedilen bir sayfa yok, tekrar eden bir
    baglanti eksiliyor.

    EN YENI OLAN ILK SIRADA: liste tarih-azalan geldigi icin bir
    adresin ilk gorulen kaydi en tazesidir. Yine de damgaya bakiliyor
    -- sira bozulursa sessizce eski surume donmesin.
    """
    gorulen: dict[str, dict] = {}
    sira: list[dict] = []
    for h in haberler:
        yol = h.get("yol")
        if not yol:
            # Sayfasi olmayan haber adres capismaz; listede kalir.
            sira.append(h)
            continue
        onceki = gorulen.get(yol)
        if onceki is None:
            gorulen[yol] = h
            sira.append(h)
            continue
        if (h.get("tarih") or "") > (onceki.get("tarih") or ""):
            sira[sira.index(onceki)] = h
            gorulen[yol] = h
    dusen = len(haberler) - len(sira)
    if dusen:
        print(f"  {dusen} haber adres cakismasinda elendi"
              f" (en yeni surum kaldi)")
    return sira


def _sirali_indeks(haberler: list[dict], adres: str) -> int:
    """Haberin kendi olay grubundaki KRONOLOJIK sirasi (1 tabanli).

    Bulunamazsa 0 -- sablon 0'i basmiyor.
    """
    sirali = sorted(haberler, key=lambda h: h.get("tarih") or "")
    for i, h in enumerate(sirali, 1):
        if h.get("adres") == adres:
            return i
    return 0


def olay_slug(anahtar: str) -> str:
    """"US:faiz:2026-08" -> "abd-faiz-2026-08"

    Kimlik iki noktayla ayriliyor ve iki nokta adreste kullanilamiyor.
    Ulke kodu okunur ada cevriliyor: "/olay/us-faiz-2026-08/" teknik
    bir kimlik gibi duruyor, "/olay/abd-faiz-2026-08/" okunuyor.
    """
    try:
        u, tur, ay = anahtar.split(":")
    except ValueError:
        return slugla(anahtar)
    ad = _olay_grubu.ULKE_ADI.get(u, u) if _olay_grubu else u
    return slugla(f"{ad} {tur} {ay}")


#: Yuzde birimleri -- ondalik ANLAMLI ve isaret ONDE.
_ORAN_BIRIM = {"%", "puan", "bp"}

#: Sayim birimleri -- ondalik ANLAMSIZ. Parca eslesme BILEREK:
#: "kisi", "bin kisi", "bin adet" hepsi ayni turden. Tam liste
#: tutmak, veritabanina yeni bir birim yazisi girdiginde sessizce
#: eskiyen bir liste demekti.
_SAYIM_BIRIM = ("kişi", "adet")


def ozet_bicimi(metin: str) -> str:
    """Kelime ortasinda kesilmis ozeti CUMLE SINIRINA ceker.

    Metin duzgun bitiyorsa dokunulmuyor. Bitmiyorsa son tam cumleye
    kadar aliniyor; cumle sinirini bulamazsa ucnokta ekleniyor --
    boylece kesildigi BELLI oluyor, sessizce yarim kalmiyor.
    """
    m = (metin or "").strip()
    if not m or m.endswith((".", "!", "?", "…", ")", '"', "%")):
        return m
    for isaret in (". ", "! ", "? "):
        i = m.rfind(isaret)
        if i > len(m) * 0.4:
            return m[:i + 1].strip()
    return m.rstrip(" ,;:-") + "…"


def _birim_sadelestir(ad: str, birim: str | None) -> str:
    """Adda zaten gecen birimi dusurur.

    "USD/TRY" adi TL'yi soyluyor; "USD/TRY 47,97 TL" cift bilgi.
    "endeks" birimi de basilmiyor -- endeks degerinin birimi yoktur,
    "S&P 500 7 543,59 endeks" anlamsiz.
    """
    b = (birim or "").strip()
    if not b or b in ("endeks",):
        return ""
    ust = (ad or "").upper()
    # KUR CIFTI ADI BIRIMI ZATEN TASIYOR.
    #
    # Ilk yazimimda `b.upper() in ust` yeterli sandim ve TUTMADI:
    # birim "TL", ad "USD/TRY" -- "TL" dizgesi "TRY" icinde GECMIYOR.
    # Uc olay sayfasinda "47,97 TL" kalmaya devam etti.
    #
    # Para birimi kodu ile gunluk kullanimdaki kisaltma ayni sey degil;
    # esdegerlik ELLE yazilmali. Dizge benzerligi bunu cozmez.
    ESDEGER = {"TL": ("TRY", "TL"), "TRY": ("TRY", "TL"),
               "USD": ("USD", "$"), "$": ("USD", "$"),
               "EUR": ("EUR", "€"), "€": ("EUR", "€")}
    if "/" in ust:
        for kod in ESDEGER.get(b.upper(), (b.upper(),)):
            if kod in ust:
                return ""
    return b


def olcum_bicimi(deger, birim: str = "", basamak: int = 2) -> str:
    """Deger + birim, Turkce yazim kurallarina gore.

        %31,75        yuzde ONDE ve bitisik
        95,29 $       para birimi ARKADA, bosluklu
        206.000 kişi  sayim birimi ARKADA, bosluklu
        7.543,59      birimsiz

    Ondalik ayraci VIRGUL, binlik ayraci NOKTA (`bicim.binlikli`).
    """
    try:
        d = float(deger)
    except (TypeError, ValueError):
        return str(deger)
    b = (birim or "").strip()
    # Sayim biriminde ondalik sahte hassasiyet uretiyor -- tam sayilar
    # ondaliksiz.
    #
    # `abs(d) < 100` KOSULU SAYIM BIRIMLERINDE GECERSIZ.
    #
    # Kuralin kendi gerekcesi "sayinin BUYUKLUGUNE degil TURUNE
    # bakiyor" diyordu ama kod buyukluge bakiyordu. Sonuc: 100'un
    # altindaki TAM SAYILAR iki ondalikla basiliyordu ve bu, sayim
    # birimlerinde anlamsiz --
    #
    #     "29,00 bin kisi"   (olculdu, /makro/ takvimi)
    #
    # 29 bin kisi sayilir; virgulden sonraki iki sifir bir olcum
    # degil, bicimlendirme artigi. `abs(d) < 100` kosulu PARA ve
    # ENDEKS degerleri icin dogru kaliyor (95,00 $ beklenen yazim),
    # yalnizca sayim birimlerinde devre disi.
    #
    # OLCULDU: veritabanindaki 6.824 olcumun 17'sinin yazimi
    # degisiyor, hepsi `bin kisi`. Baska hicbir birim etkilenmiyor.
    sayim = any(k in b for k in _SAYIM_BIRIM)
    bas = basamak if (b in _ORAN_BIRIM or not float(d).is_integer()
                      or (abs(d) < 100 and not sayim)) else 0
    sayi = _binlikli(d, bas)
    if b == "%":
        return f"%{sayi}"
    if b in ("", "endeks", None):
        return sayi
    return f"{sayi} {b}"


def gun_etiketi(tarih: str) -> str:
    """ISO tarihi Turkce gune cevirir. Cozulemezse OLDUGU GIBI doner."""
    try:
        d = datetime.fromisoformat(tarih[:10]).date()
    except (ValueError, TypeError):
        return tarih or ""
    return f"{d.day} {AYLAR[d.month - 1]} {d.year}"


#: Olay turu -> once gosterilecek seriler.
#:
#: Olculdu: "ABD faiz karari" sayfasi ozel sektor istihdami ve ortalama
#: saatlik kazancla aciliyordu. Ulke suzgeci dogruydu ama TUR yoktu;
#: sonuc, dogru ulkenin ALAKASIZ gostergesi.
ONCELIKLI_SERI = {
    "faiz": ("DFF", "DGS2", "DGS10", "T10Y2Y", "TCMB_POLITIKA",
             "TP.APIFON4"),
    "enflasyon": ("CPIAUCNS", "CPILFENS", "PCEPILFE", "PPIFIS",
                  "TP.TUKFIY2025.GENEL", "TP.FE25.OKTG04",
                  "TP.TUFE1YI.T1"),
    "istihdam": ("UNRATE", "PAYEMS", "ICSA", "CES0500000003",
                 "TP.YISGUCU2.G8"),
    "kur": ("DTWEXBGS", "ECB_EURUSD", "TP.DK.USD.S.YTL",
            "TP.DK.EUR.S.YTL"),
    # VIXCLS CIKARILDI -- Cboe lisansi bizde degil.
    "jeopolitik": ("DCOILBRENTEU", "DCOILWTICO"),
}


#: Yuzde birimleri. Bunlarda ondalik ANLAMLI (%3,63 ile %3,6 farkli
#: seylerdir); sayim birimlerinde degil.
_ORAN_BIRIMLERI = {"%", "puan", "bp"}


def _olcum_bicimi(d: float, birim: str = "") -> str:
    """Turkce sayi; basamak sayisi BIRIMDEN turuyor.

    Ilk surumde basamagi buyuklukten cikardim (`abs(d) >= 100`) ve iki
    hata birden uretti:

        -23,00 bin kişi    (sayim, ondalik anlamsiz)
        206.000 kişi       (dogru, ama yalnizca tesadufen)

    Dogru olcut buyukluk degil BIRIM: oran birimlerinde ondalik bir
    olcum, sayim birimlerinde bicimlendirme artigi.
    """
    try:
        b = 2 if (birim or "").strip() in _ORAN_BIRIMLERI else 0
        if b == 0 and not float(d).is_integer():
            b = 2                     # kesirli sayim: veriyi kirpma
        return _binlikli(d, b)
    except (TypeError, ValueError):
        return str(d)


def olay_gostergeleri(anahtar: str) -> list[dict]:
    """Olayin ULKESINE ait gostergeler.

    Bag `baglam.SERI_ULKE` uzerinden: ABD faiz olayina ABD serileri,
    Turkiye enflasyon olayina TUIK serileri. Ulkesi ESLESMEYEN seri
    basilmiyor -- bu sayfanin varlik sebebi zaten dogru baglam ve
    yanlis ulkenin gostergesi tam da duzeltmeye calistigimiz hata.

    Seri bulunamazsa BOS liste; sablon bolumu hic basmiyor.

    Depoya `_beyin.baglan()` uzerinden gidiliyor. Ilk yazimimda kendi
    yol sabitimi (`DEPO_YOLU`) uydurmustum ve o isim depoda YOK -- bu
    dosyada depo erisimi tek bir yerden geciyor ve oyle kalmali.
    """
    if _baglam is None or _beyin is None:
        return []
    try:
        u, tur, _ay = anahtar.split(":")
    except (AttributeError, ValueError):
        return []
    cikti: list[dict] = []
    try:
        with _beyin.baglan() as b:
            satirlar = b.execute(
                """SELECT g.kod, g.ad, g.birim, g.tarih, g.deger
                     FROM gosterge g
                     JOIN (SELECT kod, MAX(tarih) t FROM gosterge
                            GROUP BY kod) s
                       ON s.kod = g.kod AND s.t = g.tarih""").fetchall()
            # TURE GORE SIRALA. Ilk surumde ulke suzgeci vardi ama tur
            # yoktu: "ABD faiz karari" sayfasi ozel sektor istihdami ve
            # saatlik kazancla aciliyordu. Olayin konusu faizse once
            # faiz serileri gelmeli.
            oncelik = ONCELIKLI_SERI.get(tur, ())
            satirlar.sort(key=lambda r: (
                oncelik.index(r[0]) if r[0] in oncelik else len(oncelik)))
            gorulen_ad: set[str] = set()
            for kod, ad, birim, tarih, deger in satirlar:
                if _baglam.seri_ulkesi(kod) != u:
                    continue
                # AYNI ADI IKI KEZ BASMA. CPIAUCNS ve CPIAUCSL'nin ikisi
                # de "ABD TUFE" adiyla duruyor (mevsimsellikte farklilar)
                # ve sayfada yan yana %3,36 ile %3,30 gorunuyordu --
                # okur hangisinin dogru oldugunu soramaz.
                if ad in gorulen_ad:
                    continue
                gorulen_ad.add(ad)
                f = ""
                if _tazelik is not None:
                    d = _tazelik.seri_durumu(b, kod)
                    f = d["frekans"] if d else ""
                cikti.append({
                    "ad": ad,
                    # BASAMAK OLCUMDEN TURUYOR. Sabit iki basamak
                    # "44000,00 kişi" uretiyordu -- kisi sayisinda
                    # ondalik bir olcum degil, bicimlendirme artigi.
                    "deger": _olcum_bicimi(deger, birim),
                    # BIRIM ADDA ZATEN VARSA TEKRARLANMIYOR.
                    #
                    # Olculdu: olay sayfasinda "USD/TRY 47,97 TL"
                    # yaziyordu; haber panelinde ayni deger "47,97".
                    # Ayni sayi sitede iki bicimde gorunuyordu.
                    #
                    # "USD/TRY" adi zaten TL'yi soyluyor -- birimi
                    # eklemek cift bilgi. Kur ciftlerinde ad birimi
                    # tasidigi icin birim dusuruluyor.
                    "birim": _birim_sadelestir(ad, birim),
                    "donem": (_tazelik.donem_etiketi(tarih, f)
                              if (_tazelik and f) else (tarih or "")[:10]),
                })
    except Exception:       # depo kilitli/eksik olabilir; sayfa yine kurulur
        return []
    return cikti[:6]

def _dunya_izleme(h: dict) -> list[dict]:
    """Yabanci konulu haberde takip listesi -- gerekcesiyle.

    Yurt ici haberde BOS doner: orada `IZLENECEKLER` zaten yerli
    kalemleri veriyor ve ikisini birden basmak tekrar olurdu.
    """
    if _dosya is None or _baglam is None:
        return []
    u = _baglam.haber_ulkesi(
        h.get("baslik_kaynak") or h.get("baslik", ""),
        h.get("kurum", ""), h.get("bolge", ""))
    if not u or u == "TR":
        return []
    return [{"ad": ad, "neden": neden}
            for ad, neden in _dosya.DUNYA_IZLENECEKLER.get(
                h.get("konu", ""), ())]


def _yerel_kanal(h: dict, varliklar) -> list[dict] | None:
    """Yabanci haberin Turkiye'ye AKTARIM KANALI. Yoksa None.

    NEDEN VAR
    Yabanci konulu sayfalardan Turkiye verisini cikardim (bkz.
    `baglam`) cunku Fed tutanaklari sayfasinda Turkiye TUFE'si yaziyor
    ve okur onu haberin verisi saniyordu. Duzeltme dogruydu ama
    EKSIKTI: Turk okurun bir Fed haberindeki asil sorusu zaten "bu bizi
    nasil etkiler". Veriyi yasaklamak o soruyu cevapsiz birakti.

    Dogru cozum veriyi kaldirmak degil, ADI KONMUS bir yere koymak.

    TAHMIN DEGIL: gosterilen sey kanal -- hangi degisken hangisini
    hangi mekanizmayla etkiliyor. Her kenarin gerekcesi `bag`
    tablosunda yazili; gerekcesi olmayan kenar gosterilmiyor.

    YALNIZCA YABANCI HABERDE: yurt ici haberde Turkiye verisi zaten
    sayfanin kendisinde ve bir "kanal" anlatmak gereksiz tekrar olur.
    """
    if _yerel_etki is None or _beyin is None or not varliklar:
        return None
    if _baglam is None:
        return None
    u = _baglam.haber_ulkesi(
        h.get("baslik_kaynak") or h.get("baslik", ""),
        h.get("kurum", ""), h.get("bolge", ""))
    if not u or u == "TR":
        return None
    kodlar = [v["kod"] for v in varliklar if v.get("kod")]
    if not kodlar:
        return None
    try:
        with _beyin.baglan() as b:
            yol = _yerel_etki.kanal(b, kodlar)
    except Exception:
        return None
    if not yol:
        return None
    return [{
        "kaynak_ad": _yerel_etki.ad(a["kaynak"]),
        "hedef_ad": _yerel_etki.ad(a["hedef"]),
        "aciklama": a["aciklama"],
    } for a in yol]


def _piyasa_kanali(h: dict, varliklar) -> dict | None:
    """Haberin KENDI PIYASASINDAKI aktarim kanali.

    NEDEN EKLENDI
    -------------
    Kanal yalnizca Turkiye'ye cikiyordu. Bir Alman enflasyon haberinin
    gidecegi tek yer USDTRY ya da BIST100'du; okurun ilk sorusu --
    "bu Avrupa'da neyi etkiler" -- hic cevaplanmiyordu.

    Yerel bakis yanlis degil, Turk okur icin gerekli. Ama TEK bakis
    olmasi, kuresel bir olayi dar bir mercekten anlatmak demekti:
    Almanya haberinde DAX yok, Japonya haberinde Nikkei yok.

    Sira artik ONCE kendi piyasasi, SONRA buraya aktarim. Ikisi AYRI
    blok: birbirine karistirilirsa "Almanya enflasyonu USD/TRY'yi
    belirler" gibi okunur, oysa ikisi ayri iki cumle.

    Doner: {"bolge": "Euro Bölgesi", "zincir": [...]} ya da None.
    """
    if _yerel_etki is None or _beyin is None or not varliklar:
        return None
    if _baglam is None:
        return None
    u = _baglam.haber_ulkesi(
        h.get("baslik_kaynak") or h.get("baslik", ""),
        h.get("kurum", ""), h.get("bolge", ""))
    # TURKIYE HARIC: yurt ici haberde "kendi piyasasi" zaten sayfanin
    # kendisi ve ayri bir blok tekrar olurdu.
    if not u or u == "TR":
        return None
    hedefler = _yerel_etki.uclar(u)
    if not hedefler:
        return None
    kodlar = [v["kod"] for v in varliklar if v.get("kod")]
    if not kodlar:
        return None
    try:
        with _beyin.baglan() as b:
            yol = _yerel_etki.kanal(b, kodlar, hedefler, kendi_piyasasi=True)
    except Exception:
        return None
    if not yol:
        return None
    return {
        "bolge": BOLGE_ADI.get(u, u),
        "zincir": [{
            "kaynak_ad": _yerel_etki.ad(a["kaynak"]),
            "hedef_ad": _yerel_etki.ad(a["hedef"]),
            "aciklama": a["aciklama"],
        } for a in yol],
    }


#: Ulke kodu -> baslikta gorunen ad.
#: Kod okura bir sey soylemiyor; "EA" degil "Euro Bölgesi" yaziyor.
BOLGE_ADI = {
    "EA": "Euro Bölgesi", "DE": "Almanya", "US": "ABD", "JP": "Japonya",
    "GB": "Birleşik Krallık", "CN": "Çin",
}


def varlik_indeksle(haberler: list[dict]) -> dict[str, dict]:
    """Varliklari cikarir, depoya yazar, ilgili haberleri geri okur.

    Depo yoksa ya da yazilamiyorsa BOS harita doner: varlik indeksi
    sayfanin sussu, gerekcesi degil. Site depoya erisemedigi icin
    kurulamamali degil.
    """
    if _varlik is None or _beyin is None:
        return {}
    harita: dict[str, dict] = {}
    try:
        with _beyin.baglan() as b:
            # YAYIMLANDI BAYRAGI ONCE SIFIRLANIYOR.
            #
            # Bayrak yalnizca 1'e cekiliyordu, hic 0'a donmuyordu. Sonuc:
            # yeniden siniflandirmada "yorumlanmaz" cikan bir haberin
            # sayfasi uretilmiyor (dogru davranis) ama varlik sayfalari
            # ve "ayni dosyadaki gelismeler" bolumu depodaki eski
            # `yayin_yolu` degerine baglanmaya devam ediyordu.
            #
            # Olculdu: uc kirik baglanti. Ikisi varlik sayfasindan
            # ("Fed yetkililerinden sahin aciklamalar"), biri haber
            # sayfasindan. Sayi kucuk gorunuyor ama kalici: siniflandirici
            # her duzeldiginde bir yenisi ekleniyor ve hicbiri
            # kendiliginden kapanmiyor.
            #
            # Sifirlama ayni islemin icinde: `baglan()` baglam yoneticisi
            # hata durumunda geri aliyor, yani yarim kalmis bir
            # calistirma butun haberleri yayimdan kaldirmiyor.
            b.execute("UPDATE haber SET yayimlandi=0 WHERE yayimlandi=1")
            for h in haberler:
                if not h.get("yorumlanir"):
                    continue
                # `kurum` BAGLAM olarak geciyor: "Sektorel Enflasyon
                # Beklentileri" basliginda tek Turkiye isareti yok ama
                # TCMB duyurusu. Kurum verilmezse TUFE'ye baglanmiyordu.
                vs = _varlik.bul(b, h.get("baslik", ""), h.get("ozet", ""),
                                 kurum=h.get("kurum_tam") or h.get("kurum", ""))
                _varlik.yaz(b, h["adres"], vs)
                # Gercek adres depoya geri yaziliyor -- varlik
                # sayfalarindaki baglantilar buradan besleniyor.
                b.execute("UPDATE haber SET yayin_yolu=?, yayimlandi=1"
                          " WHERE adres=?", (h["yol"], h["adres"]))
                harita[h["adres"]] = {
                    # Sablon adres uretmesin: kod -> adres kurali tek
                    # yerde (varlik_yolu) yasamali, yoksa uc sablonda uc
                    # ayri kural olur ve biri sessizce kayar.
                    "varliklar": [{"kod": v.kimlik, "ad": v.ad, "tur": v.tur,
                                   "yol": varlik_yolu(v.kimlik)} for v in vs],
                    "ilgili": [],
                }
            # Ikinci gecis: artik BU partinin varliklari da yazili, yani
            # ayni gun cikan iki ilgili haber birbirini gorebilir.
            for adres in harita:
                harita[adres]["ilgili"] = _varlik.ilgili_haberler(b, adres)
                # ARSIV ETIKETI DEPODAKI BAGDAN -- VARLIK SAYFASIYLA AYNI.
                #
                # `haber_varlik` tablosunu IKI yazici dolduruyor: hat
                # (`uret_varlik`, baslik_tr + kaynak baslik) ve bu islev
                # (yayimlanan baslik + ozet). Varlik sayfasi haberi
                # TABLODAN listeliyor; etiket ise yalnizca buradaki
                # `bul` sonucundan kuruluyordu. Olculdu (2026-12-31):
                # "Brent ve WTI, ..." haberi yayimda baska baslikla
                # cikti, `bul` WTI'yi bulmadi -- /varlik/wti/ haberi
                # gosterdi, haber WTI'yi gostermedi. `test_yetim_sayfa`
                # dustu ve DAGITIM 42 SAAT durdu (91 kirmizi kosu).
                #
                # Yalnizca ETIKET degisiyor: `varliklar` (fotograf,
                # senaryo esigi, etki alanlari) kendi olcutunu koruyor.
                _sira = [v["kod"] for v in harita[adres]["varliklar"]]
                _ek = b.execute(
                    "SELECT v.kod, v.ad, v.tur FROM haber_varlik hv"
                    " JOIN varlik v ON v.kod = hv.varlik_kimlik"
                    " WHERE hv.adres = ? ORDER BY v.onem DESC, v.ad",
                    (adres,)).fetchall()
                harita[adres]["etiket"] = (
                    list(harita[adres]["varliklar"])
                    + [{"kod": k, "ad": ad, "tur": tur,
                        "yol": varlik_yolu(k)}
                       for k, ad, tur in _ek if k not in _sira])
    except Exception as e:                       # depo kilitli / bozuk
        print(f"  varlik indeksi atlandi: {e}")
        return {}
    return harita


def onem_puanla(haberler: list[dict], varlik_haritasi: dict) -> None:
    """Her habere `onem`, `katman`, `katman_adi` yazar. Yerinde degistirir.

    `onem` alani SABLONA GIDIYOR ama HICBIR SABLONDA BASILMIYOR --
    siralama ve `--onem` dokumu icin duruyor. Ekranda gorunen tek sey
    katman adi; bir sayi degil bir yargi (bkz. onem.py bas yorumu).

    Modul yoksa herkes "normal": eksik bir siralamayla site kurulur,
    puanlama olmadigi icin kurulmamasi sacma olurdu.
    """
    for h in haberler:
        if _onem is None:
            h["onem"], h["katman"] = 0, "normal"
            h["katman_adi"] = "Normal"
            continue
        adres = h.get("adres", "")
        v = varlik_haritasi.get(adres, {}).get("varliklar") or []
        o = _onem.puanla(
            h.get("baslik", ""),
            h.get("baslik_kaynak", ""),
            konu=h.get("konu", ""),
            # KISA KOD geciyor, `kurum_tam` DEGIL. Kaynak tablolari
            # ("TCMB", "Fed") kisa kodla anahtarli; tam ad gecildiginde
            # "Türkiye Cumhuriyet Merkez Bankası" hicbir tabloya
            # dusmuyor ve TCMB duyurulari birincil kaynak sayilmiyordu.
            # Varlik indeksi TERSINI istiyor (tam ad) -- ikisi ayri
            # ihtiyac, ayni alan degil.
            kurum=h.get("kurum", ""),
            varlik_sayisi=len(v),
            # Veri hattinin iddia sahibi FRED/EVDS -- birincil kaynak.
            # `kurum` alani ise hattimizin sekli
            # ("FinancialJuice") ve puanda yaniltirdi.
            veri_mi=adres.startswith(_VERI_ONEK),
        )
        h["onem"] = o.puan
        # Bilesenler `--onem` dokumu icin saklaniyor. Dokum bunlari
        # yeniden hesapliyordu ve varlik sayisini gecemedigi icin
        # kapsam HER ZAMAN 0 gorunuyordu; yani denetim araci, denetledigi
        # motorun puanini gostermiyordu.
        h["onem_bilesen"] = list(o.bilesenler)
        h["onem_taban"] = o.taban_uygulandi
        h["katman"] = o.katman
        h["katman_adi"] = o.ad
        h["olay_turu"] = o.olay_turu


#: Takvimde kac gun ileri bakiliyor.
#:
#: Daha uzun pencere ana sayfayi bir takvim uygulamasina cevirir; daha
#: kisa olan "bu hafta ne var" sorusunu cevaplayamaz.
#: 10 -> 21. OLCULDU: on gunluk pencerede ONEM ESIGINI GECEN HIC
#: yayin yoktu (dokuz yayinin altisi gelecekte, hepsi onem=1) ve
#: bolum yalnizca gecmis tek kalemi gosteriyordu -- yani "Yaklasan
#: veriler" basligi altinda YAKLASAN bir sey yoktu.
#:
#: Sebep takvimin kendisi degil, ABD veri takvimindeki RITIM: buyuk
#: yayinlar (TUFE, tarim disi istihdam, Fed) ayda bir ve ay basinda
#: yogunlasiyor. On gunluk pencere ayin ortasinda bos kaliyor.
#:
#: Uc hafta, en az bir buyuk yayini her zaman iceriyor. Listeyi
#: sisirmiyor cunku `TAKVIM_EN_COK` zaten sekizle siniriyor.
TAKVIM_GUN = 21
TAKVIM_EN_COK = 8

#: Takvimde yalnizca bu onem ve ustu gorunuyor. Dusuk onemli BLS
#: yayinlari ("ilce istihdami") listeyi doldurup asil olani gizlerdi.
TAKVIM_ONEM_ESIGI = 2


def _seri_son(b, kod: str) -> tuple[float | None, str, str]:
    """Bir serinin son gozlemi: (deger, birim, tarih)."""
    try:
        r = b.execute("SELECT deger, birim, tarih FROM gosterge WHERE kod=?"
                      " ORDER BY tarih DESC LIMIT 1", (kod,)).fetchone()
    except Exception:
        return None, "", ""
    return (r[0], r[1] or "", r[2]) if r else (None, "", "")


def _tepkiler(b, tur: str) -> list[tuple[str, float]]:
    """Bir olay TURUNDE olculmus fiyat tepkileri.

    Uydurulmuyor: `tepki` tablosu haber sonrasi gercek fiyat
    hareketlerini kaydediyor. Gozlem azsa `beklenti._tepki_ozeti`
    zaten hicbir sey yazmiyor.
    """
    if not tur:
        return []
    try:
        r = b.execute(
            "SELECT t.varlik, t.degisim FROM tepki t"
            " JOIN olay o ON o.id = t.olay_id"
            " WHERE o.tur = ? AND t.pencere_sn = 3600", (tur,)).fetchall()
        # LISANSSIZ VARLIK DEGERI YAYIMLANMIYOR.
        # Tek kaynak `beyin.lisanssiz_varliklar`; burada liste yeniden
        # yazilmiyor ki ikisi ayrisamasin.
        import beyin as _beyin                        # noqa: PLC0415
        _yasak = _beyin.lisanssiz_varliklar(b)
        r = [x for x in r if x[0] not in _yasak]
    except Exception:
        return []
    # NULL degisim ATLANIYOR. Olcum tamamlanmamis bir tepki kaydi var
    # (fiyat cekilememis) ve `None` butun bolumu dusuruyordu.
    #
    # DEGER ZATEN YUZDE -- IKINCI KEZ 100 ILE CARPILMIYOR.
    #
    # OLCULDU (2026-12-16): takvim "Geçmiş benzer açıklamalarda BTC
    # ortalama %33,52 hareket etti" yaziyordu. Uretici
    # (`emtia.degisim`) `(son - baz) / baz * 100` donduruyor; depoda
    # BTC'nin 1 saatlik ortalama mutlak tepkisi 0,335, en buyugu 2,29
    # -- yani yuzde. Burada `* 100` daha vardi ve sayi 100 kat
    # buyuyordu: gercekte %0,34. `site/test_takvim_tepki.py` ureticinin
    # birimiyle tuketicinin birimini AYNI ornek uzerinde karsilastiriyor.
    return [(x[0], float(x[1])) for x in r if x[1] is not None]


#: Seri kodu -> (konu, olay turu). Beklenti kutusunun hangi mekanizmayi
#: ve hangi gecmis tepkileri kullanacagini belirliyor.
TAKVIM_KONUSU = {
    "PAYEMS": ("İstihdam ve ücret", "istihdam"),
    "UNRATE": ("İstihdam ve ücret", "istihdam"),
    "CES0500000003": ("İstihdam ve ücret", "istihdam"),
    "CPIAUCNS": ("Enflasyon", "enflasyon"),
    "CPILFENS": ("Enflasyon", "enflasyon"),
    "PPIFIS": ("Enflasyon", "enflasyon"),
    "FED_FAIZ": ("Para politikası", "faiz"),
    "TP.TUKFIY2025.GENEL": ("Enflasyon", "enflasyon"),
    "TP.TUFE1YI.T1": ("Enflasyon", "enflasyon"),
    "TP.FE25.OKTG04": ("Enflasyon", "enflasyon"),
    "TP.YISGUCU2.G8": ("İstihdam ve ücret", "istihdam"),
    "TP.HARICCARIACIK.K1": ("Dış ticaret", ""),
    "TP.ENFBEK.PKA12ENF": ("Enflasyon", "enflasyon"),
    # TAKVIMIN ESLEDIGI HER SERI BURADA OLMALI.
    #
    # Olculdu (2026-12-18): asagidaki alti seri `yayin_takvimi`
    # eslemesinde vardi, burada yoktu. Konu bos -> mekanizma yok ->
    # dal yok -> `Beklenti.dolu` False -> kutu HIC kurulmuyor. ICSA
    # icin ForexFactory konsensusu (195K) depodaydi; takvim ne esigi
    # ne surprizi gosterdi, yalnizca ciplak "181 000 kişi". ICSA
    # `beklenti.TERS_SERILER`de bile vardi -- dugum eklenmis, bag
    # kurulmamisti. `site/test_takvim_konusu.py` eslemeyi tutuyor.
    "ICSA": ("İstihdam ve ücret", "istihdam"),
    "ADPMNUSNERSA": ("İstihdam ve ücret", "istihdam"),
    "PCEPILFE": ("Enflasyon", "enflasyon"),
    # Perakende satis ve GSYH ayni kanal: TALEP. "Büyüme" mekanizmasi
    # tam olarak bunu anlatiyor ("Talep beklenenden güçlü demektir").
    "GDPC1": ("Büyüme", ""),
    "RSAFS": ("Büyüme", ""),
    "TP.APIFON4": ("Para politikası", "faiz"),
}


def beklenti_yaz(b, yayinlar) -> int:
    """Kaynaktan gelen konsensusu depoya yazar.

    NEDEN DEPOYA: kaynak hiz sinirli ve otomasyon yarim saatte bir
    calisiyor. Onbellek dosyasi .gitignore'da, yani CI her calistirmada
    sifirdan cekiyor; kaynak o an vermezse site beklentisiz kuruluyor
    ve bir onceki iyi surumu SESSIZCE eziyor -- islem bile olusmadigi
    icin iz kalmiyor.
    """
    n = 0
    for y in yayinlar:
        if not (y.kod and y.beklenti):
            continue
        try:
            n += b.execute(
                "INSERT INTO yayin_beklenti"
                " (kod, an, beklenti, onceki, kaynak, kayit_ani, kiyas)"
                " VALUES (?,?,?,?,?,?,?)"
                " ON CONFLICT(kod, an) DO UPDATE SET"
                "   beklenti=excluded.beklenti, onceki=excluded.onceki,"
                "   kayit_ani=excluded.kayit_ani, kiyas=excluded.kiyas",
                (y.kod, y.an.isoformat(), y.beklenti, y.onceki, y.kaynak,
                 datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 1 if getattr(y, "kiyas", False) else 0),
            ).rowcount
        except Exception:
            continue
    return n


_AY_ADI = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz",
           "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")


def _gerceklesen_metni(kutu: dict) -> dict:
    """Gerceklesen degere OKUNUR metin ekler -- sitenin `olcum` suzgeciyle.

    OLCULDU (2026-12-16, uygulama gercek tarayicida): takvim
    "5.744303361711701 %" ve "2026-11-01" basiyordu. Besleme ham sayiyi
    tasiyor, uygulama oldugu gibi basiyordu. Site ayni degeri
    `olcum_bicimi` ile yaziyor; `metin` AYNI islevden geliyor, yani site
    ile uygulama ayni sayiyi ayni bicimde gosteriyor (ikinci
    bicimlendirici yok -- `takvim_gerceklesen` basindaki gerekce).

    Donem: ayin ilk gunu -> "Kasım 2026" (aylik seri); baska gun ->
    "5 Aralık 2026" (haftalik seri, hafta sonu tarihi).
    """
    g = kutu.get("gerceklesen")
    if not isinstance(g, dict) or g.get("deger") is None:
        return kutu
    g["metin"] = olcum_bicimi(g["deger"], g.get("birim") or "")
    try:
        y, a, gun = (int(x) for x in str(g.get("donem", ""))[:10].split("-"))
        g["donem_metin"] = (f"{_AY_ADI[a - 1]} {y}" if gun == 1
                            else f"{gun} {_AY_ADI[a - 1]} {y}")
    except (ValueError, IndexError):
        g["donem_metin"] = ""
    return kutu


def beklenti_oku(b, kod: str, an) -> tuple[str, str, str, bool]:
    """Depodaki konsensus: (beklenti, onceki, kaynak, kiyas). Yoksa bos.

    GUN esleSmesi kullaniliyor, tam an degil: kaynak saati bir dakika
    kaydirdiginda kayit bulunamaz olurdu.

    `kiyas` NULL (eski kayit) ise False: olcusu BILINMEYEN konsensusun
    yanina depodaki deger "gerceklesen" diye konmaz -- bkz.
    `yayin_takvimi.Yayin.kiyas`.
    """
    try:
        r = b.execute(
            "SELECT beklenti, onceki, kaynak, kiyas FROM yayin_beklenti"
            " WHERE kod=? AND substr(an,1,10)=? LIMIT 1",
            (kod, an.date().isoformat())).fetchone()
    except Exception:
        return "", "", "", False
    return ((r[0] or "", r[1] or "", r[2] or "", r[3] == 1) if r
            else ("", "", "", False))


#: Saati gecmis ama sonucu gelmemis kalem en cok bu kadar saat kalir.
#:
#: OLCULDU (2026-12-20): ana sayfada 18 Aralik'taki "Piyasa Katilimcilari
#: Anketi" iki gun sonra hala "saati gecti" diye duruyordu. Sonucu
#: gelmeyen gecmis kalem okura bilgi vermiyor, yalnizca yer kapliyor.
#: Aciklanmis kalem (`aciklandi`) GERI_GUN boyunca kalmaya devam ediyor.
TAKVIM_SONUCSUZ_SAAT = 24


def takvim_tazele(kutular: list[dict], simdi: datetime | None = None
                  ) -> list[dict]:
    """Sonucsuz bayat kalemleri atar, kalanlari `TAKVIM_EN_COK`a keser.

    Kesme ELEMEDEN SONRA: once kesilseydi atilan kalemlerin yeri bos
    kalirdi ve bolum gereksiz kisalirdi.
    """
    simdi = simdi or datetime.now(timezone.utc)
    sinir = simdi - timedelta(hours=TAKVIM_SONUCSUZ_SAAT)
    kalan = []
    for k in kutular:
        try:
            an = datetime.fromisoformat(k["an"])
        except (KeyError, TypeError, ValueError):
            kalan.append(k)
            continue
        if an < sinir and not k.get("aciklandi"):
            continue
        kalan.append(k)
    return kalan[:TAKVIM_EN_COK]


def takvim_kutulari() -> list[dict]:
    """Ana sayfadaki "Yaklaşan veriler" bolumu.

    Her kalem: ne zaman, hangi ulke, son deger ne, esik nerede ve iki
    dalda hangi MEKANIZMA calisir. Fiyat yonu IDDIA EDILMIYOR (bkz.
    beklenti.py bas yorumu).
    """
    if _yt is None:
        return []
    try:
        yayinlar = _yt.cek(TAKVIM_GUN)
    except Exception as e:
        print(f"  yayin takvimi cekilemedi: {e}")
        return []
    if _yt.OKUNAMAYAN:
        for k, h in _yt.OKUNAMAYAN:
            print(f"  takvim kaynagi okunamadi: {k} -- {h}")

    # ESIK ESNEK: bolum BOS KALMAMALI.
    #
    # Yuksek esik dogru olan -- dusuk onemli BLS yayinlari ("ilce
    # istihdami") listeyi doldurup asil olani gizler. Ama esigi gecen
    # HIC yayin olmadigi haftalar var ve o zaman bolum bos kaliyor.
    #
    # Bos bir "Yaklasan veriler" bolumu, veri akisi olmadigini
    # dusundurur; oysa akis var, o hafta buyuk yayin yok. Ikisi ayri
    # sey ve okur bunu ayirt edemez.
    #
    # Esigi gecen varsa YALNIZCA onlar; yoksa en onemli birkac tanesi
    # gosteriliyor. Boylece bolum her zaman dolu ve her zaman
    # "elimizdeki en onemli" olani gosteriyor.
    secilen = [y for y in yayinlar if y.onem >= TAKVIM_ONEM_ESIGI]
    if not secilen:
        secilen = sorted(yayinlar, key=lambda y: (-y.onem, y.an))[:4]
    yayinlar = secilen
    cikti: list[dict] = []

    def kutula(y, b) -> dict:
        # Kaynak bu calistirmada beklenti vermediyse DEPODAN okunuyor.
        # Bayat bir konsensus, konsensus olmamasindan iyidir ve rakamlar
        # gun icinde nadiren degisiyor.
        if b is not None and y.kod and not y.beklenti:
            bk, on, kyn, kys = beklenti_oku(b, y.kod, y.an)
            if bk:
                y = _yt.replace_yayin(y, beklenti=bk, onceki=on, kaynak=kyn,
                                      kiyas=kys)
        kutu = {
            "ad": y.ad, "ulke": y.ulke, "onem": y.onem, "kesin": y.kesin,
            "an": y.an.isoformat(), "yerel": y.yerel,
            "gun": y.yerel.strftime("%d.%m"),
            "saat": y.yerel.strftime("%H:%M"),
            "beklenti": None,
            # Konsensus kaynagi ekranda YAZILIYOR: okur sayinin
            # nereden geldigini bilmeli.
            "kaynak": y.kaynak,
            # Seri kodu: haber brifingi bu alanla eslesiyor.
            "seri": y.kod,
            # Konsensus depodaki seriyle ayni olcude mi. False ise
            # `kutuya_ekle` "gerceklesen" BASMIYOR (aylik konsensusun
            # yanina yillik deger -- olculdu 2026-12-16).
            "kiyas": getattr(y, "kiyas", True),
            # Yayin saati INSA aninda gecmis mi. Sonuc gelmemisse kutu
            # "saati gecti" diyor; yoksa gecmis kalem yaklasan gibi
            # duruyordu (olculdu, 2026-12-18: ECB karari ertesi gun).
            "gecti": y.an <= datetime.now(timezone.utc),
        }
        if b is None or not y.kod or _beklenti is None:
            return _gerceklesen_metni(takvim_gerceklesen.kutuya_ekle(kutu, b))
        # HATA YUTULMUYOR. Ilk yazimda bu blok sessizce bosa dusuyordu
        # ve butun beklenti kutulari yoktu; sebebi ancak elle deneyince
        # goruldu. Tek kalem coktugunde takvimin tamami dusmesin diye
        # yakalaniyor, ama SESSIZ degil.
        try:
            konu, olay_turu = TAKVIM_KONUSU.get(y.kod, ("", ""))
            deger, birim, tarih = _seri_son(b, y.kod)
            # BICIMLENDIRME TAKVIM MODULUNDEN.
            #
            # `beklenti.bicimle` ikinci bir bicimlendiriciydi ve ayni
            # sayi iki yerde iki turlu goruniyordu: haber sayfasinda
            # "44 bin kişi", takvim kutusunda "44.000,00 kişi". Tek
            # bicimlendirici, tek gorunum.
            son_metin = ""
            if deger is not None and _takvim is not None:
                son_metin = _takvim.bicim(deger, birim)
            esik = esik_birim = None
            bs = _beklenti.BEKLENTI_SERISI.get(y.kod)
            if bs:
                esik, esik_birim, _ = _seri_son(b, bs)
            # KONSENSUS VARSA ESIK ODUR.
            #
            # Takvim kaynagi beklenti veriyorsa hem esik hem "son
            # aciklanan" ONDAN aliniyor -- ikisi ayni kaynaktan geldigi
            # icin birimleri kesinlikle uyumlu. Kendi depomuzun degeriyle
            # kaynagin beklentisini ayni cumlede kullanmak iki farkli
            # bicimi ("85K" ve "57,00 bin kişi") karistirmak olurdu.
            k = _beklenti.kur(y.kod, y.ad, konu, deger, birim, tarih,
                              esik_deger=esik, esik_birim=esik_birim or "",
                              tepkiler=_tepkiler(b, olay_turu),
                              esik_metin=y.beklenti,
                              kaynak_onceki=y.onceki,
                              son_metin=son_metin)
            if k.dolu:
                kutu["beklenti"] = k
        except Exception as e:
            print(f"  takvim: {y.kod} beklenti kutusu kurulamadi: {e}")
        # ACIKLANDI MI, NE CIKTI. Beklenti kutusu kurulduktan SONRA
        # cagriliyor: surpriz esigi oradan okunuyor.
        return _gerceklesen_metni(takvim_gerceklesen.kutuya_ekle(kutu, b))

    # `baglan()` BIR BAGLAM YONETICISI, baglantinin kendisi degil.
    #
    # Once `b = _beyin.baglan()` yaziliyordu ve `b` bir sarmalayici
    # nesneydi; `b.execute(...)` AttributeError veriyor, `_seri_son`
    # onu yakalayip None donuyor ve BUTUN beklenti kutulari sessizce
    # bos kaliyordu. Hicbir hata mesaji yoktu -- sayfa yalnizca eksik
    # basiliyordu.
    if _beyin is None:
        cikti = takvim_tazele([kutula(y, None) for y in yayinlar])
    else:
        try:
            with _beyin.baglan() as b:
                yazilan = beklenti_yaz(b, yayinlar)
                if yazilan:
                    print(f"takvim: {yazilan} beklenti depoya yazildi")
                cikti = takvim_tazele([kutula(y, b) for y in yayinlar])
        except Exception as e:
            print(f"  takvim: depo acilamadi ({e}); beklenti kutulari yok")
            cikti = takvim_tazele([kutula(y, None) for y in yayinlar])

    dolu = sum(1 for k in cikti if k["beklenti"])
    print(f"takvim: {len(cikti)} yaklasan veri, {dolu} beklenti kutusu")
    return cikti


#: Canli akista kac kalem. Akis SAYFAYI DOLDURMAK icin degil, hareketi
#: gostermek icin var; sonsuz liste ana sayfayi yeniden haber listesine
#: cevirirdi. Devami /gundem/'de.
#:
#: 20 -> 40: besleme penceresi 40'tan 120'ye cikinca 20 kalem gunun
#: yalnizca son bir saatini gosteriyordu. Liste kendi icinde kayiyor
#: (sutun yapiskan ve `overflow-y: auto`), yani uzun liste sayfayi
#: uzatmiyor -- sadece akisin kapsadigi sure uzuyor.
AKIS_SAYISI = 40

#: Ayni kucuk gorselin akista gorunebilecegi en cok satir.
#: Bkz. `canli_akis` -- olculdu, bir gorsel yedi kez
#: tekrarliyordu.
AKIS_FOTO_TEKRARI = 2

#: Ayni konusmadan (baslik oneki) akista gorunebilecek en cok
#: kalem. Olculdu: kirk satirin onbesi iki konusmadandi.
AKIS_KUME_TAVANI = 2


#: One cikan bolumunun zaman penceresi (gun).
#:
#: BUGUNLE SINIRLI DEGIL, ve sebebi olculdu: gunun yayimlanabilir haber
#: sayisi 9 civari ve bunlarin puani esigi gecenler dorde iniyor. Tek
#: gunle sinirlansa bolum surekli yarim kalirdi.
#:
#: Yaniltmiyor cunku HER KALEMDE goreli zaman basiliyor -- dunku bir
#: haberin yaninda "dun" yaziyor. Tarihi gizleyip "bugun" demek
#: yaniltmak olurdu; tarihi gostererek pencereyi genisletmek degil.
ONE_CIKAN_PENCERE = 2


#: Tazelik katmanlarinin sinirlari (saat).
#:
#: Bolumun adi "BUGUNUN onemli gelismeleri" ama siralama yalnizca puana
#: bakiyordu ve zaman hic olcut degildi. Sonucu olculdu (2026-08-27):
#: manset DUNKU bir haberdi, listenin altinda 42 dakikalik haberler
#: duruyordu. Okurun "simdi neye bakmaliyim" sorusuna 39 saatlik bir
#: kalemle cevap vermek, bolumun kendi vaadini bozuyor.
#:
#: Puani DEGISTIRMEDIK. Bir haberin onemi zamanla azalmaz; azalan sey
#: onun BUGUNUN listesinde yer isteme hakkidir. Ikisi ayri sey, o
#: yuzden `onem.puanla` oldugu gibi kaldi ve siralama burada yapiliyor.
ONE_CIKAN_TAZE_SAAT = 6
ONE_CIKAN_GUN_SAAT = 24


def _tazelik_katmani(h: dict, simdi: datetime) -> int:
    """0 = son 6 saat, 1 = son 24 saat, 2 = daha eski YA DA BILINMIYOR.

    Damgasi cozulemeyen haber EN ESKI sayiliyor, "taze" degil. Ayni
    ilke `an_yaz` icinde de var: uydurma bir saat, yanlis bir tazelik
    izlenimi verir. Bilinmezlikte okurun lehine olan taraf, bilinmeyeni
    one cikarmamak.
    """
    damga = h.get("an") or ""
    try:
        t = datetime.fromisoformat(str(damga).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return 2
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    saat = (simdi - t).total_seconds() / 3600
    if saat < ONE_CIKAN_TAZE_SAAT:
        return 0
    if saat < ONE_CIKAN_GUN_SAAT:
        return 1
    return 2


def one_cikan_haberler(haberler: list[dict], bugun: str = "") -> list[dict]:
    """Katman 2: one cikan gelismeler.

    Tekrar elemesi ve cesitlilik `onem.sec` icinde. Burada yalnizca
    haberin kendisi geri veriliyor -- puan sablona gitmiyor, cunku
    sablonun puani BASMA ihtimali olmamali.

    SIRALAMA: once kritik olanlar, sonra TAZELIK KATMANI, sonra puan.

    Kritik haber yastan bagimsiz onde kaliyor: gercek bir kriz, dun
    olsa da bugunun mansetidir. Ama esik yuksek (85) ve olculdu --
    bolumu dolduran kalemlerin hepsi "normal" katmaninda, puanlari
    42-58 arasinda sikisik. Birbirine bu kadar yakin puanlar arasinda
    siralamayi belirleyen sey tazelik olmali; aksi halde iki puanlik
    fark, bir gunluk gecikmeyi yeniyor.
    """
    if bugun:
        haberler = [h for h in haberler
                    if gun_farki(h.get("tarih", ""), bugun) < ONE_CIKAN_PENCERE]
    if _onem is None:
        return haberler[:_ONEM_YEDEK_SAYISI]

    # UYGUNLUK GERCEK PUANLA, SIRALAMA GOSTERIM PUANIYLA.
    #
    # `onem.sec` iki is yapiyor: `NORMAL` esiginin altini eliyor ve
    # siralaniyor. Tazeligi puanin icine koyacaksak eleme ONCE, gercek
    # puanla yapilmali -- yoksa tazelik eklentisi onemsiz bir haberi
    # esigin ustune tasir ve bolum, secim olmaktan cikar.
    haberler = [h for h in haberler
                if int(h.get("onem", 0) or 0) >= _onem.NORMAL]

    # TAZELIK, PUANIN ONUNE GECIYOR.
    #
    # Ilk denemede siralama burada yapildi ve ETKISIZ KALDI: `tekille`
    # kendi icinde `sorted(..., key=-puan)` cagiriyor ve disaridan
    # gelen sirayi eziyor. Yani tazeligi gercekten uygulamanin tek
    # yolu, `sec`in BAKTIGI puana yazmak.
    #
    # Katman farki 1000, puan araligindan (0-100) buyuk: yani taze bir
    # haber, bir gun onceki daha yuksek puanli haberin ONUNE geciyor.
    # Bolumun adi "BUGUNUN onemli gelismeleri" ve okurun sorusu "simdi
    # neye bakmaliyim" -- dunku bir kalemle acmak o soruya cevap degil.
    #
    # KRITIK bunun disinda: gercek bir kriz dun olsa da bugunun
    # mansetidir. Esik yuksek (85) ve olculdu -- bolumu dolduran
    # kalemler 42-58 arasinda sikisik, yani bu muafiyet nadiren
    # devreye giriyor.
    _simdi = datetime.now(timezone.utc)

    def _gosterim(h: dict) -> int:
        p = int(h.get("onem", 0) or 0)
        if h.get("katman") == "kritik":
            return 9000 + p
        return (2 - _tazelik_katmani(h, _simdi)) * 1000 + p

    ciftler = [(_onem.Onem(puan=_gosterim(h),
                           katman=h.get("katman", "normal")), h)
               for h in haberler]
    return [h for _, h in _onem.sec(ciftler, anahtar=_veri_kumesi)]


#: "Bugunun onemli gelismeleri"nde bilanco analizine ayrilan slot.
#:
#: NEDEN SKOR VERILMIYOR
#: ---------------------
#: `yayin.yaz_sektorel` bilanco analizine BILEREK onem puani
#: yazmiyor ve gerekcesi orada duruyor: skor esikleri her sektor icin
#: kalibre edilmedi, "kalibre edilmemis bir skoru yayimlamak,
#: olculmemis bir seyi olculmus gibi gostermek olur."
#:
#: Olculdu (2026-10-13): 268 bilanco sayfasinin HICBIRINDE `onem`
#: alani yok. `one_cikan_haberler` ise `onem >= NORMAL` suzgecinden
#: geciyor, yani bilanco analizleri o bolume yapisal olarak hic
#: giremiyordu.
#:
#: Cozum puan UYDURMAK DEGIL. Bir sirketin bilanco aciklamasi
#: gunun gelismesidir; bunu soylemek icin ona sayi vermek gerekmiyor.
#: Bu yuzden puanli haberlerle YARISTIRILMIYOR, kendisine ayrilmis
#: KUYRUK slotlarina yerlestiriliyor:
#:
#:   * MANSET her zaman puanli bir haber kaliyor -- onun yerine
#:     koymak, olcmedigimiz bir onemi olcmus gibi sunmak olurdu.
#:   * Alti kartin SON ikisi bilancoya ayriliyor; onlerine
#:     gecmiyor.
#:
#: Iki tane, cunku bolum yedi kalem basiyor ve bir gunde onlarca
#: bilanco aciklanabiliyor. Ucuncusu bolumu bilancoya cevirirdi;
#: tamami zaten `/bilancolar/` altinda duruyor.
BILANCO_ONE_CIKAN = 2

#: Bolumun render ettigi kalem sayisi (manset + alti kart).
#: Sablondaki `one_cikanlar[0]` ve `one_cikanlar[1:7]` ile AYNI
#: olmali; ayri yazilsa biri degisip oteki unutulurdu.
ONE_CIKAN_PENCERESI = 7


def bilanco_one_cikanlar(analizler: list[dict], bugun: str,
                         en_cok: int = BILANCO_ONE_CIKAN) -> list[dict]:
    """BUGUN yayimlanan bilanco analizlerini kart bicimine cevirir.

    YALNIZCA BUGUN. Bolumun adi "BUGUNUN onemli gelismeleri" ve eski
    bir bilanco analizini oraya koymak, bolumun kendi vaadini bozar
    -- ayni gerekce `ONE_CIKAN_TAZE_SAAT` icin de yazili.

    Kart alanlari var olan sablona gore dolduruluyor; UYDURULAN alan
    yok. Saat damgasi (`an`) yazilmiyor cunku bilanco sayfasinda
    yalnizca TARIH var; sablon o durumda goreli zaman yerine tarihi
    basiyor (bkz. `zaman` makrosu).
    """
    if not bugun or en_cok <= 0:
        return []
    # `analizler` SOZLUK DEGIL, `Analiz` nesnesi. Ilk yazim `.get()`
    # kullaniyordu ve uretimde AttributeError verirdi; sahte veriyle
    # degil GERCEK veriyle denenince ortaya cikti.
    taze = [a for a in analizler
            if getattr(a, "kategori", "") == "Bilanço Analizi"
            and getattr(a, "tarih", "") == bugun
            and getattr(a, "yol", "")]
    # EN YENI USTTE. Ayni gun icinde ikincil anahtar donem: ayni
    # sirketin iki donemi varsa yeni olani kartta gorunsun.
    taze.sort(key=lambda a: (getattr(a, "donem", "") or "",
                             getattr(a, "kod", "") or ""), reverse=True)
    kartlar = []
    for a in taze[:en_cok]:
        kartlar.append({
            "yol": a.yol,
            "baslik": getattr(a, "baslik", "") or "",
            "ozet": getattr(a, "ozet", "") or "",
            "foto": getattr(a, "foto", "") or "",
            "tarih": getattr(a, "tarih", "") or "",
            # Sablon `tarih_gorunur or tarih` basiyor; `Analiz`de
            # karsiligi `tarih_tr` ("13 Ekim 2026").
            "tarih_gorunur": getattr(a, "tarih_tr", "") or "",
            # ROZET KANONIK KONU DEGERI -- yeni bir ad uydurulmuyor.
            #
            # `konu` sabit bir sozlukten geliyor ve bilanco
            # analizinin karsiligi `KONU_KATEGORI` icinde zaten
            # tanimli: "Şirket haberleri" -> "Bilanço Analizi".
            # `KATEGORI_FOTO` da ayni esi kullaniyor.
            #
            # Olculdu: "Bilanço" diye yazilinca `KART_TURU` onu
            # tanimiyor ve kart varsayilan ("haber") turune
            # dusuyordu; kanonik deger `sirket` turunu veriyor.
            # Ayrica depo kendi uyarisini tasiyor: "ayni yapinin
            # iki adi olmasi, sonradan birini degistirip otekini
            # unutmaya yol acar."
            "konu": "Şirket haberleri",
            # Kurum yerine HISSE KODU: okurun tanidigi isaret bu ve
            # sirket unvani zaten baslikta duruyor.
            "kurum": getattr(a, "kod", "") or "",
            # `katman` YOK: "kritik" rozetini yalnizca puanlama
            # verebilir ve burada puanlama yok.
        })
    return kartlar


def one_cikan_birlestir(secilen: list[dict], bilanco: list[dict],
                        pencere: int = ONE_CIKAN_PENCERESI) -> list[dict]:
    """Bilanco kartlarini bolumun KUYRUK slotlarina yerlestirir.

    Puanli haberlerin sirasi KORUNUYOR; bilanco onlarin onune
    gecmiyor. Manset de her zaman puanli kaliyor.

    Bolum yedi kalemden az dolduysa bilanco bosluga ekleniyor --
    o durumda kimsenin yerini almiyor.
    """
    if not bilanco:
        return secilen
    k = min(len(bilanco), max(0, pencere - 1))
    kesme = max(1, pencere - k)
    return secilen[:kesme] + bilanco[:k] + secilen[kesme:]


def _veri_kumesi(h: dict) -> str:
    """Ayni gun, ayni konudaki VERI aciklamalari tek kume.

    Enflasyon gunu TUFE, Yi-UFE, cekirdek enflasyon ve hanehalki
    beklentisi olarak DORT ayri haber uretiyor. Basliklari birbirine hic
    benzemiyor, o yuzden metin karsilastirmasi bunlari yakalamiyor --
    ama dordu de tek enflasyon hikayesinin yuzleri ve dordunu birden
    one cikan listeye koymak, listenin yarisini tek konuya harcamak
    demek.

    Elenen seriler kaybolmuyor: her biri kendi sayfasinda duruyor ve
    secilen haberin "ayni konuda son gelismeler" bolumu hepsini
    listeliyor.

    Veri aciklamasi OLMAYAN haberde bos donuyor -- kume elemesi yalnizca
    kendi urettigimiz seri haberlerine uygulaniyor, gercek habere
    degil.
    """
    if not h.get("adres", "").startswith(_VERI_ONEK):
        return ""
    return f"{h.get('tarih', '')}|{h.get('konu', '')}"


#: Puanlama yoksa ana sayfa yine dolmali: en yeni haberler.
_ONEM_YEDEK_SAYISI = 10


#: AI yorum akisinda kac kalem.
# 6 -> 8.
#
# Genis ekranda serit dort sutunlu bir izgaraya donuyor ve alti kart
# ikinci satirda ikiye dusuyordu. `auto-fit` bos izleri kaldiriyor,
# yani artik gorsel bosluk kalmiyor -- ama iki kartin butun satiri
# kaplamasi da orantisiz duruyor.
#
# Sekiz, iki sutunda 4x2, dortte 2x4 -- her iki duzende de TAM
# doluyor. Ayni sebep `one_cikanlar[1:7]` icin de gecerli (alti kart).
AI_AKIS_SAYISI = 8


def ai_akisi(haberler: list[dict], en_cok: int = AI_AKIS_SAYISI) -> list[dict]:
    """Ana sayfadaki "Netaris ne diyor" akisi.

    NEDEN PIYASA OZETININ YERINE
    ----------------------------
    Orada endeks, Brent, faiz ve kur tablosu duruyordu. O tabloyu onlarca
    platform gosteriyor ve hicbirinden farkimizi anlatmiyordu -- ustelik
    ayni sayilar haber sayfalarindaki "Güncel veriler" bolumunde zaten
    var, yani ana sayfadaki kopya ikinci bir tekrardi.

    Buradaki kalemler VERI DEGIL, VERININ ANLAMI: her biri olculmus bir
    sayidan uretilmis bir cikarim ve kendi haberine baglaniyor.

    UYDURULMUYOR: yalnizca depoda GERCEKTEN yorumu olan haberler
    giriyor. Yorum yoksa bolum kisa kalir, hicbiri yoksa hic basilmaz --
    bos bir "Netaris ne diyor" basligi, soyleyecek sozu olmadigini
    ilan etmenin en gurultulu yolu olurdu.
    """
    # SIRA ONEME GORE, ZAMANA GORE DEGIL.
    #
    # Bolum zamana gore siralaniyordu, yani bir haberin buraya girmesi
    # icin tek sart YORUMUNUN OLMASIYDI. Olculdu: alti kartin UCU en
    # yuksek puanli haberler arasinda degildi; puani 54 ve 48 olan iki
    # haber ise (yorumlari olmadigi icin) bolumde yoktu. Ustelik bu
    # bolum "Bugunun onemli gelismeleri"nin USTUNDE duruyor.
    #
    # Promptun 14. maddesi tam bunu yasakliyor: "yalnizca AI yorumu
    # uretildigi icin her haber mansete tasinmamalidir". Yorum bir
    # GIRIS SARTI (soyleyecek sozumuz var mi), siralama olcutu degil.
    #
    # Zaman ikincil olcut olarak kaldi: esit puanli iki haberde yeni
    # olan once gelsin.
    olan = [h for h in haberler
            if h.get("ai_yorum_kart") and h.get("yol")]

    # GUNCELLIK, ONEMDEN ONCE GELIR.
    #
    # Siralama yalnizca oneme bakiyordu ve zaman esitlik bozucuydu.
    # Sonucu su: yuksek puanli eski bir haber bolumden HIC dusmuyor.
    # Olculdu, 12 Agustos'ta yayimdaki alti kartin ikisi 1 HAZIRAN
    # tarihliydi -- yetmis iki gunluk. Ayni gun uretilmis dort yorum
    # ise sayfada yoktu.
    #
    # Cozum pencereyi BUGUNDEN baslatip yeterli kart bulana kadar bir
    # gun geriye genisletmek. Sabit bir pencere (orn. "son 7 gun")
    # sessiz gunlerde bolumu bosaltirdi; genisleyen pencere hem
    # bugunun yorumlarini one aliyor hem bolumu dolu tutuyor.
    #
    # Pencere ICINDE siralama yine ONEME gore -- promptun 14. maddesi
    # geregi yorumu olmak bir GIRIS SARTI, siralama olcutu degil.
    if olan:
        bugun = datetime.now().date()
        for geri in range(0, 31):
            sinir = (bugun - timedelta(days=geri)).isoformat()
            pencere = [h for h in olan
                       if (h.get("tarih") or "")[:10] >= sinir]
            if len(pencere) >= en_cok:
                break
        # Pencere hicbir gunde dolmadiysa elimizdeki her sey giriyor:
        # az kart, bos bolumden iyidir.
        olan = pencere or olan

    olan.sort(key=lambda h: (h.get("onem") or 0,
                             h.get("an") or h.get("tarih") or ""),
              reverse=True)

    # AYNI SEYI SOYLEYEN IKINCI YORUM ALINMIYOR.
    #
    # Olculdu: bolumun alti kartindan UCU ayni cumleyi kuruyordu --
    # "Brent petrolun kapanis fiyati 88,90 $...". Uc ayri haberdi
    # (Yemen'de liman saldirisi, Iran cumhurbaskaninin gorusmesi,
    # Axios roportaji) ama ucu de ayni dosyaya bagli ve o dosyadaki tek
    # sayi Brent'ti; model elindeki tek olcumu anlatti.
    #
    # Kok sebep uretimde: yorum girdisi haberin DOSYASINDAKI bulgulari
    # tasiyor ve olcumu olmayan haberlerde model onlara tutunuyor.
    # Burasi o sorunu cozmuyor, GORUNMESINI engelliyor -- ayni cumleyi
    # uc kez basan bir bolum, ne dedigimize dair guveni de ucuruyor.
    # AYNI BASLIK IKI KEZ GIRMIYOR.
    #
    # Olculdu: yayimdaki alti karttan IKISI ayni basligi tasiyordu --
    # "Isvec Issizlik Orani: %7,80 - onceki %9,90". Ayni gosterge iki
    # kez kaydedilmisti; YORUMLARI farkli yazildigi icin yukaridaki
    # benzerlik suzgeci ikisini de gecirdi.
    #
    # Suzgec yalnizca `ai_yorum_kart` metnine bakiyordu, yani "ayni
    # seyi farkli cumleyle anlatan iki yorum"u yakaliyor ama "ayni
    # habere ait iki kayit"i yakalamiyordu. Basligi da olcute
    # katmak, kok sebebi (mukerrer kayit) cozmuyor ama okura ayni
    # haberi iki kez gostermeyi engelliyor.
    #
    # Basliklar birebir degil NORMALLESTIRILEREK karsilastiriliyor:
    # bosluk ve buyuk/kucuk harf farki ayni haberi iki ayri haber
    # gibi gostermeye yeter.
    secilen: list[dict] = []
    basliklar: set[str] = set()
    for h in olan:
        metin = h.get("ai_yorum_kart", "")
        anahtar = " ".join((h.get("baslik") or "").split()).casefold()
        if anahtar and anahtar in basliklar:
            continue
        if _onem is not None and any(
                _onem.benzer(metin, s.get("ai_yorum_kart", ""))
                for s in secilen):
            continue
        basliklar.add(anahtar)
        secilen.append(h)
        if len(secilen) >= en_cok:
            break
    return secilen


def canli_akis(haberler: list[dict], en_cok: int = AKIS_SAYISI) -> list[dict]:
    """Katman 1: ham akis, en yeni ustte.

    Katman 2 bir SECIM, burasi bir KAYIT: akis genis suzulurse okur
    "bir sey oldu mu" sorusunun cevabini burada bulamaz ve akisin tek
    isi o.

    TEK ISTISNA: AYNI KONUSMANIN CUMLELERI.

    Burada "ELEME YOK" yaziyordu ve bir sure oyleydi. Olculdu
    (2026-08-27, canli ana sayfa): kirk satirin ONBESI iki Fed
    yetkilisinin TEK konusmasindan geliyordu --

        6x "Fed'den Hammack: ..."
        5x "Fed'den Goolsbee: ..."
        4x "Fed'in Hammack'i: ..."

    FinancialJuice bir konusmanin her cumlesini ayri baslik olarak
    yayinliyor. `onem.tekille` belgesi bu durumu zaten adiyla aniyor:
    "Aktarim akislari tek bir konusmayi dort ayri baslik olarak
    veriyor."

    Onbes satir tek konusma, akisin AMACINI bozuyor: okur "bugun ne
    oldu" diye bakiyor ve gordugu sey bir kisinin cumleleri. Yani
    genis eleme akisi sakatlar, ama bu daralma onu duzeltiyor --
    ikisi ayni sey degil.

    Elenen baslik KAYBOLMUYOR: kendi sayfasinda ve haberin "ayni
    konuda son gelismeler" bolumunde duruyor.

    KUME ANAHTARI `onem._onek`: basligin ":" oncesi. Rakam iceren
    onekler DISARIDA -- "TÜFE %31,75: ..." gibi veri basliklarinda
    onek verinin kendisi olur ve iki ayri ay ayni haber sayilirdi.

    Siralama `an` (ilk gorulme damgasi) uzerinden. Damgasi olmayan
    haber tarihine gore siraya giriyor; ikisi de yoksa listenin sonuna
    dusuyor -- ama LISTEDEN CIKMIYOR.
    """
    def anahtar(h: dict) -> str:
        return h.get("an") or (h.get("tarih") or "")
    # KUME TAVANI SIRALAMADAN ONCE: tavan kesilmis listeye
    # uygulansaydi, elenen satirlarin yeri BOS kalirdi -- yani akis
    # kirk yerine otuz kalemle gorunurdu. Once daralt, sonra kes.
    if _onem is not None:
        kume: dict[str, int] = {}
        secilmis = []
        for h in sorted(haberler, key=anahtar, reverse=True):
            k = _onem._onek(h.get("baslik", "") or "")
            if k:
                kume[k] = kume.get(k, 0) + 1
                if kume[k] > AKIS_KUME_TAVANI:
                    continue
            secilmis.append(h)
        sirali = secilmis[:en_cok]
    else:
        sirali = sorted(haberler, key=anahtar, reverse=True)[:en_cok]

    # AYNI KUCUK GORSEL AKISTA IKIDEN FAZLA GORUNMEZ.
    #
    # Olculdu (2026-08-27, canli ana sayfa): akisin 40 satirinda 32
    # benzersiz gorsel vardi ama BIR gorsel YEDI kez tekrarliyordu
    # (kripto havuzundan). Kullanicinin bildirdigi sey buydu:
    # "fotograflar cok sik geciyor".
    #
    # Site genelindeki tavan (`foto_dagit`) zaten var ama o GENEL:
    # bir gorselin sitede sekiz kez gorunmesi makul. Sorun, o sekizin
    # AYNI EKRANDA toplanmasi. Tekrar okura sayfa basina gorunuyor,
    # site basina degil -- bu yuzden burada AYRI bir tavan gerekiyor.
    #
    # HABER DUSURULMUYOR, YALNIZCA KUCUK GORSEL. Akis bir SECIM degil
    # KAYIT; suzulurse okur "bir sey oldu mu" sorusunun cevabini
    # burada bulamaz. Sablon gorselsiz satiri zaten dogru basiyor --
    # yer tutucu koymuyor, satiri metinle veriyor.
    #
    # Ikiye kadar serbest: kirk satirlik bir listede ayni 40 piksellik
    # kareyi iki kez gormek dogal, yedi kez duvar kagidi.
    #
    # YAN YANA AYNI GORSEL AYRICA ENGELLENIYOR.
    #
    # Tavan "en cok iki kez" diyor ama o iki kezin NEREDE oldugunu
    # soylemiyor: ikisi ust uste dusebiliyor ve okur onlari TEK
    # BAKISTA goruyor -- tavanin onlemek istedigi sey tam olarak bu.
    #
    # Denetim bu durumu zaten yakaliyordu (`canli akista iki satir ust
    # uste ayni gorsel`) ve kendi notunda "kusur YAN YANA dusmesidir"
    # yaziyordu; yani kural biliniyor, dagitici tarafinda
    # uygulanmiyordu. Olculdu (2026-09-15): ana sayfada bir vaka.
    #
    # SAYAC YALNIZCA GOSTERILENI SAYIYOR. Onceki surum silineni de
    # sayiyordu; komsuluk yuzunden dusen bir satir, daha sonraki
    # MESRU bir kullanimi da harcardi.
    sayim: dict[str, int] = {}
    cikti: list[dict] = []
    onceki = ""
    for h in sirali:
        f = h.get("foto") or ""
        if f and (f == onceki or sayim.get(f, 0) >= AKIS_FOTO_TEKRARI):
            # KOPYA uzerinde siliniyor: ayni sozluk onem ve AI
            # bolumlerinde de kullaniliyor, orada gorsel kalmali.
            h = dict(h)
            h["foto"] = ""
            f = ""
        elif f:
            sayim[f] = sayim.get(f, 0) + 1
        onceki = f
        cikti.append(h)
    return cikti


#: Kart turu -> gorunen ad. Kartlarin hepsi ayni gorunmemeli: okur
#: bakmadan once neye baktigini bilsin.
#:
#: Tur KONUDAN turetiliyor, elle etiketlenmiyor -- elle etiket, 130
#: haberde tutarli kalmaz.
KART_TURU = {
    "Para politikası": "makro",
    "Enflasyon": "makro",
    "İstihdam ve ücret": "makro",
    "Dış ticaret": "makro",
    "Vergi ve kamu maliyesi": "makro",
    "Jeopolitik": "jeopolitik",
    "Enerji": "emtia",
    "Altın ve emtia": "emtia",
    "Tarım ve gıda": "emtia",
    "Döviz": "piyasa",
    "Borsa": "piyasa",
    "Kripto varlıklar": "piyasa",
    "Bankacılık": "sirket",
    "Şirket haberleri": "sirket",
    "Piyasa düzenlemesi": "duzenleme",
    "Konut ve kira": "sektor",
    "Turizm": "sektor",
}
KART_VARSAYILAN = "haber"


def kart_turu(h: dict) -> str:
    return KART_TURU.get(h.get("konu", ""), KART_VARSAYILAN)


#: Kartta gorunecek en fazla cumle ve karakter.
#:
#: Kart MERAK UYANDIRMALI, doyurmamali. Uzun yorum kartta okununca
#: habere girmek icin sebep kalmiyor -- kartlardan analizi cikarmamizin
#: sebebi zaten buydu.
KART_CUMLE = 2
KART_HARF = 220


def kart_yorumu(metin: str, harf: int | None = None,
                cumle: int | None = None) -> str:
    """Metni kart boyuna indirir. CUMLE SINIRINDA keser.

    Karakterden kesmek cumleyi ortasindan bolerdi ("...faiz oranlarini
    art") ve yarim cumle, yanlis cumleden beter okunur. Once cumleye
    bolunuyor; ilk cumle bile sinirdan uzunsa kelime sinirinda kesilip
    uc nokta konuyor.

    `harf` ve `cumle` VERILMEZSE kart olculeri kullaniliyor. Ticari
    kaynak ozetini tavanlarken daha genis bir sinir geciliyor: orada
    amac kart boyuna sigdirmak degil, alintiyi KISA tutmak.
    """
    metin = (metin or "").strip()
    if not metin:
        return ""
    harf = KART_HARF if harf is None else harf
    cumle = KART_CUMLE if cumle is None else cumle

    cumleler = re.findall(r"[^.!?]+[.!?]+|[^.!?]+$", metin)
    parca = "".join(cumleler[:cumle]).strip()

    if len(parca) <= harf:
        return parca
    kirp = parca[:harf].rsplit(" ", 1)[0].rstrip(" ,;:")
    return kirp + "…"


def an_yaz(haberler: list[dict]) -> None:
    """Her habere `an` yazar: ISO zaman damgasi, saat dahil.

    NEDEN DEPODAN
    -------------
    `gundem.json` yalnizca TARIH tasiyor ("2026-08-06"). "3 dk once"
    yazabilmek icin saat gerek ve o yalnizca depodaki `ilk_gorulme`
    alaninda var.

    `ilk_gorulme` yayin ani DEGIL, BIZIM GORDUGUMUZ an. Hat sik
    calistigi icin ikisi birbirine yakin; ama esit degiller ve sayfada
    "yayimlandi" diye sunulmuyorlar. Damga bulunamazsa alan hic
    yazilmiyor -- tarih basilir, goreli zaman basilmaz. Uydurma bir
    saat, yanlis bir tazelik izlenimi verirdi.
    """
    if _beyin is None:
        return
    try:
        with _beyin.baglan() as b:
            damga = dict(b.execute(
                "SELECT adres, ilk_gorulme FROM haber"
                " WHERE ilk_gorulme IS NOT NULL").fetchall())
    except Exception:
        return
    for h in haberler:
        d = damga.get(h.get("adres", ""))
        if d:
            h["an"] = d


#: Dizin sayfasinda listelenmek icin gereken en az haber sayisi.
#:
#: Sayfa uretimi bundan BAGIMSIZ: yapisal bagi olan her varligin sayfasi
#: uretiliyor. Sebebi somut -- "Brent → Cari islemler dengesi" bagi
#: sayfada baglanti olarak basiliyor; hedefin sayfasi yoksa o baglanti
#: 404 verir. Dizin ise okur icin, orada haberi olmayan varliklari
#: listelemek gurultu olurdu.
DIZIN_ESIGI = 1


def varlik_yolu(kod: str) -> str:
    """Varlik kodundan site adresi: "DIS_TICARET_TR" -> /varlik/dis-ticaret-tr/

    ALT CIZGI TIREYE CEVRILIYOR. Arama motorlari alt cizgiyi kelime
    BIRLESTIRICI, tireyi AYIRICI okur: "dis_ticaret_tr" tek kelime
    sayilir, "dis-ticaret-tr" uc kelime. Bu sayfalarin tek isi arananda
    bulunmak oldugu icin ayrim onemli.

    Adres kucuk harf: kodlar buyuk harfli ("FED"), ikisini karistirmak
    bir isletim sisteminde calisip digerinde 404 veren baglantilar
    uretir.
    """
    return f"/varlik/{kod.lower().replace('_', '-')}/"


def varlik_sayfalari(ortam, yaz, ortak: dict,
                     dizin_yaz: bool = True,
                     tarihler: dict | None = None,
                     besleme: list | None = None) -> list[str]:
    """Varlik sayfalarini uretir: /varlik/<kod>/.

    Bu sayfalar sitenin arama motorundaki tasiyicisi: "Fed faiz karari"
    arayan biri tek bir habere degil, o konunun BIRIKMIS arsivine
    dusuyor. Ustelik sayfada haberden fazlasi var -- varligin tanimi ve
    yapisal baglari, yani sitenin haber toplamaktan ayrildigi katman.
    """
    if _varlik is None or _beyin is None:
        return []
    yollar: list[str] = []
    try:
        with _beyin.baglan() as b:
            # Haber sayilari. "/haber/" YER TUTUCU -- haber hatti gercek
            # adresi bilmediginden onu yaziyor; `_%` en az bir karakter
            # daha istiyor, yani yalnizca gercek sayfalar sayiliyor.
            sayilar = dict(b.execute(
                "SELECT hv.varlik_kimlik, COUNT(*)"
                " FROM haber_varlik hv JOIN haber h ON h.adres = hv.adres"
                " WHERE h.yayimlandi = 1 AND h.yayin_yolu LIKE '/haber/_%'"
                " GROUP BY hv.varlik_kimlik").fetchall())

            # SAYFASI URETILECEKLER: yapisal bagi ya da haberi olan her
            # varlik. Esik uygulanmiyor, cunku bir bag sayfada baglanti
            # olarak basiliyor ve hedefin sayfasi yoksa 404 veriyor --
            # olculdu: "Brent → Cari islemler dengesi" bagi kirikti.
            bagli = {x[0] for x in b.execute(
                "SELECT kaynak FROM bag UNION SELECT hedef FROM bag")}
            kodlar = b.execute(
                "SELECT kod, ad, tur FROM varlik ORDER BY onem DESC, ad"
            ).fetchall()

            dizin = []
            for kod, ad, tur in kodlar:
                n = sayilar.get(kod, 0)
                if n == 0 and kod not in bagli:
                    continue          # ne haberi ne bagi var; sayfasi bos olurdu
                v = {"yol": varlik_yolu(kod), "kod": kod, "ad": ad,
                     "tur": tur, "sayi": n}
                k = _varlik.kunye(b, kod)
                # Gostergenin GUNCEL DEGERI. Sayfanin en yararli tek
                # bilgisi buydu ve yoktu: "TCMB politika faizi" sayfasi
                # tanimi ve iliskileri anlatip rakami hic yazmiyordu.
                # LISANSSIZ SERININ DEGERI BASILMIYOR.
                #
                # Olculdu: /varlik/nasdaq/, /varlik/sp500/ ve
                # /varlik/vix/ sayfalari "26.180 endeks +%0,4" ve "60
                # gozlemlik seri" yaziyordu -- yani seriyi yeniden
                # yayimliyorduk. Lisans bizde degil.
                #
                # SAYFA KALIYOR: yapisal iliskiler ("S&P 500 -> NASDAQ
                # etkiler") BIZIM ve degerli. Kisitlama VERIYE, isim
                # anmaya degil -- ayni ayrim `test_lisans.py` icinde
                # de yazili.
                # TEK SORGU: asagida hem sablona hem `lastmod`a gidiyor.
                _gecmis = _varlik.varlik_gecmisi(b, kod, 30)
                # TEK SORGU: hem sablona hem beslemeye ayni liste
                # gidiyor. Iki kez sormak, iki farkli an demek.
                _baglar = _varlik.baglar(b, kod)
                seri_kodu = (k or {}).get("seri_kodu")
                veri = (None if seri_kodu in LISANSSIZ_SERI
                        else _varlik.seri_ozet(b, seri_kodu))
                # ICERIGI OLMAYAN SAYFA DIZINE GIRMEZ.
                #
                # OLCULDU (2026-10-29, canli site): 75 varlik
                # sayfasinin 20'sinde ne veri serisi ne yayimlanmis
                # haber vardi. Sayfa yine de `index, follow` basiyor
                # ve `sitemap.xml`de duruyordu. En zayifi
                # `/varlik/powell/`: 558 gorunur karakter, tek
                # yapisal iliski, "Bu konuda henuz yayimlanmis haber
                # yok".
                #
                # Sayfanin KENDI vaadi "Veri arsivi" ve "Gelismeler".
                # Ikisi de bossa sayfa vaat ettigi seyi veremiyor --
                # okur icin de, arama sonucu icin de.
                #
                # OLCUT KARAKTER SAYISI DEGIL, DUZENEK: seri YOK ve
                # yayimlanan haber YOK. Karakter esigi secmek,
                # dagilimlar cakistigi icin yalnizca hangi hatayi
                # yapacagimizi secmek olurdu (kisa ama dolu bir
                # sayfayi atmak ya da uzun ama bos birini tutmak).
                # Bu olcut ikisini de kacirmaz.
                #
                # SAYFA SILINMIYOR ve adres kirilmiyor: yapisal
                # iliskiler BIZIM icerigimiz ve baska sayfalardan
                # buraya baglanti var -- hedefi olmayan bag 404
                # verirdi (ayni hata yukarida bir kez yasandi).
                # `noindex, follow`: taraniyor, baglantilari
                # izleniyor, yalnizca dizine alinmiyor.
                #
                # SITE HARITASI KENDILIGINDEN DUZELIYOR: `haritaya
                # girer` karari sayfanin kendi `noindex` etiketine
                # bakiyor, ayri bir listeye degil.
                #
                # `veri` ZATEN LISANS SUZGECINDEN GECMIS: lisansi
                # bizde olmayan seri None geliyor, yani /varlik/vix/
                # gibi sayfalar dogru tarafta -- seriyi
                # yayimlamadigimiz icin okura gosterecek verimiz yok.
                _bos = (n == 0 and not veri)
                yaz(f"{v['yol']}index.html",
                    ortam.get_template("varlik.html").render(
                        **ortak, yol=v["yol"], v=v, kunye=k, veri=veri,
                        kivilcim=(kivilcim.cizgi(veri["seri"])
                                  if veri else ""),
                        baglar=_baglar, arama_disi=_bos,
                        haberler=_gecmis))
                # Varlik sayfasi, o varliga yeni haber baglandikca
                # degisiyor. `varlik_gecmisi` yeniden eskiye sirali.
                if tarihler is not None and _gecmis:
                    lastmod_kur(tarihler, v["yol"], _gecmis[0].get("tarih"))
                # MOBIL BESLEMESI AYNI DONGUDE TOPLANIYOR.
                #
                # Ikinci bir dongu yazmak, ayni sorgulari ikinci kez
                # kosturmak demekti; dahasi iki dongu zamanla
                # ayrisirdi (birine eklenen suzgec otekine
                # eklenmeyi unutulur). `veri` zaten LISANS SUZGECINDEN
                # GECMIS halde -- besleme onu oldugu gibi aliyor.
                if besleme is not None:
                    _kayit = mobil_besleme.varlik_ogesi(
                        v, k, veri, _baglar, _gecmis,
                        lisanssiz=LISANSSIZ_SERI)
                    if _kayit:
                        besleme.append(_kayit)
                yollar.append(v["yol"])
                if n >= DIZIN_ESIGI:
                    dizin.append(v)

            # Dizin haber sayisina gore siralaniyor: okur "en cok ne
            # konusuluyor" cevabini ust sirada gormek istiyor.
            dizin.sort(key=lambda x: (-x["sayi"], x["ad"]))
            # `dizin_yaz=False` iken tek tek sayfalar uretiliyor ama
            # gezilebilir DIZIN basilmiyor.
            #
            # GEREKCE "YALNIZCA IZLEME LISTESINDEN ULASILSIN" IDI --
            # OLCULDU (2026-10-03) ve oyle DEGIL:
            #
            #   izleme listesi tasiyan sayfa   1056
            #   izlemeden baglanan varlik        19
            #   izleme DISINDAN baglanan         67
            #   yalnizca izleme disindan         48
            #
            # Yani okur bu sayfalarin cogunluguna haber ve analiz
            # metinlerindeki anmalardan gidiyor; izleme listesi
            # 76 varligin 19'unu kapsiyor.
            #
            # DAVRANIS KORUNUYOR: dizini basmamak zararli degil ve
            # sayfalar erisilebilir. Duzeltilen sey GEREKCE -- yanlis
            # belge, yanlis koddan kotudur.
            #
            # BILINEN SONUC: hakkinda guncel haber olmayan varliklar
            # hicbir yerden baglanti almiyor. Olculdu: 76 sayfanin
            # 9'u (bddk, eia, eth, goldman, jpmorgan, morganstanley,
            # sec, spk, warsh). Sitemap'te duruyorlar; icerik olarak
            # gecerli, yalnizca o an gundemde degil.
            if dizin and dizin_yaz:
                yaz("/varlik/index.html",
                    ortam.get_template("varlik_dizin.html").render(
                        **ortak, yol="/varlik/", dizin=dizin))
                yollar.append("/varlik/")
    except Exception as e:
        print(f"  varlik sayfalari atlandi: {e}")
        return []
    return yollar


def insa() -> int:
    _cikti_temizle()

    ortam = Environment(
        loader=FileSystemLoader(SABLON),
        autoescape=select_autoescape(["html"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    # Kod -> adres kurali TEK YERDE. Sablonlarda elle "/varlik/{{ kod|lower }}/"
    # yazmak, alt cizgi/tire donusumunu her sablonda tekrar etmek demekti;
    # biri unutuldugunda 404 sessizce olusuyordu.
    ortam.filters["varlik_yolu"] = varlik_yolu
    # Kart turu de KODDA yasiyor: sablonda konu->tur eslemesi yazmak,
    # ayni tabloyu uc sablonda tekrarlamak olurdu.
    ortam.filters["kart_turu"] = kart_turu
    ortam.filters["kucuk_foto"] = kucuk_foto
    ortam.filters["orta_foto"] = orta_foto
    ortam.filters["yazi_foto"] = yazi_foto
    ortam.globals["foto_kaynagi"] = foto_kaynak_kumesi
    ortam.globals["kart_yuvasi"] = KART_YUVASI
    ortam.globals["basmanset_yuvasi"] = BASMANSET_YUVASI
    ortam.globals["one_cikan_yuvasi"] = ONE_CIKAN_YUVASI
    ortam.globals["akis_yuvasi"] = AKIS_YUVASI
    ortam.globals["serit_ad"] = SERIT_GORUNEN_AD
    ortam.filters["ld_baslik"] = ld_baslik
    # GUN SUZGECI -- ham ISO tarih sayfada gorunmesin.
    #
    # Olculdu: 1481 sayfada "2026-08-18" bicimi vardi. Bir kismi
    # `<time class="goreli">` icinde ve `zaman.js` onu "3 gun once"ye
    # ceviriyor -- ama JS calismadiginda okurun gordugu ham ISO.
    # Kalani duz basiliyordu ("Ekonomim · 2026-08-07").
    #
    # Tek tek sekiz sablon noktasini yamamak yerine SUZGEC: bir yerde
    # tanimli, her yerde ayni. Yamalar zamanla ayrisir, suzgec
    # ayrismaz.
    ortam.filters["gun"] = gun_etiketi
    # Sablon sektor adini suzgec koduna cevirebilsin -- kod ile
    # kart ayni fonksiyondan gecmeli, yoksa sekme hicbir seyi
    # secmez ve HATA DA VERMEZ.
    ortam.filters["slugla"] = slugla
    # Yazinin KENDI basliklarindan bolum listesi -- bkz. `bolumle`.
    ortam.filters["bolumle"] = bolumle
    # OLCUM SUZGECI -- deger + birim, TURKCE kurallarina gore.
    #
    # Olculdu: 544 sayfada "31,75%" yaziyordu. Turkce'de yuzde isareti
    # sayinin ONUNE gelir: %31,75. Para birimi ve diger birimler arkada
    # ve ONLERINDE BOSLUK olur ("95,29 $", "206.000 kişi").
    #
    # Sablonlarda `{{ deger }}{{ birim }}` diye bitisik yaziliyordu ve
    # kural sekiz ayri yerde tekrarlanmasi gerekiyordu. Suzgec bir
    # yerde tanimli: yamalar ayrisir, suzgec ayrismaz.
    ortam.filters["olcum"] = olcum_bicimi
    # Binlik ayraci sablonda da ayni kaynaktan: `{{ d|binlik(1) }}`.
    # Seyir cizelgesi `"%.1f"|format(d)` yaziyordu -> "4578,0".
    ortam.filters["binlik"] = _binlikli
    # OZET SUZGECI -- kelime ortasindan kesilmis metni toparlar.
    #
    # Olculdu: 84 sayfada "Ne oldu?" satiri kelime ortasinda bitiyordu
    # ("...ve 2 milyon TL'nin 32 gü"). Kirpma iki ayri uretim
    # noktasinda sert yapiliyordu (`besleme.cek` 400, `uret_gundem`
    # 320) ve ikisi de duzeltildi -- ama ARSIVDEKI eski ozetler zaten
    # kirpilmis halde duruyor.
    #
    # Basim aninda suzmek kaynaktan bagimsiz calisiyor: yeni icerik
    # zaten duzgun geliyor, eskisi burada toparlaniyor.
    ortam.filters["ozet"] = ozet_bicimi

    # `analizler`  -- SAYFASI URETILECEK olanlar (hepsi; adresler kirilmasin)
    # `listelenen` -- LISTELERDE gorunecek olanlar (yinelenenler elenmis)
    analizler = analizleri_yukle()
    listelenen = guncel_olanlar(analizler)
    guncel_sluglar = {a.slug for a in listelenen}

    # GECERSIZ KILINANLAR -- `noindex` alacak olanlar. Listeleme
    # elemesinden AYRI: orada yer kisiti var, burada yok.
    _g: set = set()
    _gecersiz_sluglar = {a.slug for a in analizler
                         if gecersiz_kilindi(a, _g)}

    # PAYLASILAN OZETLER -- meta aciklama sayfaya OZGU olmali.
    #
    # Olculdu (2026-09-16): 167 analiz sayfasi 43 ozeti paylasiyordu;
    # en kotusu 54 sayfada "Jeopolitik gelisme." -- yirmi karakter ve
    # okura hicbir sey soylemiyor. Ozet `uret_olay.py` icinde tur
    # etiketi + piyasa hareketinden kuruluyor, yani farkli olaylar
    # ayni metni uretebiliyor.
    #
    # Google yinelenen aciklamalari buyuk olcude yok sayip kendi
    # snippet'ini uretiyor; arama sonucunu kontrol edebildigimiz tek
    # alan bosa gidiyor.
    #
    # YENI METIN URETILMIYOR: ozet birden fazla sayfada geciyorsa
    # BASLIK one aliniyor. Baslik zaten tekil (208 olay analizinin
    # 208 farkli basligi var) ve sayfada gorunur durumda.
    _ozet_sayaci: dict[str, int] = {}
    for _a in analizler:
        _o = (_a.ozet or "").strip()
        if _o:
            _ozet_sayaci[_o] = _ozet_sayaci.get(_o, 0) + 1
    _paylasilan_ozet = {o for o, n in _ozet_sayaci.items() if n > 1}
    if len(listelenen) < len(analizler):
        print(f"listeleme: {len(analizler) - len(listelenen)} yinelenen "
              f"otomatik analiz gizlendi (sayfalari duruyor)")
    hakkimizda = hakkimizda_yukle()
    gostergeler = gostergeleri_yukle()
    # Serit etiketi: en yeni veri tarihi. Gerekce
    # `serit_veri_tarihi` icinde yazili -- tarih `title`
    # ozniteligindeydi ve telefonda kimse goremiyordu.
    if gostergeler:
        gostergeler["veri_tarihi"] = serit_veri_tarihi(gostergeler)
        gostergeler["son_is_gunu"] = son_is_gunu_mu(gostergeler["veri_tarihi"])
    gundem = gundem_yukle()
    yollar = ["/"]
    #: Yol -> son degisiklik tarihi. `sitemap.xml` icin.
    _lastmod: dict[str, str] = {}
    #: RSS icin (tarih, baslik, ozet, yol) -- yayimlanan haberler.
    _rss_haber: list[tuple[str, str, str, str]] = []
    _haber_kaydi: dict = {}

    # Menude yalnizca DOLU kategoriler gorunur
    menu = [
        (f"/{slug}/", baslik)
        for slug, baslik, kategori, _ in KATEGORILER
        if any(a.kategori == kategori for a in listelenen)
    ]
    # "Haberler" MENU LISTESINDE DEGIL: ust menude kendi basina duruyor
    # (bkz. temel.html). Listede kalsaydi "Araştırmalar" acilir menusunun
    # icinde gorunurdu -- oysa haber bir arastirma degil.

    # Yorumlanan haberlere gorsel. Rutin duyurulara gorsel URETILMEZ --
    # listede goruntuluyorlar ve her birine gorsel koymak sayfayi
    # gurultuye bogar.
    # HABER GORSELI: ONCE OLCUM, SONRA DESEN.
    #
    # Olculdu (2026-08-21): 1288 yayimli haberde 318 fotograf donuyordu
    # ve dagilim su:
    #
    #     Jeopolitik   454 haber / 12 gorsel  -> her gorsel ~37 kez
    #     Borsa        190 haber /  9 gorsel  -> her gorsel ~21 kez
    #
    # Iki sikayet vardi ve ikisinin sebebi de bu tablo: "hep ayni
    # dongu" (havuz dar) ve "alakasiz olabiliyor" (havuz KONU
    # duzeyinde -- "Enerji" havuzundaki rafineri fotografi, Brent'in
    # 88 dolara inmesiyle ilgili degil).
    #
    # Ikincisi havuzu buyuterek COZULMEZ: genel bir fotograf, belirli
    # bir haberin kendisi olamaz. Bu yuzden veri VARSA once grafik
    # deneniyor -- grafik haberin sussu degil KONUSU ve her serinin
    # araligi farkli oldugu icin tekrar da yapisal olarak bitiyor.
    #
    # Veri yoksa eski desen uretimi devrede kaliyor; olmayan olcumu
    # varmis gibi gosteren temsili grafik CIZILMIYOR.
    #
    # GRAFIK VE DESEN AYRI TUTULUYOR -- eskiden degildi ve bu bir
    # GERILEME uretiyordu.
    #
    # Once ikisi tek degiskende birlesiyordu (`g or haber_gorseli(...)`)
    # ve sablon once o degiskene bakiyordu. Sonuc: desen HER ZAMAN
    # doluydu, yani `{% elif h.foto %}` dalina HIC girilmiyordu --
    # fotografi olan haberde bile izgara deseni basilacakti.
    #
    # Olculdu (canli, 40 haberlik ornek): 31 haber fotograf gosteriyor.
    # Birlesik degiskenle bu 31 fotograf gidip yerine 31 izgara deseni
    # gelirdi. Genel desen, kaynagi belli gercek bir fotografin
    # ONUNE GECEMEZ; sirasi en sonda.
    gundem_gorseller = {}
    gundem_desenler = {}
    with _beyin.baglan() as _b:
        for h in gundem.get("haberler", []):
            if not h.get("yorumlanir"):
                continue
            gundem_gorseller[h["adres"]] = grafik.haber_grafigi(
                _b, h["adres"])
            gundem_desenler[h["adres"]] = gorsel.haber_gorseli(
                h["konu"], h["kurum"], h["baslik"])
    print(f"grafik: {sum(1 for v in gundem_gorseller.values() if v)}"
          f" / {len(gundem_gorseller)} haber olcumden cizildi")

    # Serit ve panel icin kucuk seri grafikleri. Depodan okunur, ek veri
    # cekilmez. Depo yoksa bos doner ve serit kivilcimsiz basilir --
    # grafik sus, deger asil bilgi.
    kivilcimlar = kivilcim.gosterge_kivilcimlari(
        [k["kod"] for k in gostergeler.get("kalemler", [])]
    )

    # HABER ADRESLERI BURADA ATANIYOR -- her sayfadan ONCE.
    #
    # Once haber donguSUNDE atanıyordu ve o dongu analiz sayfalarindan
    # SONRA calisiyor. Sonuc: analiz sayfalarindaki son dakika seridi
    # haberin gercek adresini degil yer tutucusunu ("/haber/")
    # gosteriyordu -- 312 kirik baglanti. Sozlukler ayni nesne oldugu
    # icin burada atamak butun sayfalara yansiyor.
    # CANLI HABERLER DE TAZELENIYOR, arsiv gibi.
    #
    # `gundem.json` turetilmis alanlari da tasiyor (konu, bolge,
    # yorumlanir, neden_onemli, kanal basligi) ve onlar YAZILDIKLARI
    # ANIN siniflandiricisini tasiyor. Yalnizca arsiv tazelendiginde iki
    # ayri sonuc cikiyordu: ayni site icinde dun yazilan haber eski
    # basligi, bugunku yenisini gosteriyordu. Ustelik siniflandirici
    # duzeltildiginde canli haberler duzelmiyordu -- Goldman
    # "otelenebilir" -> Turizm hatasinin arsivde yeniden yayimlanmasinin
    # sebebi tam olarak buydu.
    #
    # Olculdu: bu adim 40 haberin hicbirinin konusunu ya da yayimlanma
    # kararini degistirmiyor (9 -> 9). Yaptigi tek sey turetilmis metni
    # BUGUNKU kurallara getirmek.
    foto_kayit = foto_defteri()
    gundem["haberler"] = [tazele(h, foto_kayit)
                          for h in gundem.get("haberler", [])]

    gundem["haberler"] = gundem_sirasi(gundem["haberler"])
    for h in gundem["haberler"]:
        if h.get("yorumlanir"):
            h["yol"] = haber_yolu(h)

    # ARSIV + VARLIK INDEKSI BURADA, HER RENDER'DAN ONCE.
    #
    # Ikisi de asagida, haber dongusunun hemen oncesindeydi. Ama onem
    # puani varlik SAYISINA bakiyor ve puan `ortak` sozlugune giren son
    # dakika seridini belirliyor; `ortak` ise analiz sayfalarindan da
    # once kuruluyor. Indeks asagida kalsaydi serit puansiz, ana sayfa
    # puanli olur ve ikisi ayni haberi farkli siralardi.
    arsiv = arsiv_haberleri({h["adres"] for h in gundem["haberler"]},
                            foto_defteri())
    if arsiv:
        print(f"arsiv: {len(arsiv)} eski haber sayfasi yeniden uretiliyor")
    uretilecek = tekilles(gundem["haberler"] + arsiv)

    # ELEME YARIM UYGULANIYORDU -- OLCULDU, DAGITIM 4,5 SAAT KILITLENDI.
    #
    # `tekilles` uc ayri eleme yapiyor: ayni gun+baslik, BENZER haber
    # (esik 0.7) ve adres cakismasi. Ama elemenin sonucu yalnizca
    # `uretilecek`e yansiyordu; gundem sablonu `gundem["haberler"]`i
    # -- yani ELENMEMIS listeyi -- geziyor.
    #
    # Iki sonucu vardi:
    #
    #   1. KIRIK BAGLANTI. `yol` yukarida, elemeden ONCE atandigi
    #      icin elenen haberin karti baglantisini koruyordu; sayfasi
    #      ise hic uretilmiyordu. Olculdu (2026-11-21): 120 gundem
    #      haberinin 2'si eleniyor, biri kartli -- tam olarak bir
    #      kirik baglanti. `test_kirik_baglanti` dogru yakaladi ve
    #      uretim adimi yedi kosu boyunca kirmizi dondu.
    #
    #   2. ELEMENIN AMACI BOSA CIKIYORDU. `tekilles`in gerekcesi
    #      "okur ayni haberi listede uc kez gormesin" -- oysa gundem
    #      sayfasi onlari gostermeye devam ediyordu.
    #
    # AYNI NESNELER: `tekilles` girdideki sozlukleri AYNEN donduruyor,
    # kopyalamiyor. Bu yuzden kimlik karsilastirmasi guvenli ve
    # `adres`e gore eslemekten DOGRU: elemelerden biri zaten ADRES
    # CAKISMASI, yani adres tekil bir anahtar degil.
    _kalan = {id(h) for h in uretilecek}
    gundem["haberler"] = [h for h in gundem["haberler"]
                          if id(h) in _kalan]

    # OLAY HARITASI, HABER SAYFALARINDAN ONCE.
    #
    # Sayfaya "bu olayin 9 haberinden biri" baglantisi koymak icin
    # gruplarin sayfalardan ONCE bilinmesi gerekiyor. Ilk denememde
    # gruplari DEPODAN okudum ve sira problemine girdim: olay sayfalari
    # haber sayfalarindan sonra uretiliyor, dolayisiyla harita haber
    # sablonuna yetismiyordu.
    #
    # `listeden()` ayni veriyi bellekten grupluyor ve sirayi tamamen
    # ortadan kaldiriyor. Iki yolun ayni sonucu verdigi olculdu:
    # 7 grup / 55 haber, kimlikler birebir ayni.
    olay_haritasi: dict[str, dict] = {}
    if _olay_grubu is not None:
        for _a, _hl in _olay_grubu.listeden(uretilecek).items():
            _y = f"/olay/{olay_slug(_a)}/"
            # BIRINCIL KAYNAK -- grup uzerinden, baslik benzerligiyle
            # DEGIL.
            #
            # Baslik eslestirmesini olctum ve curudu: %0,6 eslesme,
            # iceride yanlislar. Olay grubu saglam zemin: ulke + tur +
            # donem uzerinden kumelenmis haberlerin icinde resmi olan
            # varsa, o BU OLAYIN birincil kaynagidir.
            _bk = _olay_grubu.birincil_kaynak(_hl)
            for _h in _hl:
                olay_haritasi[_h["adres"]] = {
                    "yol": _y,
                    "baslik": _olay_grubu.grup_basligi(_a),
                    "sayi": len(_hl),
                    # BU HABERIN ZINCIRDEKI SIRASI.
                    #
                    # "Bu neden kritik?" bolumu KONU duzeyinde yaziliyor
                    # ve olculdu: ayni metin 479 sayfada tekrarliyor.
                    # Dogru ama habere ozgu degil -- editoryal geri
                    # bildirimde bildirilen sorun buydu.
                    #
                    # Model cagirmadan soyleyebilecegimiz habere OZGU
                    # tek sey, olcumun kendisi: bu gelisme kac habere
                    # yayildi ve bu haber kacinci. Yorum degil sayim.
                    "sira": _sirali_indeks(_hl, _h["adres"]),
                    # Haberin KENDISI resmi kaynaksa gosterilmiyor:
                    # sayfa zaten o duyurunun sayfasi.
                    "birincil": (_bk if _bk and _bk["adres"] != _h["adres"]
                                 else None),
                }
        if olay_haritasi:
            print(f"olay baglantisi: {len(olay_haritasi)} haber")
    varlik_haritasi = varlik_indeksle(uretilecek)

    # ONEM PUANI. Her habere katman ve puan yaziliyor; puan EKRANA
    # BASILMIYOR (bkz. onem.py bas yorumu), yalnizca sirali ve katmani
    # belirliyor.
    #
    # ARSIV DE PUANLANIYOR. Gerekcesi olculdu: `gundem.json` son besleme
    # penceresini tasiyor (40 haber) ve bunlarin yalnizca 9'unun sayfasi
    # var -- geri kalan basliklarin GOVDESI YOK (kaynak yalnizca baslik
    # veriyor), o yuzden sayfa uretilmiyor ve uretilmemeli. Sadece bu
    # pencereden secilseydi "one cikan gelismeler" bolumu dort kalemde
    # kalirdi. Arsivdeki yayimlanmis haberler gercek sayfalar; onlari
    # katmaktan kacinmak icin bir sebep yok.
    onem_puanla(uretilecek, varlik_haritasi)
    an_yaz(uretilecek)

    # AI YORUMU HER HABERE YAZILIYOR, yalnizca haber sayfasina degil.
    #
    # Once yalnizca `haber.html` render'ina parametre olarak geciyordu.
    # Ama kartlar da yorumu gosteriyor artik (kartta analiz yok, yorum
    # var) ve gundem sayfasi ayri bir sablonda. Alani habere yazmak,
    # ayni degeri iki ayri yoldan gecirmekten guvenli.
    # TAKVIM BIR KEZ HESAPLANIYOR.
    #
    # Hem ana sayfa bolumu hem her haberin brifingi ayni listeyi
    # kullaniyor. Her haberde yeniden cagirmak, aga 200 kez cikmak ve
    # konsensus kaynagini hiz sinirina sokmak demekti.
    takvim_ondbellek = takvim_kutulari()

    ai_yorumlari = ai_yorum_oku()
    if ai_yorumlari:
        print(f"ai: {len(ai_yorumlari)} haberde yorum var")
    for h in uretilecek:
        m = ai_yorumlari.get(h.get("adres", ""), "")
        h["ai_yorum"] = m
        h["ai_yorum_kart"] = kart_yorumu(m) if m else ""
        h["ozet_kart"] = kart_yorumu(h.get("ozet", ""))
        # UCUNCU SECENEK -- kart bos kalmasin.
        # Olculdu: "Piyasa etkisi olanlar" bolumundeki 35 kartin
        # 12'sinde ne AI yorumu ne kaynak ozeti vardi; okur yalnizca
        # basligi goruyordu. `neden_onemli` sitenin KENDI
        # degerlendirmesi ve modele hic gonderilmiyor
        # (bkz. test_uret_ai_yorum.py), yani haberi baska cumlelerle
        # tekrar etme riski tasimiyor.
        h["neden_kart"] = kart_yorumu(h.get("neden_onemli", ""))

    # AYNI KATEGORI ACIKLAMASI TEKRARLANIYOR -- BILINEN SONUC.
    #
    # OLCULDU (2026-10-04, uretilen `/gundem/`):
    #
    #     "Bu neden kritik?"   26 kutu,  1 FARKLI metin
    #     "Netaris yorumu"     19 kutu, 19 FARKLI metin
    #
    # `neden_onemli` haberin kendisinden degil KATEGORISINDEN
    # tureniyor, dolayisiyla ayni kategorideki her kart kelimesi
    # kelimesine ayni iki cumleyi tasiyor.
    #
    # TEKRARI KESMEYI DENEDIM, GERI ALDIM. Tekrari susturunca 27 kart
    # TAMAMEN BOS kaldi ve `test_kart_metni.py` kirmizi yandi. O
    # dosyanin gerekcesi 2026-08-23'te OLCULEREK yazilmis: 35 kartin
    # 12'si bostu ve "bolumun adi 'piyasa etkisi olanlar' iken kart o
    # etkiye dair tek kelime etmiyordu". Yani bos kart, tekrardan
    # once gelen ve daha agir basan bir kusur olarak zaten tartilmis.
    #
    # Bu 27 kartta ucuncu secenek de yok: `ozet_kart` dagilimi 0
    # gosteriyor, yani kaynagin ozeti de bos. Secim gercekten "ayni
    # aciklama" ile "hicbir sey" arasinda.
    #
    # KAYDA GECIRILIYOR, KUSUR OLARAK ISARETLENMIYOR. Kutu zaten
    # "Bu neden kritik?" diye etiketli -- haberin kendi analizi diye
    # SUNULMUYOR, kategorinin aktarim mekanizmasini anlatiyor. Depodaki
    # kural ("haberi farkli cumlelerle tekrar etmek analiz sayilmaz")
    # modelin URETTIGI yoruma bakar; bu metin modele hic gonderilmiyor
    # (bkz. `test_uret_ai_yorum.py`).
    #
    # GERCEKTEN onemli olan yer korunuyor: `site/test_kart_tekrari.py`
    # "Netaris yorumu" kutusunun ayni sayfada tekrar etmemesini
    # zorluyor -- orasi habere OZEL olmayi vaat eden tek kutu.
    #
    # Asil cozum bu katmanda degil: `neden_onemli` habere ozel hale
    # gelirse tekrar kendiliginden biter.

    # HAM AKIS DA PUANLANIYOR -- SON DAKIKA BUNA BAGLI.
    #
    # OLCULDU: `onem_puanla` yalnizca `uretilecek` uzerinde
    # calisiyordu; `gundem["haberler"]` ham dosyadan geliyor ve
    # HICBIRINDE `katman` yoktu. Asagidaki suzgec `katman == "kritik"`
    # ariyor, yani son dakika seridi HICBIR ZAMAN dolamiyordu.
    #
    # Daha once "su an kritik haber yok" diye yorumlamistim; yanlisti.
    # Sifir olmasinin sebebi kritik haber olmamasi degil, HICBIR
    # HABERE KATMAN ATANMAMASIYDI. Bos bir sonuc, dogru calisan bir
    # suzgec gibi gorunuyordu.
    #
    # Ham akis AYRI puanlaniyor cunku `uretilecek`ten farkli: sayfasi
    # olmayan basliklari da iceriyor ve son dakika tam olarak onlari
    # da gostermeli -- merkez bankasi karari sayfa uretilmeden once de
    # son dakikadir.
    onem_puanla(gundem.get("haberler", []), varlik_haritasi)

    # SON DAKIKA ARTIK BIR SECIM.
    #
    # Once "en yeni 12 haber" idi ve sonuc her haberin son dakika gibi
    # gorunmesiydi -- Goldman raporu ile TCMB faiz karari ayni seritte,
    # ayni renkte. Etiket her seye yapisinca hicbir seye yapismaz.
    # Artik yalnizca KRITIK katman giriyor; hicbiri yoksa serit
    # BASILMIYOR (bkz. temel.html).
    son_dakika = son_dakika_sec(gundem.get("haberler", []))

    # VARLIK SURUMU -- ONBELLEK KIRICI.
    #
    # OLCULDU: `stil.css` surumsuz baglaniyordu. Tarayici bir kez
    # indirdikten sonra dosya degisse de yenisini ISTEMIYOR; kullanici
    # her degisiklikte elle sert yenileme yapmak zorunda kaliyordu.
    # Dort tur boyunca "degisen bir sey yok" denmesinin sebebi buydu --
    # degisiklik yayimlanmisti, tarayiciya ULASMIYORDU.
    #
    # Bu bir kullanici isi olmamali. Adrese icerigin OZETI ekleniyor:
    # dosya degisince adres degisiyor, tarayici yeniden indiriyor.
    # Degismediginde adres de ayni kaliyor, yani onbellek KORUNUYOR --
    # her kurulumda yeniden indirme olmuyor.
    def _surum(*yollar) -> str:
        h = hashlib.sha1()
        for y in yollar:
            try:
                h.update(pathlib.Path(y).read_bytes())
            except OSError:
                pass
        return h.hexdigest()[:8]

    css_surum = _surum(STATIK / "stil.css")

    # YAZI TIPI SURUMU AYRI TUTULUYOR.
    #
    # `stil.css` gunde birkac kez degisebiliyor; yazi tipi dosyalari
    # neredeyse hic degismiyor. Ikisi ayni damgayi paylassaydi her CSS
    # degisikliginde okur 104 KB yazi tipini YENIDEN indirirdi --
    # onbellegin tam da onlemesi gereken sey.
    yuz_surum = _surum(*sorted(STATIK.glob("yuz/*.woff2")))
    js_surum = _surum(*sorted(STATIK.glob("*.js")))

    # CANLI FIYATI OLAN VARLIKLAR -- LISTE `canli.js`TEN OKUNUYOR.
    #
    # Analiz sayfasindaki canli fiyat kutusu yalnizca bu kodlar icin
    # basiliyor. Listeyi sablona ELLE yazmak, `canli.js`teki
    # `KRAKEN_ADLARI` tablosunu ikinci kez yazmak olurdu -- bu depoda
    # en pahaliya mal olan kusur sinifi (bkz. tema paleti, ceviri
    # istemcisi: ayni gun iki kez bedeli odendi).
    #
    # NEDEN SADECE BASILMASI GEREKENLER: olculdu (2026-10-03), kutu
    # kosulsuz basildiginda 147 sayfada doluyor ama 292 "OLAY" ve 221
    # BIST kodu sayfasinda -- yani ~730 sayfada -- HIC dolmuyordu.
    # Olu isaretleme hem DOM agirligi hem de "neden burada?" sorusu.
    #
    # BIST BURAYA ASLA GIRMEZ: `canli.js` yalnizca kripto/emtia
    # cekiyor (Kraken). BIST verisi Borsa Istanbul dagitim lisansi
    # gerektiriyor ve o veri siteye hic girmiyor. Koruma yapisal --
    # liste kaynagi zaten BIST tasimiyor.
    _canli_js = (STATIK / "canli.js").read_text(encoding="utf-8")
    _tablo = re.search(r"var KRAKEN_ADLARI = \[(.*?)\];", _canli_js, re.S)
    canli_kodlar = (
        sorted(set(re.findall(r'kod:\s*"([^"]+)"', _tablo.group(1))))
        if _tablo else [])
    if not canli_kodlar:
        # SESSIZ ATLAMA YOK: liste okunamazsa kutu hic basilmaz ve
        # ozellik "kurulu ama gorunmuyor" halinde sessizce durur.
        print("  canli fiyat kodlari OKUNAMADI -- kutu basilmayacak")
    else:
        print(f"  canli fiyat: {', '.join(canli_kodlar)}")

    # UYGUN KONULAR -- haber sayfalari uretilmeden ONCE.
    #
    # Kirinti baglantisi bu kumeye bakiyor ve konu sayfalari da ayni
    # kumeden uretiliyor; ikisi yapisal olarak ayrisamiyor.
    _uygun_konu = uygun_konular(uretilecek)

    ortak = {
        # Kirinti hangi konuya baglanabilir -- bkz. `uygun_konular`.
        "konu_sayfalari": _uygun_konu,
        "konu_yolu": konu_yolu,
        "site": SITE,
        "css_surum": css_surum,
        "yuz_surum": yuz_surum,
        "js_surum": js_surum,
        # Analiz sayfasi kutuyu yalnizca bu kodlar icin basiyor.
        "canli_kodlar": canli_kodlar,
        "gostergeler": gostergeler,
        "gundem": gundem,
        "gundem_gorseller": gundem_gorseller,
        "kivilcimlar": kivilcimlar,
        "son_dakika": son_dakika,
        "menu": menu,
        "kaynak_adlari": KAYNAK_ADLARI,
        # BAYATLIK UYARISI ICIN. Karar TARAYICIDA veriliyor, burada
        # degil -- sebebi asagida (`temel.html`) ve ozeti su: hat
        # kilitlenince site YENIDEN KURULMUYOR, dolayisiyla kurulum
        # aninda hesaplanan bir "taze/bayat" bayragi sonsuza dek
        # "taze" kalirdi. Tam olarak 2026-09-14'te 13 gun suren
        # kilidin sinifi.
        "uretim_ani": URETIM_ANI,
        "bayat_esik_saat": BAYAT_UYARI_SAAT,
    }

    # ILGILI ANALIZ BAGLARI -- SITENIN AYIRT EDICI ICERIGI YALITIKTI.
    #
    # Olculdu (2026-09-24): 696 analiz sayfasinin her birinde `<main>`
    # icinde YALNIZCA 1-2 ic bag vardi (ortalama 1.9) ve ikisi de
    # hub'a gidiyordu: `/arastirmalar/` ve `/makro/`. Kiyas: haber
    # sayfalarinda ortalama 22 ic bag var.
    #
    # Somut sonuc: 40 sirketin iki ceyregi yayimlanmisti (80 sayfa) ve
    # HICBIRI otekine baglanmiyordu. ADESE'nin ikinci ceyregini okuyan
    # okur, birinci ceyrege gidemiyordu.
    #
    # YALNIZCA BILANCO ANALIZI -- `kod` ALANI TURE GORE BASKA SEY.
    #
    # `kod`, 696 kaydin hepsinde dolu ama anlami ayni degil:
    #   Bilanco Analizi -> gercek sirket kodu (ADESE), donem = ceyrek
    #   Teknik Gorunum  -> varlik kodu (ETH, PAXG), donem = TARIH
    #   Makro           -> SABIT yer tutucu ("OLAY", "MAKRO")
    #
    # Makro'da kod sabit oldugu icin "ayni kod" olcutu 309 alakasiz
    # olayi birbirine baglardi. Ayni yer tutucu bu depoda daha once de
    # yanlis eslesme uretti (bkz. `guncel_olanlar` ve `uret_olay.py`
    # cevresindeki notlar). Bu yuzden kapsam bilincli olarak dar.
    # TEKNIK GORUNUM DE DAHIL -- 2026-10-03.
    #
    # Kapsam basta yalnizca "Bilanço Analizi" idi ve gerekcesi
    # yukarida yazili: `kod` alaninin ANLAMI ture gore degisiyor ve
    # Makro'da SABIT bir yer tutucu ("OLAY", "MAKRO"), dolayisiyla
    # "ayni kod" olcutu 309 alakasiz olayi birbirine baglardi.
    #
    # AMA TEKNIK GORUNUM YAN HASARDI: onun `kod`u gercek bir varlik
    # kodu (BTC, ETH, PAXG) ve "ayni kod" olcutu orada TAM DOGRU
    # calisiyor. Dislanmasinin bir gerekcesi yoktu.
    #
    # Olculdu (2026-10-03): 1915 uretilen sayfanin 269'u YETIM --
    # hicbir sayfadan baglanti almiyor. 193'u `/analiz/` ve buyuk
    # bolumu gunluk teknik gorunumler (`btc-teknik-gorunum-2026-08-02`
    # ...). 76'si sitemap'te, yani arama motoru buluyor ama siteye
    # giren okur BULAMIYOR.
    #
    # `donem` teknik gorunumde TARIH oldugu icin esleme "ayni varligin
    # en yakin tarihleri" anlamina geliyor ve ogeler ZINCIR olusturuyor:
    # en yeni sayfadan geriye dogru yurunebiliyor. Hub gerekmiyor.
    #
    # MAKRO HALA DISARIDA: yer tutucu kodu degismedi.
    # GUNLUK MAKRO SERISI DE DAHIL -- AMA YALNIZCA `MAKRO` KODU.
    #
    # Ustteki gerekce "Makro'da `kod` sabit bir yer tutucu, o olcut
    # 300'den fazla alakasiz olayi birbirine baglardi" diyordu. Bu
    # `OLAY` icin DOGRU, `MAKRO` icin DEGIL -- olculdu (2026-10-03,
    # 771 analiz):
    #
    #   Makro toplam          357
    #   kod = "OLAY"          305   -> 305 AYRI gelisme (zincirlenmez)
    #   kod = "MAKRO"          52   -> hepsi TEK seri
    #   `sirket` alaninda 306 ayri deger var ve YALNIZCA BIRI
    #   tekrarliyor: "Küresel göstergeler", tam 52 kayit.
    #
    # Yani `MAKRO` bir yer tutucu degil, fiilen SERI KODU: gunluk
    # "Küresel göstergeler" analizlerini tam olarak tanimliyor ve
    # yanlis eslesme uretmesi IMKANSIZ.
    #
    # `OLAY` disarida kaliyor; onlar `olay_grubu.kimlik()` ile
    # gelismeye gore gruplaniyor (asagida).
    _ilgili_kaynak = [
        _x for _x in analizler
        if (_x.kategori in ("Bilanço Analizi", "Teknik Görünüm")
            or (_x.kategori == "Makro" and (_x.kod or "") == "MAKRO"))
        and (_x.kod or "").strip()
    ]
    # MAKRO ANALIZLER: AYNI GELISMEYE AIT OLANLAR.
    #
    # Olculdu (2026-09-29): 334 makro analizinin her birinde `<main>`
    # icinde 1-2 ic bag vardi. Bilanco analizleri icin kullanilan
    # "ayni sirket / ayni sektor" olcutu burada ISE YARAMIYOR: `kod`
    # alani makroda SABIT bir yer tutucu ("OLAY", "MAKRO"), yani o
    # olcut 300'den fazla alakasiz olayi birbirine baglardi.
    #
    # ONCE "ILISKI ANAHTARI YOK" DIYE ERTELEDIM -- YANLISTI.
    # Depoda zaten var: `olay_grubu.kimlik()` ULKE:TUR:DONEM biciminde
    # kaba bir kimlik uretiyor ("US:faiz:2026-09") ve haberler icin
    # sinanmis. Makro analizlerine uygulandiginda 15 grup olusuyor ve
    # gruplar ANLAMLI cikti (orneklendi): "US:faiz:2026-09" altinda
    # Fed kararinin kendisi, Goolsbee'nin aciklamasi, HSBC'nin faiz
    # patikasi ve emtia tepkisi -- hepsi tek gelisme.
    #
    # METIN ESLESTIRMESI KULLANILMADI: basliklardan benzerlik cikarmak
    # "alakasiz baglanti" uretir ve sablonun kendi kurali bunu
    # yasakliyor. Buradaki anahtar uydurma degil, deponun kendi
    # siniflandirmasi.
    try:
        # ICE AKTARMA BICIMI: `insa.py` `haber_botu` dizinini
        # DOGRUDAN sys.path'e koyuyor (bkz. dosya basi), yani paket
        # adi ONEK DEGIL. `from haber_botu.analiz import ...` burada
        # ModuleNotFoundError verir -- ilk yazimda tam bunu yaptim ve
        # try/except hatayi YUTTU: site sorunsuz kuruldu, blok hic
        # basilmadi. Yakalayan sey sinama degil, sonraki OLCUM oldu.
        from analiz import olay_grubu as _og                # noqa: PLC0415
    except Exception as _e:                               # pragma: no cover
        print(f"  olay bagi atlandi: {_e}")
        _og = None
    _olay_uyeleri: dict[str, list] = {}
    _olay_kimligi: dict[str, str] = {}
    if _og is not None:
        for _x in analizler:
            if _x.kategori != "Makro":
                continue
            _k = _og.kimlik(_x.baslik or "", "", _x.tarih or "")
            if not _k:
                continue
            _olay_kimligi[_x.slug] = _k
            _olay_uyeleri.setdefault(_k, []).append(_x)
        # SIRA BELIRLI (bkz. asagidaki ayni gerekce).
        for _v in _olay_uyeleri.values():
            _v.sort(key=lambda z: (z.tarih or "", z.slug), reverse=True)

    _sirket_donemleri: dict[str, list] = {}
    _sektor_akranlari: dict[tuple, list] = {}
    for _x in _ilgili_kaynak:
        _sirket_donemleri.setdefault(_x.kod, []).append(_x)
        if (_x.sektor or "").strip():
            _sektor_akranlari.setdefault((_x.sektor, _x.donem), []).append(_x)
    # SIRA BELIRLI: kurulum iki kez kosunca ayni ciktiyi vermeli.
    # Rastgele ya da sozluk sirasina birakilan bir liste, her kurulumda
    # degisen bir sayfa demek -- `lastmod` bosuna tazelenir.
    for _v in _sirket_donemleri.values():
        _v.sort(key=lambda z: z.donem, reverse=True)
    for _v in _sektor_akranlari.values():
        _v.sort(key=lambda z: z.kod)

    # Analizler
    for a in analizler:
        # Listeden elenmis surum: sayfasi duruyor ama dizine girmiyor
        # (bkz. temel.html'deki robots blogu).
        # `noindex` KARARI LISTEDEN AYRILDI.
        #
        # Once "listede yoksa noindex" deniyordu ve tek karar UC isi
        # birden yapiyordu: ana sayfa karisimi, hub icerigi ve dizine
        # girme. Ucu ayri sorular.
        #
        # Ana sayfada yer kisitli, o yuzden eleme orada DOGRU: eleme
        # kaldirilinca ilk 16 kartin 11 bilancosu 15 makro olaya
        # donuyor ve sitenin ayirt edici icerigi gomuluyor (olculdu).
        #
        # Dizine girmede ise yer kisiti YOK. Ozgun bir sayfayi
        # "listede yer kalmadi" diye dizinden cikarmak, kazanci olmayan
        # bir kayip.
        _eskimis = a.slug in _gecersiz_sluglar
        # Ayni sirketin OTEKI donemleri ve ayni sektorden AKRANLAR.
        # Ikisi de bos olabilir; sablon o zaman blogu hic basmiyor.
        # KAPSAM BURADA DA GENISLETILDI -- 2026-10-03.
        #
        # `_ilgili_kaynak` (yukarida) "Teknik Görünüm"u de alacak
        # sekilde genisletildi, AMA bu satirda IKINCI bir
        # `kategori == "Bilanço Analizi"` kapisi vardi ve degisiklik
        # hicbir sey yapmadi: yeniden kuruldu, yetim sayisi DUSMEDI.
        #
        # Ayni karari iki yerde tutmanin bedeli -- bu depoda en pahaliya
        # mal olan kusur sinifi. Ustelik biliniyordu: ilgili analiz
        # ilk yazilirken "kapsam genisletme mutasyonu YESIL kaldi
        # cunku kapsam IKI YERDE korunuyor" diye not dusulmustu.
        #
        # TEKNIK GORUNUMDE DONEM = TARIH, dolayisiyla liste 49 ogeye
        # kadar cikiyor. Tamamini basmak gezinme degil DOKUM olurdu;
        # tarihe EN YAKIN komsular aliniyor ve ogeler ZINCIR olusturuyor
        # -- en yeni sayfadan geriye dogru yurunebiliyor.
        #
        # Bilancoda sinir YOK cunku ceyrek sayisi az ve hepsi anlamli.
        if a.kategori == "Bilanço Analizi":
            _donemler = [
                _x for _x in _sirket_donemleri.get(a.kod, [])
                if _x.slug != a.slug
            ]
        elif (a.kategori == "Teknik Görünüm"
              or (a.kategori == "Makro" and (a.kod or "") == "MAKRO")):
            # IKISI DE GUNLUK SERI: donem = TARIH. Tarihe en yakin
            # komsular aliniyor ve ogeler ZINCIR olusturuyor -- en
            # yeni sayfadan geriye dogru yurunebiliyor.
            #
            # `MAKRO` kodu burada yer tutucu DEGIL, seri kodu:
            # olculdu, 52 kaydin hepsi "Küresel göstergeler".
            _donemler = sorted(
                (_x for _x in _sirket_donemleri.get(a.kod, [])
                 if _x.slug != a.slug),
                key=lambda z: (abs(_gun_farki(z.tarih, a.tarih)), z.slug),
            )[:ILGILI_AKRAN_SINIRI]
        else:
            _donemler = []
        _akranlar = [
            _x for _x in _sektor_akranlari.get((a.sektor, a.donem), [])
            if _x.kod != a.kod
        ][:ILGILI_AKRAN_SINIRI] if a.kategori == "Bilanço Analizi" else []
        # AYNI GELISME -- TARIHE EN YAKIN komsular.
        #
        # Grup 31 uyeli olabiliyor; listenin tamamini basmak gezinme
        # degil dokum olurdu. Yakinlik `tarih` uzerinden: ayni
        # gelismenin icinde okura en cok sey soyleyen, zamanda en
        # yakin olandir.
        _olay = _olay_kimligi.get(a.slug, "")
        _ayni_olay = []
        if _olay:
            _kardes = [_x for _x in _olay_uyeleri.get(_olay, [])
                       if _x.slug != a.slug]
            _kardes.sort(key=lambda z: (
                abs(_gun_farki(z.tarih, a.tarih)), z.slug))
            _ayni_olay = _kardes[:ILGILI_OLAY_SINIRI]
        yaz(
            f"{a.yol}index.html",
            ortam.get_template("analiz.html").render(
                **ortak, yol=a.yol, a=a, eskimis=_eskimis,
                donemler=_donemler, akranlar=_akranlar,
                ayni_olay=_ayni_olay,
                olay_basligi=(_og.grup_basligi(_olay)
                              if (_og and _olay) else ""),
                # Ozet baskalariyla paylasiliyorsa aciklama basliktan
                # baslasin -- bkz. `_paylasilan_ozet`.
                ozet_paylasilan=(a.ozet or "").strip() in _paylasilan_ozet),
        )
        # NOINDEX SAYFA SITE HARITASINA GIRMEZ.
        #
        # Olculdu (2026-08-28): 276 sayfa `noindex` tasiyordu AMA
        # haritada duruyordu -- haritanin %15'i. Iki isaret birbirinin
        # tersini soyluyordu: harita "bunu dizine ekle", sayfa "ekleme".
        #
        # Bedeli somut: Google bunu "Submitted URL marked noindex"
        # diye HATA olarak raporluyor ve her biri icin tarama butcesi
        # harciyor -- guncel sayfalarin tarandigi butceden.
        #
        # `guncel_olanlar` belgesi bu sorunu zaten adiyla aniyordu
        # ("arama motoruna yinelenen icerik sinyali gidiyor") ve
        # `noindex` onun cozumuydu; harita tarafi eksik kalmisti.
        #
        # SAYFA SILINMIYOR: adresi calisiyor, paylasilmis baglantilar
        # kirilmiyor, `follow` sayesinde baglantilari izleniyor.
        # Yalnizca "beni dizine ekle" cagrisi geri cekiliyor.
        if not _eskimis:
            yollar.append(a.yol)
            _lastmod[a.yol] = (a.tarih or "")[:10]

    # Kategori sayfalari. Menude bos sekme birakmamak icin YALNIZCA icerigi
    # olan kategoriler uretilir -- tiklayinca bos sayfa cikan bir menu,
    # eksik menuden kotudur.
    # ARASTIRMALAR MERKEZI icin toplaniyor.
    #
    # NEDEN VAR. Olculdu: 323 arastirma sayfasi uretiliyordu ve
    # HICBIRI menuden erisilemiyordu. Dort kategori dizini
    # (/bilancolar/, /makro/, /yorum/, /teknik/) uretiliyor ama
    # onlara giden bir bag yoktu -- yalnizca ana sayfadan ve
    # aramadan bulunabiliyorlardi.
    #
    # Uretilen icerigin en buyuk kismi gorunmezdi; sitenin asil
    # degeri olan sayfalar, varliklarindan haberi olmayan bir okurun
    # onune hic cikmiyordu.
    merkez = []

    for slug, baslik, kategori, aciklama in KATEGORILER:
        # HUB TAM ARSIV, ana sayfa karisimi DEGIL.
        #
        # Once burasi da `listelenen`den besleniyordu ve `/makro/`
        # 208 olaydan YALNIZCA BIRINI gosteriyordu. Olculdu: elenen
        # 380 analizin 380'ine site icinden hic baglanti yok -- yani
        # o sayfalara yalnizca adresi bilen gidebiliyordu.
        #
        # Kategori sayfasi tam olarak bunun icin var: ana sayfa
        # secer, hub arsivler. Gecersiz kilinmis olanlar yine disarida
        # -- onlarin yerini daha yeni surum aldi.
        secilen = [a for a in analizler
                   if a.kategori == kategori
                   and a.slug not in _gecersiz_sluglar]
        if not secilen:
            continue
        # Bos kategori merkeze de girmiyor: tiklayinca bos sayfa cikan
        # bir kart, o kartin hic olmamasindan kotudur.
        merkez.append({
            "slug": slug, "baslik": baslik, "aciklama": aciklama,
            "adet": len(secilen),
            "son": [{"baslik": a.baslik, "tarih": a.tarih_tr}
                    for a in secilen[:3]],
            # Sekmeli listede suzgec anahtari. Slug kullaniliyor cunku
            # zaten benzersiz ve adreste de o geciyor.
            "kod": slug,
        })
        yol_k = f"/{slug}/"
        # Hub, listesindeki en yeni yaziyla birlikte degisiyor.
        # `secilen` yeniden eskiye sirali.
        lastmod_kur(_lastmod, yol_k, secilen[0].tarih if secilen else "")
        yaz(
            f"{yol_k}index.html",
            ortam.get_template("kategori.html").render(
                # LISTE KIRPILIYOR, TOPLAM AYRI GECIYOR.
                #
                # Sablon "474 arastirmadan 40 tanesi yukarida" diye
                # yaziyor ve o sayiyi listenin UZUNLUGUNDAN okuyordu.
                # Liste kirpildigi an o cumle sessizce yanlis olurdu:
                # okur 240 goruyor, sayfa "240 arastirmadan" diyor ve
                # geri kalan 234 analiz hic anilmiyor.
                **ortak, yol=yol_k,
                analizler=secilen[:KATEGORI_LISTE_SINIRI],
                analiz_toplam=len(secilen),
                arsiv_yolu=(f"{yol_k}arsiv/"
                            if len(secilen) > KATEGORI_LISTE_SINIRI else ""),
                kategori_baslik=baslik, kategori_aciklama=aciklama,
                kategori_notu=KATEGORI_NOTU.get(slug, ""),
                # SEKTOR SEKMELERI -- yalnizca ANLAMLI oldugu yerde.
                #
                # `/bilancolar/` 182 kart ve on sektor tasiyor; orada
                # sekme okurun aradigini bulmasini sagliyor. `/makro/`
                # iki, `/yorum/` bir kart tasiyor -- orada sekme seridi
                # icerikten uzun olur ve secenek sunuyormus gibi
                # gorunup hicbir sey secmez.
                #
                # Esik: en az iki sektor VE en az sekiz kart.
                sektorler=_sektor_sekmeleri(secilen),
                # EKONOMIK TAKVIM /makro/ ICINDE, TAM HALIYLE.
                #
                # Ana sayfada tek kalem duruyor ve "Tüm takvim →" buraya
                # geliyordu -- ama burada takvim YOKTU. Bag okuru
                # takvimin olmadigi bir sayfaya goturuyordu.
                #
                # Yalnizca /makro/ aliyor: takvim makro veri
                # aciklamalarindan olusuyor ve bilanco ya da teknik
                # sayfasinda yeri yok.
                takvim=(takvim_ondbellek if slug == "makro" else None),
            ),
        )
        yollar.append(yol_k)
        # KATEGORI ARSIVI -- SINIRIN OTESINE GIDEN TEK YOL.
        #
        # Ayni duzenek `/konu/<konu>/arsiv/` icin 2026-10-06'da
        # kurulmustu ve gerekcesi orada yazili. Buraya YENI bir fikir
        # getirilmiyor; calisan desen eksik kaldigi yere tasiniyor.
        #
        # ARSIV KIRPMA DEGIL. Bu depoda kategori arsivini KIRPMAK bir
        # kez denendi (432 -> 288 satir) ve `test_yetim_sayfa` 47
        # OKSUZ SAYFA bildirdi: kesilen satirlarin bir kismina baska
        # hicbir yerden baglanti kalmamisti. Burada hicbir analiz
        # listeden DUSMUYOR, yalnizca YER DEGISTIRIYOR.
        #
        # YALNIZCA SINIR ASILDIGINDA uretiliyor: asilmayan kategoride
        # arsiv, kategori sayfasinin birebir kopyasi olurdu.
        if len(secilen) > KATEGORI_LISTE_SINIRI:
            # ARSIV SAYFALANIYOR -- gerekcesi `ARSIV_SAYFA_BOYU`
            # uzerinde. `/makro/arsiv/` 2806 islenmis DOM ogesinde
            # ve 3400 sinirina 594 pay kalmisti.
            _k_ogeler = [{"_ay": arsiv_ay_etiketi(_a.tarih),
                          "tarih": _a.tarih, "baslik": _a.baslik,
                          "yol": _a.yol, "gorunur": _a.tarih_tr}
                         for _a in secilen]
            _k_sayfalar = arsiv_sayfalari(_k_ogeler, "analizler")
            _k_kok = f"{yol_k}arsiv/"
            for _no, _k_aylar in enumerate(_k_sayfalar, 1):
                _ka = arsiv_yolu(_k_kok, _no)
                yaz(
                    f"{_ka}index.html",
                    ortam.get_template("kategori_arsiv.html").render(
                        # `arama_disi`: ilk 240 oge kategori
                        # sayfasiyla ayni. Robots karari
                        # `temel.html`de, harita karari
                        # `haritaya_girer` icinde -- ikisi de
                        # sayfanin KENDI etiketine bakiyor, yani
                        # celiski olusmaz.
                        **ortak, yol=_ka, arama_disi=True,
                        kategori_baslik=baslik,
                        kategori_aciklama=aciklama,
                        kategori_yolu=yol_k,
                        analiz_toplam=len(secilen),
                        aylar=_k_aylar,
                        sayfa={
                            "no": _no, "adet": len(_k_sayfalar),
                            "onceki": (arsiv_yolu(_k_kok, _no - 1)
                                       if _no > 1 else ""),
                            "sonraki": (arsiv_yolu(_k_kok, _no + 1)
                                        if _no < len(_k_sayfalar) else ""),
                            "hepsi": [
                                {"no": _i,
                                 "yol": arsiv_yolu(_k_kok, _i),
                                 "simdiki": _i == _no}
                                for _i in range(1, len(_k_sayfalar) + 1)],
                        }),
                )
                yollar.append(_ka)

    # Arastirmalar merkezi -- dort kategoriye tek kapi.
    if merkez:
        # LISTE BURADA KIRPILIYOR, SABLONDA DEGIL.
        #
        # Gerekcesi ve olcum tablosu `ARASTIRMA_SATIR_SINIRI`
        # uzerinde yazili. Kirpmanin Python'da olmasinin iki sebebi
        # var: sinanabiliyor, ve sayfada GORUNEN kume tek bir
        # degisken -- yapisal veri (JSON-LD), kartlar, arsiv
        # satirlari ve sekme sayaclari hepsi ayni kumeden besleniyor.
        # Sablon icinde dilimlenseydi JSON-LD butun listeyi sayip
        # sayfanin GOSTERMEDIGI kalemleri bildirecekti -- sablonun
        # kendi yorumu ("liste sayfada goruneni anlatiyor") yanlisa
        # donerdi.
        _hub_hepsi = [
            a for a in listelenen
            if any(a.kategori == k for _s, _b, k, _a in KATEGORILER)
        ]
        _hub_gorunur = _hub_hepsi[
            : ARASTIRMA_KART_SINIRI + ARASTIRMA_SATIR_SINIRI]
        _hub_kodu = {k: s for s, _b, k, _a in KATEGORILER}
        # SEKME SAYACI SAYFADAKINI SAYIYOR.
        #
        # Badge'ler `merkez[*]["adet"]`den geliyordu: kategorinin
        # GERCEK toplami. Liste kirpildiktan sonra o sayi sayfada
        # olmayan kalemleri de sayardi -- suzgece basan okur
        # badge'de 240 gorup 38 kart bulurdu.
        _hub_say: dict[str, int] = {}
        for _a in _hub_gorunur:
            _k = _hub_kodu.get(_a.kategori, "")
            _hub_say[_k] = _hub_say.get(_k, 0) + 1
        yaz(
            "/arastirmalar/index.html",
            ortam.get_template("arastirmalar.html").render(
                **ortak, yol="/arastirmalar/", kategoriler=merkez,
                # SEKMELI TAM LISTE.
                # Sayfa yalnizca dort kategori KARTI gosteriyordu; okur
                # bir arastirmayi gormek icin once kategori secmek
                # zorundaydi. Tasarim taslaginda ise sayfa dogrudan
                # listeyi ve ustunde sekmeleri gosteriyor.
                #
                # Suzgec `akis_suzgec.js` ile ayni: butun kalemler
                # basiliyor ve secim CSS ile daraltiliyor. Betik
                # calismazsa liste TAM haliyle duruyor -- eksik ozellik,
                # bozuk sayfa degil.
                analizler=_hub_gorunur,
                kategori_kodu=_hub_kodu,
                kart_siniri=ARASTIRMA_KART_SINIRI,
                arastirma_toplam=len(_hub_hepsi),
                gorunur_say=_hub_say,
            ),
        )
        lastmod_kur(_lastmod, "/arastirmalar/",
                    listelenen[0].tarih if listelenen else "")
        yollar.append("/arastirmalar/")

    # OLAY SAYFALARI -- dagilmis bir gelismeyi tek yerde toplar.
    #
    # NEDEN: "Fed faiz karari" Agustos'ta DOKUZ ayri habere dagildi.
    # Okur akista onlari tek tek goruyor ve aralarindaki bagi kendisi
    # kurmak zorunda: hangisi once oldu, hangisi digerinin sonucu.
    #
    # Depodaki `olay` tablosu bu isi GORMUYOR: 102 olay, 101 haber --
    # yani 1'e 1. O tablonun anahtari baslik govdelerinin karmasi ve
    # kendi isini dogru yapiyor ("ayni yaziyi iki kez uretme").
    # Gruplama daha kaba bir kimlik istiyor: ulke + tur + donem.
    #
    # SAYFA UYDURMUYOR: her sey ya bir haber sayfasina ya da olculmus
    # bir seriye bagli. Olay hakkinda yeni bir iddia uretilmiyor.
    if _olay_grubu is not None:
        # AYNI GRUPLAMA, IKI KEZ HESAPLANMIYOR: harita yukarida
        # bellekten kuruldu ve sayfalar da ayni veriden uretiliyor.
        _gruplar = _olay_grubu.listeden(uretilecek)
        for _anahtar, _hab in sorted(_gruplar.items(),
                                     key=lambda x: -len(x[1])):
            _yol = f"/olay/{olay_slug(_anahtar)}/"
            _sirali = sorted(_hab, key=lambda h: h.get("tarih") or "")
            # Olay sayfasi, grubuna yeni haber girdikce degisiyor.
            lastmod_kur(_lastmod, _yol,
                        _sirali[-1].get("tarih") if _sirali else "")
            yaz(
                _yol + "index.html",
                ortam.get_template("olay.html").render(
                    **ortak, yol=_yol,
                    grup={
                        "baslik": _olay_grubu.grup_basligi(_anahtar),
                        "haberler": [
                            {**h, "gorunur": gun_etiketi(h.get("tarih", ""))}
                            for h in _sirali
                        ],
                        "ilk_tarih": gun_etiketi(
                            _sirali[0].get("tarih", "") if _sirali else ""),
                        "son_tarih": gun_etiketi(
                            _sirali[-1].get("tarih", "") if _sirali else ""),
                        "gostergeler": olay_gostergeleri(_anahtar),
                    },
                ),
            )
            yollar.append(_yol)
        if _gruplar:
            print(f"olay: {len(_gruplar)} sayfa")

    # Hakkimizda -- vizyon/misyon + yayin ilkeleri, kunye, gizlilik; capalarla
    if hakkimizda is not None:
        yaz(
            "/hakkimizda/index.html",
            ortam.get_template("hakkimizda.html").render(
                **ortak, yol="/hakkimizda/", h=hakkimizda
            ),
        )
        yollar.append("/hakkimizda/")

    # Bagimsiz sayfalar -- yayin ilkeleri, metodoloji, gizlilik,
    # iletisim. Her biri kendi adresinde: hem sayfalar okunabilir
    # kaliyor hem de disaridan dogrudan baglanti verilebiliyor.
    _duz_sayfalar = duz_sayfalar()
    for _s in _duz_sayfalar:
        yaz(
            f"/{_s.slug}/index.html",
            ortam.get_template("sayfa.html").render(
                **ortak, yol=f"/{_s.slug}/", s=_s
            ),
        )
        yollar.append(f"/{_s.slug}/")

    # Tasarim sistemi -- jetonlar `stil.css`ten OKUNUYOR.
    #
    # Sayfa bir AYNA, kopya degil. Elle yazilan bir tasarim sayfasi ilk
    # gun dogru olur, `--p-l` degistigi gun sessizce yanilticiya doner
    # ve ekip ondan okuyup yanlis degeri kullanir. Ayristirmak bu
    # ihtimali tamamen kapatiyor.
    import tasarim_jeton                                # noqa: PLC0415
    yaz(
        "/tasarim/index.html",
        ortam.get_template("tasarim.html").render(
            **ortak, yol="/tasarim/",
            jetonlar=tasarim_jeton.jetonlar(),
            renkler=tasarim_jeton.renkler(),
            o=tasarim_jeton.olculer(),
        ),
    )
    yollar.append("/tasarim/")

    # Gundem -- resmi kurum duyurulari
    # MOBIL BESLEMESI ICIN VARLIK KAYITLARI.
    #
    # TANIM BLOGUN DISINDA: varlik sayfalari
    # `if gundem.get("haberler")` icinde uretiliyor ama besleme
    # cagrisi o blogun DISINDA. Tanim iceride kalsaydi, haber
    # olmayan bir kosuda `NameError` ile INSANIN TAMAMI coKERDI --
    # ve bu yalnizca gundem bos oldugunda, yani en kotu anda
    # ortaya cikardi.
    _varlik_beslemesi: list = []

    if gundem.get("haberler"):
        # Adres atamasi, arsiv ve varlik indeksi YUKARIDA yapildi --
        # `ortak` sozlugu (son dakika seridi) onlara bagli ve o sozluk
        # analiz sayfalarindan da once kuruluyor.

        # AI yorumlari DEPODAN okunuyor, burada uretilmiyor.
        # Site kurulumu modele bagimli olmamali: kota bittiginde ya da
        # uc coktugunde site yine kurulmali, yalnizca o bolum basilmasin.
        # VARLIK SAYFALARI URETILIYOR AMA DIZIN YOK.
        #
        # Ikisi ayri karar. "Konular" diye gezilebilir bir bolum
        # istenmiyordu -- site haber ve cozumleme yayimliyor, konu
        # dizini degil; o yuzden `/varlik/` dizini ve menu girisi YOK.
        #
        # Ama tek tek sayfalar gerekiyor: "Bundan sonra izlenecekler"
        # listesindeki kalemlerin tiklaninca gidecegi bir yer olmali
        # ("PPK karari" -> PPK gecmisi). Hedefsiz baglanti veremeyiz.
        #
        # Sonuc: sayfalar var, kapisi yok. Okur onlara yalnizca izleme
        # listesinden ulasiyor.
        for v_yol in varlik_sayfalari(ortam, yaz, ortak, dizin_yaz=False,
                                      tarihler=_lastmod,
                                      besleme=_varlik_beslemesi):
            yollar.append(v_yol)
        varlik_sayfasi_olan = {
            y.strip("/").split("/")[-1].upper().replace("-", "_")
            for y in yollar if y.startswith("/varlik/")}

        # Fotograf dagitimi TEK SEFERDE, butun haberler goruldukten
        # sonra. Dongu icinde tek tek secmek carpismayi engelleyemiyor.
        foto_atamasi = (foto_dagit(uretilecek, varlik_haritasi, foto_kayit)
                        if _foto is not None else {})

        # DAGITIM SAYFASI OLMAYAN OGELERE DE UYGULANIYOR.
        #
        # Atama yalnizca sayfa uretilen haberlere yaziliyordu; canli
        # akistaki sayfasiz satirlar `uret_gundem`in ilk (hash'e dayali)
        # secimini tasimaya devam ediyordu. Olculdu: akisin 24 gorselli
        # satirinda 16 farkli gorsel vardi ve ikisi DORDER kez
        # goruluyordu -- hepsi tek ekranda.
        # "BU NEDEN KRITIK?" YALNIZCA HABERE OZELSE (kontrol raporu
        # 2026-12-20). Olculdu: 1.272 haber sayfasinda kutu 33 FARKLI
        # metinle basiliyordu; ayni jeopolitik paragrafi 507 sayfada
        # kelimesi kelimesine. Metin KONUDAN turuyor (bkz. asagidaki
        # 2026-10-04 notu). Kartlarda birakiliyor -- orada kaldirmak
        # karti BOS birakiyor ve o daha agir kusur. Sayfada ise baska
        # icerik var; tekrar eden paragraf yalnizca ince/tekrarli icerik.
        # Olcut: metin baska BIR haberde bile birebir geciyorsa ozel degil.
        from collections import Counter              # noqa: PLC0415
        _neden_sayim = Counter((h.get("neden_onemli") or "").strip()
                               for h in uretilecek)
        for h in uretilecek:
            f = foto_atamasi.get(h.get("adres", ""))
            if f is not None and not h.get("yorumlanir"):
                h["foto"], h["foto_atif"] = f.dosya, f.kisa_atif

        for h in uretilecek:
            if not h.get("yorumlanir"):
                continue
            h_yol = h["yol"]
            h_varliklar = varlik_haritasi.get(h["adres"], {}).get("varliklar")
            # FOTOGRAF VARLIGA GORE YENIDEN SECILIYOR.
            #
            # Ilk secim `uret_gundem`de yapiliyor ve orada yalnizca KONU
            # biliniyor -- varlik indeksi henuz calismamis. Sonuc: Hurmuz
            # Bogazi haberi ile Kuzey Kore fuzesi ayni "diplomacy
            # meeting" fotografini aliyordu; ikisi de jeopolitik ama ayni
            # gelisme degil.
            #
            # Burada varliklar belli. Varlik havuzu bos ya da tanimsizsa
            # KONU havuzuna dusuyor -- eksik eslesme, yanlis eslesmeden
            # iyidir.
            yeni_f = foto_atamasi.get(h.get("adres", ""))
            if yeni_f is not None:
                h["foto"] = yeni_f.dosya
                h["foto_atif"] = yeni_f.kisa_atif
            elif foto_atamasi:
                # ATAMA YOKSA ESKI FOTOGRAF DA GITMELI.
                #
                # Once yalnizca `if yeni_f is not None` vardi ve tekrar
                # tavani DEVREYE GIRMIYORDU: dagitim 602 atamayi
                # dusuruyor, ama dusen haber `gundem.json`'dan gelen
                # ESKI fotografini koruyordu. Olculdu -- tavan 4 iken
                # jeopolitik-12.jpg hala 38 sayfada duruyordu.
                #
                # Yani atamayi silmek yetmiyor; onceki degeri
                # TEMIZLEMEK gerekiyor. Yoksa "kaldirdim" diyen bir kod
                # hicbir sey kaldirmiyor.
                #
                # `elif foto_atamasi` kosulu onemli: dagitim hic
                # calismadiysa (foto kaydi yok) sozluk BOS gelir ve
                # burasi butun fotograflari silerdi.
                h["foto"] = h["foto_atif"] = ""
            # DOSYASI OLMAYAN GORSEL BASILMAZ.
            #
            # `gundem.json` fotografi haberin ILK secimiyle tasiyor. O
            # dosya sonradan silinmis olabilir -- editoryal suzgec
            # siklastiginda 49 gorsel havuzdan cikarildi ve iki haber
            # hala silinmis dosyaya isaret ediyordu. Sonuc: sayfada
            # KIRIK GORSEL, hicbir hata mesaji yok.
            if h.get("foto"):
                if not (STATIK / h["foto"].split("/statik/", 1)[-1]).exists():
                    h["foto"] = h["foto_atif"] = ""

            # URETILEN KAVRAM CIZIMI -- yalnizca fotograf YOKSA.
            #
            # `dosyasi` uretim YAPMIYOR, diskte hazir olani buluyor.
            # Uretim ayri bir adim (`gorsel_uret.py`) ve sebebi su:
            # uretilen gorsel YAYIMLANMADAN ONCE GORULMELI. Dosya
            # depoya girmeden burasi bos donuyor, yani hicbir cizim
            # goz onunden gecmeden sayfaya cikamiyor.
            if not h.get("foto") and gorsel_uret is not None:
                # ADRES VARYANT SECIMINI BESLIYOR.
                #
                # Olculdu: cizimlerin %69'u tek konudaydi (295 sayfanin
                # 205'i Jeopolitik) ve tek gorsel 205 sayfada
                # goruntuleniyordu -- fotografta 8'e cektigimiz tekrar,
                # cizimde tavansizdi.
                #
                # Adres degismedigi surece secim de degismiyor: sayfa
                # yeniden kuruldugunda gorsel oynamiyor.
                u = gorsel_uret.dosyasi(h.get("konu", ""),
                                        h.get("adres", ""))
                if u:
                    h["uretilen"] = u
                    h["uretilen_etiket"] = gorsel_uret.ETIKET

            # `dosya.kur` BIR KEZ: hem sablon hem kaynaklar ayni
            # nesneyi kullaniyor.
            h_dosya = (_dosya.kur(
                h["konu"], h.get("bolge", ""), h.get("tarih", ""),
                varliklar=([v["kod"] for v in h_varliklar]
                           if h_varliklar is not None else None),
                baslik=h.get("baslik_kaynak") or h.get("baslik", ""),
                # Ozeti olmayan haberde acilis cumlesi uretilsin:
                # aksi halde sayfada hicbir metin kalmiyor.
                ozetsiz=not (h.get("ozet") or "").strip())
                if _dosya else None)
            h_brifing = gosterge_brifingi(h, h_varliklar, takvim_ondbellek)

            # OKURUN DOGRULAYAMADIGI SAYI BASILMAZ.
            #
            # Yorumlar DONMUS, dosyalar CANLI. Yorum yazildiginda
            # sayfada duran bir bulgu, sonraki insada dosyadan cikmis
            # olabilir -- dosya her seferinde yeniden hesaplaniyor
            # (dogru davranis). Sonuc: yorum sayfada HICBIR YERDE
            # olmayan bir sayiyi aniyor ve okur onu kontrol edemiyor.
            #
            # Olculdu: 69 sayfanin 12'sinde boyle bir sayi vardi --
            # "issizlik orani %7,4", "onceki %32,11", "cari acik
            # 1.459 mn $". Hicbiri o sayfada basilmiyordu.
            #
            # Prompt'un 7. maddesi tam olarak bunu istiyor: bir veri
            # birden fazla yerde kullaniliyorsa hepsinde AYNI olmali.
            # Buradaki kural daha da temel: sayfada olmayan bir veri
            # yorumda da olmamali.
            if h.get("ai_yorum") and not _yorum_dogrulanabilir(
                    h["ai_yorum"], h, h_dosya):
                h["ai_yorum"] = h["ai_yorum_kart"] = ""
                _dogrulanamayan.append(h.get("baslik", "")[:60])

            # Seyir ONCE kuruluyor: "Bunu da okuyun" bolumu cizelgede
            # zaten gecen basliklari tekrar etmesin.
            h_seyir = dosya_cizelgesi(
                h, uretilecek,
                varlik_haritasi.get(h["adres"], {}).get("ilgili", []),
                gundem.get("guncelleme", ""), varlik_haritasi)
            # Cizelgeden AYIKLANMIS ilgili liste bir kez hesaplaniyor:
            # hem sablona gidiyor hem "Bunu da okuyun" icin haric
            # kumesini besliyor.
            h_ilgili = _ilgiliyi_ayikla(
                varlik_haritasi.get(h["adres"], {}).get("ilgili", []),
                h_seyir)
            yaz(
                f"{h_yol}index.html",
                ortam.get_template("haber.html").render(
                    **ortak, yol=h_yol, h=h,
                    neden_ozel=bool((h.get("neden_onemli") or "").strip())
                    and _neden_sayim[(h.get("neden_onemli") or "").strip()] == 1,
                    gorsel_svg=gundem_gorseller.get(h["adres"], ""),
                    desen_svg=gundem_desenler.get(h["adres"], ""),
                    olay=olay_haritasi.get(h.get("adres", "")),
                    yerel_kanal=_yerel_kanal(h, h_varliklar),
                    piyasa_kanali=_piyasa_kanali(h, h_varliklar),
                    ilgili=ilgili_gostergeler(h["konu"], gostergeler),
                    # Piyasa kutusu BOLGEYE duyarli: Turkiye enflasyon
                    # haberinde ABD tahvil getirisi degil, TUFE ve TCMB
                    # fonlama okunur.
                    piyasa=piyasa_kutusu.kutu(
                        h["konu"], gundem.get("guncelleme", ""),
                        # Turkiye panelindeki seriler kutuda TEKRARLANMAZ:
                        # ikisi ayni dort rakami gosteriyordu.
                        haric=_panel_kodlari(),
                        yerli=_dosya.turkiye_haberi(
                            h.get("bolge", ""),
                            ([v["kod"] for v in h_varliklar]
                             if h_varliklar is not None else None))
                        if _dosya else False),
                    # Turkiye bolumleri YALNIZCA Turkiye haberinde.
                    # Olcut `bolge` degil VARLIK INDEKSI: bolge, Turkce
                    # basligi varsayilan olarak TR sayiyor ve Turk
                    # kaynagin cevirdigi yabanci haber de TR oluyordu.
                    # `varliklar` None ise indeks calismamis demektir --
                    # o zaman dosya.py eski olcute duser.
                    dosya=h_dosya,
                    varliklar=h_varliklar or [],
                    # ARSIV ETIKETLERI -- SAYFASI OLAN VARLIKLAR.
                    #
                    # `varliklar` SAYFAYA GITMIYORDU: sablonda
                    # "VARLIK ETIKETLERI BASILMIYOR" diye yazili bir
                    # karar vardi. O kararin olculen bedeli (2026-10-06):
                    # 77 varlik sayfasinin 10'u hicbir yerden baglanti
                    # almiyor ve ONUNUN DE haberi var (EIA 8, SPK 5, SEC
                    # 2, Warsh 2, digerleri 1'er). Yani varlik sayfasi
                    # haberi gosteriyor, haber varligi gostermiyordu --
                    # TEK YONLU kenar.
                    #
                    # `insa.py` icinde bu durumun gerekcesi "hakkinda
                    # guncel haber olmayan varliklar baglanti almiyor"
                    # diye yaziliydi ve YANLISTI; duzeltilen sey once
                    # belge, sonra davranis.
                    #
                    # SUZGEC SART: sayfasi uretilmeyen koda etiket
                    # vermek 404 uretir. Kural `izleme_baglantilari`
                    # ile AYNI ve ayni kumeden besleniyor.
                    varlik_etiket=[
                        v for v in (varlik_haritasi.get(h["adres"], {})
                                    .get("etiket", h_varliklar) or [])
                        if v["kod"] in varlik_sayfasi_olan],
                    # CIZELGEDE OLAN BURADA TEKRARLANMIYOR.
                    #
                    # Iki bolum ayni kaynaktan besleniyor ve olculdu:
                    # dort haber HEM "Bu dosyanin seyri"nde HEM "Ayni
                    # dosyadaki gelismeler"de yaziyordu. Okur ayni
                    # basligi iki kez gorup "yeni bir sey mi" diye
                    # tikliyor ve ayni sayfaya donuyor.
                    #
                    # Cizelge ONCELIKLI: kronolojik baglam, duz bir
                    # listeden daha degerli.
                    ilgili_haberler=h_ilgili,
                    # Haberin uzerinden gecen gun. Sayfadaki gosterge ve
                    # piyasa kutulari BUGUNUN verisi; eski bir haberi
                    # bugunun sayilariyla cerceveleyip susmak, okura o
                    # sayilari haberin baglami gibi gostermek olurdu.
                    yas=gun_farki(h.get("tarih", ""),
                                  gundem.get("guncelleme", "")),
                    # Senaryo bolumu yalnizca kritik haberlerde
                    senaryo_acik=senaryoya_acik(h, h_varliklar),
                    # HABERIN KENDI ALANINDAN, sozlukten DEGIL.
                    #
                    # Burasi `ai_yorumlari.get(...)` idi, yani depodan
                    # dogrudan okuyordu. Sonuc: `h["ai_yorum"]` uzerinde
                    # yapilan her duzeltme sayfaya HIC yansimiyordu --
                    # dogrulanamayan yorumlari dusuren kontrol calisti,
                    # "10 yorum basilmadi" diye yazdi ve sayfalarda
                    # hicbir sey degismedi. Sessiz etkisizlik.
                    ai_yorum=h.get("ai_yorum", ""),
                    etki=etki_alanlari(h, h_varliklar),
                    # Haberin KENDI yapisal baglari -- konu tablosundan
                    # degil, metinden cikan varliklardan.
                    duzenek=duzenek(h_varliklar),
                    # KAYNAKLAR: sayfanin O AN kullandigi kaynaklar,
                    # sabit bir liste degil.
                    kaynaklar=kaynaklar(h, h_dosya, h_brifing),
                    # Bekleyis haberinde "ilk bakis" yerine gosterge
                    # brifingi: bu veri nedir, neyi etkiler, beklenti ne.
                    brifing=h_brifing,
                    # Makale sonu: okur bosluga dusmesin.
                    # "BUNU DA OKUYUN" SAYFADAKI HER SEYI HARIC TUTUYOR.
                    #
                    # Once yalnizca cizelge haric tutuluyordu ve olculdu:
                    # 139 sayfada ayni haber HEM "Ayni dosyadaki
                    # gelismeler"de HEM konu blogunda yaziyordu.
                    #
                    # Sayfadaki her liste bir oncekini gormeli; yoksa
                    # asagi indikce ayni basliklar tekrarliyor ve okur
                    # "yeni bir sey mi" diye tiklayip ayni sayfaya
                    # donuyor.
                    ayni_konu=ayni_konu_haberleri(
                        h, uretilecek,
                        _seyir_adresleri(h_seyir)
                        | {x.get("yol") for x in h_ilgili if x.get("yol")}),
                    ilgili_analiz=ilgili_analizler(
                        h, listelenen, _seyir_basliklari(h_seyir)),
                    # DOSYA: haberin ait oldugu gelisme zincirinin seyri.
                    # Haber tek seferlik bir icerik degil, bir zincirin
                    # halkasi -- cizelge o halkanin yerini gosteriyor.
                    dosya_seyri=h_seyir,
                    # Izleme kalemleri tiklanabilir: hedef varlik arsivi
                    # BOLGEYE GORE SUZULUYOR.
                    #
                    # Burasi `IZLENECEKLER` sozlugunu DOGRUDAN okuyordu,
                    # yani `dosya.kur()` icindeki suzgeci atliyordu.
                    # Olculdu: suzgeci `kur()` icine koydum, sinamada
                    # calisti, ama sayfadaki sayi HIC DEGISMEDI -- 57
                    # yabanci konulu sayfada Turkiye kalemleri duruyordu
                    # ("ABD cekirdek PCE" sayfasinda "Bir sonraki TUFE
                    # aciklamasi").
                    #
                    # Ders: bir sozluk iki yerden okunuyorsa, suzgeci
                    # birine koymak obur yolu KAPATMIYOR. Once
                    # "duzelttim" sanmistim; sayfayi olcmeseydim oyle
                    # rapor edecektim.
                    izleme=izleme_baglantilari(
                        (_dosya._izlenecekleri_suz(
                            _dosya.IZLENECEKLER.get(h.get("konu", ""), ()),
                            h.get("bolge", ""))
                         if _dosya else ()), varlik_sayfasi_olan),
                    # YABANCI HABERDE KENDI TAKIP LISTESI -- GEREKCELI.
                    #
                    # Bolge suzgeci yerli kalemleri cikarinca geriye cok
                    # az sey kaliyordu: "Para politikasi" konulu bir Fed
                    # haberinde TEK kalem ("ABD 10 yillik"). Suzgec
                    # dogruydu, sonuc yetersizdi.
                    #
                    # Gerekce SART: "US10Y'yi izleyin" okura bir sey
                    # soylemiyor, NEDEN izlendigi soyluyor.
                    dunya_izleme=_dunya_izleme(h),
                ),
            )
            yollar.append(h_yol)
            _lastmod[h_yol] = (h.get("tarih") or "")[:10]
            # HABER HARITASI ICIN: yola gore SON yazilan kayit.
            #
            # Olculdu (2026-09-16): 247 haberin 89'unda (%36) besleme
            # listesindeki tarih, sayfanin kendi tarihinden FARKLIYDI.
            # Sebep: tekrarlayan gunluk basliklar ("Borsa gune dususle
            # basladi", "Akaryakit fiyatlarinda son durum") her
            # seferinde AYNI slug'i uretiyor. Iki farkli haber ayni
            # yola yaziliyor, dosyayi SON yazan kazaniyor -- ama
            # beslemeye IKISI de giriyor.
            #
            # Sozluk yola gore yazdigi icin son yazan burada da
            # kazaniyor: harita dosyanin GERCEGINI bildiriyor.
            # Yanlis tarih bildiren bir haber haritasini Google bastan
            # guvenilmez sayiyor, yani "yaklasik dogru" yetmez.
            _haber_kaydi[h_yol] = ((h.get("tarih") or "")[:10],
                                   h.get("baslik") or "",
                                   h.get("konu") or "")
            # RSS ICIN: yayimlanan haber de beslemeye giriyor.
            _rss_haber.append((
                (h.get("tarih") or "")[:10],
                h.get("baslik") or "",
                h.get("ozet") or h.get("neden_onemli") or "",
                h_yol,
                # DAMGA: `an_yaz` bu noktadan once kosuyor.
                h.get("an") or "",
            ))


        yaz(
            "/gundem/index.html",
            ortam.get_template("gundem.html").render(**ortak, yol="/gundem/"),
        )
        # Gundem, akisina yeni haber girdikce degisiyor. `_rss_haber`
        # ilk ogesi (tarih) ile dolu ve bu noktada butun yayimlanan
        # haberleri tasiyor.
        if _rss_haber:
            lastmod_kur(_lastmod, "/gundem/", max(x[0] for x in _rss_haber))
        yollar.append("/gundem/")

    # Uyelik sayfalari.
    #
    # Uculu de BOS KABUK olarak uretiliyor: icerik oturuma bagli ve
    # `cikti/` altindaki her dosya herkese acik. Uyeye ozel veriyi statik
    # HTML'e yazmak, o veriyi yayimlamak olurdu. Icerik `/api/...`ten
    # geliyor, Worker oturumu cerezle dogruluyor.
    for slug, ad, sayfa_baslik, sayfa_aciklama in UYELIK_SAYFALARI:
        yol_u = f"/{slug}/"
        yaz(
            f"{yol_u}index.html",
            ortam.get_template("uyelik.html").render(
                **ortak, yol=yol_u, sayfa=ad,
                sayfa_baslik=sayfa_baslik, sayfa_aciklama=sayfa_aciklama,
                # Site haritasina konmuyorlardi ama etiket `index`
                # basiyordu -- niyet belgeliydi, uygulanmamisti.
                arama_disi=True,
            ),
        )
        # Arama motoruna kapali sayfalar site haritasina GIRMEZ; `yollar`
        # listesine eklenmemesi bilincli.

    # Ana sayfa EN SONDA uretilir.
    #
    # Sebebi: haber seridi yalnizca kendi sayfasi OLAN haberleri listeliyor
    # ve o adresler yukaridaki dongude olusuyor. Ana sayfa once uretilirse
    # `h.yol` henuz bos olur, filtre hicbir haberi gecirmez ve serit
    # kabi bos basilir -- sayfada "Haberler" basligi gorunur ama alti
    # bostur. Bir kez oyle oldu; hata mesaji vermedigi icin ancak canli
    # sayfa incelenince fark edildi.
    # ONE CIKAN SECIMI BIR KEZ YAPILIYOR.
    #
    # Hem ana sayfa hem MOBIL BESLEMESI bu listeyi kullaniyor. Secim
    # iki yerde ayri yapilsaydi uygulama siteden FARKLI bir "gunun
    # onemli gelismesi" gosterebilirdi -- bu depoda "ayni seye iki
    # yerin karar vermesi" tam olarak boyle kusur uretti (ceyrek
    # sayisi iki yerde belirlenmisti ve 258 sayfanin 203'u iki ayri
    # donemi anlatiyordu).
    _bugun_iso = datetime.now().strftime("%Y-%m-%d")
    _one_cikanlar = one_cikan_birlestir(
        one_cikan_haberler([h for h in uretilecek if h.get("yol")],
                           _bugun_iso),
        bilanco_one_cikanlar(analizler, _bugun_iso))

    yaz(
        "/index.html",
        ortam.get_template("anasayfa.html").render(
            # ARASTIRMA SECIMI TURE GORE DENGELI.
            #
            # Olculdu: ana sayfadaki dokuz arastirmanin DOKUZU da
            # bilancoydu. Listede 144 bilanco, 3 teknik, 2 makro var;
            # tarihe gore siralayinca bilancolar digerlerini tamamen
            # bastiriyordu ve site yalnizca bilanco yayimliyor gibi
            # gorunuyordu.
            #
            # COKLUK ONEM DEMEK DEGIL: bir kategoride cok sayfa
            # uretiliyor olmasi o kategorinin okur icin daha onemli
            # oldugunu gostermez, yalnizca o hattin daha sik
            # kostugunu gosterir.
            **ortak, yol="/",
            analizler=anasayfa_secim.dengeli(listelenen, sinir=9),
            yorumlar=yorum_kartlari(listelenen),
            rakamlar=kunye_rakamlari(analizler),
            # Katman 2 -- SAYFASI OLAN haberler arasindan, puana gore
            # secilmis, tekrari elenmis. Arsiv de dahil (bkz. yukarida).
            # Katman 2'ye BILANCO da giriyor -- gerekcesi
            # `BILANCO_ONE_CIKAN` uzerinde yazili. Puanli haberlerin
            # onune GECMIYOR, kuyruk slotlarina yerlesiyor.
            one_cikanlar=_one_cikanlar,
            # Katman 1 -- ham akis, en yeni ustte, ELEME YOK
            akis=canli_akis(gundem.get("haberler", [])),
            # Piyasa ozetinin yerini alan AI yorum akisi
            ai_akis=ai_akisi(uretilecek),
            # Yaklasan veri aciklamalari + beklenti kutulari
            takvim=takvim_ondbellek,
        ),
    )

    # TOPLULUK. Ust menude baglantisi var, yani sayfa MUTLAKA
    # uretilmeli -- menude olup sayfasi olmayan bir baslik 404 demek.
    yaz(
        "/topluluk/index.html",
        ortam.get_template("topluluk.html").render(**ortak, yol="/topluluk/"),
    )
    yollar.append("/topluluk/")


    # Arama: dizin + sayfa
    yaz("/arama.json",
        arama_dizini(listelenen, uretilecek, _duz_sayfalar, hakkimizda))

    # MOBIL BESLEMESI -- ayni icerigin JSON temsili.
    #
    # YENI DOSYA YAZIYOR, HICBIR SEYI DEGISTIRMIYOR: tek bir HTML, tek
    # bir URL, tek bir mevcut dosya etkilenmiyor. Gerekce ve kurallar
    # `mobil_besleme.py` basinda; kurallarin her biri
    # `test_mobil_besleme.py` icinde mutasyonla sinaniyor.
    #
    # Besleme SITE HARITASINA GIRMEZ: makine icin, okur icin degil.
    # `yollar` listesine eklenmemesi bilincli.
    # BILANCO BESLEMESI -- RAKAM YORUMU BEKLEMIYOR.
    #
    # Olculdu (2026-11-22): ozette 384 sirketin olcumu var, 2026 3.
    # ceyrek sayfasi olan 341 ve mobil tarafta bilanco ekrani YOK.
    # Yani 43 sirketin rakami elimizdeyken hicbir yuzeyde
    # gorunmuyordu, 384'u ise uygulamada hic gorunmuyordu.
    #
    # Sebep yapisaldi: bilanco rakami yalnizca markdown sayfasinda
    # yayimlaniyor ve o sayfa AI yorumuna bagli ("YORUMSUZ SAYFA
    # YAYIMLANMIYOR"). Besleme rakami yorumdan ayiriyor.
    #
    # INSAYI DUSURMUYOR: her sey bir `try` icinde ve basarisizlikta
    # besleme BOS paketle uretiliyor (dizin + sayfa-1 yine yaziliyor,
    # toplam 0). Bilanco verisi okunamadi diye haber sitesinin
    # dagitimi durmaz.
    _bilanco_paketi: dict = {}
    try:
        import bilanco_besleme as _bb              # noqa: PLC0415
        _bilanco_ozet = json.loads(
            (pathlib.Path(__file__).resolve().parent.parent / "haber_botu"
             / "kaynak" / "sektor_ozet.json").read_text(encoding="utf-8"))
        _bilanco_sirket = json.loads(
            (pathlib.Path(__file__).resolve().parent.parent / "haber_botu"
             / "kaynak" / "sirketler.json").read_text(
                encoding="utf-8")).get("sirketler") or {}
        # SAYFA HARITASI URETILEN ANALIZLERDEN -- IKINCI BIR TARAMA YOK.
        #
        # `kategori` olcutu ureten tarafin sabitinden geliyor
        # (`sayfa_kodlari.BILANCO_KATEGORI`); burada dizge yazmak,
        # baslik degistigi gun butun baglantilarin sessizce
        # kaybolmasi olurdu.
        import sayfa_kodlari as _sk                # noqa: PLC0415
        # HARITA IKI KADEMELI: kod -> donem -> yol.
        #
        # Tek kademeliydi ve URETILEN beslemede olculdu
        # (2026-11-22): 379 bagin 316'si YANLIS DONEMI gosteriyordu.
        # Bir sirketin birden cok donem sayfasi var (A1CAP'in hem
        # 2026-2 hem 2026-3 sayfasi); sozluk kurulurken hangisi
        # sonra geldiyse o kaliyordu ve bag CALISIYORDU -- yalnizca
        # bir onceki ceyregi aciyordu.
        _bilanco_sayfalari: dict = {}
        for a in analizler:
            if a.kategori != _sk.BILANCO_KATEGORI or not a.kod:
                continue
            # (SITE YOLU, SLUG): uygulama kendi yonlendiricisi icin
            # slug'a ihtiyac duyuyor, site adresini kirparak
            # turetmek adres duzenini iki yere yazmak olurdu.
            _bilanco_sayfalari.setdefault(
                a.kod.upper(), {})[a.donem or ""] = (a.yol, a.slug)
        _bilanco_paketi = _bb.kur(_bilanco_ozet, _bilanco_sirket,
                                  sayfalar=_bilanco_sayfalari)
        print(f"bilanço beslemesi: {_bilanco_paketi.get('toplam', 0)} şirket, "
              f"{len(_bilanco_sayfalari)} sayfa bağı")
    except (OSError, ValueError, ImportError, AttributeError) as _e:
        print(f"bilanço beslemesi KURULAMADI: {type(_e).__name__}: {_e}")

    _besleme = mobil_besleme.uret(
        bilanco=_bilanco_paketi,
        analizler=listelenen,
        haberler=uretilecek,
        gostergeler=gostergeler,
        # LISANSSIZ SERI KUMESI BURADAN GECIYOR, beslemede yeniden
        # yazilmiyor -- tek kaynak `makro_uret_ucretsiz`.
        lisanssiz=LISANSSIZ_SERI,
        uretildi=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        one_cikan=_one_cikanlar,
        # EKONOMIK TAKVIM. Ayni onbellek ana sayfada da kullaniliyor
        # -- kalemler iki yerde AYRI hesaplanmiyor.
        takvim_kutulari=takvim_ondbellek,
        varliklar=_varlik_beslemesi,
        # SENARYO OLCUT LISTESI KAYNAGI: web formunun KENDISI.
        # Uygulamaya ucuncu bir kopya koymak yerine ayni sablon
        # okunuyor -- gerekce `mobil_besleme.senaryo_olcutleri`
        # yaninda yazili.
        # TURKCE KATLAMA TABLOSU: sitedeki tablonun KENDISI
        # tasiniyor. Uygulamaya ucuncu bir kopya yazmak, "hurmuz"
        # yazan okurun "Hürmüz"u bulamamasi riskini bir kat daha
        # buyutmek olurdu -- ve o kusur hicbir hata uretmiyor.
        katlama={chr(a): d for a, d in _SLUG_ESLEME.items()},
        uyelik_html=(SABLON / "uyelik.html").read_text(
            encoding="utf-8") if (SABLON / "uyelik.html").is_file()
        else "",
    )
    # TEMA BELIRTECLERI. Uygulama rengi `stil.css`ten okuyor, kendi
    # icine GOMMUYOR: palet iki yerde dururken biri duzelir, oteki
    # unutulur ve ayrilma hicbir hata uretmez -- yalnizca uygulama
    # ile site farkli gorunur. Gerekce `tema_belirtec.py` basinda.
    try:
        _besleme[f"{mobil_besleme.ONEK}/tema.json"] = tema_belirtec.besleme(
            STATIK / "stil.css")
    except OSError as _h:
        # Tema dosyasi okunamazsa besleme YINE yaziliyor; uygulama
        # kendi yedek paletiyle acilir. Sessiz gecmiyor.
        print(f"  UYARI mobil tema belirtecleri okunamadi: {_h}")

    for _yol, _nesne in _besleme.items():
        yaz(_yol, json.dumps(_nesne, ensure_ascii=False,
                             separators=(",", ":")))
    print(f"mobil beslemesi: {len(_besleme)} dosya "
          f"({mobil_besleme.ONEK}/)")
    yaz(
        "/ara/index.html",
        # `arama_disi`: robots karari `temel.html`de veriliyor. Bu
        # sayfa once kendi etiketini basiyordu ve sonuc CELISKILI iki
        # etiketti (bkz. `ara.html`in notu).
        ortam.get_template("ara.html").render(**ortak, yol="/ara/",
                                              arama_disi=True),
    )
    # ARAMA SAYFASI ADAY LISTESINDE KALIYOR; kararI `haritaya_girer`
    # veriyor. Sayfa `arama_disi=True` ile uretildigi icin `noindex`
    # tasiyor ve suzgec onu haritadan cikariyor.
    #
    # Adresi elle CIKARMIYORUZ: o zaman iki mekanizma ayni isi yapar
    # ve biri bozuldugunda otekI onu maskeler -- mutasyon sinamasi tam
    # bunu gosterdi. Karar TEK YERDE kalmali.
    yollar.append("/ara/")

    # 404 SAYFASI -- BOS DUVAR YERINE.
    #
    # Olculdu (2026-09-15): `/analiz/` SIFIR BAYT donuyordu. Yalniz o
    # da degil; sitede 404 sayfasi HIC YOKTU ve `wrangler.toml`
    # `not_found_handling = "none"` diyordu. Yani yanlis yazilmis her
    # adres, eskimis her paylasim, adresini kirpan her okur bembeyaz
    # bir sayfa goruyordu. `worker.js`teki not "normal 404 sayfasi
    # cikiyor" diyor -- hicbir zaman dogru olmamis bir varsayim.
    #
    # `/haber/` gibi GERCEK karsiligi olan kokler yonlendiriliyor
    # (worker.js). Karsiligi OLMAYANLAR icin dogru cevap 301 degil:
    # `/analiz/` diye bir liste sayfasi yok ve 579 sayfayi tek bir
    # hub kapsamiyor. Dogru cevap "yok" demek -- ama okura nereye
    # gidecegini soyleyerek.
    #
    # `/varlik/` BILEREK 404: dizin `dizin_yaz=False` ile basilmiyor.
    # Gerekcesi `varlik_sayfalari` icinde yazili -- ve orada duzeltildi:
    # okur o sayfalara agirlikla metin icindeki anmalardan gidiyor,
    # izleme listesinden degil (olculdu 2026-10-03: 76 varligin 19'u
    # izlemede, 67'si metinden baglanti aliyor).
    #
    # `yollar`a EKLENMIYOR: sebep `noindex` degil, gezilebilir bir
    # adres olmamasi. `haritaya_girer` `cikti/<yol>/index.html`
    # ariyor; `404.html` o kalibin disinda ve dosya bulunamayinca
    # "bilmiyorum" deyip True donuyor -- yani harita ONU ICERIRDI.
    yaz(
        "/404.html",
        ortam.get_template("bulunamadi.html").render(
            **ortak, yol="/404.html", arama_disi=True,
            # Kontrol raporu (2026-12-20): arama yapilmadan liste BOSTU.
            # Son haberler sunucuda basiliyor -- JS olmadan da gorunur.
            son_haberler=[
                {"yol": y, "tarih": t, "baslik": b}
                for y, (t, b, _k) in sorted(
                    _haber_kaydi.items(), key=lambda x: x[1][0],
                    reverse=True)[:8]]),
    )

    # Besleme ve arama motoru dosyalari
    yaz("/rss.xml", rss_uret(listelenen, _rss_haber))
    # ANA SAYFA, SITEDEKI EN YENI ICERIKLE BIRLIKTE DEGISIYOR.
    #
    # Burada, harita yazilmadan hemen once hesaplaniyor: o ana kadar
    # butun icerik tarihleri `_lastmod`a girmis oluyor. "Bugun" yazmak
    # kolay olurdu ama yanlis olurdu -- site gunde birkac kez
    # kuruluyor ve Google guvenilmez buldugu `lastmod`u bastan yok
    # sayiyor.
    if _lastmod:
        lastmod_kur(_lastmod, "/", max(_lastmod.values()))
    # KONU HUB'LARI -- bkz. `KONU_ESIGI`.
    #
    # `_haber_kaydi`den besleniyor: yola gore tekil ve dosyanin son
    # halini anlatiyor. Ikinci bir toplama, birinin degisip otekinin
    # degismemesi olurdu -- news haritasinda tam bu yasandi.
    try:
        import gundem_yorum as _gy                      # noqa: PLC0415
        _konu_baglam = dict(_gy.KONU_BAGLAMI)
    except Exception as _e:                             # pragma: no cover
        print(f"  konu sayfalari atlandi: {_e}")
        _konu_baglam = {}

    _konu_haber: dict = {}
    for _y, (_t, _b, _k) in _haber_kaydi.items():
        if _k and _t and _b and haritaya_girer(_y):
            _konu_haber.setdefault(_k, []).append((_t, _b, _y))

    _konu_yazilan = 0
    #: Uretilen butun beslemeler -- `/beslemeler/` ve OPML icin.
    #: TEK KAYNAK: sayfa ile paket ayri toplansaydi, birinin
    #: degisip otekinin degismemesi olurdu; bu depoda defalarca
    #: yasanan kusur tam olarak bu.
    _beslemeler: list[dict] = [{
        "ad": f"{SITE['ad']} — Tum akis",
        "yol": "/rss.xml",
        "sayfa": "/",
        "neden": "Haberler ve bilanco analizleri birlikte.",
        "sayi": 0,
    }]
    for _ad in sorted(_uygun_konu):
        _liste = _konu_haber.get(_ad) or []
        # Baglami OLMAYAN konuya sayfa acilmiyor: ustteki aciklama ve
        # aktarim kanallari o sozlukten geliyor ve onlarsiz sayfa
        # yalnizca bir baglanti listesi olurdu.
        if not _liste or _ad not in _konu_baglam:
            continue
        _liste.sort(key=lambda x: x[0], reverse=True)
        _neden, _kanallar = _konu_baglam[_ad]
        _ky = konu_yolu(_ad)
        yaz(
            f"{_ky}index.html",
            ortam.get_template("konu.html").render(
                **ortak, yol=_ky,
                konu={
                    "ad": _ad,
                    "neden": _neden,
                    "kanallar": list(_kanallar),
                    "toplam": len(_liste),
                    "arsiv": (f"{_ky}arsiv/"
                              if len(_liste) > KONU_LISTE_SINIRI else ""),
                    "haberler": [
                        {"tarih": _t, "baslik": _b, "yol": _y,
                         "gorunur": gun_etiketi(_t)}
                        for _t, _b, _y in _liste[:KONU_LISTE_SINIRI]
                    ],
                }),
        )
        # KONU ARSIVI -- SINIRIN OTESINE GIDEN TEK YOL.
        #
        # Olculdu (2026-10-06): uretilen 1984 sayfanin 86'si YETIM,
        # yani hicbir sayfadan ic baglanti almiyor. 76'si `/haber/`
        # ve 73'u Jeopolitik, 3'u Enerji -- liste sinirini asan IKI
        # konu. Siniri asmayan on bir konuda yetim YOK.
        #
        # Haber sayfasina baglanti dort yerden gelebiliyor: baska
        # haberin kenar seridi, varlik sayfasi, olay dosyasi, konu
        # sayfasi. Yetimlerin 66'sinin bagli varligi hic yoktu; konu
        # sayfasi dusunce geriye yol kalmiyordu.
        #
        # SINIR KALDIRILMIYOR -- gerekcesi (sayfa agirligi, LCP)
        # gecerli ve Jeopolitik'te 572 haber var. Eksik olan sinir
        # degil, otesine giden YOLDU.
        #
        # YALNIZCA SINIR ASILDIGINDA uretiliyor: asilmayan konuda
        # arsiv, konu sayfasinin birebir kopyasi olurdu.
        if len(_liste) > KONU_LISTE_SINIRI:
            # ARSIV SAYFALANIYOR -- SAYFA BOYU ICERIKTEN BAGIMSIZ.
            #
            # Gerekcesi ve olcumu `ARSIV_SAYFA_BOYU` uzerinde.
            # Kisaca: bu sayfa 2917 islenmis DOM ogesine ulasmisti,
            # sinir 3400 ve yayim hiziyla esige ~7 GUN kalmisti.
            _ogeler = [{"_ay": arsiv_ay_etiketi(_t), "tarih": _t,
                        "baslik": _b, "yol": _y,
                        "gorunur": gun_etiketi(_t)}
                       for _t, _b, _y in _liste]
            _sayfalar = arsiv_sayfalari(_ogeler, "haberler")
            _kok = f"{_ky}arsiv/"
            for _no, _aylar in enumerate(_sayfalar, 1):
                _ay = arsiv_yolu(_kok, _no)
                yaz(
                    f"{_ay}index.html",
                    ortam.get_template("konu_arsiv.html").render(
                        # `arama_disi`: ilk 80 oge konu sayfasiyla
                        # ayni. Robots karari `temel.html`de, harita
                        # karari `haritaya_girer` icinde -- ikisi de
                        # sayfanin KENDI etiketine bakiyor, yani
                        # celiski olusmaz.
                        **ortak, yol=_ay, arama_disi=True,
                        konu={
                            "ad": _ad, "neden": _neden, "yol": _ky,
                            "toplam": len(_liste),
                            "aylar": _aylar,
                        },
                        sayfa={
                            "no": _no, "adet": len(_sayfalar),
                            "onceki": (arsiv_yolu(_kok, _no - 1)
                                       if _no > 1 else ""),
                            "sonraki": (arsiv_yolu(_kok, _no + 1)
                                        if _no < len(_sayfalar) else ""),
                            "hepsi": [
                                {"no": _i,
                                 "yol": arsiv_yolu(_kok, _i),
                                 "simdiki": _i == _no}
                                for _i in range(1, len(_sayfalar) + 1)],
                        }),
                )
                yollar.append(_ay)
        # KONU BESLEMESI -- yalnizca bu konuyu izleyen okur icin.
        #
        # Sitede tek besleme vardi (`/rss.xml`) ve icine her sey
        # giriyordu. Yalnizca para politikasini izleyen bir okur,
        # jeopolitik ve sirket haberlerini de almak zorundaydi --
        # besleme okuyucusunda bu, aboneligi birakma sebebi.
        #
        # `rss_uret` KOPYALANMADI, parametrelendi: ayni isi yapan
        # ikinci bir uretec, bu depoda defalarca yasanan "iki kod
        # yolu ayni soruya iki cevap veriyor" kusuru olurdu.
        #
        # OZET VE DAMGA ICIN `_rss_haber` SUZULUYOR: konu
        # listesinde (`_liste`) yalnizca tarih/baslik/yol var;
        # besleme ogesi ozet ve saat damgasi da istiyor.
        _konu_ogeleri = [
            _r for _r in _rss_haber
            if (_haber_kaydi.get(_r[3]) or ("", "", ""))[2] == _ad
        ]
        if _konu_ogeleri:
            _besleme = f"{_ky}rss.xml"
            yaz(_besleme, rss_uret(
                [], _konu_ogeleri,
                kanal_ad=f"{SITE['ad']} — {_ad}",
                kanal_aciklama=_neden,
                besleme_yolu=_besleme))
            _beslemeler.append({
                "ad": f"{SITE['ad']} — {_ad}",
                "yol": _besleme,
                "sayfa": _ky,
                "neden": _neden,
                "sayi": min(len(_konu_ogeleri), RSS_OGE_SAYISI),
            })

        yollar.append(_ky)
        lastmod_kur(_lastmod, _ky, _liste[0][0])
        _konu_yazilan += 1
    if _konu_yazilan:
        print(f"{_konu_yazilan} konu sayfasi "
              f"({len(_konu_haber)} konudan, esik {KONU_ESIGI})")

    # BESLEMELERIN ADRES DEFTERI.
    #
    # Ana beslemenin oge sayisi burada OLCULUYOR, varsayilmiyor:
    # sayfada yazan sayi ile dosyanin icindeki ayrilirsa, sayfa
    # ilk gun dogru olup sessizce yanilticiya doner.
    _beslemeler[0]["sayi"] = min(
        len(listelenen) + len(_rss_haber), RSS_OGE_SAYISI)
    yaz("/beslemeler.opml", opml_uret(_beslemeler))

    # UC KATMANI KURALLARI -- Worker bunu okuyor.
    #
    # SESSIZ ATLAMA YOK. `_besleme` iceri alinamazsa (dosya basindaki
    # korumali `import`) dosya uretilmez ve Worker eski kurallarla
    # calismaya devam eder. Bugun tam bu bicimde bir kusur yasandi:
    # yanlis `import` bicimi `try/except` tarafindan yutuldu, blok hic
    # calismadi ve site YESIL kuruldu. O yuzden burada sebep
    # YAZDIRILIYOR -- sessizlik, calistigina dair kanit degil.
    # AD CAKISMASI -- `_besleme` BURADA MODUL DEGIL.
    #
    # Dosya basinda `import besleme as _besleme` var, ama bu fonksiyonun
    # ICINDE konu dongusu `_besleme = f"{_ky}rss.xml"` diye yaziyor.
    # Python bir ada fonksiyon govdesinde bir kez atama gorurse o adi
    # TUM govde boyunca YEREL sayar -- yani modul bu fonksiyonda hic
    # erisilebilir degil. Ilk yazimda `tel_kurallari_uret(_besleme)`
    # cagrildi ve inşa `'str' object has no attribute 'BESLEMELER'`
    # ile dustu.
    #
    # Ayni adin iki sey ifade etmesi, bu depoda tekrar eden kusur
    # sinifinin degisken adindaki hali. Cozum ayri bir ad.
    try:
        import besleme as _besleme_modulu    # noqa: PLC0415
    except Exception as _e:                  # noqa: BLE001
        # SESSIZ ATLAMA YOK: sebep yazdiriliyor. Bugun tam bu bicimde
        # bir kusur yasandi -- yanlis `import` bicimi `try/except`
        # tarafindan yutuldu, blok hic calismadi ve site YESIL
        # kuruldu. Sessizlik, calistigina dair kanit degil.
        print(f"  tel kurallari ATLANDI: {_e}")
    else:
        _tel = tel_kurallari_uret(_besleme_modulu)
        yaz("/tel-kurallari.json", _tel)
        print(f"  tel kurallari: {len(json.loads(_tel)['beslemeler'])} "
              f"akis beslemesi")
    yaz(
        "/beslemeler/index.html",
        ortam.get_template("beslemeler.html").render(
            **ortak, yol="/beslemeler/", beslemeler=_beslemeler),
    )
    yollar.append("/beslemeler/")

    yaz("/sitemap.xml", sitemap_uret(yollar, _lastmod))

    # GOOGLE NEWS HARITASI -- yalnizca TAZE olan.
    #
    # `_rss_haber`: (tarih, baslik, ozet, yol, ...). Ayni listeden
    # besleniyor cunku ikisi de "yayimlanmis haber" demek; ikinci bir
    # toplama, birinin degisip otekinin degismemesi olurdu.
    #
    # `haritaya_girer` suzgeci: dizine girmeyen bir sayfayi haber
    # haritasina koymak, Google'a birbirinin tersini soylemek olurdu.
    # `_rss_haber` DEGIL `_haber_kaydi`: ilki ayni yola iki kayit
    # tasiyabiliyor ve tarihi dosyayla uyusmayabiliyor (olculdu: %36).
    # Ikincisi yola gore tekil ve dosyanin son halini anlatiyor.
    _news = [(t, b, y) for y, (t, b, _k) in _haber_kaydi.items()
             if t and b and haritaya_girer(y)]
    yaz("/news-sitemap.xml", news_sitemap_uret(_news))

    # IKI HARITA DA BILDIRILIYOR. Sitemap index ACILMADI: 1.657 adres
    # tek dosyada ve sinir 50.000 -- bolmek icin sebep yok, bolmek
    # yalnizca bir dolayli katman eklerdi.
    yaz(
        "/robots.txt",
        f"User-agent: *\nAllow: /\n\n"
        f"Sitemap: {SITE['adres']}/sitemap.xml\n"
        f"Sitemap: {SITE['adres']}/news-sitemap.xml\n",
    )

    # ONBELLEK POLITIKASI.
    #
    # Olculdu: canli sayfa `Cache-Control: public, max-age=0,
    # must-revalidate` donuyordu -- Cloudflare'in statik varlik
    # varsayilani. Bu, HER istekte kaynaga geri donulmesi demek. Kendi
    # sunucumuz icin maliyeti kucuk ama DISARIDAN CEKENLER icin degil:
    # onbellege alamayan bir istemci (arama motoru onizlemesi, sosyal
    # medya kazicisi, yapay zeka erisim katmani) her seferinde tam
    # istek atiyor ve bir kismi bunu "cache miss" diye bildiriyor.
    #
    # HTML kisa omurlu ama ONBELLEKLENEBILIR olmali: 60 saniye taze,
    # sonrasinda `stale-while-revalidate` ile bayat kopya servis
    # edilirken arkada yenileniyor. Okur bekletilmiyor, kaynak
    # dovulmuyor.
    #
    # Varliklar surum damgali adresler tasiyor (`_surum`), yani icerik
    # degisince ADRES degisiyor. Adresi degisen dosya bir yil
    # onbellekte kalabilir -- `immutable` tam bunun icin.
    #
    # KURALLAR EKLENIYOR, EZMIYOR. Ilk denemede once `/*` sonra
    # `/statik/*` yazdim ve olcunce CSS su basligi donuyordu:
    #
    #   Cache-Control: public, max-age=60, stale-while-revalidate=600,
    #                  public, max-age=31536000, immutable
    #
    # Iki politika tek satirda birlesmis. `_headers` eslesen her
    # kurali EKLIYOR; ezmek icin onceki deger `! Basliginadi` ile
    # KALDIRILMALI. Yoksa istemci hangi omru uygulayacagini kendi
    # secer ve davranis tarayiciya gore degisir.
    # GUVENLIK BASLIKLARI.
    #
    # Olculdu (2026-09-15): canli yanitta bunlarin HICBIRI yoktu --
    # ne `nosniff`, ne `Referrer-Policy`, ne cerceve korumasi. Statik
    # bir blog icin kucuk bir eksik; UYELIK ve OTURUMU olan bir site
    # icin degil. `/giris/` ve `/panel/` cerez tasiyor.
    #
    # Neden bunlar, neden simdilik bu kadar:
    #
    # nosniff -- tarayici icerik turunu TAHMIN ETMESIN. Bu sitede
    #   `arama.json` gibi kullanici gormeden yuklenen dosyalar var.
    #
    # Referrer-Policy -- tam adres disariya SIZMASIN. Sayfalar
    #   TradingView parcaciklari tasiyor; kaynak adres ucuncu tarafa
    #   gidiyordu. `strict-origin-when-cross-origin` ayni kaynakta
    #   tam adresi koruyor, disariya yalnizca alan adini veriyor.
    #
    # X-Frame-Options -- baskasinin sayfasinda GIZLI CERCEVE icinde
    #   acilmayi engelliyor. Somut risk: uye, gormedigi bir panelde
    #   "Askiya al"a tiklatilabilir. `frame-ancestors` daha modern
    #   olani ama CSP acmak gerektiriyor; CSP bu sitede TradingView,
    #   Google ve etiket yoneticisi yuzunden DIKKATLI kurulmali ve
    #   yanlis kurulmus bir CSP sayfayi sessizce bozar. Cerceve
    #   korumasi tek basina, bugun, bedava.
    #
    # Permissions-Policy -- kullanilmayan yetenekleri kapatiyor.
    #   Olculdu: depoda `geolocation`, `getUserMedia`, `PaymentRequest`
    #   ve `requestFullscreen` HIC gecmiyor, yani kisitlamanin
    #   bedeli yok.
    #
    # BILEREK EKLENMEYENLER:
    #   HSTS -- tarayicida onbelleklenir ve SURESI DOLANA KADAR geri
    #     alinamaz. Bir yila kadar baglayici bir karar; bu kod degil,
    #     alan adi sahibinin karari.
    #   COOP/COEP -- `accounts.google.com` acilir pencere akisini
    #     bozabilir. Olcmeden acmak, calisani kirmak demek.
    #   CSP -- yukarida.
    _GUVENLIK = (
        "  X-Content-Type-Options: nosniff",
        "  Referrer-Policy: strict-origin-when-cross-origin",
        "  X-Frame-Options: SAMEORIGIN",
        "  Permissions-Policy: camera=(), microphone=(), "
        "geolocation=(), payment=()",
    )
    yaz("/_headers", "\n".join((
        "/*",
        "  Cache-Control: public, max-age=60, stale-while-revalidate=600",
        *_GUVENLIK,
        "",
        "/statik/*",
        "  ! Cache-Control",
        "  Cache-Control: public, max-age=31536000, immutable",
        "",
        "/rss.xml",
        "  ! Cache-Control",
        "  Cache-Control: public, max-age=300",
        "",
        # BESLEME GERCEKTEN OKUNABILIR OLMALI.
        #
        # `/v1/*` mobil uygulamanin veri kaynagi. Yerli iOS/Android
        # fetch'i tarayicinin kaynak kisitina TABI DEGIL, yani telefonda
        # bu basliksiz da calisiyor -- ve tam bu yuzden eksikligi
        # gorunmuyordu. Olculdu (2026-10-20): uygulamanin web cikisi
        # uretimden veri CEKEMIYOR, cunku yanitta
        # `access-control-allow-origin` yok.
        #
        # Bedeli yok: bu dosyalar zaten herkese acik, cerez tasimiyor,
        # uye verisi icermiyor. Kimlikli bir uca `*` vermek baska bir
        # sey olurdu -- o yuzden kural `/v1/*` ile SINIRLI.
        #
        # KURAL GEREGINDEN GENIS DEGIL: `/api/*` (oturum, uye) ve
        # `/panel/*` BILEREK disarida. `test_basliklar.py` ikisini de
        # tutuyor; genisletme girisimi kirmizi yanar.
        "/v1/*",
        "  Access-Control-Allow-Origin: *",
        "",
    )))

    # BOLUM KOKU 404 VERMESIN.
    #
    # Olculdu: `/haber/` 404 donuyordu. Dizinde tek tek haber sayfalari
    # var ama liste sayfasi yok. Siteden oraya baglanti YOK -- ama
    # adresi elle kirpan okur (`/haber/xyz/` -> `/haber/`), eski bir
    # paylasim ya da kazici oraya dusuyor ve bos duvara carpiyor.
    #
    # Yeni bir liste sayfasi URETMIYORUZ: `/gundem/` zaten tam olarak
    # o liste. Ikinci bir kopya iki adreste ayni icerik demek ve ikisi
    # birbirinin arama siralamasini yer.
    _yon = ["/haber/  /gundem/  301"]
    _yon += [f"{_e}  {_y}  301" for _e, _y in ESKI_ADRESLER]
    # Yonlendirme satirlari -- kural `yonlendirme_satirlari` icinde,
    # TEK YERDE ve sinanabilir. Govdede duruyorken sinanamiyordu:
    # dosyayi doldurup butun siteyi yeniden kurmak gerekiyordu.
    # ELENEN BENZER HABERLER DE HARITAYA GIRIYOR -- dosyadan gelen
    # kayitlarin USTUNE, cunku bu kosunun karari daha yeni.
    _yon_harita = dict(_yonlendirme_oku())
    _yon_harita.update(BENZER_YONLENDIRME)
    _yon_sat, _yon_atlanan = yonlendirme_satirlari(_yon_harita, yollar)
    _yon += _yon_sat
    if _yon_atlanan or _yon_sat:
        print(f"  yonlendirme: {len(_yon_sat)} yazildi, {_yon_atlanan} atlandi")
    yaz("/_redirects", "\n".join(_yon) + "\n")

    # Varliklar
    # `dirs_exist_ok` SART: `amblem_dosyasi()` uretim sirasinda
    # `cikti/statik/amblem` klasorunu aciyor ve `copytree`
    # varsayilan olarak var olan hedefte COKUYOR. Ilk kosuda tam
    # bu oldu ve stil.css dahil butun varliklar kopyalanmadi.
    shutil.copytree(STATIK, CIKTI / "statik", dirs_exist_ok=True)

    # `/favicon.ico` KOKE. Asil yol ana sayfadaki `<link rel="icon">`
    # ve Google onu okuyor; bu, yanindaki YEDEK yol. Tarayicilar ve
    # bazi kaziyicilar etiketi okumadan once kokteki `/favicon.ico`
    # adresini yokluyor -- olculdu (2026-09-16): orasi 404 donuyordu.
    #
    # Dosya `site/marka.py` ile uretilip depoda duruyor; burada
    # yalnizca koke tasiniyor, cunku `statik/` altindaki her sey
    # `/statik/...` altinda yayimlaniyor ve kok adresi oradan
    # verilemiyor.
    _ico = STATIK / "marka" / "favicon.ico"
    if _ico.exists():
        shutil.copy2(_ico, CIKTI / "favicon.ico")
    site_istatistigi()
    _yuz_kapsam_denetimi()

    # YAZI TIPI ADRESI TEK KAYNAKTAN SURUMLENIYOR.
    #
    # `@font-face` kuralindaki adres `stil.css` icinde DUZ yaziliyor,
    # `<head>`teki `preload` ise `?v={{ yuz_surum }}` tasiyordu. Iki
    # FARKLI adres demek: tarayici onyuklenen dosyayi kullanmaz, ayni
    # yazi tipini IKINCI kez indirir. Kusur sessiz -- sayfa calisir,
    # yalnizca 104 KB bosa gider ve konsolda tek satir uyari kalir.
    #
    # Cozum iddia degil YAPI: adres burada, sablondakiyle AYNI
    # degiskenden yazilir. Ikisi artik ayrilamaz.
    _css = CIKTI / "statik" / "stil.css"
    _ham = _css.read_text(encoding="utf-8")
    _yeni = _ham.replace(".woff2\") format(", f'.woff2?v={yuz_surum}") format(')
    if _yeni == _ham and "/statik/yuz/" in _ham:
        raise SystemExit("insa: yazi tipi adresi surumlenemedi -- "
                         "`@font-face` src bicimi degismis olabilir")
    _css.write_text(_yeni, encoding="utf-8")

    css_kucult(_css)

    # Uretilen icerigi depoya bildir. Site ureteci butun icerigi tek yerde
    # gordugu icin bu kaydi atmak icin en dogru yer burasi; her hattin ayri
    # ayri yazmasi hem tekrar hem de tutarsizlik riski olurdu.
    try:
        sys.path.insert(0, str(KOK.parent / "haber_botu"))
        import beyin  # noqa: PLC0415

        with beyin.baglan() as b:
            beyin.icerik_yaz(b, [
                {
                    "slug": a.slug, "tur": slugla(a.kategori),
                    "baslik": a.baslik, "kod": a.kod,
                    "kategori": a.kategori, "tarih": a.tarih,
                    "kelime": a.kelime,
                }
                for a in analizler
            ])
    except Exception as e:
        # Depo yazimi siteyi uretmeyi ENGELLEMEZ -- kayit tutmak yan is,
        # site uretimi asil is.
        print(f"  (depo kaydi atlandi: {type(e).__name__})")

    bolum_sayisi = len(hakkimizda.gezinme) if hakkimizda else 0
    print(f"{len(analizler)} analiz, hakkimizda {bolum_sayisi} bolum")
    if _dogrulanamayan:
        print(f"ai: {len(_dogrulanamayan)} yorum sayfada karsiligi olmayan "
              f"sayi tasidigi icin BASILMADI")
        for x in _dogrulanamayan[:3]:
            print(f"    {x}")
        if _kacak_detay:
            import collections as _c
            _sayac = _c.Counter()
            for _d in _kacak_detay:
                for _s in _d["kacak"]:
                    _sayac[_s] += 1
            print("    en cok kacan sayilar: "
                  + ", ".join(f"{s}({n})" for s, n in _sayac.most_common(12)))
    print(f"{len(yollar)} adres, cikti: {CIKTI.relative_to(KOK.parent)}")

    if "ALAN-ADI-BELIRLENMEDI" in SITE["adres"]:
        print(
            "\nUYARI: site adresi hala yer tutucu. Yayina cikmadan once\n"
            "       insa.py icindeki SITE['adres'] degerini gercek alan\n"
            "       adiyla degistirin -- canonical, RSS, sitemap ve yapisal\n"
            "       veri bu adresi kullaniyor."
        )

    # YAYIN OZETI EN SONDA: yukaridaki her dosya yazildiktan sonra.
    # `dogrula.py` bir sonraki yayinda bunu canlidan okuyup YALNIZCA
    # degisen dosyalari dogruluyor (eskiden ~9.900 dosyanin hepsi,
    # gunde ~350 bin istek). Iki dagitim yolu da bu klasoru yukluyor.
    try:
        import dogrula as _dogrula                    # noqa: PLC0415
        print(f"yayin ozeti: {_dogrula.ozet_yaz(CIKTI)} dosya")
    except Exception as e:                            # noqa: BLE001
        # Ozet yazilamazsa site yine uretilir; dogrulama bir sonraki
        # kosuda yalnizca sabit adreslere bakar ve bunu yazar.
        print(f"  (yayin ozeti yazilamadi: {type(e).__name__})")
    return 0


def sun(port: int = 8000) -> None:
    """Yerel onizleme sunucusu.

    ThreadingHTTPServer bilincli bir secim: tek baglantili TCPServer,
    tarayici baglantiyi acik tuttugunda sonraki istekleri kuyruga alir ve
    sunucu donmus gibi gorunur. Es zamanli baglanti onizlemede sart --
    tarayici zaten sayfa + CSS + favicon icin ayni anda birden fazla
    baglanti aciyor.
    """
    import functools
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    class Isleyici(SimpleHTTPRequestHandler):
        # Onizlemede onbellek istemiyoruz: yeniden insa ettikten sonra
        # tarayicinin eski sayfayi gostermesi kafa karistirir.
        def end_headers(self) -> None:
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

    isleyici = functools.partial(Isleyici, directory=str(CIKTI))
    sunucu = ThreadingHTTPServer(("127.0.0.1", port), isleyici)
    sunucu.daemon_threads = True

    print(f"\n  http://localhost:{port}")
    print("  (durdurmak icin Ctrl+C)\n")
    try:
        sunucu.serve_forever()
    except KeyboardInterrupt:
        print("\ndurduruldu")
    finally:
        sunucu.server_close()


def onem_dokumu() -> int:
    """Onem puanlarini ekrana doker. Site KURULMAZ.

    NEDEN VAR
    ---------
    Puan sayfada gorunmuyor -- gorunmemesi de dogru (bkz. onem.py bas
    yorumu). Ama gorunmeyen bir siralamayi kalibre etmek imkansiz: hangi
    haberin neden one ciktigini, hangisinin neden elendigini gormeden
    esikler tahmine dayanir.

    Bu dokum o yuzden var ve YALNIZCA terminale yaziliyor -- siteye
    hicbir sey eklemiyor.
    """
    # KONSOL KODLAMASI DOKUMU ORTADAN KESIYORDU.
    #
    # OLCULDU (2026-11-21): konsol kodlamasi cp1254 ve bu kumeye
    # sigmayan bir karakter basilinca `print` UnicodeEncodeError
    # firlatiyor -- dokum YARIDA oluyor, cikis kodu 1.
    #
    # ARIZA YENI DEGIL, ULASILABILIRDI: ayni gun olculdu, 120 gundem
    # basligindan 1'i cp1254'e sigmiyor (Lehce U+0142) ve o baslik
    # SAYFASIZ. `KATMAN 2`, `ESIGI GECTI` ve `PUAN BILESENLERI`
    # yalnizca sayfali haberleri basiyor, ama `CANLI AKIS` sayfasiz
    # olanlari da basiyor -- yani cokme o bolumden zaten
    # ulasilabilirdi. Gorunmemesinin sebebi, kirilan basligin o gun
    # ilk 40'a girmemesiydi: SANS.
    #
    # Elenenler bolumu 237 baslik basinca (arsiv dahil, orada U+2212
    # var) ariza her kosuda tetiklenir hale geldi ve gizli kusur
    # ortaya cikti. Yani yeni bolum kusuru yaratmadi, GORUNUR kildi.
    #
    # Yalnizca BU dokumun cikti akisi degistiriliyor; site kurulumu
    # etkilenmiyor. `errors="replace"` cunku kalibrasyon dokumunun
    # TAMAMLANMASI, tek bir karakteri birebir gostermekten onemli.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    gundem = gundem_yukle()
    foto_kayit = foto_defteri()
    gundem["haberler"] = [tazele(h, foto_kayit)
                          for h in gundem.get("haberler", [])]
    gundem["haberler"] = gundem_sirasi(gundem["haberler"])
    for h in gundem["haberler"]:
        if h.get("yorumlanir"):
            h["yol"] = haber_yolu(h)

    arsiv = arsiv_haberleri({h["adres"] for h in gundem["haberler"]},
                            foto_kayit)
    # DOKUM URETIMLE AYNI TOPLULUGU GOSTERMELI.
    #
    # OLCULDU (2026-11-21): bu satir `tekilles`i HIC cagirmiyordu --
    # yani kalibrasyon araci, URETIMDE OLMAYAN haberleri aday olarak
    # gosteriyordu. Esikleri bu dokume bakarak ayarlamak YANLIS
    # DAGILIMA bakmak demekti.
    #
    # Eleneni GIZLEMIYORUZ, kendi bolumunde gosteriyoruz: dokumun
    # butun amaci "hangisi neden elendi" sorusu ve `tekilles` o
    # sorunun en buyuk parcasiydi -- gorunmez olan taraf tam buydu.
    _ham = gundem["haberler"] + arsiv
    uretilecek = tekilles(_ham)
    _kalan = {id(h) for h in uretilecek}
    _tekillesen = [h for h in _ham if id(h) not in _kalan]

    # GUNDEM LISTESI DE URETIMDEKI GIBI SUZULUYOR.
    #
    # Dokum, uretim hattinin AYNI SEKLINE sahip olmali: `insa` icinde
    # de eleme sonrasi `gundem["haberler"]` suzuluyor. Burada ham
    # birakip yalnizca kullanim yerinde suzmek, kurali muafiyetle
    # gecistirmek olurdu ve dokum ile uretim yine ayrismaya acik
    # kalirdi. Elenenler zaten `_tekillesen` icinde duruyor -- hicbir
    # bilgi kaybolmuyor, yalnizca DOGRU yerde duruyor.
    gundem["haberler"] = [h for h in gundem["haberler"]
                          if id(h) in _kalan]

    # PUANLAMA URETIMDEKI GIBI: indeks `uretilecek`ten kuruluyor.
    # `_ham` uzerinden puanlamak daha dolu bir dokum verirdi ama
    # puanlar URETIMDEKILERLE KIYASLANAMAZ olurdu (varlik indeksi
    # degisir). Elenenler bu yuzden puansiz basiliyor -- eksik bilgi,
    # UYDURMA bilgiden iyidir.
    onem_puanla(uretilecek, varlik_indeksle(uretilecek))
    an_yaz(uretilecek)

    bugun = datetime.now().strftime("%Y-%m-%d")
    sayfali = [h for h in uretilecek if h.get("yol")]
    secilen = one_cikan_haberler(sayfali, bugun)
    secilen_adres = {h["adres"] for h in secilen}

    def satir(h: dict, isaret: str = " ") -> str:
        b = (h.get("baslik") or "")[:56]
        return (f"{isaret} {h.get('onem', 0):>3} {h.get('katman_adi', ''):<7}"
                f" {(h.get('kurum') or '')[:14]:<14} {b}")

    print(f"\n{'=' * 78}\nKATMAN 2 -- one cikan gelismeler ({len(secilen)} kalem)")
    print(f"{'=' * 78}")
    for h in secilen:
        print(satir(h, "*"))

    print(f"\nTEKILLES ELEDI ({len(_tekillesen)}) -- uretime HIC girmedi")
    print("-" * 78)
    print("  (puansiz: uretimdeki puanlarla kiyaslanabilir olmazdi)")
    for h in _tekillesen:
        print(f"  {(h.get('kurum') or '')[:14]:<14} "
              f"{(h.get('baslik') or '')[:58]}")

    # Esigi gectigi halde SECILMEYENLER.
    #
    # ETIKET DUZELTILDI (2026-11-21): bu bolum bir sure "tekrar/kume
    # elemesi" diyordu ve YANLISTI -- tekrar elemesi `tekilles`tir ve
    # o yukaridaki bolumde. Buradaki eleme `one_cikan_haberler`in
    # KUME elemesi. Ikisini ayni etiket altinda toplamak, yanlis
    # mekanizmayi kalibre etmeye yol acardi.
    esik = _onem.NORMAL if _onem else 40
    elenen = [h for h in sayfali
              if h.get("onem", 0) >= esik
              and h["adres"] not in secilen_adres
              and gun_farki(h.get("tarih", ""), bugun) < ONE_CIKAN_PENCERE]
    print(f"\nESIGI GECTI AMA ELENDI ({len(elenen)}) -- kume elemesi")
    print("-" * 78)
    for h in sorted(elenen, key=lambda x: -x.get("onem", 0)):
        print(satir(h))

    print(f"\nCANLI AKIS ({AKIS_SAYISI} kalem, eleme yok)")
    print("-" * 78)
    # `gundem["haberler"]` yukarida suzuldu -- uretimdeki gibi.
    for h in canli_akis(gundem["haberler"]):
        nerede = "sayfa" if h.get("yol") else "kaynak"
        print(f"  {h.get('onem', 0):>3} {nerede:<7} {(h.get('baslik') or '')[:58]}")

    print(f"\nPUAN BILESENLERI -- en yuksek 8")
    print("-" * 78)
    for h in sorted(sayfali, key=lambda x: -x.get("onem", 0))[:10]:
        bil = "  ".join(f"{k}={v}" for k, v in h.get("onem_bilesen", []) if v)
        ham = sum(v for _, v in h.get("onem_bilesen", []))
        taban = f"  [editoryal taban: {ham} -> 85]" if h.get("onem_taban") else ""
        print(f"  {h.get('onem', 0):>3}  {(h.get('baslik') or '')[:46]}")
        print(f"       {bil}{taban}")
    return 0


if __name__ == "__main__":
    ayristirici = argparse.ArgumentParser(description="Statik site ureteci")
    ayristirici.add_argument("--sun", action="store_true", help="uretimden sonra yerel sunucu ac")
    ayristirici.add_argument("--port", type=int, default=8000)
    ayristirici.add_argument("--onem", action="store_true",
                             help="onem puanlarini doker, site kurmaz")
    args = ayristirici.parse_args()

    if args.onem:
        sys.exit(onem_dokumu())

    kod = insa()
    if kod == 0 and args.sun:
        sun(args.port)
    sys.exit(kod)
