"""Turkce yazim denetimi: unlu uyumu (ı/i) ve ozel ad kesmesi.

OLCULDU (2026-12-20, yayinda): "reeskont faizının" (dogrusu
"faizinin") ve "İrağın" (dogrusu "Irak'ın"). Ikisi de modelin
urettigi yorumlardaydi; sayi denetimi, yasak kalip ve guvenlik
taramasi yazimi gormuyor.

IKI KURAL, IKISI DE DAR
-----------------------
1. ON UNLULU KOK + ARKA UNLULU EK. "faiz" + "ının". Bu yonde istisna
   yok denecek kadar az: alinti sozcuk istisnalari ("saat-i",
   "kontrol-ü", "petrol-ün") TERS yonde -- arka unlulu kok, on unlulu
   ek. O yon DENETLENMIYOR; denetlenseydi dogru metni bozardi.
   Duzeltme ekteki unluyu on unluye ceviriyor: ı->i, a->e, u->ü.
2. EKLI OZEL AD. "İrağın" -> "Irak'ın", "Çinin" -> "Çin'in". Yalnizca
   listedeki adlar ve yalnizca HAL ekleri; "Çinli", "Iraklılar" gibi
   yapim ekleri kesme almaz ve dokunulmuyor.

Kural: tartismali bir duzeltme YAPILMAZ. Metni sessizce yanlis
degistirmek, yanlis birakmaktan kotudur (bkz. `yorumcu.YAZIM`).
"""

from __future__ import annotations

import re

_ON = "eiöüEİÖÜ"
_UNLU = "aeıioöuüAEIİOÖUÜ"
_ARKA_ON = str.maketrans({"ı": "i", "a": "e", "u": "ü"})

#: Arka unlulu ek bicimleri -- uzundan kisaya (en uzun eslesme once).
#: Hepsi ilk unlusu ı/a/u olan, uyuma TABI ekler. "-yor", "-ken", "-ki"
#: gibi degismez ekler listede YOK.
#:
#: HEPSI "ı" TASIYOR. "lar", "nda" gibi yalniz a/u tasiyan ekler
#: listede YOK: ASCII'ye cevrilmis metinde ("sayimlar", "altinda")
#: kok unlusu "i" yazilmis "ı"dir ve uyumsuz gorunur -- olculdu,
#: derlemde 2.200 yanlis alarm. Ekte "ı" varsa metin ASCII degildir.
_EKLER = sorted({
    "ının", "ını", "ına", "ında", "ından", "ıyla", "ımız", "ınız",
    "sının", "sını", "sına", "sında", "sından", "sıyla",
    "ların", "ları", "larının", "larını", "larına", "larında",
    "larından", "nın", "nı",
}, key=len, reverse=True)

#: Sozluk disi, on unlulu kok + arka unlulu ek dogru olan sozcukler.
#: Bos baslamiyor: olculen derlemde yanlis alarm veren her sozcuk buraya
#: GEREKCESIYLE giriyor.
MUAF = frozenset({
    "inkılap", "inkılabı",          # ödünç; son hece arka
})

_SOZCUK = re.compile(r"(?<![\w'’])([A-Za-zÇĞİÖŞÜçğıöşü]+)(?![\w'’])")


def _son_unlu(kok: str) -> str:
    for h in reversed(kok):
        if h in _UNLU:
            return h
    return ""


def _uyum_duzelt(sozcuk: str) -> str | None:
    """Uyumsuzsa duzeltilmis bicim, degilse None."""
    if sozcuk[:1].isupper() or sozcuk.lower() in MUAF:
        return None
    for ek in _EKLER:
        if not sozcuk.endswith(ek) or len(sozcuk) - len(ek) < 3:
            continue
        kok = sozcuk[: -len(ek)]
        # INGILIZCE ALINTI: "trader", "hacker", "token" okunusta arka
        # unlulu ("tredır") ve "traderları" dogru. -er/-en sonlu kok
        # denetlenmiyor (olculdu: derlemdeki 5 yanlis alarmin hepsi).
        if kok.endswith(("er", "en")):
            return None
        if _son_unlu(kok) and _son_unlu(kok) in _ON:
            return kok + ek.translate(_ARKA_ON)
        return None
    return None


#: Ozel ad -> (yazim, yumusamis govde varyantlari). Kok sonu k/p/t/ç
#: ozel adda YUMUSAMAZ ("Irak'ın", "Irağın" degil).
OZEL_AD = {
    "Irak": ("İrak", "Irağ", "İrağ"),
    "İran": (),
    "Çin": (),
    "Rusya": (),
    "Ukrayna": (),
    "Japonya": (),
    "Almanya": (),
    "Fransa": (),
    "İngiltere": (),
    "Türkiye": (),
    "Katar": (),
    "Suriye": (),
    "Mısır": (),
    "Hindistan": (),
    "Venezuela": (),
    "Kanada": (),
    "Meksika": (),
    "Brezilya": (),
    "İsrail": (),
    "Lübnan": (),
}
#: Ozel addan sonra kesmeyle ayrilan HAL ekleri (yapim eki degil).
_HAL = ("nın", "nin", "nun", "nün", "ın", "in", "un", "ün",
        "ya", "ye", "a", "e", "yı", "yi", "ı", "i", "u", "ü",
        "da", "de", "ta", "te", "dan", "den", "tan", "ten",
        "yla", "yle", "la", "le")
_OZEL = re.compile(
    r"(?<![\w'’])(" + "|".join(
        re.escape(v) for ad, vs in OZEL_AD.items() for v in (ad, *vs))
    + r")(" + "|".join(sorted(_HAL, key=len, reverse=True)) + r")(?![\w'’])")
_GOVDE = {v: ad for ad, vs in OZEL_AD.items() for v in (ad, *vs)}
#: Yazim hatali tek basina gecen bicimler ("İrak" -> "Irak").
_TEK = re.compile(r"(?<![\w])İrak(?=['’\s.,;:!?]|$)")


def _ozel_duzelt(m: re.Match) -> str:
    govde, ek = m.group(1), m.group(2)
    ad = _GOVDE[govde]
    # Yumusamis govdede ek unluyle baslar: "Irağ"+"ın" -> "Irak'ın".
    return f"{ad}'{ek}"


def duzelt(metin: str) -> tuple[str, list[str]]:
    """(duzeltilmis metin, ["eski -> yeni", ...])."""
    degisen: list[str] = []

    def ozel(m: re.Match) -> str:
        yeni = _ozel_duzelt(m)
        degisen.append(f"{m.group(0)} -> {yeni}")
        return yeni

    metin = _OZEL.sub(ozel, metin)
    if _TEK.search(metin):
        degisen.append("İrak -> Irak")
        metin = _TEK.sub("Irak", metin)

    def uyum(m: re.Match) -> str:
        s = m.group(1)
        yeni = _uyum_duzelt(s)
        if yeni is None:
            return s
        degisen.append(f"{s} -> {yeni}")
        return yeni

    metin = _SOZCUK.sub(uyum, metin)
    return metin, degisen


def denetle(metin: str) -> list[str]:
    """Duzeltilecek yerler; bos liste temiz demek."""
    return duzelt(metin)[1]
