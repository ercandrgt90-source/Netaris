"""Takvimde ACIKLANDI MI / NE CIKTI / SURPRIZ.

En kritik kural burada sinaniyor: aciklanmamis veri aciklanmis gibi
GOSTERILMEMELI. Takvimin tek isi ne zaman ne cikacagini soylemek;
uydurma bir "gerceklesen" o isi ters cevirir.
"""

from __future__ import annotations

import datetime as _dt
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import takvim_gerceklesen as T    # noqa: E402


class _Nesne:
    """Hattin gercekte koydugu bicim: sozluk DEGIL, nesne."""
    esik_kaynak = "beklenti"
    esik_deger = "3,1"


def test_surpriz_yonu():
    assert T.surpriz(3.4, 3.1)["yon"] == "ust"
    assert T.surpriz(2.8, 3.1)["yon"] == "alt"
    assert T.surpriz(3.1, 3.1)["yon"] == "tam"


def test_beklenti_yoksa_surpriz_yok():
    """Onceki degere gore 'surpriz' hesaplamak, olcutu degistirip
    ayni adi kullanmak olurdu."""
    assert T.surpriz(3.4, None) is None
    assert T.surpriz(None, 3.1) is None


def test_beklenti_nesne_de_olabilir_sozluk_de():
    """ASIL KUSUR buydu.

    Hat `beklenti`yi bir NESNE olarak koyuyor; `.get()` cagirmak
    AttributeError veriyordu. Cokme degil EKSIKLIK olarak
    gorunuyordu -- surpriz alani sessizce hic uretilmiyordu.
    """
    an = "2026-08-12T12:30:00+00:00"
    a = T.kutuya_ekle({"seri": "CPIAUCNS", "an": an, "beklenti": _Nesne()})
    b = T.kutuya_ekle({"seri": "CPIAUCNS", "an": an,
                       "beklenti": {"esik_kaynak": "beklenti",
                                    "esik_deger": "3,1"}})
    assert ("surpriz" in a) == ("surpriz" in b)


def test_esik_onceki_degerse_surpriz_yazilmiyor():
    """`esik_kaynak != 'beklenti'` ise konsensus YOK demek."""
    k = T.kutuya_ekle({"seri": "CPIAUCNS",
                       "an": "2026-08-12T12:30:00+00:00",
                       "beklenti": {"esik_kaynak": "onceki",
                                    "esik_deger": "3,1"}})
    assert "surpriz" not in k, k


def test_gelecek_yayin_aciklanmis_gorunmuyor():
    """EN KRITIK KURAL. Yarinki veri icin gozlem olamaz."""
    yarin = (_dt.datetime.now(_dt.timezone.utc)
             + _dt.timedelta(days=1)).isoformat()
    k = T.kutuya_ekle({"seri": "CPIAUCNS", "an": yarin, "beklenti": None})
    assert "gerceklesen" not in k, k


def test_cok_eski_yayina_yeni_gozlem_baglanmiyor():
    """Pencere disi gozlem o yayina sayilmamali.

    Genis pencere BIR SONRAKI donemin gozlemini yanlislikla bu
    yayina baglardi.
    """
    eski = "2020-01-01T12:30:00+00:00"
    k = T.kutuya_ekle({"seri": "CPIAUCNS", "an": eski, "beklenti": None})
    assert "gerceklesen" not in k, k


def test_bozuk_girdide_cokmuyor():
    """Takvimin tek kalemi bozuksa tamami dusmemeli."""
    assert T.kutuya_ekle({}) == {}
    assert "gerceklesen" not in T.kutuya_ekle({"seri": "X", "an": "bozuk"})
    assert "gerceklesen" not in T.kutuya_ekle({"seri": "", "an": "2026-01-01"})


def test_turkce_sayi_bicimi():
    """Ondalik ayraci VIRGUL -- sitenin kurali."""
    assert T._tr(3.3648) == "3,36"
    assert "," in T._tr(1234.5)


def test_gercek_depoda_temmuz_tufesi():
    """Asil depo: 12 Agustos yayini Temmuz TUFE'sini getirmeli."""
    k = T.kutuya_ekle({"seri": "CPIAUCNS",
                       "an": "2026-08-12T12:30:00+00:00",
                       "beklenti": _Nesne()})
    if "gerceklesen" not in k:
        return                     # depo yoksa test atlanir
    assert k["gerceklesen"]["donem"].startswith("2026-07")
    # `metin` ARTIK URETILMIYOR -- bicimlendirme sablondaki site
    # geneli `olcum` suzgecine tasindi. Eskiden `_tr` burada sayiyi
    # BIRIMSIZ basiyordu ve takvimde "29,00" gibi degerler cikiyordu;
    # ayni serinin yanindaki iki degeri ise "162 bin" ve "89 bin"di.
    #
    # Sinama artik SOZLESMEYI olcuyor: ham deger ve BIRIM var mi.
    assert isinstance(k["gerceklesen"]["deger"], float)
    assert "birim" in k["gerceklesen"], k["gerceklesen"]
    # Birim bos olabilir (her seride yazili degil) ama ALAN olmali:
    # eksik alan, sablonda sessizce bos basilmak demek.
    assert isinstance(k["gerceklesen"]["birim"], str)
    assert "metin" not in k["gerceklesen"], (
        "bicimlendirme tek yerde olmali -- sablondaki `olcum`")


def test_olcu_uyusmazsa_gerceklesen_basilmiyor():
    """Aylik konsensusun yanina yillik deger KONMAZ.

    OLCULDU (2026-12-16): takvim "ABD ÜFE -- beklenti −%0,1, önceki
    %0,3, AÇIKLANAN 5.744303361711701 %" yaziyordu: konsensus FF'nin
    "PPI m/m"i, gerceklesen depodaki YILLIK PPIFIS.

    POZITIF KONTROL DAHIL: ayni gozlem `kiyas=True` ile BASILMALI;
    yoksa kapi her seyi bastirdigi icin gecerdi.
    """
    import sqlite3
    b = sqlite3.connect(":memory:")
    b.row_factory = sqlite3.Row
    b.execute("CREATE TABLE gosterge (kod TEXT, tarih TEXT, deger REAL,"
              " birim TEXT, ad TEXT, kaynak TEXT, kayit_ani TEXT)")
    b.execute("INSERT INTO gosterge VALUES ('PPIFIS', '2026-11-01', 5.744,"
              " '%', 'ABD ÜFE', 'FRED', '2026-12-15 14:10:00')")
    an = "2026-12-15T13:30:00+00:00"
    uyusmaz = T.kutuya_ekle({"seri": "PPIFIS", "an": an, "kiyas": False}, b)
    uyusur = T.kutuya_ekle({"seri": "PPIFIS", "an": an, "kiyas": True}, b)
    assert "gerceklesen" not in uyusmaz, uyusmaz
    assert uyusur.get("gerceklesen", {}).get("deger") == 5.744, uyusur
    # AMA YAYIN ACIKLANDI. Olculdu (2026-12-17): ilk duzeltme erken
    # donuyordu; 15 Aralik UFE'si 17'sinde hala yaklasan gorunuyor ve
    # "su olursa" dallarini gosteriyordu.
    assert uyusmaz.get("aciklandi") is True, uyusmaz
    assert uyusmaz.get("olcu_farkli") is True, uyusmaz
    assert uyusur.get("aciklandi") is True and not uyusur.get("olcu_farkli")
    # Gozlem YOKSA hicbiri isaretlenmiyor -- yaklasan yayin yaklasan kalir.
    bos = T.kutuya_ekle({"seri": "PPIFIS", "an": "2026-12-20T13:30:00+00:00",
                         "kiyas": False}, b)
    assert "aciklandi" not in bos and "olcu_farkli" not in bos, bos


def test_tepki_birimi_ureticiyle_ayni():
    """Takvimdeki "BTC ortalama %X hareket etti" -- birim UCTAN UCA.

    OLCULDU (2026-12-16): "%33,52" yaziyordu; gercekte %0,34. Uretici
    (`emtia.degisim`) zaten YUZDE donduruyor, `insa._tepkiler` bir kez
    daha 100 ile carpiyordu.

    Olcut uretici ile tuketicinin AYNI ornek uzerinde ayni sayiyi
    vermesi: fiyat 100'den 101'e -> %1,0, 100,0 DEGIL.
    """
    import sqlite3
    kok = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(kok / "haber_botu"))
    sys.path.insert(0, str(kok / "haber_botu" / "kaynak"))
    import emtia                                          # noqa: E402
    import insa                                           # noqa: E402
    uretilen = emtia.degisim([(0, 100.0), (3600, 101.0)], 3600)
    assert abs(uretilen - 1.0) < 1e-9, uretilen
    b = sqlite3.connect(":memory:")
    b.execute("CREATE TABLE olay (id INTEGER PRIMARY KEY, tur TEXT)")
    b.execute("CREATE TABLE tepki (olay_id INTEGER, varlik TEXT,"
              " degisim REAL, pencere_sn INTEGER)")
    b.execute("CREATE TABLE varlik (kod TEXT, tur TEXT, seri_kodu TEXT)")
    b.execute("INSERT INTO olay VALUES (1, 'enflasyon')")
    b.execute("INSERT INTO tepki VALUES (1, 'BTC', ?, 3600)", (uretilen,))
    okunan = insa._tepkiler(b, "enflasyon")
    assert okunan, "tepki okunamadi -- sorgu ya da lisans suzgeci dustu"
    assert abs(okunan[0][1] - uretilen) < 1e-9, (
        f"tuketici {okunan[0][1]} okudu, uretici {uretilen} yazdi")


def test_gerceklesen_metni_sitenin_bicimiyle_ayni():
    """Uygulama ham kayan noktayi basiyordu: "5.744303361711701 %".

    `metin` sitenin `olcum` suzgecinin KENDISINDEN gelmeli -- ikinci
    bir bicimlendirici, ayni sayiyi iki yerde iki turlu gosterirdi.
    """
    kok = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(kok / "haber_botu"))
    import insa                                           # noqa: E402
    k = insa._gerceklesen_metni({"gerceklesen": {
        "deger": 4.0, "birim": "%", "donem": "2026-11-01"}})
    g = k["gerceklesen"]
    assert g["metin"] == insa.olcum_bicimi(4.0, "%"), g
    assert "." not in g["metin"] or "," in g["metin"], g
    assert g["donem_metin"] == "Kasım 2026", g
    h = insa._gerceklesen_metni({"gerceklesen": {
        "deger": 193000.0, "birim": "kişi", "donem": "2026-12-05"}})
    assert h["gerceklesen"]["donem_metin"] == "5 Aralık 2026", h
    # Gerceklesen yoksa kutu DEGISMEDEN doner.
    assert insa._gerceklesen_metni({"ad": "x"}) == {"ad": "x"}
    # Besleme metni TASIYOR.
    import mobil_besleme                                  # noqa: E402
    o = mobil_besleme.takvim_ogesi({
        "ad": "ABD işsizlik oranı", "an": "2026-12-05T13:30:00+00:00",
        "gerceklesen": g})
    assert o and o["gerceklesen"]["metin"] == g["metin"], o


def _depo(kod, deger, birim, kayit="2026-12-15 14:10:00"):
    import sqlite3
    b = sqlite3.connect(":memory:")
    b.row_factory = sqlite3.Row
    b.execute("CREATE TABLE gosterge (kod TEXT, tarih TEXT, deger REAL,"
              " birim TEXT, ad TEXT, kaynak TEXT, kayit_ani TEXT)")
    b.execute("INSERT INTO gosterge VALUES (?, '2026-11-01', ?, ?, 'x',"
              " 'FRED', ?)", (kod, deger, birim, kayit))
    return b


def test_bicimli_esikle_surpriz_uretiliyor():
    """ESIK URETICININ BICIMINDE, fikstur sozlugunde degil.

    Olculdu (2026-12-18): esik `beklenti.kaynak_bicimi` ile "−%0,1",
    "215 bin" diye bicimleniyor; surpriz `float()` ile okuyordu ve
    yuzdelik ya da "bin"li HER esikte sessizce uretilmiyordu. Eski
    sinamalar esigi "3,1" diye kurdugu icin bunu goremiyordu.
    """
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent
                           / "haber_botu"))
    from analiz import beklenti as BK
    an = "2026-12-15T13:30:00+00:00"
    for ham, deger, birim, yon, metin in (
        ("-0.1%", 0.1, "%", "ust", "0,2 puan"),
        ("0.3%", 0.3, "%", "tam", None),
        ("215K", 181000.0, "kişi", "alt", "34.000 kişi"),
    ):
        esik = BK.kaynak_bicimi(ham)
        k = T.kutuya_ekle({"seri": "S", "an": an, "kiyas": True,
                           "beklenti": {"esik_kaynak": "beklenti",
                                        "esik_deger": esik}},
                          _depo("S", deger, birim))
        assert k.get("surpriz", {}).get("yon") == yon, (esik, k)
        if metin:
            assert k["surpriz"]["metin"] == metin, (esik, k["surpriz"])


def test_olcek_farkli_esikte_surpriz_yok():
    """Kaynak "215K", depo bin cinsinden 181: bin katlik sahte surpriz."""
    k = T.kutuya_ekle({"seri": "S", "an": "2026-12-15T13:30:00+00:00",
                       "kiyas": True,
                       "beklenti": {"esik_kaynak": "beklenti",
                                    "esik_deger": "215 bin"}},
                      _depo("S", 181.0, "bin kişi"))
    assert k.get("aciklandi") and "surpriz" not in k, k


def test_metin_sayisi():
    for m, d in (("−%0,1", -0.1), ("%0,3", 0.3), ("215 bin", 215000.0),
                 ("52,3", 52.3), ("1.234,5", 1234.5), ("0.1", 0.1),
                 ("181 000", 181000.0), ("-0.1%", -0.1)):
        assert T.metin_sayisi(m) == d, (m, T.metin_sayisi(m))
    for m in ("", "abc", None, "yok"):
        assert T.metin_sayisi(m) is None, m


if __name__ == "__main__":
    n = 0
    for ad, f in sorted(globals().items()):
        if ad.startswith("test_"):
            f()
            n += 1
    print(f"{n} test gecti")
