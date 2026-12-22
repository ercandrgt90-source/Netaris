"""Baglam dogrulayicisi: sayi dogru mu degil, DOGRU YERDE mi.

BU DOSYA NEDEN VAR
------------------
Sayi kontrolu su soruyu soruyordu: "model bu sayiyi uydurdu mu?"
Sorulmasi gereken: "bu sayi BU HABERE ait mi?"

Fark somut olarak goruldu: Fed tutanaklari sayfasinda %31,75 yaziyordu.
Sayi gercekti (TCMB TUFE serisi), sayfada da vardi, uydurma degildi --
ama haber ABD'ydi.

Ayni sinif 2026-08 icinde uc katmanda tekrarladi (bolge
siniflandirmasi, takip kalemleri, acilis cumlesi) ve her seferinde
tek tek yamandi. Dorduncusu baska bir kombinasyonla geldi: yayimdaki
204 yorum tarandiginda 11 uyusmazlik cikti ve iceride bir de ECB
haberi vardi -- yani tek tek yamamanin bu sinifi bitirmedigi
olculerek gorundu.

Sinamalar IKI YONU birlikte tutuyor:
  * yabanci haberde yerli veri  -> YAKALANMALI
  * mesru "etkisi" anlatimi     -> YAKALANMAMALI
Ikincisi olmadan suzgec, sitenin en degerli icerigini (Fed karari
Turkiye'yi nasil etkiler) engellerdi.
"""

from __future__ import annotations

import pathlib
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from analiz import baglam  # noqa: E402

_gecti = 0
_kaldi = 0


def esit(bulunan, beklenen, aciklama: str) -> None:
    global _gecti, _kaldi
    if bulunan == beklenen:
        _gecti += 1
        print(f"  gecti  {aciklama}")
    else:
        _kaldi += 1
        print(f"  KALDI  {aciklama}\n         beklenen: {beklenen!r}"
              f"\n         bulunan : {bulunan!r}")


# --------------------------------------------------------------------
# ULKE COZUMLEME
# --------------------------------------------------------------------
esit(baglam.seri_ulkesi("TP.TUKFIY2025.GENEL"), "TR", "TP.* onegi -> TR")
esit(baglam.seri_ulkesi("CPIAUCNS"), "US", "ABD TUFE -> US")
esit(baglam.seri_ulkesi("DCOILBRENTEU"), "GLOBAL", "Brent -> GLOBAL")
esit(baglam.seri_ulkesi("BILINMEYEN_KOD"), "", "bilinmeyen -> karar yok")

esit(baglam.haber_ulkesi("Herhangi bir baslik", "Fed"), "US",
     "kurum en guclu isaret")
esit(baglam.haber_ulkesi("BoJ faiz artiracak mi?", "Ekonomim"), "JP",
     "basliktan ulke")
esit(baglam.haber_ulkesi("Rastgele bir baslik", "Ekonomim", "TR"), "TR",
     "isaret yoksa bolge")
esit(baglam.haber_ulkesi("Rastgele bir baslik", "Ekonomim", "DUNYA"), "",
     "DUNYA bir ulke DEGIL -- karar verilmiyor")


# --------------------------------------------------------------------
# UYUSMAZLIK -- gercek depoya karsi.
#
# Depo yoksa bu blok atlaniyor: testin CI disinda da calisabilmesi
# gerekiyor ve depo bir kaynak dosyasi degil, uretilen veri.
# --------------------------------------------------------------------
if baglam.DEPO.exists():
    _b = sqlite3.connect(f"file:{baglam.DEPO}?mode=ro", uri=True)

    def _var(metin, baslik, kurum="", bolge="", haber_metni=""):
        return baglam.uyusmazlik(_b, metin, baslik, kurum, bolge,
                                 haber_metni=haber_metni) is not None

    # YAKALANMALI: yabanci haber, bastan sona yerli veri.
    esit(_var("Temmuz 2026 verisine göre TÜFE yıllık %31,75; "
              "çekirdek enflasyon %29,91.",
              "Fed tutanakları: birkaç üye faiz artışını savundu",
              "Ekonomim", "DUNYA"),
         True, "ABD haberi + yalniz TR verisi -> uyusmazlik")

    esit(_var("ABD işsizlik oranı %4,10 seviyesinde.",
              "TCMB faizi sabit tuttu", "TCMB", "TR"),
         True, "TR haberi + yalniz US verisi -> uyusmazlik")

    # ------------------------------------------------------------
    # HABERIN KENDI SAYISI SERI ALINTISI DEGILDIR
    #
    # Kontrol, metindeki her sayiyi BIZIM SERIMIZDEN alinmis
    # varsayiyordu. Oysa sayi cogu zaman haberin kendi ozetinden
    # geliyor ve `sayiyi_coz` onu son 400 gunun butun serilerinde
    # ariyor: "0,3", "1,86", "4,7" gibi sik degerler rastlantiyla tek
    # bir yabanci seriye eslesiyor ve "birden fazla ulke -> karar
    # verme" korumasi da devreye girmiyor.
    #
    # OLCULDU (2026-09-15): bir kosudaki 32 uyusmazligin 17'si (%53)
    # boyleydi; ucu birden TURKIYE haberi, TURKIYE verisiydi.
    # Gunun butun retlerinin %76'si bu kontroldendi.
    # ------------------------------------------------------------
    _ozet = ("TÜİK verilerine göre inşaat üretimi temmuzda "
             "yıllık yüzde 4,7 azaldı.")
    esit(_var("İnşaat üretimi yüzde 4,7 geriledi; sektör daralıyor.",
              "İnşaat üretiminde daralma", "Ekonomist", "TR",
              haber_metni=_ozet),
         False, "haberin KENDI sayisi uyusmazlik SAYILMIYOR")
    # Ayni metin, haberin metni VERILMEZSE eski davranis surer.
    esit(_var("İnşaat üretimi yüzde 4,7 geriledi; sektör daralıyor.",
              "İnşaat üretiminde daralma", "Ekonomist", "TR"),
         True, "haber metni yoksa eski davranis (geriye uyum)")

    # KONTROL ZAYIFLATILMADI: asil yakalamasi gereken vaka, haberin
    # kendi metni GECILSE DE yakalaniyor. Fed vakasinda %31,75 haberin
    # ozetinde gecmiyor -- bizim ekledigimiz Turkiye panelinde geciyor.
    esit(_var("Temmuz 2026 verisine göre TÜFE yıllık %31,75; "
              "çekirdek enflasyon %29,91.",
              "Fed tutanakları: birkaç üye faiz artışını savundu",
              "Ekonomim", "DUNYA",
              haber_metni="Fed tutanaklarında üyeler faiz artışını savundu."),
         True, "Fed vakasi HALA yakalaniyor")
    # Haberin kendi metninde BASKA sayilar olmasi korumayi delmiyor.
    esit(_var("Temmuz 2026 verisine göre TÜFE yıllık %31,75.",
              "Fed tutanakları: birkaç üye faiz artışını savundu",
              "Ekonomim", "DUNYA",
              haber_metni="Toplantıya 12 üyeden 7'si katıldı."),
         True, "ilgisiz kendi sayilari korumayi DELMIYOR")

    # YAKALANMAMALI: haberin kendi ulkesinden veri var.
    esit(_var("ABD politika faizi %3,63 seviyesinde.",
              "Fed tutanakları", "Ekonomim", "DUNYA"),
         False, "ABD haberi + ABD verisi -> temiz")

    # YAKALANMAMALI: mesru "etkisi" anlatimi -- iki ulke birlikte.
    # Bu sinama olmadan suzgec sitenin en degerli icerigini engeller.
    esit(_var("ABD politika faizi %3,63; Türkiye'de TÜFE %31,75 ile "
              "ayrışmayı sürdürüyor.",
              "Fed kararı Türkiye piyasalarını nasıl etkiler",
              "Ekonomim", "DUNYA"),
         False, "iki ulke birlikte -> etkisi anlatimi, temiz")

    # YAKALANMAMALI: emtia her yerde serbest.
    esit(_var("Brent petrol 95,29 $ seviyesinde.",
              "Brent petrol yükselişini sürdürüyor", "Investing", "DUNYA"),
         False, "GLOBAL seri -> her haberde serbest")

    # YAKALANMAMALI: haberin ulkesi bilinmiyorsa karar verilmiyor.
    esit(_var("TÜFE yıllık %31,75.", "Belirsiz bir başlık",
              "Investing", "DUNYA"),
         False, "haber ulkesi bilinmiyor -> karar yok")

    # HASSASIYET: metin yuvarlanmis deger yaziyor, depo ham deger tutuyor.
    # Ilk yazimimda tam eslesme aradim ve asil vaka KACTI:
    #   depo 31.75409679  /  metin 31,75
    esit(baglam.seri_ulkesi(
        next(iter(baglam.sayiyi_coz(_b, 31.75, 2)), "")), "TR",
        "yuvarlanmis deger ham seriye baglaniyor")

# --------------------------------------------------------------------
# ULKE ADI KURUM ADINDAN ONCE GELIR.
#
# OLCULEN HATA (2026-08-22): "Brezilya merkez bankasi faiz indirimine
# ragmen..." haberi TR siniflandirildi; Rusya ve Cin merkez bankasi
# haberleri de. "merkez bankasi" isareti dogru ama FAZLA GENEL -- her
# ulkenin bir merkez bankasi var. Ulke adi daha belirleyici.
#
# Hata olay gruplamasini olcerken cikti: "TR:faiz:2026-08" grubunda bir
# Brezilya haberi duruyordu. Duzeltince baglam denetimi iki GERCEK
# ihlal daha buldu (Hindistan haberinde TR verisi, Rusya haberinde US
# verisi) -- yani yanlis ulke atamasi, uyusmazlik kontrolunu de kor
# birakiyordu.
# --------------------------------------------------------------------
esit(baglam.haber_ulkesi("Brezilya merkez bankası faiz indirdi"), "BR",
     "yabanci ulke + genel kurum adi -> ULKE kazanir")
esit(baglam.haber_ulkesi("Rusya Merkez Bankası faizi düşürdü"), "RU",
     "Rusya merkez bankasi -> RU")
esit(baglam.haber_ulkesi("Merkez Bankası faiz kararı ne zaman"), "TR",
     "ulke adi YOKSA genel kurum adi TR kalir")
esit(baglam.haber_ulkesi("TCMB faizi sabit tuttu"), "TR", "TCMB -> TR")

# --------------------------------------------------------------------
# YANLIS ATIF: Turkiye verisi yabanci ulkeye mal ediliyor
#
# `uyusmazlik` "ek ulke serbest" kuraliyla bunu GECIRIYORDU: yorum
# haberin ulkesinden bir sayi da andiysa kendi > 0 oluyordu. Olculdu
# (2026-12-22): "Kasim 2026'da Cin'in yillik TUFE %30,08" yayindaydi;
# 6464 yorumda 16 ayni sinif (Cin, Portekiz, BOJ, RBI, ECB, Fed).
# Kendi bellek DB'si: sinama canli depoya bagli olmamali.
# --------------------------------------------------------------------
_m = sqlite3.connect(":memory:")
_m.execute("CREATE TABLE gosterge (kod TEXT, deger REAL, tarih TEXT)")
_m.execute("CREATE TABLE fiyat (sembol TEXT, kapanis REAL, tarih TEXT)")
_m.execute("INSERT INTO gosterge VALUES ('TP.TUKFIY2025.GENEL', 30.0812,"
           " date('now','-10 days'))")
_m.execute("INSERT INTO gosterge VALUES ('TP.ISSIZLIK', 7.4,"
           " date('now','-10 days'))")
_m.execute("INSERT INTO gosterge VALUES ('CPIAUCNS', 2.71,"
           " date('now','-10 days'))")

_CIN = "Kasım 2026'da Çin'in yıllık TÜFE %30,08 seviyesine yükseldi."
esit(bool(baglam.yanlis_atif(_m, _CIN)), True,
     "acik atif: Cin cumlesinde TR TUFE -> yakalanir")
# Eski kural burada GECIRIYORDU: %2,71 haberin kendi ulkesinin (US)
# serisi, yani kendi > 0. Yeni kural ayni cagri icinde yakaliyor.
_ABD = ("ABD'de yıllık TÜFE %30,08 seviyesine yükseldi. "
        "ABD TÜFE endeksi %2,71.")
esit(bool(baglam.uyusmazlik(_m, _ABD, "ABD enflasyonu açıklandı")), True,
     "uyusmazlik da yakalar (haberin kendi ulkesi de anilsa bile)")
esit(bool(baglam.yanlis_atif(
         _m, "Kasım'da TÜFE yıllık %30,08 seviyesine yükseldi.",
         baslik="BOJ’dan Tamura faiz artışı sinyali verdi")), True,
     "ortuk atif: yabanci baslik (tipografik kesme) + ulkesiz cumle")
esit(bool(baglam.yanlis_atif(
         _m, "Kasım'da TÜFE yıllık %30,08 seviyesine yükseldi.",
         baslik="RBI beklentilerin üzerinde faiz artırdı")), True,
     "RBI basligi yabanci sayilir")
esit(baglam.yanlis_atif(
         _m, "Kasım'da TÜFE yıllık %30,08 seviyesine yükseldi.",
         baslik="TCMB faizi sabit tuttu"), None,
     "Turkiye haberinde ulkesiz TR verisi serbest")
esit(baglam.yanlis_atif(
         _m, "Fed faizi sabit tuttu; Türkiye'de yıllık TÜFE %30,08.",
         baslik="Fed faizi sabit tuttu"), None,
     "cumle Turkiye'yi aniyorsa karsilastirma serbest")
esit(baglam.yanlis_atif(
         _m, "ABD'de işsizlik oranı %7,4 oldu.", baslik="ABD istihdam"), None,
     "tek basamak: tesadufi eslesme sayilmaz (girdi iki basamak gonderir)")
esit(baglam.yanlis_atif(
         _m, "Çin'in TÜFE'si %30,08 oldu.", haber_metni="Çin TÜFE %30,08"),
     None, "haberin KENDI sayisi atif degil")
esit(baglam.yanlis_atif(
         _m, "Portekiz'de yıllık TÜFE %30,08 seviyesine yükseldi."
         ) is not None, True, "ek ulke listesi (Portekiz)")
esit(baglam.yabanci_haber("Çip hisseleriyle Asya borsaları toparlandı; "
                          "merkez bankası kararları bekleniyor"), True,
     "yabanci_haber: 'merkez bankasi' TR isaretine ragmen Asya yabanci")
esit(baglam.yabanci_haber("Merkez Bankası faiz kararı"), False,
     "yabanci_haber: isaret yoksa yabanci degil")
esit(baglam.yabanci_haber("Herhangi", "Fed"), True, "yabanci_haber: kurum")
esit(baglam.yabanci_haber("Çin büyüdü", "TCMB"), False,
     "yabanci_haber: kurum TR ise baslik ezilmez")

# --------------------------------------------------------------------
# YABANCI BASLIK -> sayfanin KENDI acilisi Turkiye TUFE'siyle kurulmaz.
# Olculdu (2026-12-22, yayindaydi): Cin, Portekiz ve Asya borsalari
# sayfalari ulke anmadan "Kasim 2026 verisine gore TUFE yillik %30,08"
# ile aciliyordu; Turkce yayin yapan kaynak bolgeyi "TR" yapiyordu.
# --------------------------------------------------------------------
for _b, _bek in (
        ("Çin, kredi faiz oranlarını 19. ay üst üste değiştirmedi", True),
        ("Portekiz Merkez Bankası büyüme tahminini yükseltti", True),
        ("Cumhurbaşkanı Erdoğan ABD'de: Trump'la görüşecek", False),
        ("Bakan Bayraktar'dan G20'de Trump ile görüşme", False),
        ("ABD Dışişleri Bakanı Rubio: İran ile çözüm yakın değil", True),
        ("Dışişleri: ABD'deki saldırıyı kınıyoruz", False),
        ("UEDAŞ'tan deprem tatbikatı", False),
        ("Ueda: faiz artabilir", True),
        ("GSS borçları siliniyor, istihdam teşviki uzatıldı", False),
        ("Gram altın 6 bin TL sınırında, gözler Fed'de", False),
        ("Fed kararı sonrası BIST 100 yükseldi", False)):
    esit(baglam.yabanci_baslik(_b), _bek, f"yabanci_baslik: {_b[:38]}")

import dosya as _dosya  # noqa: E402
if _dosya.DEPO.exists():
    _y = _dosya.kur("Enflasyon", "TR", baslik="Çin, kredi faiz oranlarını "
                    "19. ay üst üste değiştirmedi", ozetsiz=True)
    esit("TÜFE yıllık" in (_y.acilis or ""), False,
         "dosya.kur: yabanci baslikta Turkiye TUFE acilisi YOK")
    esit(bool(_y.turkiye), False, "dosya.kur: yabanci baslikta Turkiye paneli YOK")
    # Olumlu kontrol: yerli haberde acilis SURUYOR (kural fazla genis olmasin).
    _t = _dosya.kur("Enflasyon", "TR", baslik="Kasım ayı enflasyon "
                    "rakamları açıklandı", ozetsiz=True)
    esit("TÜFE yıllık" in (_t.acilis or ""), True,
         "dosya.kur: yerli haberde TUFE acilisi var")

print(f"\n{_gecti} gecti, {_kaldi} kaldi")
sys.exit(1 if _kaldi else 0)
