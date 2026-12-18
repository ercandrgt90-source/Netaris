"""veri_basligi: kaynagin "Actual X (Forecast Y, Previous Z)" kalibi.

Ornekler GERCEK kaynak basliklari (depodan, 2026-12-18). Olculen
kusurlar: olcek harfi dusuyordu ("181k" -> "181,00"), revizyon kuyrugu
onceki degeri dusuruyordu, sabit iki basamak sahte hassasiyetti, ceviri
artigi etiket basliga giriyordu.
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import veri_basligi as V  # noqa: E402

gecti = 0
kaldi = []


def es(ad, bulunan, beklenen):
    global gecti
    if bulunan == beklenen:
        gecti += 1
    else:
        kaldi.append(f"{ad}: {bulunan!r} != {beklenen!r}")


def tb(kaynak, ad="X"):
    v = V.coz(kaynak)
    return V.turkce_baslik(v, ad) if v else None


# OLCEK HARFI KORUNUYOR
es("bin", tb("US Initial Jobless Claims Actual 181k (Forecast 195k, "
             "Previous 193k)"),
   "X: 181 bin — beklenti 195 bin, önceki 193 bin")
es("milyon", tb("Swiss Trade Balance Actual 3M (Forecast -, Previous 4,089M)"),
   "X: 3 milyon — önceki 4.089 milyon")
es("milyar ve eksi",
   tb("Japanese Total Trade Balance Actual -1,216.6B (Forecast -602.05B, "
      "Previous -476.5B)"),
   "X: −1.216,6 milyar — beklenti −602,05 milyar, önceki −476,5 milyar")

# REVIZYON KUYRUGU ONCEKI DEGERI DUSURMUYOR; revize deger kullaniliyor
es("revizyon", tb("New Zealand Imports Actual 8.70B (Forecast -, "
                  "Previous 9.72B ,Revision 9.71B) "),
   "X: 8,7 milyar — önceki 9,71 milyar")
es("revised", tb("US Initial Jobless Claims Actual 181k (Forecast 195k, "
                 "Previous 193k, Revised 195K)"),
   "X: 181 bin — beklenti 195 bin, önceki 195 bin")

# HASSASIYET KAYNAKTAN: "45.7" -> "45,7", "2.6%" -> "%2,6"
es("hassasiyet", tb("NBNZ Own Activity Actual 45.7 (Forecast -, Previous 49.6)"),
   "X: 45,7 — önceki 49,6")
es("yuzde", tb("Japanese Core CPI YoY Actual 2.6% (Forecast 2.6%, "
               "Previous 2.2%)"),
   "X: %2,6 — beklenti %2,6, önceki %2,2")
es("eksi yuzde", tb("Italian Industrial Production MoM Actual -1.0% "
                    "(Forecast 0.3%)"),
   "X: −%1 — beklenti %0,3")
es("karisik hassasiyet",
   tb("US API Distillate Stock Change Actual 0.255M (Forecast -, "
      "Previous 5.3M)"),
   "X: 0,255 milyon — önceki 5,3 milyon")

# FARK CUMLESI: birim dogru, ic ice parantez yok
v = V.coz("NBNZ Own Activity Actual 45.7 (Forecast -, Previous 49.6)")
es("birimsiz fark", V.ozet(v),
   "Açıklanan değer 45,7. Önceki dönem 49,6; geriledi (3,9; birimsiz).")
v = V.coz("US Initial Jobless Claims Actual 181k (Forecast 195k, "
          "Previous 193k)")
es("olcekli fark", V.ozet(v),
   "Açıklanan değer 181 bin. Beklenti 195 bin; beklentinin altında "
   "(14 bin). Önceki dönem 193 bin; geriledi (12 bin).")

# DEGERLER KAYNAKTAKI GIBI -- `onem` farki bunlardan hesapliyor
es("deger olceklenmiyor", (v.gelen, v.beklenti, v.carpan), (181.0, 195.0, "bin"))

# CEVIRI ARTIGI ETIKET BASLIGA GIRMIYOR
es("etiket", tb("US Initial Jobless Claims Actual 181k (Forecast -, "
                "Previous 193k)", 'İlk işsizlik talepleri<g id="1"/>'),
   "İlk işsizlik talepleri: 181 bin — önceki 193 bin")

# ONARIM: kayitli baslik bugunku kurallarla; ad cevirisi korunuyor
es("onar",
   V.onar('İlk işsizlik talepleri<g id="1"/>: 181,00',
          "US Initial Jobless Claims Actual 181k (Forecast 195k, "
          "Previous 193k, Revised 195K)"),
   ("İlk işsizlik talepleri: 181 bin — beklenti 195 bin, önceki 195 bin",
    "Açıklanan değer 181 bin. Beklenti 195 bin; beklentinin altında "
    "(14 bin). Önceki dönem 195 bin; geriledi (14 bin)."))
es("veri basligi degilse onarim yok",
   V.onar("Fed faizi sabit tuttu", "Fed holds rates steady"), None)
es("ad ayrilamazsa onarim yok",
   V.onar("Başlık", "X Actual 5 (Forecast 4, Previous 3)"), None)

print(f"{gecti} gecti, {len(kaldi)} kaldi")
for k in kaldi:
    print("  X", k)
sys.exit(1 if kaldi else 0)
