"""Veritabani parcalama: gidis-donus, karisik surum, is akisi baglari.

Bkz. `db_parca.py` -- neden gzip degil parcalama (olculdu), neden
butun parcalar birlikte yaziliyor.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
import tempfile
from pathlib import Path

KOK = Path(__file__).resolve().parent
DEPO = KOK.parent
sys.path.insert(0, str(KOK))

import db_parca  # noqa: E402

_gecti = 0
_kaldi = 0


def dogru(aciklama: str, kosul: bool) -> None:
    global _gecti, _kaldi
    if kosul:
        _gecti += 1
        print(f"  gecti  {aciklama}")
    else:
        _kaldi += 1
        print(f"  KALDI  {aciklama}")


def hata_verir(fn) -> bool:
    try:
        fn()
    except db_parca.ParcaHatasi:
        return True
    return False


print("1. Gidis-donus ve atomiklik")
with tempfile.TemporaryDirectory() as g:
    g = Path(g)
    db = g / "v.db"
    c = sqlite3.connect(db)
    c.execute("create table t(x)")
    c.executemany("insert into t values(?)", [(os.urandom(500),) for _ in range(3000)])
    c.commit()
    c.close()
    asil = db.read_bytes()
    dizin = g / "parca"
    k = db_parca.bol(db, dizin, parca_boyu=256 * 1024)
    dogru("birden fazla parca", k["parca"] > 1)
    dogru("son parca disindakiler tam boy",
          all((dizin / db_parca.parca_adi(i)).stat().st_size == 256 * 1024
              for i in range(k["parca"] - 1)))
    hedef = g / "geri.db"
    dogru("birlestir yazdi", db_parca.birlestir(dizin, hedef) is True)
    dogru("birlesim bayt bayt ayni", hedef.read_bytes() == asil)
    dogru("ikinci birlestir 'zaten guncel'", db_parca.birlestir(dizin, hedef) is False)
    c = sqlite3.connect(hedef)
    dogru("birlesim gecerli SQLite", c.execute("pragma integrity_check").fetchone()[0] == "ok")
    c.close()

    # Degismeyen parcaya dokunulmuyor (git farki yalnizca degisende)
    k2 = db_parca.bol(db, dizin, parca_boyu=256 * 1024)
    dogru("degismeyen dosyada hicbir parca yazilmadi", k2["yazilan"] == 0)

    # KARISIK SURUM: bir parcayi baska bir surumden koy
    # Iki uctaki satirlar degisiyor: en az iki parca farkli olmali.
    eskiler = {i: (dizin / db_parca.parca_adi(i)).read_bytes() for i in range(k["parca"])}
    c = sqlite3.connect(db)
    c.execute("update t set x=? where rowid<50 or rowid>2950", (os.urandom(500),))
    c.commit()
    c.close()
    db_parca.bol(db, dizin, parca_boyu=256 * 1024)
    degisen = [i for i, v in eskiler.items()
               if (dizin / db_parca.parca_adi(i)).read_bytes() != v]
    dogru(f"guncelleme birden fazla parcayi degistirdi ({degisen})", len(degisen) >= 2)
    # Degisen parcalarin YALNIZCA BIRINI eski surumden koy: tam da
    # "yalnizca degisen parcayi yaz" hatasinin depoda birakacagi durum.
    (dizin / db_parca.parca_adi(degisen[-1])).write_bytes(eskiler[degisen[-1]])
    hedef2 = g / "karisik.db"
    dogru("karisik surum birlestirilmiyor (SHA)",
          hata_verir(lambda: db_parca.birlestir(dizin, hedef2)))
    dogru("karisik surumde hedef YAZILMADI", not hedef2.exists())
    dogru("karisik surumde mevcut hedefe dokunulmadi",
          hata_verir(lambda: db_parca.birlestir(dizin, hedef)) and hedef.read_bytes() == asil)

    # Fazla parca zararsiz: kunye sayisi kadar okunur
    db_parca.bol(db, dizin, parca_boyu=256 * 1024)
    k3 = json.loads((dizin / "kunye.json").read_text(encoding="utf-8"))
    (dizin / db_parca.parca_adi(k3["parca"] + 3)).write_bytes(b"cop")
    dogru("fazla parca birlesimi bozmuyor", db_parca.birlestir(dizin, g / "f.db") is True)

    # Eksik parca
    (dizin / db_parca.parca_adi(0)).unlink()
    dogru("eksik parca hata", hata_verir(lambda: db_parca.denetle(dizin)))

    # Yarim islem gunlugu
    (g / "v.db-journal").write_bytes(b"x")
    dogru("sicak gunlukle bolunmuyor", hata_verir(lambda: db_parca.bol(db, dizin)))

print("\n2. Sabitler")
dogru("parca boyu SQLite sayfasinin kati", db_parca.PARCA_BOYU % 65536 == 0)
dogru("parca GitHub 50 MB uyarisinin altinda", db_parca.PARCA_BOYU < 50 * 1024 * 1024)

print("\n3. Depodaki parcalar")
_dizin = db_parca.PARCA_DIZINI
dogru("parca dizini depoda", (_dizin / "kunye.json").exists())
if (_dizin / "kunye.json").exists():
    # Kunye depodaki parcalarla tutuyor mu -- tam dogrulama
    try:
        db_parca.denetle(_dizin)
        dogru("depodaki parcalar kunyeyle tutuyor", True)
    except db_parca.ParcaHatasi as h:
        dogru(f"depodaki parcalar kunyeyle tutuyor ({h})", False)

print("\n4. Depo ayarlari")
_ign = (DEPO / ".gitignore").read_text(encoding="utf-8").splitlines()
dogru("netaris.db .gitignore'da", "haber_botu/netaris.db" in _ign)
_att = (DEPO / ".gitattributes").read_text(encoding="utf-8").splitlines()
dogru(".parca ikili (satir sonu cevrilmez)", "*.parca binary" in _att)


def _kod(metin: str) -> str:
    return "\n".join(x for x in metin.splitlines() if not x.lstrip().startswith("#"))


print("\n5. Is akislari")
_oto = _kod((DEPO / ".github/workflows/otomasyon.yml").read_text(encoding="utf-8"))
_i_bir = _oto.find("db_parca.py birlestir")
dogru("otomasyon birlestiriyor", _i_bir >= 0)
dogru("otomasyon TESTLERDEN ONCE birlestiriyor",
      0 <= _i_bir < _oto.find("- name: Testleri"))
_gy = _oto[_oto.find("- name: Biriken veriyi geri yaz"):]
_gy = _gy[:_gy.find("\n      - name:", 10)]
_i_bol = _gy.find("db_parca.py bol")
_i_yol = _gy.find("for y in ")
dogru("geri yazma YOLLAR'dan once boluyor", 0 <= _i_bol < _i_yol)
_dongu = _gy[_i_yol:_gy.find("done", _i_yol)]
dogru("YOLLAR parca dizinini iceriyor", "haber_botu/netaris_db_parca" in _dongu)
dogru("YOLLAR ham veritabanini icermiyor", not re.search(r"haber_botu/netaris\.db\b", _dongu))
_i_kendi = _gy.find('sort -u > "$KENDI"')
_i_hepsi = _gy.find("ls haber_botu/netaris_db_parca/*")
dogru("bir parca degisince BUTUN parcalar asamaya", _i_kendi < _i_hepsi < _gy.find("kendi_asamala() {"))

_bil = _kod((DEPO / ".github/workflows/bilanco.yml").read_text(encoding="utf-8"))
_i_bb = _bil.find("db_parca.py birlestir")
dogru("bilanco checkout sonrasi birlestiriyor",
      0 <= _i_bb < _bil.find("- name: Bilanço nöbetçisi"))
dogru("bilanco ham veritabanini git'ten okumuyor", ":haber_botu/netaris.db" not in _bil)

print(f"\n{_gecti} gecti, {_kaldi} kaldi")
sys.exit(1 if _kaldi else 0)
