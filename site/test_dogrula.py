"""dogrula.py: canli ile yerel kiyasinin kenar eklerine dayanikliligi.

Ag kullanmaz; cikti klasoru CI'da yok, o yuzden sabit govdelerle.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import dogrula  # noqa: E402

BIZIM = (
    b"User-agent: *\nAllow: /\n\n"
    b"Sitemap: https://netaris.net/sitemap.xml\n"
)
CF = (
    b"# As a condition of accessing this website...\n"
    b"# BEGIN Cloudflare Managed content\n\nUser-agent: GPTBot\nDisallow: /\n\n"
    b"# END Cloudflare Managed Content\n\n"
)

hata = 0


def bak(kosul, mesaj):
    global hata
    if not kosul:
        hata += 1
        print("  HATA:", mesaj)


# Kenar blogu ayiklaninca bizim govdemiz birebir kaliyor.
bak(dogrula.kenar_ekini_ayikla("/robots.txt", CF + BIZIM) == BIZIM,
    "Cloudflare on blogu ayiklanmiyor")
# Isaret yoksa dokunulmuyor (bizim bozulmamiz ortulmesin).
bak(dogrula.kenar_ekini_ayikla("/robots.txt", b"bozuk") == b"bozuk",
    "isaretsiz robots.txt degistiriliyor")
# Baska yollarda hic dokunulmuyor -- sayfa icinde ayni metin gecse bile.
bak(dogrula.kenar_ekini_ayikla("/x.txt", CF + BIZIM) == CF + BIZIM,
    "ayiklama robots.txt disina tasiyor")
# Ayiklanmis govdedeki bir bozulma hala fark olarak gorunuyor.
bak(dogrula.kenar_ekini_ayikla("/robots.txt", CF + b"Disallow: /\n") != BIZIM,
    "ayiklama bizim icerikteki farki ortuyor")

if hata:
    print(f"test_dogrula: {hata} hata")
    sys.exit(1)
print("test_dogrula: tamam (4)")
