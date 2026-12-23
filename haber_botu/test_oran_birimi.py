"""Bilanco ozetinde oran BIRIMI, ADI ve DEGERI -- tabloyla ayni mi.

OLCULDU (2026-12-22, yayindaki 831 ozet):
  * 393'unde kat oranı yuzdeyle: "cari oran %1,24'den %2,32'ye" (VBTYZ)
  * 26'sinda TL tutari yuzdeyle: "%0,54 milyar TL"
  * kar kalemine marj degeri: "Net kâr ise -%23,2'den -%1,9'a"
  * metin ilk yazildigi MEDYANI soyluyor, tablo tazelenmis (BASCM)
  * isaret dusmus: "brüt kâr marjının %37,5'e gerilemesi" (gercek -%37,5)

Ornekler yayindaki cumlelerden alindi; yanlis alarm vakalari da
(SMART, ISFIN, LIDFA, CCOLA, FENER) olculdu ve burada tutuluyor.

    python test_oran_birimi.py
"""

from __future__ import annotations

import ast
import pathlib
import re
import sys

_KOK = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(_KOK), str(_KOK / "kaynak"), str(_KOK / "analiz"),
                str(_KOK / "ai")]

import bilanco_yorum as B          # noqa: E402

KALDI: list[str] = []
GECTI = 0


def esit(bulunan, beklenen, ad):
    global GECTI
    if bulunan == beklenen:
        GECTI += 1
        print(f"  gecti  {ad}")
    else:
        KALDI.append(ad)
        print(f"  KALDI  {ad}\n         beklenen: {beklenen!r}\n"
              f"         bulunan : {bulunan!r}")


# ---------------------------------------------------------------- VBTYZ
VB = ("FAVÖK %49,5 düşmüş olmasına rağmen net borç %11,5 azalarak "
      "%0,54 milyar TL'ye inmiş ve cari oran %1,24'den %2,32'ye "
      "yükselmiş; bu durum likiditenin iyileştiğini gösteriyor.")
S = {"brut_marj": 23.8, "net_marj": -1.9, "roe": -1.1, "cari_oran": 2.32,
     "borc_ozkaynak": 0.44}
O = {"brut_marj": 26.55, "net_marj": -23.19, "roe": -9.2,
     "cari_oran": 1.2394, "borc_ozkaynak": 0.6166}
M = {"brut_marj": 20.6, "net_marj": 0.5, "roe": 1.6, "cari_oran": 1.29,
     "borc_ozkaynak": 0.04}

esit(bool(B.birim_kusuru(VB, S, O, M)), True, "VBTYZ: kusur goruluyor")
y, d = B.birim_duzelt(VB, S, O, M)
import turkce_yazim                 # noqa: E402
y = turkce_yazim.sayi_eki_duzelt(y)[0]
esit("0,54 milyar TL'ye" in y and "%0,54" not in y, True,
     "VBTYZ: TL tutarindan yuzde kalkti")
esit("cari oran 1,24'ten 2,32'ye" in y, True,
     "VBTYZ: kat orani yuzdesiz, ek okunusa uygun")
esit(B.birim_kusuru(y, S, O, M), "", "VBTYZ: duzeltilmis metin temiz")

# Marj adi: uretimdeki onarici ayni metni duzeltiyor.
y2, _ = B.marj_etiketini_duzelt(
    "Net kâr ise -%23,2'den -%1,9'a iyileşmiş.", S, O)
esit(y2.startswith("Net kâr marjı ise -%23,2'den"), True,
     "VBTYZ: 'Net kâr ise' -> 'Net kâr marjı ise'")

# ------------------------------------------------------------ ad: net borc
y, _ = B.birim_duzelt("Borç/özkaynak oranı -0,35 oldu; borç/özkaynak "
                      "da düştü. Net borç/özkaynak aynı.", S, O, M)
esit(y, "Net borç/özkaynak oranı -0,35 oldu; net borç/özkaynak da düştü. "
        "Net borç/özkaynak aynı.", "borç/özkaynak -> net borç/özkaynak")

# ------------------------------------------- dokunulmamasi gerekenler
_t = "Cari oranın %15,2 artması likiditeyi etkiledi."
esit(B.birim_duzelt(_t, S, O, M)[0], _t,
     "kat oraninin DEGISIM yuzdesi (1 ondalik) dokunulmuyor")
_t = "Brüt kâr marjı %23,8 ile sektör medyanı %20,6'nın üzerinde."
esit((B.birim_duzelt(_t, S, O, M)[0], B.birim_kusuru(_t, S, O, M)),
     (_t, ""), "dogru yuzde orani: dokunma, kusur yok")

# CCOLA: "net borcun" (ç -> c) pencereyi kesmeli.
_c = {"cari_oran": 1.22, "borc_ozkaynak": 0.11}
_t = ("Özkaynakların %44,4 artması borç/özkaynak oranını %0,11'e "
      "düşürürken net borcun %44,4 azalması cari oranı 1,22'ye yükseltti.")
y, _ = B.birim_duzelt(_t, _c, {}, {})
esit(("0,11'e" in y, "net borcun %44,4" in y, B.birim_kusuru(y, _c, {}, {})),
     (True, True, ""), "CCOLA: 'net borcun' yuzdesi orana yazilmiyor")

# ISFIN: "%69,7'lik net kâr marjının" sonraki orana ait.
_s = {"borc_ozkaynak": 6.58, "roe": 8.1}
_t = ("borç/özkaynak katsayısı sektör medyanının üzerinde konumlandı, aynı "
      "kaldıraç yapısı %69,7'lik net kâr marjının %8,1'lik özkaynak "
      "kârlılığına dönüşme biçimini belirliyor.")
esit(B.birim_kusuru(_t, _s, {}, {}), "",
     "ISFIN: \"%69,7'lik net kâr marjı\" onceki orana yazilmiyor")

# SMART: sira ile eslesen liste.
_s = {"net_marj": 53.4, "roe": 13.8, "cari_oran": 0.68}
_t = ("Net kâr marjı ve özkaynak kârlılığı da %53,4 ve %13,8 seviyelerine "
      "çıktı.")
esit(B.birim_kusuru(_t, _s, {"net_marj": 40.0, "roe": 9.0}, {}), "",
     "SMART: 'A ve B ... X ve Y' listesi kusur degil")

# LIDFA: medyan listesinde baska birimden medyan.
_s = {"roe": 9.8, "cari_oran": 1.22}
_m = {"roe": -1.3, "cari_oran": 4.05}
_t = ("özkaynak kârlılığı (%9,8) ile cari oranın (1,22) sektör "
      "medyanlarının (-%1,3 ve 4,05) üzerinde olmasına rağmen.")
esit(B.birim_kusuru(_t, _s, {}, _m), "", "LIDFA: medyan listesi kusur degil")

# Isaret SOZLE: "negatif %0,5", "%81,2 negatif".
_s = {"roe": -0.5, "net_marj": -81.2}
esit(B.birim_kusuru("Özkaynak kârlılığının negatif %0,5'e gerilemesi.",
                    _s, {"roe": 0.6}, {"roe": 0.7}), "",
     "isaret sozle: 'negatif %0,5' -0,5 sayiliyor")
esit(B.birim_kusuru("Net kâr marjı %81,2 negatif kaldı.",
                    _s, {"net_marj": -700.0}, {"net_marj": -0.6}), "",
     "isaret sozle: '%81,2 negatif' -81,2 sayiliyor")

# FENER: "%0,91 milyar," -- TL her tutarda yazilmiyor.
y, _ = B.birim_duzelt("sırasıyla %0,91 milyar, %1,48 milyar ve %1,43 "
                      "milyar TL'ye çıkması", {}, {}, {})
esit(y, "sırasıyla 0,91 milyar, 1,48 milyar ve 1,43 milyar TL'ye çıkması",
     "FENER: 'TL'siz milyar tutarindan da yuzde kalkiyor")

# --------------------------------------------------- gercek kusurlar
# ATEKS: isaret dusmus.
esit(bool(B.birim_kusuru(
    "Brüt kâr marjının %37,5'e kadar gerilemesine yol açtı.",
    {"brut_marj": -37.5}, {"brut_marj": 45.03}, {"brut_marj": 16.2})),
    True, "ATEKS: dusmus isaret kusur")
# SUMAS: medyan tazelendi ve KONUM DEGISTI -- duzeltilmiyor, kusur.
_t = "Brüt kâr marjı %15,0 seviyesinde sektör medyanının (%14,1) üzerindedir."
_s, _o, _m = {"brut_marj": 15.0}, {"brut_marj": 15.9}, {"brut_marj": 15.1}
esit((B.birim_duzelt(_t, _s, _o, _m)[0], bool(B.birim_kusuru(_t, _s, _o, _m))),
     (_t, True), "SUMAS: konumu degisen bayat medyan kusur, onarilmiyor")
# Konum TERSINE dondu ama aralik kapanmadi (14,0 -> 16,0; sirket 15,0):
# yalnizca konum kurali bunu tutuyor.
_t = "Brüt kâr marjı %15,0 ile sektör medyanı %14,0'ın üzerinde."
esit(B.birim_duzelt(_t, {"brut_marj": 15.0}, {}, {"brut_marj": 16.0})[0], _t,
     "konumu tersine donen medyan duzeltilmiyor")
# Konum ayni ama aralik yarisindan fazla kapandi (2,32 vs 1,29 -> 2,30):
# "çok üzerinde" artik yanlis olabilir.
_t = "Cari oran 2,32 ile sektör medyanı 1,29'un çok üzerinde."
esit(B.birim_duzelt(_t, {"cari_oran": 2.32}, {}, {"cari_oran": 2.30})[0], _t,
     "araligi kapanan medyan duzeltilmiyor")
# Bayat sirket degeri ama onceki doneme gore YON degisti: dokunma.
_t = "net borç/özkaynak oranı 0,81'e yükseldi."
esit(B.birim_duzelt(_t, {"borc_ozkaynak": 0.79}, {"borc_ozkaynak": 0.80},
                    {})[0], _t, "yonu degisen bayat deger duzeltilmiyor")
# Eski bicim sayfa: oran tablosu yok, deger dogrulanamaz -- birim yine
# kesin yanlis (iki ondalik = oran degeri).
y, _ = B.birim_duzelt("net borç/özkaynak oranı %0,25'e yükselmiş.", {}, {}, {})
esit(y, "net borç/özkaynak oranı 0,25'e yükselmiş.",
     "ALGYO: tablosuz sayfada da iki ondalikli kat orani yuzdesiz")
# Yalnizca TL tutari kusurlu metin.
esit(bool(B.birim_kusuru("Net borç %0,54 milyar TL'ye indi.", {}, {}, {})),
     True, "yalnizca TL tutari yuzdeli metin de kusur")
# BASCM: medyan tazelendi, konum ayni -- tablodaki degerle duzeliyor.
_t = ("net borç/özkaynak oranını 0,06 (sektör medyanı 0,19) seviyesine "
      "çekmiş.")
_s, _m = {"borc_ozkaynak": 0.06}, {"borc_ozkaynak": 0.20}
y, _ = B.birim_duzelt(_t, _s, {}, _m)
esit(("sektör medyanı 0,20" in y, B.birim_kusuru(y, _s, {}, _m)), (True, ""),
     "BASCM: konumu ayni bayat medyan tablodaki degerle duzeliyor")
# TAVHL: veri revize oldu (0,93 -> 0,94), yon ayni.
_t = "net borç/özkaynak oranı 0,93'e yükseldi."
_s, _o = {"borc_ozkaynak": 0.94}, {"borc_ozkaynak": 0.81}
y, _ = B.birim_duzelt(_t, _s, _o, {"borc_ozkaynak": 0.2})
esit(y, "net borç/özkaynak oranı 0,94'e yükseldi.",
     "TAVHL: bayat sirket degeri (yon ayni) tablodakiyle")
# Uydurma deger: hicbir bilinen degere yakin degil.
esit(bool(B.birim_kusuru("Cari oran 1,63'e yükseldi.", {"cari_oran": 0.89},
                         {"cari_oran": 1.18}, {"cari_oran": 1.24})), True,
     "CIMSA: tabloda olmayan deger kusur")

# Kume: yalnizca onceki degeri bilinen oranin degeri denetleniyor.
_t = "net borç/özkaynak oranı 0,37 (sektör medyanı 0,33) hafif yükseldi."
esit(B.birim_kusuru(_t, {"borc_ozkaynak": 0.38}, {"cari_oran": 0.7},
                    {"borc_ozkaynak": 0.33},
                    dogrula_deger=frozenset({"cari_oran"})), "",
     "FENER: onceki degeri bilinmeyen oranin degeri denetlenmiyor")

# --------------------------------------------- yayindaki sayfa onarimi
import bilanco_tazele as T          # noqa: E402
import uret_bilanco_sayfa as U      # noqa: E402
import yayin                        # noqa: E402

_oz = ("Hasılat %90,3 arttı. Cari oran %1,24'den %2,32'ye yükseldi. "
       "Brüt kâr marjının %37,5'e gerilemesine yol açtı.")
_govde = (f"\n{U.OZET_BASLIGI}\n\n{_oz}\n\n## Diğer\n\nmetin\n")
_sayfa = ("---\nslug: x\nozet: " + yayin._kisalt(yayin._ozet_ayikla(_govde))
          + "\nkategori: Bilanço Analizi\n---\n" + _govde)
y, du, at = T.birim_onar(_sayfa, {"cari_oran": 2.32, "brut_marj": -37.5},
                         {"cari_oran": 1.24}, {}, True)
esit(("1,24'ten 2,32'ye" in y, "%37,5" not in y, len(at)), (True, True, 1),
     "birim_onar: birim duzeliyor, isareti dusen cumle atiliyor")
_on = y.split("\n---\n", 1)[0]
esit("%1,24" not in _on and "1,24'ten" in _on, True,
     "birim_onar: on bilgideki ozet de duzeliyor")
y, du, at = T.birim_onar(
    _sayfa.replace("Hasılat %90,3 arttı. ", "").replace(
        "Cari oran %1,24'den %2,32'ye yükseldi. ", ""),
    {"brut_marj": -37.5}, {"brut_marj": 45.0}, {}, True)
esit(bool(at) and at[0].startswith("HEPSI "), True,
     "birim_onar: butun cumleler kusurluysa dokunmuyor (HEPSI)")

# Kapatilamayan kusur yeniden uretim kuyruguna giriyor.
_kaynak = (_KOK / "uret_bilanco_sayfa.py").read_text(encoding="utf-8")
_ozet_kusuru = _kaynak.split("def ozet_kusuru", 1)[1].split("\ndef ", 1)[0]
esit("birim_kalan_kusur" in _ozet_kusuru, True,
     "ozet_kusuru kapatilamayan birim kusurunu okuyor")

# ------------------------------------------------------ uretim yolu
_agac = ast.parse(_kaynak)
# Suzgec `ozet_suzgeci`de (iki tuketicisi var: uretim ve `bilanco_tazele
# --defter`); uretim yolu onu cagirmali, o da birim islevlerini.
_isle = next(n for n in ast.walk(_agac)
             if isinstance(n, ast.FunctionDef) and n.name == "sirket_isle")
_suz = next(n for n in ast.walk(_agac)
            if isinstance(n, ast.FunctionDef) and n.name == "ozet_suzgeci")
_cagri = {c.func.attr for c in ast.walk(_suz)
          if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)
          and isinstance(c.func.value, ast.Name)
          and c.func.value.id == "bilanco_yorum"}
esit({"birim_duzelt", "birim_kusuru"} <= _cagri, True,
     "uretim suzgeci birimi duzeltiyor ve tabloyla karsilastiriyor")
esit(any(isinstance(c, ast.Call) and isinstance(c.func, ast.Name)
         and c.func.id == "ozet_suzgeci" for c in ast.walk(_isle)), True,
     "uretim yolu (sirket_isle) ozet_suzgeci'ni cagiriyor")
esit("(kat)" in B.SISTEM and "(yüzde)" in B.SISTEM
     and "TL tutarlarının önüne yüzde" in B.SISTEM, True,
     "yonergede birim kurallari")

# ------------------------------------------------------ is akislari
for _ia in ("bilanco.yml", "otomasyon.yml"):
    _y = (_KOK.parent / ".github" / "workflows" / _ia).read_text(
        encoding="utf-8")
    esit("bilanco_tazele.py --birim" in _y, True,
         f"{_ia}: yayindaki ozetler birim gecisinden geciyor")

# YAYINDAKI ICERIGE CAKILI IDDIA YOK -- bilerek. Sinamalar uretimden
# ONCE kosuyor; onaricinin arkasinda kalan bir icerik iddiasi onu hic
# kosturmadan dagitimi kilitlerdi (bkz. "uretilen eseri denetleyen kapi
# sirasi"). Yayindaki durum `bilanco_tazele.py --birim --kuru-calis`
# ile olculuyor.

print()
if KALDI:
    print(f"{len(KALDI)} TEST KALDI, {GECTI} gecti")
    sys.exit(1)
print(f"TUM TESTLER GECTI ({GECTI})")
