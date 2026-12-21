"""Haber beslemeleri -- resmi kurumlar + Turk ekonomi yayinlari.

UC KAYNAK SINIFI
----------------
resmi_yerli  TCMB. Turkce, kamu belgesi, serbestce aktarilir.
resmi_yabanci Fed, ECB, SEC, EIA. Kamu belgesi; ceviri gerekir.
ticari       AA, Dunya, Ekonomim, BloombergHT, NTV, Haberturk, CNN Turk,
             TRT, Ekonomist, Investing. Telif sahibi haber kuruluslari.

TICARI KAYNAKLARDA KUNYE ZORUNLU
--------------------------------
RSS yayimlamak "basligi al, ozetle, bana baglanti ver" davetidir; "kaynagi
sil, kendi icerigin gibi sun" degil. Bir kurumun muhabirinin urettigi haberi
kunyesiz aktarmak FSEK kapsaminda da, kuruluslarin kullanim sartlarinda da
karsiligi olan bir sey. Bu yuzden `ticari=True` olan her ogede kaynak adi ve
baglanti SAKLANIR ve sayfada gosterilir.

Bizim ozgun katkimiz basligin kendisi degil, "piyasalarda neyi etkiler"
bolumu. O tamamen bize ait ve `gundem_yorum.py` uretir.

TICARI OGE HAK EDEREK GIRER
---------------------------
Resmi beslemede her sey ekonomidir; varsayilan konu yeter. Ticari beslemede
degil -- olculdu: "ekonomi" beslemelerinde Super Loto sonuclari, antik kent
kazisi, spiker istifasi ve savas kayip haberleri cikti. Bu yuzden ticari
ogede POZITIF eslesme sarti var: `konu_bul` bir ekonomi konusu bulamazsa oge
alinmaz. Varsayilana dusurmek, gundemin cop kutusuna donmesi demekti.

BAYAT OGE
---------
Bazi yayinlar arama motoru icin surekli guncellenen sayfalari beslemede
tutuyor -- "Petrol fiyatlari 25 Mayis" agustosta hala geliyordu. Ticari
ogelerde GECERLILIK_GUN'den eski olanlar aliniyor degil.

AYNI HABER, BES KAYNAK
----------------------
Turist harcamasi haberi AA, Dunya, Ekonomim ve TRT'de ayni gun ayri
basliklarla cikti. Adrese gore tekilleme bunu yakalamaz. Baslik imzasina
gore ikinci bir tekilleme var; Turkce'nin ekleri yuzunden kelimeler
govdeye kirpilarak karsilastiriliyor ("turistler" ve "turistlerden" ayni).
"""

from __future__ import annotations

import concurrent.futures as _cf
import html
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

import httpx

BASLIKLAR = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/121.0.0.0 Safari/537.36",
    "Accept": "application/rss+xml, application/xml, text/xml, */*",
}
ZAMAN_ASIMI = 25.0

#: Ticari ogelerde bu yastan eski olanlar alinmaz.
GECERLILIK_GUN = 7

_TCMB = ("https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR"
         "/Bottom+Menu/Diger/RSS/")

#: (kod, kisa ad, tam ad, adres, varsayilan konu, dil, ticari)
#:
#: SIRA EDITORYALDIR. Ayni haber birden fazla kaynakta oldugunda listede
#: ONCE gelen kaynak tutulur: once resmi kurum, sonra ekonomiye adanmis
#: yayinlar, en sonda genel yayinlarin ekonomi servisi.
#:
#: Varsayilan konu `foto.KONU_ARAMA` anahtarlarindan biri OLMAK ZORUNDA --
#: yoksa habere fotograf secilemez. Test bunu dogruluyor.
BESLEMELER = (
    # --- Resmi, yerli ---
    ("TCMB_BASIN", "TCMB", "Türkiye Cumhuriyet Merkez Bankası",
     _TCMB + "Basin+Duyurulari", "Para politikası", "tr", False),
    ("TCMB_PPK", "TCMB", "Türkiye Cumhuriyet Merkez Bankası",
     _TCMB + "PPK+Kararlari", "Para politikası", "tr", False),
    ("TCMB_VERI", "TCMB", "Türkiye Cumhuriyet Merkez Bankası",
     _TCMB + "Veriler", "Para politikası", "tr", False),
    ("TCMB_KONUSMA", "TCMB", "Türkiye Cumhuriyet Merkez Bankası",
     _TCMB + "Baskanin+Konusmalari", "Para politikası", "tr", False),
    ("TCMB_YAYIN", "TCMB", "Türkiye Cumhuriyet Merkez Bankası",
     _TCMB + "Yayinlar", "Para politikası", "tr", False),

    # --- Resmi, yabanci ---
    ("FED_PARA", "Fed", "Federal Reserve",
     "https://www.federalreserve.gov/feeds/press_monetary.xml",
     "Para politikası", "en", False),
    ("FED_BASIN", "Fed", "Federal Reserve",
     "https://www.federalreserve.gov/feeds/press_all.xml",
     "Düzenleme", "en", False),
    ("ECB", "ECB", "Avrupa Merkez Bankası",
     "https://www.ecb.europa.eu/rss/press.html", "Para politikası", "en", False),
    ("SEC", "SEC", "ABD Menkul Kıymetler ve Borsa Komisyonu",
     "https://www.sec.gov/news/pressreleases.rss", "Düzenleme", "en", False),
    ("EIA", "EIA", "ABD Enerji Bilgi İdaresi",
     "https://www.eia.gov/rss/todayinenergy.xml", "Enerji", "en", False),

    # --- Resmi, yabanci: IKINCI DALGA -----------------------------------
    #
    # NEDEN EKLENDILER
    # Kaynak sayisi degil, KONU DENGESI sorunluydu. Olculdu
    # (2026-08-24), 28 beslemenin konu dagilimi:
    #
    #     Sirket haberleri 12 | Para politikasi 7 | Kripto 4
    #     Duzenleme 2 | Borsa 2 | Enerji 1
    #     Bankacilik 0 | Dis ticaret 0 | Jeopolitik 0
    #
    # Yani sitenin tanimladigi on yedi konudan ucu HIC beslenmiyordu.
    # Bir konunun sayfasi var ama haberi yoksa, okur bos rafla
    # karsilasiyor -- kripto tarafinda yasananin aynisi.
    #
    # NEDEN HEPSI RESMI KURUM
    # Ucu birden ayni anda saglaniyor: (1) ucretsiz ve surekli,
    # (2) `ticari=False`, yani kunye/280 karakter kisitina girmiyor,
    # (3) birincil kaynak -- ikinci elden aktarim degil. Ticari
    # yayinlar bu uclusunun hicbirini vermiyor.
    #
    # HEPSI YOKLANDI (2026-08-24): robots.txt besleme yolunu
    # engellemiyor, adres 200 donuyor ve oge tasiyor. Yoklamada
    # BIS ELENDI -- `bis.org/robots.txt` doclist yolunu engelliyor;
    # calisiyor olmasi kullanabilecegimiz anlamina gelmez.
    #
    # Elenen digerleri teknik sebeple: IMF, OECD, BLS, OPEC, RBA,
    # USDA, FERC 403 donuyor; IEA, Eurostat, Bundesbank, Norges Bank,
    # Dunya Bankasi RSS ucunu kaldirmis (404).
    #
    # ALINMAYANLAR, EDITORYAL SEBEPLE
    # Bank of Canada, Riksbank ve Hindistan Merkez Bankasi calisiyor
    # ama alinmadi: para politikasi zaten en kalabalik konu ve bu
    # ucunun karari Turk okurun portfoyune degmiyor. NOAA ve BM
    # kalkinma akisi da calisiyor; ikisi de piyasaya deymeyen
    # gundem tasiyor. Kaynak eklemek serbest, GURULTU eklemek degil.
    ("BOE", "BoE", "İngiltere Merkez Bankası",
     "https://www.bankofengland.co.uk/rss/news", "Para politikası", "en", False),
    ("BOJ", "BoJ", "Japonya Merkez Bankası",
     "https://www.boj.or.jp/en/rss/whatsnew.xml", "Para politikası", "en", False),
    # BANKACILIK KONUSU HALA BESLEMESIZ -- ve bilerek.
    #
    # Avrupa Bankacilik Otoritesi (eba.europa.eu/rss.xml) yoklandi:
    # calisiyor, robots.txt engellemiyor, tarih alani duzgun. Ama on
    # ogenin SEKIZI "EBA E-mail alert 6 August, 2026" kalibinda -- bu
    # bir haber degil, bulten listesi. Baslikta ne karar var ne konu.
    #
    # Bos bir konuyu doldurmak icin gurultu eklemek, konuyu bos
    # birakmaktan kotudur: okur rafi dolu gorup aciyor ve iceride
    # okunacak sey bulamiyor. Bankacilik icin ICERIK tasiyan bir
    # kaynak bulunana kadar besleme eklenmiyor.
    ("ESMA", "ESMA", "Avrupa Menkul Kıymetler ve Piyasalar Otoritesi",
     "https://www.esma.europa.eu/rss.xml", "Düzenleme", "en", False),
    ("FCA", "FCA", "Birleşik Krallık Finansal Davranış Otoritesi",
     "https://www.fca.org.uk/news/rss.xml", "Düzenleme", "en", False),
    # Dis ticaret konusunun ILK iki beslemesi. Gumruk vergisi
    # haberleri 2026 boyunca piyasayi dogrudan hareket ettirdi ve
    # bizde birincil kaynagi yoktu.
    ("WTO", "DTÖ", "Dünya Ticaret Örgütü",
     "https://www.wto.org/library/rss/latest_news_e.xml",
     "Dış ticaret", "en", False),
    ("USTR", "USTR", "ABD Ticaret Temsilciliği",
     "https://ustr.gov/rss.xml", "Dış ticaret", "en", False),
    # Enerjinin tek beslemesi EIA idi ve o VERI kurumu -- politika
    # tarafini yazmiyor. DOE arz kararlarini ve santral/sebeke
    # mudahalelerini duyuruyor.
    ("DOE", "DOE", "ABD Enerji Bakanlığı",
     "https://www.energy.gov/rss/articles.xml", "Enerji", "en", False),

    # --- Kuresel makro akis ---
    #
    # FinancialJuice, sitesinde RSS baglantisini KENDISI yayimliyor
    # (feed.ashx?xy=rss). Diger ticari kaynaklarla ayni kurala tabi:
    # `ticari=True`, yani sayfada kunye ve kaynaga baglanti ZORUNLU.
    #
    # Iki sebeple degerli:
    #   1. Dunya sekmesini gercekten dolduruyor -- kuresel veri
    #      aciklamalari ve jeopolitik gelismeler dakika dakika.
    #   2. Basliklarin bir kismi "Actual X (Forecast Y, Previous Z)"
    #      kalibinda geliyor, yani BEKLENTIYI de tasiyor. Ucretsiz
    #      konsensus verisi bulunamadigi icin cevapsiz kalan "beklenti
    #      neydi" sorusu bu kaynakta cevaplaniyor.
    ("FJUICE", "FinancialJuice", "FinancialJuice",
     "https://www.financialjuice.com/feed.ashx?xy=rss",
     "Şirket haberleri", "en", True),

    # --- KRIPTO ---
    #
    # NEDEN EKLENDI
    # Site "Kripto varliklar" konusunu tanimliyor, teknik sayfalarinda
    # BTC/ETH/PAXG serisi var ve fiyat seridinde de gorunuyorlar --
    # ama HABER TARAFINDA hicbir kaynak yoktu. Konu vardi, icerigi
    # yoktu.
    #
    # NEDEN BU DORDU
    # Dordu de RSS veriyor, hicbirinin robots.txt'i besleme yolunu
    # engellemiyor (olculdu, 2026-08-23) ve dordu de kripto
    # gazeteciligine adanmis yayinlar -- genel yayinlarin kripto
    # servisinden daha az gurultu tasiyorlar.
    #
    # Hepsi TICARI: kaynak adi ve baglanti sayfada gorunur basiliyor,
    # ozet 280 karakterle sinirli (bkz. `insa.tazele`). Ayni kural
    # butun ticari kaynaklarda gecerli.
    #
    # SIRA: The Block once, cunku kurumsal/duzenleme tarafina agirlik
    # veriyor ve bizim okurumuz icin fiyat yorumundan daha degerli.
    ("BLOCK", "The Block", "The Block",
     "https://www.theblock.co/rss.xml",
     "Kripto varlıklar", "en", True),
    ("COINDESK", "CoinDesk", "CoinDesk",
     "https://www.coindesk.com/arc/outboundfeeds/rss/",
     "Kripto varlıklar", "en", True),
    ("COINTG", "Cointelegraph", "Cointelegraph",
     "https://cointelegraph.com/rss",
     "Kripto varlıklar", "en", True),
    ("DECRYPT", "Decrypt", "Decrypt",
     "https://decrypt.co/feed",
     "Kripto varlıklar", "en", True),

    # --- Ticari, ekonomiye adanmis ---
    ("AA_EKO", "AA", "Anadolu Ajansı",
     "https://www.aa.com.tr/tr/rss/default?cat=ekonomi",
     "Şirket haberleri", "tr", True),
    ("DUNYA", "Dünya", "Dünya Gazetesi",
     "https://www.dunya.com/rss?dunya-ekonomi",
     "Şirket haberleri", "tr", True),
    ("EKONOMIM", "Ekonomim", "Ekonomim",
     "https://www.ekonomim.com/rss", "Şirket haberleri", "tr", True),
    ("BLOOMBERGHT", "BloombergHT", "Bloomberg HT",
     "https://www.bloomberght.com/rss", "Şirket haberleri", "tr", True),
    ("EKONOMIST", "Ekonomist", "Ekonomist",
     "https://www.ekonomist.com.tr/rss", "Şirket haberleri", "tr", True),
    ("INVESTING", "Investing", "Investing.com Türkiye",
     "https://tr.investing.com/rss/news_14.rss", "Borsa", "tr", True),
    ("INVESTING_GN", "Investing", "Investing.com Türkiye",
     "https://tr.investing.com/rss/news.rss", "Borsa", "tr", True),

    # --- Ticari, genel yayinlarin ekonomi servisi ---
    ("TRT_EKO", "TRT Haber", "TRT Haber",
     "https://www.trthaber.com/ekonomi_articles.rss",
     "Şirket haberleri", "tr", True),
    ("NTV_EKO", "NTV", "NTV",
     "https://www.ntv.com.tr/ekonomi.rss", "Şirket haberleri", "tr", True),
    ("HABERTURK_EKO", "Habertürk", "Habertürk",
     "https://www.haberturk.com/rss/ekonomi.xml",
     "Şirket haberleri", "tr", True),
    ("CNNTURK_EKO", "CNN Türk", "CNN Türk",
     "https://www.cnnturk.com/feed/rss/ekonomi/news",
     "Şirket haberleri", "tr", True),
    ("MILLIYET_EKO", "Milliyet", "Milliyet",
     "https://www.milliyet.com.tr/rss/rssnew/ekonomirss.xml",
     "Şirket haberleri", "tr", True),
    ("SABAH_EKO", "Sabah", "Sabah",
     "https://www.sabah.com.tr/rss/ekonomi.xml",
     "Şirket haberleri", "tr", True),
)


#: Turkce harfleri ASCII karsiligina indirir.
#:
#: DIKKAT -- once `translate`, SONRA `lower()`. Ters sirada "İ" bozulur:
#: Python `"İ".lower()` icin iki kod noktasi ("i" + birlesen nokta) uretir
#: ve tablodaki "İ" anahtarina artik uymaz. Baslik da eslesmez.
_KATLAMA = str.maketrans({
    "ı": "i", "İ": "i", "I": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g",
    "ü": "u", "Ü": "u", "ö": "o", "Ö": "o", "ç": "c", "Ç": "c",
})


def _katla(metin: str) -> str:
    return metin.translate(_KATLAMA).lower()


#: GURULTU -- ticari beslemelerde cikan, ekonomi disi ogeler.
#:
#: Cogu zaten pozitif eslesme sartina takilip eleniyor. Buradakiler o sarti
#: gecebilecek olanlar: icinde ekonomi kelimesi gecen ama haber degeri
#: ekonomik olmayan basliklar ("Musk yapay zekayla film cekecek").
GURULTU_ISARETLERI = (
    # sans oyunlari -- CNN Turk'un ekonomi beslemesinden geliyor
    "loto", "sans topu", "sayisal", "cekilis sonuc", "milli piyango",
    "iddaa", "at yarisi", "ganyan",
    # spor
    "super lig", "maci", "fikstur", "transfer bombasi", "gol krali",
    "sampiyonluk", "derbi",
    # magazin, kultur, yasam
    # "dizi" TEK BASINA CIKARILDI: Turkce'de "bir dizi X" = "bir dizi
    # halinde X" demek ve finans basliginda sik geciyor. Olculdu:
    # "Trump: 3 milyar $ degerinde BIR DIZI madencilik projesini
    # duyuruyoruz" gurultu sayilip eleniyordu. Televizyon anlaminda
    # kullanim ekli bicimde geliyor.
    "spiker", "dizisi", "dizi filmi", "belgesel", "sinema", "konser",
    "sanatci",
    "antik kent", "muze", "arkeolo", "burc", "fal", "yemek tarifi",
    # ASAYIS VE YASAM -- ekonomi beslemelerinde cikiyor ve dosya
    # zincirlerine sizıyor. Olculdu: "ABD'nin North Carolina
    # eyaletinde silahli saldiri" haberi JEOPOLITIK olarak siniflandi
    # (kalip: "saldiri") ve Hurmuz Bogazi dosyasinin icine girdi;
    # "Mutfaklara bereket getiren lezzetler: 11-17 Agustos" ise findik
    # fiyati dosyasina girdi.
    #
    # Bunlar haber degil sayilmiyor -- baska bir yayinin isi. Bizim
    # akisimizda yer kaplamalari, gercek zinciri seyreltiyor.
    "silahli saldiri", "bicakli", "cinayet", "gozaltina alindi",
    "tutuklandi", "hayatini kaybetti", "olu sayisi", "yarali sayisi",
    # DIKKAT: bu liste ASCII KATLANMIS metinle karsilastiriliyor
    # (bkz. `_katla`). Turkce harf iceren bir kalip HICBIR ZAMAN
    # eslesmez -- ilk yazimda "aranıyor" boyle yazilip sessizce olu
    # kalmisti. "kayip" ise cikarildi: sirket zarari haberlerini de
    # elerdi ("ceyrekte kayip acikladi").
    "operasyonda yakalandi",
    "lezzetler", "tarifi", "ne pisirsem", "menu onerisi",
    # URUN TANITIMI ve TOREN. Ikisi de ekonomi beslemesinden geliyor ama
    # arastirma icerigi degil; olculdu, sayfa bile uretilmisti:
    #   "Bebeklerin cildine pamuksu dokunus: BabyCo Bebek Urunleri 7-13"
    #   "Kultur ve Turizm Bakanligindan Cansever icin taziye mesaji"
    #
    # "indirim" TEK BASINA EKLENMEDI: "faiz indirimi" bu sitenin en
    # merkezi konusu. Kalip, urun kataloguna ozgu olacak kadar dar.
    "bebek urunleri", "aktuel urun", "indirim katalogu",
    "taziye", "kutlama mesaji", "acilis toreni",
    "burclar", "ruya tabiri", "tatil rotasi", "gezi rehberi",
    "saglik durumu", "kaza gecirdi", "vefat etti", "hava durumu",
    "namaz vakti", "bayram tatili kac gun",
    # catisma/kayip haberleri -- ekonomi beslemelerine dusuyor
    # "patlama" -> "patlamada". Genel bicim PIYASA HABERINI eliyordu:
    # "UKMTO: Tanker Hurmuz'de 2 patlama sesi duydu" -- Hurmuz'de tanker
    # patlamasi tam olarak Brent'i hareket ettiren olaydir. Bulunma
    # ekli bicim ("patlamada uc kisi oldu") can kaybi haberine ozgu.
    "olduruldu", "oldurdu", "yarali", "sehit", "cenaze", "patlamada",
    "saldirisinda", "bombardiman",
    # trafik/yerel
    "trafige kapali", "yol calismasi",
)

#: Baslikta gecen anahtar sozcuklerden konu cikarimi.
#:
#: SIRA = OZGULLUK. Ustteki kazanir, o yuzden en ozgul konu en ustte
#: olmali. Olculdu, sira yanlisken cikanlar:
#:
#:   "Turistler ... 6 milyar DOLAR harcadi"      -> Doviz  (Turizm olmali)
#:   "Yillik IHRACAT 278,6 milyar DOLARla"       -> Doviz  (Dis ticaret)
#:   "SSK ve BAG-KUR emeklilerinin zammi"        -> Doviz  ("kur " eslesti)
#:
#: Sebep ayni: "dolar" ve "kur" neredeyse her ekonomi basliginda OLCU
#: BIRIMI olarak geciyor, konu olarak degil. Bu yuzden Doviz asagida
#: duruyor ve isaretleri daraltildi -- yalin "dolar" ve "kur " YOK,
#: yalnizca paranin kendisinin konu oldugu kaliplar var ("dolar endeksi",
#: "doviz kuru"). Konu bulunamayan ticari oge zaten alinmiyor; yanlis
#: siniflandirmaktansa almamak dogru.
#:
#: Isaretler KATLANMIS yazilir -- "enflasyon" evet, "fiyat gelişmeleri"
#: hayir. Diakritikli bir isaret hicbir zaman eslesmez ve hatayi sessizce
#: yapar: konu varsayilana duser, alakasiz fotograf secilir.
#: IKINCIL ISARETLER -- YALNIZCA varsayilan kova doldugunda bakiliyor.
#:
#: NEDEN AYRI TABLO, neden asagidakine eklenmedi
#: --------------------------------------------
#: Bu kaliplar ana tablodakilerden daha ZAYIF. Ana tabloya
#: karistirilsalardi ilk eslesen kazandigi icin DOGRU etiketleri de
#: ezerlerdi. Olculdu: "zirve" kalibi hem diplomatik zirveyi hem
#: "Gumus 7 haftanin ZIRVESINDE" basligini yakaliyor ve Enflasyon
#: etiketini Jeopolitik'e ceviriyordu.
#:
#: Buraya yalnizca konusu HIC bulunamamis baslik geliyor; yani en
#: kotu ihtimalle yanlis bir etiket, hicbir etiket olmayan yerde
#: duruyor. Dogru etiket asla bozulmuyor -- tasarim geregi.
#:
#: NEDEN GEREKLI. Olculdu: ana sayfadaki 40 akis kaleminin 22'si
#: "Sirket haberleri" varsayilanindaydi ve neredeyse hicbiri sirket
#: haberi degildi -- KDV zammi, Iran muzakeresi, MUFG'nin yen notu,
#: volatilite tablosu. Akisa tema etiketi basmadan once bu kovanin
#: temizlenmesi gerekiyordu: yanlis etiket, etiketsizlikten kotudur.
IKINCIL_ISARETLER = (
    ("Jeopolitik", (
        "baris sureci", "mutabakat", "ateskes", "telefon gorusme",
        "deniz ussu", "insansiz hava araci", "anlasmayi ihlal",
        "muzakere", "disisleri", "buyukelci", "savunma harcama",
        "askeri operasyon",
    )),
    # Doviz masasi notlari: "MUFG: JPY", "ING: EUR" gibi kisa basliklar.
    # "usd" ve "eur" BILEREK YOK -- her ikinci baslikta geciyor ve
    # kovayi doviz haberi olmayan seylerle doldururlardi.
    ("Döviz", (
        "doviz gucu", "parite", "jpy", "gbp", "chf", "sterlin",
        "yen kuru",
    )),
    # Piyasa teknik verisi. Bunlar haber degil TABLO, ama okurun
    # gordugu akista yer aliyorlar ve bir temaya ait olmalilar.
    ("Borsa", (
        "volatilite", "korelasyon", "vadeli islem", "islem hacmi",
    )),
    ("Vergi ve kamu maliyesi", (
        "kdv", "maliye bakanlig", "hazine bonosu", "tahvil ihrac",
        "butce acig", "vergi orani",
    )),
)

KONU_ISARETLERI = (
    ("Para politikası", (
        "para politikasi", "ppk", "politika faizi", "faiz orani",
        "faiz oranlar", "faizi sabit", "faizde indirim", "faiz indirim",
        "faiz artir", "zorunlu karsilik", "reeskont", "merkez bankasi",
        # "faiz karari" ve " tcmb " listede HIC YOKTU. "TCMB faiz kararini
        # acikladi" basligi bu yuzden hicbir zaman para politikasi
        # sayilmiyordu -- kurumun en onemli duyurusu, en temel konusuna
        # dusmuyordu. Testle yakalandi.
        "faiz karari", "faiz kararlar", " tcmb ", "tcmb'", "tcmb’",
        # Faiz haberi her zaman "karar" kelimesiyle gelmiyor; degerlendirme
        # ve beklenti haberleri de bu konuya girer.
        "faiz uyari", "faiz beklenti", "faiz patika", "faiz gorunum",
        "indirim beklentisi", "sikilastirma", "gevseme",
        "fomc", "monetary policy", "interest rate", "federal funds",
        "discount rate", "policy decision", "governing council",
        "monetary", "rate decision",
        # INGILIZCE FAIZ SOZLUGU -- olculdu (2026-08-24).
        #
        # Akis beslemesinde konu bulunamayan 1.403 basligin bir kismi
        # duz merkez bankasi haberiydi ve "Sirket haberleri" rozetiyle
        # cikiyordu. Yukaridaki liste "interest rate" diyor ama piyasa
        # dilinde faiz baska adlarla geciyor:
        #
        #     "China sets one-year loan PRIME RATE at 3%"
        #     "Taiwan overnight INTERBANK RATE starts at 0.806%"
        #     "China cbank: 7-day REVERSE REPO volume at zero"
        #     "China PBOC likely to set yuan midpoint at 6.7548"
        #
        # PBOC tek basina 46 ogede geciyordu ve hicbiri para
        # politikasi sayilmiyordu.
        #
        # BU KONU LISTEDE ILK SIRADA ve bu bilincli: "Taiwan overnight
        # interbank rate" basligi Jeopolitik isaretlerindeki "tayvan"a
        # da takiliyor. Para politikasi once sorulunca dogru rafa
        # gidiyor -- yani sira, isaretlerin kendisi kadar onemli.
        # "central bank" BU LISTEYE YAZILMAZ ve sebebi olculdu:
        #
        #     "Venezuela inflation rate hits 19.9% in July: central bank"
        #         -> Para politikasi   (YANLIS, bu bir enflasyon verisi)
        #
        # Bu konu ILK sirada sorulduğu icin "central bank" gecen her
        # enflasyon, istihdam ya da buyume verisini calardi -- veriyi
        # ACIKLAYAN kurum ile verinin KONUSU ayni sey degil.
        #
        # Zaten gerekli de degil: `VERI_KONULARI` icinde "central bank"
        # duruyor ve orasi ancak `konu_bul` BOS dondugunde soruluyor.
        # Yani dogru oncelik kendiliginden kuruluyor: once verinin
        # konusu, bulunamazsa kurum.
        "pboc", "reverse repo", "interbank rate", "policy rate",
        "prime rate", "deposit rate", "lending rate", "rate cut",
        "rate hike", "money supply", "reserve bank",
    )),
    ("Enflasyon", (
        "enflasyon", "fiyat gelismeleri", "tufe", "ufe", "fiyat endeksi",
        "hayat pahalilig", "uretici fiyat", "fiyati en cok artan",
        # "zam orani" BILEREK yok: kira zammi, maas zammi ve elektrik
        # zammi ayri konular. Yalin haliyle uc konuyu birden calardi.
        "inflation", "cpi", "price index", "deflation",
    )),
    ("İstihdam ve ücret", (
        "issizlik", "istihdam", "asgari ucret", "emekli", "maas",
        "isten cikar", "is piyasasi", "sendika", "toplu sozlesme",
        "bag-kur", "ssk", "sgk", "kidem tazminat", "ikramiye",
        "unemployment", "employment", "wage", "labor market", "layoff",
    )),
    ("Konut ve kira", (
        # "rent" YALIN YAZILMAZ -- "B-RENT" petrolu icinde eslesiyor ve
        # enerji yazisini konut haberi yapiyordu. Olculdu.
        "konut", "kira", "emlak", "insaat", "ipotek", "tapu", "mortgage",
        "housing", " rent ", "rental", "construction",
    )),
    ("Tarım ve gıda", (
        # "ciftci" YOK -- Tarim ve Orman Bakani'nin soyadi Ciftci ve
        # bakanin uyusturucu operasyonu aciklamasini tarim haberi yapti.
        "tarim", "hasat", "rekolte", "bugday", "pamuk", "findik", "gida",
        "tarsim", "hububat", "seker pancar", "tohum", "gubre", " yem ",
        "agriculture", "harvest", "grain", "food price",
    )),
    ("Turizm", (
        # "otel" YALIN YAZILMAZ -- "ÖT-EL-enebilir" icinde eslesiyor ve
        # Goldman'in faiz degerlendirmesini turizm haberi yapiyordu.
        # Olculdu; " otel" de yetmez, cunku o kelimeden once bosluk var.
        "turizm", "turist", " otel ", "oteli ", "otelde", "oteller",
        "otelcilik", "havayolu", "yolcu sayisi", "konaklama",
        "tourism", "tourist",
    )),
    # Enerji, Dis ticaret'in USTUNDE: "petrol ithalati" once enerji
    # haberidir. Ters sirada EIA'nin "crude oil imports" haberi Dis
    # ticaret'e dusuyordu.
    ("Enerji", (
        "enerji", "petrol", "brent", " wti ", "varil", "opec",
        "dogal gaz", "elektrik", "akaryakit", "rafineri", " ges ", " res ",
        "yenilenebilir", "tpao", "botas", "yeka", "santral", " lng ",
        "benzin", "motorin", "kwh",
        "oil", "crude", "petroleum", "natural gas", "energy",
        "electricity", "renewable",
    )),
    ("Dış ticaret", (
        "ihracat", "ithalat", "dis ticaret", "cari acik", "cari islem",
        "gumruk", "tarife", "ticaret acig", "ticaret fazla",
        # "import"/"export" YALIN HALDE YAZILMAZ -- "important" icinde
        # eslesiyor. Cogul bicimler boyle bir kelimenin icinde gecmiyor.
        "exports", "imports", "trade deficit", "tariff",
        # MUZAKERE SOZLUGU. Olculdu: Kanada-ABD ticaret gorusmelerine
        # dair yirmi baslik "Sirket haberleri" rozetiyle cikiyordu --
        # liste yalnizca SONUCU (acik, fazla, tarife) taniyordu,
        # SURECI degil. Gumruk pazarligi 2026 boyunca piyasayi
        # dogrudan hareket ettirdi; sureci gormemek konunun yarisini
        # kacirmak demekti.
        "trade agreement", "trade deal", "trade talks", "trade negotiat",
        "trade pact", "trade minister", "ustr", "export control",
        "customs duty", "import duty",
    )),
    ("Kripto varlıklar", (
        "kripto", "bitcoin", "ethereum", "stablecoin",
        "dijital turk lira", "crypto", "digital asset",
        # VARLIK ADLARI -- olculdu: "XRP on track for biggest weekly
        # gain ... as Treasury" basligi "Vergi ve kamu maliyesi"ne
        # dusuyordu, cunku listede tek bir varlik adi yoktu ve
        # "treasury" vergi isaretine takiliyordu.
        #
        # SECIM KATI: Turkce'de baska anlami olan kisaltmalar DISARIDA.
        # "ada" (Cardano) bir Turkce kelime, "sol" (Solana kisaltmasi)
        # de oyle -- ikisi de tam adiyla yaziliyor. Ayni tuzak
        # "yaptirim" ve "isgal" ile de yasandi.
        "xrp", "ripple", "solana", "cardano", "dogecoin", "litecoin",
        "altcoin", "blockchain", "defi", "web3", "stablecoin",
        "usdt", "usdc", "binance", "coinbase", "on-chain",
        "bitcoin etf", "spot etf", "madencilik havuzu",
        "cuzdan", "wallet", "halving",
    )),
    # JEOPOLITIK -- Enerji ve Dis ticaret'in ALTINDA duruyor.
    #
    # Sira bilincli: "ABD Venezuela'ya petrol yaptirimlarini kaldirdi"
    # once bir ENERJI haberidir, "Trump Cin mallarina gumruk vergisi
    # getirdi" once bir DIS TICARET haberidir. Jeopolitik, fiyatlanacak
    # bir kanali olmayan siyasi olaylari topluyor: savas, ateskes,
    # yaptirim, secim, anlasma.
    #
    # Bu konu HIC YOKTU ve sonucu olculdu: dokuz jeopolitik baslikta
    # sekizi "Sirket haberleri"ne dusup eleniyordu -- ABD-Iran anlasmasi,
    # Hurmuz'da tanker saldirisi, Trump'in Fed cikisi dahil. Oysa petrol
    # ve altin fiyatini en sert hareket ettiren haberler bunlar.
    ("Jeopolitik", (
        # catisma ve cozum
        "savas", "catisma", "saldiri", "ateskes", "baris gorusme",
        "muzakere", "nukleer anlasma", "askeri", "tatbikat", "isgal",
        "hava saldirisi", "fuze", "insansiz hava",
        # yaptirim ve kisitlama
        "yaptirim", "ambargo", "kara liste", "ihracat kisitlamas",
        "ticaret savas", "misilleme",
        # aktorler ve yerler (fiyat tasiyan)
        " trump ", "trump'", "beyaz saray", "kremlin", " nato ",
        "hurmuz", "kizildeniz", "suveys", "tayvan",
        # siyasi takvim
        "secim sonuc", "hukumet krizi", "guven oyu", "kabine",
        # Ingilizce
        "sanction", "ceasefire", "military strike", "airstrike",
        "trade war", "tariff war", "geopolit", "embargo",
     # Akis beslemesi askeri gelismeleri INGILIZCE veriyor ve Turkce
     # kaliplarin hicbirine takilmiyordu. Olculdu: Yemen/Husi ve Kuzey
     # Kore basliklari "Sirket haberleri" olarak siniflaniyordu.
     "houthi", "missile launch", "armed forces", "warplane", "drone strike",
     # "troops" DEGIL "troop": cogul biçime baglanmis isaret, "troop
     # pullback" ve "troop withdrawal" basliklarini KACIRIYORDU.
     "troop", "militar", "attack on", "killed in", "war ", "warns against",
     "retaliat", "escalat", "nuclear", "peace talks", "hostilit",
     # DIS POLITIKA SOZLUGU -- olculdu (2026-08-24), akis beslemesinde
     # dort Suriye/Israil basligi konu bulamayip "Sirket haberleri"ne
     # dusmustu. Ornekler:
     #   "Syria: immediate priority is Israeli troop pullback..."
     #   "Syria reaffirms Golan Heights occupied Syrian territory"
     #
     # ULKE ADI EKLENMEDI ve bu bilincli. "Rusya faiz artirdi" bir para
     # politikasi haberi; ulke adini isaret yapmak onu jeopolitige
     # tasirdi. Buraya yalnizca EYLEM ve DURUM sozcukleri giriyor --
     # hangi ulkede oldugundan bagimsiz olarak dis politika anlatan
     # kelimeler.
     "occupied territor", "occupied syrian", "annex", "truce", "hostage",
     "golan", "west bank", "border clash", "pullback", "withdrawal of",
     "de-escalat", "diplomatic tension", "airspace violation",
     "peace deal", "arms deal", "war crime",
     # CEVIRI YAZIM BOSLUGU -- olculdu (2026-08-24).
     #
     # Yukarida yer adlari YALNIZCA Turkce yazimlariyla duruyordu:
     # "hurmuz", "kizildeniz", "suveys". Otuz bes beslemenin onu
     # Ingilizce ve o beslemelerde ayni yer "Hormuz", "Red Sea",
     # "Suez" diye geciyor -- hicbirine takilmiyordu.
     #
     # Tek basina "hormuz" 55 ogede geciyor ve hepsi "Sirket
     # haberleri" rozetiyle cikiyordu; tanker saldirisi haberi,
     # sirket haberi rozetiyle.
     #
     # Ayni bosluk AKTOR adlarinda da vardi: disisleri/savunma
     # bakanligi aciklamalari, IRGC, State Department. Bunlar ULKE
     # ADI DEGIL, kurum ve eylem adi -- yani "Rusya faiz artirdi"
     # sorununu yaratmiyorlar.
     #
     # "taiwan" BILEREK EKLENMEDI: on ogenin cogu "Taiwan overnight
     # interbank rate" gibi para politikasi habericdi. Turkce "tayvan"
     # zaten listede ve ayni tuzagi tasiyor; onu buyutmenin anlami
     # yok. Dogru cozum faiz sozlugunu genisletmekti (yukarida).
     "hormuz", "red sea", "suez", "white house", "state department",
     "foreign minister", "foreign ministry", "defence ministry",
     "defense ministry", "irgc", "incursion", "missile", "warhead",
     "ambassador", "naval",
    )),
    # DIKKAT -- yalin "altin" ve "gold" YAZILMAZ. Olculdu:
    #   "toprağın ALTINDA kalan heykel" -> Altin      ("altinda")
    #   "GOLDMAN Sachs hisse onerisi"   -> Altin      ("goldman")
    # "altinda" Turkce'nin en sik kelimelerinden biri; yalin haliyle
    # arkeoloji haberini emtia haberi yapiyordu.
    ("Altın ve emtia", (
        " altin ", "altin fiyat", "altin piyasa", "gram altin",
        "ons altin", "kulce altin", "altinin ", "gumus", " ons ",
        "emtia", "bakir", "celik fiyat", "bugday fiyat",
        " gold ", "gold price", "silver", "commodity",
    )),
    # Doviz, Borsa'nin USTUNDE: "endeks" ikisinde de gecebiliyor ve
    # "Dolar ENDEKSINDE yon asagi dondu" Borsa'ya dusuyordu. Doviz
    # isaretleri dar oldugu icin ustte durmasi Borsa'dan bir sey calmaz.
    ("Döviz", (
        "doviz kur", "dolar kur", "dolar endeksi", "dolar/tl", "usd/try",
        "eur/usd", "dolar neden", "kurda ", "kur artis", "parite",
        "sterlin", "swap hatti", "doviz piyasas", "doviz rezerv",
        "exchange rate", "dollar index",
    )),
    ("Borsa", (
        "borsa", "bist", "endeks", "hisse", "halka arz", "seans",
        "piyasalar", "portfoy yonetim", "yatirim fonu",
        "stock", "equity", "shares",
    )),
    ("Vergi ve kamu maliyesi", (
        "vergi", "butce", "hazine ihale", "borclanma", "tahvil ihrac",
        "kamu maliyes", "mali kural", "tesvik", "destek paketi",
        "tax", "budget", "fiscal", "treasury",
    )),
    ("Bankacılık", (
        "banka", "kredi", "mevduat", "rezerv", "likidite",
        "odemeler dengesi", "finansal hesap", "finansal istikrar",
        "bddk", "katilim banka",
        "banking", "capital requirement", "stress test", "basel",
        "deposit", "supervis",
        # INGILIZCE BICIMLER. Resmi kaynaklar (Fed, ECB, BIS)
        # Ingilizce basliklarla geliyor ve "State Bank" listede
        # yoktu -- "banka" ile eslesmiyor.
        #
        # Kelime siniri sayesinde "bank" artik "Bancshares"
        # icinde eslesmiyor; duz alt dize aramasi doneminde
        # boyle bir ekleme yeni yanlis eslesmeler uretirdi.
        "bank ", "bank,", "enforcement action",
        "bank holding", "reserve board", "prudential",
    )),
    ("Piyasa düzenlemesi", (
        "menkul kiymet", "sermaye piyasa", " spk ", " kap ", "teblig",
        "rekabet kurumu", "birlesme onay", "satin alma anlasmasi",
        "securities", "disclosure", "enforcement", "fraud", "investor",
        "market structure", "trading",
    )),
    ("Şirket haberleri", (
        "bilanco", "net kar", "net zarar", "ciro", "faaliyet kari",
        "temettu", "sermaye artirim", "yatirim karari", "fabrika",
        "uretim tesisi", "ihale kazandi", "sozlesme imzala",
        "earnings", "profit", "revenue", "acquisition", "merger",
    )),
)


@dataclass(frozen=True)
class Haber:
    kaynak_kodu: str
    kurum: str        # kisa ad -- rozetlerde
    kurum_tam: str    # tam ad -- kaynak kutusunda
    baslik: str
    adres: str
    ozet: str
    tarih: str          # ISO, cozulemezse bos
    konu: str
    dil: str = "en"     # "tr" ise ceviri katmanina hic ugramaz
    ticari: bool = False  # True ise kunye ve baglanti ZORUNLU

    @property
    def tarih_gorunur(self) -> str:
        aylar = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
                 "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
        try:
            d = datetime.strptime(self.tarih, "%Y-%m-%d")
        except ValueError:
            return self.tarih
        return f"{d.day} {aylar[d.month - 1]} {d.year}"


#: Temizlikten SONRA hala duran kod izleri. Bunlardan biri kaldiysa
#: elimizdeki sey duzyazi degil; ozetsiz yayimlamak, cop yayimlamaktan
#: iyidir (sablon `{% if h.ozet %}` ile zaten koruyor ve kayitlarin
#: 200/462'sinde ozet olculdugunde ZATEN bostu).
#:
#: Liste DAR tutuldu. `Trump: "..."` gibi haber dilinde olagan kaliplar
#: yanlis pozitif uretmesin diye yalnizca tartismasiz kod isaretleri
#: var; iki nokta + tirnak gibi bicimler BILEREK disarida.
_KOD_IZI = re.compile(
    r"\{\{|\{%|</?\s*[a-z][a-z0-9]*[\s/>]|"
    r"\bfunction\s*\(|\bvar\s+\w+\s*=|\bnew\s+[A-Z]\w+\s*\(",
    re.I)


#: GORUNMEZ BICIMLENDIRME KARAKTERLERI -- OLCULDU (2026-11-25).
#:
#: `re.sub(r'\s+', ' ', ...)` bunlari YAKALAMIYOR:
#: sifir genislikli bosluk Unicode'da bosluk SAYILMIYOR. Yani
#: temizleyiciden gecip sayfaya kadar gidiyorlar.
#:
#: Kaynakta gercekten var: bes haber ozetinde 2-7'li gruplar
#: halinde U+200B bulundu (ajans metninden geliyor) --
#:
#:   '...ticari gemilere yonelik\u200b\u200b\u200b... saldirilarin'
#:
#: ZARARI GORUNMEZ DEGIL: yayin denetimi bunu yakaladi --
#: "YAZI TIPI KAPSAMI: 1 ISARET yedek yuze dusuyor". Yazi
#: tipimizde karsiligi olmayan bir imge, okurun aygitinda
#: YEDEK yuzun yuklenmesine yol aciyor; bu da gecikme ve
#: duzen kaymasi demek (CWV).
#:
#: BIRLESTIRICILERE DOKUNULMUYOR. U+200C (ZWNJ) ve U+200D
#: (ZWJ) ANLAM TASIYOR: ZWNJ Farsca/Hintce dizgide harf
#: baglanmasini keser, ZWJ emoji dizilerini birlestirir
#: (ailede, meslek emojilerinde). Onlari silmek metni ya da
#: emojiyi BOZARDI. Ayni gerekceyle yon isaretleri (U+200E/
#: U+200F) de duruyor -- karisik yonlu metinde islevleri var.
#:
#: Silinenler SAF gurultu: sifir genislikli bosluk, kelime
#: baglayici, BOM/ZWNBSP ve yumusak tire.
_GORUNMEZ = {ord(c): None for c in (
    "\u200b",   # ZERO WIDTH SPACE
    "\u2060",   # WORD JOINER
    "\ufeff",   # ZERO WIDTH NO-BREAK SPACE / BOM
    "\u00ad",   # SOFT HYPHEN
)}


def _metin(ham: str) -> str:
    """CDATA, HTML etiketi ve fazla bosluktan arindirir.

    SIRA HAYATI: KACIS ONCE COZULUR, ETIKET SONRA SILINIR.
    ---------------------------------------------------
    Ilk yazimda ters sirada yapiliyordu -- once `<[^>]+>` siliniyor,
    sonra `html.unescape` cagriliyordu. Beslemede etiketler XML
    kacisiyla (`&lt;script&gt;`) geldiginde ilk adim hicbir sey
    bulamiyor, ikinci adim ise onlari GERCEK ETIKETE cevirip metne
    geri koyuyordu. Yani isaretleme temizlikten SONRA doguyordu.

    Olculdu: iki haber kaydinin ozeti ham bir TradingView gomme
    betigiydi ve okur bunu "Ne oldu?" sorusunun CEVABI olarak gordu:

        <script ...>new TradingView.chart({... "desc_{{NewsID}}"});</script>

    Dongu iki kez kacis cozup siliyor: cift kacirilmis
    (`&amp;lt;script&amp;gt;`) besleme de temizleniyor. Ucuncu tur
    guvenlik payi -- sabit noktaya varinca kendiliginden duruyor.

    SCRIPT/STYLE ICERIGI DE SILINIYOR. Yalnizca etiketi silmek JavaScript
    GOVDESINI metin olarak birakirdi. Kapanis etiketi yoksa satir sonuna
    kadar atiliyor: bozuk isaretleme, en cok cop birakan durumdur.
    """
    ham = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", ham, flags=re.S)

    onceki = None
    for _ in range(3):
        if ham == onceki:
            break
        onceki = ham
        ham = html.unescape(ham)
        ham = re.sub(r"<\s*(script|style)\b.*?(?:</\s*\1\s*>|$)", " ", ham,
                     flags=re.S | re.I)
        ham = re.sub(r"<[^>]+>", " ", ham)

    ham = ham.translate(_GORUNMEZ)
    metin = re.sub(r"\s+", " ", ham).strip()
    return "" if _KOD_IZI.search(metin) else metin


#: TURKIYE saat dilimi.
#:
#: `yayin_takvimi._bolge` ile ayni desen: tz veritabani yoksa sabit
#: ofsete duser ve UYARIR. Turkiye 2016'dan beri kalici UTC+3, yani
#: yedek ofset pratikte dogru; yine de sessiz dusus yapilmiyor.
def _tr_bolgesi():
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo("Europe/Istanbul")
    except Exception:
        print("  UYARI: saat dilimi veritabani yok; sabit UTC+3 "
              "kullaniliyor. Cozum: pip install tzdata")
        return timezone(timedelta(hours=3))


_TR = _tr_bolgesi()


def _tr_gunu(d: datetime, ham: str) -> date:
    """Damgayi TURKIYE gunune cevirir -- dilim BILINIYORSA.

    NEDEN GEREKLI
    -------------
    OLCULDU (2026-09-23): arsivdeki 1045 haberin 77'sinde gosterilen
    tarih UTC gunune esitti ve TURKIYE gunune DEGILDI. Hepsi
    21:00-23:00 UTC arasinda, yani UTC ile TR tarihinin ayrildigi
    tek pencerede; 74'u tek kaynaktan (FinancialJuice).

    Somut sonuc: Turkiye saatiyle 00:30'da gelen taze bir haber,
    okura DUNUN tarihiyle gorunuyordu. Site Turkce ve okuru
    Turkiye'de; gun sinirinin nerede oldugu okurun takviminde
    belirlenir, sunucunun takviminde degil.

    NEDEN HER DAMGA CEVRILMIYOR
    ---------------------------
    Dilimi BELLI OLMAYAN bir damgayi UTC varsaymak kusuru ters yone
    cevirirdi: Turkce bir kaynak "23 Eyl 2026 23:00" yazdiginda o
    zaten TR saati; UTC sayip cevirmek tarihi bir gun ILERI atardi.
    O yuzden yalnizca dilimi acikca bildiren damgalar cevriliyor;
    digerleri OLDUGU GIBI kaliyor.
    """
    if d.tzinfo is None:
        # SONDAKI 'Z' ICIN AYRI KURAL GEREKMIYOR: `%z` bicimi
        # listede ONCE geliyor ve Python 3.7'den beri 'Z'yi UTC
        # olarak cozuyor -- damga zaten tz-aware geliyor. Bunun
        # icin yazdigim ayri mekanizmayi MUTASYON olu kod olarak
        # yakaladi: bozmak sinamayi kirmizi yapmiyordu.
        if re.search(r"\b(GMT|UTC)\b", ham):
            d = d.replace(tzinfo=timezone.utc)
        else:
            return d.date()
    return d.astimezone(_TR).date()


_TARIH_BICIMLERI = (
    "%a, %d %b %Y %H:%M:%S %z",
    "%a, %d %b %Y %H:%M:%S %Z",
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%dT%H:%M:%SZ",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d",
)

#: TCMB tarihleri Turkce yazar: "30 Tem 2026 14:00:00".
#: `strptime` bunu HICBIR bicimle cozemez -- %b sistemin diline bagli ve
#: sunucuda Ingilizce. Cozulemeyince tarih bos kaliyor, duyuru "tarihsiz"
#: sayilip listenin en sonuna dusuyordu: TCMB'nin dunku karari Fed'in bes
#: gun onceki duyurusunun altinda kaliyor demek.
#:
#: Anahtarlar katlanmis ve UC harfe kirpilmis. Boylece hem kisaltma
#: ("Şub" -> "sub") hem tam ad ("Şubat" -> "sub") ayni girise dusuyor.
_TURKCE_AYLAR = {
    "oca": 1, "sub": 2, "mar": 3, "nis": 4, "may": 5, "haz": 6,
    "tem": 7, "agu": 8, "eyl": 9, "eki": 10, "kas": 11, "ara": 12,
}


def _tarih_coz(ham: str) -> str:
    """RSS tarih bicimlerini ISO'ya cevirir. Cozulemezse BOS doner.

    Bos donmek onemli: cozulemeyen tarihe bugunu yazmak, eski bir duyuruyu
    bugun cikmis gibi gostermek olurdu.
    """
    ham = ham.strip()
    for bicim in _TARIH_BICIMLERI:
        try:
            d = datetime.strptime(ham, bicim)
        except ValueError:
            continue
        return _tr_gunu(d, ham).isoformat()

    # "30 Tem 2026 14:00:00" -- TCMB
    m = re.match(r"(\d{1,2})\s+([^\W\d_]+)\s+(\d{4})", ham)
    if m:
        ay = _TURKCE_AYLAR.get(_katla(m.group(2))[:3])
        if ay:
            try:
                return date(int(m.group(3)), ay, int(m.group(1))).isoformat()
            except ValueError:      # 31 Nisan gibi olmayan gun
                return ""

    # "Tue, 29 Jul 2026 14:30:00 GMT" gibi son care
    m = re.search(r"(\d{1,2})\s+(\w{3})\s+(\d{4})", ham)
    if m:
        try:
            d = datetime.strptime(
                f"{m.group(1)} {m.group(2)} {m.group(3)}", "%d %b %Y")
            return d.date().isoformat()
        except ValueError:
            pass

    # "Thursday, August 20, 2026 - 10:00" -- FCA
    #
    # AY ONDE, GUN ARKADA. Yukaridaki son care gun-ay sirasi bekliyor
    # ve bu bicimde HICBIR sey yakalamiyor; FCA'nin yirmi ogesinin
    # yirmisi de tarihsiz geliyordu. Tarihsiz oge "0000-00-00" ile
    # siralaniyor, yani toplaniyor ama LISTENIN DIBINDE kaliyor --
    # kaynagi eklemis ama hic gostermemis olurduk.
    #
    # `strptime` ile `%B` KULLANILMIYOR: ay adini sistemin diline gore
    # cozuyor ve Turkce yapilandirilmis bir makinede "August" hata
    # veriyor. Ayni tuzak TCMB tarihlerinde de yasandi (bkz. yukarisi);
    # ay adi ELDE eslestiriliyor.
    m = re.search(r"([^\W\d_]+)\s+(\d{1,2}),\s*(\d{4})", ham)
    if m:
        ay = _INGILIZCE_AYLAR.get(m.group(1).lower()[:3])
        if ay:
            try:
                return date(int(m.group(3)), ay, int(m.group(2))).isoformat()
            except ValueError:      # 31 Nisan gibi olmayan gun
                return ""
    return ""


#: Ay adi ELDE eslestiriliyor -- `%B` sistemin diline bagli.
_INGILIZCE_AYLAR = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

#: HTML `<time datetime="...">` -- oge govdesine gomulu makine tarihi.
#:
#: ETIKET KACIRILMIS DA OLABILIR. Aciklama alani XML icinde metin
#: oldugu icin `<` genellikle `&lt;` diye geliyor -- ESMA'da tam olarak
#: oyle. Yalnizca duz `<time` arayan ilk surum, duzeltmeye calistigi
#: beslemede HICBIR SEY bulmuyordu.
_GOVDE_TARIHI = re.compile(
    r"(?:<|&lt;)time\b[^>]{0,300}?datetime=(?:\"|&quot;|')(\d{4}-\d{2}-\d{2})")


def _govdedeki_tarih(blok: str) -> str:
    """Oge govdesine gomulu `<time datetime>` degerini okur.

    NEDEN GEREKLI
    -------------
    ESMA beslemesinde tarih alani HIC YOK: ne `pubDate`, ne `dc:date`,
    ne Atom `updated`. Tarih, aciklamanin ICINE kacilmis HTML olarak
    geliyor:

        &lt;time datetime="2026-08-18T15:52:46+02:00"&gt;18 August 2026&lt;/time&gt;

    NEDEN TAHMIN DEGIL
    ------------------
    Bu deger ogenin KENDI olusturulma tarihi -- kaynagin yazdigi sey.
    "Cozulemezse bugunu yaz" yaklasimindan farki tam olarak bu:
    burada okunan bir olcum var, uydurulan bir gun degil. Bulunamazsa
    yine BOS donuyor; `_tarih_coz`un kurali bozulmuyor.

    NEDEN GENEL, ESMA'YA OZEL DEGIL
    -------------------------------
    `<time datetime>` bir HTML standardi; ayni kaciris bicimini
    kullanan her beslemede calisir. Kaynak adina bakan tek satir yok.
    """
    e = _GOVDE_TARIHI.search(blok)
    return e.group(1) if e else ""


#: DUNYA isaretleri -- baslikta yabanci bir ulke ya da kurum geciyorsa
#: haber Turkiye sekmesine degil Dunya sekmesine gider.
#:
#: Ayrim KAYNAGA gore degil ICERIGE gore yapilir: Ekonomist Turk bir yayin
#: ama "Fed belirsizligi dolari vurdu" bir dunya haberi. Kaynaga baksaydik
#: Turk yayinlarinin butun dis haberleri Turkiye sekmesine dolardi.
#: YABANCI MERKEZ BANKALARI VE PARA BIRIMLERI.
#:
#: Olculdu (2026-08-21): "Capital Economics'ten kritik degerlendirme:
#: BoJ faiz artiracak mi?" haberi TR sayildi ve sayfaya TURKIYE TUFE'si
#: (%31,75) ile "Son on uc ayda TUFE" grafigi basildi. Japon yeni
#: konusu, butun veri Turkiye.
#:
#: Sebep: baslikta "BoJ" geciyordu ama listede yalnizca "japonya"
#: vardi. Isaret bulunamayinca dorduncu kural devreye girip TR dedi.
#:
#: Tek tek ulke adi eklemek kostebek oyunu olurdu. Buradaki liste bir
#: SINIF kapatiyor: bir haber yabanci bir MERKEZ BANKASINI ya da
#: yabanci bir PARA BIRIMINI konu ediyorsa, hangi dilde yazildigindan
#: bagimsiz olarak yurt disi haberidir. Turk bir yayinin BoJ analizi
#: hala Japonya haberidir.
#:
#: TEK BASINA GECEN PARA BIRIMI ADLARI BILEREK DISARIDA.
#:
#: Ilk yazimimda " yen ", " dolari ", " real " gibi adlari da koydum ve
#: SINAYINCA KIRILDI:
#:
#:     "Borsada yeni rekor"  ->  DUNYA   (yanlis)
#:
#: " yeni " Turkce'de "new" demek ve her yerde geciyor; " dolari " ise
#: yurt ici kur haberlerinin tamaminda ("dolar/TL"). Bu adlar bir
#: haberin yurt disi oldugunu KANITLAMIYOR -- yalnizca para biriminden
#: soz edildigini soyluyor ve o para birimi Turkiye'nin gundeminde de
#: olabilir.
#:
#: Geriye yalnizca TEK ANLAMA GELEN isaretler kaldi: yabanci merkez
#: bankalarinin adlari, baskanlari ve para biriminin ULKEYLE birlikte
#: yazildigi kaliplar ("japon yeni"). Bir isaretin listede olmamasi
#: haberi TR yapmaz -- dorduncu kural zaten muhafazakar taraf.
#:
#: Bosluklu yazim bilincli: kisaltmalar kelime icinde eslesmesin. Ayni
#: tuzak daha once " ges " ile yasandi, bkz. `_aranacak`.
YABANCI_PARA_OTORITESI = (
    " boj ", "bank of japan", " boe ", "bank of england",
    " snb ", " rba ", " rbnz ", " pboc ", "riksbank", "norges bank",
    " fomc ", "federal reserve", "avrupa merkez bankasi",
    "powell", "lagarde", " ueda ", "bailey",
    "japon yeni", "cin yuani", "ingiliz sterlini", "isvicre frangi",
)

DUNYA_ISARETLERI = (
    *YABANCI_PARA_OTORITESI,
    " abd ", "amerika", "washington", " fed ", "beyaz saray", "trump",
    "avrupa", "avro bolge", " ecb ", "brüksel", "bruksel",
    "almanya", "fransa", "ingiltere", "italya", "ispanya", "hollanda",
    " cin ", "japonya", "hindistan", "guney kore", "rusya", "ukrayna",
    # DIKKAT -- bu uc isaret bosluklu yazilir, yalin hali Turkce kelime
    # icinde eslesiyor ve olculdu:
    #   "haz-IRAN-in ardindan"  -> Iran haberi   (her haziran haberi!)
    #   "deger KATAR-ak"        -> Katar haberi
    #   "MISIR" hem ulke hem tahil -- tarim haberini disariya atiyordu,
    #   ayirt edilemedigi icin tamamen cikarildi.
    " iran", "israil", "suudi", " bae ", " katar ",
    "meksika", "brezilya", "arjantin", "kanada", "avustralya",
    "isvicre", "isvec", "norvec", "polonya", "yunanistan", "portekiz",
    "endonezya", "vietnam", "tayvan", "singapur", "nijerya",
    "opec", " imf ", "dunya bankasi", "wall street", "nasdaq",
    "s&p 500", "dow jones", "nikkei", "asya borsalar", "avrupa borsalar",
    "kuresel piyasa", "tesla", "apple", "amazon", "nvidia", "microsoft",
    "goldman", "deutsche bank", "shell", "stellantis", "volkswagen",
)

#: TURKIYE isaretleri -- DUNYA'dan ONCE bakilir.
#:
#: Sira boyle olmali cunku Turkiye haberi cogu zaman bir yabanci ulkeden
#: de soz eder: "Turkiye'nin ABD'ye ihracati artti" once Turkiye
#: haberidir. Dunya isaretine once baksaydik " abd " gorup Dunya
#: sekmesine atardik.
TURKIYE_ISARETLERI = (
    "turk", " tcmb ", "merkez bankasi", " bist ", "borsa istanbul",
    " tuik ", " spk ", " bddk ", "hazine", " toki ", " tl ", "lira",
    "kurus", "asgari ucret", "bag-kur", " ssk ", " sgk ", "emekli",
    "bakan", "cumhurbaskani", "meclis", "resmi gazete",
    "ankara", "istanbul", "izmir", "antalya", "anadolu", "guneydogu",
    # Bolge adlari EKLI bicimleriyle de yazilir: " ege " yalniz basina
    # "EGELI ihracatcilar" basligini kaciriyordu.
    "marmara", " ege ", "egeli", "egede", "ege ihracat", "ege bolge",
    "ihracatci birlik", "karadeniz", "akdeniz", "tarsim", "botas",
    "tpao", " yeka ", " kdv ", " otv ", "yerli", "milli",
)


def bolge_bul(baslik: str, dil: str) -> str:
    """Haberin "TR" mi "DUNYA" mi oldugunu soyler. Sekme ayrimi icin.

      1. Turkce olmayan kaynak (Fed, ECB, SEC, EIA) her zaman DUNYA.
      2. Baslikta Turkiye isareti varsa TR.
      3. Yabanci ulke/kurum geciyorsa DUNYA.
      4. Isaretsiz kalan TR.

    Dorduncu kural bilincli: Turk bir yayinin ekonomi servisinde isaretsiz
    kalan haber ("Altin haftaya yukselisle basladi") yurt ici okura yurt
    ici baglamda sunuluyor. Yanlis tarafa dusen tek bir haberin bedeli
    dusuk; onemli olan Dunya sekmesinin gercekten dis haber tasimasi.
    """
    if dil != "tr":
        return "DUNYA"
    k = " " + _katla(baslik) + " "
    if any(i in k for i in TURKIYE_ISARETLERI):
        return "TR"
    if any(i in k for i in DUNYA_ISARETLERI):
        return "DUNYA"
    return "TR"


def _aranacak(baslik: str) -> str:
    """Katlanmis basligi bosluklarla PAYLAR.

    Kisa kisaltmalar (" ges ", " res ", " ons ") kelime icinde eslesiyordu
    ve sessiz yanlis siniflandirma uretiyordu -- olculdu:

        "SEC charges firm with fraud"  -> Enerji
         cunku "char-GES " icinde "ges " geciyor
        "Billions of dollars"          -> Altin
         cunku "billi-ONS " icinde "ons " geciyor

    Bastaki ve sondaki bosluk, isaretin " ges " diye yazilabilmesini
    saglar; boylece baslik "GES kurulumu" diye BASLASA bile eslesir.

    NOKTALAMA DA BOSLUGA CEVRILIYOR. Eksikligi olculdu:

        "Trump: Fed baskanini gorevden alabilirim"
        -> " trump: ... "  ve " trump " isareti ESLESMEDI

    Iki nokta, virgul, parantez ve tirnak kelimeyi isaretten ayirmiyordu.
    Tire ve egik cizgi KORUNUYOR: "bag-kur" ve "usd/try" gibi isaretler
    onlara dayaniyor.
    """
    k = re.sub(r"[^a-z0-9&/%-]+", " ", _katla(baslik))
    return " " + k.strip() + " "


def gurultu_mu(baslik: str) -> bool:
    """Ekonomi disi oge mi? Ticari beslemelerde kullanilir.

    KALIP SOZCUK BASINDAN ESLESIR. Serbest alt-dize eslesmesi GERCEK
    FINANS HABERINI ELIYORDU ve bu sessizdi -- elenen haber hicbir yerde
    gorunmuyor. Olculdu, 1038 baslikta:

        "maci"  -> "Kizildeniz deniz tasiMACIliginin..."   (tasimacilik)
                -> "Kuzey Deniz Yolu uzerinden duzenli Avrupa tasimaciligi"
        Ikisi de deniz TASIMACILIGI haberi; futbol maci sanilip atildi.

    `_aranacak` metni zaten bosluklarla cevreliyor ve noktalamayi
    bosluga ceviriyor, yani " " + kalip araması sozcuk basi demek.
    Kalibin sonu serbest birakiliyor: "arkeolo" -> "arkeoloji",
    "arkeolojik"; Turkce ekler boyle yakalaniyor.
    """
    k = _aranacak(baslik)
    return any(" " + i in k for i in GURULTU_ISARETLERI)


#: MECAZI "SAVAS" KULLANIMLARI -- kalip -> gercek konu.
#:
#: Turkce'de "savas" ve "saldiri" mecazi olarak sik kullaniliyor ve
#: Jeopolitik isaretleri arasinda ciplak "savas" var. Olculdu:
#:   "55 milyar euroluk miras savasi" -> Jeopolitik
#:   "Fiyat savasi kizisti"           -> Jeopolitik
#: Yanlis konu yalnizca etiketi degil, sayfanin IZLEME LISTESINI de
#: bozuyor: miras davasinin altinda "Brent petrol, Ons altin, CDS"
#: yaziyordu.
#:
#: "Kur savasi" ve "ticaret savasi" GERCEKTEN ekonomik olaylar ama
#: jeopolitik degil; kendi konularina yonlendiriliyorlar.
#:
#: DIKKAT: bu liste ASCII KATLANMIS metinle karsilastiriliyor
#: (bkz. `_katla`). Turkce harf iceren bir kalip HICBIR ZAMAN eslesmez.
MECAZ: tuple[tuple[str, str], ...] = (
    ("miras savasi", "Şirket haberleri"),
    ("fiyat savasi", "Şirket haberleri"),
    ("patent savasi", "Şirket haberleri"),
    ("reklam savasi", "Şirket haberleri"),
    ("taht savasi", "Şirket haberleri"),
    ("kur savasi", "Döviz"),
    ("ticaret savasi", "Dış ticaret"),
    ("tarife savasi", "Dış ticaret"),

    # "YAPTIRIM" IKI AYRI SEY.
    # -------------------------
    # Jeopolitikte ambargo, idari dilde para cezasi demek. Isaret
    # listesinde ciplak "yaptirim" duruyor ve olculdu:
    #
    #   "81 ilde kirtasiye denetimi: 367 isletmeye yaptirim"
    #       -> Jeopolitik
    #
    # Sonucu bir etiket hatasindan ibaret degildi. Sayfa jeopolitik
    # aparatinin TAMAMINI aliyordu: "Bu neden kritik?" bolumunde arz
    # riski, "Piyasa" bolumunde Brent petrol, "Kim etkilenir?"
    # bolumunde havayolu yakit maliyeti, izleme listesinde CDS primi.
    # Kirtasiye denetimi haberinde okurun gordugu sey buydu.
    #
    # `MECAZ` tam olarak bu sinif icin var: isaret dogru, BAGLAM
    # yanlis. "Miras savasi" ile ayni aile.
    ("isletmeye yaptirim", "Piyasa düzenlemesi"),
    ("isletmeye idari", "Piyasa düzenlemesi"),
    ("isletmeye ceza", "Piyasa düzenlemesi"),
    ("idari para cezasi", "Piyasa düzenlemesi"),
    ("kirtasiye", "Piyasa düzenlemesi"),
    ("denetiminde yaptirim", "Piyasa düzenlemesi"),

    # "ISGAL" de ayni tuzak: askeri isgal ile usulsuz isgal (imar)
    # ayni kelime. "Kacak yapi ve usulsuz isgal" bir imar haberi.
    ("usulsuz isgal", "Konut ve kira"),
    ("kacak yapi", "Konut ve kira"),

    # "TRUMP ACCOUNTS" BIR AKTOR DEGIL, BIR PROGRAM.
    # ---------------------------------------------
    # ABD'de cocuklar icin acilan vergi avantajli yatirim hesaplari.
    # " trump " Jeopolitik'te aktor isareti oldugu icin olculdu
    # (2026-12-21): veritabanindaki bu basliklarin HEPSI Jeopolitik --
    #   "Treasury proposes eligible investments for Trump accounts."
    #   "Musk's SpaceX pledge to donate a share each to active Trump Accounts"
    # Sayfa "Bu neden kritik?" altinda enerji arzi anlatiyor, fotografi
    # BM Guvenlik Konseyi'ydi. Ayni aile: isaret dogru, BAGLAM yanlis.
    ("trump account", "Vergi ve kamu maliyesi"),
    ("trump hesap", "Vergi ve kamu maliyesi"),
)


#: BAGLAM ISTEYEN ISARETLER.
#:
#: Bazi kelimeler iki ayri dunyaya ait ve tek baslarina yaniltiyor.
#: "Yaptirim" bunun en net ornegi; bu depoda UC ayri baglamda cikti:
#:
#:   "81 ilde kirtasiye denetimi: 367 isletmeye yaptirim"   idari ceza
#:   "Fed Kurulu ... ile yaptirim karari verdi"             denetim islemi
#:   "AB, Rusya'ya yaptirimlari genisletiyor"               jeopolitik
#:
#: Ilk ikisini `MECAZ` ile tek tek yakalamaya calismak bitmez: her yeni
#: kurum icin yeni bir kalip gerekir. Dogru cozum ISARETI SARTA
#: BAGLAMAK: "yaptirim" ancak yaninda bir ULKE ya da uluslararasi
#: aktor varsa jeopolitiktir.
#:
#: Sart saglanmazsa isaret HIC eslesmiyor ve baslik diger konulara
#: bakmaya devam ediyor -- yanlis etiket yerine dogru etiket sansi.
KOSULLU_ISARET: dict[str, tuple[str, ...]] = {
    "yaptirim": (
        "abd", "ab ", "avrupa birligi", "rusya", "iran", "cin", "kuzey kore",
        "venezuela", "suriye", "belarus", "ukrayna", "israil", "turkiye",
        "ulkeye", "ulkelere", "ihracat", "ithalat", "ambargo", "bm ",
        "birlesmis milletler", "nato", "hazine bakanligi", "ofac",
        "sanction",
    ),
    "ambargo": (
        "abd", "ab ", "rusya", "iran", "cin", "kuzey kore", "venezuela",
        "suriye", "petrol", "silah", "ulkeye", "ihracat", "ithalat",
    ),
    # "CUZDAN" TURKCEDE ONCE PARA CUZDANIDIR.
    #
    # Olculdu (2026-08-24), kripto isaretleri eklendikten sonraki ilk
    # toplamada siteye su girdi:
    #
    #     "CÜZDANLAR RAHAT NEFES ALACAK: BİM'DE DEV FIRSAT GÜNLERİ
    #      BAŞLIYOR!"  ->  Kripto varlıklar
    #
    # Market indirim duyurusu, kripto rozetiyle. Kelime sinirini
    # eklemek bunu COZMEZ: "cuzdanlar" gercekten "cuzdan" ile
    # basliyor -- sorun sinirda degil, isaretin KENDISINDE. Kripto
    # anlamini tasiyan sey "cuzdan" degil, yanindaki baglam.
    #
    # Ingilizcesi de ayni sinifta: "wallet" once ODEME cuzdanidir --
    # "Apple Wallet", "mobile wallet", "digital wallet" hepsi odeme
    # haberi. Kripto anlamini veren sey kelimenin kendisi degil,
    # yanindaki baglam.
    #
    # KOSUL LISTESI YALNIZCA VAR OLAN ISARETLERE YAZILIR: burada
    # anahtar olarak yazilan dizge `KONU_ISARETLERI` icinde gecmiyorsa
    # kosul HIC SORULMAZ ve olu kod olur. Sinama bunu tutuyor.
    "cuzdan": (
        "bitcoin", "btc", "ethereum", "eth", "kripto", "crypto", "token",
        "blockchain", "blok zincir", "coin", "soguk cuzdan",
        "donanim cuzdan", "metamask", "ledger", "stablecoin", "defi",
        "nft", "altcoin",
    ),
    "wallet": (
        "bitcoin", "btc", "ethereum", "eth", "kripto", "crypto", "token",
        "blockchain", "coin", "cold wallet", "hardware wallet",
        "metamask", "ledger", "stablecoin", "defi", "nft", "altcoin",
        "on-chain", "web3",
    ),
}


_ISARET_ONBELLEK: dict[str, "re.Pattern"] = {}


def _isaret_var(metin: str, isaret: str) -> bool:
    """Isaret metinde KELIME BASINDA geciyor mu?

    NEDEN DUZ `in` YETMIYOR
    -----------------------
    Olculdu (2026-08-23) ve sitede yayimlandi:

        "Vergi mufettisleri ... matrah farkini ortaya cikardi"
            -> Enflasyon

    Sebep: enflasyon isaretlerinden biri "ufe" ve "mufettisleri"
    kelimesinin ICINDE geciyor (m-UFE-ttisleri). Duz alt dize aramasi
    kelimenin neresinde oldugunu umursamiyor.

    Bu depoda ayni sinif tuzak bugun ALTI kez cikti: "9,5" -> "$89,55",
    "akis-liste" -> "ai-akis-liste", "width" -> "max-width",
    "grafik:" -> "grafik_tur:". Farki, bunun URETIM KODUNDA olmasi ve
    okurun gordugu etiketi bozmasi.

    NEDEN SONA DEGIL YALNIZCA BASA SINIR
    ------------------------------------
    Isaretlerin bir kismi bilerek KISALTILMIS: "kamu maliyes"
    ("maliyesi" ve "maliyesine" ikisini de yakalasin diye),
    "ihracat kisitlamas", "baris gorusme". Sona da sinir koymak
    onlari bozardi.

    Basa sinir yeterli: "ufe" artik "mufettisleri" icinde eslesmiyor
    ama "ufe yillik" icinde esleşiyor.

    Cok kelimeli isaretlerde de ayni kural islior: sinir ilk
    kelimenin basina konuyor.
    """
    kalip = _ISARET_ONBELLEK.get(isaret)
    if kalip is None:
        # SINIR YALNIZCA ISARET HARFLE BASLIYORSA.
        # ----------------------------------------
        # Isaretlerin bir kismi ZATEN bosluk ya da noktalama ile
        # basliyor: " trump ", "ab ", "bm ". Onlara da lookbehind
        # eklemek, boslugun ONCESINDEKI harfe takiliyor ve isaret HIC
        # eslesmiyordu.
        #
        # Olculdu (2026-08-23): bu hata 58 yayimlanmis sayfayi
        # dusurdu -- hepsi Trump/ABD siyaseti haberleriydi ve
        # " trump " isaretiyle yakalaniyorlardi. Site haritasi
        # karsilastirmasi yakaladi.
        #
        # Kendi yazdigim kelime siniri duzeltmesinin yan etkisiydi:
        # bir tuzagi kapatirken yenisini actim.
        onek = r"(?<![0-9a-z])" if isaret[:1].isalnum() else ""
        kalip = re.compile(onek + re.escape(isaret))
        _ISARET_ONBELLEK[isaret] = kalip
    if not kalip.search(metin):
        return False
    # Baglam sarti varsa aranan ikinci isaret de bulunmali.
    sartlar = KOSULLU_ISARET.get(isaret)
    if sartlar and not any(x in metin for x in sartlar):
        return False
    return True


def konu_bul(baslik: str, varsayilan: str = "") -> str:
    """Baslikta ekonomi konusu arar. Bulamazsa `varsayilan` doner.

    Ticari cagrilarda `varsayilan` BOS gecilir: konu bulunamayan oge
    alinmaz. Resmi cagrilarda varsayilan verilir, cunku o beslemelerde
    her sey zaten ekonomidir.
    """
    k = _aranacak(baslik)
    # MECAZ ONCE COZULUYOR.
    #
    # "savas" isareti Jeopolitik'te ve liste sirasinda Doviz'den de
    # Sirket haberleri'nden de ONCE geliyor -- ilk eslesen kazandigi
    # icin siralamayla duzeltilemez. Olculdu ve yayimlandi:
    #   "55 milyar euroluk miras savasi"  -> Jeopolitik
    #   "Fiyat savasi kizisti"            -> Jeopolitik
    # Ikisi de sirket haberi. Miras davasi jeopolitik sayilinca izleme
    # listesi de o konudan geldi: "Brent petrol, Ons altin, CDS primi".
    for kalip, konu in MECAZ:
        if kalip in k:
            return konu
    for konu, isaretler in KONU_ISARETLERI:
        if any(_isaret_var(k, i) for i in isaretler):
            return konu
    # Ana tablo bos dondu: zayif kaliplara BURADA bakiliyor. Sirasi
    # onemli -- once bakilsaydi dogru etiketleri ezerdi.
    for konu, isaretler in IKINCIL_ISARETLER:
        if any(_isaret_var(k, i) for i in isaretler):
            return konu
    return varsayilan


#: Imza cikarilirken atilan, ayirt ediciligi olmayan kelimeler.
_ETKISIZ = frozenset({
    "ve", "ile", "icin", "bir", "bu", "su", "the", "and", "for", "with",
    "son", "yeni", "daha", "gore", "sonra", "once", "kadar", "olarak",
    "dakika", "haberi", "aciklandi", "belli", "oldu", "sonuc",
})

#: Turkce eklerin karsilastirmayi bozmamasi icin kelimeler govdeye
#: kirpilir. "turistler" ve "turistlerden" ayni govdeye ("turis") duser.
#: Bes harf olculdu: dorde inince alakasiz kelimeler birlesiyor
#: ("kredi"/"kriz" -> "kred"/"kriz" ayri ama "banka"/"bankacilik" zaten
#: birlesiyordu), altiya cikinca ekli bicimler ayrisiyor.
_GOVDE_UZUNLUK = 5


def _imza(baslik: str) -> frozenset[str]:
    k = re.sub(r"[^a-z0-9 ]", " ", _katla(baslik))
    return frozenset(
        p[:_GOVDE_UZUNLUK] for p in k.split()
        if len(p) > 2 and p not in _ETKISIZ
    )


#: Iki baslik ayni haberi mi anlatiyor?
#: Ortusme orani = ortak govde / kisa basligin govde sayisi.
ORTUSME_ESIGI = 0.55

#: En az kac ortak govde aransin -- tek ortak kelimeyle %50 orana ulasip
#: alakasiz iki basligin birlesmesini engelliyor.
#:
#: AMA bu sart tek basina kisa basliklarda tekillemeyi TAMAMEN kapatiyordu.
#: "Temmuz enflasyonu aciklandi" imzasi yalnizca {temmu, enfla} -- cunku
#: "aciklandi" etkisiz kelime. Iki gazete AYNI basligi attiginda bile ortak
#: govde ikide kaliyor, uc sarti hic saglanmiyordu; olculdu, TRT ve
#: Haberturk ayni basligi ayni gun iki kez yayimladi.
#:
#: Bu yuzden esik kisa basligin govde sayisiyla sinirlanir: iki govdeli iki
#: baslik ancak IKISI DE ortakken birlesir, ki o zaten ayni basliktir.
EN_AZ_ORTAK = 3


def _ortusuyor(ia: frozenset[str], ib: frozenset[str]) -> bool:
    if not ia or not ib:
        return False
    kisa = min(len(ia), len(ib))
    if len(ia & ib) < min(EN_AZ_ORTAK, kisa):
        return False
    return len(ia & ib) / kisa >= ORTUSME_ESIGI


def ayni_haber_mi(a: str, b: str) -> bool:
    return _ortusuyor(_imza(a), _imza(b))


def _ogeler(xml: str) -> list[dict]:
    """RSS <item> ve Atom <entry> ogelerini ayristirir."""
    sonuc = []
    for kalip in (r"<item[ >].*?</item>", r"<entry[ >].*?</entry>"):
        for blok in re.findall(kalip, xml, re.S):
            baslik = re.search(r"<title[^>]*>(.*?)</title>", blok, re.S)
            # Atom'da <link href="...">, RSS'te <link>...</link>
            adres = re.search(r'<link[^>]*href="([^"]+)"', blok) or \
                re.search(r"<link[^>]*>(.*?)</link>", blok, re.S)
            ozet = re.search(r"<description[^>]*>(.*?)</description>", blok, re.S) or \
                re.search(r"<summary[^>]*>(.*?)</summary>", blok, re.S)
            tarih = re.search(r"<pubDate[^>]*>(.*?)</pubDate>", blok, re.S) or \
                re.search(r"<published[^>]*>(.*?)</published>", blok, re.S) or \
                re.search(r"<updated[^>]*>(.*?)</updated>", blok, re.S) or \
                re.search(r"<dc:date[^>]*>(.*?)</dc:date>", blok, re.S)
            if not baslik or not adres:
                continue
            cozulen = _tarih_coz(_metin(tarih.group(1))) if tarih else ""
            if not cozulen:
                cozulen = _govdedeki_tarih(blok)
            sonuc.append({
                "baslik": _metin(baslik.group(1)),
                "adres": _metin(adres.group(1)),
                "ozet": _metin(ozet.group(1)) if ozet else "",
                "tarih": cozulen,
            })
    return sonuc


#: Besleme basina oge siniri. Varsayilan `en_fazla`; burada yazan ezer.
#:
#: FinancialJuice dakika dakika yayin yapiyor ve tek cagrida 100 oge
#: donuyor. 12'lik varsayilan sinirla o akisin yalnizca son on dakikasi
#: aliniyordu -- olculdu: 100 ogeden 3'u siteye giriyordu.
#:
#: 70 -> 100: kaynak zaten 100'de kesiyor, biz ustune 30 oge daha
#: atiyorduk. Calistirmalar arasi bir saat varsa o 30 oge bir daha hic
#: gorunmuyor -- kalici kayip.
BESLEME_SINIRI = {"FJUICE": 100}

#: AKIS BESLEMELERI -- konu bulunamasa da ALINIR.
#:
#: Normalde ticari bir ogede konu bulunamazsa oge atiliyor. Kural genel
#: gazeteler icin dogru: "Ünlü oyuncu boşandı" haberinin ekonomi
#: konusu yoktur ve siteye girmemelidir.
#:
#: FinancialJuice bir GAZETE DEGIL, finans teli. Kural orada tersine
#: caliSiyordu -- olculdu, 100 ogenin 45'i "konu bulunamadi" diye
#: atiliyordu ve atilanlarin icinde sunlar vardi:
#:
#:   US Wholesale Inventories MoM Actual 0.2% (Forecast 0.3%)
#:   U.S. military aware of North Korea missile launch
#:   Yemen: Houthi spokesperson statement
#:
#: Yani tam olarak sitenin aradigi sey: rakam+beklenti tasiyan veri
#: aciklamalari ve jeopolitik gelismeler. Konu isaretleri Turkce
#: kaliplar uzerine kurulu ve bu basliklarin hicbirine takilmiyor.
#:
#: Bu beslemelerde konu bulunamayan oge, beslemenin VARSAYILAN konusuyla
#: aliniyor. Konu bulunamamis olmasi, sayfa uretilecegi anlamina gelmez
#: -- `gundem_yorum.siniflandir` o karari ayrica veriyor ve govdesi
#: olmayan baslik yine sayfa almiyor. Oge yalnizca CANLI AKISA giriyor.
AKIS_BESLEMELERI = frozenset({"FJUICE"})

#: Basliktan silinecek kaynak onekleri. Kunye sayfada ayrica basiliyor;
#: onek basligin yarisini yiyor ve listede tekrar gorunuyor.
_ONEKLER = (
    re.compile(r"^\s*FinancialJuice\s*:\s*", re.I),
)

#: Veri aciklamasi basliginda konu bulunamazsa kullanilacak esleme.
#:
#: "Eurozone Retail Sales YoY Actual 0.7%" gibi basliklar Turkce konu
#: isaretlerinin hicbirine takilmiyor ve ticari kaynakta konu
#: bulunamayan oge ALINMIYOR. Oysa bunlar sitenin en degerli
#: iceriklerinden: rakam ve beklenti basligin icinde.
VERI_KONULARI = (
    (("cpi", "inflation", "price index", "ppi", "hicp"), "Enflasyon"),
    (("unemployment", "payroll", "jobless", "employment", "wage",
      "labour", "labor"), "İstihdam ve ücret"),
    (("trade balance", "exports", "imports", "current account"),
     "Dış ticaret"),
    # "wholesale", "durable goods", "factory orders" eksikti ve bu
    # basliklar -- rakam ve BEKLENTI tasiyan, sitenin en degerli veri
    # ogeleri -- konu bulunamadigi icin "Sirket haberleri"ne dusuyordu.
    (("retail sales", "gdp", "pmi", "industrial production",
      "industrial orders", "confidence", "sentiment", "consumer spending",
      "wholesale", "durable goods", "factory orders", "business climate",
      "economic activity", "capacity utilization"),
     "Borsa"),
    (("interest rate", "rate decision", "central bank", "boe", "fed",
      "ecb", "boj"), "Para politikası"),
    (("crude", "oil", "gas", "opec", "refinery"), "Enerji"),
    (("housing", "building permits", "construction"), "Konut ve kira"),
)


def _onek_sil(baslik: str) -> str:
    for d in _ONEKLER:
        baslik = d.sub("", baslik)
    return baslik.strip()


def veri_konusu(baslik: str) -> str:
    """Veri aciklamasi basligindan konu. Bulamazsa bos."""
    k = _aranacak(baslik)
    for isaretler, konu in VERI_KONULARI:
        if any(i in k for i in isaretler):
            return konu
    return ""


#: Okunamayan beslemeler. `cek()` her cagrida temizler ve doldurur.
#:
#: NEDEN VAR: besleme hatasi SESSIZDI -- `except: return []`. Bir kaynak
#: coktugunde gundem o kaynaksiz uretiliyor ve hicbir yerde iz kalmiyordu.
#: Olculdu: FinancialJuice bir calistirmada hic gelmedi ve gundemde
#: 89 haberin 0'i o kaynaktandi; hata mesaji olmadigi icin once
#: siniflandirma sorunu sanildi. Bir kaynagin CALISMAMASI ile o kaynakta
#: HABER OLMAMASI ayni sey degil ve ayirt edilebilmeli.
OKUNAMAYAN: list[tuple[str, str]] = []


def _besleme_oku(c: httpx.Client, tanim, en_fazla: int) -> list[Haber]:
    kod, kisa, tam, adres, varsayilan, dil, ticari = tanim
    try:
        y = c.get(adres)
        y.raise_for_status()
    except httpx.HTTPError as e:
        OKUNAMAYAN.append((kod, f"{type(e).__name__}: {e}"[:120]))
        return []

    eski_sinir = (datetime.now(timezone.utc).date()
                  - timedelta(days=GECERLILIK_GUN)).isoformat()
    cikti: list[Haber] = []
    sinir = BESLEME_SINIRI.get(kod, en_fazla)

    for o in _ogeler(y.text)[:sinir]:
        baslik = _onek_sil(o["baslik"])
        if not baslik or len(baslik) < 12:
            continue

        if ticari:
            # Gurultu suzgeci AKIS BESLEMELERINDE DE calisiyor: konu
            # sartini kaldirmak, magazin/asayis basligini kabul etmek
            # anlamina gelmemeli.
            if gurultu_mu(baslik):
                continue
            konu = konu_bul(baslik, "") or veri_konusu(baslik)
            if not konu:
                # Genel gazetede konu bulunamayan oge ALINMAZ.
                # Akis beslemesinde ALINIR (bkz. AKIS_BESLEMELERI).
                if kod not in AKIS_BESLEMELERI:
                    continue
                konu = varsayilan
            # Arama motoru icin tutulan bayat sayfalari eler.
            if o["tarih"] and o["tarih"] < eski_sinir:
                continue
        else:
            konu = konu_bul(baslik, varsayilan)

        cikti.append(Haber(
            kaynak_kodu=kod, kurum=kisa, kurum_tam=tam,
            baslik=baslik, adres=o["adres"], ozet=_ozet_kirp(o["ozet"]),
            tarih=o["tarih"], konu=konu, dil=dil, ticari=ticari,
        ))
    return cikti


def _ozet_kirp(metin: str, en_cok: int = 400) -> str:
    """Ozeti CUMLE SINIRINDA kirpar -- kelime ortasindan degil.

    OLCULEN HATA: `ozet[:400]` kelimeyi ortadan kesiyordu ve sayfada
    "Ne oldu?" satiri soyle bitiyordu:

        "...ve 2 milyon TL'nin 32 gü"

    Okur bunu bir sayfa hatasi olarak goruyor -- hakli olarak.

    SIRA: once cumle sonu (nokta/unlem/soru), yoksa kelime sonu.
    Ikisi de bulunamazsa sert kirpma kaliyor ama o durumda ucnokta
    ekleniyor, boylece kesildigi BELLI oluyor.

    Ucnokta yalnizca GERCEKTEN kisaltildiginda ekleniyor; metin zaten
    sinirin altindaysa dokunulmuyor.
    """
    metin = (metin or "").strip()
    if len(metin) <= en_cok:
        return metin
    parca = metin[:en_cok]
    # Cumle sonu ara -- sinirin makul bir kismindan sonrasinda olmali,
    # yoksa cok kisa bir ozet kalir.
    for isaret in (". ", "! ", "? "):
        i = parca.rfind(isaret)
        if i > en_cok * 0.5:
            return parca[:i + 1].strip()
    i = parca.rfind(" ")
    if i > en_cok * 0.5:
        return parca[:i].rstrip(" ,;:-") + "…"
    return parca.rstrip(" ,;:-") + "…"


def cek(kod: str = "", en_fazla: int = 12) -> list[Haber]:
    """Beslemeleri okur. `kod` verilirse yalnizca o besleme.

    Beslemeler PARALEL okunur. Yirmi dort besleme sirayla okundugunda
    calisma bir dakikaya yaklasiyordu; bu dogrudan GitHub Actions dakikasi
    demek ve saatlik calismada aylik kotayi yiyor.
    """
    secilen = [b for b in BESLEMELER if not kod or b[0] == kod]
    OKUNAMAYAN.clear()
    haberler: list[Haber] = []

    with httpx.Client(headers=BASLIKLAR, timeout=ZAMAN_ASIMI,
                      follow_redirects=True) as c:
        with _cf.ThreadPoolExecutor(max_workers=8) as havuz:
            for parca in havuz.map(
                    lambda t: _besleme_oku(c, t, en_fazla), secilen):
                haberler.extend(parca)

    # 1) Ayni duyuru birden fazla beslemede olabilir -- adrese gore tekille
    gorulen: set[str] = set()
    tekil = [h for h in haberler
             if not (h.adres in gorulen or gorulen.add(h.adres))]

    # 2) Ayni HABER farkli kaynaklarda farkli baslikla cikar. Besleme
    #    sirasi editoryaldir: listede once gelen kaynak tutulur.
    sira = {b[0]: i for i, b in enumerate(BESLEMELER)}
    tekil.sort(key=lambda h: (sira.get(h.kaynak_kodu, 99),
                              h.tarih or "0000-00-00"))
    #    ELEME GUNE GORE KOVALANIYOR.
    #
    #    Imza karsilastirmasi butun listede yapiliyordu ve DUZENLI
    #    YAYIMLANAN resmi belgeleri birbirine eziyordu. Olculdu:
    #
    #      "Minutes of the FOMC, March 17-18, 2026"   (8 Nisan)
    #      "Minutes of the FOMC, July 28-29, 2026"    (19 Agustos)
    #
    #    Govdeler: ortak 6 / kisa 7 = 0,86 ortusme. Tek fark ay adi;
    #    gun numaralari govdeye kirpilirken dusuyor. Sonuc, Temmuz
    #    toplantisinin tutanaklari NISAN'dakine benzedigi icin hic
    #    alinmadi -- 5 Agustos'tan beri depoda tek bir Fed kaydi yok.
    #
    #    Elemenin amaci "ayni gun bes kaynakta cikan ayni haber"; farkli
    #    aylarda cikan iki ayri belge degil. Gun olcute katiliyor.
    #
    #    Ayni hata sinifi bu depoda daha once `insa.tekilles` icinde de
    #    yasandi ("Borsa gunu yukselisle tamamladi" her yukselis gununde
    #    yeniden yaziliyor) ve orada da cozum gunu olcute katmakti.
    secili: list[Haber] = []
    imzalar: dict[str, list[frozenset[str]]] = {}
    for h in tekil:
        im = _imza(h.baslik)
        gun = (h.tarih or "0000-00-00")[:10]
        if any(_ortusuyor(im, v) for v in imzalar.get(gun, ())):
            continue
        secili.append(h)
        imzalar.setdefault(gun, []).append(im)

    # En yeni once; tarihi cozulemeyenler sona
    secili.sort(key=lambda h: h.tarih or "0000-00-00", reverse=True)
    return secili


def bugun() -> str:
    return datetime.now(timezone.utc).date().isoformat()
