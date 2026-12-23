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

# --- yon sozcugu: boyut/seviye bildiren komsular yon degil (2026-12-21) ---
for kelime in ("büyük", "büyüklüğü", "düşük", "gerilim", "çıkışı"):
    iddia(by._kelime_yonu(kelime) == 0, f"'{kelime}' yon sayilmiyor")
for kelime, y in (("büyümesi", 1), ("düşüşü", -1), ("geriledi", -1),
                  ("çıkması", 1), ("artış", 1)):
    iddia(by._kelime_yonu(kelime) == y, f"'{kelime}' yonu {y}")
for kelime in ("artmadığını", "iyileşmemiştir", "yükseltemediğini",
               "düşmemesini"):
    iddia(by._kelime_yonu(kelime) == 0 and by._olumsuz_yon(kelime),
          f"olumsuz '{kelime}' yon degil")
iddia(by._kalem_yonleri("yatırım harcamasının büyük ölçüde azalması")
      == [("yatirim_harcamasi", -1)], "RALYH: 'büyük ölçüde azalması' -1")
iddia(by._kalem_yonleri("net kârın artmadığını, faaliyet kârının arttığını")
      == [("faaliyet_kari", 1)], "olumsuz fiil kalemi yonsuz birakiyor")
iddia(by.celiskili_cumleler(
    "Faaliyet kârı ve FAVÖK büyük düşüşler (%91,9 ve %76,9) kaydetti.",
    {"faaliyet_kari": -91.9, "favok": -76.9}) == [],
    "ULUSE: dogru cumle atilmiyor")
iddia(by.celiskili_cumleler(
    "Hasılatın düşmesi brüt kârdaki bu büyük azalma ise faaliyet "
    "kârının düşüşüne yol açtı.") == [], "MAKTK: 'büyük azalma' artis degil")

# --- yan cumle: -ken butun cekimleriyle, parantez ici ara not ---
desa = ("Brüt kârın %1,7 artmasıyla marjın sabit kalması verimliliği "
        "gösterirken, FAVÖK'teki düşüş net kârın azalmasına yol açtı.")
iddia(by.celiskili_cumleler(desa) == [], "DESA: '-irken' yan cumleyi boluyor")
atakp = ("Bu durum FAVÖK'ün %24,0 düşmesine, ancak net kârın %66,3 "
         "artmasına yol açtı.")
iddia(by.celiskili_cumleler(atakp) == [], "ATAKP: 'ancak' karsitlik")
megmt = ("Brüt kârdaki artış FAVÖK'ün artmasına ve net kârın düşmesine "
         "(net kâr marjı sabit kalırken) neden oldu.")
iddia(len(by.celiskili_cumleler(megmt)) == 1,
      "MEGMT: parantezdeki -ken zinciri koparmiyor")
iddia(len(by.celiskili_cumleler(
    "Brüt kârın düşmesi FAVÖK'ün yükselmesine yol açtı.")) == 1,
    "gercek zit yon nedenselligi hala yakalaniyor")
iddia(by._YAN_CUMLE.split("dikkat çeken bir artış") == [
    "dikkat çeken bir artış"], "'çeken' yan cumle siniri degil")

# --- kar kalemine oran degeri yazilmis (VBTYZ, 2026-12-21) ---
vbtyz = "Net kâr ise -%23,2'den -%1,9'a yükseldi."
iddia(len(by.celiskili_cumleler(vbtyz)) == 1,
      "kalem adina yazilmis oran gecisi ataliyor")
metin, d = by.marj_etiketini_duzelt(vbtyz, {"net_marj": -1.93},
                                    {"net_marj": -23.24})
iddia(metin == "Net kâr marjı ise -%23,2'den -%1,9'a yükseldi." and d,
      "degerler marjla esitse etiket duzeliyor")
iddia(by.celiskili_cumleler(metin) == [], "duzeltilen cumle temiz")
metin, d = by.marj_etiketini_duzelt(vbtyz, {"net_marj": -5.0},
                                    {"net_marj": -23.2})
iddia(metin == vbtyz and not d, "deger marjla esit degilse dokunulmuyor")
metin, d = by.marj_etiketini_duzelt(vbtyz, {"net_marj": -1.9},
                                    {"net_marj": -20.0})
iddia(metin == vbtyz and not d, "ONCEKI deger marjla esit degilse de")
for ornek, beklenen in (
        ("net kârda keskin bir azalma (%9,67'den %3,96'ya)", "net kâr marjında"),
        ("Net kârın -%2,6'dan -%0,6'ya", "Net kâr marjının"),
        ("brüt kârı %20,0'den %25,0'e", "brüt kâr marjını")):
    a, b = [float(x.replace(",", ".")) for x in
            by.re.findall(r"-?\d+,\d+", ornek.replace("%", ""))]
    anahtar = "brut_marj" if ornek.lower().startswith("brüt") else "net_marj"
    metin, _ = by.marj_etiketini_duzelt(ornek, {anahtar: b}, {anahtar: a})
    iddia(beklenen in metin, f"ek cekimi: {beklenen}")
metin, d = by.marj_etiketini_duzelt(
    "faaliyet kârını da %0,03'den -%0,30'a çekti.", {}, {})
iddia(not d and by.celiskili_cumleler(metin),
      "faaliyet kari: marj girdide yok, onarilmiyor, ataliyor")
for temiz in ("Net kâr marjı %6,6'dan %3,6'ya düştü.",
              "Net kârlılık %6,6'dan %3,6'ya düştü.",
              "Net kâr %24,9 geriledi."):
    iddia(by.celiskili_cumleler(temiz) == [], f"temiz: {temiz}")
iddia(u.ozet_kusuru("## Özet\n\n" + vbtyz + "\n\n## Tablo\n"),
      "etiket kusurlu yayindaki ozet acil kuyruga giriyor")
iddia("bilanco_yorum.marj_etiketini_duzelt(" in kaynak
      and kaynak.index("marj_etiketini_duzelt(")
      < kaynak.index("celiskileri_ayikla("),
      "uretim yolu once onariyor sonra ayikliyor")
iddia("cümle atıldı -- {_a}\")" in kaynak, "gunluk cumleyi kesmiyor")

# --- yeniden uretim kota gununun sonunda (2026-12-21) ---
from datetime import datetime, timezone, timedelta  # noqa: E402
_utc = lambda h: datetime(2026, 12, 21, h, 23, tzinfo=timezone.utc)  # noqa
iddia(not u.yeniden_uretim_saati_mi(_utc(1), "cloudflare"),
      "01:23 UTC: kuyruk haber kotasini yemiyor")
iddia(not u.yeniden_uretim_saati_mi(_utc(17), "cloudflare"), "17 UTC: hayir")
iddia(not u.yeniden_uretim_saati_mi(_utc(21), "cloudflare"),
      "21 UTC (TR 24): aksam haberlerinin kotasi korunuyor")
iddia(u.yeniden_uretim_saati_mi(_utc(22), "cloudflare"), "22 UTC: evet")
iddia(u.yeniden_uretim_saati_mi(_utc(23), "cloudflare"), "23 UTC: evet")
iddia(not u.yeniden_uretim_saati_mi(_utc(0), "cloudflare"),
      "00 UTC: pencere kapali -- yeni gunun kotasi")
iddia(u.yeniden_uretim_saati_mi(
    datetime(2026, 12, 22, 1, 30, tzinfo=timezone(timedelta(hours=3))),
    "cloudflare") is True, "TR 01:30 = 22:30 UTC: saat UTC'ye cevriliyor")
iddia(u.yeniden_uretim_saati_mi(
    datetime(2026, 12, 22, 0, 30, tzinfo=timezone(timedelta(hours=3))),
    "cloudflare") is False, "TR 00:30 = 21:30 UTC: henuz degil")
iddia(u.yeniden_uretim_saati_mi(_utc(1), "cloudflare", once="VBTYZ"),
      "elle istenen kod saatten bagimsiz")
iddia(u.yeniden_uretim_saati_mi(_utc(1), "anthropic"),
      "kota paylasimi yoksa saatten bagimsiz")
_ana = kaynak[kaynak.index("def main"):]
iddia("yeniden_uretim_saati_mi(once=n.once)" in _ana
      and _ana.index("yeniden_uretim_saati_mi(") < _ana.index(
          "anlamsiz_yuzde_sayfalari()"),
      "ana akis kapiyi kuyruktan ONCE uyguluyor")

print(f"\n{'TAMAM' if not _kaldi else f'{_kaldi} KALDI'}")
sys.exit(1 if _kaldi else 0)
