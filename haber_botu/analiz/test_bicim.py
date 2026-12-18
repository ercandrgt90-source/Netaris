"""bicim.py testleri.

Buradaki kurallarin hepsi sessizce yanlis calisabilecek turden: yuzde
isaretinin yeri, ondalik ayraci, Turkce'ye ozgu buyuk/kucuk harf cevrimi.
Hicbiri hata firlatmiyor, sadece yanlis metin uretiyor -- bu yuzden test
edilmeleri sart.

Calistirma:  python analiz/test_bicim.py
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))

import bicim  # noqa: E402

_gecti = 0
_kaldi = 0


def esit(bulunan, beklenen, aciklama: str) -> None:
    global _gecti, _kaldi
    if bulunan == beklenen:
        _gecti += 1
        print(f"  gecti  {aciklama}")
    else:
        _kaldi += 1
        print(f"  KALDI  {aciklama}\n         beklenen: {beklenen!r}\n         bulunan : {bulunan!r}")


print("\nYuzde -- isaret sayinin ONUNDE, ondalik virgul")
esit(bicim.yuzde(40.0), "%40,0", "yuzde(40.0) -> %40,0")
esit(bicim.yuzde(9.44), "%9,4", "yuvarlama tek basamak")
esit(bicim.yuzde(40.0, isaretli=True), "+%40,0", "artili degisim")
esit(bicim.yuzde(-5.2, isaretli=True), "-%5,2", "eksili degisim -- isaret en basta")
# SIFIR DEGISIMDE ISARET YOK.
#
# Once "+%0,0" bekleniyordu ve bu, uygulamanin `d >= 0` davranisini
# kodlamaktan ibaretti -- gerekcesi yazili degildi.
#
# "+" bir YON iddiasi; sifir degisimde yon yok. Ayni sekilde "-%0,00"
# da ciktiyordu (yuvarlanınca sifirlanan negatif degerlerde) ve okur
# icin "eksi sifir" diye bir buyukluk bulunmuyor. Olculdu: 13 sayfada
# "-0,00 milyar TL" yaziyordu.
esit(bicim.yuzde(0.0, isaretli=True), "%0,0", "sifir degisimde ISARET YOK")
esit(bicim.yuzde(-0.004, isaretli=True, basamak=2), "%0,00",
     "yuvarlanınca sifirlanan negatif deger isaretsiz")
esit(bicim.sayi(-0.004, 2, isaretli=True), "0,00",
     "sayi(): negatif sifir isaretsiz")
esit(bicim.yuzde(None), "—", "eksik deger tire")
esit("40,0%" in bicim.yuzde(40.0), False, "Ingilizce bicim URETILMIYOR")

print("\nFaiz hassasiyeti -- ikinci ondalik baz puan demek")
esit(bicim.yuzde(4.68, basamak=2), "%4,68", "tahvil getirisi iki ondalik")
esit(bicim.yuzde(4.68), "%4,7", "varsayilan tek ondalik (fiyat/marj icin)")
esit(bicim.yuzde(4.675, basamak=2), "%4,67", "tam yarim -> bankaci yuvarlamasi (cift basamaga)")
esit(bicim.yuzde(4.676, basamak=2), "%4,68", "yarimin ustu yukari yuvarlanir")

print("\nTarih -- Turkce okunus")
esit(bicim.tarih("2026-07-27"), "27 Temmuz 2026", "ISO -> Turkce")
esit(bicim.tarih("2026-01-01"), "1 Ocak 2026", "yilin ilk gunu")
esit(bicim.tarih("2026-12-31"), "31 Aralık 2026", "yilin son gunu")
esit(bicim.tarih("gecersiz"), "gecersiz", "cozumlenemezse girdi aynen doner")
esit(bicim.tarih("2026-13-01"), "2026-13-01", "gecersiz ay -- uydurma ay adi yok")

print("\nCarpan ve puan")
esit(bicim.kat(2.8421), "2,84x", "carpan iki basamak")
esit(bicim.kat(None), "—", "eksik carpan")
esit(bicim.puan(-3.0), "-3,0 puan", "negatif puan degisimi")
esit(bicim.puan(0.3), "+0,3 puan", "pozitif puan degisimi isaretli")
esit(bicim.sayi(1234.5, 1), "1234,5", "ondalik ayraci virgul")

print("\nTurkce buyuk/kucuk harf -- Python'un varsayilani yanlis")
esit(bicim.buyuk("istanbul"), "İSTANBUL", "i -> İ (Python 'I' verirdi)")
esit(bicim.kucuk("İSTANBUL"), "istanbul", "İ -> i")
esit(bicim.kucuk("Kârlılık"), "kârlılık", "sapkali harf korunuyor")
esit(bicim.kucuk("Nakit akışı"), "nakit akışı", "kriter adi kucultme")
esit(bicim.bas_harf("işletme geliri"), "İşletme geliri", "bas harf i -> İ")
esit(bicim.bas_harf("zarardan kâra geçiş"), "Zarardan kâra geçiş", "bas harf z -> Z")
esit(bicim.bas_harf(""), "", "bos metin cokmez")

print("\nKisa unvan -- amac dogru kisaltma degil, YANLIS kisaltma uretmemek")
esit(bicim.kisa_ad("Örnek Çimento Sanayi A.Ş."), "Örnek Çimento",
     "hukuki bicim ve 'Sanayi' atiliyor")
esit(bicim.kisa_ad("Türk Hava Yolları A.O."), "Türk Hava Yolları",
     "uc sozcuklu ad korunuyor")
esit(bicim.kisa_ad("Ereğli Demir ve Çelik Fabrikaları T.A.Ş."), "Ereğli Demir",
     "baglacla bitmiyor")
esit(bicim.kisa_ad("Koç Holding A.Ş."), "Koç Holding",
     "'Holding' gunluk adin parcasi, atilmiyor")
esit(bicim.kisa_ad("A.Ş."), "A.Ş.", "her sey atilirsa unvan geri veriliyor")
esit(bicim.kisa_ad("Aselsan"), "Aselsan", "tek sozcuklu unvan")

# ---------------------------------------------------------------- baslik
#
# Kaynaklarin bir kismi tiklama icin yazilmis baslik veriyor. Buradaki
# ornekler uretimde gorulen gercek basliklar.
print("\nBaslik sadelestirme")
# TURKCE HARFLERLE yaziliyor: ASCII "I" Turkce'de "ı"ya doner ve bu
# DOGRU davranistir. Testi ASCII'ye cevirince beklenen deger yanlis
# oluyor ("Benzıne"), yani test modulun asil isini olcmuyor.
esit(bicim.baslik_sadelestir(
        "BENZİNE NE KADAR, KAÇ TL ZAM GELECEK? Güncel akaryakıt fiyatları"),
     "Benzine Ne Kadar, Kaç TL Zam Gelecek? Güncel akaryakıt fiyatları",
     "bagiran bolum baslik bicimine cevriliyor")
esit(bicim.baslik_sadelestir("TUIK acikladi: enflasyon belli oldu!"),
     "TUIK acikladi: enflasyon belli oldu",
     "sondaki unlem kalkiyor")
esit(bicim.baslik_sadelestir("Altin aciklamasi! Dev banka rakam verdi"),
     "Altin aciklamasi. Dev banka rakam verdi",
     "cumle ortasindaki unlem NOKTAYA doner -- silinirse cumleler yapisir")

# KURUM ADI BOZULMAMALI. Bu iki kisaltma yan yana gelince "bagirma"
# sanilip "Garanti Bbva, Gmtn" uretilmisti.
esit(bicim.baslik_sadelestir(
        "Garanti BBVA, GMTN programinda 10 milyon USD tahvil ihraci"),
     "Garanti BBVA, GMTN programinda 10 milyon USD tahvil ihraci",
     "yan yana iki kisaltma bagirma sayilmaz")
esit(bicim.baslik_sadelestir("TCMB faiz kararini acikladi"),
     "TCMB faiz kararini acikladi", "normal baslik degismez")
esit(bicim.baslik_sadelestir("ABD Tarim Disi Istihdam Ne Zaman?"),
     "ABD Tarim Disi Istihdam Ne Zaman?", "baslik bicimi bagirma degildir")
esit(bicim.baslik_sadelestir(""), "", "bos baslik")
esit(bicim.bagiriyor("Normal bir Turkce baslik"), False, "bagirmiyor")
esit(bicim.bagiriyor("TURKIYE EKONOMISI BUYUDU"), True, "bagiriyor")


print("\n" + "=" * 60)

# --------------------------------------------------------------------
# MANSET UZUNLUGU
# --------------------------------------------------------------------
#
# Olculdu: yayimlanan 31 basligin uzunlugu 110 karakteri asiyordu, en
# uzunu 231. Bunlar manset degil, tel-ajans uyarisinin cumlesinin
# tamamiydi.
_KISA = "Fed faizi sabit tuttu"
esit(bicim.manset_kisalt(_KISA), _KISA, "sinirin altindaki baslige dokunulmuyor")
esit(bicim.manset_kisalt(""), "", "bos baslik")

_ATIF = ("ABD Hazinesi, Iran Devrim Muhafizlari'ni finanse eden ve yasadisi "
         "finansmani saglayan kripto borsalarina yaptirim uyguluyor - Hazine Web Sitesi")
esit(bicim.manset_kisalt(_ATIF).endswith("uyguluyor"), True,
     "sondaki kaynak atfi atiliyor -- kaynak rozette zaten yaziyor")

_IKI = ("BMW'nin elektrikli donusumunde dev adim: Erken siparis rekoru uretimi "
        "hizlandirdi. Yeni BMW i3 Munih'te banttan indi")
esit(bicim.manset_kisalt(_IKI),
     "BMW'nin elektrikli donusumunde dev adim: Erken siparis rekoru uretimi hizlandirdi",
     "birden fazla cumle varsa ILKI aliniyor")

_SORU = ("TOKI Istanbul Kiralik Konut Projesi basliyor: Kiralik konut basvurulari "
         "ne zaman? Basvuru sartlari belli oldu mu?")
esit(bicim.manset_kisalt(_SORU).endswith("ne zaman?"), True,
     "soru isareti de cumle siniri sayiliyor")

# EN ONEMLI KURAL. Turkcede yuklem ve OLUMSUZLUK sonda: "gerektigini
# soyledi" ile "gerekmedigini soyledi" yalnizca son ekte ayriliyor.
# Ortadan kesilen bir Turkce cumle anlamsizlasmakla kalmaz, TERSINE
# donebilir. Tek cumlelik uzun baslik AYNEN birakilmali.
_TEK_CUMLE = ("BOJ Ozeti: Bir uye, Japonya'nin altta yatan enflasyon istikrarini "
              "tutarli seviyelerde gorup gormeyecegini olcmek icin orta ve uzun "
              "vadeli enflasyon beklentilerinin yuzde 2 civarinda sabit kalip "
              "kalmadigini incelemesi gerektigini soyledi")
esit(bicim.manset_kisalt(_TEK_CUMLE), _TEK_CUMLE,
     "TEK cumlelik uzun baslik KESILMIYOR -- anlam bozulur")
esit(len(bicim.manset_kisalt(_TEK_CUMLE)) > bicim.MANSET_SINIRI, True,
     "sinirin altina inemiyorsa uzun kalmak yanlis olmaktan iyidir")

# Onek konumundaki iki nokta atif SANILMAMALI: "Trump: ..." bir kaynak
# kuyrugu degil, basligin kendisi.
_ONEK = ("Trump: Iran, son 5 aylik askeri catisma sirasinda kendilerine verilen "
         "zararin tazminini istiyor")
esit(bicim.manset_kisalt(_ONEK), _ONEK, "bastaki 'Kaynak:' oneki korunuyor")


# IYELIK EKI SAYININ OKUNUSUNDAN. Olculdu (2026-12-17): uc uretici
# "{yuzde}'i" yaziyordu -- "%40'i", "%6'i" yayimlandi.
for _m, _b in (("%40", "%40'ı"), ("%6", "%6'sı"), ("%2", "%2'si"),
               ("%3", "%3'ü"), ("%9", "%9'u"), ("%10", "%10'u"),
               ("%45", "%45'i"), ("%100", "%100'ü"), ("%60", "%60'ı"),
               ("%20", "%20'si"), ("%40,0", "%40,0'ı"),
               ("%4,05", "%4,05'i"), ("%1.000", "%1.000'i"),
               ("%12,5", "%12,5'i"), ("—", "—")):
    esit(bicim.iyelik(_m), _b, f"iyelik {_m}")
for _m, _h, _b in (("%40", "yonelme", "%40'ına"), ("%2", "yonelme", "%2'sine"),
                   ("%9", "belirtme", "%9'unu"), ("%6", "belirtme", "%6'sını"),
                   ("%3", "yonelme", "%3'üne")):
    esit(bicim.iyelik(_m, _h), _b, f"iyelik {_m} {_h}")
# YAYIN SUZGECI: depodaki eski metin duzeliyor, baska eklere dokunmuyor.
esit(bicim.yuzde_eklerini_duzelt(
    "kârın %40'i; payın %3,4'ine denk; %6'ini; %45'i; %40'in; %5'inde"),
    "kârın %40'ı; payın %3,4'üne denk; %6'sını; %45'i; %40'in; %5'inde",
    "eski metin yayında düzeliyor, diğer eklere dokunulmuyor")
esit(bicim.yuzde_eklerini_duzelt("%2'sine"), "%2'sine", "doğru ek değişmiyor")
# Kaynakta sabit ek kalmasin: bicimlenmis sayiya yapisik "'i".
import re as _re  # noqa: E402
_kok = pathlib.Path(__file__).resolve().parent
for _ad in ("araci_kurum.py", "yazar.py"):
    _m = _re.findall(r"bicim\.yuzde\([^\n]*\)\}'[iıuü]",
                     (_kok / _ad).read_text(encoding="utf-8"))
    esit(_m, [], f"{_ad}: yüzdeye sabit iyelik eki yok")

# EKSI YUZDENIN ONUNDE -- isaretsiz cagride de. Olculdu (2026-12-18):
# "medyan %-1,1" (bilanco beslemesi), 40 analiz sayfasinda 95 ornek.
esit(bicim.yuzde(-1.13), "-%1,1", "isaretsiz negatif: eksi yuzdenin onunde")
esit(bicim.yuzde(-0.01), "%0,0", "sifira yuvarlanan negatif: isaret yok")
esit(bicim.yuzde(5.2), "%5,2", "pozitif degismedi")
_hatali = [d for d in (-0.06, -1.0, -12.345, -100.0)
           if "%-" in bicim.yuzde(d) or "%-" in bicim.yuzde(d, basamak=2)]
esit(_hatali, [], "hicbir negatifte '%-' yok")
esit(bicim.yuzde_isaretini_duzelt("negatiften %-6,5'e (%-1,5)"),
     "negatiften -%6,5'e (-%1,5)", "kayitli metin yayinda duzeliyor")
esit(bicim.yuzde_isaretini_duzelt("%10-%20 aralik, %-x"),
     "%10-%20 aralik, %-x", "rakamsiz tireye dokunulmuyor")

if _kaldi:
    print(f"{_kaldi} TEST KALDI, {_gecti} gecti")
    sys.exit(1)
print(f"TUM TESTLER GECTI ({_gecti})")
