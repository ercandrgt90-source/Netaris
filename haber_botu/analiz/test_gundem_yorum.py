"""gundem_yorum.py testleri -- hangi haber yorumlanir, hangi metinle.

Iki tur sessiz hata var:

  1. Isaret diakritikli yazilirsa HICBIR ZAMAN eslesmez. Haber rutin
     sayilir, sayfasi uretilmez, kimse fark etmez -- TCMB'nin 16
     duyurusunun 16'si bir sure boyle gorunmez kaldi.
  2. Yerli kurum yabanci baglam metnini alirsa cikan yazi YANLIS olur:
     TCMB karari "gelismekte olan ulkelere referans olusturur" diye
     anlatilir. Kod calisir, test yoksa fark edilmez.

Calistirma:  python analiz/test_gundem_yorum.py
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))

import gundem_yorum as gy  # noqa: E402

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


def yorumlanir(baslik: str, konu: str, kurum: str = "",
               ticari: bool = False) -> bool:
    return gy.siniflandir(baslik, konu, kurum, ticari).yorumlanir


print("\nTCMB -- yorumlanmasi GEREKENLER")
esit(yorumlanir("Para Politikası Kurulu Toplantı Özeti (2026-32)",
                "Para politikası", "TCMB"), True, "PPK toplanti ozeti")
esit(yorumlanir("Faiz Oranlarına İlişkin Basın Duyurusu (2026-28)",
                "Para politikası", "TCMB"), True, "faiz karari")
esit(yorumlanir("Aylık Fiyat Gelişmeleri (Haziran 2026)",
                "Enflasyon", "TCMB"), True, "fiyat gelismeleri")
esit(yorumlanir("Sektörel Enflasyon Beklentileri (Temmuz 2026)",
                "Enflasyon", "TCMB"), True, "enflasyon beklentileri")
esit(yorumlanir("Hanehalkı Beklenti Anketi (Temmuz 2026)",
                "Para politikası", "TCMB"), True, "beklenti anketi")
esit(yorumlanir("Ödemeler Dengesi İstatistikleri",
                "Bankacılık", "TCMB"), True, "odemeler dengesi")
esit(yorumlanir("Finansal İstikrar Raporu (Mayıs 2026)",
                "Bankacılık", "TCMB"), True, "finansal istikrar raporu")

print("\nTCMB -- rutin sayilmasi GEREKENLER")
esit(yorumlanir("Haftalık Akım Faiz ve Kâr Payı İstatistikleri",
                "Para politikası", "TCMB"), False,
     "haftalik veri -- 'faiz' gecse de rutin")
esit(yorumlanir("Haftalık Para ve Banka İstatistikleri",
                "Bankacılık", "TCMB"), False, "haftalik banka verisi")
esit(yorumlanir("Dijital Türk Lirası Projesi Ekosistemine Katılım Çağrısı",
                "Para politikası", "TCMB"), False, "katilim cagrisi")
esit(yorumlanir("Menkul Kıymet İstatistikleri",
                "Piyasa düzenlemesi", "TCMB"), False, "rutin istatistik")
esit(yorumlanir("Veri Yayımlama Takvimi 2027",
                "Para politikası", "TCMB"), False, "takvim duyurusu")

print("\nYabanci kaynaklar bozulmadi")
esit(yorumlanir("Federal Reserve issues FOMC statement",
                "Para politikası", "Fed"), True, "FOMC bildirisi")
esit(yorumlanir("Federal Reserve Board requests comment on a rule",
                "Bankacılık", "Fed"), False, "gorus talebi rutin")
esit(yorumlanir("China's crude oil imports fell in the second quarter",
                "Enerji", "EIA"), True, "ham petrol ithalati")
esit(yorumlanir("SEC announces personnel appointment",
                "Piyasa düzenlemesi", "SEC"), False, "atama rutin")

print("\nRutin ONCE bakilir -- ortusen isaretler")
esit(yorumlanir("Requests comment on interest rate rule",
                "Para politikası", "Fed"), False,
     "hem 'requests comment' hem 'interest rate' -- rutin kazanir")

print("\nDiakritik -- katlanmis eslesme")
esit(yorumlanir("PARA POLİTİKASI KURULU KARARI",
                "Para politikası", "TCMB"), True, "buyuk harf + noktali I")
esit(yorumlanir("TÜFE Aylık Değişim", "Enflasyon", "TCMB"), True, "TUFE umlautlu")
esit(gy._katla("İSTANBUL Ğ Ş Ü Ö Ç I ı"), "istanbul g s u o c i i", "katlama tablosu")

print("\nYERLI vs YABANCI -- ayni konu, AYRI metin")
_y = gy.siniflandir("Faiz Oranlarına İlişkin Basın Duyurusu",
                    "Para politikası", "TCMB")
_d = gy.siniflandir("Federal Reserve issues FOMC statement",
                    "Para politikası", "Fed")
esit(_y.neden_onemli == _d.neden_onemli, False, "baglam metinleri ayri")
esit("TCMB" in _y.neden_onemli, True, "yerli metin TCMB'den soz eder")
esit("gelişmekte olan" in _y.neden_onemli, False,
     "yerli metin Turkiye'yi 'gelismekte olan ulke' diye ANLATMAZ")
esit(any("finansman gideri" in k for k in _y.kanallar), True,
     "yerli kanal sirket bilancosuna baglanir")
esit(_y.kanal_basligi, gy.BASLIK_YERLI, "yerli baslik")
esit(_d.kanal_basligi, gy.BASLIK_DUNYA, "dunya basligi")

# --------------------------------------------------------------------
# BU BEKLENTI DEGISTI -- ve degisme sebebi kayda geciyor.
#
# Onceki surumde burasi sunu SART KOSUYORDU:
#     esit("Türkiye" in _d.kanal_basligi, True)
# Yani sinama, dunya haberinin Turkiye uzerinden anlatilmasini
# koruyordu. O gunku tasarim buydu: site Turkiye odakli basladi ve
# "yabanci haber" demek "Turkiye'ye nasil yansir" demekti.
#
# Olculdu (2026-08-23): 120 haberin 87'si dunya bolgeliydi. Yani
# istisna sanilan sey ana kutle olmustu. Ayrica yorumlanan 19 dunya
# haberinde toplam DORT farkli metin vardi; ayni cumle ABD-Kanada
# ticaretinde de Iran aciklamasinda da birebir tekrarliyordu.
#
# Editoryal karar: dunya haberi KENDI piyasasiyla anlatilir. Kanada'nin
# muzakereyi askiya almasinin konusu CAD, USMCA ve otomotivdir;
# Turkiye'nin enerji faturasi degil.
#
# Sinama artik bunun TERSINI tutuyor.
# --------------------------------------------------------------------
esit("Türkiye" in _d.kanal_basligi, False,
     "dunya basligi Turkiye'den soz ETMEZ")
esit("Türkiye" in _d.neden_onemli, False,
     "dunya metni Turkiye'den soz ETMEZ")
esit(any("Türkiye" in k for k in _d.kanallar), False,
     "dunya kanallari Turkiye'den soz ETMEZ")
esit("Türkiye" in _y.kanal_basligi, False,
     "yerli: TCMB karari Turkiye'ye aktarilmaz, burada alinir")

# Dunya kumesi, dunya haberlerinde GERCEKTEN gorulen konulari
# karsilamali -- yoksa sessizce eski Turkiye metnine dusulur.
print()
print("Dunya baglami, dunya haberlerinin konularini kapsiyor")
for _k in ("Jeopolitik", "Dış ticaret", "Enerji", "Para politikası",
           "Şirket haberleri", "Borsa", "Piyasa düzenlemesi"):
    esit(_k in gy.DUNYA_BAGLAMI, True, f"'{_k}' dunya baglami var")

# Hicbir dunya metninde Turkiye gecmemeli.
_kirli = [k for k, (n, kan) in gy.DUNYA_BAGLAMI.items()
          if "Türkiye" in n or any("Türkiye" in x for x in kan)]
esit(_kirli, [], "dunya baglamlarinin HICBIRINDE Turkiye gecmiyor")

# Metinler birbirinden farkli olmali -- kalip cumle tekrari, metnin
# okunmadan uretildigini gosterir.
_metinler = [n for n, _ in gy.DUNYA_BAGLAMI.values()]
esit(len(set(_metinler)), len(_metinler),
     "her konunun metni AYRI (kalip tekrari yok)")

print("\nEnflasyon yerli baglami -- TMS 29 cift sayim uyarisi")
_e = gy.siniflandir("Aylık Fiyat Gelişmeleri", "Enflasyon", "TCMB")
esit(any("TMS 29" in k for k in _e.kanallar), True, "TMS 29 kanali var")
esit(any("çift sayım" in k for k in _e.kanallar), True,
     "duzeltilmis tabloyu tekrar aritmanin cift sayim oldugu yaziyor")

print("\nBaglam tabloları -- eksiksizlik")
for konu in gy.YERLI_BAGLAMI:
    esit(konu in gy.KONU_BAGLAMI, True, f"'{konu}' iki tabloda da var")
for konu, (neden, kanallar) in gy.YERLI_BAGLAMI.items():
    esit(bool(neden) and len(kanallar) >= 2, True,
         f"'{konu}' neden + en az 2 kanal")
esit(gy.siniflandir("Faiz kararı", "Bilinmeyen konu", "TCMB").yorumlanir,
     False, "tanimsiz konu yorumlanmaz")

print("\nTicari akis -- MAKRO konu + OLAY isareti")
esit(yorumlanir("SSK ve Bağ-Kur emeklilerinin Temmuz ayı zam oranı belli oldu",
                "İstihdam ve ücret", "Dünya", True), True,
     "kalip arama kacirmisti: 'emekliLERININ ... ZAM orani'")
esit(yorumlanir("Temmuz ayı dış ticaret rakamları açıklandı",
                "Dış ticaret", "AA", True), True, "veri duyurusu")
esit(yorumlanir("2027 memur ve emekli maaşı Ocak zammı şekilleniyor",
                "İstihdam ve ücret", "Ekonomist", True), True, "zam haberi")
esit(yorumlanir("Temmuzda fiyatı en çok artan ve azalan ürünler belli oldu",
                "Enflasyon", "TRT Haber", True), True, "fiyat verisi")

print("\nTicari akis -- sirket haberi RUTIN kalir")
esit(yorumlanir("Shell, Avrupa portföyünü TotalEnergies'e satıyor",
                "Enerji", "AA", True), False,
     "makro konu ama olay isareti yok -- tek sirketin islemi")
esit(yorumlanir("Flotek, Porto Riko'da 400 milyon dolarlık sözleşme imzaladı",
                "Enerji", "Ekonomist", True), False, "sozlesme haberi")
esit(yorumlanir("Çelebi Havacılık portföyüne THY'yi dahil etti",
                "Şirket haberleri", "Ekonomim", True), False,
     "Sirket haberleri makro konu DEGIL")

print("\nOlay isaretlerinde bosluk tuzagi")
esit(gy._icerir("Bu zaman diliminde", (" zam ",)), False,
     "'ZAMan' icinde ' zam ' eslesmemeli")
esit(gy._icerir("Zam geldi", (" zam ",)), True,
     "baslikta ILK kelime olsa da eslesir -- metin bosluklarla paylaniyor")
esit(gy._icerir("Kirada zam oranı", (" zam ",)), True, "gercek 'zam' eslesir")
esit(gy._icerir("Karar verildi", (" veri ",)), False,
     "'VERIldi' icinde ' veri ' eslesmemeli")

print("\nIsaretler katlanmis yazilmis olmali")
for i in gy.RUTIN_ISARETLER + gy.ETKILI_ISARETLER:
    if gy._katla(i) != i:
        esit(gy._katla(i), i, f"isaret diakritikli: {i!r}")
esit(all(gy._katla(i) == i for i in
         gy.RUTIN_ISARETLER + gy.ETKILI_ISARETLER + gy.OLAY_ISARETLERI),
     True, "butun isaretler ASCII -- yoksa hic eslesmezler")

print("\nMAKRO_KONULAR baglam tablosunda karsiligi olmali")
for _k in gy.MAKRO_KONULAR:
    esit(_k in gy.KONU_BAGLAMI, True, f"'{_k}' baglami var")
esit("Şirket haberleri" in gy.MAKRO_KONULAR, False,
     "tek sirket haberi makro kanal anlatmayi hak etmez")
esit("Düzenleme" in gy.MAKRO_KONULAR, False, "idari islem makro degil")

print("\nYABANCI MERKEZ BANKASI YERLI BAGLAM ALMIYOR")
# Olculdu (2026-12-16): "Isvec Merkez Bankasi faizi sabit tuttu"
# uygulamada "TCMB politika faizi, yurt ici fonlama maliyetinin
# cipasidir" paragrafiyla yayimlandi.
_TCMB = gy.YERLI_BAGLAMI["Para politikası"][0]
for _b in ("İsveç Merkez Bankası faizi sabit tuttu: 2027 için artış sinyali",
           "Özbekistan Merkez Bankası faizi yüzde 14'te tuttu"):
    _r = gy.siniflandir(_b, "Para politikası", "Dünya", ticari=True)
    esit(_r.yorumlanir and _r.neden_onemli != _TCMB, True,
         f"yabanci: {_b[:40]}")
# Ulke merkez bankasini NITELEMIYORSA yerli kalir; baslikta baska bir
# yerde "Fed" gecmesi ozneyi degistirmez.
for _b in ("Merkez Bankası Fed kararının ardından faizi sabit tuttu",
           "Merkez Bankasından kredi kararı: Süre uzatıldı",
           "TCMB: Enflasyonun ana eğilimi geriledi"):
    _r = gy.siniflandir(_b, "Para politikası", "Ekonomim", ticari=True)
    esit(_r.neden_onemli, _TCMB, f"yerli: {_b[:40]}")
import baglam as _bg  # noqa: E402
esit(_bg.merkez_bankasi_ulkesi("Japonya'nın merkez bankası faiz artırdı"),
     "JP", "iyelik ekli nitelik")
esit(_bg.merkez_bankasi_ulkesi("Avrupa Merkez Bankası faizi indirdi"),
     "EU", "Avrupa")
# Niteleyici ulke GENEL ulke karari vermiyor (yalnizca MB kalibinda).
esit(_bg.haber_ulkesi("Türkiye-Azerbaycan doğalgaz anlaşması imzalandı"),
     "TR", "Azerbaycan basligin her yerinde ulke belirlemiyor")
esit(_bg.haber_ulkesi("Romanya Merkez Bankası oybirliğiyle faizi sabit tuttu"),
     "RO", "Romanya MB TR sayilmiyor")
esit(_bg.haber_ulkesi("Merkez Bankası faizi sabit tuttu"), "TR",
     "nitelenmemis MB hala TR")
# Yeni ulke kodu okunur ada sahip olmali -- olay grubu adlandiriyor.
import olay_grubu as _og  # noqa: E402
for _i, _u in list(_bg.ULKE_ADLARI) + list(_bg._MB_ULKE_EK):
    esit(_u in _og.ULKE_ADI, True, f"{_u} okunur ada sahip")

# --------------------------------------------------------------------
# PROGRAM SABLONU: "Trump Accounts" (olculdu 2026-12-22: 12 haberin
# tamami "Vergi ve kamu maliyesi"ne gecince olay kapisinda elendi;
# o konunun sablonu da OTV/KDV anlatiyordu).
# --------------------------------------------------------------------
for _b in ("Treasury proposes eligible investments for Trump accounts.",
           "Musk's SpaceX pledge to donate a share each to active Trump Accounts $SPCX",
           "Trump Speaking About Trump Accounts - WATCH LIVE"):
    _g = gy.siniflandir(_b, "Vergi ve kamu maliyesi", "FinancialJuice", True)
    esit(_g.yorumlanir, True, f"program yayimlanir: {_b[:40]}")
    esit("Trump Hesapları" in _g.neden_onemli, True, "program sablonu")
    esit(any("ÖTV" in k for k in _g.kanallar), False,
         "yerli vergi sablonu degil")
    esit(_g.kanal_basligi, gy.BASLIK_DUNYA, "dunya basligi")
esit(gy.program_baglami("Trump threatens new sanctions on Iran"), None,
     "Trump'in jeopolitik haberi program sayilmaz")
esit(gy.siniflandir("Trump threatens new sanctions on Iran", "Jeopolitik",
                    "FinancialJuice", True).neden_onemli
     == gy.program_baglami("Trump Accounts").neden_onemli, False,
     "jeopolitik haber kendi sablonunu aliyor")
esit(gy.program_baglami("Trump Hesaplarına ilk hisseler geldi") is not None,
     True, "ceviri de eslesiyor (yedek)")
# Depo deseni sablonla ayni programi kapsamali: biri digerinden habersiz
# genisletilirse insa haberi alir ama sablonsuz basar (ya da tersi).
import re as _re  # noqa: E402
for _d in gy.PROGRAM_DEPO_DESENI:
    _orn = _d.strip("%")
    esit(gy.program_baglami(_orn) is not None, True,
         f"depo deseni '{_d}' bir sablona karsilik geliyor")

# Akis: insa arsivi program desenini sinirdan bagimsiz okuyor (yoksa
# Agustos-Kasim tarihli 8 program haberi sablonla bile geri gelmez).
import ast as _ast  # noqa: E402
_insa = (pathlib.Path(__file__).resolve().parents[2] / "site" / "insa.py"
         ).read_text(encoding="utf-8")
_fn = next(n for n in _ast.walk(_ast.parse(_insa))
           if isinstance(n, _ast.FunctionDef) and n.name == "arsiv_haberleri")
esit("PROGRAM_DEPO_DESENI" in _ast.unparse(_fn), True,
     "insa.arsiv_haberleri program desenini okuyor")

print(f"\n{_gecti} gecti, {_kaldi} kaldi")
sys.exit(1 if _kaldi else 0)
