"""Bilanco: karsilastirilamaz degisim ve celiskili yon cumleleri.

OLCULDU (2026-12-20, yayindaki iki sayfa):
  VBTYZ 2026 3. ceyrek -- tablo "Faaliyet kârı %7018,0", ozet "brüt
    kârdaki bu artış ise faaliyet kârının %7018 artmasına ve FAVÖK'ün
    %49,5 düşmesine yol açtı".
  OSTIM 2026 3. ceyrek -- ozet "Faaliyet kârının sıfıra yükselmesi ve
    FAVÖK'in %0,01'e çıkması" (faaliyet kari 0,00 milyar TL).

Calistirma:  python haber_botu/test_bilanco_karsilastirilamaz.py
"""

from __future__ import annotations

import pathlib
import sys
from types import SimpleNamespace as NS

_KOK = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(_KOK), str(_KOK / "kaynak"), str(_KOK / "analiz"),
                str(_KOK / "ai")]

import bilanco_yorum as by  # noqa: E402
import uret_bilanco_sayfa as u  # noqa: E402

_kaldi = 0


def iddia(kosul: bool, aciklama: str) -> None:
    global _kaldi
    print(("  gecti  " if kosul else "  KALDI  ") + aciklama)
    if not kosul:
        _kaldi += 1


M = 1e9
# --- esik ---
iddia(u.karsilastirilamaz_mi(0.12 * M, 0.0017 * M), "%7018 karsilastirilamaz")
iddia(not u.karsilastirilamaz_mi(1.9 * M, 1.0 * M), "%90 karsilastirilabilir")
iddia(u.karsilastirilamaz_mi(0.0004 * M, 0.05 * M), "sifira yakin bugun")
iddia(u.karsilastirilamaz_mi(0.3 * M, 0.004 * M), "sifira yakin taban")
iddia(not u.karsilastirilamaz_mi(10.5 * M, 1.0 * M), "%950 hala sayi")
iddia(u.karsilastirilamaz_mi(11.5 * M, 1.0 * M), "%1050 karsilastirilamaz")
iddia(not u.karsilastirilamaz_mi(None, 1.0 * M), "eksik deger kural disi")
iddia(u.degisim_haritasi(NS(faaliyet_kari=0.12 * M),
                         NS(faaliyet_kari=0.0017 * M))["faaliyet_kari"]
      is None, "modele giden harita yuzde vermiyor")

# --- tablo ve model girdisi ayni karari veriyor ---
simdi = NS(hasilat=0.74 * M, faaliyet_kari=0.12 * M, favok=0.13 * M)
once = NS(hasilat=0.39 * M, faaliyet_kari=0.0017 * M, favok=0.26 * M)
k = u.karsilastirilamaz_kalemler(simdi, once)
iddia(k == frozenset({"faaliyet_kari"}), "kalem kumesi yalnizca faaliyet kari")
g = by.girdi_kur("VBTYZ", "VBT", "Bilişim", "2026 3. çeyrek", simdi, once,
                 degisimler=u.degisim_haritasi(simdi, once),
                 karsilastirilamaz=k)
iddia("Faaliyet kârı: önceki dönemle karşılaştırılamaz" in g,
      "model girdisi karsilastirilamaz diyor")
iddia("7018" not in g and "0,12 milyar" not in g.split("Faaliyet kârı")[1][:60],
      "model girdisinde ne yuzde ne seviye var")
iddia("reel değişim %89" in g or "reel değişim %90" in g,
      "normal kalem yuzdesini koruyor")
govde = u.govde_kur("VBTYZ", "VBT", "Bilişim", "2026 3. çeyrek", simdi, {},
                    {}, 0, "Özet cümlesi.", once=once)
iddia("| Faaliyet kârı | karşılaştırılamaz |" in govde,
      "tabloda karsilastirilamaz satiri")
iddia("%7018" not in govde, "tabloda dort haneli yuzde yok")

# --- celiskili cumleler ---
VBTYZ = ("Hasılatın %90,3 artması brüt kârı %70,3 yükselterek brüt kâr "
         "marjını %23,8 seviyesine taşıdı; brüt kârdaki bu artış ise faaliyet "
         "kârının %7018 artmasına ve FAVÖK'ün %49,5 düşmesine yol açtı. "
         "Özkaynak %23,2 arttı.")
kalan, atilan = by.celiskileri_ayikla(VBTYZ, {"favok": -49.5})
iddia(len(atilan) == 1 and kalan == "Özkaynak %23,2 arttı.",
      "VBTYZ nedensellik cumlesi atiliyor, digeri kaliyor")
iddia(by.celiskili_cumleler(
    "Faaliyet kârının sıfıra yükselmesi dikkat çekti.", {},
    frozenset({"faaliyet_kari"})) != [],
    "OSTIM: karsilastirilamaz kaleme yon iddiasi atiliyor")
iddia(by.celiskili_cumleler("Net kâr %12 arttı.", {"net_kar": -12.0}) != [],
      "veriye ters yon atiliyor")
iddia(by.celiskili_cumleler(
    "Brüt kâr artışına rağmen faaliyet kârı %42,7 düşerek geriledi.",
    {"faaliyet_kari": -42.7}) == [], "ragmen karsitligi korunuyor")
iddia(by.celiskili_cumleler(
    "Hasılatın artmasına karşın finansman giderinin artması net kârın "
    "düşmesine yol açtı.", {"net_kar": -20.0}) == [],
    "gider artisi -> kar dususu mesru nedensellik")
iddia(by.celiskili_cumleler(
    "Hasılatın %6,2 düşmesi faaliyet kârının gerilemesine yol açarken, "
    "brüt kârın %19,0 artması marjı yükseltti.", {}) == [],
    "-ken ile ayrilan iki zincir karistirilmiyor")

# CI'da olculen yanlis alarmlar (2026-12-20, ilk kosu).
iddia(by.celiskili_cumleler(
    "Özkaynak %23,2 artışı ve cari oran yükselişi, borç/özkaynak "
    "oranının 0,44'e düşmesiyle birlikte gerçekleşti.",
    {"ozkaynak": 23.2}) == [],
    "borç/özkaynak orani ozkaynak kalemi sayilmiyor")
iddia(by.celiskili_cumleler(
    "Özkaynak getirisi %11,8'den %4,0'a geriledi.", {"ozkaynak": 24.7})
      == [], "özkaynak getirisi (ROE) kalem sayilmiyor")
iddia(by.celiskili_cumleler(
    "Faaliyet nakit akışının önceki dönemle karşılaştırılamaz olması, "
    "yatırım harcamasının azalmasıyla birlikte görüldü.", {},
    frozenset({"faaliyet_nakit_akisi"})) == [],
    "model 'karşılaştırılamaz' yazinca yon iddiasi sayilmiyor")

# --- yayindaki eski sayfa olcutu ---
eski = ("## Özet\n\nbrüt kârdaki bu artış ise faaliyet kârının %7018 "
        "artmasına yol açtı.\n\n## Tablo\n\n| Faaliyet kârı | %7018,0 |\n")
iddia(u.karsilastirilamaz_izi(eski) and u.ozet_kusuru(eski),
      "eski sayfa yeniden uretim kuyruguna giriyor")
temiz = "## Özet\n\nHasılat %12 arttı.\n\n| Hasılat | %12,0 |\n"
iddia(not u.karsilastirilamaz_izi(temiz), "temiz sayfa kuyruga girmiyor")
iddia(u.karsilastirilamaz_izi("| Yatırım harcaması | %10.813,1 |"),
      "binlik ayracli yuzde de yakalaniyor")

# --- yonerge kurali modele soyluyor ---
iddia("karşılaştırılamaz" in by.SISTEM, "yonerge karsilastirilamaz kurali")

# --- akis: uretim cagrisi ayiklamayi ve kumeyi kullaniyor ---
kaynak = (_KOK / "uret_bilanco_sayfa.py").read_text(encoding="utf-8")
iddia("bilanco_yorum.celiskileri_ayikla(" in kaynak,
      "uretim yolu celiski ayiklamasini cagiriyor")
iddia("karsilastirilamaz=karsilastirilamaz_kalemler(d, once)" in kaynak,
      "uretim yolu kalem kumesini modele veriyor")

print(f"\n{'TAMAM' if not _kaldi else f'{_kaldi} KALDI'}")
sys.exit(1 if _kaldi else 0)
