"""Yeni sürümü GitHub'a yayınlar; Elif Hanım uygulamada Ayarlar > Güncelleme > "Güncelle" ile alır.

Kullanım (proje klasöründe):
  python araclar/12-30-2026-guncelleme-yayinla.py "Bu sürümde neler değişti (kısa not)"

Adımlar:
  1. puantaj/__init__.py içindeki SURUM bugünün tarihine çekilir (aynı gün ikinci yayında .2, .3 eklenir).
  2. Testler çalışır; biri bile başarısızsa yayın yapılmaz.
  3. Değişiklikler git'e kaydedilir ve GitHub'a gönderilir.
  4. 'puantaj' kod klasörü zip'lenir (Python ve personel verisi girmez) ve doğrulama koduyla birlikte
     GitHub Releases'a yüklenir.

Gerekenler: gh (GitHub CLI) ve depoya yazma yetkisi olan hesapla giriş (gh auth login).
"""
import re
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

PROJE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJE))
from puantaj import guncelleme  # noqa: E402

INIT = PROJE / "puantaj" / "__init__.py"
HESAP = guncelleme.DEPO.split("/")[0]


def calistir(*komut, **kw):
    print("  >", " ".join(komut))
    return subprocess.run(komut, cwd=PROJE, check=True, text=True, encoding="utf-8", **kw)


def gh_ortami():
    """Depo sahibinin hesabı bu bilgisayarda girişliyse, etkin hesabı değiştirmeden onun anahtarını kullanır."""
    import os
    try:
        tok = subprocess.run(["gh", "auth", "token", "--user", HESAP], capture_output=True, text=True, check=True).stdout.strip()
        return dict(os.environ, GH_TOKEN=tok)
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def yeni_surum(mevcut: str, bugun: date) -> str:
    taban = f"{bugun:%Y.%m.%d}"
    if not mevcut.startswith(taban):
        return taban
    parca = mevcut.split(".")
    return f"{taban}.{int(parca[3]) + 1 if len(parca) > 3 else 2}"


def main():
    if len(sys.argv) < 2 or not sys.argv[1].strip():
        print('Kullanım: python araclar/12-30-2026-guncelleme-yayinla.py "Bu sürümde neler değişti"')
        return 1
    notlar = sys.argv[1].strip()
    ortam = gh_ortami()
    if ortam is None:
        print(f"DURDU: GitHub'da '{HESAP}' hesabıyla giriş yok. Önce: gh auth login")
        return 1

    metin = INIT.read_text(encoding="utf-8")
    mevcut = re.search(r'SURUM = "([^"]+)"', metin).group(1)
    surum = yeni_surum(mevcut, date.today())
    print(f"Sürüm: {mevcut} -> {surum}")

    print("1/4 Testler çalışıyor…")
    if subprocess.run([sys.executable, "-m", "unittest", "discover", "testler"], cwd=PROJE).returncode:
        print("DURDU: Testler başarısız; yayın yapılmadı.")
        return 1

    INIT.write_text(metin.replace(f'SURUM = "{mevcut}"', f'SURUM = "{surum}"'), encoding="utf-8")
    print("2/4 Git'e kaydediliyor…")
    calistir("git", "add", "-A")
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=PROJE).returncode:
        calistir("git", "commit", "-q", "-m", f"Sürüm {surum}: {notlar}")
    # git'in kayıtlı hesabı yerine depo sahibinin anahtarı kullanılsın (gh, GH_TOKEN'ı git'e verir)
    calistir("git", "-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential",
             "push", "-q", f"https://github.com/{guncelleme.DEPO}.git", "HEAD:main", env=ortam)

    print("3/4 Paket hazırlanıyor…")
    with tempfile.TemporaryDirectory() as g:
        z = Path(g) / guncelleme.ZIP_ADI
        z.write_bytes(guncelleme.paket_olustur(PROJE / "puantaj"))
        (Path(g) / (guncelleme.ZIP_ADI + ".sha256")).write_text(guncelleme.sha256(z.read_bytes()) + "\n", encoding="utf-8")
        print("4/4 GitHub'a yükleniyor…")
        calistir("gh", "release", "create", f"v{surum}", str(z), str(z) + ".sha256", "--repo", guncelleme.DEPO,
                 "--target", "main", "--title", f"Sürüm {surum}", "--notes", notlar, env=ortam)
    print(f"\nYayınlandı: Sürüm {surum}. Elif Hanım Ayarlar > Güncelleme > 'Güncellemeleri denetle' ile alabilir.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
