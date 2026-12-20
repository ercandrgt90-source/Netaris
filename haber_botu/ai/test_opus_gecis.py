"""Opus 5.5 gecisi: istek bicimi, jeton tavani, kesik cevap, koken kaydi.

AG KULLANMAZ: `httpx.post` sahte yanitla degistiriliyor ve gonderilen
govde yakalaniyor. Sinanan sey modelin cevabi degil, BIZIM gonderdigimiz
istek ve cevabi nasil OKUDUGUMUZ.

NEDEN VAR
---------
OLCULDU (2026-12-20): `claude-opus-5` ile uretilen 309 yorumun 13'u
kelimenin ortasinda bitiyordu. Sebep `max_tokens: 700` -- dusunme
kapatilamayan modelde dusunme jetonlari ayni butceden yeniyor. Kesik
cevap uc adim sonra "cumle bitmiyor" diye eleniyordu ve asil sebep hic
yazilmiyordu.
"""
import os
import pathlib
import sys

KOK = pathlib.Path(__file__).parent
sys.path.insert(0, str(KOK))
sys.path.insert(0, str(KOK.parent / "analiz"))

import httpx  # noqa: E402

# `istemci` anthropic SDK'sini ice aktariyor; SDK CI'da KURULU DEGIL
# (yorumcu ham httpx kullaniyor). Bu sinama yalnizca istemci'nin fiyat
# tablosuna ve sabitlerine bakiyor, SDK'yi hic cagirmiyor.
#
# Olculdu (2026-12-20): bu satir yerelde gecti -- SDK bu makinede
# kurulu -- ve CI'da `ModuleNotFoundError: anthropic` ile hatti
# DAGITIMDAN ONCE durdurdu. Yoksa yerine bos bir golge konuyor.
try:
    import anthropic  # noqa: F401,E402
except ImportError:
    import types
    _golge = types.ModuleType("anthropic")
    _golge.Anthropic = object
    sys.modules["anthropic"] = _golge

import istemci  # noqa: E402
import yorumcu  # noqa: E402

hata = 0
gecen = 0


def sina(ad, kosul):
    global hata, gecen
    if kosul:
        gecen += 1
        print(f"  gecti  {ad}")
    else:
        hata += 1
        print(f"  DUSTU  {ad}")


class _Yanit:
    def __init__(self, govde, kod=200):
        self._g = govde
        self.status_code = kod

    def json(self):
        return self._g

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("x", request=None, response=self)


GIRDI = """Haber: TÜFE: %31,75
Ölçüm: TÜFE yıllık %31,75; önceki %32,87."""
# `yorumla` kisa girdiyi modele hic gondermiyor ("girdi cok kisa").
UZUN = GIRDI + " " + ("dolgu " * 40)
TAM = "TÜFE yıllık %31,75 ile önceki %32,87 seviyesinin altına indi."

_yakalanan = {}


def _sahte_post(yanit_govdesi):
    def post(url, headers=None, json=None, timeout=None, **_):
        _yakalanan.update(url=url, headers=headers or {}, json=json or {},
                          timeout=timeout)
        return _Yanit(yanit_govdesi)
    return post


_eski_post = httpx.post
_eski_anahtar = os.environ.get("ANTHROPIC_API_KEY")
os.environ["ANTHROPIC_API_KEY"] = "sahte"
try:
    # --- 1. ISTEK BICIMI ---
    httpx.post = _sahte_post({
        "model": "claude-opus-5-5", "stop_reason": "end_turn",
        "content": [
            # Dusunme blogu metne KARISMAMALI (display omitted: bos metin
            # ama `thinking` alani var; tur `thinking`).
            {"type": "thinking", "thinking": "", "signature": "x"},
            {"type": "text", "text": TAM},
        ]})
    metin, model, durus = yorumcu._anthropic_cagir(GIRDI, "sistem")
    g = _yakalanan["json"]
    sina("model claude-opus-5-5", g.get("model") == "claude-opus-5-5")
    sina("sabit de claude-opus-5-5", yorumcu.ANTHROPIC_MODEL == "claude-opus-5-5")
    sina("jeton tavani dusunmeye yer birakiyor (>= 4000)",
         g.get("max_tokens", 0) >= 4000)
    sina("Cloudflare tavani ayri kaldi (700)", yorumcu.EN_COK_JETON == 700)
    sina("effort acikca gonderiliyor",
         (g.get("output_config") or {}).get("effort") in
         ("low", "medium", "high", "xhigh", "max"))
    # Opus 5.5: disabled dusunme ve butce 400; ornekleme parametresi 400.
    sina("thinking kapatilmiyor / butce yok",
         (g.get("thinking") or {}).get("type") not in ("disabled", "enabled"))
    sina("temperature/top_p/top_k gonderilmiyor",
         not ({"temperature", "top_p", "top_k"} & set(g)))
    sina("yedek model acik", g.get("fallbacks") == "default"
         and "server-side-fallback" in _yakalanan["headers"].get(
             "anthropic-beta", ""))
    sina("zaman asimi dusunen modele yetecek kadar (>= 120 sn)",
         (_yakalanan["timeout"] or 0) >= 120)
    sina("yalnizca metin bloklari okunuyor", metin == TAM)
    sina("normal biten cevapta durus sebebi bos", durus == "")
    sina("model yanittan okunuyor", model == "claude-opus-5-5")

    # --- 2. YEDEK MODEL YAZDIYSA KOKEN ONU GOSTERIR ---
    httpx.post = _sahte_post({
        "model": "claude-opus-4-8", "stop_reason": "end_turn",
        "content": [{"type": "text", "text": TAM}]})
    _, model, _ = yorumcu._anthropic_cagir(GIRDI, "sistem")
    sina("yedek modelin adi donuyor", model == "claude-opus-4-8")
    sina("yedek Claude modeli anthropic sayiliyor",
         yorumcu.model_saglayicisi(model) == "anthropic")

    # --- 3. KESIK CEVAP: SEBEBIYLE REDDEDILIR ---
    yorumcu._ANTHROPIC_KAPALI = False
    os.environ.pop("NETARIS_AI_SAGLAYICI", None)
    httpx.post = _sahte_post({
        "model": "claude-opus-5-5", "stop_reason": "max_tokens",
        "content": [{"type": "text", "text": "TÜFE yıllık %31,75 ile ön"}]})
    if yorumcu.saglayici() == "anthropic":
        m, mdl, sebep, ham = yorumcu.yorumla(UZUN)
        sina("kesik cevap yayimlanmiyor", m == "")
        sina("sebep max_tokens olarak yaziliyor", "max_tokens" in sebep)
        sina("ham metin teshis icin donuyor", ham.startswith("TÜFE"))
    else:
        sina("sinama ortami anthropic'i secmeli", False)

    httpx.post = _sahte_post({
        "model": "claude-opus-5-5", "stop_reason": "refusal",
        "content": []})
    m, _, sebep, _ = yorumcu.yorumla(UZUN)
    sina("reddedilen cevap sebebiyle", m == "" and "refusal" in sebep)
finally:
    httpx.post = _eski_post
    if _eski_anahtar is None:
        os.environ.pop("ANTHROPIC_API_KEY", None)
    else:
        os.environ["ANTHROPIC_API_KEY"] = _eski_anahtar

# --- 4. ESKI KAYITLARIN KOKENI BOZULMUYOR ---
sina("depodaki claude-opus-5 kayitlari anthropic kaliyor",
     yorumcu.model_saglayicisi("claude-opus-5") == "anthropic")
sina("Cloudflare modeli cloudflare kaliyor",
     yorumcu.model_saglayicisi("@cf/openai/gpt-oss-120b") == "cloudflare")

# --- 5. FIYAT ONEKLE ESLESIYOR: UZUN AD ONCE ---
sina("Opus 5.5 kendi tarifesiyle ($4/$20)",
     istemci._fiyat("claude-opus-5-5") == (4.00, 20.00))
sina("Opus 5 tarifesi degismedi", istemci._fiyat("claude-opus-5") == (5.00, 25.00))
sina("istemci varsayilani claude-opus-5-5", istemci.MODEL == "claude-opus-5-5")

if hata:
    print(f"\ntest_opus_gecis: {hata} DUSTU, {gecen} gecti")
    sys.exit(1)
print(f"\nTUM TESTLER GECTI ({gecen})")
