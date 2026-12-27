# -*- coding: utf-8 -*-
""""Öne çıkan ölçümler" tablonun "karşılaştırılamaz" kuralini tasir.

OLCULDU (2026-12-27): `one_cikan.bulgular` kurali `uret_bilanco_sayfa`
icindeki kopyasindan almiyordu. 73 sayfada tablo "| Net kâr |
karşılaştırılamaz |" derken madde "Net kâr reel olarak %17580,0 arttı"
diyordu (DGATE). EUKYO'nun kural ozeti tek maddesi bu oldugu icin her
gece "hasilat karşılaştırılamaz ama yön iddiası var" diye reddedildi.

Korunan iddialar:
  * kural TEK YERDE: `oranlar.karsilastirilamaz_mi`; sayfa ureticisi
    ayni nesneyi kullanir, `one_cikan` onu cagirir;
  * `bulgular` karsilastirilamaz hasilat/net kar icin madde uretmez,
    karsilastirilabilir olani uretmeye devam eder;
  * yayindaki sayfa kirpicisi tablo hucresine ya da %1000 esigine
    gore maddeyi siler, bos kalan alt baslik ve bolumu de siler,
    bolum DISINA dokunmaz, saglam sayfayi aynen birakir.

AG KULLANILMIYOR.
"""

from __future__ import annotations

import pathlib
import sys
from types import SimpleNamespace as NS

_KOK = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(_KOK), str(_KOK / "kaynak"), str(_KOK / "analiz"),
                str(_KOK / "ai")]

import bilanco_tazele as T             # noqa: E402
import one_cikan                       # noqa: E402
import oranlar                         # noqa: E402
import uret_bilanco_sayfa as U         # noqa: E402

_gecti = 0
_kaldi = 0


def esit(a, b, ad):
    global _gecti, _kaldi
    if a == b:
        _gecti += 1
        print(f"  gecti  {ad}")
    else:
        _kaldi += 1
        print(f"  KALDI  {ad}: {a!r} != {b!r}")


M = 1e9

print("1. KURAL TEK YERDE")
esit(U.karsilastirilamaz_mi is oranlar.karsilastirilamaz_mi, True,
     "uretici oranlar'daki kurali kullaniyor")
esit(U.KARSILASTIRILAMAZ_YUZDE, oranlar.KARSILASTIRILAMAZ_YUZDE, "esik ayni")
esit(U.SIFIRA_YAKIN_TL, oranlar.SIFIRA_YAKIN_TL, "taban ayni")
esit("karsilastirilamaz_mi" in pathlib.Path(one_cikan.__file__)
     .read_text(encoding="utf-8"), True, "one_cikan kurali cagiriyor")

print("2. BULGULAR KARSILASTIRILAMAZ KALEMI ATLIYOR")
# DGATE bicimi: net kar 0,0002 -> 0,03 milyar (sifira yakin taban).
once = NS(hasilat=5.9 * M, net_kar=0.0002 * M)
simdi = NS(hasilat=5.21 * M, net_kar=0.03 * M)
lehte, aleyhte = one_cikan.bulgular(simdi, once)
metin = [b.metin for b in lehte + aleyhte]
esit(any(m.startswith("Net kâr reel") for m in metin), False,
     "sifira yakin tabanli net kar maddesi yok")
esit(any(m.startswith("Hasılat reel") for m in metin), True,
     "karsilastirilabilir hasilat maddesi duruyor")
# %1000 ustu (taban sifira yakin degil).
lehte, aleyhte = one_cikan.bulgular(NS(hasilat=12 * M), NS(hasilat=1 * M))
esit([b.metin for b in lehte + aleyhte], [], "%1100 hasilat maddesi yok")
lehte, aleyhte = one_cikan.bulgular(NS(hasilat=9 * M), NS(hasilat=1 * M))
esit(len(lehte), 1, "%800 hasilat maddesi duruyor")

print("3. YAYINDAKI SAYFA KIRPICISI")
DIP = ("*Bu maddeler tablodaki ölçümlerden kural ile türetildi; her biri "
       "dayandığı rakamı taşıyor.*")


def sayfa(tablo_net, maddeler_lehte, maddeler_aleyhte, ek=""):
    s = ["---", "baslik: x", "---", "", "## Özet", "",
         "Net kâr reel olarak %17580,0 arttı ve bu özetin parçası.", "",
         f"## 2026 3. çeyrek {U.DEGISIM_BASLIGI}", "",
         "| Kalem | Reel değişim |", "| --- | ---: |",
         "| Hasılat | -%11,9 |", f"| Net kâr | {tablo_net} |", "",
         "## Öne çıkan ölçümler", ""]
    if maddeler_lehte:
        s += ["**Şirket lehine işleyenler**", ""]
        s += [f"- {m}" for m in maddeler_lehte] + [""]
    if maddeler_aleyhte:
        s += ["**Dikkat gerektirenler**", ""]
        s += [f"- {m}" for m in maddeler_aleyhte] + [""]
    s += [DIP, "", "## Sonraki bölüm", "", "Metin." + ek, ""]
    return "\n".join(s)


NET = "Net kâr reel olarak %17580,0 arttı."
HAS = "Hasılat reel olarak -%11,9 geriledi."
CARI = "Cari oran 1,06; kısa vadeli yükümlülükler dönen varlıkları aşıyor."

# Tablo hucresi "karşılaştırılamaz" -> madde gider.
s = sayfa("karşılaştırılamaz", [NET], [HAS, CARI])
y, n = T.karsilastirilamaz_maddeyi_kirp(s)
esit(n, 1, "tablo hucresi olcutu: bir madde")
esit("- " + NET in y, False, "net kar maddesi silindi")
esit("- " + HAS in y and "- " + CARI in y, True, "diger maddeler duruyor")
esit("**Şirket lehine işleyenler**" in y, False, "bos alt baslik silindi")
esit("**Dikkat gerektirenler**" in y, True, "dolu alt baslik duruyor")
esit("Net kâr reel olarak %17580,0 arttı ve bu özetin parçası." in y, True,
     "ozete dokunulmadi")
esit("\n\n\n" in y, False, "ust uste bos satir yok")

# Esik altinda ama tablo "karşılaştırılamaz" (sifira yakin taban,
# AVTUR bicimi): olcut TABLO HUCRESI, sayi degil.
_kucuk = "Net kâr reel olarak %16,6 arttı."
s = sayfa("karşılaştırılamaz", [_kucuk], [HAS])
y, n = T.karsilastirilamaz_maddeyi_kirp(s)
esit((n, "- " + _kucuk in y), (1, False),
     "tablo olcutu esik altindaki maddeyi de siliyor")

# Tablo hucresi sayi ama madde %1000 ustu -> madde gider (eski bicim).
s = sayfa("%17580,0", [NET], [HAS])
y, n = T.karsilastirilamaz_maddeyi_kirp(s)
esit((n, "- " + NET in y, "- " + HAS in y), (1, False, True),
     "esik olcutu: %1000 ustu madde silindi")

# Tek madde silinirse bolum tamamen gider.
s = sayfa("karşılaştırılamaz", [NET], [])
y, n = T.karsilastirilamaz_maddeyi_kirp(s)
esit("## Öne çıkan ölçümler" in y or DIP in y, False, "bos bolum silindi")
esit("## Sonraki bölüm" in y, True, "sonraki bolum duruyor")

# Saglam sayfa aynen kaliyor (sayi tutarliysa madde de tutarli).
s = sayfa("%68,2", ["Net kâr reel olarak %68,2 arttı."], [HAS])
esit(T.karsilastirilamaz_maddeyi_kirp(s), (s, 0), "saglam sayfa aynen")

# Bolum disindaki ayni bicimli satira dokunulmuyor.
s = sayfa("karşılaştırılamaz", [], [HAS], ek="\n- " + NET)
y, n = T.karsilastirilamaz_maddeyi_kirp(s)
esit((n, y), (0, s), "bolum disindaki madde bicimli satir korundu")

print("4. KIRPICI TEK GECISE BAGLI")
kaynak = pathlib.Path(T.__file__).read_text(encoding="utf-8")
_i = kaynak.index("if n.yuzde_kirp:")
esit("karsilastirilamaz_maddeyi_kirp(_y)" in kaynak[_i:_i + 3000], True,
     "--yuzde-kirp gecisi maddeyi de kirpiyor")

print("5. YENIDEN URETIM KUYRUGU SEVIYEYI DEGISIM SAYMIYOR")
# Olculdu: 22:30 ve 23:30 kosularinin yazdigi 23'er sayfanin 20'si
# ayni sayfalardi -- iz, yeniden uretimin degistiremedigi seviyelerdeydi.
KONUM = ("## Sektör içindeki konum\n\n| Oran | Şirket | Sektör medyanı |\n"
         "| --- | ---: | ---: |\n| Net kâr marjı | -%4439,4 | -%434,2 |\n"
         "| Özkaynak kârlılığı | %2500,0 | %12,0 |\n")
ONE = ("## Öne çıkan ölçümler\n\n**Dikkat gerektirenler**\n\n"
       "- Faaliyet nakit akışı net kârın -%18519 kadarı; kâr ile nakit "
       "üretimi ayrışıyor.\n")
DEG = (f"## 2026 3. çeyrek {U.DEGISIM_BASLIGI}\n\n| Kalem | Reel değişim |\n"
       "| --- | ---: |\n| Hasılat | -%11,9 |\n")


def sayfa2(ozet, deg=DEG):
    return ("---\nozet: " + ozet + "\n---\n\n## Özet\n\n" + ozet + "\n\n"
            + deg + "\n" + KONUM + "\n" + ONE + "\n## Son\n\nMetin.\n")


temiz = "Hasılat %11,9 geriledi."
esit(U.karsilastirilamaz_izi(sayfa2(temiz)), False,
     "sektor tablosu ve 'Öne çıkan' orani iz sayilmiyor")
esit(U.karsilastirilamaz_izi(sayfa2(
    "Net kâr marjı –%4439,4 (sektör medyanı -%434,2) seviyesinde.")), False,
     "ozet sektor tablosundaki seviyeyi aliyor: iz degil")
esit(U.karsilastirilamaz_izi(sayfa2(
    "Özkaynak kârlılığı %2.500,0 ile sektörün üzerinde.")), False,
     "'marj' gecmeyen seviye: sektor tablosuyla eslesiyor, iz degil")
esit(U.karsilastirilamaz_izi(sayfa2(
    "Net kâr marjının –%9.000,1'e (önceki –%7.000,2) inmesi.")), False,
     "ozetteki marj seviyesi (tabloda yok): iz degil")
esit(U.karsilastirilamaz_izi(sayfa2(
    "Faaliyet kârının %7018 artmasına yol açtı.")), True,
     "ozetteki degisim yuzdesi hala iz")
esit(U.ozet_kusuru(sayfa2("Faaliyet kârının %7018 artmasına yol açtı.")),
     True, "ozet_kusuru degisim yuzdesini goruyor")
esit(U.karsilastirilamaz_izi(sayfa2(temiz, DEG.replace(
    "| Hasılat | -%11,9 |", "| Hasılat | %10.813,1 |"))), True,
     "degisim tablosundaki yuzde hala iz")

print("")
if _kaldi:
    print(f"{_gecti} gecti, {_kaldi} KALDI")
    sys.exit(1)
print(f"TUM TESTLER GECTI ({_gecti})")
