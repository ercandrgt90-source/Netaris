"""Takvimdeki bir yayin ACIKLANDI MI, aciklandiysa ne cikti.

    yayin (kod + saat)  ->  depodaki gozlem  ->  gerceklesen + surpriz

NEDEN KAYIT ANINA BAKILIYOR, TARIHE DEGIL
-----------------------------------------
`gosterge.tarih` verinin AIT OLDUGU donem: Temmuz TUFE'sinin tarihi
2026-07-01'dir, halbuki 12 Agustos'ta aciklanir. Yayin saatiyle
karsilastirilacak alan bu degil, `kayit_ani` -- verinin BIZE ne zaman
ulastigi.

Tarihe bakilsaydi her yayin "coktan aciklanmis" gorunurdu, cunku
donem tarihi yayin tarihinden her zaman once gelir.

SURPRIZ NEYE GORE
-----------------
Beklentiye gore. Beklenti yoksa surpriz de YOK -- onceki degere gore
"surpriz" hesaplamak, olcutu degistirip ayni adi kullanmak olurdu.
Okur "surpriz" gorunce konsensusa gore sapmayi anlar.

ACIKLANMAMIS VERI ACIKLANMIS GIBI GOSTERILMIYOR
-----------------------------------------------
Kural net: gozlem yoksa ya da gozlem yayin saatinden ONCE
kaydedilmisse, o yayin ACIKLANMAMIS sayiliyor. Yaklasan bir veriye
uydurma bir "gerceklesen" yazmak, takvimin tek isini -- ne zaman ne
cikacagini soylemeyi -- ters cevirirdi.
"""

from __future__ import annotations

import datetime as _dt
import pathlib as _pl
import sys as _sys

# Binlik ayraci TEK KAYNAKTAN (`bicim.binlikli`). Modul tek basina da
# ice aktarilabiliyor; yolu cagirana birakmak yeterli degil.
_ANALIZ = str(_pl.Path(__file__).resolve().parent.parent
              / "haber_botu" / "analiz")
if _ANALIZ not in _sys.path:
    _sys.path.insert(0, _ANALIZ)
import bicim as _bicim  # noqa: E402
import pathlib
import re
import sqlite3

DEPO = pathlib.Path(__file__).resolve().parent.parent / "haber_botu" / "netaris.db"

#: Yayin saatinden sonra kac saat icinde gelen gozlem o yayina sayilir.
#:
#: 48 secildi: kurum bazen saatinde yayimlamiyor, bizim hattimiz da
#: yarim saatte bir kosuyor. Daha dar bir pencere gecikmis yayini
#: kaciracak; daha genis olan BIR SONRAKI donemin gozlemini yanlislikla
#: bu yayina baglayabilir.
PENCERE_SAAT = 48


def _baglan():
    if not DEPO.exists():
        return None
    try:
        b = sqlite3.connect(f"file:{DEPO}?mode=ro", uri=True)
        b.row_factory = sqlite3.Row
        return b
    except sqlite3.Error:
        return None


def gerceklesen(kod: str, an: _dt.datetime, b=None) -> dict | None:
    """`an`de yayimlanmasi beklenen serinin gerceklesen degeri.

    Doner: {"deger": float, "donem": str} ya da None.

    None, "aciklanmadi" demek -- ve bu bir eksiklik degil, takvimin
    normal durumu. Yaklasan verilerin cogu henuz aciklanmamistir.
    """
    if not kod:
        return None
    kapat = b is None
    b = b or _baglan()
    if b is None:
        return None
    try:
        alt = an.astimezone(_dt.timezone.utc).replace(tzinfo=None)
        ust = alt + _dt.timedelta(hours=PENCERE_SAAT)
        # BIRIM DE OKUNUYOR -- yoksa sayi birimsiz basiliyor.
        #
        # OLCULDU (2026-10-04): takvimde "ABD Tarim Disi Istihdam"
        # satiri "ACIKLANDI 29,00" yaziyordu; hemen altinda ayni
        # serinin iki degeri "162 bin" ve "89 bin" olarak, yani
        # BIRIMIYLE duruyordu. Uc sayi; ikisi birimli, biri degil.
        #
        # `gosterge` tablosunda `birim` sutunu VAR ve bu seri icin
        # "bin kisi" yaziyor; sorgu onu secmiyordu. Finans
        # sitesinde birimsiz bir sayi tehlikeli: okur 29,00'i
        # yuzde ya da endeks seviyesi sanabilir.
        s = b.execute(
            "SELECT deger, tarih, birim FROM gosterge "
            "WHERE kod = ? AND kayit_ani >= ? AND kayit_ani <= ? "
            "ORDER BY tarih DESC, kayit_ani DESC LIMIT 1",
            (kod, alt.isoformat(sep=" "), ust.isoformat(sep=" "))).fetchone()
        if s is None:
            return None
        return {"deger": float(s["deger"]), "donem": s["tarih"],
                "birim": (s["birim"] or "").strip()}
    except (sqlite3.Error, TypeError, ValueError):
        return None
    finally:
        if kapat:
            b.close()


def surpriz(gercek: float | None, beklenti: float | None) -> dict | None:
    """Gerceklesenin beklentiye gore sapmasi.

    Doner: {"fark": float, "yon": "ust"|"alt"|"tam"} ya da None.

    Beklenti YOKSA None: onceki degere gore "surpriz" hesaplamak,
    olcutu degistirip ayni adi kullanmak olurdu.
    """
    if gercek is None or beklenti is None:
        return None
    f = gercek - beklenti
    # Sifira cok yakin fark "tam isabet" sayiliyor: kayan nokta
    # artiklarini surpriz diye sunmak yanlis olurdu.
    if abs(f) < 1e-9:
        return {"fark": 0.0, "yon": "tam"}
    return {"fark": f, "yon": "ust" if f > 0 else "alt"}


def _basamak(d: float) -> int:
    """Kac ondalik basamak YAZILACAGINI olcumun kendisi soyler.

    Sabit iki basamak SAHTE HASSASIYET uretiyordu: ABD haftalik
    issizlik basvurulari "206 000,00" diye basiliyordu. Kaynak 206 bin
    kisi sayiyor; virgulden sonraki iki sifir bir olcum degil, bir
    bicimlendirme artigi. Okur onu gordugunde sayinin yuzde birlik
    dogrulukla bilindigini saniyor -- bilinmiyor.

    Kural, sayinin BUYUKLUGUNE degil TURUNE bakiyor: tam sayi olarak
    gelen buyuk degerler (kisi, adet, milyon dolar) ondaliksiz;
    oran ve endeks gibi kesirli gelenler iki basamakla yaziliyor.
    Boylece %7,80 hassasiyetini koruyor, 206 000 gurultusunu atiyor.
    """
    return 0 if float(d).is_integer() and abs(d) >= 100 else 2


def _tr(d: float, basamak: int | None = None) -> str:
    """Turkce sayi: ondalik ayraci VIRGUL.

    Bicimlendirme SABLONDA degil burada: sablon hesap yapmamali,
    yalnizca basmali. Ayrica ayni sayi iki yerde farkli
    bicimlenirse okur hangisinin dogru oldugunu bilemez.

    `basamak` verilmezse olcumun kendisinden turuyor -- bkz.
    `_basamak`.
    """
    if basamak is None:
        basamak = _basamak(d)
    return _bicim.binlikli(d, basamak)


def kutuya_ekle(kutu: dict, b=None) -> dict:
    """Takvim kutusuna `gerceklesen` ve `surpriz` alanlarini ekler.

    Kutu YERINDE degistiriliyor ve geri donuyor. Aciklanmamis veri
    icin alanlar eklenmiyor -- sablon `{% if %}` ile bakiyor ve
    olmayan alan "henuz aciklanmadi" demek.
    """
    kod = kutu.get("seri")
    an_metin = kutu.get("an")
    if not kod or not an_metin:
        return kutu
    # OLCU UYUSMUYORSA GERCEKLESEN YOK.
    #
    # OLCULDU (2026-12-16): "ABD ÜFE -- beklenti −%0,1, önceki %0,3,
    # AÇIKLANAN 5.744303361711701 %". Konsensus AYLIK degisim (FF
    # "PPI m/m"), depodaki PPIFIS YILLIK. Ayni kutuda iki farkli
    # buyukluk; okur "ÜFE %5,74 geldi, beklenti −%0,1" diye okur.
    # "Henuz bizde yok" yanlis bir sayidan iyidir. Bayrak yoksa
    # (eski cagiran) davranis degismiyor.
    #
    # AMA YAYIN YINE DE ACIKLANDI. Ilk duzeltme burada erken donuyordu
    # ve "aciklandi" bayragi gerceklesen alanina bagli oldugu icin
    # 15 Aralik UFE'si 17 Aralik'ta hala YAKLASAN gorunuyor, "−%0,1
    # uzerinde gelirse" dallarini gosteriyordu (olculdu, 2026-12-17).
    # Gozlem geldiyse yayin aciklanmistir; yalnizca DEGER basilmaz.
    try:
        an = _dt.datetime.fromisoformat(an_metin)
    except ValueError:
        return kutu

    g = gerceklesen(kod, an, b)
    if g is None:
        return kutu
    if kutu.get("kiyas") is False:
        kutu["aciklandi"] = True
        kutu["olcu_farkli"] = True
        return kutu
    kutu["aciklandi"] = True
    # BICIMLENDIRME BURADA YAPILMIYOR -- SABLONDAKI `olcum` SUZGECI
    # YAPIYOR.
    #
    # `_tr` sayiyi BIRIMSIZ basiyordu; sitede ayni turden sayilar
    # `insa.olcum_bicimi` ile, birimiyle birlikte basiliyor. Yani
    # ayni deger iki farkli kuralla yaziliyordu -- tam da `_tr`nin
    # kendi aciklamasinin uyardigi durum:
    #
    #   "Ayrica ayni sayi iki yerde farkli bicimlenirse okur
    #    hangisinin dogru oldugunu bilemez."
    #
    # `metin` artik URETILMIYOR: sablon ham degeri ve birimi alip
    # site geneli suzgecten geciriyor, boylece ikinci bicimlendirici
    # kalmiyor.
    g.pop("metin", None)
    kutu["gerceklesen"] = g

    # BEKLENTI SOZLUK OLMAYABILIR. Hat onu bir NESNE olarak koyuyor
    # (`beklenti.Kutu`); `.get()` cagirmak AttributeError veriyordu ve
    # bu, surpriz alaninin sessizce hic uretilmemesine yol aciyordu --
    # cokme degil, EKSIKLIK olarak gorunuyordu.
    #
    # Ikisi de destekleniyor: hangi bicimde gelirse gelsin okunuyor.
    bek = kutu.get("beklenti")

    def _al(ad, varsayilan=""):
        if bek is None:
            return varsayilan
        if isinstance(bek, dict):
            return bek.get(ad, varsayilan)
        return getattr(bek, ad, varsayilan)

    # Surpriz YALNIZCA gercek konsensus varken hesaplaniyor. Esik
    # onceki degerse (`esik_kaynak != "beklenti"`) surpriz yazilmiyor.
    #
    # ESIK BICIMLENMIS METIN. `float("−%0,1".replace(",", "."))` duser;
    # burada `float()` cagriliyordu ve yuzdelik ya da "bin"li HER esikte
    # surpriz sessizce uretilmiyordu -- canli takvimde surprizli tek
    # kalem yoktu (olculdu, 2026-12-18). Ters cozucu: `metin_sayisi`.
    if _al("esik_kaynak") == "beklenti":
        e = metin_sayisi(_al("esik_deger"))
        if e is None or not _olcek_uyumlu(g["deger"], e, g.get("birim")):
            return kutu
        s = surpriz(g["deger"], e)
        if s:
            s["metin"] = _fark_metni(abs(s["fark"]), g.get("birim"))
            kutu["surpriz"] = s
    return kutu


#: Gorunum metnindeki carpanlar (`beklenti.kaynak_bicimi` "215K" ->
#: "215 bin" yaziyor).
_CARPAN = {"bin": 1e3, "milyon": 1e6, "milyar": 1e9,
           "k": 1e3, "m": 1e6, "b": 1e9}
_SAYI = re.compile(
    r"^([-−–]?)\s*%?\s*([-−–]?)\s*(\d[\d\s  .]*(?:,\d+)?)\s*%?\s*"
    r"(bin|milyon|milyar|[kmb])?\s*$", re.I)


def metin_sayisi(metin) -> float | None:
    """Gorunum metnini ("−%0,1", "215 bin", "52,3", "1.234,5") sayiya.

    Okunamayan her sey None: tahmin edilen bir esik, yanlis yonde bir
    "surpriz" uretir -- surprizsiz kutu ondan iyidir.
    """
    if metin is None:
        return None
    if isinstance(metin, (int, float)):
        return float(metin)
    m = _SAYI.match(str(metin).strip())
    if not m:
        return None
    eksi = bool(m.group(1) or m.group(2))
    govde = re.sub(r"[\s  ]", "", m.group(3))
    # Nokta BINLIK ayraci yalnizca virgul varsa ya da uclu gruplarsa
    # ("1.234"); aksi halde ham kaynaktan gelmis ondaliktir ("0.1").
    if "," in govde or re.fullmatch(r"\d{1,3}(?:\.\d{3})+", govde):
        govde = govde.replace(".", "")
    govde = govde.replace(",", ".")
    try:
        d = float(govde)
    except ValueError:
        return None
    d *= _CARPAN.get((m.group(4) or "").lower(), 1.0)
    return -d if eksi else d


def _olcek_uyumlu(gercek: float, esik: float, birim) -> bool:
    """Konsensus ile gozlem AYNI OLCEKTE mi.

    Yuzdelerde olcu farki (aylik/yillik) `kiyas` bayragiyla ayiklaniyor.
    Sayim ve tutarlarda ise kaynak "215K" yazip depo bin cinsinden
    tutabilir: 215 000 ile 215'i kiyaslamak bin katlik bir "surpriz"
    uretir. On kattan buyuk ayrilik olcek farki sayiliyor.
    """
    if (birim or "").strip() == "%" or esik == 0 or gercek == 0:
        return True
    r = abs(gercek / esik)
    return 0.1 <= r <= 10


def _fark_metni(fark: float, birim) -> str:
    """Surpriz farki BIRIMIYLE: yuzdede "puan", sayimda kendi birimi.

    Birimsiz "0,20" okura yuzde mi, puan mi, kisi mi oldugunu
    soylemiyordu; site sablonu her durumda "puan" ekliyordu ve
    issizlik basvurusunda "34 000 puan" olurdu.
    """
    b = (birim or "").strip()
    sayi = _tr(fark)
    if "," in sayi:
        sayi = sayi.rstrip("0").rstrip(",")
    if b == "%":
        return f"{sayi} puan"
    return f"{sayi} {b}" if b and b != "endeks" else sayi
