# -*- coding: utf-8 -*-
"""D1 OKUNAMADI ile D1 BOS AYNI SEY DEGIL.

BU DOSYA NEDEN VAR
------------------
Olculdu (2026-12-19): CI'daki Cloudflare jetonunun D1 yetkisi yok
("not authorized ... [code: 7403]"), en az 20 Kasim'dan beri.
`senaryo_sonuclandir._d1` hatada bos liste donduruyor, cagiran da onu
"is yok" diye okuyordu: her kosuda "Ufku dolan, sonuclanmamis senaryo
yok." -- bir ay boyunca, olcemedigi bir seyi olcmus gibi.

`bildirim_gonder` ayni yapidaydi ve orada daha pahaliydi: gonderim izi
okunamazsa bos iz "hicbir sey gonderilmemis" demek olur, son 30 gunun
bildirimleri ayni cihazlara YENIDEN giderdi.

Sinama AG ve wrangler KULLANMIYOR: `_d1` sahtesiyle iki yol ayri ayri
yuruyor.
"""

from __future__ import annotations

import contextlib
import io
import os
import pathlib
import sys

_BURASI = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(_BURASI / "kaynak"), str(_BURASI)]

import bildirim_gonder as bg  # noqa: E402
import senaryo_sonuclandir as ss  # noqa: E402

_gecti = 0


def esit(bulunan, beklenen, aciklama: str) -> None:
    global _gecti
    if bulunan != beklenen:
        print(f"  DUSTU  {aciklama}")
        print(f"    beklenen: {beklenen!r}")
        print(f"    gelen:    {bulunan!r}")
        raise SystemExit(1)
    _gecti += 1
    print(f"  gecti  {aciklama}")


def _sirali(*yanitlar):
    """Her cagrida siradaki yaniti donduren sahte `_d1`."""
    kalan = list(yanitlar)
    cagrilar: list[str] = []

    def d1(sql, *a, **k):
        cagrilar.append(" ".join(sql.split())[:40])
        return kalan.pop(0) if kalan else []
    d1.cagrilar = cagrilar
    return d1


def _kos(f, *a):
    tampon = io.StringIO()
    with contextlib.redirect_stdout(tampon):
        r = f(*a)
    return r, tampon.getvalue()


def kos() -> None:
    print("\nSENARYO SONUCLANDIRMA\n")
    asil = ss._d1
    try:
        ss._d1 = _sirali(None)
        r, cikti = _kos(ss.sonuclandir, True)
        esit(r, 0, "okunamadi: hat kirmizi DONMUYOR (dagitim durmasin)")
        esit("OKUNAMADI" in cikti, True, "okunamadi: acikca yaziliyor")
        esit("::warning::" in cikti, True, "okunamadi: CI ozetine uyari dusuyor")
        esit("senaryo yok" in cikti, False,
             "okunamadi: 'senaryo yok' DENMIYOR (olculmemis yargi)")
        ss._d1 = _sirali([])
        r, cikti = _kos(ss.sonuclandir, True)
        esit("senaryo yok" in cikti, True, "bos sonuc: 'senaryo yok' deniyor")
        esit("OKUNAMADI" in cikti, False, "bos sonuc: okunamadi DENMIYOR")
    finally:
        ss._d1 = asil

    print("\nBILDIRIM\n")
    asil_d1, asil_gonder = bg._d1, bg.gonder
    eski_env = os.environ.get("BILDIRIM_ETKIN")
    os.environ["BILDIRIM_ETKIN"] = "1"
    gonderilen: list = []
    bg.gonder = lambda *a, **k: gonderilen.append(a) or {}
    try:
        bg._d1 = _sirali(None)
        r, cikti = _kos(bg.main)
        esit(r, 0, "cihaz listesi okunamadi: hat kirmizi DONMUYOR")
        esit("OKUNAMADI" in cikti, True, "cihaz listesi okunamadi: yaziliyor")
        esit("kayıtlı cihaz yok" in cikti, False,
             "cihaz listesi okunamadi: 'cihaz yok' DENMIYOR")

        cihaz = [{"jeton": "j1", "tercihler":
                  '{"bilanco": true, "takvim": true}'}]
        bg._d1 = _sirali(cihaz, None)
        gonderilen.clear()
        r, cikti = _kos(bg.main)
        esit(gonderilen, [], "gonderim izi okunamadi: HICBIR SEY gonderilmiyor")
        esit(len(bg._d1.cagrilar), 2,
             "gonderim izi okunamadi: olay toplamaya hic gecilmiyor")
        esit("OKUNAMADI" in cikti, True, "gonderim izi okunamadi: yaziliyor")
    finally:
        bg._d1, bg.gonder = asil_d1, asil_gonder
        if eski_env is None:
            os.environ.pop("BILDIRIM_ETKIN", None)
        else:
            os.environ["BILDIRIM_ETKIN"] = eski_env

    print("\n_d1'IN KENDISI -- wrangler ciktisindan karar\n")
    # Yukaridaki sinamalar `_d1`i tamamen degistiriyor; burada ICI
    # yuruyor. Wrangler'in olculen hata ciktisi (7403) None'a, gecerli
    # JSON bloku listeye, bos sonuc bos listeye donmeli.

    class _S:
        def __init__(self, out, err=""):
            self.stdout, self.stderr = out, err

    hata = _S("", "✘ [ERROR] A request to the Cloudflare API failed. "
                  "Authentication error: The given account is not valid "
                  "or is not authorized to access this service [code: 7403]")
    dolu = _S('🌀 Executing\n[{"results": [{"id": 1}], "success": true}]')
    bos = _S('🌀 Executing\n[{"results": [], "success": true}]')
    for ad, mod in (("senaryo", ss), ("bildirim", bg)):
        asil_run, asil_which = mod.subprocess.run, mod.shutil.which
        mod.shutil.which = lambda _: "npx"
        try:
            for girdi, beklenen, aciklama in (
                    (hata, None, "7403 hatasi -> None"),
                    (dolu, [{"id": 1}], "gecerli JSON -> satirlar"),
                    (bos, [], "bos sonuc -> [] (None DEGIL)")):
                mod.subprocess.run = lambda *a, _g=girdi, **k: _g
                r, _ = _kos(mod._d1, "SELECT 1")
                esit(r, beklenen, f"{ad}: {aciklama}")
            mod.shutil.which = lambda _: None
            r, _ = _kos(mod._d1, "SELECT 1")
            esit(r, None, f"{ad}: npx yok -> None")
        finally:
            mod.subprocess.run, mod.shutil.which = asil_run, asil_which

    print(f"\nTUM TESTLER GECTI ({_gecti})")


if __name__ == "__main__":
    kos()
