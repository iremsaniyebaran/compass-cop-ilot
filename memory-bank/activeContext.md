# activeContext: şu an neredeyiz

## Durum (2026-12-09 gece)
- Hackathon 1. gün bitti. Fikir, kapsam planı v2 ve mentor geri bildirimleri işlendi; proje hafızası (bu klasör) kuruldu.
- Kodda hazır: şema, Teams okuyucu + roster, güncellik (zayıf iddia / dil eş anlamlıları / aynı dakika, PR #2), kaynak sınıfı, checkpoint kütüphanesi (yasal süreler, admin onayı, taraf eşlemesi), kanal sinyali kuralı, S1 cevap anahtarı v0.1 + değerlendirici, 01 iskeleti (PR #3), 02 metin okuyucuları + `ingest/load.py` (PR #4), 03 Excel + EECOMM okuyucuları (PR #5), 04 çıkarım + 05 ledger/durum (PR #6), 06 kurallar + 07 uyarı/taslak/onay (PR #7), 08 yükümlülük/olay aşaması/kanal sinyali + 09 Snapshot API ve replay (PR #8), 11 kalan okuyucular + 10 Duvar, API'ye bağlı (PR #9), 12 dış mesaj bekçisi + 13 I just walked in (PR #10), 14 karne + 15 rol seçimi, Hücre, Telefon, PWA (PR #11), 16 altın senaryo + anahtar denetimi + 17 risk altındaki kararlar (PR #12), 18 kim ne biliyor + 19 en az mesaj (`feat/18-19-beliefs-minimal`, arayüz onaylandı, API'ye bağlı). 98 test geçiyor.
- **Sıradaki iş:** API anahtarı `.env`'de var ama hesapta kredi yok. Kredi gelince `python -m core.extract S1 --limit 20` (Haiku, birkaç sent), sonra tüm S1. Kontrol sorusu E40'ın elle çıkarılan 17 mesajıyla doğrulandı; 06-07 S1'in 44 elle çıkarılmış mesajında değerlendirildi (yanlış alarm 0/11). Sonra 20 (S2 + S3 kör çalıştırma, Perşembe 20:00, bir kez). Açık: anahtar v1.0 için A'nın gözden geçirmesi + S1-O05 mentor teyidi; telefona kurulumu kullanıcı dener (https gerekir). Demo: `python -m core.pipeline S1 --offline`, `uvicorn api.main:app --port 8000`, `cd web && npm run dev` → http://localhost:5173/wall `core/schema.py`'ye `Snapshot` eklendi, `CatchUp` kaynaklı satırlarla değişti (`CatchUpLine`), `Snapshot.decisions` eklendi, `Belief`'e `current`/`needs_to_know` eklendi: ekibe haber ver.
- 21 teslim paketi (`feat/20-21-delivery`): `docker compose up` (API + web), `docs/on-prem.md`, README'de Docker ve kör çalıştırma komutları. Docker'ı Docker Desktop'ı olan biri denesin (`DATASET_DIR=... docker compose up --build`, http://localhost:8080). 20 model erişimi (kredi) bekliyor.
- Çıkarım için Gemini de var (`feat/gemini-extractor`): `.env`'de `GEMINI_API_KEY` + `COPILOT_MODEL=gemini-3.1-flash-lite`. Önce `--limit 20`, gerçek maliyeti önbellekteki `info`'dan ölç; S2/S3'te S1 ile aynı modeli kullan.
- S1 gerçek modelle çıkarıldı (Haiku, önbellekte); kurallar serbest metne göre düzeltildi (`fix/real-extraction-s1`): 78 uyarı, tuzak 3/11. Kalan: S2/S3 kör çalıştırma (aynı model), yönetim raporu, karar-dakika sayılarını gerçek veriyle yeniden ölç.
- Sahadan checkpoint işaretleme, tahmini bitiş, elle olay açma ve Duvar "Incidents" sekmesi (`feat/field-checkpoints`). Genel kesintide model yokken de bilgi girişi bu yoldan.
- Güvenlik Faz 0 `main`'de (PR #21). Faz 1 (`feat/security-phase1`): kurumsal giriş (OIDC, isteğe bağlı), okuma yetkisi, model çıkışı, enjeksiyon testleri, tedarik zinciri, güvenlik günlüğü, şifreli yedek. **Ekibe haber:** artık **her okuma da oturum ister** (`/catchup` ve `/scorecard` dahil rol seçtirir; testlerde `client` fixture'ı Admin olarak girer), çerez `Path=/`, yeni paketler `joserfc` + `cryptography` (`pip install -e ".[dev]"`), CI kilit dosyasından kurar (bağımlılık değişince `requirements*.lock` yenilenir, komut `techContext.md`). Docker'ı olan biri `docker compose up --build` denesin (Faz 0 + iç ağ). Kalanlar Elia tarafında: tenant, SIEM, sızma testi (`docs/security.md` §8).
- Güvenlik Faz 2 ilk yarı (`feat/security-phase2a`, Faz 1 dalının üstünde): imzalı çapa (S2.2), ağ bölütleme (S2.4), NIS2 runbook (S2.6). İkinci yarı (`feat/security-phase2b`): S2.1 passkey onay, S2.3 SQLCipher, S2.5 saklama/karartma. **Ekibe haber:** yeni paketler `webauthn`, `sqlcipher3-wheels` (`pip install -e ".[dev]"`); ledger'a `signatures` ve `tombstones` tabloları, `messages_no_update` tetikleyicisi değişti (eski ledger açılınca yükselir). Açık: saklama süresi DPO'dan; passkey gerçek cihazla denenmeli. Faz 3 (`feat/security-phase3`, 2b'nin üstünde): hibrit Ed25519 + ML-DSA-65 çapa ve imzalı yedek, PQ giden TLS, `config/crypto.json`, CBOM. **Ekibe haber:** çapa anahtarları artık hibrit satır (`python -m core.anchor keygen` yeniden çalıştırılmalı). Güvenlik yol haritasında kodla yapılabilecek iş kalmadı; kalanlar Elia/kütüphane tarafında (`docs/security.md` §8).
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
| Çıkarım modeli | `claude-haiku-5-5` (kullanıcı kararı, maliyet). Kalite cevap anahtarıyla ölçülür; yetmezse kritik mesajlar daha güçlü modele. |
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
