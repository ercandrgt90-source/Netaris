"""Defter yenilenince bayat kalan bilanco sayfasi (`bilanco_tazele --defter`).

OLCULDU (2026-12-23): son donem sayfalarinin 78/524'u oran tablosunda,
402/524'u herhangi bir tabloda guncel defterden farkliydi. Kaynak ayni
donemi sonradan revize ediyor; defterden ONCE uretilen sayfalar ise
enflasyona gore duzeltilmemis onceki yil verisiyle "reel" degisim
gosteriyordu (BIMAS hasilat %36,8, defter %5,4). `--onarim` kuyrugu
bunu goremiyor: sayfa kendi icinde tutarli, yalnizca butunuyle eski.

Korunan iddialar:
  * olcut ORTAK HUCRELERDE SAYI farki -- bicim farki sayilmaz;
  * ozetteki eski sayi ancak isaret, buyukluk ve medyana gore konum
    korunuyorsa yerinde yazilir; aksi halde CUMLE atilir;
  * hicbir cumle kalmazsa sayfa YAZILMAZ, model cagrisi YAPILMAZ,
    sayfa listelenir (onay bekler);
  * onarilan metin ilk uretimle AYNI suzgecten gecer;
  * gecis ag istegine cikmaz; iki is akisinda `--birim`den once kosar.
"""

from __future__ import annotations

import ast
import pathlib
import sys
import tempfile

_KOK = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(_KOK), str(_KOK / "kaynak"), str(_KOK / "analiz"),
                str(_KOK / "ai")]

import bilanco_tazele as T   # noqa: E402
import oranlar               # noqa: E402
import uret_bilanco_sayfa as U  # noqa: E402

GECTI, KALDI = 0, []


def esit(a, b, ad):
    global GECTI
    if a == b:
        GECTI += 1
        print(f"  gecti  {ad}")
    else:
        KALDI.append(ad)
        print(f"  KALDI  {ad}\n         beklenen {b!r}\n         bulunan  {a!r}")


# ------------------------------------------------------------ veri farki
_ESKI = """## Özet

Metin.

## 2026 3. çeyrek — bir yıl öncesine göre

| Kalem | Reel değişim |
| --- | ---: |
| Hasılat | %34,5 |
| Net borç | -%9,2 |

## Sektör içindeki konum

| Oran | Şirket | Sektör medyanı |
| --- | ---: | ---: |
| Brüt kâr marjı | %20,9 | %11,2 |
| Net borç / özkaynak | 5,28 | 0,00 |
"""
esit(T.veri_farki(_ESKI, _ESKI), {}, "ayni govde: fark yok")
esit(T.veri_farki(_ESKI, _ESKI + "\n## Yeni bölüm\n\n| A | 1,00 |\n"), {},
     "yalnizca bicim farki (yeni bolum) veri degisimi sayilmiyor")
_f = T.veri_farki(_ESKI, _ESKI.replace("| 5,28 |", "| 5,37 |"))
esit(_f, {"5,28": {("5,37", 1, 1, "")}}, "degisen hucre eski->yeni")
_f = T.veri_farki(_ESKI, _ESKI.replace("| %34,5 |", "| -%0,6 |"))
esit(next(iter(_f["34,5"]))[1:3], (1, -1), "isaret donusu kaydediliyor")
_f = T.veri_farki(_ESKI, _ESKI.replace("| %34,5 |", "| %3,7 |"))
esit(next(iter(_f["34,5"]))[3], "büyüklük değişti", "iki kattan buyuk degisim engelli")
_f = T.veri_farki(_ESKI, _ESKI.replace("| %11,2 |", "| %20,6 |"))
esit(next(iter(_f["11,2"]))[3], "medyanla aralık kapandı",
     "medyan sirkete yaklasti: 'çok üzerinde' yanlis kalir")
_f = T.veri_farki(_ESKI, _ESKI.replace("| %11,2 |", "| %21,5 |"))
esit(next(iter(_f["11,2"]))[3], "medyana göre konum değişti",
     "sirket medyanin altina dustu")
_f = T.veri_farki(_ESKI, _ESKI.replace("| %11,2 |", "| %12,0 |"))
esit(next(iter(_f["11,2"]))[3], "", "kucuk medyan kaymasi yazilabilir")
_T = "## Ölçümler\n\n| Kalem | Değer |\n| --- | ---: |\n| Hasılat | 120,00 milyar TL |\n"
_f = T.veri_farki(_T, _T.replace("120,00", "125,00"))
esit(_f, {"120,00": {("125,00", 1, 1, "")}},
     "TL tutari hucresi okunuyor (engel 'sayı okunamadı' degil)")

# ------------------------------------------------------- ozet onarimi
_GIRDI = "Net borç / özkaynak (kat): 5,37 (önceki dönem 4,10)\nHasılat reel değişim %33,0"
_y, _d, _a = T.bayat_ozet_onar(
    "Net borç/özkaynak oranı 5,28'e çıktı. Hasılat %34,5 arttı.",
    {"5,28": {("5,37", 1, 1, "")}, "34,5": {("33,0", 1, 1, "")}}, _GIRDI)
esit(_y, "Net borç/özkaynak oranı 5,37'ye çıktı. Hasılat %33,0 arttı.",
     "eski sayi yerinde, sayi eki yeniden uyumlu")
esit(_a, [], "hicbir cumle atilmadi")

_y, _d, _a = T.bayat_ozet_onar(
    "Hasılat %34,5 arttı. Net borç/özkaynak 5,28'e çıktı.",
    {"34,5": {("0,6", 1, -1, "")}, "5,28": {("5,37", 1, 1, "")}}, _GIRDI)
esit(_y, "Net borç/özkaynak 5,37'ye çıktı.", "isaret donen cumle atildi, digeri tasindi")
esit(_a[0].startswith("işaret döndü"), True, "atma sebebi isaret")

_y, _d, _a = T.bayat_ozet_onar("Hasılat %34,5 arttı.",
                               {"34,5": {("3,7", 1, 1, "büyüklük değişti")}}, _GIRDI)
esit((_y, _a[0].split(":")[0]), ("", "büyüklük değişti"),
     "buyuklugu degisen cumle atildi; hepsi giderse metin bos")

_y, _d, _a = T.bayat_ozet_onar(
    "Hasılat %73,1 arttı. Net borç/özkaynak 5,37 oldu.", {"9,9": {("1,0", 1, 1, "")}},
    _GIRDI)
esit(_y, "Net borç/özkaynak 5,37 oldu.",
     "yeni veride OLMAYAN sayi dogrulanamaz: cumle atildi (SASA bicimi)")

_y, _d, _a = T.bayat_ozet_onar(
    "Oran 5,28 oldu.", {"5,28": {("5,37", 1, 1, ""), ("4,90", 1, 1, "")}}, _GIRDI)
esit((_y, _a[0].startswith("belirsiz")), ("", True),
     "ayni eski sayi iki yeni degere gidiyor: belirsiz")

_y, _d, _a = T.bayat_ozet_onar(
    "Oran 4,10 oldu.", {"4,10": {("5,37", 1, 1, "")}}, _GIRDI)
esit(_a[0].startswith("belirsiz"), True,
     "eski sayi yeni veride baska anlamla da geciyor: belirsiz")

esit(T.bayat_ozet_onar("Metin %34,5.", {"34,5": {("33,0", 1, 1, "")}}, "")[0],
     "Metin %33,0.", "yeni girdi bos olsa da degisen hucre tasinir")

# ------------------------------------------------------- gonderme
_o = "Hasılat %34,5 arttı. Bu dinamikler kârı artırdı. Nakit %5,0 azaldı."
esit(T.gondermeyi_ayikla(_o, "Nakit %5,0 azaldı.")[0], "Nakit %5,0 azaldı.",
     "gonderme olmayan cumle kaldi")
esit(T.gondermeyi_ayikla(_o, "Bu dinamikler kârı artırdı. Nakit %5,0 azaldı.")[0],
     "Nakit %5,0 azaldı.", "oncesi atilan 'Bu ...' cumlesi atildi")
esit(T.gondermeyi_ayikla(_o, "Hasılat %33,0 arttı. Bu dinamikler kârı artırdı.")[0],
     "Hasılat %33,0 arttı. Bu dinamikler kârı artırdı.",
     "oncesi KALAN gonderme kaldi (sayi degismis olsa da)")


# --------------------------------------------- sayfa_tazele uctan uca
def _donem(etiket, hasilat, net_borc, ozkaynak=100.0):
    m = 1e9                                  # milyar TL olcegi
    return oranlar.Donem(
        etiket=etiket, hasilat=hasilat * m, brut_kar=hasilat * 0.31 * m,
        net_kar=hasilat * 0.05 * m, aktif_toplami=400.0 * m,
        ozkaynak=ozkaynak * m, donen_varliklar=150.0 * m,
        kisa_vadeli_yukumlulukler=100.0 * m, net_borc=net_borc * m)


def _sayfa(klasor, d, once, yorum):
    baglam = {"ORNEK": ("Sanayi", {}, {"brut_marj": 12.0}, 30,
                        "2026 3. çeyrek", "")}
    defter = {"ORNEK": {"unvan": "Örnek A.Ş.", "sektor_tr": "Sanayi"}}
    govde = U.govde_kur("ORNEK", "Örnek A.Ş.", "Sanayi", "2026 3. çeyrek",
                        d, U.uret_bilanco._oranlari(d), {"brut_marj": 12.0},
                        30, yorum, once=once, seri=[])
    p = pathlib.Path(klasor) / "2026-3-ceyrek-ornek.md"
    p.write_text("---\nkod: ORNEK\nkategori: Bilanço Analizi\n"
                 "donem: 2026 3. çeyrek\ntarih: 2026-11-11\n---\n\n" + govde,
                 encoding="utf-8")
    return p, baglam, defter


def _calistir(p, baglam, defter, d, once):
    asil = T.bilanco_ag.tablolardan_donem
    T.bilanco_ag.tablolardan_donem = lambda *a, **k: (d, once, [], [])
    T.bellegi_bosalt()
    try:
        return T.defterden_tazele(p, baglam, defter, kuru=True, tablolar={})
    finally:
        T.bilanco_ag.tablolardan_donem = asil


_once = _donem("önceki", 100.0, 40.0)
with tempfile.TemporaryDirectory() as _k:
    _d0 = _donem("simdi", 120.0, 60.0)
    _p, _b, _df = _sayfa(_k, _d0, _once,
                         "Hasılat %20,0 arttı. Net borç %20,0 yükseldi.")
    esit(_calistir(_p, _b, _df, _d0, _once), (False, ""),
         "veri ayni: sayfaya dokunulmuyor, sessiz")

    _d1 = _donem("simdi", 125.0, 60.0)      # hasilat revize: %20 -> %25
    _p, _b, _df = _sayfa(_k, _d0, _once, "Hasılat %20,0 arttı.")
    ok, not_ = _calistir(_p, _b, _df, _d1, _once)
    esit(ok, True, "revize veri: sayfa yeniden kuruluyor")
    esit(T.ONARIM["ORNEK"]["ozet"], "Hasılat %25,0 arttı.",
         "ozetteki eski degisim yeni veriye tasindi")

    _d2 = _donem("simdi", 90.0, 60.0)       # hasilat isaret dondu
    _p, _b, _df = _sayfa(_k, _d0, _once, "Hasılat %20,0 arttı.")
    ok, not_ = _calistir(_p, _b, _df, _d2, _once)
    esit((ok, not_.startswith("AI GEREKLİ"), "ORNEK" in T.AI_GEREKLI),
         (False, True, True),
         "her cumle atilirsa YAZILMIYOR, model cagrilmadan listeleniyor")
    esit(T.AI_PUAN.get("ORNEK"), 30.0,
         "AI listesindeki sayfanin reel sapmasi kaydediliyor (%20 -> -%10)")

# ------------------------------------------------- reel sapma ve sira
esit(T.reel_sapma(_ESKI, _ESKI.replace("| %34,5 |", "| %5,4 |")), 29.1,
     "hasilat reel degisimi 34,5 -> 5,4: 29,1 puan")
esit(T.reel_sapma(_ESKI, _ESKI.replace("| -%9,2 |", "| %300,0 |")), 0.0,
     "olcut hasilat satiri: oynak kalem siralamayi kurmuyor")
esit(T.reel_sapma(_ESKI.replace("| Hasılat |", "| Net faiz |"),
                  _ESKI.replace("| Hasılat |", "| Net faiz |")
                  .replace("| %34,5 |", "| %1,0 |")), 0.0,
     "hasilat satiri yoksa 0 (kuyrukta kalir, oncelik almaz)")
esit(T.reel_sapma(_ESKI.replace("| %11,2 |", "| %50,0 |"), _ESKI), 0.0,
     "yillik bolum disindaki hucre sayilmiyor")
esit(T.REEL_SAPMA_ESIGI, 10.0, "reel sapma esigi")

_kodlar = ["G", "E", "D", "A", "B", "C", "F"]
_kodlar.sort(key=lambda k: U.yeniden_sira_anahtari(
    k, {"F"}, {"E", "B"}, {"A": 5.0, "B": 40.0, "C": 300.0, "D": 0.0}, 10.0))
esit(_kodlar, ["F", "C", "B", "A", "D", "E", "G"],
     "sira: elle; reel sapmali (buyukten kucuge, acil one GECMEZ); "
     "defter kalani; eski kuyruk (acil once)")

with tempfile.TemporaryDirectory() as _k:
    _p, _b, _df = _sayfa(_k, _d0, _once, "Hasılat %20,0 arttı.")
    _asil = (T.U.SITE, T.baglam_kur, T.bilanco_defteri.oku,
             T.bilanco_ag.tablolardan_donem)
    try:
        T.U.SITE = pathlib.Path(_k)
        T.baglam_kur = lambda: (_b, _df, {})
        T.bilanco_defteri.oku = lambda *a, **k: {}
        T.bilanco_ag.tablolardan_donem = lambda *a, **k: (_d2, _once, [], [])
        _kuyruk = T.defter_ai_kuyrugu()
        _yazildi = _p.read_text(encoding="utf-8").count("%20,0")
    finally:
        (T.U.SITE, T.baglam_kur, T.bilanco_defteri.oku,
         T.bilanco_ag.tablolardan_donem) = _asil
    esit(_kuyruk, {("ORNEK", "2026 3. çeyrek"): 30.0},
         "defter_ai_kuyrugu: (KOD, donem) -> sapma, donem sayfadan")
    esit(_yazildi >= 1, True, "kuyruk cikarmak sayfaya YAZMIYOR (kuru)")

# Onarilabilir sayfa: kuyruk cikarirken YAZILMAMALI (gecis kuru).
with tempfile.TemporaryDirectory() as _k:
    _p, _b, _df = _sayfa(_k, _d0, _once, "Hasılat %20,0 arttı.")
    _ilk = _p.read_text(encoding="utf-8")
    _asil = (T.U.SITE, T.baglam_kur, T.bilanco_defteri.oku,
             T.bilanco_ag.tablolardan_donem, T.yayin.yaz_sektorel)
    _yazim = []
    try:
        T.U.SITE = pathlib.Path(_k)
        T.baglam_kur = lambda: (_b, _df, {})
        T.bilanco_defteri.oku = lambda *a, **k: {}
        T.bilanco_ag.tablolardan_donem = lambda *a, **k: (_d1, _once, [], [])
        # Yazici GERCEK site klasorune yaziyor: sinama onu yakalamali,
        # yoksa bozuk bir kod depoya sahte sayfa birakir (olculdu).
        T.yayin.yaz_sektorel = lambda *a, **k: _yazim.append(1)
        _kuyruk = T.defter_ai_kuyrugu()
    finally:
        (T.U.SITE, T.baglam_kur, T.bilanco_defteri.oku,
         T.bilanco_ag.tablolardan_donem, T.yayin.yaz_sektorel) = _asil
    esit((_kuyruk, _p.read_text(encoding="utf-8") == _ilk, _yazim),
         ({}, True, []),
         "kuralla onarilabilen sayfa kuyruga girmiyor ve YAZILMIYOR")

# ------------------------------------------------------- yapi
_kaynak = (_KOK / "bilanco_tazele.py").read_text(encoding="utf-8")
_agac = ast.parse(_kaynak)


def _fonk(ad):
    return next(n for n in ast.walk(_agac)
                if isinstance(n, ast.FunctionDef) and n.name == ad)


def _oznitelik_cagrilari(fonk, nesne):
    return {c.func.attr for c in ast.walk(fonk)
            if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)
            and isinstance(c.func.value, ast.Name) and c.func.value.id == nesne}


esit("ozet_suzgeci" in _oznitelik_cagrilari(_fonk("_sayfa_kur"), "U"), True,
     "onarilan ozet uretimle AYNI suzgecten geciyor")
esit("oran_yonu_kusuru" in _oznitelik_cagrilari(_fonk("_sayfa_kur"), "bilanco_yorum"),
     True, "onarilan ozette oran yonu denetleniyor")
esit("oku" in _oznitelik_cagrilari(_fonk("defter_gecisi"), "bilanco_defteri"), True,
     "gecis defteri ONCEDEN okuyor (okunamayan sirkette aga cikilmaz)")
esit("ara_ver" in _oznitelik_cagrilari(_fonk("defter_gecisi"), "bilanco_ag"), False,
     "gecis ag beklemesi yapmiyor (ag istegi yok)")
esit(_oznitelik_cagrilari(_fonk("defterden_tazele"), "bilanco_ag")
     & {"donem_getir", "ara_donem", "cek"}, set(),
     "defterden_tazele kaynaga ulasan arayuz cagirmiyor (saf turetme)")
esit("defterden_tazele" in {c.func.id for c in ast.walk(_fonk("defter_gecisi"))
                            if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)},
     True, "gecis defterden_tazele'yi kullaniyor, sayfa_tazele'yi degil")

# Defter okunamazsa donem_getir HIC cagrilmiyor.
with tempfile.TemporaryDirectory() as _k:
    _p, _b, _df = _sayfa(_k, _d0, _once, "Hasılat %20,0 arttı.")
    _asil = (T.U.SITE, T.baglam_kur, T.bilanco_defteri.oku, T.bilanco_ag.tablolardan_donem)
    _cagri = []
    try:
        T.U.SITE = pathlib.Path(_k)
        T.baglam_kur = lambda: (_b, _df, {})
        T.bilanco_defteri.oku = lambda *a, **k: None
        T.bilanco_ag.tablolardan_donem = lambda *a, **k: _cagri.append(1)
        _say = T.defter_gecisi(yaz=False)
    finally:
        (T.U.SITE, T.baglam_kur, T.bilanco_defteri.oku,
         T.bilanco_ag.tablolardan_donem) = _asil
    esit((_say["defter_yok"], _cagri), (1, []),
         "defteri okunamayan sirket atlaniyor, cekim yapilmiyor")

for _ia in ("bilanco.yml", "otomasyon.yml"):
    _y = (_KOK.parent / ".github" / "workflows" / _ia).read_text(encoding="utf-8")
    _i, _j = _y.find("bilanco_tazele.py --defter"), _y.find("bilanco_tazele.py --birim")
    esit(0 <= _i < _j, True, f"{_ia}: --defter adimi var ve --birim'den once")

# Uretim tarafi: kuyruk, sira, pencere, beklemesizlik.
_ukaynak = (_KOK / "uret_bilanco_sayfa.py").read_text(encoding="utf-8")
_uagac = ast.parse(_ukaynak)
_main = next(n for n in ast.walk(_uagac)
             if isinstance(n, ast.FunctionDef) and n.name == "main")
_adlar = {c.func.attr if isinstance(c.func, ast.Attribute) else
          getattr(c.func, "id", "") for c in ast.walk(_main)
          if isinstance(c, ast.Call)}
esit("defter_ai_kuyrugu" in _adlar, True,
     "yeniden uretim defter listesini kuyruga aliyor")
esit("yeniden_sira_anahtari" in _adlar, True, "kuyruk sira anahtariyla diziliyor")
esit(any(isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name)
         and n.target.id == "_yenilenecek" and isinstance(n.op, ast.BitOr)
         and "_defter_ai" in ast.dump(n.value) for n in ast.walk(_main)), True,
     "defter listesi yeniden uretilecekler kumesine ekleniyor (atlanmiyor)")
esit(any(isinstance(n, ast.Assign) and any(
         isinstance(h, ast.Name) and h.id == "_kota_bekleme_kalan"
         for h in n.targets)
         and isinstance(n.value, ast.Constant) and n.value.value == 0
         for n in ast.walk(_main)), True,
     "yeniden uretimde kota BEKLENMIYOR (gece yarisini asmasin)")
_dongu = next(n for n in ast.walk(_main) if isinstance(n, ast.For)
              and isinstance(n.iter, ast.Name) and n.iter.id == "kuyruk")
esit(any(isinstance(c, ast.Call) and getattr(c.func, "id", "")
         == "yeniden_uretim_saati_mi" for c in ast.walk(_dongu)), True,
     "pencere her sayfadan once yeniden soruluyor")
esit(U.YENIDEN_URETIM_UTC_SAATI, 22, "pencere 22:00 UTC'de aciliyor")

_y = (_KOK.parent / ".github" / "workflows" / "otomasyon.yml").read_text(encoding="utf-8")
_bas = _y.find("- name: Bilanço özetlerini yeniden üret")
_son = _y.find("- name:", _bas + 10)
_adim = _y[_bas:_son]
esit(_bas > _y.find("- name: Veri topla ve içerik üret") > 0, True,
     "otomasyon: yeniden uretim haber yorumlarindan SONRA")
esit(0 < _bas < _y.find("bilanco_tazele.py --defter"), True,
     "otomasyon: yeniden uretim --defter denetiminden ONCE")
esit(("uret_bilanco_sayfa.py --anlamsiz-yuzde" in _adim,
      "ANTHROPIC" in _adim, "NETARIS_AI_SAGLAYICI: cloudflare" in _adim,
      "continue-on-error: true" in _adim),
     (True, False, True, True),
     "otomasyon: adim yalnizca ucretsiz saglayiciyla, dusse de hatti durdurmuyor")

print()
if KALDI:
    print(f"{len(KALDI)} TEST KALDI, {GECTI} gecti")
    sys.exit(1)
print(f"TUM TESTLER GECTI ({GECTI})")
