"""Yayindaki ozetlerden oran yonu VERIYLE CELISEN cumlelerin silinmesi.

Olculdu (2026-12-18): yayindaki bilanco ozetlerinde oran yonu
iddialarinin defterle dogrulanabilenlerinin %41'i yanlisti (model
oranlarin onceki degerini hic gormemisti). Uretici duzeldi; bu onarici
yayindakileri temizliyor -- AG YOK, MODEL YOK.
"""

import pathlib
import sys

_BU = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(_BU), str(_BU / "kaynak"), str(_BU / "analiz")]
import bilanco_tazele as T  # noqa: E402
import yayin  # noqa: E402

hata = 0


def bak(kosul, mesaj):
    global hata
    if not kosul:
        hata += 1
        print("  HATA:", mesaj)


def sayfa(cumleler, ozet=None):
    govde = ("\n## Özet\n\n" + " ".join(cumleler) + "\n\n"
             "## Sektör içindeki konum\n\n| Oran | Şirket | Sektör medyanı |\n"
             "| --- | ---: | ---: |\n| Net kâr marjı | -%1,9 | %0,5 |\n"
             "| Borç / özkaynak | 0,44 | 0,04 |\n")
    oz = ozet if ozet is not None else yayin._kisalt(yayin._ozet_ayikla(govde))
    return ("---\nslug: x\nbaslik: X A.Ş. bilanço\nozet: " + oz
            + "\nkategori: Bilanço Analizi\nkod: X\n---\n" + govde)


S = {"net_marj": -1.86, "roe": -1.14, "borc_ozkaynak": 0.443}
O = {"net_marj": -23.19, "roe": -9.2, "borc_ozkaynak": 0.617}
DOGRU = "Hasılat %90,3 arttı ve X A.Ş. 2026 3. çeyrekte büyüdü."
YANLIS = "Borç/özkaynak oranı 0,44 seviyesine yükseldi."
KONUM = "Net kâr marjı -%1,9 ile sektör medyanının altında kaldı."

m = sayfa([DOGRU, YANLIS, KONUM])
y, s = T.oran_yonu_onar(m, S, O)
bak(len(s) == 1 and "yön yanlış" in s[0], f"tek yanlis cumle bulundu: {s}")
bak(YANLIS not in y, "yanlis cumle govdeden silindi")
bak(DOGRU in y and KONUM in y, "dogru ve yonsuz cumleler kaldi")
bak("3. çeyrekte" in y and "A.Ş. 2026" in y,
    "cumle bolucu '3. çeyrek' ve 'A.Ş. 2026'yi bolmedi")
_on = y.split("\n---\n")[0]
_gov = y.split("\n---\n", 1)[1]
bak("ozet: " + yayin._kisalt(yayin._ozet_ayikla(_gov)) in _on,
    "on bilgideki ozet YENI govdeden ayni islevle kuruldu")
bak(YANLIS not in _on, "yanlis cumle on bilgide de kalmadi")
bak("## Sektör içindeki konum" in y and y.count("## Özet") == 1,
    "diger bolumler yerinde")

# CUMLE BUTUN OLARAK gidiyor: "3. çeyrek" icindeki nokta cumle siniri
# sayilsaydi yalnizca bir PARCA silinir ve "2026 3." sarkardi.
y, s = T.oran_yonu_onar(sayfa([DOGRU, "X A.Ş. 2026 3. çeyrekte borç/özkaynak "
                                      "oranı 0,44 seviyesine yükseldi."]), S, O)
bak(s and "2026 3." not in y.split("## Özet")[1].split("##")[0]
    .replace(DOGRU, ""), "yanlis cumle PARCA degil BUTUN olarak silindi")

# DOGRULANAMAYAN iddia KALIR (onceki deger yok).
y, s = T.oran_yonu_onar(m, S, {})
bak(s == [] and y == m, "onceki deger yoksa dokunulmuyor")

# YUVARLAMA ALTINDAKI DEGISIM yon sayilmiyor (olculdu: HATSN 0,05->0,05).
y, s = T.oran_yonu_onar(sayfa([DOGRU, "Borç/özkaynak oranı 0,05'e düştü."]),
                        {"borc_ozkaynak": 0.052}, {"borc_ozkaynak": 0.049})
bak(s == [], "gosterim yuvarlamasi altindaki degisim kusur degil")

# BUTUN CUMLELER YANLISSA DOKUNULMUYOR (yorumsuz sayfa yayimlanmaz).
m2 = sayfa([YANLIS])
y, s = T.oran_yonu_onar(m2, S, O)
bak(y == m2 and s and s[0].startswith("HEPSI "),
    "tek cumle yanlissa sayfa aynen, sebep HEPSI")

# ON BILGI URETICIYLE KURULMAMISSA DOKUNULMUYOR (cumle ozette kalirdi).
m3 = sayfa([DOGRU, YANLIS], ozet="Elle yazilmis farkli bir ozet")
y, s = T.oran_yonu_onar(m3, S, O)
bak(y == m3 and s and s[0].startswith("ÖZET ALANI "),
    "ozet alani yeniden kurulamiyorsa sayfa aynen")

# KENDI ICINDE CELISEN GECIS veri olmadan da siliniyor.
y, s = T.oran_yonu_onar(sayfa([DOGRU, "Net kârın -%1,9'dan -%1,9'a "
                                      "gerilemesi dikkat çekti."]), {}, {})
bak(len(s) == 1 and "aynı değer" in s[0], "ayni degerden ayni degere silindi")

# DEFTER-SAYFA UYUMU: sayfa ile defter ayni donemi anlatmiyorsa yon
# dogrulanamaz (olculdu: AKSA sayfasi %7,1, defter 3,14).
_so = T.sayfa_oranlari(sayfa([DOGRU]))
bak(_so == {"net_marj": -1.9, "borc_ozkaynak": 0.44},
    f"sayfanin oran tablosu okundu: {_so}")
bak(T.defter_sayfayla_uyumlu(_so, S), "yuvarlama icinde: uyumlu")
bak(not T.defter_sayfayla_uyumlu(_so, {"net_marj": 3.14,
                                       "borc_ozkaynak": 0.44}),
    "bir oran farkli: uyumsuz")
bak(not T.defter_sayfayla_uyumlu({"net_marj": -1.9}, S),
    "tek ortak oran yetmiyor")

print(f"test_oran_yonu_onar: {'TUM TESTLER GECTI' if not hata else str(hata) + ' HATA'}")
sys.exit(1 if hata else 0)
