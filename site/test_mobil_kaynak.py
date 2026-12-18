# -*- coding: utf-8 -*-
"""UYGULAMA KAYNAGI KURALLARINI CI'IN BULDUGU DESENDEN KOSTURUR.

BU DOSYA NEDEN VAR
------------------
Gercek sinama `mobil/kaynak-sinamasi.mjs`. Orada yazildi cunku
sinanan sey uygulamanin KENDI kaynagi (TypeScript/JSX) ve kurallar
o metne bakiyor.

CI sinamalari su iki desenle buluyor:

    find haber_botu site -name "test_*.py"
    find haber_botu site -name "test_*.js"

`.mjs` uzantili ve `mobil/` altindaki bir dosya IKISINE DE girmiyor.
Bu dosya o bosluğu kapatiyor -- `site/test_mobil_sozlesme.py` ile
AYNI desen; o dosya zaten 2026-10-18'den beri sozlesme sinamasini
bu yoldan kosturuyor.

NEDEN AKISA AYRI BIR ADIM EKLENMEDI
-----------------------------------
Bir ara akisa "Uygulama kaynagi kurallara uyuyor mu" diye ayri bir
adim eklenmisti. Yanlisti: ayni karari iki yerde almak bu depoda
UC KEZ kosu dusurdu (iki liste ayrisinca). Sarmalayici deseni zaten
vardi; ikinci bir yol acmak yerine ona uyuluyor.

URETILEN DOSYALARA BAKMIYOR
--------------------------
Sozlesme sinamasinin aksine bu sinama uretilen dosyalari okumuyor,
yalnizca uygulama kaynagina bakiyor. Uretimden ONCE, normal sinama
adiminda kosmasi DOGRU: kaynak kusuru icerik uretilmeden once
bilinmeli.

BU DOSYADA BUYUK HARFLI "C-I-K-T-I" GECMIYOR -- bilerek.
`cikti_sinamalari.py` uretim sonrasi kosturacagi sinamalari
KAYNAKTAKI yol izine gore seciyor ve o izlerden biri tam o kelime.
Ilk yazimda aciklama yorumunda gectigi icin dosya o kumeye DE
giriyordu; yani yorum "girmiyor" derken dosya giriyordu. Zararsiz
bir cift kosuydu (secicinin kendi belgesi de boyle diyor) ama
yorumun iddiasi yanlisti -- bu depoda ayri bir kusur sinifi.

NODE YOKSA ATLANMIYOR, DUSUYOR
------------------------------
Sessizce atlamak, kurallari denetlenmemis bir dagitim demek olurdu.
CI'da Node kurulu ("Node kur" adimi).
"""

from __future__ import annotations

import pathlib
import re
import shutil
import subprocess
import sys

KOK = pathlib.Path(__file__).resolve().parent.parent
SINAMA = KOK / "mobil" / "kaynak-sinamasi.mjs"


def main() -> int:
    if not SINAMA.is_file():
        print(f"DUSTU  kaynak sinamasi bulunamadi: {SINAMA}")
        return 1

    dugum = shutil.which("node")
    if not dugum:
        print("DUSTU  node bulunamadi -- uygulama kaynagi DENETLENMEDI.")
        return 1

    k = subprocess.run([dugum, str(SINAMA)], cwd=str(KOK),
                       capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if k.returncode != 0:
        print((k.stdout or "") + (k.stderr or ""))
        return 1
    # Gecen kosuda yalnizca son satir basiliyor: takim ciktisi
    # okunabilir kalsin.
    satirlar = [x for x in (k.stdout or "").splitlines() if x.strip()]
    print(satirlar[-1] if satirlar else "TUM KAYNAK SINAMALARI GECTI")

    # KAPININ KENDISI DE SINANIYOR -- OLCULDU (2026-11-19, M12).
    #
    # `kaynak-sinamasi.mjs` icindeki bir kurali "her zaman gecer"
    # hale getiren mutasyon KACTI: kurali tutan hicbir sey yoktu.
    # Ayni bosluk `sozlesme-sinamasi.mjs` icin daha once gorulmus ve
    # `test_mobil_besleme.py` beslemeyi BOZUP kirmizi donmesini
    # bekleyerek kapatilmisti. Ayni desen burada.
    #
    # Agac KOPYALANIP bozuluyor; gercek kaynak hic degismiyor.
    if _yer_tutucu_kodlar_kapsaniyor_mu():
        return 1
    if _varlik_turleri_etiketli_mi():
        return 1
    return _kapi_gercekten_eliyor_mu(dugum)


def _varlik_turleri_etiketli_mi() -> int:
    """`graf_tohum.VARLIKLAR`daki her turun uygulamada etiketi var mi.

    OLCULDU (2026-12-16, gercek tarayici): varlik detayi "ulke" yaziyordu;
    liste ekrani 11 turun 6'sini ham basiyordu. Tablo elle tutuluyor ve
    tohuma yeni tur eklendiginde sessizce eskiyordu.

    Olcut TOHUMUN KENDISI -- yerel cikti degil (cikti bayat ya da hic
    olmayabilir; CI'da sinamalar uretimden once kosuyor).
    """
    sys.path.insert(0, str(KOK / "haber_botu"))
    from analiz import graf_tohum  # noqa: E402
    turler = {v[1] for v in graf_tohum.VARLIKLAR}
    kaynak = (KOK / "mobil" / "src" / "varlik-tur.ts").read_text(
        encoding="utf-8")
    m = re.search(r"TUR_ADI[^=]*=\s*\{([^}]*)\}", kaynak)
    if not m:
        print("DUSTU  mobil/src/varlik-tur.ts icinde TUR_ADI bulunamadi")
        return 1
    tablo = set(re.findall(r"^\s*(\w+)\s*:", m.group(1), re.M))
    if len(turler) < 5:
        print(f"DUSTU  tohumdan tur okunamadi: {sorted(turler)}")
        return 1
    eksik = sorted(turler - tablo)
    if eksik:
        print("DUSTU  varlik turu etiketsiz (uygulamada ham anahtar "
              f"gorunur): {', '.join(eksik)}")
        return 1
    # HAM BASAN EKRAN KALMADI MI: `Etiket metin={...tur}` turAdi'sz.
    ham = []
    for p in (KOK / "mobil" / "app").rglob("*.tsx"):
        for s in p.read_text(encoding="utf-8").splitlines():
            if re.search(r"Etiket metin=\{[\w.!?]*\.tur\}", s):
                ham.append(p.relative_to(KOK).as_posix())
    if ham:
        print(f"DUSTU  turAdi'sz tur etiketi: {', '.join(sorted(set(ham)))}")
        return 1
    print(f"gecti  varlik turleri etiketli ({len(turler)} tur)")

    # BAG TURLERI: uygulamanin tablosu SITENIN SABLONUYLA birebir ayni.
    # Iki tablo var ve bu depoda ayrisan iki tablo birkac kez yasandi;
    # karar sablonda, uygulama onu tasiyor.
    sablon = (KOK / "site" / "sablonlar" / "varlik.html").read_text(
        encoding="utf-8")
    ms = re.search(r"set tur_ad = \{(.*?)\}", sablon, re.S)
    mb = re.search(r"BAG_TUR_ADI[^=]*=\s*\{([^}]*)\}", kaynak)
    if not ms or not mb:
        print("DUSTU  bag turu tablosu bulunamadi (sablon ya da uygulama)")
        return 1
    s_tablo = dict(re.findall(r'"(\w+)":\s*"([^"]+)"', ms.group(1)))
    u_tablo = dict(re.findall(r'^\s*(\w+):\s*"([^"]+)"', mb.group(1), re.M))
    if s_tablo != u_tablo:
        fark = sorted(set(s_tablo.items()) ^ set(u_tablo.items()))
        print(f"DUSTU  bag turu tablosu sitenin sablonundan AYRISTI: {fark}")
        return 1
    bag_turleri = {b[2] for b in graf_tohum.BAGLAR}
    eksik = sorted(bag_turleri - set(u_tablo))
    if eksik:
        print(f"DUSTU  bag turu etiketsiz: {', '.join(eksik)}")
        return 1
    if "{b.tur}" in (KOK / "mobil" / "app" / "varlik" / "[kod].tsx").read_text(
            encoding="utf-8"):
        print("DUSTU  varlik detayi bag turunu HAM basiyor ({b.tur})")
        return 1
    print(f"gecti  bag turleri sablonla ayni ({len(u_tablo)} tur)")
    return 0


#: Ureticinin SABIT yazdigi kod: `kod="OLAY"` ya da `kod: str = "MAKRO"`.
_SABIT_KOD = re.compile(r'\bkod(?:\s*:\s*str)?\s*=\s*"([A-Z]+)"')
_UYG_LISTE = re.compile(r"YER_TUTUCU_KODLAR\s*=\s*\[([^\]]*)\]")


def _yer_tutucu_kodlar_kapsaniyor_mu() -> int:
    """Uygulamanin yer tutucu listesi ureticilerin SABIT kodlarini kapsiyor mu.

    OLCULDU (2026-12-16, gercek tarayici): analiz ekrani olay
    analizlerinde "Piyasa tepkisi: ... (OLAY) · 2026-12-16" yaziyordu.
    Uygulamanin listesi MAKRO ve YORUM'u biliyordu; `uret_olay.py`
    "OLAY", `uret_uye_yazi.py` "UYE" yaziyordu. Liste elle tutuldugu
    icin her yeni uretec onu sessizce eskitiyordu.

    Olcut KAYNAKTAN turetiliyor: `haber_botu` altindaki sinama disi her
    dosyada sabit bir kod atamasi. Yeni bir uretec sabit kod yazarsa
    bu sinama kirmizi yanar.
    """
    kodlar = {}
    for p in sorted((KOK / "haber_botu").rglob("*.py")):
        if p.name.startswith("test_"):
            continue
        for m in _SABIT_KOD.finditer(p.read_text(encoding="utf-8")):
            kodlar.setdefault(m.group(1), p.relative_to(KOK).as_posix())
    # Liste `src/analiz-satir.ts`de -- detay ekrani ve liste karti
    # ayni islevi kullaniyor.
    ekran = (KOK / "mobil" / "src" / "analiz-satir.ts").read_text(
        encoding="utf-8")
    m = _UYG_LISTE.search(ekran)
    if not m:
        print("DUSTU  analiz-satir.ts icinde YER_TUTUCU_KODLAR bulunamadi")
        return 1
    liste = set(re.findall(r'"([A-Z]+)"', m.group(1)))
    # TURETMENIN KENDISI DE SINANIYOR: tarama hic kod bulamazsa kural
    # bos kume uzerinde gecerdi.
    if not {"OLAY", "MAKRO"} <= set(kodlar):
        print(f"DUSTU  uretec taramasi bilinen kodlari bulamadi: {sorted(kodlar)}")
        return 1
    eksik = {k: y for k, y in kodlar.items() if k not in liste}
    if eksik:
        print("DUSTU  uygulamanin yer tutucu listesinde eksik kod "
              "(alt satirda parantez icinde gorunur):")
        for k, y in sorted(eksik.items()):
            print(f"         {k}  <- {y}")
        return 1
    print(f"gecti  yer tutucu kodlar kapsaniyor ({len(kodlar)}: "
          f"{', '.join(sorted(kodlar))})")
    return 0


#: Bozma senaryolari: (ad, eski, yeni). Her biri AYRI bir kurali
#: hedefliyor -- biri otuyor diye otekiler bedava gecmesin.
#: Bozma senaryolari: (yol, ad, eski, yeni).
#:
#: YOL DEMETIN PARCASI OLDU. Once yalnizca `src/bilesen.tsx`
#: bozuluyordu; ikinci bir dosyanin kurallari eklendiginde o
#: kurallarin KAPISI sinanmamis kalirdi -- "kapiyi sinayan
#: sinama" tek dosyaya yaziliydi. Bu depoda yazili kusur
#: sinifi: kanitlanmis desen yayilmamis.
_BOZMALAR = (
    ("src/bilesen.tsx", "Amblem `Image` kullanirsa",
     "  if (!kod || !renk) return null;",
     "  if (!kod || !renk) return null;\n  const _s = Image;"),
    ("src/bilesen.tsx", "Amblem eksik-veri korumasi kalkarsa",
     "  if (!kod || !renk) return null;",
     "  if (true) { /* koruma yok */ }"),
    ("src/bilesen.tsx", "Amblem SVG yolunu gorsel kaynagi yaparsa",
     "  if (!kod || !renk) return null;",
     '  if (!kod || !renk) return null;\n'
     '  const _s = api.varlikAdresi("/statik/amblem/x.svg");'),
    # BILANCO SERISI KALEM SECICISI.
    #
    # Olculdu (2026-12-16): besleme donem basina bes kalem
    # tasiyor, ekran yalnizca hasilati gosteriyordu -- 8.586
    # degerin 6.653'u (%77) cekilip hicbir yerde
    # gorunmuyordu. Bu bozmalar kurallarin GERCEKTEN
    # eledigini tutuyor.
    ("app/bilanco/[kod].tsx", "Tablo sabit alana donerse",
     "s.metin?.[secili]", 's.metin?.["hasilat"]'),
    ("app/bilanco/[kod].tsx", "Kivilcim sabit alandan cizilirse",
     ".map((s) => s[secili])", '.map((s) => s["hasilat"])'),
    # Olculdu (2026-12-16): bos donem diziden atilinca vurgu
    # tablonun bos yazdigi son donem yerine bir oncekine dusuyordu.
    # Olculdu (2026-12-16): takvim "5.744303361711701 %" basiyordu.
    ("app/takvim.tsx", "Takvim gerceklesen degeri ham basarsa",
     "{o.gerceklesen.metin || gerceklesenYedek(o.gerceklesen)}",
     "{o.gerceklesen.deger}"),
    # Olculdu (2026-12-17): aciklanmis yayin iki dali birden gosteriyordu.
    ("app/takvim.tsx", "Aciklanmis yayin butun dallari gosterirse",
     "{dallar.map((dal, j) => (", "{o.dallar.map((dal, j) => ("),
    # Olculdu (2026-12-18): ECB karari ertesi gun yaklasan gibi duruyordu.
    # Olculdu (2026-12-18): olcum dal blogundaydi, aciklanmis UFE'de yoktu.
    ("app/takvim.tsx", "Olcum yine dal bloguna girerse",
     """                      ))}
                    </View>
                  ) : null}
""", """                      ))}
"""),
    ("app/takvim.tsx", "Saati gecen kalem isaretsiz kalirsa",
     "{!o.aciklandi && saatiGecti(o.an) ? (", "{false ? ("),
    # Olculdu (2026-12-16): senaryo karti "2026-08-06" basiyordu.
    ("app/(sekmeler)/senaryolar.tsx", "Senaryo tarihi ham ISO basarsa",
     "tarihTR(item.yayin.slice(0, 10))", "item.yayin.slice(0, 10)"),
    ("app/bilanco/[kod].tsx", "Kivilcim bos donemi diziden atarsa",
     '.map((x) => (typeof x === "number" && Number.isFinite(x) ? x : null));',
     '.filter((x): x is number => typeof x === "number");'),
    ("app/bilanco/[kod].tsx",
     "Secenekler `olcumler`den turetilirse",
     "v?.seri_alanlari?.length", "v?.olcumler?.length"),
    ("app/bilanco/[kod].tsx",
     "Kutu yine cizim uzunluguna baglanirsa",
     "alanlar.length > 0 && seri.length > 0",
     "cizim.length >= 3"),
    ("app/bilanco/[kod].tsx", "Dokunma hedefi 44 altina duserse",
     "    minHeight: 44,\n    minWidth: 44,",
     "    minWidth: 44,"),
    ("app/bilanco/[kod].tsx", "Erisilebilir ad kalkarsa",
     "accessibilityLabel={`${a.ad} serisini göster`}", ""),
    # SECILI DURUMU: olculdu (2026-12-16), rol "button" iken
    # `aria-selected` DOM a HIC yazilmiyordu -- secili kalemin
    # tek isareti RENKTI. react-native-web duz `aria-selected`
    # propunu okuyor ve o oznitelik `role="button"` uzerinde
    # zaten gecersiz ARIA.
    ("app/bilanco/[kod].tsx", "Rol tab yerine button olursa",
     'accessibilityRole="tab"', 'accessibilityRole="button"'),
    ("app/bilanco/[kod].tsx", "`aria-selected` kalkarsa",
     "aria-selected={acik}", ""),
    ("app/bilanco/[kod].tsx", "Sarmalayici tablist olmazsa",
     'accessibilityRole="tablist"', 'accessibilityRole="none"'),
    # OLCUM ARACININ KOR NOKTASI. Olculdu: secici
    # genisletilmeden arac bes sekmeyi HIC gormuyordu --
    # "toplam 1" deyip "0 kucuk hedef" yaziyordu.
    ("erisim_olcumu.mjs", "Olcum araci tab rolunu sorgulamazsa",
     '[role="button"], [role="link"], [role="tab"], [role="switch"],',
     '[role="button"], [role="link"], [role="switch"],'),
)


def _kapi_gercekten_eliyor_mu(dugum: str) -> int:
    import tempfile                                     # noqa: PLC0415

    kaynak = KOK / "mobil"
    # HER BOZMANIN KENDI DOSYASI. Eksik dosya SESSIZCE
    # atlanamaz: atlanirsa o dosyanin kurallari
    # sinanmamis kalir ve sinama yine yesil doner.
    yollar = sorted({b[0] for b in _BOZMALAR})
    asillar = {}
    for _y in yollar:
        _h = kaynak / _y
        if not _h.is_file():
            print(f"DUSTU  {_y} yok -- kapi sinanamadi")
            return 1
        asillar[_y] = _h.read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as gec:
        kopya = pathlib.Path(gec) / "mobil"
        kopya.mkdir()
        for ad in ("src", "app"):
            if (kaynak / ad).is_dir():
                shutil.copytree(kaynak / ad, kopya / ad)
        shutil.copy2(kaynak / "package.json", kopya / "package.json")
        # OLCUM ARACI DA KOPYALANIYOR: kurallardan biri onun
        # secicisine bakiyor (uygulamanin kullandigi her rol
        # sorgulanmali) ve dosya olmadan o kural sinanamaz.
        for _ek in ("erisim_olcumu.mjs",):
            if (kaynak / _ek).is_file():
                shutil.copy2(kaynak / _ek, kopya / _ek)

        def kos() -> int:
            return subprocess.run(
                [dugum, str(SINAMA), "--kok", str(kopya)], cwd=str(KOK),
                capture_output=True, text=True,
                encoding="utf-8", errors="replace").returncode

        # ATILLIK: bozulmamis KOPYA gecmeli. Gecmezse asagidaki
        # "bozunca kirmizi" iddialari hicbir sey olcmez -- kopya
        # zaten kirmiziydi demektir.
        if kos() != 0:
            print("DUSTU  bozulmamis kopya KIRMIZI -- kapi sinanamadi")
            return 1
        for yol, ad, eski, yeni in _BOZMALAR:
            asil = asillar[yol]
            if eski not in asil:
                print(f"DUSTU  bozma deseni yok: {ad} ({yol})")
                return 1
            kop = kopya / yol
            kop.write_text(asil.replace(eski, yeni, 1),
                           encoding="utf-8")
            if kos() == 0:
                print(f"DUSTU  kapi ELEMEDI: {ad} ({yol})")
                return 1
            kop.write_text(asil, encoding="utf-8")
    print(f"  kapi {len(_BOZMALAR)} bozma senaryosunda da KIRMIZI dondu")
    return 0


if __name__ == "__main__":
    sys.exit(main())
