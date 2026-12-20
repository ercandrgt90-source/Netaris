"""Veri aciklamasi basliklarini cozer ve Turkce cumleye cevirir.

    "Eurozone Retail Sales YoY Actual 0.7% (Forecast 1%, Previous 1.6%)"
      -> gosterge : Euro Bölgesi perakende satışları (yıllık)
         gelen    : %0,7   beklenti: %1   önceki: %1,6
      -> "Beklentinin 0,3 puan altında kaldı; önceki döneme göre
          0,9 puan geriledi."

NEDEN ONEMLI
------------
Bu kalip BEKLENTIYI tasiyor. Ucretsiz konsensus verisi bulunamadigi
icin veri haberlerinde "beklenti neydi" sorusu cevapsiz kaliyordu ve
sitenin en zayif yani buydu. Kaynak basligin kendisinde veriyor.

NE URETILIR
-----------
YALNIZCA OLCUM. "Beklentinin 0,3 puan altinda" bir cikarma islemidir.
"Zayif geldi" ise bir yorumdur ve burada URETILMEZ -- zayifligin
esigini kim koyuyor sorusu cevapsizdir.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

#: "Actual 0.7% (Forecast 1%, Previous 1.6%)" kalibi.
#:
#: Alanlar "-" olabiliyor (beklenti yayimlanmamis); o durumda None.
#: Sayilar negatif, ondalikli, binlik ayracli ve birimli gelebiliyor:
#:   "Actual -1.0%", "Actual 1,929", "Actual 44.7", "Actual A$1,929 mln"
_SAYI = r"(-?[\d.,]+\s*(?:%|bn|mln|K|M|B|T)?|-)"
#: REVIZYON KUYRUGU. Kaynak onceki degeri revize ettiginde parantezin
#: sonuna ", Revision 9.71B" / ", Revised 195K" ekliyor. Kalip bunu
#: beklemiyordu ve parantez KAPANMADIGI icin "Previous" grubu hic
#: eslesmiyordu: "Yeni Zelanda İthalatı: 8,70" -- onceki deger
#: basliktan DUSUYORDU (olculdu, 2026-12-18; 15 ornekte 5'i).
KALIP = re.compile(
    r"^(?P<ad>.+?)\s+Actual\s+(?P<gelen>" + _SAYI + r")"
    r"(?:\s*\(\s*(?:Forecast|Consensus)\s+(?P<beklenti>" + _SAYI + r")"
    r"(?:\s*,\s*Previous\s+(?P<onceki>" + _SAYI + r"))?"
    r"(?:\s*,\s*Revis(?:ion|ed)\s+(?P<revize>" + _SAYI + r"))?"
    r"\s*\))?",
    re.I)

#: Kaynagin olcek harfi -> Turkce carpan. Once ATILIYORDU: "181k"
#: issizlik basvurusu "181,00", "3M" ticaret dengesi "3,00", "8.70B"
#: ithalat "8,70" oluyordu -- okur buyuklugu bilemiyordu.
_CARPAN = {"k": "bin", "m": "milyon", "mln": "milyon", "b": "milyar",
           "bn": "milyar", "t": "trilyon"}

#: Kaynagin basliga ekledigi onek. Sayfada kunye zaten var; basligin
#: icinde ikinci kez tasimak gereksiz.
ONEK = re.compile(r"^\s*FinancialJuice\s*:\s*", re.I)


@dataclass(frozen=True)
class VeriBasligi:
    ad: str
    gelen: float | None
    beklenti: float | None
    onceki: float | None
    birim: str          # "%" ya da ""
    #: Olcek: "bin" | "milyon" | "milyar" | "trilyon" | "". Sayilar
    #: KAYNAKTAKI gibi tutuluyor (181, 181 000 degil): `onem` farklari
    #: bu degerlerden hesapliyor ve olcek degismemeli.
    carpan: str = ""
    #: Kaynagin yazdigi ondalik basamak (ucunun en buyugu). Sabit iki
    #: basamak sahte hassasiyetti: "45.7" -> "45,70", "2.6%" -> "%2,60".
    basamak: int = 2

    @property
    def beklenti_farki(self) -> float | None:
        if self.gelen is None or self.beklenti is None:
            return None
        return self.gelen - self.beklenti

    @property
    def donem_farki(self) -> float | None:
        if self.gelen is None or self.onceki is None:
            return None
        return self.gelen - self.onceki


def _olcek(m: str | None) -> tuple[str, int | None]:
    """Metnin carpani ve ondalik basamagi. ("bin", 0) gibi."""
    if not m or m.strip() in ("-", ""):
        return "", None
    s = m.strip()
    h = re.search(r"(bn|mln|[KMBT])\s*$", s, re.I)
    carpan = _CARPAN.get(h.group(1).lower(), "") if h else ""
    gov = re.sub(r"[^\d.]", "", s)
    basamak = len(gov.split(".", 1)[1]) if "." in gov else 0
    return carpan, basamak


def _sayi(m: str | None) -> tuple[float | None, str]:
    """Metinden sayi ve birim. Cozulemezse (None, "")."""
    if not m or m.strip() in ("-", ""):
        return None, ""
    s = m.strip()
    birim = "%" if "%" in s else ""
    # Binlik ayraci nokta DEGIL virgul (kaynak Ingilizce bicim
    # kullaniyor): "1,929.5" -> 1929.5
    t = re.sub(r"[^\d.,\-]", "", s).replace(",", "")
    try:
        return float(t), birim
    except ValueError:
        return None, birim


def coz(baslik: str) -> VeriBasligi | None:
    """Basligi cozer. Kalip tutmuyorsa None -- zorlanmiyor."""
    b = ONEK.sub("", baslik).strip()
    m = KALIP.match(b)
    if not m:
        return None
    gelen, birim = _sayi(m.group("gelen"))
    if gelen is None:
        return None
    beklenti, b2 = _sayi(m.group("beklenti"))
    onceki, b3 = _sayi(m.group("onceki"))
    # REVIZE EDILMIS ONCEKI, ILK YAYIMLANANIN YERINE: onceki donemin
    # bugunku en iyi tahmini o.
    revize, b4 = _sayi(m.group("revize"))
    onceki_metin = m.group("onceki")
    if revize is not None:
        onceki, b3, onceki_metin = revize, b4 or b3, m.group("revize")
    olcekler = [_olcek(x) for x in (m.group("gelen"), m.group("beklenti"),
                                     onceki_metin)]
    carpan = next((c for c, _ in olcekler if c), "")
    basamak = max((b for _, b in olcekler if b is not None), default=0)
    return VeriBasligi(
        ad=m.group("ad").strip(),
        gelen=gelen, beklenti=beklenti, onceki=onceki,
        birim=birim or b2 or b3,
        carpan=carpan, basamak=min(basamak, 3),
    )


def _vir(x: float, b: int = 1) -> str:
    s = f"{abs(x):,.{b}f}"
    s = s.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
    return ("−" if x < 0 else "") + s


def _virk(x: float, b: int) -> str:
    """`_vir` + sondaki sifirlar atiliyor: her deger KENDI hassasiyetinde.

    Basamak uc degerin en buyugu ("0.255M" -> 3); kirpmadan "5.3M"
    "5,300 milyon" olurdu.
    """
    s = _vir(x, b)
    if "," in s:
        s = s.rstrip("0").rstrip(",")
    return s


def _deger(x: float | None, birim: str, carpan: str = "",
           basamak: int = 2) -> str:
    """Sayiyi birimiyle yazar: "%2,6", "181 bin", "−1.216,6 milyar".

    ISARET YUZDENIN ONUNDE: "%−0,30" degil "−%0,30". Turkce'de yuzde
    isareti sayidan once gelir, eksi ondan da once.
    """
    if x is None:
        return "—"
    if birim != "%":
        return _virk(x, basamak) + (f" {carpan}" if carpan else "")
    return ("−" if x < 0 else "") + f"%{_virk(abs(x), basamak)}"


def _fark_sozu(x: float, birim: str, carpan: str = "",
               basamak: int = 2) -> str:
    """Fark ifadesi. "PUAN" YALNIZCA ORAN SERILERINDE.

    Ticaret dengesi 1.929'dan -3.018'e giderken fark "4.947 puan"
    degildir -- puan bir ORAN farkinin birimi. Oransiz serilerde
    yalnizca sayi yaziliyor.

    BIRIMSIZ FARK ACIKCA ISARETLENIYOR. Olculdu: cikplak sayi gorunce
    dil modeli birim uyduruyordu -- "12,42 puan geriledi" yazdi, oysa
    isten cikarma sayisiydi. "birim yok" notu hem okur icin dogru hem
    modele acik bir sinir.
    """
    if birim == "%":
        return f"{_virk(abs(x), basamak)} puan"
    if carpan:
        return f"{_virk(abs(x), basamak)} {carpan}"
    # Parantez ICINDE kullaniliyor: "(3,9 (birimsiz))" ic ice parantezdi.
    return f"{_virk(abs(x), basamak)}; birimsiz"


def ozet(v: VeriBasligi) -> str:
    """Turkce olcum cumlesi. YORUM YOK.

    "Beklentinin 0,3 puan altinda" bir cikarma islemidir.
    "Zayif geldi" bir yorumdur ve uretilmez: zayifligin esigini kim
    koyuyor sorusu cevapsizdir.
    """
    p = [f"Açıklanan değer {_deger(v.gelen, v.birim, v.carpan, v.basamak)}."]
    if v.beklenti is not None:
        f = v.beklenti_farki
        yon = ("beklentiyle aynı" if abs(f) < 1e-9
               else ("beklentinin üzerinde" if f > 0 else "beklentinin altında"))
        p.append(f"Beklenti {_deger(v.beklenti, v.birim, v.carpan, v.basamak)}; "
                 f"{yon}"
                 + ("" if abs(f) < 1e-9 else f" ({_fark_sozu(f, v.birim, v.carpan, v.basamak)})")
                 + ".")
    if v.onceki is not None:
        d = v.donem_farki
        yon = ("değişmedi" if abs(d) < 1e-9
               else ("yükseldi" if d > 0 else "geriledi"))
        p.append(f"Önceki dönem {_deger(v.onceki, v.birim, v.carpan, v.basamak)}; "
                 f"{yon}"
                 + ("" if abs(d) < 1e-9 else f" ({_fark_sozu(d, v.birim, v.carpan, v.basamak)})")
                 + ".")
    return " ".join(p)


def temiz_baslik(baslik: str) -> str:
    """Kaynak onekini kaldirir. Kunye sayfada ayrica basiliyor."""
    return ONEK.sub("", baslik).strip()


def turkce_baslik(v: VeriBasligi, ad_tr: str) -> str:
    """Cozulmus veri basligini Turkce KURAR -- cevirmez.

    Makine cevirisi bu kalibi bozuyordu:

        "Italian Industrial Production MoM Actual -1.0% (Forecast 0.3%)"
        -> "Italyan Sanayi Uretimi Gerceklesen Aylik % -1.0 (Tahmin %0.3"

    Sayilar Ingilizce bicimde kaliyor (nokta ondalik), yuzde isareti
    yer degistiriyor ve kelime sirasi bozuluyor. Cozum ceviriyi
    duzeltmek degil: sayilari CEVIRMEMEK. Gosterge ADI cevriliyor,
    rakamlar bizim bicimimizle yeniden yaziliyor.
    """
    # CEVIRI ARTIGI ETIKET. Ceviri motoru bazen ic isaretini geri
    # veriyor: "İlk işsizlik talepleri<g id="1"/>" basligi ve paylasim
    # etiketleri yayimlandi (olculdu, 2026-12-18; depoda 13 baslik).
    ad_tr = _ETIKET.sub("", ad_tr).strip()
    p = f"{ad_tr}: {_deger(v.gelen, v.birim, v.carpan, v.basamak)}"
    ek = []
    if v.beklenti is not None:
        ek.append(f"beklenti {_deger(v.beklenti, v.birim, v.carpan, v.basamak)}")
    if v.onceki is not None:
        ek.append(f"önceki {_deger(v.onceki, v.birim, v.carpan, v.basamak)}")
    return p + (" — " + ", ".join(ek) if ek else "")


#: Ceviri motorunun ic isaretleri ("<g id="1"/>"). Gosterge adinda HTML
#: olmaz; ne bulunursa artik.
_ETIKET = re.compile(r"<[^<>]{0,60}>")


def onar(baslik: str, baslik_kaynak: str) -> tuple[str, str] | None:
    """Kayitli veri basligini BUGUNKU kurallarla yeniden kurar.

    Doner: (baslik, ozet) ya da None (veri basligi degil / ad yok).

    Basliklar URETIMDE bir kez kuruluyor ve depoda kaliyor; bu
    dosyadaki bir duzeltme ("181k" -> "181 bin") eski kayitlara
    kendiliginden yansimaz. Gosterge ADININ cevirisi kayitli basliktan
    (ilk ": " oncesi) aliniyor -- yeniden ceviri yok, kota yok.
    """
    v = coz(baslik_kaynak or "")
    if v is None or ": " not in (baslik or ""):
        return None
    ad = _ETIKET.sub("", baslik.split(": ", 1)[0]).strip()
    if not ad:
        return None
    return turkce_baslik(v, ad), ozet(v)


def kaydi_onar(h: dict) -> bool:
    """Haber kaydinin baslik ve ozetini YERINDE onarir. Degistiyse True.

    TEK YERDE, CUNKU IKI TUKETICI VAR
    ---------------------------------
    Onarim yalnizca sayfa uretiminde (`insa.tazele`) yapiliyordu. AI
    yorumu ureten hat (`uret_ai_yorum.py`) arsiv kaydini ham haliyle
    okuyordu. Sonuc, olculdu (2026-12-19, art arda iki kosu):

        model girdisi : "Acıklanan deger 181,00."   (depodaki eski bicim)
        sayfa         : "Acıklanan deger 181 bin."  (onarilmis)

    Model "181,00" yazdi, kapi (`yorum_denetimi`) sayfada bulamadi,
    yorum silindi, site yeniden uretildi -- ve bir sonraki kosuda ayni
    girdiyle ayni yorum yeniden yazildi. Her kosuda bir AI cagrisi ve
    bir tam yeniden uretim, sonsuza dek.

    Kural: modelin gordugu metin okurun gordugu metinle AYNI olmali.
    Ikisi de bu islevi cagiriyor.
    """
    if not h.get("baslik") or not h.get("baslik_kaynak"):
        return False
    o = onar(h["baslik"], h["baslik_kaynak"])
    if not o:
        return False
    h["baslik"] = o[0]
    if (h.get("ozet") or "").startswith("Açıklanan değer"):
        h["ozet"] = o[1]
    return True


#: Gosterge adindaki donem eklerinin Turkcesi. Ceviriye birakildiginda
#: "YoY" cogu zaman oldugu gibi kaliyor ya da "Yillik Yillik" oluyor.
_DONEM_EKI = (
    (re.compile(r"\s*\bYoY\b", re.I), " (yıllık)"),
    (re.compile(r"\s*\bMoM\b", re.I), " (aylık)"),
    (re.compile(r"\s*\bQoQ\b", re.I), " (çeyreklik)"),
    (re.compile(r"\s*\bWoW\b", re.I), " (haftalık)"),
    (re.compile(r"\s*\bYTD\b", re.I), " (yıl başından beri)"),
)


def ad_ayir(ad: str) -> tuple[str, str]:
    """Gosterge adini "cevrilecek kisim" ve "Turkce donem eki" olarak
    ayirir. Donem eki ceviriye HIC girmiyor."""
    ek = ""
    for desen, tr in _DONEM_EKI:
        if desen.search(ad):
            ek = tr
            ad = desen.sub("", ad)
            break
    return ad.strip(), ek
