"""Giriş noktası.

Argümansız: tarayıcı arayüzünü açar (yerel sunucu, bkz. sunucu.py).
--ayarlar ile: arayüzsüz rapor üretir (Görev Zamanlayıcı bu şekilde çağırır), sonucu
%APPDATA%\\ZeytursanPuantaj\\calisma_gunlugu.txt dosyasına da yazar.

  python -m puantaj --ayarlar Puantaj_Ayarlar.xlsx [--tarih GG.AA.YYYY] [--saat SS:DD] [--uzerine-yaz]
"""
import argparse
import os
import socket
import sys
import webbrowser
from datetime import datetime
from pathlib import Path

from .calistir import ozet_metni, rapor_uret
from .okuyucular import EksikDosya

from .uygulama import GUNLUK  # noqa: E402  (taşınabilir modda uygulamanın yanındaki 'veri' klasörü)
WEB_PORT = 8765


def _kaydet(mesaj: str, hata=False):
    try:
        print(mesaj, file=sys.stderr if hata else sys.stdout)
    except (AttributeError, OSError):  # pencere modunda (pythonw/.exe) konsol yoktur
        pass
    try:
        GUNLUK.parent.mkdir(parents=True, exist_ok=True)
        with GUNLUK.open("a", encoding="utf-8") as f:
            f.write(f"[{datetime.now():%d.%m.%Y %H:%M:%S}] {mesaj}\n")
    except OSError:
        pass


def _acik_mi() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", WEB_PORT), timeout=0.5):
            return True
    except OSError:
        return False


def web_baslat(ayarlar=None) -> int:
    """Uygulama zaten çalışıyorsa sadece sayfayı açar; değilse yerel sunucuyu başlatır (kapatılana kadar çalışır)."""
    if _acik_mi():
        webbrowser.open(f"http://127.0.0.1:{WEB_PORT}")
        return 0
    from .sunucu import calistir
    try:
        # Güncellemeden sonra kendiliğinden yeniden başlarken yeni sekme açılmasın (bkz. guncelleme.yeniden_baslat)
        calistir(WEB_PORT, ayarlar, tarayici_ac=os.environ.get("PUANTAJ_TARAYICI_ACMA") != "1")
    except OSError as e:
        _kaydet(f"Arayüz başlatılamadı: {e}", hata=True)
        return 1
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Zeytursan günlük puantaj raporu")
    ap.add_argument("--ayarlar", help="Puantaj_Ayarlar.xlsx yolu (verilmezse arayüz açılır)")
    ap.add_argument("--tarih", help="Rapor tarihi GG.AA.YYYY (varsayılan: bugün)")
    ap.add_argument("--saat", help="Rapor saati SS:DD (vardiyası başlamamışları belirlemek için; varsayılan: şimdi)")
    ap.add_argument("--uzerine-yaz", action="store_true", help="Aynı tarihli rapor varsa üzerine yaz")
    ap.add_argument("--arayuz", action="store_true", help="Verilen ayarlar dosyasıyla arayüzü aç")
    a = ap.parse_args(argv)

    if not a.ayarlar or a.arayuz:
        return web_baslat(a.ayarlar)

    simdi = datetime.now()
    gun = datetime.strptime(a.tarih, "%d.%m.%Y").date() if a.tarih else simdi.date()
    saat = datetime.strptime(a.saat, "%H:%M").time() if a.saat else simdi.time()
    try:
        sonuc, yol = rapor_uret(a.ayarlar, gun, datetime.combine(gun, saat), uzerine_yaz=a.uzerine_yaz)
    except EksikDosya as e:
        _kaydet(f"RAPOR ÜRETİLMEDİ ({gun:%d.%m.%Y}): {e}", hata=True)
        return 2
    except FileExistsError as e:
        _kaydet(f"RAPOR ÜRETİLMEDİ: {e} zaten var. Üzerine yazmak için --uzerine-yaz kullanın.", hata=True)
        return 3
    except PermissionError as e:
        _kaydet(f"RAPOR ÜRETİLMEDİ: {e}", hata=True)
        return 4
    except Exception as e:
        _kaydet(f"RAPOR ÜRETİLMEDİ, beklenmeyen hata: {type(e).__name__}: {e}", hata=True)
        return 1
    _kaydet(f"Rapor hazır: {yol} | {ozet_metni(sonuc)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
