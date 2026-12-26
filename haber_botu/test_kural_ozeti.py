# -*- coding: utf-8 -*-
"""Tekrar tekrar reddedilen eski bilanco sayfasi KURAL OZETIYLE yenilenir.

OLCULDU (2026-12-26): defter revizyonu 150 sayfayi bayatlatti, yeniden
uretim 135'ini yeniledi. Yedi sayfa (YAPRK, KATMR, EYGYO, RTALB, DOFRB,
RODRG, EUKYO) her gece oran yonu kapisinda reddedildi ve "yorumsuz sayfa
yayimlanmiyor" karari yuzunden ESKI tablolariyla yayinda kaldi. YAPRK
hasilati canlida +%13,3, defterde -%12,7 -- isaret bile ters.

Korunan iddialar:
  * sayac yalnizca ICERIK retlerini sayar; kota/saglayici retleri
    sayfanin kusuru degildir;
  * kural ozeti `one_cikan.bulgular` maddelerinden kurulur, her iki
    yondan da alir, bossa bos doner;
  * `sirket_isle(kural=True)` model CAGIRMAZ ve ayni kapilardan gecer;
  * `main` kural yolunu yalnizca defterle bayat (yayindaki) sayfada ve
    esik asildiginda acar.

AG KULLANILMIYOR.
"""

from __future__ import annotations

import ast
import contextlib
import pathlib
import sqlite3
import sys
import tempfile

_KOK = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(_KOK), str(_KOK / "kaynak"), str(_KOK / "analiz"),
                str(_KOK / "ai")]

import one_cikan                       # noqa: E402
import uret_bilanco_sayfa as U         # noqa: E402

_gecti = 0
_kaldi = 0


def esit(a, b, ad):
    global _gecti, _kaldi
    if a == b:
        _gecti += 1
        print(f"  gecti  {ad}")
    else:
        _kaldi += 1
        print(f"  KALDI  {ad}: {a!r} != {b!r}")


print("1. SAYAC YALNIZCA ICERIK RETLERINI SAYIYOR")
with tempfile.TemporaryDirectory() as td:
    vt = pathlib.Path(td) / "t.db"
    with contextlib.closing(sqlite3.connect(vt)) as b, b:
        b.execute("CREATE TABLE ai_ret (id INTEGER PRIMARY KEY, adres TEXT,"
                  " baslik TEXT, neden TEXT, model TEXT, ham TEXT,"
                  " kayit_ani TEXT)")
        for adres, neden in [
            ("bilanco:YAPRK:2026 3. çeyrek", "oran yönü: geçiş yönü çelişiyor"),
            ("bilanco:YAPRK:2026 3. çeyrek", "çelişkili yön: net_borc"),
            ("bilanco:YAPRK:2026 3. çeyrek", "cloudflare HTTP 429"),
            ("bilanco:YAPRK:2026 3. çeyrek", "saglayici yok (anahtar tanimli degil)"),
            ("bilanco:YAPRK:2026 2. çeyrek", "oran yönü: baska donem"),
            ("bilanco:KATMR:2026 3. çeyrek", "girdide olmayan sayi: 23.3"),
        ]:
            b.execute("INSERT INTO ai_ret (adres, neden) VALUES (?,?)",
                      (adres, neden))
    _eski = U.VT
    U.VT = vt
    try:
        esit(U.icerik_ret_sayisi("YAPRK", "2026 3. çeyrek"), 2,
             "kota ve saglayici retleri sayilmiyor, donem ayri")
        esit(U.icerik_ret_sayisi("yaprk", "2026 3. çeyrek"), 2,
             "kod buyuk harfe cevriliyor")
        esit(U.icerik_ret_sayisi("KATMR", "2026 3. çeyrek"), 1,
             "baska sirketin retleri karismiyor")
        U.VT = pathlib.Path(td) / "yok" / "yok.db"
        esit(U.icerik_ret_sayisi("YAPRK", "2026 3. çeyrek"), 0,
             "veritabani okunamazsa 0 (kural yoluna karar verdirmez)")
    finally:
        U.VT = _eski
esit(U.ICERIK_RET_ESIGI, 2, "esik iki ret")

print("")
print("2. KURAL OZETI BULGULARDAN, IKI YONDEN")
_eski_b = one_cikan.bulgular
B = one_cikan.Bulgu
try:
    one_cikan.bulgular = lambda *a, **k: (
        [B(True, "L1."), B(True, "L2."), B(True, "L3.")],
        [B(False, "A1."), B(None, "N1.")])
    esit(U.kural_ozeti(None, None, {}, {}, ""), "L1. L2. A1. N1.",
         "iki lehte + iki aleyhte/notr")
    one_cikan.bulgular = lambda *a, **k: (
        [B(True, "L1."), B(True, "L2."), B(True, "L3."), B(True, "L4."),
         B(True, "L5.")], [])
    esit(U.kural_ozeti(None, None, {}, {}, ""), "L1. L2. L3. L4.",
         "tek taraf varsa pay ondan dolduruluyor, en cok dort")
    one_cikan.bulgular = lambda *a, **k: ([], [])
    esit(U.kural_ozeti(None, None, {}, {}, ""), "",
         "bulgu yoksa ozet bos (sayfa atlanir)")
finally:
    one_cikan.bulgular = _eski_b

print("")
print("3. KURAL YOLU MODEL CAGIRMIYOR, KAPILAR AYNEN KOSUYOR")
_agac = ast.parse((_KOK / "uret_bilanco_sayfa.py").read_text(encoding="utf-8"))


def _fonk(ad):
    return next(n for n in ast.walk(_agac)
                if isinstance(n, ast.FunctionDef) and n.name == ad)


_si = _fonk("sirket_isle")
esit("kural" in [a.arg for a in _si.args.args + _si.args.kwonlyargs], True,
     "sirket_isle kural parametresi aliyor")
_kural_if = [n for n in ast.walk(_si) if isinstance(n, ast.If)
             and isinstance(n.test, ast.Name) and n.test.id == "kural"]
esit(len(_kural_if), 1, "tek `if kural:` dali var")


def _cagrilar(dugumler):
    return {(c.func.attr if isinstance(c.func, ast.Attribute) else
             getattr(c.func, "id", "")) for d in dugumler
            for c in ast.walk(d) if isinstance(c, ast.Call)}


if _kural_if:
    esit("yorum_uret" in _cagrilar(_kural_if[0].body), False,
         "kural dalinda model cagrisi yok")
    esit("kural_ozeti" in _cagrilar(_kural_if[0].body), True,
         "kural dali kural_ozeti'ni cagiriyor")
    esit("yorum_uret" in _cagrilar(_kural_if[0].orelse), True,
         "model yalnizca else dalinda")
    # Kapilar dalin DISINDA, sonrasinda: iki yol da onlardan geciyor.
    _sonra = _si.body[_si.body.index(_kural_if[0]) + 1:]
    for k in ("ozet_suzgeci", "oran_yonu_kusuru", "yayinlanabilir"):
        esit(k in _cagrilar(_sonra), True, f"{k} kural dalindan sonra kosuyor")

print("")
print("4. MAIN KURAL YOLUNU YALNIZCA BAYAT SAYFADA, ESIKTE ACIYOR")
_m = _fonk("main")
_sic = [c for c in ast.walk(_m) if isinstance(c, ast.Call)
        and getattr(c.func, "id", "") == "sirket_isle"]
esit(len(_sic), 1, "main sirket_isle'yi bir kez cagiriyor")
esit(any(k.arg == "kural" for k in _sic[0].keywords) if _sic else False, True,
     "cagri kural= geciriyor")
_esik_if = [n for n in ast.walk(_m) if isinstance(n, ast.If)
            and isinstance(n.test, ast.Compare)
            and any(isinstance(c, ast.Name) and c.id == "ICERIK_RET_ESIGI"
                    for c in n.test.comparators)
            and isinstance(n.test.ops[0], ast.GtE)]
esit(len(_esik_if), 1, "esik `>= ICERIK_RET_ESIGI` ile karsilastiriliyor")
_dis = [n for n in ast.walk(_m) if isinstance(n, ast.If)
        and isinstance(n.test, ast.Compare)
        and isinstance(n.test.ops[0], ast.In)
        and any(isinstance(c, ast.Name) and c.id == "_defter_ai"
                for c in n.test.comparators)]
esit(bool(_dis) and bool(_esik_if) and any(_esik_if[0] in list(ast.walk(d))
                                            for d in _dis), True,
     "esik kontrolu `in _defter_ai` kosulunun ICINDE")
esit(bool(_dis) and "icerik_ret_sayisi" in _cagrilar(_dis[0].body), True,
     "sayac yalnizca bayat sayfa icin okunuyor")

print("")
if _kaldi:
    print(f"{_gecti} gecti, {_kaldi} KALDI")
    sys.exit(1)
print(f"TUM TESTLER GECTI ({_gecti})")
