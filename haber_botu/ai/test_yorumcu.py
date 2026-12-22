"""Yorumcu dogrulama katmani testleri.

Model cagrisi YOK -- sinanan sey, modelden gelen metnin suzgeci
gecip gecmedigi. Kritik olan kisim burasi: model uydurursa yakalanmali.

    python haber_botu/ai/test_yorumcu.py
"""

from __future__ import annotations

import pathlib
import sys

_BURASI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(_BURASI))

import yorumcu  # noqa: E402

GIRDI = """Haber: TÜFE: %31,75
Konu: Enflasyon
Açılış: Temmuz 2026 verisine göre TÜFE yıllık %31,75; bir önceki aya
göre -35 baz puanla geriledi; çekirdek enflasyon (C) %29,91.
Bulgu: Enflasyon 6 aydır %30,9–%32,6 bandında
Gösterge: Politika faizi 40,00% (önceki 40,00%, değişim 0 bp)
Duyarlılık sırası: Perakende / Gıda > Bankacılık > Konut ve kira"""

gecti = kaldi = 0


def sina(ad: str, kosul: bool) -> None:
    global gecti, kaldi
    if kosul:
        gecti += 1
        print(f"  gecti  {ad}")
    else:
        kaldi += 1
        print(f"  KALDI  {ad}")


# --- sayi denetimi ---------------------------------------------------

sina("girdideki sayilar temiz gecer",
     yorumcu.sayi_denetimi(
         "TÜFE %31,75 seviyesinde; çekirdek %29,91.", GIRDI) == [])

#: Ret listesi artik SAYISAL degerden uretiliyor ("28.4"), ham dizgi
#: degil; tam esitlik yerine "yakalandi mi" sinaniyor.
sina("UYDURULAN sayi yakalanir",
     yorumcu.sayi_denetimi(
         "TÜFE %31,75'ten %28,40'a inecek.", GIRDI) == ["28.4"])

sina("binlik ayraci farki sorun degil",
     yorumcu.sayi_denetimi("Politika faizi 40,00%.", GIRDI) == [])

sina("nokta/virgul bicimi ayni sayi sayilir",
     yorumcu.sayi_denetimi("TÜFE 31.75 oldu.", GIRDI) == [])

sina("tek haneli sayi gormezden gelinir",
     yorumcu.sayi_denetimi("Üç kanal öne çıkıyor.", GIRDI) == [])

# YUKARIDAKI IDDIA ATILDI -- "Üç" RAKAM DEGIL, yani tek haneli
# atlamasi o satirda HIC CALISMIYOR. Mutasyon bunu gosterdi: atlama
# tumden silindiginde sinama YESIL kaldi. Rakamla yazilmis bir tek
# hane gerekiyor; `GIRDI`de 7 degeri yok ve en yakin sayi 1,0 uzakta,
# yani atlama olmadan REDDEDILIRDI.
sina("tek haneli RAKAM gormezden gelinir (atillik kontrolu)",
     yorumcu.sayi_denetimi("7 kanal öne çıkıyor.", GIRDI) == []
     and 7.0 not in yorumcu._sayilar(GIRDI))

# --- ilk gercek calistirmada olculen YANLIS REDLER ------------------
#
# Ikisi de modelin dogru davrandigi haldi; denetim metin olarak
# karsilastirdigi icin reddediyordu.

sina("40 ile 40,00 ayni sayi",
     yorumcu.sayi_denetimi("Politika faizi %40.", GIRDI) == [])

sina("isaret kelimeye tasinabilir (-35 -> 35)",
     yorumcu.sayi_denetimi("35 baz puan geriledi.", GIRDI) == [])

sina("binlik ayracli negatif -- mutlak deger",
     yorumcu.sayi_denetimi(
         "Denge 3.018 açık verdi.",
         "Önceki dönem −3.018,00 mn $.") == [])

sina("yuvarlama serbest (31,75 -> 31,8)",
     yorumcu.sayi_denetimi("TÜFE %31,8 seviyesinde.", GIRDI) == [])

sina("gercekten uydurulan sayi HALA yakalanir",
     yorumcu.sayi_denetimi("TÜFE %28,40'a inecek.", GIRDI) != [])

# --- TAM SAYIYA YUVARLAMA: olculmus tikaniklik ----------------------
#
# Onceki kural yalnizca BIR BASAMAGA yuvarlamayi kabul ediyordu;
# modelin TAM SAYI yazdigi hal disarida kaliyordu. Olculdu
# (2026-11-10, `bilanco_ai_ret.json` kanit alani): 35 sayi reddinin
# 15'i bu bicimdeydi. DAPGM bes kosu ust uste AYNI iki sayiyla
# reddedildi ve sayfasi hic yazilmadi:
#
#     cikti "%55-%60 arasinda azalarak"   girdi 55,3 / 59,6 / 60,3
#
# Kalan 22 reddin en yakin girdiye uzakligi EN AZ 4,2 -- iki kume
# arasinda bos aralik var, yani esik secmek gerekmiyor, OLCUT
# gerekiyordu.

sina("DAPGM: tam sayiya yuvarlanmis aralik gecer",
     yorumcu.sayi_denetimi(
         "Hasılat ve FAVÖK %55-%60 arasında azaldı.",
         "Değişim: hasılat -55,3; brüt kâr -59,6; FAVÖK -60,3") == [])

sina("AHSGY: tam sayi yuvarlamasi gecer",
     yorumcu.sayi_denetimi(
         "Özkaynak %91 arttı.", "Değişim: özkaynak +90,6") == [])

# ASIL AYRIM: yuvarlamaya izin var, YANLIS yuvarlamaya YOK.
sina("SANFM: 64,7 icin '64' yazmak REDDEDILIR (65 olmaliydi)",
     yorumcu.sayi_denetimi(
         "Hasılat %64 arttı.", "Değişim: hasılat +64,7") == ["64"])

sina("bir basamak yazildiginda pay DARALIYOR",
     yorumcu.sayi_denetimi(
         "Oran %15,5 oldu.", "Veri: oran 16,0") == ["15.5"])

sina("bir basamakli dogru yuvarlama gecer (31,75 -> 31,8)",
     yorumcu.sayi_denetimi("Oran %31,8 oldu.", "Veri: oran 31,75") == [])

sina("buyuk tam sayida pay yarim birim -- uydurma gecmez",
     yorumcu.sayi_denetimi(
         "Net borç %300 arttı.", "Değişim: net borç +269,0") == ["300"])

# Basamak ayristirmasi, binlik ayracini basamak SANMAMALI.
sina("binlik ayraci basamak sayilmiyor",
     ((1500.0, 0) in yorumcu._sayilar_basamakli("1.500 lira")
      and (1500.0, 2) in yorumcu._sayilar_basamakli("1.500,00 lira")))

# --- bosluklu binlik ayraci ------------------------------------------
#
# Sayi deseni (-?\d[\d.,]*) bosluk icermiyor. Model binlik ayracini
# BOSLUKLA yaziyor -- Turkce ve SI tipografisinde dogru olan bu -- ve
# denetleyici tek sayiyi PARCALIYORDU:
#
#     cikti "77 913,10 $"  ->  77  ve  913.1   -> "girdide olmayan sayi"
#
# Olculdu (2026-09-15): gunun "uydurulan sayi" retlerinden incelenen
# dordunun DORDU de bu bicim sorunuydu; model dogru rakami dogru
# yazmisti.

sina("bosluklu binlik: 77 913,10",
     yorumcu.sayi_denetimi(
         "Bitcoin fiyatı 77 913,10 $ seviyesine geriledi.",
         "Gösterge: Bitcoin kapanış 77.913,10 $ (önceki 80.512,00 $)") == [])

sina("bosluklu binlik: ingilizce girdi 107,500",
     yorumcu.sayi_denetimi(
         "Sözleşmelerde 107 500 $ kazanç sağladı.",
         "Veri: profiting more than $107,500 before the CFTC") == [])

sina("bosluklu binlik: 27 156 BTC",
     yorumcu.sayi_denetimi(
         "2026 sonunda 27 156 BTC tutmasını öngörüyor.",
         "Veri: TD Cowen expects Strive to end 2026 with 27,156 BTC") == [])

# DAR BOSLUK (U+202F) ve KIRILMAZ BOSLUK (U+00A0) de ayrac sayiliyor:
# model duz bosluk yerine bunlari da yaziyor ve gozle ayirt edilmiyor.
sina("dar bosluk (U+202F) ayrac sayiliyor",
     yorumcu.sayi_denetimi(
         "Fiyat 77\u202f913,10 $ oldu.",
         "Gösterge: Bitcoin kapanış 77.913,10 $") == [])
sina("kirilmaz bosluk (U+00A0) ayrac sayiliyor",
     yorumcu.sayi_denetimi(
         "Fiyat 77\u00a0913,10 $ oldu.",
         "Gösterge: Bitcoin kapanış 77.913,10 $") == [])

# KORUMA ZAYIFLAMADI -- birlestirme yalnizca GIRDIDE KARSILIGI VARSA
# yapiliyor. Kor birlestirme yeni yanlis pozitifler uretirdi.
sina("uydurulan bosluklu sayi HALA yakalaniyor",
     yorumcu.sayi_denetimi(
         "Fiyat 99 999 $ oldu.",
         "Gösterge: Bitcoin kapanış 77.913,10 $") != [])
sina("uydurulan duz sayi HALA yakalaniyor",
     yorumcu.sayi_denetimi(
         "Enflasyon %44,5 oldu.", "Gösterge: TÜFE %31,75") != [])

# Girdide karsiligi YOKSA parcalar oldugu gibi kaliyor: "75 100"
# gercekten iki ayri sayi olabilir ve ikisi de girdide varsa gecer.
sina("gercekten ayri iki sayi bozulmuyor",
     yorumcu.sayi_denetimi(
         "Değer 75 100 arasında.", "Bulgu: alt sınır 75, üst sınır 100") == [])

# --- yasak kaliplar --------------------------------------------------

YASAK_ORNEK = [
    ("alim onerisi", "Bankacılık hisselerinde alım önerisi öne çıkıyor."),
    ("hedef fiyat", "Hedef fiyat %35 olarak görülüyor."),
    ("olasilik beyani", "%60 ihtimalle enflasyon geriler."),
    ("kesinlik iddiasi", "Bu kesinlikle bankacılığı etkiler."),
]
for ad, metin in YASAK_ORNEK:
    sina(f"yasak: {ad}",
         any(d.search(metin) for d in yorumcu.YASAK))

sina("temiz metin yasak kalipa takilmaz",
     not any(d.search(
         "TÜFE %31,75; çekirdek %29,91. Fark, fiyat katılığının ölçüsü."
     ) for d in yorumcu.YASAK))

# --- gelecek zaman kipi: aktarim mi, KENDI tahmini mi ----------------
#
# Toplu yasak (\b(yükselecek|düşecek|artacak|...)\b) kaldirildi.
# Olculdu (2026-09-15): bu sebeple reddedilen 36 ciktinin 35'i (%97)
# site tahmini DEGIL, haberin kendi beklenti anketinin aktarimiydi.
# Haberin konusu anketin kendisiydi; yasak, haberin kendisini
# yasakliyordu.
#
# KORUMA ZAYIFLAMADI: asagidaki ilk iki sinama, kipin hangi durumlarda
# HALA reddedildigini tutuyor.

_ANKET_GIRDI = (
    "Haber: AA Finans Enflasyon Beklenti Anketi sonuçlandı\n"
    "Veri: AA Finans Enflasyon Beklenti Anketi'ne katılan ekonomistler, "
    "Tüketici Fiyat Endeksi'nin (TÜFE) ağustosta yüzde 1,86 artacağını "
    "tahmin ediyor."
)

# 1. GIRDIDE YOKSA modelin kendi tahminidir -- yasak.
sina("kip girdide yoksa REDDEDILIYOR",
     bool(yorumcu._gelecek_kipi_kusuru(
         "Enflasyon önümüzdeki ay düşecek.", _ANKET_GIRDI)))

# 2. GIRDIDE VAR ama cumlede aktarim isareti YOK -- yine yasak.
#    Kaynagi belirtilmeden kurulan yon iddiasi, aktarim degildir.
sina("aktarim isareti yoksa REDDEDILIYOR",
     bool(yorumcu._gelecek_kipi_kusuru(
         "TÜFE ağustosta %1,86 artacak.", _ANKET_GIRDI)))

# 3. GIRDIDE VAR ve cumle kaynagi soyluyor -- AKTARIM, serbest.
#    Olculen gercek vaka.
sina("aktarim serbest: 'ekonomistlerin tahminine göre'",
     not yorumcu._gelecek_kipi_kusuru(
         "Ekonomistlerin tahminine göre, TÜFE ağustos ayında %1,86 "
         "oranında artacak.", _ANKET_GIRDI))

# 4. TURKCE YUMUSAMA: girdide "artacağını", ciktida "artacak".
#    Duz alt dizge aramasi bunu KACIRIRDI.
sina("k/g yumusamasi govdeden eslesiyor",
     not yorumcu._gelecek_kipi_kusuru(
         "Ankete göre fiyatlar artacak.", _ANKET_GIRDI))

# 5. Kip hic yoksa bulgu da yok.
sina("kipsiz metin temiz",
     not yorumcu._gelecek_kipi_kusuru(
         "TÜFE %31,75; çekirdek %29,91.", _ANKET_GIRDI))

# 6. Farkli kip, girdide olmayan: yine yasak.
sina("girdide olmayan 'yükselecek' REDDEDILIYOR",
     bool(yorumcu._gelecek_kipi_kusuru(
         "Bankacılık endeksi yükselecek.", _ANKET_GIRDI)))

# 7. ATIF VAR ama kip GIRDIDE YOK -- yine yasak.
#
# Bu kurgu, "girdide var mi" kosulunu YALNIZ BASINA olcuyor. Ilk
# yazimda 1. ve 6. sinamalar bunu olctugu saniliyordu; oysa ikisi de
# atif isareti TASIMIYORDU, yani onlari zaten ikinci kural reddediyordu.
# Mutasyon kacti: "girdide var mi" kosulu tamamen kaldirildiginda
# hicbir sinama kirilmadi.
#
# Onemi somut: model "tahminine gore" diye bir atif UYDURUP girdide
# hic gecmeyen bir yon iddiasi kurabilir. Atif, iddiayi dogru yapmaz.
sina("atif olsa da girdide yoksa REDDEDILIYOR",
     bool(yorumcu._gelecek_kipi_kusuru(
         "Ekonomistlerin tahminine göre bankacılık endeksi yükselecek.",
         _ANKET_GIRDI)))

# --- saglayici secimi ------------------------------------------------

sina("anahtar yoksa saglayici bos",
     yorumcu.saglayici() in ("", "cloudflare", "anthropic"))

#: `yorumla()` uc deger donuyor: (metin, model, ret_nedeni)
sina("kisa girdi reddedilir",
     yorumcu.yorumla("cok kisa")[2] == "girdi cok kisa")

sina("model listesi bos degil", len(yorumcu.cf_modelleri()) >= 1)

# --- suren egilim (ilk gercek calistirmada olculen hata) -------------
#
# "ABD'de isten cikarmalar ARTIYOR. ... Onceki donem 45,85; geriledi."
# Butun sayilar girdide geciyordu; sayi denetimi yakalamadi.
for ad, metin, beklenen in [
    ("artiyor yakalanir", "ABD'de işten çıkarmalar artıyor.", True),
    ("yukseliyor yakalanir", "Enflasyon yükseliyor.", True),
    ("dusuyor yakalanir", "Talep düşüyor.", True),
    ("gecmis zaman SERBEST", "Enflasyon geriledi.", False),
    ("yukseldi SERBEST", "Çekirdek yükseldi.", False),
]:
    sina(f"egilim: {ad}",
         bool(yorumcu.SUREN_EGILIM.search(metin)) is beklenen)

# --- cumle sayimi ---------------------------------------------------

sina("uc cumle gecerli",
     yorumcu._cumle_sayisi("Bir. İki. Üç.") == 3)

sina("ondalik nokta cumle sonu SAYILMAZ",
     yorumcu._cumle_sayisi("TÜFE 31.75 seviyesinde ölçüldü.") == 1)

sina("uzun metin esigi asar",
     yorumcu._cumle_sayisi("A. B. C. D. E.") > yorumcu.EN_COK_CUMLE)

# --- istek bicimi (gpt-oss farkli bicim istiyor) ---------------------

sina("gpt-oss responses bicimi",
     "input" in yorumcu._istek_govdesi("@cf/openai/gpt-oss-120b", "x"))

sina("llama sohbet bicimi",
     "messages" in yorumcu._istek_govdesi("@cf/meta/llama-3.1-8b-instruct", "x"))

sina("sohbet yaniti cozulur",
     yorumcu._yaniti_coz({"result": {"response": "merhaba"}}) == "merhaba")

# --- yazim duzeltmesi (yonergenin yetmedigi yerler) ------------------

for ad, girdi_m, beklenen in [
    ("Hormuz -> Hürmüz", "Hormuz Boğazı'nda gerilim.", "Hürmüz Boğazı'nda gerilim."),
    ("Hormoz -> Hürmüz", "Hormoz Boğazı kapandı.", "Hürmüz Boğazı kapandı."),
    ("Euro Bölgesi -> Avro", "Euro Bölgesi verisi.", "Avro Bölgesi verisi."),
    # "2025'te": ek okunusa uyar ("yirmi beş") -- `turkce_yazim.sayi_eki`.
    ("kirilmaz tire", "2025‑de arttı.", "2025'te arttı."),
    ("egri kesme", "Çin’in ithalatı.", "Çin'in ithalatı."),
    ("FED -> Fed", "FED kararı.", "Fed kararı."),
]:
    sina(f"yazim: {ad}", yorumcu.yazimi_duzelt(girdi_m) == beklenen)

sina("yazim duzeltmesi SAYIYA dokunmuyor",
     yorumcu.yazimi_duzelt("TÜFE %31,75 ve 1.929,00 mn $.")
     == "TÜFE %31,75 ve 1.929,00 mn $.")

sina("responses yaniti cozulur, akil yurutme ATLANIR",
     yorumcu._yaniti_coz({"result": {"output": [
         {"type": "reasoning", "content": [{"text": "dusunuyorum"}]},
         {"type": "message", "content": [{"text": "sonuc"}]},
     ]}}) == "sonuc")

# --------------------------------------------------------------------
# HABERI TEKRAR ETME
#
# "AI'in haberi farkli cumlelerle tekrar etmesi analiz olarak kabul
# edilmez." Olculdu: 44 yorumun ortalama ortusmesi %28, ama dordu
# %60'in uzerinde ve en kotusu %80 -- model haberi baska kelimelerle
# yeniden yazmis.
# --------------------------------------------------------------------
# ESIK NEREDEN: mevcut 45 yorumda bu yonle olculen ortusme ortalama
# %14, medyan %12, en yuksek %60 -- ve o %60'lik yorum MESRU (haberi
# aktardiktan sonra mekanizma ekliyor). Gercek tekrar ornegi ise %83.
# Esik 0,65 ikisinin arasinda.
_G = ("Haber: Citigroup, 2026'nın üçüncü çeyreğine ilişkin ortalama Brent "
      "petrol fiyatı tahminini 65 dolardan 70 dolara yükseltti. "
      "Veri: Brent 88,90 dolar; önceki kapanış 96,95 dolar.")

_tekrar = ("Citigroup, 2026'nın üçüncü çeyreği için ortalama Brent petrol "
           "fiyatı tahminini 65 dolardan 70 dolara yükseltti.")
sina("haberi tekrar eden yorum esigi asiyor",
     yorumcu.tekrar_orani(_tekrar, _G) >= yorumcu.TEKRAR_ESIGI)

_analiz = ("Brent 88,90 dolara gerilerken tahmin yukarı çekildi; bu ayrışma, "
           "arz riskinin fiyatlanmadığı bir dönemde talep beklentisinin "
           "güçlendiğine işaret eder. Türkiye net enerji ithalatçısı olduğu "
           "için bu kalem cari dengeye ve maliyet enflasyonuna yazılır.")
sina("gercek analiz esigin ALTINDA",
     yorumcu.tekrar_orani(_analiz, _G) < yorumcu.TEKRAR_ESIGI)

# Sayilar hesaba GIRMIYOR: modelin sayilari girdiden almasi ZORUNLU
# (sayi_denetimi bunu sart kosuyor). Onlari tekrar saymak, dogru
# davranisi cezalandirmak olurdu.
_sayili = "88,90 96,95 65 70 2026"
sina("yalnizca sayidan olusan metin ortusme uretmez",
     yorumcu.tekrar_orani(_sayili, _G) == 0.0)

sina("bos cikti sifir", yorumcu.tekrar_orani("", _G) == 0.0)
sina("alakasiz metin dusuk ortusme",
     yorumcu.tekrar_orani("Deprem bolgesinde konut teslimleri surdu.", _G) < 0.3)


# --------------------------------------------------------------------
# OLCUM VAR MI -- hangi yonergenin kullanilacagini bu belirliyor.
#
# Olculdu: 28 reddin 19'u "sayisal bir olcum bulunmadigi icin
# yorumlamak mumkun degildir" idi. Model haklıydı; yanlis olan ona
# sorulan soruydu.
# --------------------------------------------------------------------
_OLCULU = """Haber: TÜFE açıklandı
Konu: Enflasyon
Bulgu: TÜFE %31,75; önceki dönem %32,11"""
_OLCUMSUZ = """Haber: Gözler açıklanacak tarım dışı istihdam verisinde
Konu: İstihdam ve ücret
Kaynak: Anadolu Ajansı
Etkilenen sektörler (sırayla): Gelişen ülke varlıkları
İzlenecekler: ABD 10 yıllık, Dolar endeksi"""

sina("olculu girdi taniniyor", yorumcu.olcum_var(_OLCULU))
sina("olcumsuz girdi taniniyor", not yorumcu.olcum_var(_OLCUMSUZ))

# BASLIKTAKI YIL OLCUM SAYILMAMALI -- yoksa her haber olculmus gorunur
# ve olcumsuz yonerge hic devreye girmez.
sina("basliktaki yil olcum degil",
     not yorumcu.olcum_var("Haber: ABD 2026'da ticaret acigini artirdi\n"
                           "Konu: Dış ticaret"))
# "Veri:" satirinda ondalik sayi varsa olcum sayilir.
sina("ondalik veri olcum sayilir",
     yorumcu.olcum_var("Haber: x\nVeri: Açıklanan değer 33,43"))

# Iki yonerge de yasak kaliplari tasimali.
for _y in ("uydurma", "tavsiye", "TÜRKÇE"):
    sina(f"olcumsuz yonergede {_y!r} kurali var",
         _y.lower() in yorumcu.SISTEM_OLCUMSUZ.lower())
# Olcumsuz yonerge OLCUM ISTEMEMELI.
sina("olcumsuz yonerge olcum istemiyor",
     "en önemli tek ölçümü seç" not in yorumcu.SISTEM_OLCUMSUZ.lower())



# --- SAGLAYICI GERI DUSUSU ------------------------------------------
#
# OLCULDU (2026-09-14): Anthropic hesabinin bakiyesi bitti ve her cagri
#     HTTP 400 -- "Your credit balance is too low to access the
#                  Anthropic API"
# donmeye basladi. Sonucu tek bir adim degil BUTUN HAT oldu: 12 yorumun
# 12'si reddedildi, "Yorum denetimi" kritik adimi dustu, kosu kirmizi
# bitti. Ucretsiz saglayici (Workers AI) bu sure boyunca CALISIR
# DURUMDAYDI ve hic denenmedi -- secim yalnizca ANAHTARIN VARLIGINA
# bakiyordu.
#
# Bir faturalandirma sorunu sitenin tumunu durdurmamali.

import os as _os  # noqa: E402

import httpx as _httpx  # noqa: E402


class _SahteYanit:
    def __init__(self, kod, govde):
        self.status_code = kod
        self._g = govde
        self.text = str(govde)

    def json(self):
        return self._g


class _HamYanit:
    """Govdesi AYNEN verilen yanit -- sarmalama YOK.

    `_SahteYanit` mesaji sozluge sarip `str()` aliyor; satir sonu
    orada kacis dizisine donuyor ve cok satirli govde SINANAMIYOR.
    """

    def __init__(self, kod, metin):
        self.status_code = kod
        self.text = metin

    def json(self):
        return {}


def _ham_hata(kod, metin):
    return _httpx.HTTPStatusError("hata", request=None,
                                  response=_HamYanit(kod, metin))


def _hata(kod, mesaj):
    y = _SahteYanit(kod, {"error": {"message": mesaj}})
    return _httpx.HTTPStatusError("hata", request=None, response=y)

def _mandal_bos_yanitta_inmiyor() -> bool:
    """Ilk model 429, ikincisi BOS yanit -> mandal inmemeli.

    Bos yanit bir KOTA sorunu degil; model konusmadi. Mandali
    indirmek, kalan butun adaylari kota yokken atlamak olurdu.
    """
    import json as _json                                  # noqa: PLC0415
    _onceki = yorumcu.cf_kota_doldu()
    yorumcu.cf_kotasini_sifirla()
    modeller = yorumcu.cf_modelleri()

    class _Bos:
        status_code = 200
        headers: dict = {}

        @staticmethod
        def raise_for_status():
            return None

        @staticmethod
        def json():
            return _json.loads('{"result": {"response": ""}}')

    def _post(u, **k):
        if modeller[0] in u:
            raise _hata(429, "Too Many Requests")
        return _Bos()

    _eski = _httpx.post
    _eski_bekle = yorumcu._cf_kota_bekle
    _httpx.post = _post
    yorumcu._cf_kota_bekle = lambda e, d: None
    try:
        try:
            yorumcu._cf_cagir("girdi", "sistem")
        except Exception:                                  # noqa: BLE001
            pass
        sonuc = not yorumcu.cf_kota_doldu()
    finally:
        _httpx.post = _eski
        yorumcu._cf_kota_bekle = _eski_bekle
    if _onceki:
        yorumcu._CF_KOTA_DOLDU = True
    return sonuc


def _mandal_tek_modelde_inmiyor() -> bool:
    """Ilk model 429, ikincisi CALISIYOR -> mandal inmemeli.

    Bu, degisikligin asil iddiasi: bir model kapandi diye hattin
    tamami susmamali. Taklit, ikinci modelde gecerli bir yanit
    donduruyor.
    """
    import json as _json                                  # noqa: PLC0415
    # MANDAL DURUMU GERI KONUYOR.
    #
    # Yardimci mandali sifirliyor; geri koymazsa SONRAKI sinama
    # bloklari onun birakti durumu miras alir ve olcmek istedikleri
    # seyi olcmezler. Burada tam o oldu: sonraki blok mandal ACIK
    # kaldigi icin gercekten istek atti ve sinama COKTU.
    _onceki_mandal = yorumcu.cf_kota_doldu()
    yorumcu.cf_kotasini_sifirla()
    modeller = yorumcu.cf_modelleri()

    class _Y:
        status_code = 200
        headers: dict = {}

        @staticmethod
        def raise_for_status():
            return None

        @staticmethod
        def json():
            return _json.loads('{"result": {"response": "Metin."}}')

    def _post(u, **k):
        if modeller[0] in u:
            raise _hata(429, "Too Many Requests")
        return _Y()

    _eski = _httpx.post
    _eski_bekle = yorumcu._cf_kota_bekle
    _httpx.post = _post
    yorumcu._cf_kota_bekle = lambda e, d: None
    try:
        metin, kullanilan = yorumcu._cf_cagir("girdi", "sistem")
    finally:
        _httpx.post = _eski
        yorumcu._cf_kota_bekle = _eski_bekle
    # Ikinci model yaniti VERMIS olmali ve mandal ACIK kalmali.
    sonuc = (bool(metin) and kullanilan == modeller[1]
             and not yorumcu.cf_kota_doldu())
    if _onceki_mandal:
        yorumcu._CF_KOTA_DOLDU = True
    return sonuc




def _ortam_kur(anthropic=True, cloudflare=True):
    for ad, var in (("ANTHROPIC_API_KEY", anthropic),
                    ("CLOUDFLARE_API_TOKEN", cloudflare),
                    ("CLOUDFLARE_ACCOUNT_ID", cloudflare)):
        if var:
            _os.environ[ad] = "sahte"
        else:
            _os.environ.pop(ad, None)
    _os.environ.pop("NETARIS_AI_SAGLAYICI", None)
    yorumcu._ANTHROPIC_KAPALI = False
    yorumcu.cf_kotasini_sifirla()


_asil_an, _asil_cf = yorumcu._anthropic_cagir, yorumcu._cf_cagir
_UZUN = GIRDI + " " + ("dolgu " * 40)

try:
    # 1. BAKIYE BITTI -> ucretsiz saglayiciya geciliyor.
    _ortam_kur()
    yorumcu._anthropic_cagir = lambda *a, **k: (_ for _ in ()).throw(
        _hata(400, "Your credit balance is too low to access the "
                   "Anthropic API."))
    yorumcu._cf_cagir = lambda *a, **k: ("TÜFE %31,75 seviyesinde.",
                                         "@cf/sahte")
    _m, _model, _sebep, _ham = yorumcu.yorumla(_UZUN)
    sina("bakiye bitince ucretsiz saglayiciya geciyor", bool(_m))
    sina("geri dususte model cloudflare modeli", _model == "@cf/sahte")
    # KOKEN KAYDI DA GECMELI.
    #
    # Olculdu (2026-09-14): depoda 21 satir `saglayici='anthropic'`
    # yaninda `model='@cf/openai/gpt-oss-120b'` tasiyordu -- Cloudflare
    # yorumu Anthropic'e mal edilmisti. Sebep: cagiran taraf
    # saglayiciyi DONGUDEN ONCE bir kez soruyordu, `yorumla` ise kosu
    # ortasinda gecebiliyor. Iki kaynak, tek soru.
    sina("geri dususte KOKEN de cloudflare",
         yorumcu.model_saglayicisi(_model) == "cloudflare")
    sina("anthropic bu kosuda devre disi", yorumcu._anthropic_kapali())
    sina("sonraki secim cloudflare", yorumcu.saglayici() == "cloudflare")

    # 2. ISTEGE OZEL 400 saglayiciyi KAPATMAMALI.
    #    "Istem cok uzun" da 400 doner ve o bu isteye aittir; onu
    #    saglayici arizasi saymak, calisan bir saglayiciyi bos yere
    #    devre disi birakmak olurdu.
    _ortam_kur()
    yorumcu._anthropic_cagir = lambda *a, **k: (_ for _ in ()).throw(
        _hata(400, "prompt is too long: 250000 tokens"))
    _m2, _, _sebep2, _ = yorumcu.yorumla(_UZUN)
    # --- UCRETSIZ SAGLAYICI KOTASI ---
    #
    # Kosu basina yorum sayisi 12 ile sinirliydi ve gerekcesi bir
    # ONLEMDI: "ucretsiz kotayi tek seferde bitirmemek". Olculdu
    # (2026-09-14): kosuda 391 aday vardi, 12'si yorumlaniyordu ve
    # Cloudflare'dan bugune kadar HIC kota hatasi alinmamisti. Sinir
    # 40'a cikarildi; yukseltmeyi guvenli kilan sey burada sinanan
    # kesici.
    # GERCEK `_cf_cagir` GERI KONUYOR.
    #
    # Yukaridaki sinamalar onu taklitle degistirdi; taklit httpx'e hic
    # dokunmuyor. Ilk yazimda bu atlandi ve kota sinamalari HICBIR SEY
    # olcmedi: istek sayaci bos kaldigi icin "istek atilmiyor" iddiasi
    # kendiliginden geciyordu.
    _taklit_cf = yorumcu._cf_cagir
    yorumcu._cf_cagir = _asil_cf
    _ortam_kur()
    _istek = []

    def _sahte_post(*a, **k):
        _istek.append(1)
        raise _hata(429, "Too Many Requests")

    _asil_post = _httpx.post
    _httpx.post = _sahte_post
    # BEKLEME YAMALANIYOR -- SURE DE OLCULUYOR.
    #
    # 429 artik ANINDA mandal kapatmiyor: ayni model `_CF_KOTA_DENEME`
    # kez deneniyor (olculdu 2026-10-29, tek bir ANLIK 429 butun
    # bilanco kosusunu susturmustu; ayni gun aksam kota acikti).
    # Gercek `time.sleep` burada 20 saniye bekletirdi; yerine cagrilar
    # KAYDEDILIYOR, boylece "beklendi mi" de sinanabiliyor.
    _bekleme = []
    _asil_bekle = yorumcu._cf_kota_bekle
    yorumcu._cf_kota_bekle = lambda e, d: _bekleme.append(d)
    try:
        try:
            yorumcu._cf_cagir("girdi", "sistem")
        except Exception:
            pass
        sina("butun modeller kapaninca mandal INIYOR",
             yorumcu.cf_kota_doldu())
        # ANLIK RED ILE DOLU KOTA AYRILIYOR: ayni model yeniden
        # deneniyor, denemeler bitince SONRAKI MODELE geciliyor,
        # modeller de bitince mandal kapaniyor.
        #
        # TABAN ELLE YAZILI. Ilk yazim yalnizca
        # `len(_istek) == _CF_KOTA_DENEME` diyordu ve MUTASYON KACTI:
        # sabit 1'e cekilince iddia kendiliginden gecti ve kusurun
        # TA KENDISI (hic yeniden denememek) geri geldi. Bir sinama
        # beklentisini korudugu sabitten okursa o sabiti korumuyor.
        sina("en az BIR yeniden deneme var", yorumcu._CF_KOTA_DENEME >= 2)
        sina("en az IKI model var", len(yorumcu.cf_modelleri()) >= 2)
        _bekl = yorumcu._CF_KOTA_DENEME * len(yorumcu.cf_modelleri())
        sina("her model ayri ayri DENENIYOR", len(_istek) == _bekl)
        sina("denemeler arasinda BEKLENIYOR",
             len(_bekleme) == (yorumcu._CF_KOTA_DENEME - 1)
             * len(yorumcu.cf_modelleri()))
        # ESKI IDDIA KALDIRILDI -- VARSAYIMDI, OLCUM DEGILDI.
        #
        # Burada "kota hatasinda ikinci model DENENMIYOR" yaziyordu;
        # gerekcesi koddaki "kota BUTUN modelleri kapsar" yorumuydu.
        # Cloudflare'de sinirlar MODEL BASINA ve listedeki iki model
        # cok farkli buyuklukte (gpt-oss-120b / llama-3.1-8b).
        # Buyugu tukenirken kucugu acik olabiliyor; varsayim yuzunden
        # yedek model HIC denenmiyor ve hat tamamen susuyordu.
        #
        # Yerine konan iddia: mandal ancak HEPSI kapaninca iniyor.
        sina("tek model kapaninca mandal INMIYOR",
             _mandal_tek_modelde_inmiyor())
        # BOS YANIT KOTA DEGILDIR.
        #
        # Ilk model 429, ikincisi BOS yanit: `kapanan` tek elemanli
        # kaliyor ve mandal INMEMELI. Mutasyon bunu bir kez KACIRDI --
        # "len(kapanan) >= 1" ile "hepsi kapandi" ancak bu yolda
        # ayrisiyor; basarili ikinci modelde zaten erken donuluyor.
        sina("ikinci model BOS yanit verince mandal INMIYOR",
             _mandal_bos_yanitta_inmiyor())
        # 429'UN GERCEKTE NE DEDIGI KAYDEDILIYOR.
        #
        # Gunluk yalnizca "HTTP 429" yaziyordu ve bu iki cok farkli
        # durumu ayni gosteriyor: "gunluk kotan bitti" / "su an cok
        # hizlisin". Olculen veri tek basina teshise yetmiyordu --
        # 13:22'de bilanco 429 aldi ama 19:13'te haber kosusu sifir
        # 429 ile 5 yorum uretti. Yanit GOVDESI bu soruyu
        # cevapliyor; tahmin etmek yerine kaydediyoruz.
        sina("tani yanit govdesini okuyor",
             "neurons" in yorumcu.kota_tanisi(
                 _hata(429, '{"errors":[{"message":"out of neurons"}]}')))
        # HAM GOVDE KULLANILIYOR, `_hata` DEGIL.
        #
        # `_hata` mesaji bir sozluge sariyor ve `str(sozluk)` satir
        # sonunu KACIS DIZISINE ceviriyor -- yani gercek bir satir
        # sonu hic olusmuyordu ve iddia ATILDI: mutasyon (birlestirmeyi
        # kaldirmak) KACTI. Olcut, gercekten cok satirli bir govde.
        sina("tani TEK SATIRA indiriyor",
             chr(10) not in yorumcu.kota_tanisi(
                 _ham_hata(429, "ilk satir" + chr(10) + "ikinci satir")))
        sina("iki satir da KORUNUYOR (kirpilmiyor, birlestiriliyor)",
             yorumcu.kota_tanisi(
                 _ham_hata(429, "ilk" + chr(10) + "ikinci"))
             == "ilk ikinci")
        # Govdesiz hata COKMEMELI: tani yoklugu kosuyu etkilemez.
        sina("govdesiz hatada bos donuyor",
             yorumcu.kota_tanisi(RuntimeError("x")) == "")
        # KIRPMA: CI gunlugune 20 KB'lik bir JSON dokmek, asil
        # satiri okunmaz hale getirir. Olcut UZUNLUK -- kirpmanin
        # kaldirildigi mutasyon bir kez KACTI.
        _uzun = yorumcu.kota_tanisi(_ham_hata(429, "x" * 5000))
        sina("tani KIRPILIYOR", len(_uzun) <= 256)
        sina("kirpilmis tani yine de DOLU", len(_uzun) > 50)
        _once = len(_istek)
        yorumcu._cf_cagir("girdi", "sistem")
        sina("kota kapaliyken HIC istek atilmiyor", len(_istek) == _once)
        # Sebep adiyla yazilmali: "bos yanit" sebebi gizlerdi.
        _os.environ["NETARIS_AI_SAGLAYICI"] = "cloudflare"
        _m, _md, _sebep, _h = yorumcu.yorumla(_UZUN)
        _os.environ.pop("NETARIS_AI_SAGLAYICI", None)
        sina("kota dolunca sebep adiyla yaziliyor",
             "kota" in _sebep.lower())
    finally:
        _httpx.post = _asil_post
        yorumcu._cf_kota_bekle = _asil_bekle

    # BEKLEME SURESI -- KAYNAGIN SOYLEDIGI ONCE GELIR.
    #
    # `Retry-After` varsa tahmin etmeye gerek yok. Ama TAVAN sart:
    # kaynak bazen saatlik degerler bildiriyor ve kosu onu
    # bekleyemez -- mandal kapanip kalan adaylar atlanmali.
    class _Y:
        def __init__(self, bas):
            self.headers = bas
            self.status_code = 429

    class _E(Exception):
        def __init__(self, bas):
            self.response = _Y(bas)

    sina("Retry-After okunuyor",
         yorumcu._cf_bekleme_suresi(_E({"Retry-After": "7"}), 0) == 7.0)
    sina("Retry-After TAVANA kirpiliyor",
         yorumcu._cf_bekleme_suresi(_E({"Retry-After": "3600"}), 0)
         == yorumcu._CF_BEKLEME_TAVANI)
    sina("basligi olmayan yanitta taban dizi",
         yorumcu._cf_bekleme_suresi(_E({}), 0)
         == float(yorumcu._CF_KOTA_BEKLEME[0]))
    sina("ikinci denemede dizi ilerliyor",
         yorumcu._cf_bekleme_suresi(_E({}), 1)
         == float(yorumcu._CF_KOTA_BEKLEME[1]))
    # Dizinin sonunu ASAN deneme son degeri kullanmali -- cozme
    # hatasi vermemeli. `_CF_KOTA_DENEME` buyutulurse bu yol acilir.
    sina("dizi sonunu asan deneme son degeri aliyor",
         yorumcu._cf_bekleme_suresi(_E({}), 99)
         == float(yorumcu._CF_KOTA_BEKLEME[-1]))
    # TARIH BICIMLI Retry-After cozulmuyor, tabana donuluyor: yanlis
    # cozulmus bir tarih ya saatlerce bekleme ya hic beklememe demek.
    sina("tarih bicimli Retry-After tabana donuyor",
         yorumcu._cf_bekleme_suresi(
             _E({"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}), 0)
         == float(yorumcu._CF_KOTA_BEKLEME[0]))

    # GECICI HATA KOTA DEGILDIR: 500'de kesici ateslenmemeli, yoksa
    # tek bir gecici ariza butun kosuyu susturur.
    _ortam_kur()
    _istek2 = []

    def _sahte_500(*a, **k):
        _istek2.append(1)
        raise _hata(500, "Internal Server Error")

    _httpx.post = _sahte_500
    try:
        try:
            yorumcu._cf_cagir("girdi", "sistem")
        except Exception:
            pass
        sina("500 kotayi KAPATMIYOR", not yorumcu.cf_kota_doldu())
        sina("gecici hatada butun modeller deneniyor",
             len(_istek2) == len(yorumcu.cf_modelleri()))
    finally:
        _httpx.post = _asil_post
    yorumcu._cf_cagir = _taklit_cf
    _ortam_kur()

    # --- MODEL -> SAGLAYICI ESLEMESI ---
    #
    # Modul hangi modelleri uretebiliyorsa hepsi sinaniyor: liste
    # degistiginde sinama da degismeli, elle yazilmis bir kopya
    # sessizce eskimesin.
    sina("anthropic modeli anthropic'e esleniyor",
         yorumcu.model_saglayicisi(yorumcu.ANTHROPIC_MODEL) == "anthropic")
    for _cf in yorumcu.CF_MODELLER:
        sina(f"cloudflare modeli eslendi ({_cf[:26]})",
             yorumcu.model_saglayicisi(_cf) == "cloudflare")
    sina("bos model bos koken", yorumcu.model_saglayicisi("") == "")
    # `NETARIS_AI_MODEL` yalnizca UCRETSIZ saglayicinin listesini
    # degistiriyor; tanimadigimiz bir ad Anthropic olamaz.
    sina("bilinmeyen model cloudflare sayiliyor",
         yorumcu.model_saglayicisi("ozel-model-xyz") == "cloudflare")

    sina("istege ozel 400 saglayiciyi kapatmiyor",
         not yorumcu._anthropic_kapali())
    sina("istege ozel 400'de sebep bildiriliyor", "400" in _sebep2)

    # 3. YETKI HATASI (401) da kapatiyor.
    _ortam_kur()
    yorumcu._anthropic_cagir = lambda *a, **k: (_ for _ in ()).throw(
        _hata(401, "invalid x-api-key"))
    yorumcu._cf_cagir = lambda *a, **k: ("TÜFE %31,75 seviyesinde.",
                                         "@cf/sahte")
    _m3, _, _, _ = yorumcu.yorumla(_UZUN)
    sina("401 de ucretsiz saglayiciya gecirtiyor", bool(_m3))

    # 4. UCRETSIZ SAGLAYICI YOKSA sessizce sebep bildiriliyor.
    _ortam_kur(cloudflare=False)
    yorumcu._anthropic_cagir = lambda *a, **k: (_ for _ in ()).throw(
        _hata(400, "Your credit balance is too low."))
    _m4, _, _sebep4, _ = yorumcu.yorumla(_UZUN)
    sina("yedek saglayici yoksa yorum uretilmiyor", not _m4)
    sina("yedek yokken sebep saglayiciyi adiyla soyluyor",
         "anthropic" in _sebep4)
finally:
    yorumcu._anthropic_cagir, yorumcu._cf_cagir = _asil_an, _asil_cf
    yorumcu._ANTHROPIC_KAPALI = False



# --- POLITIKA FAIZINE ILISTIRILEN DEGER ------------------------------
#
# Once kural soyleydi: "politika faizi" adina DEGER iliStirmek YASAK.
# Sebebi gercekti -- model "Politika faizi %40,00" yazmisti ve o sayi
# agirlikli ortalama FONLAMA MALIYETINDEN geliyordu; politika faizi
# ayri bir buyukluk ve o gun %37 idi.
#
# O sebep SONRADAN COZULDU: hat politika faizini PPK duyurusundan
# okuyor ve ayri seride tutuyor. Ama yasak kaldi ve OLCULDU
# (2026-09-14): 659 ret bu kaliptan -- TUM retlerin %42'si, ucretsiz
# saglayicinin retlerinin %94,9'u. Reddedilen metinler DOGRUYDU.
#
# Kural artik YASAK degil DEGER DENETIMI. Korunan sey ayni: fonlama
# maliyetini politika faizi diye yazmak hala yakalaniyor.

_G_PF = "Gösterge: Politika faizi %37,00 (2026-09-10)"
_G_PF2 = "Gösterge: Politika faizi 37,00% (2026-09-10)"

sina("dogru deger geciyor",
     yorumcu._politika_faizi_kusuru(
         "Politika faizinin %37,00 seviyesinde bulunması belirleyici.",
         _G_PF) == "")
sina("yuvarlanmis deger geciyor",
     yorumcu._politika_faizi_kusuru(
         "Politika faizi %37 seviyesinde.", _G_PF) == "")
sina("yuzde isareti sonra yazilmis girdi de okunuyor",
     yorumcu._politika_faizi_kusuru(
         "Politika faizinin %37,00 seviyesinde.", _G_PF2) == "")
# KURALIN ASIL SEBEBI: bu ayrimi YAPAN metin de eleniyordu.
sina("fonlama ile politika faizini AYIRAN metin geciyor",
     yorumcu._politika_faizi_kusuru(
         "Fonlama maliyetinin %40,00'da sabit kalması, politika faizi "
         "olan %37,00'ın üzerinde bir maliyet demek.", _G_PF) == "")
# KORUNAN SEY: yanlis buyuklugu bu adla yazmak.
sina("fonlama maliyetini politika faizi diye yazmak YAKALANIYOR",
     yorumcu._politika_faizi_kusuru(
         "Politika faizi %40,00 seviyesinde sabit kaldı.", _G_PF) != "")
sina("kavramdan degersiz soz etmek serbest",
     yorumcu._politika_faizi_kusuru(
         "Politika faizi kararı piyasanın odağında.", _G_PF) == "")
sina("girdide politika faizi yoksa reddediliyor",
     yorumcu._politika_faizi_kusuru(
         "Politika faizi %37,00.", "Gösterge: TÜFE %31,75") != "")
# IZINLI KUME YALNIZCA YUZDEYE BITISIK SAYILARDAN kuruluyor. Ilk
# yazimda satirin tum sayilari aliniyordu ve TARIH izinli kumeye
# siziyordu: "%37,00 (2026-09-10)" satiri 2026, 9 ve 10'u da gecerli
# sayiyordu -- yani denetim kendi icinde bir delik aciyordu.
sina("girdideki tarihten sizan deger KABUL EDILMIYOR",
     yorumcu._politika_faizi_kusuru(
         "Politika faizi %10 seviyesinde.", _G_PF) != "")
sina("girdideki yildan sizan deger KABUL EDILMIYOR",
     yorumcu._politika_faizi_kusuru(
         "Politika faizi %2026 seviyesinde.", _G_PF) != "")



# --- YABANCI MERKEZ BANKASI POLITIKA FAIZI ---------------------------
#
# Kapi ciktidaki "politika faizi %X" degerini GIRDIDEKI politika
# faiziyle kiyasliyor -- ve o deger TCMB'nin. Yabanci bir bankanin
# orani DOGRU yazildiginda bile reddediliyordu.
#
# OLCULDU (2026-10-30, son on gunun `ai_ret` kayitlari): bu kaliptan
# gelen 135 reddin TAMAMI yabanci banka haberlerindendi --
# 51 Japonya MB, 18 Fed, 5 BoC -- ve metinler DOGRUYDU:
# "PBoC'nin politika faiz orani %3,50 olarak aciklandi".
#
# Ayni sinifin IKINCI ornegi: bu kapinin kendi gerekcesi, 2026-09-14'te
# kuralin "tam da tesvik etmesi gereken analizleri elediğini" anlatiyor.
#
# SAYI YINE KORUNUYOR: `sayi_denetimi` bu kapidan ONCE kosuyor.
for _ad, _metin, _girdi in (
        ("PBoC", "PBoC'nin politika faiz oranı %3,50 olarak açıklandı.",
         "Veri: PBoC %3,50"),
        ("Fed", "Fed politika faizini %4,00 seviyesinde tuttu.",
         "Veri: Fed %4,00"),
        ("BoJ", "BoJ politika faizini %0,50 yaptı.", "Veri: BoJ %0,50"),
        ("Japonya MB",
         "Japonya Merkez Bankası politika faizini %0,50 yaptı.",
         "Veri: %0,50")):
    sina(f"{_ad} orani TCMB'yle KIYASLANMIYOR",
         yorumcu._politika_faizi_kusuru(_metin, _girdi) == "")

sina("TCMB'ye yanlis deger HALA reddediliyor",
     yorumcu._politika_faizi_kusuru(
         "TCMB politika faizi %10,00 seviyesinde.", _G_PF) != "")
sina("TCMB'ye dogru deger geciyor",
     yorumcu._politika_faizi_kusuru(
         "TCMB politika faizi %37,00 seviyesinde.", _G_PF) == "")
# IKISI AYNI CUMLEDE ISE KIYAS YAPILIYOR: ispat yuku kapiyi
# atlatanda. "Fed" gecti diye TCMB iddiasini serbest birakmak,
# denetimi olmayan bir alan acardi.
sina("Fed ve TCMB ayni cumlede ise kiyas YAPILIYOR",
     yorumcu._politika_faizi_kusuru(
         "Fed kararı sonrası TCMB politika faizi %10,00 oldu.",
         _G_PF) != "")
# PENCERE CUMLE ILE SINIRLI: baska bir cumledeki "Fed" iddiayi
# kurtarmamali.
sina("onceki cumledeki yabanci banka iddiayi KURTARMIYOR",
     yorumcu._politika_faizi_kusuru(
         "Fed bu hafta toplandı. TCMB politika faizi %10,00 seviyesinde.",
         _G_PF) != "")
# PENCERE GERCEKTEN CUMLE MI -- MUTASYON BURADAN KACTI.
#
# Ustteki ornek hem "Fed" hem "TCMB" tasiyor, yani pencere metnin
# tamamina genislese DE sonuc degismiyordu: iddia o mutasyonu
# gezdirmiyordu. Burada ikinci cumlede TURKIYE isareti YOK --
# pencere genislerse "Fed" onu kurtarir ve yanlis deger GECER.
sina("yabanci banka BASKA cumlede, kurumsuz iddia yine denetleniyor",
     yorumcu._politika_faizi_kusuru(
         "Fed bu hafta toplandı. Politika faizi %10,00 seviyesinde.",
         _G_PF) != "")

# --- DESEN SESSIZCE BOZULMASIN ---------------------------------------
#
# Ilk yazimda desen bir kabuk here-doc'undan gecti ve her sinir
# kacisi BACKSPACE karakterine (chr(8)) dondu. Desen HICBIR SEYLE
# eslesmedi, yani kapi eskisi gibi calisti ve duzeltme yapildi
# SANILDI. Bu depoda ayni tuzaga defalarca dusuldu; kural MEKANIK.
for _ad, _desen in (("yabanci", yorumcu._YABANCI_MB),
                    ("turkiye", yorumcu._TURKIYE_MB)):
    sina(f"{_ad} deseninde BACKSPACE yok", chr(8) not in _desen.pattern)
# POZITIF KONTROL: "backspace yok" BOS bir desende de dogrudur ve
# hicbir sey soylemez.
sina("yabanci desen gercekten esliyor",
     bool(yorumcu._YABANCI_MB.search("PBoC")))
sina("turkiye deseni gercekten esliyor",
     bool(yorumcu._TURKIYE_MB.search("TCMB")))
sina("kisa kisaltma kelime ICINDE eslesmiyor",
     not yorumcu._YABANCI_MB.search("federasyon"))

# --- UYDURULAN SAYIDA IKINCI DENEME ------------------------------
#
# Model yonergeyi zaten okuyor ("yalnizca sana verilen sayilari
# kullan") ve yine de uyduruyordu; eksik olan GERI BILDIRIMDI.
# Reddedilen cikti sessizce atiliyor, ayni sirket bir sonraki
# kosuda AYNI soruyla yeniden deneniyordu.
#
# Olculdu (2026-11-01..03 ret defteri, kanit alaniyla): 18
# reddedilen sayinin 15'i GERCEK uydurma, 3'u yuvarlama -- yani
# esigi gevsetmek uydurma sayilari yayina sokardi. Ayni sirketler
# tekrarliyor ve alti sirketin sitede HIC SAYFASI YOK.
print("")
print("Uydurulan sayida ikinci deneme")

_ortam_kur(anthropic=False, cloudflare=True)
_cagrilar = []


def _taklit(girdi, sistem):
    _cagrilar.append(sistem)
    # Ilk cagri uydurur, ikincisi girdideki sayiyi kullanir.
    if len(_cagrilar) == 1:
        return "Enflasyon %4812,6 arttı.", "@cf/sahte"
    return "TÜFE %31,75 seviyesinde.", "@cf/sahte"


yorumcu._cf_cagir = _taklit
_m, _model, _sebep, _ham = yorumcu.yorumla(_UZUN)
sina("uydurma sonrasi IKINCI deneme yapiliyor", len(_cagrilar) == 2)
sina("ikinci deneme basariliysa metin doner", bool(_m))
sina("ret sebebi kalmiyor", _sebep == "")
# GERI BILDIRIM GERCEKTEN GONDERILIYOR MU -- ikinci sistem
# yonergesi KACAK SAYIYI adiyla soylemeli.
# OLCUT, YONERGENIN KENDI ORNEGINDE GECMEYEN bir sayi:
# "300" ornek metinde duruyor ve kural kendi metnini
# yakalayip mutasyonu kaciriyordu.
sina("ikinci yonerge kacak sayiyi soyluyor",
     len(_cagrilar) == 2 and "4812" in _cagrilar[1])
sina("ikinci yonerge ARALIK yasagini iceriyor",
     len(_cagrilar) == 2 and "ARALIK yazma" in _cagrilar[1])
sina("ilk yonergede duzeltme YOK",
     "REDDEDİLDİ" not in _cagrilar[0])

# SONSUZ DONGU OLMAMALI: ikinci deneme de uydurursa RED.
_cagrilar.clear()



def _hep_uydur(girdi, sistem):
    # SAYMAYAN bir taklit, "kac cagri yapildi" sorusunu
    # cevaplayamaz: ilk yazimda bu sinama kendi kusurundan dustu.
    _cagrilar.append(sistem)
    return "Enflasyon %4812,6 arttı.", "@cf/sahte"


yorumcu._cf_cagir = _hep_uydur
_m2, _model2, _sebep2, _ham2 = yorumcu.yorumla(_UZUN)
sina("ikinci deneme de uydurursa EN FAZLA iki cagri",
     len(_cagrilar) == 2)
sina("ikinci deneme de uydurursa reddediliyor", _m2 == "")
sina("sebep sayiyi bildiriyor", "4812" in _sebep2)

# --- KANAL SIZINTISINDA IKINCI DENEME ---------------------------
#
# Sayi uydurmada ikinci deneme olculdu ve ise yaradi: redler 6'dan
# 0'a dustu (kosu #69). Ayni kosuda PATEK bu kez BASKA bicimde
# dustu -- model `analysis:` kanalini sizdirdi ve hic nihai metin
# uretmedi. Mekanizma elimizdeydi; eksik olan bu arizanin da ayni
# kapidan gecmesiydi. PATEK bu yuzden hala kumulatif sayfada.
print('')
print('Kanal sizintisinda ikinci deneme')

_cop_cagri = []


def _taklit_cop(girdi, sistem):
    _cop_cagri.append(sistem)
    if len(_cop_cagri) == 1:
        return ('analysis:We need to produce up to analysis then final. '
                'Must obey rules: max 3 sentences.'), '@cf/sahte'
    return 'TÜFE %31,75 seviyesinde.', '@cf/sahte'


yorumcu._cf_cagir = _taklit_cop
_m3, _md3, _s3, _h3 = yorumcu.yorumla(_UZUN)
sina('kanal sizintisi sonrasi IKINCI deneme yapiliyor',
     len(_cop_cagri) == 2)
sina('ikinci deneme basariliysa metin doner', bool(_m3))
sina('ret sebebi kalmiyor', _s3 == '')
# GERI BILDIRIM GERCEKTEN GONDERILIYOR MU.
sina('ikinci yonerge kanal adlarini yasakliyor',
     len(_cop_cagri) == 2 and 'kanal adları' in _cop_cagri[1])
sina('ilk yonergede duzeltme YOK',
     'sızdırdın' not in _cop_cagri[0])

# SONSUZ DONGU OLMAMALI.
_cop_cagri.clear()


def _hep_cop(girdi, sistem):
    _cop_cagri.append(sistem)
    return 'analysis:yine ic monolog', '@cf/sahte'


yorumcu._cf_cagir = _hep_cop
_m4, _md4, _s4, _h4 = yorumcu.yorumla(_UZUN)
sina('ikinci deneme de sizdirirsa EN FAZLA iki cagri',
     len(_cop_cagri) == 2)
sina('ikinci deneme de sizdirirsa reddediliyor', _m4 == '')
sina('sebep cop cikti diyor', 'cop cikti' in _s4)
# --- ORTAK IKINCI DENEME: UC RET TURU DAHA -----------------------
#
# Olculdu (2026-10-01 sonrasi `ai_ret`, iki hat birlikte): yasak
# kalip 308, gelecek zaman kipi 14, cumle sayisi (bilanco defteri)
# 1. Ucu de KURAL IHLALI -- model soylenince duzeltebilir. Icerik
# sorunlari (baglam-uyusmazligi 935, politika faizi 172) BILEREK
# disarida: ikinci deneme yalnizca ikinci bir yanlis uretirdi.
print('')
print('Ortak ikinci deneme: yasak kalip / gelecek zaman / cumle')


def _iki_asamali(ilk_cikti):
    """Ilk cagri `ilk_cikti` doner, ikinci cagri temiz metin."""
    cagri = []

    def taklit(girdi, sistem):
        cagri.append(sistem)
        if len(cagri) == 1:
            return ilk_cikti, '@cf/sahte'
        return 'TÜFE %31,75 seviyesinde.', '@cf/sahte'

    yorumcu._cf_cagir = taklit
    return cagri, yorumcu.yorumla(_UZUN)


# 1. YASAK KALIP
_c, (_m5, _, _s5, _) = _iki_asamali('Hedef fiyat %31,75 seviyesinde.')
sina('yasak kalipta IKINCI deneme yapiliyor', len(_c) == 2)
sina('yasak kalipta ikinci deneme kurtariyor', bool(_m5) and _s5 == '')
sina('ikinci yonerge yasak ifadeyi ADIYLA soyluyor',
     len(_c) == 2 and 'yasak ifade' in _c[1])

# 2. GELECEK ZAMAN
_c, (_m6, _, _s6, _) = _iki_asamali(
    'TÜFE %31,75 seviyesinden daha da artacak.')
sina('gelecek zamanda IKINCI deneme yapiliyor', len(_c) == 2)
sina('gelecek zamanda ikinci deneme kurtariyor',
     bool(_m6) and _s6 == '')
sina('ikinci yonerge gelecek zamani ADIYLA soyluyor',
     len(_c) == 2 and 'gelecek zaman' in _c[1])

# 3. CUMLE SAYISI
_uzun_cikti = ' '.join(f'TÜFE %31,75 seviyesinde.' for _ in range(9))
_c, (_m7, _, _s7, _) = _iki_asamali(_uzun_cikti)
sina('cumle sinirinda IKINCI deneme yapiliyor', len(_c) == 2)
sina('cumle sinirinda ikinci deneme kurtariyor',
     bool(_m7) and _s7 == '')
sina('ikinci yonerge cumle sayisini soyluyor',
     len(_c) == 2 and 'cümle yazdın' in _c[1])

# SONSUZ DONGU OLMAMALI -- UC TURDE DE.
#
# `_iki_asamali` ikinci cagriyi hep basarili donduruyor, yani
# 'sinirsiz deneme' mutasyonunu YAKALAMIYOR: ikinci cagri zaten
# basariliysa ucuncu hic olmuyor. Olculdu -- mutasyon tam buradan
# kacti. Dogru senaryo, modelin HEP ayni kusuru tekrarlamasi.


def _hep_ayni(cikti):
    cagri = []

    def taklit(girdi, sistem):
        cagri.append(sistem)
        return cikti, '@cf/sahte'

    yorumcu._cf_cagir = taklit
    return cagri, yorumcu.yorumla(_UZUN)


for _ad, _cikti, _iz in (
        ('yasak kalip', 'Hedef fiyat %31,75 seviyesinde.',
         'yasak kalip'),
        ('gelecek zaman', 'TÜFE %31,75 seviyesinden artacak.',
         'gelecek zaman'),
        ('cumle sayisi',
         ' '.join('TÜFE %31,75 seviyesinde.' for _ in range(9)),
         'cumle')):
    _c2, (_mx, _, _sx, _) = _hep_ayni(_cikti)
    sina(f'{_ad}: ikinci deneme de duserse EN FAZLA iki cagri',
         len(_c2) == 2)
    sina(f'{_ad}: ikinci deneme de duserse REDDEDILIYOR', _mx == '')
    sina(f'{_ad}: sebep korunuyor', _iz in _sx)
# ICERIK SORUNLARI DENENMEMELI.
#
# `_duzeltme` bilinmeyen turde BOS doner; yani yanlis yazilmis bir
# anahtar, ikinci denemeyi AYNI soruyu tekrar sormaya cevirir --
# bir model cagrisi harcanir, hicbir sey degismez. Sessiz olurdu.
sina('bilinmeyen tur BOS duzeltme veriyor',
     yorumcu._duzeltme('zirva') == '')
sina('bos duzeltme ile yeniden denenmiyor (tablo eksiksiz)',
     all(yorumcu._duzeltme(t) for t in yorumcu._DUZELTME))

# TABLO ILE CAGRI YERLERI AYNI ANAHTARLARI KULLANMALI.
#
# Yanlis yazilmis bir anahtar hicbir yerde HATA VERMEZ: `_duzeltme`
# bos doner ve ikinci deneme sessizce ayni soruyu sorar. Olcut AST.
import ast as _ast          # noqa: E402
print("")
print("ARDISIK YINELENEN KELIME -- URETIM ANINDA ELENIYOR")
# OLCULDU (2026-11-12/13): tek bir sayfada "maliyet ve ve" olustu.
# `site/test_yinelenen_kelime.py` bunu dogru yakaladi ama o koruma
# URETIMDEN ONCE kosuyor: bozuk sayfa depoya girdiginde hat kendini
# onaramiyor ve dagitim KILITLENIYOR. 33 kosu kirmizi dondu.
#
# O ornegin sebebi ozet kirpmasiydi ve orada duzeltildi
# (`yayin._kisalt`). Ama ayni kusur modelin KENDI metninden de
# gelebilir; o zaman kirpma duzeltmesi hicbir sey yapmaz. Bu kapi
# tam o yolu kapatiyor: elenen metin depoya HIC girmiyor.
_ortam_kur(anthropic=False, cloudflare=True)
_yin_cagri = []


def _yin_taklit(girdi, sistem):
    _yin_cagri.append(sistem)
    if len(_yin_cagri) == 1:
        return "TÜFE %31,75 seviyesinde ve ve çekirdek sabit.", "@cf/sahte"
    return "TÜFE %31,75 seviyesinde, çekirdek sabit.", "@cf/sahte"


yorumcu._cf_cagir = _yin_taklit
_my, _mdl, _sby, _ham = yorumcu.yorumla(_UZUN)
sina("yineleme sonrasi IKINCI deneme yapiliyor", len(_yin_cagri) == 2)
sina("ikinci deneme temizse metin doner", bool(_my))
sina("ret sebebi kalmiyor", _sby == "")
sina("ikinci yonerge YINELENEN kelimeyi adiyla soyluyor",
     len(_yin_cagri) == 2 and '"ve"' in _yin_cagri[1])
sina("ilk yonergede duzeltme YOK",
     "REDDEDİLDİ" not in _yin_cagri[0])

# SONSUZ DONGU OLMAMALI: ikinci deneme de yinelerse RED.
_yin_cagri.clear()


def _hep_yineler(girdi, sistem):
    _yin_cagri.append(sistem)
    return "TÜFE %31,75 seviyesinde ve ve sabit.", "@cf/sahte"


yorumcu._cf_cagir = _hep_yineler
_my2, _m2d, _sby2, _h2 = yorumcu.yorumla(_UZUN)
sina("ikinci deneme de yinelerse EN FAZLA iki cagri",
     len(_yin_cagri) == 2)
sina("ikinci deneme de yinelerse reddediliyor", _my2 == "")
sina("ret sebebi kelimeyi adiyla soyluyor",
     _sby2.startswith("yinelenen kelime:") and "ve" in _sby2)

# TEK KAYNAK: yayin korumasi AYNI deseni kullanmali. Iki yerde
# ayri yazilmis bir desen sessizce ayrisir ve iki kapi FARKLI seyi
# elerdi.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "site"))
import test_yinelenen_kelime as _yk                 # noqa: E402

sina("yayin korumasi URETIM desenini kullaniyor",
     _yk.DESEN is yorumcu.YINELENEN_KELIME)

# ATILLIK KONTROLU: desen gercekten eliyor mu.
sina("desen ardisik tekrari buluyor",
     bool(yorumcu.YINELENEN_KELIME.search("maliyet ve ve vergi")))
sina("desen tek harfi tekrar saymiyor",
     not yorumcu.YINELENEN_KELIME.search("a a b"))
sina("desen mesru metni elemiyor",
     not yorumcu.YINELENEN_KELIME.search("maliyet ve vergi kalemleri"))

import inspect as _inspect  # noqa: E402
_kaynak = _inspect.getsource(yorumcu)
_agac = _ast.parse(_kaynak)
_kullanilan = set()
for _d in _ast.walk(_agac):
    if (isinstance(_d, _ast.Call)
            and isinstance(_d.func, _ast.Name)
            and _d.func.id == '_duzeltme'
            and _d.args
            and isinstance(_d.args[0], _ast.Constant)):
        _kullanilan.add(_d.args[0].value)
sina(f'her cagri tabloda tanimli ({sorted(_kullanilan)})',
     _kullanilan and _kullanilan <= set(yorumcu._DUZELTME))
sina('tabloda kullanilmayan anahtar yok',
     set(yorumcu._DUZELTME) <= _kullanilan)
yorumcu._cf_cagir = _asil_cf
yorumcu._anthropic_cagir = _asil_an
print("=" * 60)
if kaldi:
    print(f"{kaldi} TEST BASARISIZ")
    sys.exit(1)
print(f"TUM TESTLER GECTI ({gecti})")
