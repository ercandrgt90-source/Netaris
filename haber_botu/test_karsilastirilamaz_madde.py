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

print("6. ESKI CEYREK SAYFASI: %1000 USTU DEGISIM MODELSIZ ONARILIYOR")
# Olculdu (2026-12-30): kuyruktaki 76 sayfanin 74'u eski ceyrekti;
# yeniden uretim yalnizca son donemi yazar.
oz = ("Hasılatın %23,0 artması brüt kârın %2781,7 yükselmesine yol açtı; "
      "net borç %5434,1 artarak 1,2 milyar TL'ye çıktı. Net kâr marjı "
      "%4439,4 yükselerek zirve yaptı. Aktif toplamı %189,4 yükseldi. FAVÖK ve net kârda sırasıyla %113,5 ve %1336,6 "
      "artış görüldü.")
deg6 = DEG.replace("| Hasılat | -%11,9 |",
                   "| Hasılat | %23,0 |\n| Yatırım harcaması | %92112,5 |"
                   "\n| Finansman gideri | -%1.336,6 |")
s = sayfa2(oz, deg6)
y, n = T.buyuk_degisimi_onar(s)
esit("| Yatırım harcaması | karşılaştırılamaz |" in y
     and "| Finansman gideri | karşılaştırılamaz |" in y, True,
     "tablo hucresi (binlik ayracli dahil) karsilastirilamaz oldu")
esit("| Hasılat | %23,0 |" in y, True, "esik alti hucre duruyor")
esit("brüt kârın yükselmesine" in y and "%2781,7" not in y, True,
     "ozette degisim sayisi dustu, cumle kaldi")
esit("net borç artarak 1,2 milyar" in y, True, "'artarak' kalibi")
esit("Net kâr marjı %4439,4 yükselerek" in y, True,
     "fiilli marj seviyesine dokunulmadi")
esit("Aktif toplamı %189,4 yükseldi" in y, True, "esik alti degisim duruyor")
esit("| Net kâr marjı | -%4439,4 |" in y, True, "sektor tablosu ayni")
esit("sırasıyla %113,5 ve %1336,6" in y, True,
     "siralama baglaminda dokunulmadi")
esit(n, 2 + 2 * 2, "sayi: 2 hucre + on bilgi ve ozette ikiser sayi")
esit(T.buyuk_degisimi_onar(y), (y, 0), "ikinci gecis bos (esgucluluk)")
_i = kaynak.index("if n.yuzde_kirp:")
esit("buyuk_degisimi_onar(_y)" in kaynak[_i:_i + 3000], True,
     "--yuzde-kirp gecisi buyuk degisimi de onariyor")

print("7. KURAL OZETI BOSSA TABLONUN SOYLEDIGI")
# EUKYO: Finans'ta kurallar bastirili, ROE medyani taban altinda.
once7 = NS(hasilat=0.06 * M, net_kar=0.01 * M, brut_kar=0.02 * M)
simdi7 = NS(hasilat=0.005 * M, net_kar=-0.006 * M, brut_kar=0.001 * M)
m7 = U.kural_ozeti(simdi7, once7, {"roe": -11.4}, {"roe": 0.13}, "Finans")
esit(m7.startswith("Hasılat, brüt kâr ve net kâr bir yıl öncesiyle karşılaştırılamıyor"),
     True, "yedek cumle kalemleri sayiyor")
import bilanco_yorum                   # noqa: E402
esit(bilanco_yorum.celiskili_cumleler(
    m7, {}, U.karsilastirilamaz_kalemler(simdi7, once7)), [],
     "yedek cumle yon iddiasi tasimiyor")
esit(U.karsilastirilamaz_izi("## Özet\n\n" + m7 + "\n\n## X\n"), False,
     "yedek cumle yeniden uretim izi degil")
esit(U.kural_ozeti(NS(hasilat=5 * M), NS(hasilat=4.9 * M), {}, {}, "Finans"),
     "", "karsilastirilamaz kalem de yoksa bos")

print("")
if _kaldi:
    print(f"{_gecti} gecti, {_kaldi} KALDI")
    sys.exit(1)
print(f"TUM TESTLER GECTI ({_gecti})")
