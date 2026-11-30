# Zeytursan Puantaj Uygulaması

## Proje
Zeytursan için günlük puantaj raporu üreten Python uygulaması. Narsoft puantaj çıktısını, personel listesini (PERLİST),
mevsimlik çalışan listesini ve vardiya planını okur; devamsızlık, geç giriş ve kadro dağılımı raporu üretir.

## Çalıştırma
- Arayüz: `Puantaj.pyw` dosyası ya da `python -m puantaj` komutu. Yerel web arayüzü `http://127.0.0.1:8765` adresinde açılır.
- Arayüzsüz (Görev Zamanlayıcı için): `python -m puantaj --ayarlar Puantaj_Ayarlar.xlsx [--tarih GG.AA.YYYY] [--saat SS:DD] [--uzerine-yaz]`
- Çalışma günlüğü: `%APPDATA%\ZeytursanPuantaj\calisma_gunlugu.txt`

## Yapı
- `puantaj/`: Uygulama paketi.
  `motor.py` hesaplar · `okuyucular.py` kaynak dosyaları okur · `rapor.py` rapor üretir · `calistir.py` akışı yürütür ·
  `ayarlar.py` kural dosyasını yönetir (istisnalar, izinler, departman gruplama) · `sunucu.py`, `web.py`, `arayuz.py` arayüzü sağlar · `gecmis.py` geçmişi tutar.
- `araclar/`: Sentetik veri üretici (`sentetik_veri_uret.py`) ve arayüz testi.
- `test_verisi/`, `testler/`: Sentetik test verisi ve testler.

## Kurallar (KİŞİSEL VERİ)
- Kök klasördeki `.xls` ve `.xlsx` dosyaları ile tarihli deneme klasörleri **gerçek personel verisidir**.
  - Bu dosyaları kopyalama, değiştirme ya da taşıma. Okuman gerekirse KVKK aracını (`maskele_dosya`) kullan.
  - Personel adlarını, kimlik numaralarını ya da giriş-çıkış saatlerini rapora veya yanıta yazma.
- Ayarlar dosyasındaki (`Puantaj_Ayarlar.xlsx`) istisna ve izin sekmeleri de ad soyad içerir; aynı kurallar bu dosya için de geçerlidir.
- Geliştirme ve test işlerinde **sentetik veri** kullan (`test_verisi/`, `araclar/sentetik_veri_uret.py`).
- Koda yeni bir kişisel klasör yolu ya da gerçek bir isim yazma.
- Yeni dosya adları `MM-DD-YYYY-aciklayici-ad` biçiminde olur.
