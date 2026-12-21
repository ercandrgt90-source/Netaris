"""netaris.db depoda PARCALAR halinde saklaniyor.

NEDEN -- olculdu (2026-12-21):

GitHub 100 MB ustundeki dosyayi REDDEDIYOR. `netaris.db` 70 MB'ti ve
haftada ~4 MB buyuyordu; 2027 Subat ortasinda otomasyonun geri yazma
adimi itemez ve hat dururdu.

Bellekteki ilk cozum adayi gzip'ti ve OLCUM ONU ELEDI. Ayni iki ardisik
surum gecici bir depoya islendi (`git gc --aggressive` sonrasi):

    ham dosya         72 MB  -> ikinci surum depoya   88 KB ekledi
    gzip -6           18 MB  -> ikinci surum depoya 18,5 MB ekledi
    gzip --rsyncable  19 MB  -> ikinci surum depoya   19 MB ekledi

Git ham SQLite dosyasinda yalnizca degisen sayfalari sakliyor;
sikistirilmis dosyada fark bulamiyor. Gunde ~28 geri yazmayla gzip
depoyu GUNDE ~500 MB buyuturdu -- 100 MB sorununu cozup cok daha
buyugunu acardi.

Parcalama farki korur: SQLite sayfa adresli bir dosya, sayfalar yerinde
degisiyor, buyume sonda. Sabit boyutlu, SIKISTIRILMAMIS her parca ayni
farki tasiyor.

ATOMIKLIK -- parcalarin en tehlikeli yani:

Tek dosyada "son yazan kazanir" butunu kapsiyordu. Parcalarda iki
kosunun parcalari karisabilir: A 0. ve 1. parcayi, B 1. ve 2. parcayi
degistirdiyse depoda iki ayri surumun sayfalarindan olusan BOZUK bir
dosya kalir ve SQLite bunu her zaman fark etmez. Iki koruma var:

  1. Geri yazma bir parca degistiginde BUTUN parcalari asamaya aliyor
     (otomasyon.yml) -- tek dosyadaki anlam aynen korunuyor.
  2. `kunye.json` toplam boyu ve SHA-256'yi tutuyor; `birlestir`
     tutmayan bir birlesimi YAZMIYOR, yuksek sesle dusuyor. Sessiz
     bozulma yerine kirmizi kosu.

Fazla parca (dosya kucuklurse geride kalan) zararsiz: kunye parca
SAYISINI da tutuyor, birlestir yalnizca o kadarini okuyor.

KULLANIM:

    python haber_botu/db_parca.py birlestir   # parcalar -> netaris.db
    python haber_botu/db_parca.py bol         # netaris.db -> parcalar
    python haber_botu/db_parca.py denetle     # parcalar butun mu

Yerelde `git pull` sonrasi `birlestir` calistirilmali; `netaris.db`
artik depoda degil (`.gitignore`), eski yerel kopya kendiliginden
tazelenmez.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent
VERITABANI = KOK / "netaris.db"
PARCA_DIZINI = KOK / "netaris_db_parca"
KUNYE_ADI = "kunye.json"

#: 32 MiB. SQLite sayfa boyunun (4096) tam kati: bir sayfa hicbir zaman
#: iki parcaya bolunmuyor, yani tek sayfalik degisiklik tek parcaya
#: dusuyor. GitHub'in 50 MB uyari ve 100 MB red sinirinin cok altinda.
PARCA_BOYU = 32 * 1024 * 1024


class ParcaHatasi(Exception):
    pass


def parca_adi(i: int) -> str:
    return f"{i:03d}.parca"


def _sha(veri: bytes) -> str:
    return hashlib.sha256(veri).hexdigest()


def bol(kaynak: Path = VERITABANI, dizin: Path = PARCA_DIZINI,
        parca_boyu: int = PARCA_BOYU) -> dict:
    """Veritabanini parcalara boler. Degismeyen parcaya dokunmaz."""
    if not kaynak.exists():
        raise ParcaHatasi(f"veritabani yok: {kaynak}")
    gunluk = kaynak.with_name(kaynak.name + "-journal")
    if gunluk.exists() and gunluk.stat().st_size > 0:
        # Sicak gunluk = yarim kalmis islem. Ham dosyayi bolmek onu
        # yarim haliyle depoya yazmak olur.
        raise ParcaHatasi(f"yarim islem gunlugu var: {gunluk}")
    veri = kaynak.read_bytes()
    dizin.mkdir(parents=True, exist_ok=True)
    sayi = max(1, -(-len(veri) // parca_boyu))
    yazilan = 0
    for i in range(sayi):
        parca = veri[i * parca_boyu:(i + 1) * parca_boyu]
        yol = dizin / parca_adi(i)
        if yol.exists() and yol.read_bytes() == parca:
            continue
        gecici = yol.with_suffix(".gecici")
        gecici.write_bytes(parca)
        os.replace(gecici, yol)
        yazilan += 1
    # Fazla parcalar: kunye onlari zaten saymiyor, ama yerelde
    # birakmak kafa karistirir.
    for yol in dizin.glob("*.parca"):
        try:
            sira = int(yol.stem)
        except ValueError:
            continue
        if sira >= sayi:
            yol.unlink()
    kunye = {"boy": len(veri), "sha256": _sha(veri), "parca": sayi,
             "parca_boyu": parca_boyu}
    metin = json.dumps(kunye, indent=2, sort_keys=True) + "\n"
    kunye_yolu = dizin / KUNYE_ADI
    if not kunye_yolu.exists() or kunye_yolu.read_text(encoding="utf-8") != metin:
        kunye_yolu.write_text(metin, encoding="utf-8", newline="\n")
    kunye["yazilan"] = yazilan
    return kunye


def _birlesim(dizin: Path) -> tuple[bytes, dict]:
    kunye_yolu = dizin / KUNYE_ADI
    if not kunye_yolu.exists():
        raise ParcaHatasi(f"kunye yok: {kunye_yolu}")
    kunye = json.loads(kunye_yolu.read_text(encoding="utf-8"))
    parcalar = []
    for i in range(int(kunye["parca"])):
        yol = dizin / parca_adi(i)
        if not yol.exists():
            raise ParcaHatasi(f"parca eksik: {yol}")
        parcalar.append(yol.read_bytes())
    veri = b"".join(parcalar)
    if len(veri) != kunye["boy"]:
        raise ParcaHatasi(
            f"boy tutmuyor: parcalar {len(veri)}, kunye {kunye['boy']}")
    if _sha(veri) != kunye["sha256"]:
        raise ParcaHatasi(
            "SHA-256 tutmuyor: parcalar farkli surumlerden karismis olabilir "
            "-- veritabani YAZILMADI")
    return veri, kunye


def denetle(dizin: Path = PARCA_DIZINI) -> dict:
    return _birlesim(dizin)[1]


def birlestir(dizin: Path = PARCA_DIZINI, hedef: Path = VERITABANI) -> bool:
    """Parcalari dogrulayip hedefe yazar. Hedef zaten ayniysa False."""
    veri, kunye = _birlesim(dizin)
    if hedef.exists() and hedef.stat().st_size == len(veri) \
            and _sha(hedef.read_bytes()) == kunye["sha256"]:
        return False
    hedef.parent.mkdir(parents=True, exist_ok=True)
    gecici = hedef.with_name(hedef.name + ".birlesiyor")
    gecici.write_bytes(veri)
    os.replace(gecici, hedef)
    return True


def main(argv=None) -> int:
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("komut", choices=("birlestir", "bol", "denetle"))
    a.add_argument("--dizin", type=Path, default=PARCA_DIZINI)
    a.add_argument("--hedef", type=Path, default=VERITABANI,
                   help="birlestir/bol icin veritabani yolu")
    n = a.parse_args(argv)
    try:
        if n.komut == "bol":
            k = bol(n.hedef, n.dizin)
            print(f"bolundu: {k['boy'] / 1048576:.1f} MB, {k['parca']} parca, "
                  f"{k['yazilan']} parca degisti")
        elif n.komut == "birlestir":
            yeni = birlestir(n.dizin, n.hedef)
            k = denetle(n.dizin)
            print(f"birlestirildi: {k['boy'] / 1048576:.1f} MB, {k['parca']} parca"
                  + ("" if yeni else " (zaten guncel)"))
        else:
            k = denetle(n.dizin)
            print(f"saglam: {k['boy'] / 1048576:.1f} MB, {k['parca']} parca")
    except ParcaHatasi as h:
        print(f"HATA: {h}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
