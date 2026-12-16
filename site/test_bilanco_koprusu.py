# -*- coding: utf-8 -*-
"""BILANCO KOPRUSU: ureten ile okuyan AYNI ALANI konusuyor mu?

BU DOSYA NEDEN VAR
------------------
Olculdu (2026-12-16): bilanco hatti 2026-12-04'ten beri HIC kosmadi --
12 gun. Ayni aralikta haber akisi gunde ~35 kez kostu. Fark sans
degil MEKANIZMAYDI:

    otomasyon.yml   repository_dispatch 35/gun + schedule 1-3/gun
    bilanco.yml     repository_dispatch    YOK + schedule 0/gun

Iki sebep ust uste bindi:

  1. `bilanco.yml` cron'unun AY alani `2,3,4,5,7,8,10,11` -- 12 YOK
     (1, 6 ve 9 da yok). Aralik'ta takvim tasarim geregi hic
     atesleme yapmiyor.
  2. Sessiz aylari yalnizca BU MAKINEDEKI yerel nobetci kapatiyordu.
     Makine kapaninca kapsama da kapandi.

Kopru bunu kapatiyor: Worker nobetcisi `istatistik.json` icindeki
`bilanco_bakis` alanini okuyup bayatsa GitHub'i tetikliyor.

KOPRUNUN SESSIZ OLUM BICIMI
---------------------------
Nobetci, alani OKUYAMAZSA tetiklemiyor -- ve bu BILINCLI: "bilinmiyor"
ile "bayat" ayni sey degil, bilinmezlikte tetiklemek her on dakikada
bir bosuna kosu baslatmak olurdu.

Ama ayni tasarim, kopruyu sessizce olduren bir yol da aciyor: alan
URETILMEZSE nobetci sonsuza kadar "bilinmiyor" der, hicbir sey
patlamaz ve hat yine durur. Yani `insa.py` alani yazmayi birakirsa
kusur GORUNMEZ.

Bu depoda yazili kusur sinifi: "veri var, bag yok" -- olcut, uretilen
CIKTIDA saymaktir. Asagidaki iddialar tam olarak bunu yapiyor.

Calistirma:  python site/test_bilanco_koprusu.py
"""

from __future__ import annotations

import ast
import datetime as dt
import io
import json
import pathlib
import re
import sys
import tempfile

_SITE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(_SITE))

_gecti = 0
_kaldi = 0


def esit(bulunan, beklenen, aciklama: str) -> None:
    global _gecti, _kaldi
    if bulunan == beklenen:
        _gecti += 1
        print(f"  gecti  {aciklama}")
    else:
        _kaldi += 1
        print(f"  KALDI  {aciklama}")
        print(f"         beklenen: {beklenen!r}")
        print(f"         bulunan : {bulunan!r}")


def dogru(aciklama: str, kosul) -> None:
    esit(bool(kosul), True, aciklama)


import insa  # noqa: E402

_KOK = _SITE.parent
_WORKER = _SITE / "worker.js"
_CIKTI = _SITE / "cikti" / "statik" / "istatistik.json"

print("1) URETEN: `insa.bilanco_nobet_ozeti` defteri okuyor")

# GERCEK DEFTER okunuyor -- uydurma veriyle gecen bir iddia,
# defterin alan adi degisince sessizce yesil kalirdi.
_ozet = insa.bilanco_nobet_ozeti()
dogru("defter okunabiliyor ve `bilanco_bakis` uretiyor",
      "bilanco_bakis" in _ozet)
dogru("`bilanco_acik` da uretiliyor", "bilanco_acik" in _ozet)
if "bilanco_bakis" in _ozet:
    try:
        _t = dt.datetime.fromisoformat(_ozet["bilanco_bakis"])
        dogru(f"bakis ani AYRISTIRILABILIR ISO ({_ozet['bilanco_bakis']})",
              True)
        # Worker `Date.parse` ile okuyor; saat dilimi TASINMALI, yoksa
        # tarayici onu yerel saat sayar ve yas saatlerce kayar.
        dogru("bakis aninda saat dilimi var (Date.parse kaymasin)",
              _t.tzinfo is not None)
    except ValueError:
        dogru(f"bakis ani AYRISTIRILABILIR ISO "
              f"({_ozet['bilanco_bakis']!r})", False)
dogru("`bilanco_acik` mantiksal (JSON'da true/false olsun)",
      isinstance(_ozet.get("bilanco_acik"), bool))

print("\n2) BILINMIYOR ILE BAYAT AYRI: bozuk defter alan URETMIYOR")

# Nobetci alani goremezse TETIKLEMIYOR. O yuzden bozuk defter
# "bakis cok eski" gibi degil, HIC ALAN YOK gibi gorunmeli.
# GECICI DEFTER GECICI DIZINDE -- `site/cikti` ICINDE DEGIL.
#
# OLCULDU (2026-12-16): ilk yazim defteri `site/cikti` altina yaziyor,
# dizini `mkdir(parents=True)` ile OLUSTURUYOR, sonunda dosyayi silip
# DIZINI BIRAKIYORDU. CI'da `site/cikti` yok; `test_zaman_bombasi.py`
# bu dosyayi `site/` sinamalarindan ONCE kosturuyor, ardindan
# `test_aciklama.py` bos dizini uretilmis site sanip "0 sayfa" ile
# KIRMIZI donuyordu. Haber hatti 12:29'dan itibaren her kosuda dustu,
# site ~7 saat yayimlanmadi. Yerelde gorunmedi: gelistiricide
# `site/cikti` zaten var. Kural (otomasyon.yml): sinama urunun
# ciktisina dokunmaz.
_asil = insa.BILANCO_NOBET
_gdizin = tempfile.TemporaryDirectory()
try:
    _yok = pathlib.Path(_gdizin.name) / "__olmayan_defter__.json"
    insa.BILANCO_NOBET = _yok
    esit(insa.bilanco_nobet_ozeti(), {}, "defter YOKSA alan uretilmiyor")

    _gecici = pathlib.Path(_gdizin.name) / "__bozuk_defter__.json"
    _gecici.write_text("{bozuk json", encoding="utf-8")
    insa.BILANCO_NOBET = _gecici
    esit(insa.bilanco_nobet_ozeti(), {}, "defter BOZUKSA alan uretilmiyor")

    _gecici.write_text(json.dumps({"acik": True}), encoding="utf-8")
    esit(insa.bilanco_nobet_ozeti(), {},
         "bakis ani YOKSA alan uretilmiyor (acik tek basina yetmez)")

    # DUSME SIRASI: `son_bakis` yoksa `acilis_ani` okunuyor. Eski
    # defterlerde `son_bakis` yazilmiyordu; o kayitta da kopru
    # calismali.
    _gecici.write_text(json.dumps({"acilis_ani": "2026-12-04T01:24:22+00:00",
                                   "acik": False}), encoding="utf-8")
    esit(insa.bilanco_nobet_ozeti().get("bilanco_bakis"),
         "2026-12-04T01:24:22+00:00",
         "`son_bakis` yoksa `acilis_ani`na dusuyor")

    # BOS DIZGI DE YOK SAYILIYOR: "" ISO degil, `Date.parse` NaN doner
    # ve nobetci yine bilinmiyor derdi -- alan hic uretilmesin.
    _gecici.write_text(json.dumps({"son_bakis": "", "acik": False}),
                       encoding="utf-8")
    esit(insa.bilanco_nobet_ozeti(), {}, "bakis ani BOS DIZGIYSE alan yok")

    # Liste/dizgi gibi beklenmeyen govde de cokertmemeli.
    _gecici.write_text(json.dumps(["a", "b"]), encoding="utf-8")
    esit(insa.bilanco_nobet_ozeti(), {}, "defter LISTEYSE cokmuyor")
finally:
    insa.BILANCO_NOBET = _asil
    _gdizin.cleanup()

print("\n3) SOZLESME: ureten ile OKUYAN ayni alan adini kullaniyor")

# OLCUT IKI DOSYA ARASINDA. Python alan adini degistirirse JavaScript
# bunu GOREMEZ: JSON calisma aninda geliyor, tip denetimi yok. Ad
# ayrisirsa nobetci sonsuza kadar "bilinmiyor" der ve HICBIR SEY
# patlamaz -- koprunun sessiz olum bicimi tam olarak budur.
_w = _WORKER.read_text(encoding="utf-8")
for _alan in ("bilanco_bakis", "bilanco_acik"):
    dogru(f"worker.js `{_alan}` alanini okuyor",
          re.search(r"\bg\s*&&\s*g\." + _alan + r"\b", _w) is not None
          or re.search(r"\bg\." + _alan + r"\b", _w) is not None)
    dogru(f"`{_alan}` ureten tarafta da var", _alan in _ozet)

# Nobetci GERCEKTEN baglanmis mi: fonksiyon dogru olsa bile
# zamanlayiciya baglanmamissa HIC KOSMAZ.
_zam = _w[_w.index("async scheduled("):_w.index("async fetch(")]
dogru("bilanco nobetcisi zamanlayiciya bagli",
      "ctx.waitUntil(bilancoNobeti(env))" in _zam)

# URETICI ALANI GERCEKTEN EKLIYOR MU -- OLCUT AST.
#
# Asagidaki 4. bolum uretilen ciktida SAYIYOR ve son kanit odur; ama
# o iddia ancak TAM BIR YENIDEN KURULUMDAN sonra kirmizi yanar
# (dakikalar surer). Bu iddia ayni kusuru ANINDA yakaliyor:
# `site_istatistigi` ozeti cagirmayi birakirsa alan ciktiya hic
# girmez.
#
# OLCUT METIN DEGIL AST: bu dosyanin kendi aciklamalari da islev
# adini tasiyor, yani dizgi aramasi kendi notunu yakalardi.
_agac = ast.parse((_SITE / "insa.py").read_text(encoding="utf-8-sig"))
_islev = next((d for d in ast.walk(_agac)
               if isinstance(d, ast.FunctionDef)
               and d.name == "site_istatistigi"), None)
dogru("`site_istatistigi` islevi bulundu", _islev is not None)
if _islev is not None:
    _cagrilar = {c.func.id for c in ast.walk(_islev)
                 if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)}
    dogru("`site_istatistigi` ozet islevini CAGIRIYOR",
          "bilanco_nobet_ozeti" in _cagrilar)
    # Sozlukte ACILARAK kullanilmali (`**`): cagrilip sonucu atilsa
    # yukaridaki iddia yine gecerdi.
    _acilan = any(k is None for d in ast.walk(_islev)
                  if isinstance(d, ast.Dict) for k in d.keys)
    dogru("ozet sozluge ACILARAK ekleniyor (**)", _acilan)

print("\n4) URETILEN CIKTIDA GERCEKTEN VAR MI")

if not _CIKTI.exists():
    print("  ATLANDI  cikti yok -- once `python site/insa.py`")
else:
    _g = json.loads(_CIKTI.read_text(encoding="utf-8"))
    # SAYMAK: kaynakta islev dogru olsa bile `site_istatistigi`
    # onu CAGIRMAZSA alan ciktiya girmez ve kopru olu kalir.
    dogru("`bilanco_bakis` yayimlanan istatistik.json ICINDE",
          isinstance(_g.get("bilanco_bakis"), str)
          and bool(_g.get("bilanco_bakis")))
    dogru("`bilanco_acik` yayimlanan istatistik.json ICINDE",
          isinstance(_g.get("bilanco_acik"), bool))
    # Haber koprusunun alani BOZULMAMIS olmali: ikisi ayni dosyada.
    dogru("haberin `uretim` alani YERINDE duruyor",
          isinstance(_g.get("uretim"), str) and bool(_g.get("uretim")))
    if isinstance(_g.get("bilanco_bakis"), str):
        try:
            dt.datetime.fromisoformat(_g["bilanco_bakis"])
            dogru("ciktidaki bakis ani AYRISTIRILABILIR", True)
        except ValueError:
            dogru(f"ciktidaki bakis ani AYRISTIRILABILIR "
                  f"({_g['bilanco_bakis']!r})", False)

print(f"\n{_gecti} gecti, {_kaldi} kaldi")
sys.exit(1 if _kaldi else 0)
