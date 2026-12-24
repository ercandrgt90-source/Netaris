"""GitHub Actions is akislarinin sinamalari.

NEDEN BU DOSYA VAR
------------------
Is akislari sitenin CALISMASINI saglayan kod ama hicbir testi yoktu.
Kirildiklarinda kimse gormuyor: bir cron yanlis yazilirsa is
BASARISIZ OLMUYOR, sadece hic kosmuyor -- ve kosmayan bir is hicbir
yerde kirmizi gorunmez.

Bu sinif hatalarin ucu bu depoda GERCEKTEN yasandi:

  * `0 6 * 3,5,8,11 *` "uc ayda bir" sanildi. Gercekte "bildirim
    aylarinin HER GUNU" demek. Ayda ~1550 dakika yedi ve kotayi
    bitirdi; kota bitince BUTUN isler durdu, haber akisi dahil.
  * Cron'da gun-of-month ve gun-of-week BIRLIKTE verilince VEYA gibi
    davraniyor -- beklenmedik gunlerde kosuyor.
  * Es zamanlilik grubu bir sure ortakti; kuyruktaki bilanco kosusu
    her yeni haber kosusunda iptal ediliyordu ("Canceling since a
    higher priority waiting request exists"). Ayrildi ama
    `otomasyon.yml`in aciklamasi ESKI HALI anlatmaya devam etti --
    yani dogru yapilandirmayi yanlis anlatan bir not.

DEPO HERKESE ACIK (2026-08-27)
------------------------------
Bunun test acisindan iki sonucu var:

  1. Actions GUNLUKLERI de herkese acik. Gizli deger yazdiran bir
     adim, sirri dunyaya yayinlar.
  2. `pull_request` tetikleyicisi olsaydi, herhangi biri catal
     depodan istek acip is akisini kendi kodyla kosturabilirdi.

Ikisi de su an dogru; test ONLARI KORUYOR.

Calistirma:  python test_isakisi.py
"""

from __future__ import annotations

import pathlib
import re
import os as _os
import shutil as _shutil
import sys

_gecti = 0
_kaldi = 0


def dogru(aciklama: str, kosul) -> None:
    global _gecti, _kaldi
    if kosul:
        _gecti += 1
        print(f"  gecti  {aciklama}")
    else:
        _kaldi += 1
        print(f"  KALDI  {aciklama}")


KOK = pathlib.Path(__file__).resolve().parent.parent
AKIS = KOK / ".github" / "workflows"

try:
    import yaml
except ImportError:
    print("pyyaml yok -- is akisi testleri ATLANDI")
    sys.exit(0)

dosyalar = sorted(AKIS.glob("*.yml"))
dogru("is akisi dosyalari bulundu", len(dosyalar) >= 2)

cozulen = {}
for p in dosyalar:
    try:
        # `on:` YAML'de True olarak cozuluyor (Norway problemi).
        cozulen[p.name] = yaml.safe_load(p.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        dogru(f"{p.name} gecerli YAML", False)
        print(f"         {e}")
for ad, d in cozulen.items():
    dogru(f"{ad} gecerli YAML", d is not None)


def tetik(d: dict) -> dict:
    return d.get(True) or d.get("on") or {}


def cronlar(d: dict) -> list[str]:
    z = tetik(d).get("schedule") or []
    return [x.get("cron", "") for x in z if isinstance(x, dict)]


# --------------------------------------------------------------------
# 1. CATAL ISTEGI GIZLI DEGERE ULASAMAMALI.
#    Depo herkese acik: `pull_request` tetikleyicisi, herhangi birinin
#    kendi kodunu bizim sirlarimizla kosturmasi demek olurdu.
# --------------------------------------------------------------------
for ad, d in cozulen.items():
    dogru(f"{ad} pull_request ile tetiklenmiyor",
          "pull_request" not in tetik(d)
          and "pull_request_target" not in tetik(d))

# --------------------------------------------------------------------
# 2. GIZLI DEGER GUNLUGE YAZILMAMALI.
#    Gunlukler herkese acik. `secrets.X` yalnizca `env:` altinda
#    gecmeli; `echo`/`run` icinde gecmesi sizdirma riskidir.
# --------------------------------------------------------------------
SIR = re.compile(r"secrets[.][A-Z_]+")
for p in dosyalar:
    kotu = []
    for i, satir in enumerate(p.read_text(encoding="utf-8").split("\n"), 1):
        s = satir.strip()
        if not SIR.search(s):
            continue
        # `AD: ${{ secrets.X }}` bicimi guvenli -- ortam degiskeni.
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*:\s*[$][{][{]", s):
            continue
        kotu.append(f"{i}: {s[:60]}")
    dogru(f"{p.name} gizli degeri yalnizca env olarak gecirıyor", not kotu)
    for x in kotu:
        print(f"         {x}")

# --------------------------------------------------------------------
# 3. CRON'DA GUN-OF-MONTH VE GUN-OF-WEEK BIRLIKTE VERILMEMELI.
#
#    Cron'da ikisi de belirtilirse VEYA gibi davranir: "ayin 1'i VEYA
#    pazartesi". Beklenen ise VE'dir ve aradaki fark sessizdir --
#    is kosar, sadece yanlis gunlerde.
# --------------------------------------------------------------------
for ad, d in cozulen.items():
    for c in cronlar(d):
        alan = c.split()
        if len(alan) != 5:
            dogru(f"{ad} cron 5 alanli: {c}", False)
            continue
        _, _, gunay, _, gunhafta = alan
        dogru(f"{ad} cron gun-of-month/week cakismasi yok: {c}",
              gunay == "*" or gunhafta == "*")

# --------------------------------------------------------------------
# 4. ES ZAMANLILIK GRUPLARI AYRI OLMALI.
#
#    Ortak grup, kuyruktaki bilanco kosusunun her yeni haber kosusunda
#    iptal edilmesine yol aciyordu. Yazma yarisi es zamanlilikla degil
#    dar asamalama (`--ignore-removal`) ve push yeniden denemesiyle
#    cozuluyor -- ikisi de asagida sinaniyor.
# --------------------------------------------------------------------
gruplar = {ad: (d.get("concurrency") or {}).get("group")
           for ad, d in cozulen.items()
           if d.get("concurrency")}
dogru("es zamanlilik gruplari birbirinden AYRI",
      len(set(gruplar.values())) == len(gruplar))
if len(set(gruplar.values())) != len(gruplar):
    print(f"         {gruplar}")

# --------------------------------------------------------------------
# 5. YAZMA YARISI GERCEKTEN COZULMUS OLMALI.
#    Ayri gruplar ancak bu iki koruma varsa guvenli.
# --------------------------------------------------------------------
def _kod(metin: str) -> str:
    """Aciklama satirlarini atar.

    Ilk yazimda atmiyordu ve test kendi belgesini yakaladi: dosyalar
    `git add -A` ifadesini KULLANMAMAK GEREKTIGINI anlatmak icin
    yaziyor. Yasakladigi metni anlatan bir aciklama, ihlal degildir.
    """
    cikti = []
    for satir in metin.split(chr(10)):
        s = satir.split("#", 1)[0]
        if s.strip():
            cikti.append(s)
    return chr(10).join(cikti)


# GENIS ASAMALAMA YASAK. Dar olmanin birden fazla dogru yolu var:
# `--ignore-removal` ile kendi yollarini vermek, ya da tek bir acik
# yol eklemek (`kavram_gorseli.yml` boyle yapiyor). Kural "su bayragi
# kullan" degil, "HER SEYI asamaya alma" -- es zamanli kosan baska
# bir isin ciktisini da commit'lemek buradan cikiyor.
GENIS = ("git add -A", "git add .", "git add --all", "git commit -a")
for p in dosyalar:
    kod = _kod(p.read_text(encoding="utf-8"))
    if "git push" not in kod:
        continue
    bulunan = [g for g in GENIS if g in kod]
    dogru(f"{p.name} her seyi asamaya almiyor", not bulunan)
    if bulunan:
        print(f"         bulunan: {bulunan}")
    # YENIDEN DENEME: push tek satir ama bir DONGU icinde ve
    # reddedilince uzak uc yeniden aliniyor. Sayiya bakmak yanlis
    # olcut -- ilk yazimda oyleydi ve dogru kodu kirmizi dondurdu.
    dogru(f"{p.name} push reddedilirse yeniden deniyor",
          ("for " in kod or "while " in kod) and "git fetch" in kod)

    # ZORLAMA YASAK.
    #
    # Iki is akisi ayni depoya yaziyor. Zorlamak, digerinin ciktisini
    # SILMEK demek -- 2026-08-27'de tam bu yasandi ve 60 bilanco
    # sayfasi kayboldu. Dogru davranis yeniden denemek.
    ZORLAMA = ("push --force", "push -f ", "push --force-with-lease")
    zor = [z for z in ZORLAMA if z in kod]
    dogru(f"{p.name} push'u ZORLAMIYOR", not zor)
    if zor:
        print(f"         bulunan: {zor}")

# --------------------------------------------------------------------
# 6. BILANCO, BILDIRIM VE YAKLASMA AYLARINDA KOSMALI.
#
#    ESKI KURAL: yalnizca 3,5,8,11 -- "diger aylarda yeni bilanco
#    gelmiyor, kosmak bos yere depoya yazmak olur". O gerekce
#    YANLISTI: 3,5,8,11 KONSOLIDE bildirim son tarihleri. Konsolide
#    OLMAYAN sirketler donem bitiminden otuz gun sonra bildiriyor,
#    yani 9 aylik tablolar EKIM SONUNDA geliyor -- pencere ise
#    Kasim'da aciliyordu.
#
#    OLCULDU (2026-10-13): kullanici "bilancolar gelmeye basladi"
#    dedi; hat o gun kapaliydi, is akisi hic baslamiyordu bile.
#
#    Her donemin YAKLASMA ayi eklendi (2,4,7,10). O aylarda AGIR IS
#    YAPILMIYOR: `uret_bilanco` kendi kapisindan donuyor. Yapilan tek
#    sey nobetcinin BAKMASI -- sirket basina tek istek, 0,3 saniye.
#    Karar artik takvimde degil OLCUMDE.
# --------------------------------------------------------------------
BEKLENEN_AYLAR = "2,3,4,5,7,8,10,11"
bil = cozulen.get("bilanco.yml")
if bil:
    aylar = [c.split()[3] for c in cronlar(bil) if len(c.split()) == 5]
    dogru(f"bilanco bildirim + yaklasma aylarinda ({BEKLENEN_AYLAR})",
          all(a == BEKLENEN_AYLAR for a in aylar) and aylar)
    # HER AY ACIK OLMAMALI: bildirim gelmeyen aylarda kosmak kaynagi
    # ve kotayi bosa harcar. Dort ay (1,6,9,12) kapali kalmali.
    dogru("bilanco her ay kosmuyor",
          all(a != "*" for a in aylar))

# --------------------------------------------------------------------
# 7. GERI YAZMA, KOSU KESILSE BILE CALISMALI.
#
#    Olculdu (2026-08-27, kosu 33068672121): bilanco kosusu 50
#    dakikalik tavana carpip IPTAL edildi. "Siteyi kur" ve "Dagit"
#    adimlari atlandi -- ama geri yazma adimi `if: always()` tasidigi
#    icin o ana kadar uretilmis 9 sayfa depoya girdi ve kaybolmadi.
#
#    Bu bayrak olmasaydi 34 dakikalik AI uretimi cope giderdi. Biri
#    ileride "iptal olmus is neden hala yaziyor" deyip kaldirabilir;
#    kural onu durduruyor.
#
#    Dagitim adiminin `always()` OLMAMASI ise dogru: yarim kurulmus
#    bir siteyi canliya cikarmak, hic cikarmamaktan kotudur. Zaten
#    depoya yazilan sayfalar bir sonraki otomasyon kosusunda
#    kuruluyor ve yayimlaniyor.
# --------------------------------------------------------------------
for p_ in dosyalar:
    ham = p_.read_text(encoding="utf-8")
    if "git push" not in _kod(ham):
        continue
    # Geri yazma adimini bul: icinde `git push` gecen adim blogu.
    # ACIKLAMALAR ATILIYOR. Adimin kendi notu `always()` kelimesini
    # ANLATMAK icin yaziyor; ilk yazimda test o notu sayiyordu ve
    # `if: always()` satiri silindiginde yine yesil kaliyordu.
    # Bu tuzaga bu oturumda UC KEZ dusuldu -- kural her defasinda
    # yasakladigi metni aciklamak zorunda.
    adimlar = _kod(ham).split("- name:")
    yazan = [a for a in adimlar if "git push" in a]
    dogru(f"{p_.name} geri yazma adimi kosu kesilse de calisiyor",
          any("if: always()" in a for a in yazan))

# --------------------------------------------------------------------
# 8. ICERIK SILEN ADIM: SILDIGINI BILDIRMELI, GERI YAZMAYLA AYNI
#    KOSULU TASIMALI VE SILMESI SAHNELENMELI.
#
#    Olculdu (2026-08-28): `kumulatif_temizle.py` aylardir kosuyordu
#    ve TEK BIR SILMEYI bile depoya isleyememisti. Uc ayri eksik ust
#    uste binmisti:
#
#      * Geri yazma `git add --ignore-removal` kullaniyor; o bayrak
#        silmeleri sahnelemez. Yerel dogrulandi: temiz bir depoda
#        `--ignore-removal` yalnizca `A yeni.md` uretti, `D eski.md`
#        uretmedi.
#      * Temizlik adiminda `if: always()` YOKTU, geri yazmada VARDI.
#        Kosu uretim adiminda kesilince yeni ceyreklik sayfa depoya
#        giriyor, eski kumulatif sayfa kaliyordu.
#      * Sonuc canliya ciktı: ENDAE ve ENTRA'nin ayni donemi icin
#        IKISER analiz sayfasi yayimlandi -- biri "2026/6" etiketiyle,
#        yani okurun "ikinci ceyrek" sanacagi bicimde. Finans
#        sitesinde ayni sirketin ayni donemine dair iki farkli sayfa,
#        bicim hatasi degil GUVENILIRLIK hatasidir.
#
#    KURAL AYNI DOSYALARA DOKUNAN ADIMLAR HAKKINDA: silen adim ile
#    yazan adim ayni dosya kumesini degistiriyor. Kosullari
#    ayrisirsa, degisikligin yarisi islenip yarisi islenmeden kalir.
#
#    OLCUT NEDEN `.unlink()` DEGIL: ilk yazimda oyleydi ve UC ayri
#    betigi yanlislikla yakaladi -- `insa.py` ve `gorsel_uret.py`
#    de siliyor ama ikisi de `site/cikti` icinde, yani URETILEN ve
#    izlenmeyen dosyalari. Kaynaga bakarak "izlenen icerigi mi
#    siliyor" sorusunu guvenilir bicimde yanitlayamiyoruz.
#
#    Bu yuzden olcut DAVRANIS degil SOZLESME: sildigini `--liste` ile
#    bildiren bir arac, izlenen icerige dokundugunu beyan etmis
#    demektir. Kural o beyani takip ediyor.
#
#    Sozlesmenin kendisi de sabitlenmeli, yoksa `--liste`yi kaldiran
#    biri kurali sessizce bosa dusururdu: asagidaki CAPA testi,
#    bilanco hattinin temizleyiciyi `--liste` ile cagirmasini sart
#    kosuyor.
# --------------------------------------------------------------------
for ad, d in cozulen.items():
    for is_ in (d.get("jobs") or {}).values():
        basamaklar = is_.get("steps") or []
        # Geri yazma adimi: icinde `git push` gecen adim.
        yazanlar = [a for a in basamaklar
                    if "git push" in _kod(a.get("run") or "")]
        if not yazanlar:
            continue
        y = yazanlar[0]
        y_kod = _kod(y.get("run") or "")

        for a in basamaklar:
            # ACIKLAMALAR ATILIYOR. Bir adimin `run` blogu bu kurali
            # ANLATAN satirlar tasiyabilir; yasakladigi metni aciklayan
            # not ihlal degildir. Bu tuzaga bu depoda dort kez dusuldu.
            a_kod = _kod(a.get("run") or "")
            if "--liste" not in a_kod:
                continue
            etiket = f"{ad} silme adimi"
            dogru(f"{etiket} geri yazmayla AYNI kosulu tasiyor",
                  a.get("if") == y.get("if"))
            dogru(f"{etiket} bildirdigi silmeler sahneleniyor",
                  "git rm --cached" in y_kod)

# CAPA: sozlesmenin kendisi.
#
# Yukaridaki kural `--liste` gorunce isliyor. `--liste` kaldirilirsa
# kural bosa duser ve hata sessizce geri gelir -- bu oturumda "hicbir
# sey olcmeyen test" tuzagina dort kez dusuldu, kural kendi
# tetikleyicisini de korumak zorunda.
_bil = cozulen.get("bilanco.yml") or {}
_bas = [a for is_ in (_bil.get("jobs") or {}).values()
        for a in (is_.get("steps") or [])]
_temizlik = [a for a in _bas
             if "kumulatif_temizle.py" in _kod(a.get("run") or "")]
# IKI CAGRI, IKI AYRI IS -- SAYI DEGIL BAYRAK AYIRIYOR.
#
# Once "tam olarak bir cagri" deniyordu. 2026-11-20'de ikinci bir
# cagri eklendi (`--celiski`, verisi etiketiyle celisen sayfalari
# YALNIZCA BILDIRIR) ve kural dustu. Sayiyi gevsetmek (`>= 1`)
# kuralin disini bosaltirdi: silen cagri kaldirilsa bile gecerdi.
#
# Olcut artik ROL: biri SILIYOR ve `--liste` tasimak ZORUNDA
# (gerekcesi yukarida), oteki yalnizca OLCUYOR ve `--uygula`
# tasimaMAMALI -- otomatik silen bir ikinci yol, yanlis ateslediginde
# dogru bir sayfayi sessizce yok ederdi.
_silen = [a for a in _temizlik if "--uygula" in _kod(a.get("run") or "")]
_olcen = [a for a in _temizlik if "--celiski" in _kod(a.get("run") or "")]
dogru(f"bilanco.yml kumulatif temizleyiciyi cagiriyor ({len(_temizlik)})",
      len(_temizlik) == 2)
dogru("SILEN cagri tek ve --uygula tasiyor", len(_silen) == 1)
dogru("OLCEN cagri tek ve SILMIYOR",
      len(_olcen) == 1 and "--uygula" not in _kod(_olcen[0].get("run") or ""))
if _temizlik:
    _t = _kod(_temizlik[0].get("run") or "")
    dogru("bilanco.yml temizleyiciye --liste veriyor", "--liste" in _t)
    dogru("bilanco.yml temizleyiciye --uygula veriyor", "--uygula" in _t)

# --------------------------------------------------------------------
# 9. HER OTOMATIK TETIKLEYICI DAGITMALI.
#
#    Olculdu (2026-08-28): nobetcinin tetikledigi kosu 14:00'te
#    BASARIYLA bitti ama site 12:25'te kalmisti. Dagitim kapisi
#    soyleydi:
#
#        github.event_name == 'schedule' || inputs.yayinla
#
#    `repository_dispatch` ne `schedule`dir ne de `inputs` tasir --
#    yani nobetci tetikleyicisi eklendiginde bu satir guncellenmedi ve
#    kosu icerik uretip DAGITMADAN bitti.
#
#    Zarar tek bir kosu degil: icerik bayat kaldigi icin nobetci yarim
#    saat sonra YINE tetikliyor. Hepsi yesil donen, hicbiri yayimlamayan
#    sonsuz bir dongu -- ve disaridan sistem saglikli gorunuyor. Sessiz
#    kalan bir hat, kirmizi donen bir hattan tehlikelidir.
#
#    KURAL: dagitim kapisi tetikleyicileri SAYMAMALI. Elle kosuda
#    kullanicinin secimi gecerli; digerlerinde varsayilan DAGIT.
#    Sayan bir kapi, her yeni tetikleyicide yeniden unutulur.
# --------------------------------------------------------------------
#    KAPI IKI BICIMDE YAZILIYOR ve ikisi de sinaniyor:
#      * `otomasyon.yml`  bayragi kosullu uretiyor (`--yayinla`)
#      * `bilanco.yml`    adimin kendisini kosula bagliyor (`if:`)
#    Ikisi ayni karari veriyor, dolayisiyla ayni kurala tabi. Yalnizca
#    birine bakan bir sinama, hatanin digerine kacmasina izin verirdi.
# --------------------------------------------------------------------
# 8b. SINAMA, KENDISINI DUZELTECEK ADIMI ENGELLEYEMEZ.
#
#     `otomasyon.yml`de adim sirasi soyle:
#
#         Testleri calistir          <- kapi
#         Veri topla ve icerik uret  <- veriyi TAZELEYEN adim
#
#     `test_tazelik.py` "varlik serileri ritminde mi" diye soruyordu
#     ve CANLI DEPOYA bakiyordu. Veri bayatlayinca sinama dusuyor, is
#     akisi duruyor, duran is akisi veriyi tazeleyemiyor. Kisir dongu.
#
#     OLCULDU (2026-09-14): son basarili yazma 1 Eylul 23:04. On uc gun
#     boyunca HER kosu ayni kapida dustu. Nobetci calisiyordu ve her
#     yarim saatte tetikliyordu -- tetikledigi kosu da ayni yere
#     carpiyordu. Site 200 donuyor ama 12,7 gunluk donmus icerik
#     yayinliyordu; disaridan "calisiyor" gorunuyordu.
#
#     KURAL: bayatlik KODUN degil HATTIN durumudur. Yeri denetimdir --
#     raporlar, durdurmaz (`denetim.varlik_seri_tazeligi`). Bir sinama,
#     ancak boru hatti kosarsa saglanabilecek bir kosulu kapi yapamaz.
#
#     OLCUT: sinama dosyalari tazelik kararini (`bayat`) OKUYAMAZ.
#     Aciklamalar atiliyor -- bu notun kendisi kelimeyi anlatmak icin
#     yaziyor ve yasakladigi metni aciklayan bir not ihlal degildir.
# --------------------------------------------------------------------
_TAZELIK_KARARI = ('["bayat"]', "'bayat'", "bayat_seriler(", ".get(\"bayat\")")
for _p in sorted((KOK / "haber_botu").rglob("test_*.py")) + \
        sorted((KOK / "site").rglob("test_*.py")):
    # BU DOSYA KENDI TARAMASININ DISINDA.
    #
    # Kural, yasakladigi desenleri DIZGI olarak tasimak zorunda ve
    # `_kod` yalnizca aciklamalari atiyor -- dizgileri degil. Ilk
    # yazimda tarama kendi tanimini yakaladi ve kirmizi dondu. Bu
    # depoda ayni tuzaga defalarca dusuldu; farki, bu kez yasagin
    # KENDISININ kacinilmaz olmasi.
    if _p.name == pathlib.Path(__file__).name:
        continue
    _g = _kod(_p.read_text(encoding="utf-8", errors="replace"))
    _bulunan = [d for d in _TAZELIK_KARARI if d in _g]
    dogru(f"{_p.name} tazelik kararini kapi yapmiyor", not _bulunan)
    if _bulunan:
        print(f"         bulunan: {_bulunan}")

# --------------------------------------------------------------------
# 9b. FORMDAKI HER SECENEK, KODUN TANIDIGI BIR DEGER OLMALI.
#
#     `bilanco.yml`in "AI saglayici" listesi soyleydi:
#         ["varsayilan", "cloudflare", "anthropic"]   varsayilan: "varsayilan"
#
#     "varsayilan" bir saglayici DEGIL. Formu okuyan kisi bunu
#     "sistemin normal tercihi" diye anlar -- ki kodun normal tercihi
#     `yorumcu.saglayici()`de ANTHROPIC ONCELIKLI. Gercekte is akisi
#     onu CLOUDFLARE'e ceviriyordu. Secenegin adi, yaptiginin tersini
#     soyluyordu.
#
#     BEDELI OLCULDU (2026-08-28): kosu varsayilanla baslatildi, 44
#     dakika calisti, 328 sirketten 41'ini yazdi. 287 atlamanin 286'si
#     "girdide olmayan sayi" -- ucuz model verilmeyen rakamlar uretti.
#     Depodaki oranlar: anthropic %65, cloudflare %21.
#
#     KURAL: secenek listesi yalnizca kodun TANIDIGI degerleri
#     icermeli. Tanidigi kume `yorumcu.py`den TURETILIYOR, buraya
#     yazilmiyor -- elle yazilan bir kopya, kod degisince eskir ve bu
#     testin varlik sebebi tam olarak o.
# --------------------------------------------------------------------
# YOL DOGRULANIYOR, SESSIZCE ATLANMIYOR.
#
# Ilk yazimda `KOK / "ai" / "yorumcu.py"` deniyordu; `KOK` depo koku,
# dosya ise `haber_botu/ai/` altinda. Dosya bulunamayinca blok sessizce
# atlandi ve test HICBIR SEY OLCMEDI -- mutasyon (eski secenek
# listesini geri koymak) bile yakalanmadi. Varligi ayrica sinaniyor.
_yorumcu = KOK / "haber_botu" / "ai" / "yorumcu.py"
dogru("yorumcu.py bulundu", _yorumcu.is_file())
if _yorumcu.is_file():
    _kaynak = _yorumcu.read_text(encoding="utf-8")
    # `zorla == "cloudflare"` gibi karsilastirmalardan okunuyor.
    _taninan = set(re.findall(r'zorla\s*==\s*"([a-z]+)"', _kaynak))
    dogru("yorumcu.py'den saglayici kumesi okunabildi", len(_taninan) >= 2)
    for ad, d in cozulen.items():
        girdiler = (tetik(d).get("workflow_dispatch") or {}).get("inputs") or {}
        for g_ad, g in girdiler.items():
            if "saglayici" not in g_ad or not isinstance(g, dict):
                continue
            secenekler = [str(s) for s in (g.get("options") or [])]
            if not secenekler:
                continue
            kacak = [s for s in secenekler if s not in _taninan]
            dogru(f"{ad} '{g_ad}' secenekleri kodun tanidigi degerler",
                  not kacak)
            if kacak:
                print(f"         taninmayan: {kacak}  (taninan: "
                      f"{sorted(_taninan)})")
            dogru(f"{ad} '{g_ad}' varsayilani da taninan bir deger",
                  str(g.get("default", "")) in _taninan)

# --------------------------------------------------------------------
# 10. GERI YAZMA, BASKASININ BILEREK SILDIGINI DIRILTMEMELI.
#
#     `--ignore-removal` bir yonu koruyor -- baskasinin dosyasini
#     SILMIYORUZ -- ama tersi acikti: baskasinin SILDIGINI geri
#     ekliyordu.
#
#     Olculdu (2026-08-28), ayni dakikalar icinde:
#       14:44  bilanco kosusu `2026-6-garfa.md` ve `2026-6-yggyo.md`yi
#              sildi -- ceyreklikleri uretilmisti
#       14:45  otomasyon kosusu IKISINI DE geri ekledi (A)
#
#     Otomasyon 14:30'da checkout almisti ve dosyalar onun calisma
#     agacinda duruyordu; `reset` indeksi uzak uca esitleyince
#     `--ignore-removal` onlari YENI sanip asamaya aldi.
#
#     Sonucu tek bir commit degil: silme yalnizca bir sonraki es
#     zamanli kosuya kadar yasiyor. 63 sayfalik kumulatif gecis boyunca
#     her sayfa, her seferinde geri gelirdi -- ve hicbir kosu kirmizi
#     donmezdi.
#
#     KURAL: `--ignore-removal` kullanan her geri yazma, checkout'tan
#     bu yana uzak ucta silinen dosyalari calisma agacindan dusurmeli.
# --------------------------------------------------------------------
for p_ in dosyalar:
    kod = _kod(p_.read_text(encoding="utf-8"))
    if "--ignore-removal" not in kod:
        continue
    # ACIKLAMALAR ATILIYOR: adimlarin notlari `diff-filter=D` ifadesini
    # ANLATMAK icin yaziyor. Yasakladigi -- ya da zorunlu kildigi --
    # metni aciklayan bir not, kuralin karsilanmasi sayilamaz.
    dogru(f"{p_.name} uzak ucta silineni diriltmiyor",
          "--diff-filter=D" in kod and "CEKILEN_SHA" in kod)
    # Bu kosunun YENIDEN URETTIGI dosya korunmali: silinmis olmasi,
    # taze icerigin atilmasi anlamina gelmemeli.
    dogru(f"{p_.name} bu kosunun urettigini koruyor",
          "git diff --quiet" in kod)

_KAPI = re.compile(r"\$\{\{([^{}]*--yayinla[^{}]*)\}\}")
for p_ in dosyalar:
    ham = p_.read_text(encoding="utf-8")
    d_ = cozulen.get(p_.name) or {}
    kapilar = []

    m_ = _KAPI.search(ham)
    if m_:
        kapilar.append(("bayrak", m_.group(1)))

    for is_ in (d_.get("jobs") or {}).values():
        for a in (is_.get("steps") or []):
            if "wrangler deploy" in _kod(a.get("run") or ""):
                kapilar.append(("adim", str(a.get("if") or "")))

    # Elle kosu disindaki her tetikleyici OTOMATIKtir.
    otomatik = {t for t in tetik(d_) if t != "workflow_dispatch"}
    for tur, ifade in kapilar:
        if not ifade:
            # Kosulsuz dagitim: her tetikleyicide dagitiyor demektir.
            dogru(f"{p_.name} dagitim kapisi ({tur}) kosulsuz", True)
        elif "!=" in ifade:
            # Ters cevrilmis kapi: yalnizca elle kosu disarida kalmali.
            dogru(f"{p_.name} dagitim kapisi ({tur}) yalnizca elle "
                  f"kosuyu ayiriyor", "workflow_dispatch" in ifade)
        else:
            eksik = sorted(t for t in otomatik if t not in ifade)
            dogru(f"{p_.name} dagitim kapisi ({tur}) hicbir otomatik "
                  f"tetikleyiciyi atlamiyor", not eksik)
            if eksik:
                print(f"         kapida gecmeyen: {eksik}")


# DURUMU KOSULAR ARASI TASIYAN DOSYA GERI YAZILMALI.
#
# CI her kosuda TAZE kopya aliyor. Bir arac "gecen sefer ne
# gormustum" diye bir dosyaya bakiyorsa, o dosya geri yazilmadiginda
# arac HER KOSUDA SIFIRDAN baslar ve hicbir degisimi fark edemez --
# sessizce olu olur.
#
# OLCULDU (2026-10-13): bilanco nobetcisi tam bu durumdaydi. Her
# sirketin en son hangi ceyregi bildirdigini `bilanco_nobet.json`
# icinde tutuyor ve yeni ceyregi ancak ONCEKI degerle karsilastirarak
# goruyor. Dosya listede olmadigi surece her kosu "ilk gorulme" sayar
# ve nobetci hicbir zaman tetiklemez.
#: Kosular arasinda YASAMASI gereken durum dosyalari. Her biri IKI
#: listede de bulunmali: `YOLLAR` (neyi asamaya al) ve `KACAK` kapisi
#: (asamada ne BULUNABILIR).
#:
#: `bilanco_miras_bozuk.json` circirin kendisi: onarilan sayfa
#: listeden cikariliyor ve bu budama geri yazilmazsa her kosuda
#: kayboluyor -- yani 204 sayfa kalici olarak korumasiz kalirdi.
_YASAMASI_GEREKEN = (
    ("haber_botu/kaynak/bilanco_nobet.json", "bilanco_nobet",
     "nöbet defteri"),
    ("site/bilanco_miras_bozuk.json", "bilanco_miras_bozuk",
     "miras listesi"),
)

_akislar = (KOK / ".github" / "workflows")
for _ad in ("otomasyon.yml", "bilanco.yml"):
    _m = (_akislar / _ad).read_text(encoding="utf-8")
    _kapi = _m.split("KACAK=")[-1][:600] if "KACAK=" in _m else ""
    for _yol, _iz, _anlam in _YASAMASI_GEREKEN:
        dogru(f"{_ad}: {_anlam} geri yazma listesinde", _yol in _m)

    # IKINCI LISTE OLMAMALI.
    #
    # Eskiden iki liste vardi: `YOLLAR` neyi ASAMAYA ALACAGINI, kapi
    # ise asamada NE BULUNABILECEGINI soyluyordu. Ikisi iki kez
    # ayristi (`bilanco_nobet.json` 2026-10-13, `bilanco_ai_ret.json`
    # 2026-11-01) ve ikincisinde geri yazma tumden durdu: o kosuda
    # URETILEN HER SEY kayboldu.
    #
    # Cozum listeyi senkron tutmak degil, IKINCIYI KALDIRMAKTI --
    # kapi deseni artik `$YOLLAR`dan turetiliyor. Bu yuzden sorulan
    # soru da degisti: "yol kapida da yaziyor mu" diye sormak artik
    # YANLIS soru; dogrusu "kapi elle yazilmis bir liste tutuyor mu".
    # (Desenin gercekten dogru yollari gecirdigini davranis olarak
    # `test_geri_yazma_kapsami.py` 7. bolum olcuyor.)
    # Pencere degil TUM ONEK: turetim ile kapi arasindaki mesafe iki
    # akista farkli (bilanco.yml'de arada ikinci bir kapi var) ve
    # sabit bir pencere o farki sessizce kaciriyordu.
    _turetim = _m.split("KACAK=")[0] if "KACAK=" in _m else ""
    dogru(f"{_ad}: kapi deseni $YOLLAR'dan TURETILIYOR",
          "for y in $YOLLAR" in _turetim)
    for _yol, _iz, _anlam in _YASAMASI_GEREKEN:
        dogru(f"{_ad}: {_anlam} kapida ELLE yazili degil",
              _iz not in _kapi if _kapi else True)

# ONARIM ADIMI IKI AKISTA DA OLMALI -- VE GERI YAZMADAN ONCE.
#
# Yayindaki 204 bilanco sayfasi bozuk (iki ayri donem ya da kapsam
# disi kilavuz) ve `bilanco_tazele --onarim` onlari model cagrisi
# olmadan yeniden kuruyor. Adim dusurulurse kural sikilasir ama
# YAYINDAKI icerik duzelmez -- bu depoda ayri bir ders olarak
# kayitli.
#
# `otomasyon.yml` icin ozellikle onemli: o akis bilanco adimlarini
# ATLIYOR (`--atla bilanco bilanco_sayfa`), yani onarim ancak AYRI
# bir adim olarak kosuyor. `bilanco.yml` ise onarimdan once butun
# sektorleri cekiyor ve kaynak ~100 istekten sonra reddediyor;
# onarim orada sifir sayfa yapabilir. Iki akista da bulunmasi
# tesadufi degil.
for _ad in ("otomasyon.yml", "bilanco.yml"):
    _m = (_akislar / _ad).read_text(encoding="utf-8")
    _o = _m.find("bilanco_tazele.py --onarim")
    dogru(f"{_ad}: onarim adimi var", _o != -1)
    _b = _m.find("test_bilanco_sayfa_saglam.py --budar")
    dogru(f"{_ad}: miras listesi budaniyor", _b != -1)
    dogru(f"{_ad}: budama onarimdan SONRA", _o != -1 and _b > _o)
    # HAT KENDINI IYILESTIRMELI.
    #
    # Koruma (`site/test_bilanco_sayfa_saglam.py`) sinama adiminda,
    # yani onarimdan ONCE kosuyor. Bir sayfa yeni bozulursa koruma
    # hakli olarak dusuyor ve kosu kirmiziya gidiyor.
    #
    # Ama onarim `always()` ile kostugu icin O KOSUDA sayfayi
    # duzeltiyor, geri yazma da `always()` oldugu icin duzeltme
    # depoya giriyor ve BIR SONRAKI kosu yesil donuyor. Kosul
    # kaldirilirsa hat kendini iyilestirmeyi birakir ve kirmizi
    # elle mudahale bekler.
    for _ara, _etiket in (("bilanco_tazele.py --onarim", "onarim"),
                          ("test_bilanco_sayfa_saglam.py --budar",
                           "budama")):
        _i = _m.find(_ara)
        _bas = _m.rfind("- name:", 0, _i)
        dogru(f"{_ad}: {_etiket} adimi kosu kesilse de calisiyor",
              _i != -1 and "always()" in _m[_bas:_i])
    # GERI YAZMADAN ONCE: sonra olsaydi onarilan sayfalar
    # islenmemis kalirdi ve her kosu ayni isi bastan yapardi.
    #
    # ADIM SATIRI araniyor, metinde "geri yaz" gecen her yer DEGIL.
    # Ilk yazim `_m.find("geri yaz")` kullaniyordu ve dosyadaki
    # YORUMLARA takiliyordu -- yani olcum yanlis yeri gosteriyordu.
    _gs = [m.start() for m in
           re.finditer(r"^      - name:.*geri yaz", _m, re.M)]
    dogru(f"{_ad}: geri yazma adimi bulundu", bool(_gs))
    if _gs:
        dogru(f"{_ad}: onarim geri yazmadan ONCE", _o < min(_gs))

# ONARIM KUYRUGU KENDINI KAPATIYOR MU -- arac duzeyinde.
# Kuyruk bos donunce arac hicbir istek atmadan cikmali; yoksa adim
# kalici bir kaynak yuku olurdu.
_tz = (KOK / "haber_botu" / "bilanco_tazele.py").read_text(encoding="utf-8")
dogru("bilanco_tazele: bos kuyrukta erken donuyor",
      "onarılacak sayfa YOK" in _tz)

# NOBETCI CEKIMDEN ONCE KOSMALI -- sonra kossaydi bayrak bir sonraki
# kosuya kadar islenmezdi ve "geldikce cikalim" bir tur gecikirdi.
_b = (_akislar / "bilanco.yml").read_text(encoding="utf-8")
_n = _b.find("bilanco_nobetci.py")
_v = _b.find("uret_bilanco.py")
dogru("bilanco.yml: nobetci cekimden ONCE", _n != -1 and _v != -1 and _n < _v)

# SAYFALAR VERIDEN ONCE KOSMALI -- KAYNAGIN IZNI SINIRLI.
#
# Iki adim ayni kaynaga gidiyor ve kaynak kosu basina ancak belirli
# sayida istege cevap veriyor. Veri adimi 324 sirketi x uc tablo
# denemek istedigi icin izni TEK BASINA tuketiyor; sayfa adimi
# ardindan ac kaliyor.
#
# OLCULDU (2026-10-14): 15 Eylul'den 14 Ekim'e kadar sayfa adimi
# TOPLAM iki sayfa yazdi. Ozetteki 324 sirketten 109'unun HIC sayfasi
# yoktu -- dort futbol kulubu dahil. Ayni kosu yerelde veri adimi
# OLMADAN denendi: İletişim'in yedi sirketi de sorunsuz cekildi.
#
# Sira tersine donerse okur yeni sayfa gormemeye baslar ve bu
# SESSIZ bir gerileme: kosu yesil kalir.
_sy = _b.find("uret_bilanco_sayfa.py")
_vr = _b.find("uret_bilanco.py --hepsi")
dogru("bilanco.yml: sayfa adimi veri adimindan ONCE",
      _sy != -1 and _vr != -1 and _sy < _vr)

# TAKVIM IKI YERDE OLMAMALI. Cron, `donem_acik`in yerine gecmemeli:
# yaklasma aylari acik olmali ki nobetci BAKABILSIN.
for _ay in ("2", "4", "7", "10"):
    dogru(f"bilanco.yml cron {_ay}. ayi kapsiyor",
          f",{_ay}," in _b or f"* {_ay}," in _b)

# ============================================================
# ALARM NE OLDUGUNU SOYLEMELI -- "BIR SEY BOZUK" YETMIYOR.
#
# Olculdu (2026-10-20): dagitim yedi buçuk saat durdu. Alarm CALISTI,
# kayit 12:59'da acildi. Ama govdesinde yalnizca "dusen adimi gormek
# icin kosu ozetine bakin" yaziyordu; hangi sinamanin dustugu
# YALNIZCA kosu gunlugundeydi ve gunluk indirmek yetki istiyor.
#
# Alarmin degeri "calmasi" degil, OKUNUNCA NE YAPILACAGINI
# soylemesi. Asagidaki iddialar o bilgi yolunun her halkasini
# tutuyor; biri kopsa alarm yine calar ama yine hicbir sey anlatmaz
# -- ve bu, sessiz kalmasindan daha sinsi olur.
# ============================================================
print("")
_oto = (AKIS / "otomasyon.yml").read_text(encoding="utf-8")

# 1. YETKI -- OLCUT TEK AKIS DEGIL, `alarm.sh` CAGIRAN HER AKIS.
#
# Acik bir `permissions` blogu varken VERILMEYEN yetki kapalidir.
# Alarmin iki yetkiye ihtiyaci var:
#
#   issues: write  -> kaydi acmak/kapatmak VE etiketi yaratmak
#   actions: read  -> dusen ADIMIN adini kosunun is listesinden
#                     okumak (yoksa "adim listesi alinamadi")
#
# BU KURAL BIR AKISA YAZILIYDI VE YAYILMAMISTI -- OLCULDU
# (2026-11-24). `bilanco.yml` 2026-11-03'te alarmi cagirmaya
# basladi, `permissions` blogu yalnizca `contents: write`
# veriyordu ve alarm UC HAFTA boyunca BIR KEZ BILE calismadi:
#
#   gh label create bilanco  -> 403, betikteki `|| true` yuttu
#   gh issue create --label  -> "could not add label: 'bilanco'
#                               not found" -> adim kirmizi
#
# Kanit: depoda `otomasyon`, `nobetci`, `yaklasan-esik` etiketleri
# var, `bilanco` YOK. O araliktaki iki kirmizi bilanco kosusu hic
# duyurulmadi.
#
# Olcut artik AKIS DOSYALARINDAN turetiliyor: hangi akis alarmi
# cagiriyorsa yetkisi ORADA aranir. Yeni bir akis alarmi cagirdigi
# gun bu kural onu kendiliginde kapsiyor.
_ALARM_YETKI = ("issues: write", "actions: read")


def _alarm_cagiran(d: dict) -> list[str]:
    """Akistaki hangi isler `alarm.sh` cagiriyor."""
    isler = []
    for isim, isi in (d.get("jobs") or {}).items():
        if not isinstance(isi, dict):
            continue
        for adim in (isi.get("steps") or []):
            if isinstance(adim, dict) and "alarm.sh" in str(adim.get("run")):
                isler.append(isim)
                break
    return isler


_alarmli = 0
for _ad, _d in sorted(cozulen.items()):
    if not isinstance(_d, dict):
        continue
    for _is in _alarm_cagiran(_d):
        _alarmli += 1
        _y = ((_d.get("jobs") or {})[_is].get("permissions")
              or _d.get("permissions") or {})
        # Acik blok YOKSA varsayilan jeton genelde yeterlidir;
        # kural "acik blok varsa eksik olmasin" diyor.
        # ACIK BLOK SART -- "blok yoksa muaf" DEMIYOR.
        #
        # Ilk yazimim `(not _y) or ...` diyordu: blogun TAMAMI
        # kaldirilirsa kural geciyordu. Varsayilan jeton yetkisi
        # depo/organizasyon ayarina bagli ve GitHub yeni depolarda
        # onu SALT OKUNUR yapiyor -- yani "blok yok" guvenli
        # degil, SADECE OLCULMEMIS. Alarmin yetkisini varsayima
        # birakmak, bu turda uc hafta sessiz kalmasinin sebebiydi.
        dogru(f"{_ad}/{_is}: acik `permissions` blogu var", bool(_y))
        for _gereken in _ALARM_YETKI:
            _anahtar, _deger = _gereken.split(": ")
            dogru(f"{_ad}/{_is}: alarm icin `{_gereken}` yetkisi var",
                  str(_y.get(_anahtar)) == _deger)

# KURALIN KENDISI ATIL OLMAMALI: alarmi cagiran en az iki is olmali
# (otomasyon ve bilanco). Sifir olsa butun dongu sessizce gecerdi --
# bu depoda "atillik korumasi" diye yazili bir kusur sinifi.
dogru("alarmi cagiran is sayisi >= 2 (kural atil degil)", _alarmli >= 2)
print(f"         alarmi cagiran is: {_alarmli}")

# Betik metni burada da gerekiyor; asagidaki bolum onu yeniden
# okuyor ve iki okuma ayni dosyayi gosteriyor.
_alarm_metni = (KOK / ".github" / "alarm.sh").read_text(encoding="utf-8")

# 1b. ALARM CALMAK ZORUNDA -- ETIKET BIR KOLAYLIK.
#
# OLCULDU (2026-11-24): `gh issue create --label bilanco` "could
# not add label: 'bilanco' not found" diyip CIKTI ve kayit HIC
# acilmadi. Etiketi yaratma cagrisi `|| true` ile sarili, yani
# basarisizligi yutuluyor; tek sonuc alarmin SESSIZ kalmasi oldu.
#
# Yetki duzeltildi (yukaridaki kural) ama bu AYRI bir soru: etiket
# herhangi bir sebeple eklenemezse ne olacak? Cevap: kayit
# ETIKETSIZ acilir. Calan alarm, dogru etiketli olmayan alarmdan
# degil, CALMAYAN alarmdan kiyaslanir.
dogru("alarm.sh: etiket eklenemezse ETIKETSIZ kayit aciyor",
      "ETIKETSIZ deneniyor" in _alarm_metni
      and _alarm_metni.count('gh issue create --title "$BASLIK"') >= 2)

# 1c. ETIKETSIZ ACILAN KAYIT BULUNABILMELI.
#
# Yalnizca etikete bakan bir arama onu gormez: her kosuda yeni
# kayit acilir ("tek kayit" kurali bozulur) ve kosu yesile
# donunce kapanmaz. Arama bu yuzden BASLIGA da bakiyor, ve
# karsilastirma TAM ESITLIK: iki akisin basligi "kirmizi -- kosu
# basarisiz" parcasini paylasiyor, bulanik arama otekinin
# kaydini bulurdu.
dogru("alarm.sh: acik kayit BASLIKLA da araniyor",
      "in:title" in _alarm_metni
      and "$2==b" in _alarm_metni)

# 1d. BASLIK IKI ADIMDA DA GECILIYOR VE AYNI OLMALI.
#
# `kapat` adimi BASLIK gecirmezse etiketsiz acilmis kayit hic
# kapanmaz; farkli bir BASLIK gecirirse de bulunamaz. Degerler
# AKIS DOSYASINDAN okunuyor, buraya elle yazilmiyor.
for _ad, _d in sorted(cozulen.items()):
    if not isinstance(_d, dict):
        continue
    for _is in _alarm_cagiran(_d):
        _cevreler = {}
        for _adim in ((_d.get("jobs") or {})[_is].get("steps") or []):
            if "alarm.sh" not in str(_adim.get("run")):
                continue
            _e = _adim.get("env") or {}
            _cevreler[_e.get("KIP")] = (_e.get("BASLIK"),
                                        _e.get("ETIKET"))
        dogru(f"{_ad}/{_is}: alarm iki kipte de cagriliyor",
              set(_cevreler) == {"duyur", "kapat"})
        dogru(f"{_ad}/{_is}: her iki kip de BASLIK geciyor",
              all(b for b, _t in _cevreler.values()))
        dogru(f"{_ad}/{_is}: iki kip AYNI baslik ve etiketi kullaniyor",
              len(set(_cevreler.values())) == 1)

# 2. SORGU. Dusen adimin adi kosunun kendi is listesinden okunuyor.
#
# OLCUT ARTIK BETIK, AKIS DEGIL. Mantik `.github/alarm.sh`e tasindi
# (iki akis da onu cagiriyor) ve bu dort iddia bir sure akis
# dosyasina bakmaya devam etti -- yani sorusu ESKIDI ve dordu de
# kirmizi dondu. Ayni sinif bu turda iki kez yasandi: bir kural,
# korudugu sey yer degistirince sessizce yanlis yere bakiyor.
_alarm_metni = (KOK / ".github" / "alarm.sh").read_text(encoding="utf-8")
dogru("alarm.sh: dusen ADIM adini sorguluyor",
      "/jobs" in _alarm_metni
      and 'conclusion=="failure"' in _alarm_metni)
# IPTAL DE SORGULANMALI: `failure()` iptali kapsamiyor ve iptal
# edilen bir kosuda "dusen adim" listesi BOS doner.
dogru("alarm.sh: kesilen adimi da sorguluyor",
      'conclusion=="cancelled"' in _alarm_metni)
# Ad listesi GOVDENIN ICINDE olmali. Dosyada bir yerde gecmesi
# yetmez: `adimlar=$(...)` atamasi ve `[ -z "$adimlar" ]` yedegi de
# ayni dizgiyi tasiyor, yani "dosyada var mi" iddiasi govdeden
# silinse bile YESIL kalirdi -- olculdu, mutasyon kacti.
_gv = re.search('govde="Koşu: [$]kosu(.*?)"', _alarm_metni, re.S)
dogru("alarm.sh: alarm govdesi bulundu", _gv is not None)
dogru("alarm.sh: adim adlari kayit GOVDESINE giriyor",
      _gv is not None and "$adimlar" in _gv.group(1))
dogru("alarm.sh: dusen sinamalar kayit GOVDESINE giriyor",
      _gv is not None and "$sinamalar" in _gv.group(1))

# 3. SOZLESME: koscu ile is akisi AYNI dosya adinda anlasmali.
#
# Iki yerde ayri ayri yazilmis bir dosya adi, bu depodaki tanidik
# kusur sinifi: biri degisir, oteki eski adi okumaya devam eder ve
# hicbir sey kirmizi yanmaz -- alarm yalnizca eksik bilgiyle calar.
# Ad KAYNAKTAN okunuyor, buraya elle yazilmiyor.
_ks = (KOK / "site" / "cikti_sinamalari.py").read_text(encoding="utf-8")
_md = re.search(r'_DUYURU = "([^"]+)"', _ks)
dogru("cikti_sinamalari.py: duyuru dosyasinin adi tanimli", _md is not None)
if _md:
    # Dosya adi akista `SINAMA_DOSYASI` olarak veriliyor, betik onu
    # okuyor. Iki halka da tutuluyor.
    dogru("otomasyon.yml alarmi ayni dosyayi okuyor (" + _md.group(1) + ")",
          _md.group(1) in _oto)
    dogru("alarm.sh dusen-sinama dosyasini ENV'den aliyor",
          "SINAMA_DOSYASI" in _alarm_metni
          and "SINAMA_DOSYASI" in _oto)
# CAGRI ARANIYOR, TANIM DEGIL. "_duyur(" dizgisi `def _duyur(`
# satirinda da gecer, yorum satirina alinmis bir cagrida da --
# ikisinde de iddia yesil kalirdi. Olculdu, mutasyon kacti.
dogru("cikti_sinamalari.py: dusen adlari gercekten yaziliyor",
      re.search(r"(?m)^ {4}_duyur[(]", _ks) is not None
      and "GITHUB_STEP_SUMMARY" in _ks)


# ============================================================
# KABUK DIZGISININ ICINDE CIFT TIRNAK OLMAZ.
#
# Olculdu (2026-10-26): alarm govdesine Turkce bir aciklama
# yazarken icine cift tirnak koydum --
#
#     govde="... sorun "site bayat" degil, "tempo ..." demektir"
#
# Kabuk dizgiyi ilk IC tirnakta KAPATIYOR, sonrakini komut saniyor:
#
#     line 31: bayat degil, tempo: command not found
#     Process completed with exit code 127
#
# Adim `continue-on-error` oldugu icin isi dusurmedi ama ALARM
# CALMADI -- kesinti suresince kayit acilmadi. Calmayan bir alarm,
# alarmsizliktan kotudur; ayni cumle `otomasyon.yml` icinde zaten
# yaziliyor.
#
# YAML cozumleyicisi bunu YAKALAMAZ: metin olarak gecerli, bozuk
# olan KABUK. O yuzden kontrol burada.
# ============================================================
print("")
TIRNAK = chr(34)


def _ikamesiz(metin: str) -> str:
    """`$(...)` icini ATAR -- orada tirnak KENDI baglaminda gecerli.

    `sed 's|^|- |' "$dosya"` gibi bir ikame, cift tirnakli dizginin
    icinde olsa bile kabuk tarafindan ayri cozumleniyor. Onu ihlal
    saymak, dogru yazilmis kodu sikayet etmek olurdu -- ve bu depoda
    yanlis alarm, gercek olani da inandiriciliktan dusuruyor.
    """
    cikti, derinlik, i = [], 0, 0
    while i < len(metin):
        if metin.startswith("$(", i):
            derinlik += 1
            i += 2
            continue
        if derinlik and metin[i] == ")":
            derinlik -= 1
            i += 1
            continue
        if not derinlik:
            cikti.append(metin[i])
        i += 1
    return "".join(cikti)


_kabuk_hata = []
for _yol in sorted(AKIS.glob("*.yml")):
    _satir = _yol.read_text(encoding="utf-8").splitlines()
    _acik = None
    for _i, _s in enumerate(_satir):
        _sade = _s.strip()
        if _acik is None:
            _esit = _sade.find("=" + TIRNAK)
            # `ad="` ile baslayan atama; oncesi degisken adi olmali.
            if _esit > 0 and _sade[:_esit].replace("_", "").isalnum():
                _kalan = _sade[_esit + 2:]
                if _kalan.endswith(TIRNAK):
                    _ic = _kalan[:-1]
                else:
                    _acik = (_yol.name, _sade[:_esit], _i)
                    _ic = _kalan
                if TIRNAK in _ikamesiz(_ic):
                    _kabuk_hata.append(f"{_yol.name}:{_i + 1} "
                                       f"{_sade[:_esit]}=...")
        else:
            _ic = _sade[:-1] if _sade.endswith(TIRNAK) else _sade
            if TIRNAK in _ikamesiz(_ic):
                _kabuk_hata.append(f"{_acik[0]}:{_i + 1} {_acik[1]}=...")
            if _sade.endswith(TIRNAK):
                _acik = None
if _kabuk_hata:
    print("  KABUK DIZGISI ICINDE CIFT TIRNAK:")
    for _h in _kabuk_hata[:6]:
        print(f"    {_h}")
dogru("kabuk dizgilerinde ic cift tirnak yok", not _kabuk_hata)


# ----------------------------------------------------------------------
# HER DENETIM CI'DAN ERISILEBILIR OLMALI
# ----------------------------------------------------------------------
# Sinama bulucu yalnizca `haber_botu` ve `site` altina bakiyor
# (`test_*.py` / `test_*.js`). `mobil/` altindaki bir `.mjs` dosyasi
# IKISINE DE girmiyor, yani kendi basina ATIL olur.
#
# DUZELTME (2026-11-03): bu kural once 'bir AKISTA cagrilmali' diye
# soruyordu ve bu YANLIS olcuttu. Depoda zaten calisan bir desen
# vardi: `site/test_mobil_sozlesme.py` (2026-10-18) sarmalayicisi
# sozlesme sinamasini CI'in buldugu desenden kosturuyor. O deseni
# gormedigim icin akisa IKINCI bir adim ekledim -- ayni karari iki
# yerde almak, bu depoda uc kez kosu dusuren kaliptir. Adim
# kaldirildi, olcut genisletildi.
#
# Dogru soru: bu denetim CI'dan ERISILEBILIR mi -- ister akista
# adiyla cagrilsin, ister bulunabilir bir Python sarmalayici onu
# kostursun.
_DENETIMLER = sorted(
    str(p.relative_to(KOK)).replace(chr(92), chr(47))
    for p in (KOK / 'mobil').glob('*.mjs')
    if 'sinama' in p.name or 'olcum' in p.name
)
_akis_metni = ''.join(
    (_akislar / a).read_text(encoding='utf-8')
    for a in ('otomasyon.yml', 'bilanco.yml'))
# CI'in BULDUGU sarmalayicilar -- kesif deseninin aynisi.
_SARMAL = ''.join(
    p.read_text(encoding='utf-8')
    for k in ('haber_botu', 'site')
    for p in (KOK / k).glob('test_*.py'))
dogru(f'mobil denetimi bulundu ({len(_DENETIMLER)})', bool(_DENETIMLER))
#: Tarayici isteyen olcumler -- CI'da kosamaz, bkz. asagisi.
_TARAYICI_ISTEYEN = ('erisim_olcumu.mjs', 'amblem_olcumu.mjs')
_muaf = []
_denetlenen = []
for _d in _DENETIMLER:
    _ad = _d.rsplit('/', 1)[-1]
    # TARAYICI GEREKTIREN OLCUMLER MUAF -- GEREKCELI, sessiz degil.
    #
    #   erisim_olcumu.mjs   dokunma hedefi ve erisilebilir ad
    #   amblem_olcumu.mjs   amblem karosu ciziliyor ve KIRPILMIYOR mu
    #
    # Ikisi de masaustu Chrome + `expo export` web cikisi + URETILMIS
    # besleme istiyor; ucu de CI'in sinama adiminda yok. Liste ADIYLA
    # yaziliyor ve SAYISI asagida bagli -- yoksa `if True` yapan bir
    # mutasyon butun denetimleri sessizce muaf ederdi.
    if _ad in _TARAYICI_ISTEYEN:
        _muaf.append(_d)
        dogru(f'{_d}: tarayici gerektirdigi icin muaf (gerekceli)', True)
        continue
    _denetlenen.append(_d)
    # YORUMDA GECMEK CAGRILMAK DEGIL: dosya adi gerekce yorumlarinda
    # da duruyor (olculdu, mutasyon kacti). Olcut ya `run:` satiri,
    # ya da sarmalayicinin SINAMA yoluna degmesi.
    _akista = any(f'node {_d}' in x
                  for x in _akis_metni.splitlines()
                  if x.strip().startswith('run:'))
    _sarmalda = f'"{_ad}"' in _SARMAL or f"'{_ad}'" in _SARMAL
    dogru(f'{_d} CI-dan ERISILEBILIR', _akista or _sarmalda)

# HICBIR DENETIM KURALI DEVRE DISI GONDERILMEMELI.
#
# OLCULDU (2026-11-19): bir mutasyon kosusu yarim kalip
# `sozlesme-sinamasi.mjs` icinde `if (false) {` biraktı -- atillik
# kuralini devre disi birakan tam o satir. Sinamalar YESIL donuyordu
# cunku devre disi bir kural hicbir sey otturmez; kalinti yalnizca
# gonderim oncesi elle yaptigim desen taramasiyla goruldu.
#
# Bu, bu deponun en sessiz hata turu: koruma DURUYOR gibi gorunuyor,
# ama hicbir sey olcmuyor. Elle tarama bir yordam degil, bir
# hatirlamadir -- kurala baglaniyor.
#
# OLCUT KOD, YORUM DEGIL: bu dosyanin kendi aciklamasi da `if (false)`
# yaziyor ve ayiklanmasa kural KENDINI yakalardi (bu depoda ayni
# tuzaga iki kez dusuldu).
_KAPALI_KOSUL = ('if (false)', 'if (0)', 'if False:', 'if 0:')
_KAPALI_BULUNAN = []
for _yol in _DENETIMLER:
    _tam = KOK / _yol
    if not _tam.is_file():
        continue
    _m = _tam.read_text(encoding='utf-8', errors='replace')
    _kod = chr(10).join(
        x for x in _m.splitlines()
        if not x.lstrip().startswith(('//', '#', '*', '/*')))
    for _k in _KAPALI_KOSUL:
        if _k in _kod:
            _KAPALI_BULUNAN.append(f'{_yol}: {_k}')
dogru(f'denetimlerde devre disi kosul YOK ({_KAPALI_BULUNAN})',
      not _KAPALI_BULUNAN)
# ATILLIK: tarama gercekten dosya okudu mu? Liste bosalirsa ustteki
# iddia bedava gecerdi.
dogru(f'kapali-kosul taramasi {len(_DENETIMLER)} dosya gordu',
      len(_DENETIMLER) >= 3)

# MUAFIYETIN KAPSAMI DA OLCULUYOR.
# `if _ad == ...` kosulu `if True` yapilirsa her denetim muaf olur ve
# yukaridaki dogrulamalarin HICBIRI kosmaz -- kural sessizce yesil
# kalirdi (olculdu, mutasyon tam buradan kacti).
dogru(f'muaf denetim SAYISI bagli ({_muaf})',
      len(_muaf) == len(_TARAYICI_ISTEYEN))
# SAYI TEK BASINA YETMEZ: liste uzatilarak her sey muaf edilebilir.
# Ust sinir da bagli -- muafiyet kuralin istisnasi, kuralin kendisi
# degil.
dogru(f'muafiyet listesi KISA kaliyor ({len(_TARAYICI_ISTEYEN)})',
      len(_TARAYICI_ISTEYEN) <= 2)
dogru(f'gercekten denetlenen en az iki dosya ({len(_denetlenen)})',
      len(_denetlenen) >= 2)

# HANGI SARMALAYICI NE ZAMAN KOSMALI.
#
# `cikti_sinamalari.py` uretim SONRASI kosturacagi sinamalari
# KAYNAKTAKI yol izine gore seciyor. Iki sarmalayicinin yeri
# BILEREK farkli:
#
#   test_mobil_sozlesme.py -> URETILEN beslemeye bakiyor -> SONRA
#   test_mobil_kaynak.py   -> yalnizca kaynaga bakiyor   -> ONCE
#
# Ikincisi ilk yazimda yanlislikla uretim-sonrasi kumesine de
# giriyordu (aciklama yorumunda o yol izi geciyordu) ve dosyadaki
# yorum "girmiyor" diye IDDIA EDIYORDU. Zararsiz bir cift kosuydu
# ama yorum yanlisti; burada iddia kuralla tutuluyor.
import importlib.util as _iu                           # noqa: E402
_cs_yol = KOK / 'site' / 'cikti_sinamalari.py'
if _cs_yol.is_file():
    _sp = _iu.spec_from_file_location('_cs', _cs_yol)
    _cs = _iu.module_from_spec(_sp)
    _sp.loader.exec_module(_cs)
    _sonra = {p.name for p in _cs.ciktiya_bakan()}
    dogru('sozlesme sarmalayicisi URETIM SONRASI kumesinde',
          'test_mobil_sozlesme.py' in _sonra)
    dogru('kaynak sarmalayicisi uretim sonrasi kumesinde DEGIL',
          'test_mobil_kaynak.py' not in _sonra)

# ----------------------------------------------------------------------
# ALARM: IKI AKISTA DA VAR MI, IPTALI DE KAPSIYOR MU
# ----------------------------------------------------------------------
# Olculdu (2026-11-03):
#   * `bilanco.yml`de 'duyur' gecen TEK BIR adim yoktu. Gunde bir
#     kosan hat sessizce dusuyordu -- kosu #65 tam boyle kayboldu
#     (25 sayfa, 7 sektor, 25 goc).
#   * Son 40 kosunun ikisi 'cancelled' bitti ve ikisi de alarmin
#     disinda kaldi: GitHub'da iptal `failure()` SAYILMIYOR. Biri
#     zararsizdi, oteki degil -- #2468'de uretim adimi ortasinda
#     kesildi ve o cevrimde site guncellenmedi.
import subprocess as _sp                                  # noqa: E402

_ALARM = KOK / '.github' / 'alarm.sh'
# --------------------------------------------------------------------
# 11. CIKTIYA BAKAN ADIM, CIKTIYI URETEN ADIMA BAGLI OLMALI.
#
# OLCULDU (2026-11-24). Bilanco akisi bozuk bir sayfa yayimladi;
# otomasyonun sinama adimi kirmiziya dondu ve URETIM adimi ATLANDI
# (`if` tasimiyor). `site/cikti` gitignore'da, yani hic olusmadi.
# Ardindan `always()` ile kosan iki adim yoklugu KUSUR diye
# bildirdi:
#
#   beyan_denetimi -> "gizlilik sayfasi uretilmemis" -> KIRMIZI
#   yorum_denetimi -> "hicbir yorum sayfada basilmamis", cikis 0
#                     -- HICBIR SEY olcmeyen bir yesil
#
# Alarm kaydi (#36) gercek sebebin yanina alakasiz bir adim daha
# yazdi. Yoklugu kusur sanmak taniyi bozuyor -- bu depoda
# "atillik korumasi icerikten bagimsiz olmali" diye yazili bir
# kusur sinifinin tersi: burada MESRU yokluk kusur sayildi.
#
# OLCUT ELLE TUTULAN LISTE DEGIL, BETIGIN KENDI AGACI: adimin
# kostugu Python dosyasi cikti dizinini kuruyorsa (`CIKTI` adini
# baglayan bir atama) o adim ureten adimin sonucuna bagli olmali.
# Yeni bir cikti denetimi eklendigi gun kural onu kendiliginden
# kapsiyor.
# --------------------------------------------------------------------
print('')
import ast as _ast                                     # noqa: E402
import re as _re                                       # noqa: E402


def _ciktiya_bakar(yol: pathlib.Path) -> bool:
    """Betik INSA CIKTISINI okuyor mu -- AGACTAN, metinden degil.

    Dort yoldan biri yetiyor. Tek yola bakmak YETMEDI: ilk yazim
    yalnizca `CIKTI` adini baglayan atamayi ariyordu ve
    `bildirim_gonder.py` kapsam DISINDA kaldi -- cunku o, yolu
    satir ici kuruyor (`SITE / "cikti"`). Tutulmayan bir kapi bir
    gun kaldirilir; kural kapinin tamamini tutmali.
    """
    try:
        agac = _ast.parse(yol.read_text(encoding="utf-8-sig"))
    except (OSError, SyntaxError):
        return False
    for n in _ast.walk(agac):
        # 1. `X = ... / "cikti"` ya da satir ici `SITE / "cikti"`
        if isinstance(n, _ast.BinOp) and isinstance(n.op, _ast.Div):
            for yan in (n.left, n.right):
                if (isinstance(yan, _ast.Constant)
                        and yan.value == "cikti"):
                    return True
        # 2. `CIKTI` adini baglayan atama
        if isinstance(n, _ast.Assign):
            for t in n.targets:
                if isinstance(t, _ast.Name) and t.id == "CIKTI":
                    return True
        # 3. baska modulden `CIKTI` almak
        if isinstance(n, _ast.ImportFrom):
            if any(a.name == "CIKTI" for a in n.names):
                return True
        # 4. `modul.CIKTI`
        if isinstance(n, _ast.Attribute) and n.attr == "CIKTI":
            return True
    return False


_oto_d = cozulen.get("otomasyon.yml") or {}
_adimlar = ((_oto_d.get("jobs") or {}).get("calistir")
            or {}).get("steps") or []
# URETEN ADIM: kimligi olan ve `calistir.py` kosan adim.
_ureten = [a.get("id") for a in _adimlar
           if isinstance(a, dict) and a.get("id")
           and "calistir.py" in str(a.get("run"))]
dogru("otomasyon.yml: ureten adimin KIMLIGI var", len(_ureten) == 1)
_kimlik = _ureten[0] if _ureten else ""

_bakanlar = 0
for _a in _adimlar:
    if not isinstance(_a, dict):
        continue
    _run = str(_a.get("run") or "")
    _betikler = [KOK / m for m in _re.findall(r"python\s+(\S+\.py)",
                                              _run)]
    if not any(_ciktiya_bakar(_b) for _b in _betikler):
        continue
    _bakanlar += 1
    _kosul = str(_a.get("if") or "")
    _adim_adi = _a.get("name") or "(adsiz)"
    dogru(f"otomasyon.yml/{_adim_adi}: ciktiya bakan adim "
          f"`{_kimlik}` sonucuna bagli",
          f"steps.{_kimlik}.outcome" in _kosul)

# OLCUTUN KENDISI IKI YONDE SINANIYOR.
#
# "En az iki adim bulundu" YETMEDI -- bir mutasyon turunda bu
# yakalandi: satir ici yol taniyan dal kapatilinca
# `bildirim_gonder.py` kapsam DISINA cikti ama sayi hala 2'ydi ve
# kural YESIL kaldi. Yani kapi duruyordu, onu tutan kural yoktu.
#
# Iki ornek ELLE secildi ve ikisi de GERCEK: biri yolu satir ici
# kuruyor, oteki cikti dizinine hic bakmiyor.
dogru("olcut satir ici `SITE / \"cikti\"` yolunu DA goruyor",
      _ciktiya_bakar(KOK / "haber_botu" / "bildirim_gonder.py"))
dogru("olcut cikti dizinine bakmayan betigi SAYMIYOR",
      not _ciktiya_bakar(KOK / "haber_botu" / "beyin.py"))

# KURAL ATIL OLMAMALI: cikti denetimi yapan en az iki adim var.
dogru("ciktiya bakan adim sayisi >= 2 (kural atil degil)",
      _bakanlar >= 2)
print(f"         ciktiya bakan adim: {_bakanlar}")


# --------------------------------------------------------------------
# 12. GERI YAZAN ISIN TAVANI NORMAL KOSUYU KESMEMELI.
#
# OLCULDU (2026-11-25, son 60 otomasyon kosusu):
#
#   basarili is suresi  ortanca 22,7 dk   en uzun 24,5 dk
#   IPTAL edilen        en kisa 25,1 dk   ortanca 25,7 dk
#
# Tavan 25 idi; yani iptal edilen her kosu TAM TAVANDA kesilmis.
# Son 60 kosunun 8'i (%13) boyle gitti ve kesilen adim her
# seferinde "Veri topla ve icerik uret" -- URETIM ORTASINDA.
# O cevrimde uretilen icerik kayboldu.
#
# AYNI DERS `bilanco.yml`de ZATEN YAZILIYDI (tavan 50 -> 330,
# gerekcesi "50 dakika ISE YETMIYORDU") ve buraya yayilmamisti.
#
# OLCUT TEK AKIS DEGIL, GERI YAZAN HER IS: `git push` calistiran
# bir is kesilirse o cevrimin urettigi sey kaybolur. Yeni bir
# akis geri yazmaya basladigi gun kural onu kendiliginden
# kapsiyor.
#
# ALT SINIR 40: olculen en uzun isin (24,5 dk) ~1,6 kati. Sabit
# bir sayi, cunku CI suresi akis dosyasindan OLCULEMEZ -- olcum
# tavanin yanina yorum olarak yazili. Buradaki is, sessizce
# yeniden daraltilmasini engellemek.
#
# TAVAN YINE ZORUNLU: es zamanlilik `cancel-in-progress: false`,
# yani takilan bir kosu kuyrugu bekletiyor. Sinirsiz birakmak
# (tavani tumden silmek) de kabul edilmiyor.
# --------------------------------------------------------------------
print('')
TAVAN_ALT_SINIR = 40

# ALT SINIR, SABITTEN DEGIL OLCULEN OLAYDAN capalaniyor.
#
# Mutasyon ilk yazimi yakaladi: sabit 1'e indirildiginde butun
# iddialar YESIL kaliyordu, yani sinirin kendisini hicbir sey
# tutmuyordu. Ayni desen `test_seri_sinirlari.py` icinde de
# yazili: "olculen olayin sekli, sabitten BAGIMSIZ".
#
# OLCULEN OLAY: 25 dakikalik tavan, isi 24,5 dakika suren normal
# kosulari kesti. Yani alt sinir 25'i REDDETMELI.
dogru(f'alt sinir olculen olayi reddediyor ({TAVAN_ALT_SINIR} > 25 dk)',
      TAVAN_ALT_SINIR > 25)
dogru(f'alt sinir makul bantta ({TAVAN_ALT_SINIR}) -- uygulanamaz degil',
      TAVAN_ALT_SINIR <= 120)
_geri_yazan = 0
_zamanli = 0
for _ad, _d in sorted(cozulen.items()):
    if not isinstance(_d, dict):
        continue
    for _is, _isi in (_d.get("jobs") or {}).items():
        if not isinstance(_isi, dict):
            continue
        _adimlar = _isi.get("steps") or []
        if not any("git push" in str(a.get("run"))
                   for a in _adimlar if isinstance(a, dict)):
            continue
        _geri_yazan += 1
        _tavan = _isi.get("timeout-minutes")
        # HER geri yazan is SINIRLI olmali: tavansiz bir is
        # GitHub'in 360 dakikalik varsayilaniyla kosar ve es
        # zamanlilik kuyrugunu alti saat bekletebilir.
        dogru(f"{_ad}/{_is}: geri yazan isin TAVANI var",
              isinstance(_tavan, int))
        # DEGER YALNIZCA ZAMANLI ISLERDE denetlenir.
        #
        # ILK YAZIMIM 40'i HER geri yazan ise dayatiyordu ve
        # OLCUM BUNU CURUTTU: `kavram_gorseli.yml` elle
        # tetiklenen bir arac ve is suresi ortanca 0,4 dk
        # (en uzun 0,9). Ona 40 dakika alt sinir koymak,
        # olculmemis bir sayiyi dayatmak olurdu -- bu depoda
        # "tek sabit butun isleri paylasamaz" diye iki kez
        # yazilmis bir kusur sinifi (`PAY`, `GERILEME_ESIGI`).
        #
        # AYRIM TURETILMIS, ELLE YAZILMAMIS: `schedule`
        # tetikleyicisi olan is tam bir uretim cevrimi tasiyor;
        # elle calistirilan arac tasimaz.
        if not tetik(_d).get("schedule"):
            continue
        _zamanli += 1
        dogru(f"{_ad}/{_is}: zamanli isin tavani >= {TAVAN_ALT_SINIR} dk "
              f"(olculen en uzun is 24,5 dk)",
              isinstance(_tavan, int) and _tavan >= TAVAN_ALT_SINIR)

# KURAL ATIL OLMAMALI -- IKI OLCUT, IKI SAYAC.
#
# Tek sayac yetmez: `schedule` suzgeci yanlislikla hicbir isi
# gecirmez hale gelse `_geri_yazan` yine 3 olurdu ve DEGER
# denetimi sessizce atil kalirdi.
dogru('geri yazan is sayisi >= 3 (sinir kurali atil degil)',
      _geri_yazan >= 3)
dogru('zamanli geri yazan is sayisi >= 2 (deger kurali atil degil)',
      _zamanli >= 2)
print(f'         geri yazan is: {_geri_yazan}, zamanli: {_zamanli}')

dogru('alarm betigi var', _ALARM.is_file())

for _ad in ('otomasyon.yml', 'bilanco.yml'):
    _t = (_akislar / _ad).read_text(encoding='utf-8')
    _satir = _t.splitlines()
    # DUYURU ADIMI VAR MI
    dogru(f'{_ad}: kirmizi kosu duyuruluyor',
          'Kırmızı koşuyu duyur' in _t)
    # IPTAL DE KAPSANIYOR MU -- olcut `if:` satiri.
    dogru(f'{_ad}: iptal de duyuruluyor (failure() || cancelled())',
          any('failure() || cancelled()' in x for x in _satir
              if x.strip().startswith('if:')))
    # MANTIK KOPYALANMAMIS OLMALI: akista satir ici kayit acma yok.
    _bolum = _t.split('Kırmızı koşuyu duyur')[-1][:1200]
    dogru(f'{_ad}: duyuru mantigi KOPYALANMAMIS (betik cagriliyor)',
          'alarm.sh' in _bolum and 'gh issue create' not in _bolum)
    # SAGLIGA DONUNCE KAPANIYOR MU
    dogru(f'{_ad}: saglikta alarm kapaniyor',
          'Sağlığa dönünce alarmı kapat' in _t)

# IKI AKIS AYRI ETIKET KULLANMALI: ortak etiket, bir hat yesile
# donunce otekinin alarmini da kapatirdi.
_eti = {}
for _ad in ('otomasyon.yml', 'bilanco.yml'):
    _t = (_akislar / _ad).read_text(encoding='utf-8')
    # OLCUT ENV SATIRI: ilk yazimda yorum icindeki 'ETIKET:' de
    # kumeye giriyordu ve karsilastirmayi kirletiyordu.
    _eti[_ad] = {x.split('ETIKET:')[1].strip()
                 for x in _t.splitlines()
                 if x.strip().startswith('ETIKET:')}
dogru(f'akislar AYRI etiket kullaniyor ({_eti})',
      bool(_eti['otomasyon.yml']) and bool(_eti['bilanco.yml'])
      and not (_eti['otomasyon.yml'] & _eti['bilanco.yml']))

# BETIK GERCEKTEN CALISIYOR MU -- KURU CALISTIRMA.
#
# Alarm, her sey bozuldugunda haber veren sey; gercekten tetikleyip
# denemek her denemede bir kayit acmak demekti. `KURU=1` hicbir `gh`
# cagrisi yapmadan govdeyi basiyor.
if _ALARM.is_file() and _shutil.which('bash'):
    _ortam = dict(_os.environ)
    _ortam.update({'KIP': 'duyur', 'DEPO': 'sahip/depo',
                   'KOSU_ID': '999', 'SUNUCU': 'https://github.com',
                   'OLAY': 'schedule', 'SHA': 'deadbeef',
                   'BASLIK': 'sinama basligi', 'ETIKET': 'sinama',
                   'KURU': '1'})
    _k = _sp.run([_shutil.which('bash'), str(_ALARM)], env=_ortam,
                 capture_output=True, text=True, encoding='utf-8',
                 errors='replace', timeout=120, cwd=str(KOK))
    dogru('alarm betigi kuru kipte cikis 0', _k.returncode == 0)
    _c = _k.stdout or ''
    for _beklenen in ('actions/runs/999', 'schedule', 'deadbeef',
                      'Düşen adımlar', 'sinama basligi'):
        dogru(f'kuru govde {_beklenen!r} iceriyor', _beklenen in _c)
    # HICBIR GERCEK CAGRI YAPILMAMALI.
    dogru('kuru kipte gercek `gh issue` cagrisi YOK',
          'gh issue create' not in _c.replace('KURU: gh issue', ''))
# ----------------------------------------------------------------------
# BILANCO CRON: AYLAR TEK LISTE OLMALI
# ----------------------------------------------------------------------
# Bildirim aylarinda gunde uc kez kosuluyor (gerekcesi dosyanin
# kendisinde: kota gerekcesi oldu, baglayici kisit artik KAYNAK).
# Saat eklemek kolay, ay listesini birlikte guncellemeyi unutmak
# da kolay -- o zaman gunun biri bildirim ayinda kosar, oteki
# kosmaz ve fark yalnizca aylar sonra gorunur.
_bil = (_akislar / 'bilanco.yml').read_text(encoding='utf-8')
_cronlar = [x.split('cron:')[1].strip().strip(chr(34)).strip(chr(39))
            for x in _bil.splitlines() if x.strip().startswith('- cron:')]
dogru(f'bilanco.yml birden cok cron tasiyor ({len(_cronlar)})',
      len(_cronlar) >= 2)
_aylar = {c.split()[3] for c in _cronlar if len(c.split()) >= 5}
dogru(f'butun cron girdileri AYNI ay listesini kullaniyor ({_aylar})',
      len(_aylar) == 1)
# Saatler FARKLI olmali: ayni saate iki giris, tek kosu demek.
_saatler = [c.split()[1] for c in _cronlar if len(c.split()) >= 5]
dogru(f'cron saatleri birbirinden farkli ({_saatler})',
      len(_saatler) == len(set(_saatler)))
# ----------------------------------------------------------------------
# AY ALANI SINIRLI OLAN AKISIN BULUT TETIGI OLMALI
# ----------------------------------------------------------------------
# OLCULDU (2026-12-16). `bilanco.yml` 2026-12-04'ten beri HIC kosmadi
# -- 12 gun. Ayni aralikta `otomasyon.yml` gunde ~35 kez kostu:
#
#     otomasyon.yml   repository_dispatch 35/gun + schedule 1-3/gun
#     bilanco.yml     repository_dispatch    YOK + schedule 0/gun
#
# Sebep sans degil TAKVIM: bilanco cron'unun AY alani
# `2,3,4,5,7,8,10,11` ve 12 listede YOK (1, 6, 9 da yok). Yani
# Aralik'ta takvim tasarim geregi hic atesleme yapmiyor. O aylarin
# tek kapsamasi YEREL nobetciydi ve makine kapaninca kapsama kapandi.
#
# KURAL (TURETILMIS, bilancoya ozel DEGIL): ay alani sinirlanmis her
# akis, sinirladigi aylarda KAPSAMASIZ kalir. O bosluk ancak OLCUME
# dayali bir tetikle kapanir -- `repository_dispatch`.
#
# SINIRI: yalnizca AY alanina bakiyor. Gun/hafta kisitlari da bosluk
# uretebilir ama `otomasyon.yml` bunlari BIRLESIK kosularla
# kapatiyor (`1-5` + `0,6` butun haftayi oruyor) ve birlesim
# kapsamini hesaplamak bu iddianin isi degil. Olculen ariza AY
# alanindaydi; iddia da oraya capali.
for _p in sorted(_akislar.glob("*.yml")):
    _d = cozulen.get(_p.name) or {}
    _t = tetik(_d)
    _c = [x for x in cronlar(_d) if len(x.split()) >= 5]
    if not _c:
        continue                      # takvimi yok -- kural baglamiyor
    _ay = {x.split()[3] for x in _c}
    if _ay == {"*"}:
        continue                      # her ay kosuyor -- bosluk yok
    dogru(f"{_p.name} ay alani sinirli ({sorted(_ay)}) -- bulut tetigi VAR",
          "repository_dispatch" in _t)

# ----------------------------------------------------------------------
# TETIK OLAY ADI SOZLESMESI: worker.js <-> is akisi
# ----------------------------------------------------------------------
# `repository_dispatch` yanlis `event_type` ile de 204 DONER: GitHub
# istegi kabul eder, hicbir akis eslesmez ve HICBIR SEY KOSMAZ. Bu
# depoda olculmus kusur ("tetik kabulu sonuc degil": 27 bosa
# tetikleme, 4,3 saat sessiz kesinti).
#
# Iki dosya arasinda tip denetimi YOK -- biri yeniden adlandirilirsa
# oteki sessizce bosa calisir. Bu iddia sozlesmeyi tutuyor.
_worker = (KOK / "site" / "worker.js").read_text(encoding="utf-8")
_olaylar = set(re.findall(r'event_type:' + chr(32) + r'*"([a-z_-]+)"', _worker))
dogru(f"worker.js en az iki olay adi gonderiyor ({sorted(_olaylar)})",
      len(_olaylar) >= 2)
_kabul = set()
for _p in sorted(_akislar.glob("*.yml")):
    _rd = (tetik(cozulen.get(_p.name) or {}) or {}).get("repository_dispatch")
    if isinstance(_rd, dict):
        _kabul |= set(_rd.get("types") or [])
for _o in sorted(_olaylar):
    dogru(f"worker.js'in gonderdigi '{_o}' olayini bir akis KABUL EDIYOR",
          _o in _kabul)
for _o in sorted(_kabul):
    dogru(f"akisin kabul ettigi '{_o}' olayini worker.js GONDERIYOR",
          _o in _olaylar)

# BILANCO AKISI SITEYI EN TAZE VERITABANIYLA KURUYOR. Olculdu
# (2026-12-16): checkout anindaki veritabaniyla kurup dagitti ve ana
# otomasyonun az once dagittigi graf duzeltmesini canlidan geri aldi.
# Ölçüt SIRA: tazeleme `insa.py`den ONCE ayni adimda olmali.
_bil_adim = [a for is_ in ((cozulen.get("bilanco.yml") or {}).get("jobs")
                           or {}).values()
             for a in (is_.get("steps") or [])]
# `_kod` dosyanin ilerisinde baska bir degiskenle eziliyor; aciklama
# satirlari burada ayiklaniyor.
_kur = ["\n".join(x for x in (a.get("run") or "").splitlines()
                  if not x.lstrip().startswith("#"))
        for a in _bil_adim if "site/insa.py" in (a.get("run") or "")]
dogru(f"bilanco.yml siteyi kuruyor ({len(_kur)})", len(_kur) >= 1)
for _r in _kur:
    # Veritabani parcalar halinde (2026-12-21): origin'deki parca
    # dizini aciliyor ve dogrulanarak birlestiriliyor.
    _i = _r.find('git archive "origin/')
    _j = _r.find("db_parca.py birlestir")
    dogru("bilanco.yml insa'dan ONCE origin'deki veritabanini aliyor",
          0 <= _i < _j < _r.find("site/insa.py")
          and "haber_botu/netaris_db_parca" in _r[_i:_j])

print(f"\n{_gecti} gecti, {_kaldi} kaldi")
sys.exit(1 if _kaldi else 0)