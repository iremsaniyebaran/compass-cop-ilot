# activeContext: şu an neredeyiz

## Durum (2026-12-09 gece)
- Hackathon 1. gün bitti. Fikir, kapsam planı v2 ve mentor geri bildirimleri işlendi; proje hafızası (bu klasör) kuruldu.
- Kodda hazır: şema, Teams okuyucu + roster, güncellik (zayıf iddia / dil eş anlamlıları / aynı dakika, PR #2), kaynak sınıfı, checkpoint kütüphanesi (yasal süreler, admin onayı, taraf eşlemesi), kanal sinyali kuralı, S1 cevap anahtarı v0.1 + değerlendirici, 01 iskeleti (PR #3), 02 metin okuyucuları + `ingest/load.py` (PR #4), 03 Excel + EECOMM okuyucuları (`feat/03-logging-eecomm`). 48 test geçiyor.
- **Sıradaki iş:** 03'ün PR'ında CI yeşil → birleştir. Ardından 04 (Claude çıkarımı: API anahtarı ve harcama limiti gerekir), sonra 05 (C).
- **Node:** react-router 8 Node ≥ 22.22 istiyor; ekip Node 24 kullanmalı (Node 22.17'de npm uyarı verir).
- **Kontrol noktası:** Çarşamba 24:00 Dilim 0 (01–05): "S1'i oynatınca 16:57'de 380.141 topraklandı mı?"

## Son kararlar (değiştirmeden önce ekibe/İrem'e sor)
| Konu | Karar |
|---|---|
| Yapay zekanın rolü | Sadece okur ve önerir; durumu kurallar hesaplar; karar ve gönderim insanda (AB Yapay Zeka Yasası Md. 14). |
| Checkpoint'i kim oluşturur | Saha operatörü (Seviye 1) ve admin (Seviye 3); yapay zekanın önerisi onaylanana kadar taslak. |
| Kanal sinyali | Her kanal ve saha cihazı 5 dk'da bir; online ≤5, late 5–10, down >10 dk. Demoda simüle. |
| Blockchain | İptal (kullanıcı kararı). |
| Puan | Kural tabanlı Yüksek/Orta/Düşük; Admiralty yok. |
| Optimizasyon | Greedy; OR-Tools yok. |
| Arayüz dili | İngilizce (jüri ve Elia). Belgeler Türkçe, kod İngilizce. |
| Uygulama biçimi | Tek web uygulaması (PWA), dört görünüm; Teams sekmesi yol haritası. |
| Giriş | Yok; "Who are you?" ekranında rol seçimi (`localStorage`). |
| Altın / kör | S1 altın (geliştirme + kendi anahtarımız), S2/S3 kör (bir kez, Perşembe 20:00). |

## Kullanıcının vermesi gereken kararlar (kodu engellemez)
- Kişi ↔ sahip harfi (A–E) eşlemesi; buraya yazılsın.
- S1-O05 (DSO'lara kademe serbest bırakma bildirilmedi mi?) mentorla teyit.
- Demo bilgisayarı ve Docker'ı kimin makinesinde deneyeceğimiz (İrem'in makinesinde Docker yok).

## Bilinen sınırlar
- Veri seti sinyal (heartbeat) içermiyor → `sim/heartbeats.py` ile simüle.
- Checkpoint listeleri ve yasal süreler taslak; Elia prosedürüyle teyit edilmedi.
- Resmi cevap anahtarı jüride; bizimki tahmin.

## Oturum notları (en fazla 5, en yeni üstte)
- 2026-12-09: prepamd ile `memory-bank/` kuruldu; eski CLAUDE.md kuralları `systemPatterns.md` → Değişmez kurallar'a taşındı (içerik korunarak).
