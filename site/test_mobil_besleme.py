# -*- coding: utf-8 -*-
"""MOBIL BESLEMESI YENI BIR YAYIN YUZEYIDIR -- KURALLAR ONDA DA GECERLI.

BU DOSYA NEDEN VAR
------------------
`/v1/*.json` beslemesi siteyle AYNI icerigi yayimliyor ama mevcut
denetimlerin cogu HTML CIKTISINA bakiyor. Yani JSON, korumalarin
gormedigi yeni bir kapi.

Bu depoda tam bu sinif iki kez yasandi:

* Suzgec uretimde sikiydi, YAYINDA gevsekti -- kurali sikilastirmak
  depodaki eski icerigi temizlemedi.
* Korumalarin 43'u ciktiya bakiyordu ama sinamalar URETIMDEN ONCE
  kosuyordu; hepsi bos donuyordu.

Bu yuzden besleme kurallari modulun ICINDE, veri kurulurken
uygulaniyor ve burada MUTASYONLA sinaniyor: kurali bozup sinamanin
kirmiziya dondugu goruluyor.

AG KULLANILMIYOR. DISKE YAZILMIYOR.
"""

from __future__ import annotations

import json
import pathlib
import sys

_KOK = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(_KOK)]

import mobil_besleme as M                           # noqa: E402

_gecti = 0


def esit(bulunan, beklenen, aciklama: str) -> None:
    global _gecti
    if bulunan != beklenen:
        print(f"  DUSTU  {aciklama}")
        print(f"    beklenen: {beklenen!r}")
        print(f"    gelen   : {bulunan!r}")
        raise SystemExit(1)
    _gecti += 1
    print(f"  gecti  {aciklama}")


def _haber(**ek) -> dict:
    """Kurala UYAN bir haber; sinamalar tek alani bozarak kullaniyor."""
    temel = {
        "yol": "/haber/ornek-haber/",
        "baslik": "Örnek haber",
        "ozet": "Kaynağın kendi özeti.",
        "neden_onemli": "Neden önemli olduğu.",
        "konu": "Enflasyon",
        "kurum": "Reuters",
        "kurum_tam": "Thomson Reuters",
        "ticari": True,
        "adres": "https://example.org/x",
        "tarih": "2026-10-18",
        "foto": "/statik/foto/x.jpg",
        "foto_atif": "Fotoğrafçı · CC BY 4.0",
    }
    temel.update(ek)
    return temel


class _Analiz:
    """`Analiz` nesnesini taklit eden en kucuk kabuk.

    Gercek sinifi ice almak `insa.py`yi ice almak demek; o modul
    uretim yolunu kuruyor ve bir sinamanin ona dokunmamasi gerekiyor.
    """

    def __init__(self, **alanlar):
        varsayilan = {
            "slug": "ornek-analiz", "baslik": "Örnek analiz",
            "ozet": "Özet.", "sirket": "Örnek A.Ş.", "kod": "ORNEK",
            "sektor": "Sanayi", "donem": "2026 2. çeyrek",
            "kategori": "Bilanço", "tarih": "2026-10-17",
            "skor": "72", "okuma_dk": 4, "yazar": "", "unvan": "",
            "kurgusal": False, "amblem_yol": "/statik/amblem/x.svg",
            "foto": "", "foto_atif": "", "govde": "<p>Gövde.</p>",
            "kapsam": "tam", "veri_kaynagi": "KAP",
            "kaynaklar": ("KAP",), "kriterler": [], "bolumler": (),
            "sayimlar": (), "kelime": 800,
        }
        varsayilan.update(alanlar)
        for k, v in varsayilan.items():
            setattr(self, k, v)

    @property
    def yol(self) -> str:
        return f"/analiz/{self.slug}/"


print("")
print("1. ISO OLMAYAN TARIH TASINMIYOR")
# `arama.json` tarihi GORUNTU biciminde tasiyor ("14 Ekim 2026"). O
# degeri bir `tarih` alanina koymak istemcide sessizce yanlis siralama
# demek: hicbir hata gorunmez, yalnizca haberler karisik siraya girer.
esit(M._iso("2026-10-18"), "2026-10-18", "ISO tarih geçiyor")
esit(M._iso("18 Ekim 2026"), "", "GÖRÜNTÜ biçimli tarih ELENİYOR")
esit(M._iso("2026-10-18T14:05:08Z"), "", "damga ISO tarih değil")
esit(M._iso("18.10.2026"), "", "nokta biçimi eleniyor")
esit(M._iso(None), "", "None boş")
esit(M._iso(""), "", "boş boş")
esit(M._iso("2026-13-45"), "2026-13-45",
     "bicim dogru ama gun gecersiz -- BICIM denetlenir, takvim degil")
k = M.haber_ozeti(_haber(tarih="18 Ekim 2026"))
esit(k["tarih"], "", "haber kaydinda da eleniyor")

print("")
print("2. ATIFSIZ FOTOGRAF BESLEMEYE GIRMIYOR")
# CC BY atfi zorunlu; `_lisans_denetimi` bunu HTML icin "hata"
# seviyesinde tutuyor. JSON ayni cizgide olmali, yoksa atifsiz gorsel
# mobil uygulamada yayimlanir.
k = M.haber_ozeti(_haber(foto_atif=""))
esit(k["foto"], "", "atıf yoksa FOTOĞRAF da düşüyor")
esit(k["foto_atif"], "", "atıf alanı boş")
esit(k["baslik"], "Örnek haber", "haberin KENDISI düşmüyor")
k = M.haber_ozeti(_haber(foto_atif="   "))
esit(k["foto"], "", "yalnızca boşluktan oluşan atıf da geçersiz")
k = M.haber_ozeti(_haber())
esit(k["foto"], "/statik/foto/x.jpg", "atıf varsa fotoğraf GEÇİYOR")

print("")
print("3. TICARI KAYNAK ATIFSIZ TASINMIYOR")
# Kisa iktibas hakkinin sarti kaynak gostermek. Ticari bir kaynagin
# metnini kurum ya da baglanti olmadan tasimak o sarti bozar.
esit(M.haber_ozeti(_haber(adres="")), None, "ticari + adres yok -> KAYIT YOK")
esit(M.haber_ozeti(_haber(kurum="")), None, "ticari + kurum yok -> KAYIT YOK")
# TICARI OLMAYAN kaynak ICIN AYNI KATILIK UYGULANMIYOR: resmi
# kurumlarin (TCMB, Fed, EIA) kendi yayinina baglanti her zaman
# olmayabiliyor ve o metin iktibas degil.
k = M.haber_ozeti(_haber(ticari=False, adres="", kurum="TCMB"))
esit(k is not None, True, "ticari DEĞİLSE adres zorunlu değil")
esit(k["ticari"], False, "bayrak doğru taşınıyor")
k = M.haber_ozeti(_haber())
esit(k["kaynak_adres"], "https://example.org/x", "ticari kaynağın adresi var")
esit(k["kurum_tam"], "Thomson Reuters", "tam kurum adı taşınıyor")

print("")
print("4. SAYFASI OLMAYAN KAYIT GIRMIYOR")
# Tiklanamaz bir satir olurdu; `arama_dizini` ayni kurali uyguluyor.
esit(M.haber_ozeti(_haber(yol="")), None, "yol yok -> kayıt yok")
esit(M.analiz_ozeti(_Analiz(slug="")), None, "analizde de aynı")

print("")
print("5. KURGUSAL BAYRAGI ISTEMCIYE ULASIYOR")
# Isaret ulasmazsa kurgusal icerik gercek gibi gorunur.
esit(M.analiz_ozeti(_Analiz(kurgusal=True))["kurgusal"], True,
     "kurgusal=True taşınıyor")
esit(M.analiz_ozeti(_Analiz(kurgusal=False))["kurgusal"], False,
     "kurgusal=False taşınıyor")

print("")
print("6. BESLEME HESAP YAPMIYOR -- degerler AYNEN tasiniyor")
# Bu depoda ayni seyi iki yerde hesaplamak yayinda yanlis sayi
# uretti: negatif ozkaynakla +%128,5 ozkaynak karliligi, 15 ay
# oncesini "bir yil once" diye etiketlemek. Besleme TASIR.
esit(M.analiz_ozeti(_Analiz(skor="72"))["skor"], "72", "skor aynen")
esit(M.analiz_ozeti(_Analiz(skor=None))["skor"], None, "skor yoksa None")
esit(M.analiz_ozeti(_Analiz(skor=""))["skor"], None, "boş skor None")
_t = M.analiz_tam(_Analiz(
    kriterler=[{"ad": "Kârlılık", "puan": "18", "tam": "25"}]))
esit(_t["kriterler"], [{"ad": "Kârlılık", "puan": "18", "tam": "25"}],
     "kriter puanları aynen")
esit(_t["govde_html"], "<p>Gövde.</p>", "gövde aynen")

print("")
print("7. LISANSI BIZDE OLMAYAN SERI PIYASA BESLEMESINE GIRMIYOR")
# Tek kaynak `makro_uret_ucretsiz.LISANSSIZ_SERILER`. SP500 ve DJIA
# S&P Dow Jones Indices LLC, NASDAQCOM Nasdaq Inc., VIXCLS Cboe
# lisansi; FRED bunlari saglayicinin IZNIYLE dagitiyor ve o izin bize
# gecmiyor.
_yasak = frozenset({"SP500", "DJIA", "NASDAQCOM", "VIXCLS"})
_g = {
    "veri_tarihi": "2026-10-18",
    "kalemler": [
        {"kod": "ECB_USDTRY", "ad": "USD/TRY", "deger": "49,39",
         "fark": "+%0,05", "yon": "artis", "tarih": "2026-10-18"},
        {"kod": "SP500", "ad": "S&P 500", "deger": "6.712",
         "fark": "+%0,3", "yon": "artis", "tarih": "2026-10-17"},
        {"kod": "VIXCLS", "ad": "VIX", "deger": "14,2",
         "fark": "-%1", "yon": "azalis", "tarih": "2026-10-17"},
        {"kod": "DCOILBRENTEU", "ad": "Brent", "deger": "125,44",
         "fark": "-%0,06", "yon": "azalis", "tarih": "2026-10-16"},
    ],
}
_p = M.piyasa(_g, _yasak)
_kodlar = [k["kod"] for k in _p["kalemler"]]
esit(_kodlar, ["ECB_USDTRY", "DCOILBRENTEU"],
     "lisanssız seriler ÇIKARILDI, diğerleri kaldı")
esit(any(k in _yasak for k in _kodlar), False, "yasak kümeden hiçbiri yok")
# Kume BOS verilirse hicbir sey elenmemeli -- ama o durum bir kurulum
# hatasidir ve `test_lisans.py` onu ayrica yakaliyor.
esit(len(M.piyasa(_g, frozenset())["kalemler"]), 4,
     "küme boşsa eleme yapılmıyor (kurulum hatası ayrı yakalanıyor)")

print("")
print("8. PIYASA BESLEMESI 'CANLI' IDDIA ETMIYOR")
# Sayi tek basina canli fiyat izlenimi veriyor. Web tarafinda bu tam
# olarak yasandi: tarih yalnizca `title` ozniteligindeydi ve
# TELEFONDA KIMSE goremiyordu; kullanici "fiyat hic islemedi" dedi.
esit(_p["canli_degil"], True, "canlı olmadığı AÇIKÇA bildiriliyor")
esit(_p["veri_tarihi"], "2026-10-18", "şeridin veri tarihi var")
esit(bool(_p["aciklama"]), True, "okura dönük açıklama var")
for _k in _p["kalemler"]:
    esit(bool(_k["tarih"]), True, f"{_k['kod']} KENDI veri tarihini taşıyor")

print("")
print("8b. EKONOMIK TAKVIM")


class _Beklenti:
    """Hat `beklenti`yi NESNE olarak koyuyor, sozluk olarak degil.

    Bu depoda `.get()` cagirmak tam burada AttributeError uretti ve
    kusur COKME degil EKSIKLIK olarak gorundu: surpriz alani sessizce
    hic uretilmedi. Bu yuzden sinama NESNE kullaniyor.
    """

    def __init__(self, **a):
        v = {"kod": "CPI", "ad": "TÜFE", "son_deger": "%23,70",
             "son_tarih": "2026-09-01", "esik_deger": "%23,70",
             "esik_kaynak": "onceki", "dallar": ()}
        v.update(a)
        for k, d in v.items():
            setattr(self, k, d)


class _Dal:
    def __init__(self, yon, baslik, mekanizma, olcum=""):
        self.yon, self.baslik = yon, baslik
        self.mekanizma, self.olcum = mekanizma, olcum


def _kutu(**ek):
    t = {
        "ad": "TCMB Piyasa Katılımcıları Anketi", "ulke": "TR",
        "onem": 2, "kesin": False,
        "an": "2026-10-19T11:00:00+00:00",
        "yerel": "2026-10-19 14:00:00+03:00",
        "gun": "19.10", "saat": "14:00", "kaynak": "",
        "seri": "TP.ENFBEK.PKA12ENF",
        "beklenti": _Beklenti(dallar=(
            _Dal("ustunde", "%23,70 üzerinde gelirse",
                 "Faiz indirimi beklentisi zayıflar.", "Geçmişte…"),
            _Dal("altinda", "%23,70 altında gelirse",
                 "Faiz indirimi için alan genişler.", "Geçmişte…"),
        )),
    }
    t.update(ek)
    return t


# --- SAAT DILIMI ---
# Bir veri aciklamasinin saati, hangi dilimde oldugu yazilmadan
# anlamsiz: okur 14:00'i kendi saatinde sanip aciklamayi kacirir.
_o = M.takvim_ogesi(_kutu())
esit(_o["saat_dilimi"], "Europe/Istanbul", "saat dilimi ÖĞEDE yazılı")
esit(_o["an"], "2026-10-19T11:00:00+00:00", "UTC anı korunuyor")
esit(_o["yerel"], "2026-10-19 14:00:00+03:00", "yerel gösterim de var")
_t = M.takvim([_kutu()], "2026-10-18T16:00:00Z")
esit(_t["saat_dilimi"], "Europe/Istanbul", "saat dilimi BESLEMEDE de yazılı")
esit(bool(_t["aciklama"]), True, "okura dönük açıklama var")
# BESLEME METNINDE BICIMLENDIRME ISARETI OLMAZ.
#
# Ilk yazimda aciklama "`kesin` yanlissa..." diyordu ve uygulamada
# TERS TIRNAKLAR AYNEN gorundu -- istemci duz metin basiyor.
# Gercek tarayicida goruldu, kaynaga bakarak gorulemezdi.
for _alan, _metin in (("takvim aciklamasi", _t["aciklama"]),):
    for _isaret in ("`", "**", "<", ">"):
        esit(_isaret in _metin, False,
             f"{_alan}: '{_isaret}' işareti YOK (düz metin)")

# --- SAAT KESIN MI ---
# Bazi yayinlarin saati kurum tarafindan onaylanmamis. Bunu
# dusurmek, tahmini bir saati kesinmis gibi gostermek demek.
esit(_o["kesin"], False, "kesin=False TAŞINIYOR")
esit(M.takvim_ogesi(_kutu(kesin=True))["kesin"], True, "kesin=True taşınıyor")

# --- OLCU FARKLI AMA ACIKLANDI ---
# Olculdu (2026-12-17): `aciklandi` yalnizca `gerceklesen`den
# turetiliyordu; olcu uyusmadigi icin degeri bastirilan UFE iki gun
# sonra hala yaklasan gorunuyordu.
_af = M.takvim_ogesi(_kutu(aciklandi=True, olcu_farkli=True))
esit(_af["aciklandi"], True, "ölçü farklı yayın AÇIKLANDI sayılıyor")
esit(_af["olcu_farkli"], True, "nedeni istemciye gidiyor")
esit("gerceklesen" in _af, False, "değer yine BASILMIYOR")
esit(_o["aciklandi"], False, "bayraksız ve değersiz öğe yaklaşan kalıyor")

# --- SURPRIZ YONU: URETICININ SOZLUGU UYGULAMADA TANINIYOR ---
# Olculdu (2026-12-17): uretici "ust"/"alt"/"tam" yaziyor, uygulama
# "ustunde" ile karsilastiriyordu -- her surpriz "Beklentinin altında"
# diye kirmizi basiliyordu. Bu dosyanin asagidaki sinamasi da
# "ustunde" kullaniyordu, yani kusuru URETICININ DEGIL kendi
# varsayiminin sozluguyle sinadi. Sozluk artik URETICIDEN okunuyor.
import takvim_gerceklesen as _tg  # noqa: E402
_tk = (_KOK.parent / "mobil" / "app" / "takvim.tsx").read_text(encoding="utf-8")
for _f in (1.0, -1.0, 0.0):
    _y = _tg.surpriz(_f + 1, 1.0)["yon"]
    esit(f'"{_y}"' in _tk, True, f"üreticinin surpriz yönü '{_y}' uygulamada tanınıyor")

# --- BEKLENTI ILE ONCEKI DEGER AYRI ---
# Esik bazen gercek piyasa konsensusu, bazen yalnizca ONCEKI deger.
# Ikisini "beklenti" diye tek alana koymak, olmayan bir konsensus
# uydurmak olurdu.
esit(_o["esik_kaynak"], "onceki", "eşik kaynağı AYNEN taşınıyor")
esit(_o["onceki_deger"], "%23,70", "önceki değer ayrı alan")
_k = M.takvim_ogesi(_kutu(
    beklenti=_Beklenti(esik_kaynak="beklenti", esik_deger="%24,10")))
esit(_k["esik_kaynak"], "beklenti", "gerçek konsensus işaretli")
esit(_k["esik_deger"], "%24,10", "eşik değeri")

# --- SURPRIZ YALNIZCA GERCEK KONSENSUS VARKEN ---
# Esik onceki degerse "beklentinin ustunde geldi" demek yanlis olur:
# ortada bir beklenti YOK, yalnizca bir onceki rakam var.
_s = {"fark": 0.4, "yon": "ustunde", "metin": "0,4"}
_g = {"deger": 24.5, "donem": "2026-10", "birim": "%"}
_y = M.takvim_ogesi(_kutu(gerceklesen=_g, surpriz=_s))
esit("surpriz" in _y, False,
     "eşik ÖNCEKİ değerse sürpriz ÜRETİLMİYOR")
esit(_y["aciklandi"], True, "açıklandı bayrağı yine doğru")
esit(_y["gerceklesen"]["deger"], 24.5, "gerçekleşen değer taşınıyor")
_y2 = M.takvim_ogesi(_kutu(
    beklenti=_Beklenti(esik_kaynak="beklenti", esik_deger="%24,10"),
    gerceklesen=_g, surpriz=_s))
esit(_y2["surpriz"]["fark"], 0.4, "gerçek konsensus varsa sürpriz ÜRETİLİYOR")

# --- ACIKLANMAMIS VERI ---
# `gerceklesen` yoksa bu bir EKSIKLIK degil, takvimin normal durumu.
esit(_o["aciklandi"], False, "henüz açıklanmadı")
esit("gerceklesen" in _o, False, "açıklanmayan veride alan YOK")

# --- KOSULLU DALLAR ---
esit(len(_o["dallar"]), 2, "iki dal da taşınıyor")
esit(_o["dallar"][0]["yon"], "ustunde", "dal yönü")
esit(bool(_o["dallar"][0]["mekanizma"]), True, "mekanizma metni var")
# MEKANIZMA ILE OLCUM AYRI ALAN: biri akil yurutme, oteki gozlem.
# Birlestirilirse olcum bir tahmin gibi okunur.
esit(bool(_o["dallar"][0]["olcum"]), True, "ölçüm ayrı alanda")
# OLCUM KUTUNUN. Olculdu (2026-12-17): ayni cumle iki dalda birebir
# tekrarlaniyordu; tepkiler yone gore degil olay turune gore.
_ok = M.takvim_ogesi(_kutu(beklenti=_Beklenti(olcum="Geçmiş… BTC ortalama")))
esit(_ok["olcum"], "Geçmiş… BTC ortalama", "kutu düzeyi ölçüm beslemede")
esit(M.takvim_ogesi(_kutu(beklenti=None))["dallar"], [],
     "beklenti yoksa dal listesi BOŞ (çökmüyor)")

# --- EKSIK KAYIT ELENIYOR ---
esit(M.takvim_ogesi(_kutu(ad="")), None, "adı olmayan kalem elenıyor")
esit(M.takvim_ogesi(_kutu(an="")), None, "anı olmayan kalem eleniyor")

# --- SIRALAMA: EN YAKIN ONCE ---
_sira = M.takvim([
    _kutu(ad="geç", an="2026-10-25T08:00:00+00:00"),
    _kutu(ad="erken", an="2026-10-19T08:00:00+00:00"),
    _kutu(ad="orta", an="2026-10-21T08:00:00+00:00"),
], "")
esit([o["ad"] for o in _sira["ogeler"]], ["erken", "orta", "geç"],
     "en yakın açıklama ÜSTTE")
# Bos liste cokmemeli.
esit(M.takvim(None, "")["ogeler"], [], "takvim yoksa boş liste")

print("")
print("8c. VARLIK BESLEMESI")

_V = {"kod": "FED_FAIZ", "yol": "/varlik/fed-faiz/", "ad": "Fed politika faizi",
      "tur": "gosterge", "sayi": 42}
_KUNYE = {"kod": "FED_FAIZ", "ad": "Fed politika faizi",
          "ad_en": "Fed Funds Rate", "tur": "gosterge",
          "aciklama": "ABD gecelik politika faizi.", "seri_kodu": "DFF",
          "onem": 100}
_VERI = {"deger": "%3,88", "birim": "", "degisim": "değişmedi",
         "yon": "yatay", "tarih": "2026-10-15", "gozlem": 60,
         "seri": [{"tarih": f"2026-09-{g:02d}", "deger": 3.8 + g / 100}
                  for g in range(1, 29)]}
_BAGLAR = [{"kaynak": "FED_FAIZ", "hedef": "DXY", "tur": "etkiler",
            "aciklama": "Faiz farkı sermaye akımını belirler.",
            "dayanak": "yapisal", "guc": 3,
            "kaynak_ad": "Fed politika faizi", "hedef_ad": "Dolar endeksi",
            "yon": "cift"}]
_HABERLER = [{"baslik": "Fed kararı", "yol": "/haber/fed-karari/",
              "tarih": "2026-10-17", "kurum": "Dünya"}]

_o = M.varlik_ogesi(_V, _KUNYE, _VERI, _BAGLAR, _HABERLER, lisanssiz=())
esit(_o["kod"], "FED_FAIZ", "kod taşınıyor")
esit(_o["veri_var"], True, "veri var işareti")
esit(_o["veri"]["deger"], "%3,88", "değer taşınıyor")
esit(_o["veri"]["tarih"], "2026-10-15", "VERİ TARİHİ taşınıyor")
esit(len(_o["veri"]["seri"]), 28, "gözlem serisi taşınıyor")
esit(_o["veri"]["gozlem_sayisi"], 60, "toplam gözlem sayısı ayrı")

# --- LISANS: DEGER GITMIYOR, SAYFA KALIYOR ---
#
# Olculdu (yayinda): /varlik/nasdaq/, /varlik/sp500/ ve /varlik/vix/
# sayfalari "26.180 endeks +%0,4" yaziyordu -- yani seriyi yeniden
# yayimliyorduk. Lisans bizde degil.
#
# Kisitlama VERIYE, isim anmaya degil: yapisal iliskiler BIZIM.
_lis = M.varlik_ogesi(_V, _KUNYE, _VERI, _BAGLAR, _HABERLER,
                      lisanssiz={"DFF"})
esit(_lis["veri_var"], False, "LİSANSSIZ seride veri_var FALSE")
esit("veri" in _lis, False, "LİSANSSIZ serinin DEĞERİ hiç yazılmıyor")
esit(_lis["seri_kodu"], "DFF",
     "seri KODU yine yazılı (tanım, veri değil)")
esit(len(_lis["baglar"]), 1, "yapısal bağlar KALIYOR -- onlar bizim")
esit(len(_lis["haberler"]), 1, "haber arşivi de kalıyor")
esit(_lis["aciklama"], "ABD gecelik politika faizi.", "tanım kalıyor")

# --- BAGLARDA DAYANAK AYRIMI ---
# "yapisal" (tanim geregi dogru) ile "veri" (gozlemden cikarilmis,
# degisebilir) ayni sey degil; okur ayrimi gormeli.
esit(_o["baglar"][0]["dayanak"], "yapisal", "bağın dayanağı taşınıyor")
esit(_o["baglar"][0]["guc"], 3, "bağ gücü taşınıyor")

# --- EKSIK KAYIT ELENIYOR ---
esit(M.varlik_ogesi({"kod": "", "yol": "/x/"}, None, None, None, None),
     None, "kodu olmayan varlık eleniyor")
esit(M.varlik_ogesi({"kod": "X", "yol": ""}, None, None, None, None),
     None, "yolu olmayan varlık eleniyor")
# Kunyesiz varlik COKMEMELI: depoda kunyesi olmayan kod olabilir.
_bos = M.varlik_ogesi({"kod": "X", "yol": "/varlik/x/", "ad": "X",
                       "tur": "gosterge", "sayi": 0},
                      None, None, None, None)
esit(_bos is not None, True, "künyesiz varlık çökmüyor")
esit(_bos["veri_var"], False, "künyesiz varlıkta veri yok")
esit(_bos["baglar"], [], "bağ yoksa boş liste")

# --- SAYFASI OLMAYAN HABER GIRMIYOR ---
_h = M.varlik_ogesi(_V, _KUNYE, None, None,
                    [{"baslik": "yolsuz", "yol": "", "tarih": "2026-01-01"},
                     {"baslik": "yollu", "yol": "/haber/a/",
                      "tarih": "2026-01-02"}])
esit([x["baslik"] for x in _h["haberler"]], ["yollu"],
     "yolu olmayan haber beslemeye girmiyor")

# --- DIZIN: DETAYIN TAMAMINI TASIMIYOR ---
# 75 varligin butun baglarini ve haberlerini ilk acilista indirmek
# olurdu.
_d = M.varlik_dosyalari([_o, _bos], "2026-10-19T00:00:00Z")
esit("/v1/varlik.json" in _d, True, "dizin dosyası")
esit("/v1/varlik/fed_faiz.json" in _d, True, "detay dosyası (küçük harf)")
_dz = _d["/v1/varlik.json"]
esit(_dz["toplam"], 2, "dizin toplamı")
esit("baglar" in _dz["ogeler"][0], False, "DİZİNDE bağlar YOK")
esit("haberler" in _dz["ogeler"][0], False, "DİZİNDE haberler YOK")
esit(_dz["ogeler"][0]["kod"], "FED_FAIZ",
     "dizin haber sayısına göre sıralı (42 > 0)")
esit(_dz["ogeler"][0]["dosya"], "/v1/varlik/fed_faiz.json",
     "dizin detay dosyasını gösteriyor")
# LISANSSIZ VARLIK DIZINDE DE DEGERSIZ.
_dl = M.varlik_dosyalari([_lis], "")["/v1/varlik.json"]
esit(_dl["ogeler"][0]["deger"], "", "lisanssız varlık DİZİNDE de değersiz")
esit(_dl["ogeler"][0]["veri_var"], False, "dizinde de işaretli")
esit(M.varlik_dosyalari(None, "")["/v1/varlik.json"]["toplam"], 0,
     "varlık yoksa boş dizin (çökmüyor)")

# --- BIRIM DIZINDE DE OLMALI -- SAYI TEK BASINA ANLAMSIZ ---
#
# Olculdu (2026-10-21): dizinde "Tarım Dışı İstihdam 29,00" goruluyordu
# ve birim ("bin kişi") yalnizca DETAY dosyasindaydi. Sitenin kendi
# varlik sayfasi onu basiyor ("126,55 USD/varil", "4.053 mn $") -- yani
# ayni sayi iki yuzeyde iki anlam tasiyordu.
#
# Bos birim DOGRU bir deger: oran serilerinde deger zaten "%3,88"
# biciminde geliyor. Sinanan sey alanin VARLIGI ve birim doluyken
# TASINMASI.
_bo = M.varlik_ogesi(
    {"kod": "NFP", "yol": "/varlik/nfp/", "ad": "Tarım Dışı İstihdam",
     "tur": "gosterge", "sayi": 3},
    _KUNYE,
    {"deger": "29,00", "birim": "bin kişi", "degisim": "+1,00",
     "yon": "artis", "tarih": "2026-09-01", "gozlem": 27,
     "seri": [{"tarih": "2026-09-01", "deger": 29.0}]},
    None, None, lisanssiz=())
_bd = M.varlik_dosyalari([_bo], "")["/v1/varlik.json"]["ogeler"][0]
# `.get` KULLANILIYOR: alan tamamen silinirse `_bd["birim"]` ciplak
# bir KeyError firlatir ve neyin eksik oldugu yigin izinde kalir.
# `.get` ile dusus OKUNUR oluyor -- beklenen "bin kişi", gelen None.
esit(_bd.get("birim"), "bin kişi", "DİZİNDE birim taşınıyor")
esit(_bd["deger"], "29,00", "değer birimden ayrı duruyor")
# Oran serisinde birim BOS ama alan DURUYOR: istemci "alan yok" ile
# "birim yok" arasinda ayrim yapmak zorunda kalmasin.
esit(_dz["ogeler"][0].get("birim"), "", "oran serisinde birim boş ama ALAN var")

print("")
print("8d. ARAMA DIZINI")

_KATLAMA = {"ı": "i", "İ": "i", "ş": "s", "ğ": "g", "ü": "u",
            "ö": "o", "ç": "c", "â": "a", "î": "i", "û": "u"}
_ad = M.arama_dizini(
    [{"baslik": "Fed kararı", "slug": "fed-karari", "tarih": "2026-10-18",
      "konu": "Para politikası"}],
    [{"baslik": "THY bilançosu", "slug": "thyao-2026-2", "tarih": "2026-10-17",
      "kategori": "Bilanço", "kod": "THYAO"}],
    [{"ad": "Brent petrol", "kod": "BRENT", "tur": "emtia"}],
    _KATLAMA, "2026-10-19T00:00:00Z")
esit(_ad["toplam"], 3, "üç tür de dizine giriyor")
esit([k["t"] for k in _ad["kayitlar"]], ["haber", "analiz", "varlik"],
     "tür alanı doğru")
esit(_ad["kayitlar"][1]["c"], "THYAO",
     "şirket KODU aranabilir (okur 'THYAO' yazar)")
esit(_ad["kayitlar"][0]["d"], "2026-10-18", "ISO tarih taşınıyor")

# --- KATLAMA TABLOSU TASINIYOR ---
# Turkce diakritik katlamasi sitede IKI yerde duruyor ve bir sinama
# ikisinin ayni oldugunu dogruluyor. Uygulamaya UCUNCU bir kopya
# yazmak o riski bir kat daha buyutmek olurdu -- ve ayrisma hicbir
# hata uretmez, yalnizca "hurmuz" yazan okur "Hürmüz"u bulamaz.
esit(_ad["katlama"], _KATLAMA, "katlama tablosu AYNEN taşınıyor")
esit(M.arama_dizini([], [], [], None, "")["katlama"], {},
     "tablo verilmezse boş (uygulama yedeğine düşer)")

# --- DIZIN OZET TASIMIYOR ---
# Ozet YOK: okur sonuca dokununca detay dosyasi zaten geliyor.
# Ozeti tasimak dizini iki katina cikarirdi.
esit("o" in _ad["kayitlar"][0], False, "özet dizine GİRMİYOR")
esit("ozet" in _ad["kayitlar"][0], False, "uzun ad da yok")

# --- ARANAMAZ KAYIT GIRMIYOR ---
_bos = M.arama_dizini(
    [{"baslik": "", "slug": "x", "tarih": "2026-01-01"},
     {"baslik": "var", "slug": "", "tarih": "2026-01-01"},
     {"baslik": "iyi", "slug": "iyi", "tarih": "2026-01-01"}],
    [], [], _KATLAMA, "")
esit(_bos["toplam"], 1, "başlıksız ve slug'sız kayıt ELENİYOR")
esit(_bos["kayitlar"][0]["b"], "iyi", "geçen kayıt doğru")

print("")
print("9. SAYFALAMA")
_kayit = [{"slug": f"k{i}", "tarih": "2026-10-18"} for i in range(50)]
_s = M.sayfala(_kayit, 24)
esit([len(g) for g in _s], [24, 24, 2], "50 kayıt 24'lük sayfalara")
esit(M.sayfala([], 24), [[]],
     "BOŞ liste bile BİR sayfa üretiyor (404 ile 'içerik yok' ayrı şey)")
esit([len(g) for g in M.sayfala(_kayit[:48], 24)], [24, 24],
     "tam katta fazladan boş sayfa YOK")
_d = M._liste_dosyalari("/v1/haber", _kayit, 24)
esit(sorted(_d), ["/v1/haber/sayfa-1.json", "/v1/haber/sayfa-2.json",
                  "/v1/haber/sayfa-3.json"], "sayfa dosyaları")
esit(_d["/v1/haber/sayfa-1.json"]["sonraki"], "/v1/haber/sayfa-2.json",
     "ileri bağlantı")
esit(_d["/v1/haber/sayfa-3.json"]["sonraki"], None, "son sayfada ileri yok")
esit(_d["/v1/haber/sayfa-2.json"]["toplam_kayit"], 50, "toplam kayıt sayısı")

print("")
print("10. SIRALAMA: EN YENI USTTE, TARIHSIZ SONA")
# Tarihi bos olani basa koymak, olculmemis bir tazeligi olculmus gibi
# sunmak olurdu.
_sirali = M._tarihe_gore([
    {"slug": "eski", "tarih": "2026-01-01"},
    {"slug": "mechul", "tarih": ""},
    {"slug": "yeni", "tarih": "2026-10-18"},
    {"slug": "orta", "tarih": "2026-06-15"},
])
esit([k["slug"] for k in _sirali], ["yeni", "orta", "eski", "mechul"],
     "yeniden eskiye, tarihsiz SONA")

# GUN ICINDE ZAMAN SIRASI (olculdu 2026-12-18: ilk sayfa ters
# alfabetikti). Slug sirasi ZAMANIN TERSI secildi: esitligi slug bozsaydi
# "a-yeni" sona duserdi.
_gun = M.uret(analizler=[], haberler=[
    _haber(yol="/haber/z-eski/", adres="https://e.org/1",
           an="2026-10-18T08:00:00+00:00"),
    _haber(yol="/haber/a-yeni/", adres="https://e.org/2",
           an="2026-10-18T21:00:00+00:00"),
    _haber(yol="/haber/m-orta/", adres="https://e.org/3",
           an="2026-10-18T12:00:00+00:00"),
    _haber(yol="/haber/dun/", adres="https://e.org/4", tarih="2026-10-17",
           an="2026-10-17T23:59:00+00:00"),
], gostergeler={}, lisanssiz=(), uretildi="2026-10-18T22:00:00Z")
esit([k["slug"] for k in _gun["/v1/haber/sayfa-1.json"]["ogeler"]],
     ["a-yeni", "m-orta", "z-eski", "dun"],
     "gun icinde EN YENI USTTE (ilk_gorulme), alfabe degil")
esit("an" in _gun["/v1/haber/sayfa-1.json"]["ogeler"][0], False,
     "siralama anahtari beslemeye SIZMIYOR (sozlesme ayni)")

print("")
print("11. uret() BUTUN DOSYALARI KURUYOR, DISKE DOKUNMUYOR")
_cikti = M.uret(
    analizler=[_Analiz(slug="a1"), _Analiz(slug="a2", tarih="2026-10-18")],
    haberler=[_haber(yol="/haber/h1/"), _haber(yol="/haber/h2/")],
    gostergeler=_g, lisanssiz=_yasak, uretildi="2026-10-18T15:00:00Z")
for _zorunlu in ("/v1/surum.json", "/v1/piyasa.json", "/v1/one-cikan.json",
                 "/v1/haber/sayfa-1.json", "/v1/analiz/sayfa-1.json",
                 "/v1/haber/h1.json", "/v1/analiz/a1.json"):
    esit(_zorunlu in _cikti, True, f"{_zorunlu} üretildi")
esit(_cikti["/v1/surum.json"]["surum"], M.SURUM, "sürüm bildiriliyor")
esit(_cikti["/v1/surum.json"]["beslemeler"]["haber"]["kayit"], 2,
     "haber sayısı sürüm dosyasında")
# TEL AKISI KOPYALANMIYOR -- adresi bildiriliyor.
_tel = _cikti["/v1/surum.json"]["beslemeler"]["tel"]
esit(_tel["statik"], False, "canlı tel akışı statik DEĞİL")
esit(_tel["uc"], "/api/tel", "tel ucu bildiriliyor (kopyalanmıyor)")
# Tum cikti JSON'a cevrilebilmeli: cevrilemeyen bir nesne insayi
# patlatirdi.
esit(isinstance(json.dumps(_cikti, ensure_ascii=False), str), True,
     "tüm çıktı JSON'a çevrilebiliyor")

print("")
print("12. ONE CIKAN SECIMI BESLEMEDE YENIDEN YAPILMIYOR")
# Iki yerin ayri secim yapmasi, uygulamanin siteden FARKLI bir "günün
# önemli gelişmesi" gostermesi demek olurdu.
_oc = M.uret(analizler=[], haberler=[_haber(yol="/haber/h1/"),
                                     _haber(yol="/haber/h2/")],
             gostergeler=None, lisanssiz=_yasak,
             one_cikan=[_haber(yol="/haber/secilen/")])
esit([h["slug"] for h in _oc["/v1/one-cikan.json"]["haberler"]], ["secilen"],
     "sitenin seçimi taşınıyor")
esit(_oc["/v1/one-cikan.json"]["kaynak"], "site", "kaynak işaretli")
_oc2 = M.uret(analizler=[], haberler=[_haber(yol="/haber/h1/")],
              gostergeler=None, lisanssiz=_yasak)
esit(_oc2["/v1/one-cikan.json"]["kaynak"], "en-yeni",
     "seçim verilmezse en yeniler ve bu İŞARETLİ")

print("")
print("13. GERCEK VERI: gundem.json uzerinde butun kurallar")
#
# `yol` ALANI BURADA EKLENIYOR -- gundem.json onu TASIMIYOR.
# `insa.py` her haber icin `h["yol"] = haber_yolu(h)` atiyor, yani yol
# INSA ANINDA kuruluyor. Bu bolum atif ve tarih kurallarini GERCEK
# alan degerleri uzerinde sinamak icin var; yolu kendisi veriyor.
#
# ILK YAZIMDA BU BOLUM ATILDI: `yol` olmadigi icin 120 haberden 0
# kayit uretildi, `if _kayitlar:` yanlis dondu ve bolumun TAMAMI
# sessizce atlandi -- sinama YESIL yaziyordu. Bu depoda ayni sinif
# daha once yasandi (`test_araci_kurum.py` kapinin arkasinda kalmisti).
# Bu yuzden artik SIFIR KAYIT BIR BASARISIZLIKTIR.
_gundem = _KOK / "icerik" / "gundem.json"
if _gundem.is_file():
    _d = json.loads(_gundem.read_text(encoding="utf-8"))
    _hs = _d.get("haberler") or []
    for _i, _h in enumerate(_hs):
        _h.setdefault("yol", f"/haber/gercek-{_i}/")
    _kayitlar = [k for k in (M.haber_ozeti(h) for h in _hs) if k]
    print(f"  {len(_hs)} haber okundu, {len(_kayitlar)} kayit uretildi")
    if _hs and not _kayitlar:
        print("  DUSTU  gercek veriden HIC kayit uretilmedi -- bu bolum")
        print("         atil kalirdi; girdi var, cikti yok.")
        raise SystemExit(1)
    if _kayitlar:
        _bos_tarih = [k["slug"] for k in _kayitlar if not k["tarih"]]
        esit(_bos_tarih, [], "GERÇEK veride ISO olmayan tarih yok")
        _atifsiz = [k["slug"] for k in _kayitlar
                    if k["foto"] and not k["foto_atif"]]
        esit(_atifsiz, [], "GERÇEK veride atıfsız fotoğraf yok")
        _ticari_atifsiz = [k["slug"] for k in _kayitlar
                           if k["ticari"] and not (k["kurum"]
                                                   and k["kaynak_adres"])]
        esit(_ticari_atifsiz, [], "GERÇEK veride atıfsız ticari kayıt yok")
        # ELENEN KAYIT SAYISI OLCULUYOR: kurallar sessizce icerigin
        # yarisini yemiyor olmali.
        _oran = len(_kayitlar) / len(_hs)
        if _oran < 0.9:
            print(f"  DUSTU  kurallar iceriğin %{100 - _oran * 100:.0f}'ini "
                  f"eliyor -- fazla")
            raise SystemExit(1)
        _gecti += 1
        print(f"  gecti  eleme orani makul (%{100 - _oran * 100:.1f})")
else:
    print("  ATLANDI  gundem.json yok")

# ----------------------------------------------------------------------
# BOLUM BASLIKLARI -- uretici ile besleme AYNI ANAHTARI kullanmali
# ----------------------------------------------------------------------
# Olculdu (2026-11-01): `analiz_tam` basligi `baslik` anahtarindan
# okuyordu, uretici (`insa.md_html_bolumlerle`) ise `ad` yaziyor.
# Eksik anahtar bos dizgeye dondugu icin HATA VERMEDI: 241 analiz
# kaydinin 241'inde, 1438 bolumun 1438'inde baslik BOS gitti.
# Sitenin HTML sablonlari `ad`i okudugu icin webde dogru gorunuyordu
# -- yalnizca mobil besleme sessizce bostu.
print("")
print("Bolum basliklari")

_a = _Analiz(bolumler=({"capa": "ozet", "ad": "Özet"},
                       {"capa": "son-dort-donem", "ad": "Son dört dönem"}))
_t = M.analiz_tam(_a)
esit([b["baslik"] for b in _t["bolumler"]], ["Özet", "Son dört dönem"],
     "uretici anahtari (`ad`) besleme basligina geciyor")
esit([b["capa"] for b in _t["bolumler"]], ["ozet", "son-dort-donem"],
     "capa da geciyor")

# `baslik` adiyla gelen cagiran da calismali.
_t2 = M.analiz_tam(_Analiz(bolumler=({"capa": "x", "baslik": "Eski ad"},)))
esit(_t2["bolumler"][0]["baslik"], "Eski ad",
     "`baslik` anahtari YEDEK olarak kabul ediliyor")

# Duz dizge listesi de bos baslik uretmemeli.
_t3 = M.analiz_tam(_Analiz(bolumler=("Duz dizge",)))
esit(_t3["bolumler"][0]["baslik"], "Duz dizge",
     "duz dizge bolum de baslik tasiyor")

# URETICI ILE GERCEK BAGLANTI: `insa.md_html_bolumlerle`in dondurdugu
# kayit, besleme tarafindan BOS OKUNMAMALI. Anahtar adi degisirse bu
# sinama kalir.
try:
    import insa as _I                               # noqa: E402
    _md = chr(10).join(["## Özet", "", "metin", "",
                        "## Son dört dönem", "", "metin", ""])
    _h, _b = _I.md_html_bolumlerle(_md)
    esit([x["baslik"] for x in M.analiz_tam(_Analiz(bolumler=tuple(_b)))["bolumler"]],
         ["Özet", "Son dört dönem"],
         "URETICININ kendi ciktisi beslemede bos DEGIL")
except ImportError as _e:
    print(f"  ATLANDI  insa okunamadi: {_e}")

# URETILEN CIKTIDA SAY -- olcut yayimlanan dosya.
_K = pathlib.Path(__file__).resolve().parent / "cikti" / "v1" / "analiz"
if _K.is_dir():
    _bos = _tum = _bolum = 0
    for _p in _K.glob("*.json"):
        if _p.name.startswith("sayfa-"):
            continue
        _d = json.loads(_p.read_text(encoding="utf-8"))
        _bl = _d.get("bolumler") or []
        if not _bl:
            continue
        _tum += 1
        _bolum += len(_bl)
        _bos += sum(1 for _x in _bl
                    if not (_x.get("baslik") or "").strip())
    print(f"  bilgi  {_tum} analiz kaydi, {_bolum} bolum, "
          f"{_bos} bos baslik")
    # Yeniden kurulum gerektigi icin KARARA baglanmiyor: eski cikti
    # hala bos olabilir. Mekanizma yukarida olculdu.
else:
    print("  ATLANDI  cikti/v1/analiz yok")

# ----------------------------------------------------------------------
# SOZLESME SINAMASI GERCEKTEN ELIYOR MU
# ----------------------------------------------------------------------
# `mobil/sozlesme-sinamasi.mjs` yayina giden besleme ile uygulamayi
# baglayan tek kapi. GECEN bir sinama, sinananin dogru oldugunu
# GOSTERMEZ: kurallari tek tek sokup denemeden, kapinin gercekten
# eledigini bilmiyoruz. Olculdu -- kurallari zayiflatan uc mutasyon
# sessizce yesil dondu, cunku sinamayi SINAYAN bir sey yoktu.
#
# Dogru olcut sinamanin metnini degil VERIYI bozmak: besleme kopyasi
# alinip tek alan bozuluyor ve sinamanin KIRMIZI donmesi bekleniyor.
# Sinama bunun icin zaten `--kok` aliyor.
import shutil      # noqa: E402
import subprocess  # noqa: E402
import tempfile    # noqa: E402

_KOKDIZIN = pathlib.Path(__file__).resolve().parent
_BESLEME = _KOKDIZIN / 'cikti' / 'v1'
_SOZLESME = _KOKDIZIN.parent / 'mobil' / 'sozlesme-sinamasi.mjs'


def _sozlesme_kos(kok) -> int:
    s = subprocess.run(['node', str(_SOZLESME), '--kok', str(kok)],
                       capture_output=True, text=True, timeout=600)
    return s.returncode


if _BESLEME.is_dir() and _SOZLESME.is_file() and shutil.which('node'):
    print('')
    print('Sozlesme sinamasi gercekten eliyor mu')
    with tempfile.TemporaryDirectory() as _gec:
        _kopya = pathlib.Path(_gec) / 'v1'
        shutil.copytree(_BESLEME, _kopya)
        esit(_sozlesme_kos(_kopya), 0, 'bozulmamis besleme GECIYOR')

        # 1. Bolum basligini bosalt -- bugunku kusurun ta kendisi.
        _ad = None
        for _p in sorted((_kopya / 'analiz').glob('*.json')):
            if _p.name.startswith('sayfa-'):
                continue
            _d = json.loads(_p.read_text(encoding='utf-8'))
            if _d.get('bolumler'):
                for _b in _d['bolumler']:
                    _b['baslik'] = ''
                _p.write_text(json.dumps(_d, ensure_ascii=False),
                              encoding='utf-8')
                _ad = _p
                break
        if _ad is None:
            print('  ATLANDI  bolumlu kayit yok')
        else:
            dogru_mu = _sozlesme_kos(_kopya) != 0
            esit(dogru_mu, True,
                 'BOS bolum basligi sozlesmeyi KIRMIZI donduruyor')
            # 2. Bolum listesini tumden sil: govdede <h2> var ama
            #    bolum yok -- ikinci kural.
            _d = json.loads(_ad.read_text(encoding='utf-8'))
            _d['bolumler'] = []
            _ad.write_text(json.dumps(_d, ensure_ascii=False),
                           encoding='utf-8')
            esit(_sozlesme_kos(_kopya) != 0, True,
                 'govdede <h2> varken bolumsuz kayit da KIRMIZI')

    # ATILLIK KONTROLLERI de olculmeli.
    #
    # Bu iki kural saglam veride HIC otmez, yani onlari sokmak
    # yukaridaki senaryolarda fark yaratmiyordu -- iki mutasyon tam
    # buradan kacti. Kanit icin otecekleri durumu KURMAK gerekiyor.
    with tempfile.TemporaryDirectory() as _gec2:
        _k2 = pathlib.Path(_gec2) / 'v1'
        shutil.copytree(_BESLEME, _k2)
        # (a) Hicbir kayitta bolum YOK ve govdede <h2> de yok:
        #     geriye yalnizca atillik kurali kaliyor.
        for _p in (_k2 / 'analiz').glob('*.json'):
            if _p.name.startswith('sayfa-'):
                continue
            _d = json.loads(_p.read_text(encoding='utf-8'))
            _d['bolumler'] = []
            _g = _d.get('govde_html') or ''
            _d['govde_html'] = _g.replace('<h2', '<div').replace(
                '</h2>', '</div>')
            _p.write_text(json.dumps(_d, ensure_ascii=False),
                          encoding='utf-8')
        esit(_sozlesme_kos(_k2) != 0, True,
             'HICBIR kayitta bolum yoksa atillik kurali KIRMIZI')

    with tempfile.TemporaryDirectory() as _gec3:
        _k3 = pathlib.Path(_gec3) / 'v1'
        shutil.copytree(_BESLEME, _k3)
        # (b) Liste sayfasinda duran bir kaydin DETAYI eksik:
        #     kapsam kurali otmeli. Ilk oge birakiliyor, cunku
        #     sozlesme onu ayrica alan alan dogruluyor.
        _liste = json.loads(
            (_k3 / 'analiz' / 'sayfa-1.json').read_text(encoding='utf-8'))
        _silinen = 0
        for _o in _liste['ogeler'][1:]:
            _dp = _k3 / 'analiz' / (str(_o.get('slug')) + '.json')
            if _dp.is_file():
                _dp.unlink()
                _silinen += 1
            if _silinen >= 2:
                break
        # Yalnizca EKSIK DETAY kurali otsun: silinen kayit kadar
        # LISTELENMEMIS dosya ekleniyor, boylece 'buldugum her
        # dosyaya baktim mi' kurali sessiz kaliyor. Iki kural ayri
        # seyi olcuyor; ayri senaryolarla kanitlanmalari gerekiyor.
        for _i in range(_silinen):
            (_k3 / 'analiz' / f'listelenmemis-{_i}.json').write_text(
                json.dumps({'tur': 'analiz', 'slug': f'listelenmemis-{_i}',
                            'govde_html': '<p>x</p>',
                            'bolumler': [{'baslik': 'X', 'capa': 'x'}]},
                           ensure_ascii=False), encoding='utf-8')
        if _silinen:
            esit(_sozlesme_kos(_k3) != 0, True,
                 f'{_silinen} detay eksikken kapsam kurali KIRMIZI')
        else:
            print('  ATLANDI  silinecek detay bulunamadi')

    with tempfile.TemporaryDirectory() as _gec4:
        _k4 = pathlib.Path(_gec4) / 'v1'
        shutil.copytree(_BESLEME, _k4)
        # TARAMA KAPSAMI kuralinin kendi senaryosu: LISTELENMEMIS bir
        # detay dosyasi 'null' iceriyor. Tarayici onu atliyor ama
        # dosya diskte duruyor -- 'buldugum her dosyaya baktim mi'
        # kurali disinda hicbir sey bunu gormuyor. Bos/kirpilmis bir
        # detay dosyasi gercek bir kusur sinifi.
        (_k4 / 'analiz' / 'bos-detay.json').write_text(
            'null', encoding='utf-8')
        esit(_sozlesme_kos(_k4) != 0, True,
             'okunamayan detay dosyasi tarama kapsami kuralini KIRMIZI yapiyor')
else:
    print('  ATLANDI  besleme ya da node yok')

if _BESLEME.is_dir() and _SOZLESME.is_file() and shutil.which('node'):
    print('')
    print('Amblem kurali gercekten eliyor mu')
    # SINAMAYI SINAYAN SINAMA. Sozlesmedeki amblem kurallarini
    # silen bir mutasyon, saglam veride HICBIR senaryoda otmezdi --
    # bu depoda tam o yoldan iki mutasyon kacti. Kanit icin
    # otecekleri durumu KURMAK gerekiyor.
    with tempfile.TemporaryDirectory() as _gec3:
        _k3 = pathlib.Path(_gec3) / 'v1'
        shutil.copytree(_BESLEME, _k3)
        esit(_sozlesme_kos(_k3), 0, 'bozulmamis besleme GECIYOR (amblem)')

        def _sayfalari_degistir(islev):
            for _p in sorted((_k3 / 'analiz').glob('sayfa-*.json')):
                _d = json.loads(_p.read_text(encoding='utf-8'))
                for _o in _d.get('ogeler') or []:
                    islev(_o)
                _p.write_text(json.dumps(_d, ensure_ascii=False),
                              encoding='utf-8')

        # 1. RENGI BOSALT: uygulamada kart sessizce gorselsiz kalir.
        _sayfalari_degistir(lambda o: o.update({'amblem_renk': ''})
                            if o.get('amblem') else None)
        esit(_sozlesme_kos(_k3) != 0, True,
             'BOS amblem_renk sozlesmeyi KIRMIZI donduruyor')

        # 2. GECERSIZ RENK: "#fff" ya da "mavi" -- alan dolu ama
        #    kullanilamaz. "Alan var" ile "alan GECERLI" ayri seyler.
        _sayfalari_degistir(lambda o: o.update({'amblem_renk': 'mavi'})
                            if o.get('amblem') else None)
        esit(_sozlesme_kos(_k3) != 0, True,
             'GECERSIZ amblem_renk de KIRMIZI')

        # 3. ETIKETI BOSALT: icinde yazi olmayan renkli kutu.
        _sayfalari_degistir(lambda o: o.update(
            {'amblem_renk': '#45602c', 'amblem_kod': ''})
            if o.get('amblem') else None)
        esit(_sozlesme_kos(_k3) != 0, True,
             'BOS amblem_kod da KIRMIZI')

    # ATILLIK KURALI: hic amblemli kayit yoksa ustteki uc kontrol
    # bos gecer ve onlari sokmak fark yaratmaz. Otecegi durumu
    # kuruyoruz: butun amblemleri SILIYORUZ.
    with tempfile.TemporaryDirectory() as _gec4:
        _k4 = pathlib.Path(_gec4) / 'v1'
        shutil.copytree(_BESLEME, _k4)
        for _p in sorted((_k4 / 'analiz').glob('sayfa-*.json')):
            _d = json.loads(_p.read_text(encoding='utf-8'))
            for _o in _d.get('ogeler') or []:
                _o['amblem'] = ''
            _p.write_text(json.dumps(_d, ensure_ascii=False),
                          encoding='utf-8')
        esit(_sozlesme_kos(_k4) != 0, True,
             'HICBIR kayitta amblem yoksa atillik kurali KIRMIZI')
else:
    print('  ATLANDI  besleme ya da node yok (amblem)')

print("")
print("AMBLEM VERISI -- OLCUT URETICIDEN, KOPYA DEGIL")
# OLCULDU (2026-11-19): beslemedeki 373 analizin 373'unde `foto` BOS,
# 360'inda amblem var -- ve uygulama `amblem` alanini HIC okumuyordu.
# Yani her analiz karti gorselsizdi.
#
# SVG YOLUNU UYGULAMAYA VERMEK COZUM DEGILDI: React Native'in
# `Image`i SVG basmiyor ve projede SVG cizen paket yok, yani web
# ciktisinda dogru gorunup yerlide SESSIZCE bos kalirdi.
# Bunun yerine amblemin VERISI tasiniyor.
#
# OLCUT URETICIDEN OKUNUYOR: renk ve etiket `site/amblem.py`nin
# kendi islevlerinden. TS tarafinda ya da burada ikinci bir kopya,
# sessizce ayrisirdi -- bu depoda tekrarlayan sinif.
import amblem as _amb  # noqa: E402

_ornek = {
    'slug': 'hatek-2026-3-ceyrek', 'yol': '/analiz/hatek-2026-3-ceyrek/',
    'baslik': 'HATEKS 2026 3. ceyrek', 'kod': 'HATEK',
    'sirket': 'HATEKS HATAY TEKSTIL ISLETMELERI A.S.',
    'sektor': 'İsteğe bağlı tüketim', 'amblem_yol': '/statik/amblem/a.svg',
    'tarih': '2026-11-19',
}
_k = M.analiz_ozeti(_ornek)
esit(_k['amblem_renk'], _amb.renk('İsteğe bağlı tüketim'),
     'amblem_renk `amblem.renk` ile BIREBIR')
esit(_k['amblem_kod'], _amb.kod_metni('HATEK', _ornek['sirket']),
     'amblem_kod `amblem.kod_metni` ile BIREBIR')
# ATILLIK: ikisi de bos dizge olsa ustteki iddialar BEDAVA gecerdi
# (iki bos dizge esittir). Deger gercekten dolu mu?
esit(bool(_k['amblem_renk'].startswith('#')), True,
     'renk gercekten bir #rrggbb degeri')
esit(len(_k['amblem_renk']), 7, 'renk tam uzunlukta')
esit(_k['amblem_kod'], 'HATEK', 'etiket gercekten dolu')
# SEKTORU BILINMEYEN SIRKET: renk UYDURULMUYOR, notr kaliyor.
# Yanlis renk, okura yanlis bir gruplama cikarimi yaptirir.
_k2 = M.analiz_ozeti({**_ornek, 'sektor': 'Olmayan Sektor'})
esit(_k2['amblem_renk'], _amb.NOTR, 'bilinmeyen sektorde NOTR renk')
# DETAY KAYDI DA TASIYOR: kart listeden, detay ekrani ayri dosyadan
# besleniyor; birinde olup otekinde olmamasi ekranlar arasi ayrisma
# demek.
_t = M.analiz_tam(_ornek)
esit(_t['amblem_renk'], _k['amblem_renk'], 'detay kaydinda da renk var')
esit(_t['amblem_kod'], _k['amblem_kod'], 'detay kaydinda da etiket var')

# SERIT DEGERININ BASAMAGI BUYUKLUKTEN. Olculdu (2026-12-16): serit ve
# uygulama EUR/USD'yi "1,07" basiyordu; -%0,20'lik gunluk hareket
# degerde hic gorunmuyordu. Sitenin teknik kutusu dogru kurali
# biliyordu -- iki kural ayni kalmali.
sys.path.insert(0, str(_KOK.parent / "haber_botu"))
import makro_uret_ucretsiz as _mu  # noqa: E402
import piyasa_kutusu as _pk        # noqa: E402
for _d in (0.17, 1.0712, 9.99, 10.0, 51.26, 999.9, 1000.0, 9876.5):
    esit(_mu.fiyat_basamak(_d), _pk._basamak(_d, ""),
         f"serit ve teknik kutu {_d} icin ayni basamak")
esit(_mu._tr(1.0712, _mu.fiyat_basamak(1.0712)), "1,0712",
     "EUR/USD dort haneyle")
esit(_mu._tr(51.2634, _mu.fiyat_basamak(51.2634)), "51,26",
     "USD/TRY iki haneyle")

# ------------------------------------------------------------------
# KART OZETI SITENIN SIRASIYLA
# ------------------------------------------------------------------
# Olculdu (2026-12-18): uygulama kartinda once KONUDAN turetilen
# `neden_onemli` basiliyordu (Yargitay karari "Istihdam verisi merkez
# bankalarinin ..." diye duruyordu); site ayni kartta kaynak ozetini
# gosteriyordu. SIRA SITENIN SABLONUNDAN okunuyor -- elle kopyalanan
# sira bir gun ayrisirdi.
print("\nKart ozeti sitenin sirasiyla")
_gsab = (_KOK / "sablonlar" / "gundem.html").read_text(encoding="utf-8")
_site_sira = sorted(("ai_yorum_kart", "ozet_kart", "neden_kart"),
                    key=lambda a: _gsab.index("{% if h." + a)
                    if ("{% if h." + a) in _gsab
                    else _gsab.index("{% elif h." + a))
_bes_sira = [a for a, _ in M.KART_OZETI_SIRASI
             if a in ("ai_yorum_kart", "ozet_kart", "neden_kart")]
esit(_bes_sira, _site_sira, "besleme sirasi gundem.html sirasiyla ayni")

_k = M.haber_ozeti(_haber(ai_yorum_kart="Yorum.", ozet_kart="Kaynak.",
                          neden_kart="Neden."))
esit((_k["ozet"], _k["ozet_etiket"]), ("Yorum.", "Netaris yorumu"),
     "yorum varsa o, etiketiyle")
_k = M.haber_ozeti(_haber(ozet_kart="Kaynak.", neden_kart="Neden."))
esit((_k["ozet"], _k["ozet_etiket"]), ("Kaynak.", ""),
     "yorum yoksa kaynak ozeti; etiket bos (kartta 'Kaynak:' var)")
_k = M.haber_ozeti(_haber(ozet="", neden_onemli="Neden."))
esit((_k["ozet"], _k["ozet_etiket"]), ("Neden.", "Bu neden kritik?"),
     "yalnizca konu cumlesi varsa o, sitenin etiketiyle")
_k = M.haber_ozeti(_haber())
esit(_k["ozet"], "Kaynağın kendi özeti.",
     "kaynak ozeti konu cumlesinin ONUNDE")

print("")
print(f"TUM TESTLER GECTI ({_gecti})")
