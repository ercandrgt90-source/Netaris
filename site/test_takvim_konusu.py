"""Takvimin esledigi her seri bir KONUYA, her konu bir MEKANIZMAYA bagli.

Olculdu (2026-12-18): `yayin_takvimi` alti seriyi (ICSA, ADP, cekirdek
PCE, GSYH, perakende satis, TCMB faizi) esliyordu ama `insa.TAKVIM_KONUSU`
onlari tanimiyordu. Konu bos kalinca `beklenti.kur` dal uretmiyor,
`Beklenti.dolu` False donuyor ve kutu HIC kurulmuyor: depodaki
konsensus (ICSA icin 195K) takvime ne esik ne surpriz olarak cikti.
Hata yok, uyari yok -- kalem yalnizca eksik basiliyor.

Listeler URETICILERDEN okunuyor (eslemeler `yayin_takvimi`nden,
mekanizmalar `beklenti`den); elle kopya yok.
"""

import pathlib
import sys

_BU = pathlib.Path(__file__).resolve().parent
_BOT = _BU.parent / "haber_botu"
sys.path[:0] = [str(_BU), str(_BOT), str(_BOT / "kaynak"),
                str(_BOT / "analiz")]
import insa  # noqa: E402
import yayin_takvimi as Y  # noqa: E402
import beklenti as B  # noqa: E402

hata = 0


def bak(kosul, mesaj):
    global hata
    if not kosul:
        hata += 1
        print("  HATA:", mesaj)


esleme = ({k for _, k, _, _ in Y.BLS_ESLEME}
          | {k for _, _, k, _, _ in Y.FF_ESLEME}) - {""}
# Bos kod MESRU: "seri yok" demek (o yayini depoda izlemiyoruz); kutu
# zaten kurulmuyor ve takvim "izlemiyoruz" notunu basiyor.
bak(len(esleme) >= 5, f"esleme listesi okunamadi ({len(esleme)})")

konusuz = sorted(esleme - set(insa.TAKVIM_KONUSU))
bak(not konusuz, f"takvimin esledigi ama konusu olmayan seri: {konusuz}")

mekanizmasiz = sorted(k for k, (konu, _) in insa.TAKVIM_KONUSU.items()
                      if konu not in B.MEKANIZMA)
bak(not mekanizmasiz, f"konusunun mekanizmasi olmayan seri: {mekanizmasiz}")

# Olay turu tepki olcumunun anahtari; bos olabilir (o konuda olculmus
# tepki yok) ama doluysa bilinen bir tur olmali.
turler = set(insa.ONCELIKLI_SERI)
bilinmeyen = sorted(k for k, (_, tur) in insa.TAKVIM_KONUSU.items()
                    if tur and tur not in turler)
bak(not bilinmeyen, f"bilinmeyen olay turu: {bilinmeyen}")

# UCTAN UCA: olculen olay. ICSA konsensusla kurulunca kutu DOLU ve
# ters seri oldugu icin YUKSEK basvuru "soğuma" dalinda.
konu, _ = insa.TAKVIM_KONUSU.get("ICSA", ("", ""))
k = B.kur("ICSA", "ABD haftalık işsizlik başvuruları", konu,
          181000.0, "kişi", "2026-12-12", esik_metin="195K",
          kaynak_onceki="193K")
bak(k.dolu, "ICSA konsensuslu kutu DOLU olmali")
ust = [d for d in k.dallar if d.yon == "ustunde"]
bak(ust and "soğuma" in ust[0].mekanizma,
    "ICSA beklentinin ustunde gelirse 'soğuma' dali (ters seri)")

# SABLON: ACIKLANMIS AMA YONU BILINMEYEN KALEMDE BOS KUTU YOK.
#
# Konu eklenince RSAFS'in kutusu doldu; o seri "olcu farkli"
# (konsensus aylik degisim, depo yillik) yani aciklaninca surpriz
# yonu YOK. Dal filtresi iki dali da eliyordu ve "Bu sonuç ne anlama
# geliyor?" acilinca bos kaliyordu.
from jinja2 import Environment, FileSystemLoader  # noqa: E402

_ort = Environment(loader=FileSystemLoader(str(_BU / "sablonlar")),
                   trim_blocks=True, lstrip_blocks=True)
_ort.filters["gun"] = lambda x: x
_mak = _ort.get_template("_takvim.html").module.takvim_listesi
_rs = B.kur("RSAFS", "ABD perakende satışlar", "Büyüme", 1.0, "%",
            "2026-11-01", esik_metin="0.4%", kaynak_onceki="0.2%")
bak(_rs.dolu, "RSAFS kutusu DOLU olmali")


def _kalem(**ek):
    k = {"ad": "ABD perakende satışlar", "ulke": "ABD", "onem": 2,
         "kesin": True, "gun": "16.12", "saat": "16:30", "an": "",
         "seri": "RSAFS", "kaynak": "ForexFactory", "beklenti": _rs}
    k.update(ek)
    return k


_h = str(_mak([_kalem(aciklandi=True, olcu_farkli=True)]))
bak("takvim-dallar" not in _h,
    "aciklanmis + yonsuz kalemde dal kutusu BASILMAMALI")
_h = str(_mak([_kalem(aciklandi=True, surpriz={"yon": "ust",
                                              "metin": "%0,2"})]))
bak(_h.count('class="takvim-dal takvim-dal-ustunde"') == 1
    and "takvim-dal-altinda" not in _h,
    "aciklanmis + yon ust: yalnizca ustunde dali")
_h = str(_mak([_kalem()]))
bak(_h.count('class="takvim-dal ') == 2 and "Ne olursa ne olur?" in _h,
    "aciklanmamis kalem iki dali da gosteriyor")

print(f"test_takvim_konusu: {'GECTI' if not hata else str(hata) + ' HATA'}"
      f" ({len(esleme)} esleme)")
sys.exit(1 if hata else 0)
