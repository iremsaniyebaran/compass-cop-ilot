# progress: yol haritası

**Temel ilke:** Bir özellik ancak "Bitti sayılır" maddelerinin hepsi doğrulanınca `[x]` olur ve ana dala girer (kod `main`'de, test geçiyor, arayüzde görünüyor, S1'de doğru, README'de bir satır). Arayüz işi önce mock veriyle gösterilir. Bitmeyen iş kendi dalında kalır.
**Numaralandırma:** Adımlara sadece "özellik NN" ile atıf yapılır. Kapsam planındaki "Dilim 0–3" sadece teslim saatleridir (aşağıdaki bölüm başlıkları), ayrı numara sistemi değildir.
**Sahip harfleri:** A Veri + cevap anahtarı · B Okuyucular + Claude · C Kurallar + ölçüm · D Arayüz · E Anlatı + kalite. Kişi ↔ harf eşlemesi ekipte yapılır (`activeContext.md`).

| NN | Özellik | Sahip | Durum |
|---|---|---|---|
| 00 | Kullanıcının hazırlıkları | herkes | [ ] |
| 01 | İskelet: API + web + CI | C, D | [x] (PR #3) |
| 02 | Metin okuyucuları (WhatsApp, Jabber, e-posta, çağrı, transkript) | B | [x] (PR #4) |
| 03 | Excel kayıt defteri + EECOMM okuyucuları | A | [x] (PR #5) |
| 04 | Claude çıkarımı + önbellek | B | [x] (PR #6, #15); gerçek S1 (552 mesaj, ~0,17 $) ve S2 kör (~0,19 $) Claude Haiku ile çıkarıldı (10 Aralık) |
| 05 | Kayıt (ledger) + varlık durumu | C | [x] (PR #6) |
| 06 | Etiket, puan, güncellik, çelişki, bayat ekip | C | [x] (PR #7); tam S1 çıkarımında tekrar bakılacak |
| 07 | Kim bilmeli, taslak, onay, gönderim kaydı, müşteri hatırlatması | C, B | [x] (PR #7); taslaklar şablonla (LLM cilası kredi gelince) |
| 08 | Yetkili talepleri, checkpoint işaretleme, kanal sinyali | C | [x] (PR #8) |
| 09 | Anlık görüntü API'si + replay | C | [x] (PR #8) |
| 10 | Duvar görünümü: tablo + harita + uyarı kartları + replay | D | [x] (PR #9) |
| 11 | Kalan okuyucular (basın, sosyal, form, not) | B | [x] (PR #9) |
| 12 | Dış mesaj bekçisi + dış uyumsuzluk | B, C | [x] (PR #10) |
| 13 | "I just walked in" sayfası (devir notu) | B, C, D | [x] (PR #10) |
| 14 | Karne: 7 ölçü + bulgular dosyası | C, A | [x] (PR #11) |
| 15 | Rol seçimi, Hücre ve Telefon görünümleri, PWA | D | [x] (PR #11); telefona kurulum kullanıcıda (https gerekir) |
| 16 | Cevap anahtarı tamam + 14:21 altın senaryo + not | A | [x] (PR #12); anahtar 1.0-rc: A'nın gözden geçirmesi + S1-O05 mentor teyidi açık |
| 17 | Risk altındaki kararlar + karar-dakika | B, C | [x] (PR #12) |
| 18 | Kim ne biliyor (3 renk) | C, D | [x] (PR #13) |
| 19 | En az mesaj önerisi | C | [x] (PR #13) |
| 20 | S2 + S3 kör çalıştırma | A | [ ] S2 yapıldı (10 Aralık: 41 bulgu, izlenebilirlik %100, karne dolu); S3 bekliyor |
| 21 | Teslim paketi: Docker Compose, on-prem notu, README testi | E | [ ] kod `main`'de (PR #14, güvenlik #21, #23, #24); Docker hiç derlenmedi, ekipte biri dener; pitch/video elle |
| 22 | Görsel yenileme: Elia renkleri + D (Vercel) düzeni, ayrı sayfa `/overview` | D | [~] `/overview` yazıldı (mock ile denendi); eski Wall ve `/onizleme` aynen duruyor |

**Şu an (10 Aralık):** 01–19 ve 21'in kodu `main`'de (PR #3–#24). S1 ve S2 gerçek modelle çıkarıldı. Sonradan eklenenler: saha checkpoint'leri ve olay açma (#18), harita (#18), "Do now" önceliği ve gruplama (#22), güvenlik faz 0–2a (#21, #23, #24). Kalan: S3 kör çalıştırma, yönetim raporu, Docker denemesi, pitch.

---

## Hazırlık

### 00 Kullanıcının hazırlıkları (agent YAPAMAZ)
- [ ] GitHub: ekip üyelerini `iremsaniyebaran/compass-cop-ilot` deposuna collaborator olarak ekle (İrem).
- [ ] `main` koruması: Settings → Branches → kural: PR zorunlu, "Require status checks: ci" (özellik 01'den sonra). Not: GitHub Free'de private depoda dal koruması kapalı olabilir; o zaman kural ekip anlaşmasıyla uygulanır (agent zaten `main`'e push etmez).
- [ ] Her ekip üyesi: Anthropic API anahtarını kendi `.env` dosyasına koyar (`.env.example`'dan kopyala) ya da `ant auth login` ile giriş yapar. Anahtar sohbete, koda, gruba yazılmaz.
- [ ] Her ekip üyesi: Elia'nın zip'ini `data/` altına açar (`data/1_dataset_for_teams/...`, bkz. `data/README.md`).
- [ ] Python 3.12 + Node 24 kurulu; `python -m venv .venv && pip install -e ".[dev]"`; `cd web && npm install` (01'den sonra).
- [ ] İlk gün Elia mentoruna sorulacaklar (E): `docs/regulations.md` → Mentora sorulacaklar + S1-O05 doğrulaması + checkpoint listeleri gerçek prosedüre uyuyor mu.

## Dilim 0 (Çarşamba 24:00): S1'de uçtan uca akış

### 01 İskelet: API + web + CI
**UI:** `web/` Vite + React + TS projesi; tek sayfa "COP-ilot is running" + API sağlık durumu (`GET /api/health` → `{"status":"ok"}`); `uiSystem.md` token'ları `web/src/styles/tokens.css`'te.
**Logic:** `api/main.py` FastAPI uygulaması (`/api/health`, CORS sadece `http://localhost:5173`); `pyproject.toml`'a `api` paketi, `beautifulsoup4`, `ruff` eklenir; `.gitignore`'a `runs/`; `pyproject.toml` pytest `markers = ["dataset: needs Elia data in data/"]`; Vite proxy `/api` ve `/ws` → `http://localhost:8000`.
**Bitti sayılır:**
- [x] `uvicorn api.main:app --reload` ve `npm run dev` birlikte çalışıyor; sayfada "API: ok" (1280×800 ve 375×812'de denendi; API kapalıyken "API: Can't reach the COP-ilot server.").
- [x] `ruff check .` ve `pytest -q` temiz (36 test); `npm run lint` ve `npm run build` temiz.
- [x] `.github/workflows/ci.yml` `techContext.md`'deki haliyle eklendi; ilk PR'da CI yeşil (PR #3: python ve web geçti).

### 02 Metin okuyucuları
**Logic:** `ingest/whatsapp.py`, `jabber.py`, `email.py`, `calls.py`, `transcripts.py`; her biri `read(path, scenario, root) -> list[Message]` (`ingest/teams.py` kalıbı); `ingest/load.py` → `load_scenario(scenario) -> list[Message]` tüm okuyucuları çalıştırır, roster ile zenginleştirir, `sent_at`'e göre sıralar. Model çağrısı yok.
**Bitti sayılır:**
- [x] Her okuyucunun kendi yazdığımız fixture'la testi var (Elia metni kopyalanmaz): `tests/test_readers.py`, `tests/fixtures/*_mini.*`.
- [x] `python -m ingest.load S1` mesaj sayısını kanal bazında yazar (S1: 298); hiçbir mesajın `sent_at`'i boş değil, saat dilimi Europe/Brussels (`ingest.common.BRUSSELS`).
- [x] `outbound` doğru: basın/partner/NCCN'e giden mesajlar `True` (kural: `systemPatterns.md` → 19; S1'de 34 giden mesaj elle kontrol edildi).

### 03 Excel kayıt defteri + EECOMM okuyucuları
**Logic:** `ingest/logging_xlsx.py` (ACTIES sekmesi → `Message` + `channel=logging`; olay sekmeleri; gizli satırlar okunur ve `conversation` sonuna ` (hidden)` eklenir); `ingest/eecomm.py` (PDF anlık görüntüleri; her hücre bölümünün önceki görüntüye göre **farkı** mesaj olur).
**Bitti sayılır:**
- [x] Testler (kendi küçük xlsx/PDF fixture'larımızla) geçiyor: `tests/test_logging_eecomm.py`, dosyalar test sırasında üretilir (depoda ikili dosya yok).
- [x] S1'de ACTIES satırları mesaj olarak geliyor (31 eylem + 16 durum); aynı EECOMM bölümü değişmediyse yeni mesaj üretilmiyor (fixture'da test edildi; S1'de her sürümde her bölüm değişiyor: 26 mesaj).

### 04 Claude çıkarımı + önbellek
**Logic:** `core/extract.py` + `prompts/extract_claims.md`; mesaj başına bir çağrı, çıktı `ExtractionResult` (claims + decisions + questions); `evidence_span` mesajda birebir yoksa iddia atılır; önbellek `cache/<scenario>/<message_id_hash>_<prompt_hash>.json`; `python -m core.extract S1` tüm senaryoyu çıkarır (önbellekteyse API'ye gitmez). Kalıp: `techContext.md` → Claude.
**Bitti sayılır:**
- [x] Önbellekten ikinci çalıştırma 0 API çağrısı yapar (sayaç yazdırılır): sahte istemciyle test edildi.
- [x] Fixture testinde: aynı bilgi NL ve FR'de → aynı `asset_id` + `attribute` + `value` (`uit` / `hors service` → `out`).
- [x] Reddetme (`stop_reason == "refusal"`) mesajı atlar ve `runs/<S>/extract_errors.jsonl`'e yazar; akış durmaz (API hatası da).
- [ ] Gerçek API ile S1'de deneme (`python -m core.extract S1 --limit 20`, sonra tümü): API erişimi yok, maliyet onayı bekleniyor (`--dry-run`: S1 ~13 $, üçü ~37 $, kaba tahmin).

### 05 Kayıt (ledger) + varlık durumu
**Logic:** `core/ledger.py` (`databaseSchema.md`'deki SQLite şeması, sadece ekleme); `core/state.py` → `asset_states(claims, at) -> list[AssetState]` (t anına kadarki iddialardan); `core/pipeline.py` → `python -m core.pipeline S1` = yükle + çıkar + kaydet → `runs/S1/ledger.sqlite`.
**Bitti sayılır:**
- [x] SQLite tetikleyicileri UPDATE ve DELETE'i reddediyor (test).
- [x] **Kontrol sorusu:** S1'de t=16:57'de 380.141'in `earthed` değeri `yes`. Doğrulandı (2026-12-09): API kredisi olmadığından E40'ın 17 mesajı oturumda elle çıkarıldı (önbellekte `manual`), `python -m core.pipeline S1 --offline` → `'yes'`; 16:56'da `no`, 17:18 itfaiyenin "bekliyoruz" çıkarımıyla `uncertain`, 17:41 teyitle tekrar `current`. Tam S1 çıkarımı kredi bekliyor.
- [x] Varlık adları `grid/stations.csv` / `circuits.csv` + `config/regions.json` eş adlarıyla eşleniyor; eşlenemeyen iddia `asset_id=None` ("unmapped").

## Dilim 1 (Perşembe 11:00): Elia'nın çekirdek istekleri

### 06 Etiket, puan, güncellik, çelişki, bayat ekip
**Logic:** `core/score.py` (`systemPatterns.md` → Puan), `core/conflict.py` (aynı varlık + özellik, farklı değer, ikisi de güncel; aynı değer başka dilde çelişki değil), bayat ekip = bir hücrenin son mesajı geçersiz (`expired`) bir değere dayanıyor. Düşük kesinlikli çıkarım kırmızı uyarı üretmez, `Question` açar.
**Bitti sayılır:**
- [x] 14:21 altın örneği beklenen 5 çıktıyı veriyor (`tests/test_rules_alerts.py::test_golden_1421_five_outputs`; 16'daki tam fixture klasörü hâlâ 16'nın işi).
- [x] S1'de 38.000/83.000 çelişki olarak (S1-C02), 2,8/1,9 GW düzeltme olarak işaretleniyor (elle çıkarılan 27 rakam mesajıyla, 2026-12-09).
- [x] `sim.evaluate` yanlış alarm tuzaklarından hiçbiri tetiklenmiyor: 0/11. Dikkat: S1'in sadece elle çıkarılan 44 mesajında (E40 + rakamlar); tam çıkarımda tekrar bakılmalı.

### 07 Kim bilmeli, taslak, onay, gönderim kaydı, müşteri hatırlatması
**Logic:** `align/who_needs.py` (bölge profili + olay türü + checkpoint `notify`); `align/drafts.py` + `prompts/draft_message.md` (alıcının dilinde, sadece teyitli iddialardan); onaylar `approvals` tablosuna (kim, ne zaman); gönderim kaydı = veri setindeki giden mesajlar + onaylanan taslaklar; durum teyitli olunca ilgili DSO/şebeke kullanıcısı için "Call back" kartı.
**Bitti sayılır:**
- [x] Her uyarı kartı `Alert` yapısında (ne değişti, risk altındaki karar, kim yapmalı, taslak).
- [x] Onaylanmamış taslak gönderim kaydında görünmez; reddedilen taslak kaybolmaz, kayıtta "rejected" (test).
- [x] Taslak metni NL alıcıya NL, FR alıcıya FR (dil, tarafın kendi mesajlarından; S1'de E40 itfaiyesine NL taslak).
- [ ] Taslakları `prompts/draft_message.md` ile Claude'a cilalatmak: API kredisi gelince (şimdilik `config/draft_templates.json` şablonları).

### 08 Yetkili talepleri, checkpoint işaretleme, kanal sinyali
**Logic:** `align/obligations.py` (yetkili sınıfındaki talep → `Obligation`, `config/freshness.json` `cadence_requests` ile süre); `align/incidents.py` (iddialardan olay türü + aşama işaretleme, `core/checkpoints.py` kuralları); `sim/heartbeats.py` (veri setinde sinyal yok: her kanal için 5 dk'da bir sentetik sinyal; S3'te Teams 11:20–14:05 arası sinyal yok).
**Bitti sayılır:**
- [x] S1 E40: 17:10'da "fire" için geciken bildirim uyarısı var (kırmızı, 13 dk); 17:41'de kapanıyor (S1'in elle çıkarılan mesajlarında ve fixture testinde).
- [x] FOD Economie'nin 30 dk ritmi kaçınca uyarı çıkıyor (fixture testi: 18:30 → 19:30 arasında 19:00'dan sonra kırmızı).
- [x] S3'te 11:30'da Teams "down" (`sim/heartbeats.py`, kesinti S3 README'sinden `config/heartbeats.json`'a; fixture testi + S3 mesajlarıyla 11:26–14:00 down, 14:15 online).
- Not: S1 değerlendirmesinde yanlış alarm 0/11, recall değişmedi; `outdated_partner` precision tekrarlar yüzünden düştü (aynı O01/O03 maddesine birden çok kart). Anahtarda olmayan 3 bulgu: polis/itfaiyeye "hat açıldı" (16:08) ve polise "konum teyit edildi" (16:24) bildirimi geç; gerçek olabilir, 16'da anahtarla birlikte bakılmalı. Başvuru/yayın tarafları (CCB, şeffaflık platformu/IIP) veri setinde kanal olmadığı için uyarı üretmiyor.

### 09 Anlık görüntü API'si + replay
**Logic:** `api/` → `productContext.md` → API tablosundaki tüm uçlar; `Snapshot` modeli `core/schema.py`'ye eklenir (ekibe haber ver); WebSocket replay sunucu saatini ilerletir ve her tikte `Snapshot` yollar.
**Bitti sayılır:**
- [x] `GET /api/snapshot?scenario=S1&at=2027-01-19T16:57:00+01:00` < 1 sn döner: ilk yükleme ~80 ms, sonra ~30–50 ms (ledger'dan; model çağrısı yok).
- [x] `/ws/replay` hız 60 ile S1'i ~7,5 dakikada bitiriyor: tik başına 1 sn, S1 ~435 dk → ~7,3 dk (hesap; testte `interval=0` ile uçtan uca, son tik senaryonun son mesajı).
- [x] API testleri (`fastapi.testclient`, `httpx` dev bağımlılığı, kullanıcı onayı) geçiyor: `tests/test_obligations_api.py`. `/api/catchup` ve `/api/scorecard` 13 ve 14'e kadar 501.

### 10 Duvar görünümü
**UI:** `/wall`: üst çubuk + "Do now" şeridi (en fazla 3 kart) + varlık tablosu + harita + sağda uyarı listesi + alt replay çubuğu (`productContext.md` → Duvar). Önce mock `Snapshot` ile.
**Logic:** Snapshot'a bağlanır; karttaki kaynağa tıklayınca mesaj paneli; Approve/Edit/Reject `POST /api/actions`. `/wall` API'yi okur, `/wall?mock=1` ekip yazımı mock'u (API'siz arayüz işi için).
**Bitti sayılır:**
- [x] 1920×1080 ve 1280×800'de kaydırmadan "Do now" + harita görünüyor (mock ile; 375×812'de sıra Do now → uyarılar → harita → tablo).
- [x] Varlık başına tek pin; renk durumla eşleşiyor (mock: out kırmızı, partial amber, in service yeşil; 150.71 17:28'de yeşile dönüyor).
- [x] Replay sırasında 16:57'de E40 kartı beliriyor: gerçek S1 (elle çıkarılan mesajlar) + API ile 16:56'da yok, 16:57'de "Fire & rescue is working with old information" var; 17:02'den sonra "fire still waiting: Line earthed" (NL taslakla). Approve API'ye kaydediliyor; WebSocket replay 300×'te saniyede 5 dk.
- Not: 16:57'de aynı anda IT, SOC, NCC, CCP, Main crisis room, CCC için de kırmızı "eski bilgi" kartı çıkıyor (16:11 Teams General'deki "not earthed" kanalın tüm üyelerine duyurulmuş sayılıyor). Çözüldü (kullanıcı kararı): kural 27'ye bayat ekip sınırı eklendi; S1 16:57'de 15 kart yerine 10, yanlış alarm 0/11, recall aynı.

### 11 Kalan okuyucular
**Logic:** `ingest/press.py` (docx + html, `outbound=True`), `social.py` (social_media_export.csv, sms_broadcast_log.csv; `source_class=public` ya da Elia hesabıysa `outbound=True`), `forms.py` (NCCN docx), `notes.py`.
**Bitti sayılır:**
- [x] Testler geçiyor (`tests/test_readers_public.py`, docx'ler test sırasında üretilir); `python -m ingest.load S1` tüm kanalları sayıyor: 552 mesaj (basın 9, sosyal 36, form 3, not 3). Yeni mesajların çıkarımı API kredisi bekliyor.

## Dilim 2 (Perşembe 15:00): Elia'nın bütün istekleri tamam

### 12 Dış mesaj bekçisi + dış uyumsuzluk
**Logic:** `align/outbound_check.py`: her `outbound` mesajın iddiaları o anki tabloyla karşılaştırılır; çelişen cümle → kırmızı + kaynak; dış tarafın yanlış beyanı → `ExternalMismatch` + düzeltme taslağı; dayandığı iddia sonradan geçersiz olan dış açıklama → "update needed".
**Bitti sayılır:**
- [x] S1: 15:02 EN açıklaması ve 17:00 güncellemesi 2,8 GW yüzünden işaretleniyor (B01, B02; 16:41 tweet'i de: B03); NCCN 18:05 "tranche 7" uyumsuzluğu yakalanıyor (X01, kırmızı, NL/EN düzeltme taslağı, 18:25'te CCC araması ile kapanıyor). Ayrıca FOD 18:15 2,8 GW (X02) ve haber 17:20 83.000 (X03). `sim.evaluate`: dış uyumsuzluk 3/4, dışarı giden metin 3/4, yanlış alarm 0/11. S1'in 18 mesajı daha oturumda elle çıkarıldı (önbellekte `manual`).
- Yakalanmayanlar: X04 (haberde polisin "tehlike yok" sözü; çıkarımda topraklama iddiası çıkmıyor) ve B04 (19:00 FR basın taslağı; "Arlon-Bastogne bağlantısı" devre grubuna eşlenmeli). Tam çıkarımda tekrar bakılacak.

### 13 "I just walked in" sayfası
**UI:** `/catchup` (`productContext.md` → Yeni geldim).
**Logic:** `align/catchup.py` → `CatchUp`; durum cümleleri `prompts/catchup.md` ile ama sadece kaynaklı iddialardan; her satırda kaynak.
**Bitti sayılır:**
- [x] S1 21:00'de sayfa tek ekranda (gerçek S1 + API: 1280×800'de 800 px, 1920×1080'de 1080 px; 375×812'de alt alta); her satırın kaynağı açılıyor (23 satırın hepsinde çip, panelde mesaj olduğu gibi); açık işler sahipleriyle (6/6). `/catchup?mock=1` mock'u tutar.
- Not: cümleler şablonla (kredi yok); `prompts/catchup.md` ile model cilası sonra, yeni bilgi eklemeden. "Decisions at risk" şimdilik sadece uyarıların `decision_at_risk` alanından; tam hali 17.

### 14 Karne
**UI:** `/scorecard`: 7 ölçü + karar-dakika, S1 / S2 / S3 sütunları.
**Logic:** `core/pipeline.py` `runs/<S>/findings.json` yazar (`sim/evaluate.py` biçimi); `align/metrics.py` 7 ölçüyü hesaplar.
**Bitti sayılır:**
- [x] `python -m sim.evaluate S1 runs/S1/findings.json` çalışıyor; sonuç karnede aynı: karne `evaluate()`'i aynı bulgular dosyasıyla çağırır (test: `test_scorecard_matches_the_evaluator_and_keeps_blind_scenarios_blind`; S1: çelişki 2/6, yanlış alarm 0/11 iki yerde de). S2/S3 çalıştırılmadı: "Not run yet".
- Sayfa API'ye bağlı (`/scorecard?mock=1` mock): gerçek S1 karnesi değerlendiriciyle aynı (çelişki 2/6, yanlış alarm 0/11, karar-dakika 689 / –). Karar-dakikanın araçlı değeri 17'de.

### 15 Rol seçimi, Hücre ve Telefon görünümleri, PWA
**UI:** `/` "Who are you?", `/cell/:cellId`, `/phone` (`productContext.md`); `vite-plugin-pwa` ile kurulabilir; son `Snapshot` çevrimdışı gösterilir.
**Bitti sayılır:**
- [x] 375×812'de Telefon görünümü kaydırmasız ilk kartı gösteriyor: gerçek S1 + API, Field North, 17:10: "380.141 is earthed. You may approach." + 7 adım (3 ✓, ● Fire out / site safe) + "fire waiting 13 min · Line earthed". Hücre (CCNO, 17:10): 1 uyarı, 4 taslak (itfaiyeye NL). `?mock=1` mock'u tutar.
- [x] Ağ kesikken sayfa açılıyor ve "Offline – showing …" şeridi çıkıyor: API kapalıyken Duvar son görüntüyü "Offline – showing 17:10" ile gösterdi; önizleme sunucusu tamamen kapalıyken sayfa service worker'dan açıldı (`npm run build` + `web-preview`).
- [ ] Telefonda "Ana ekrana ekle" ile kuruluyor (Chrome Android'de denendi): manifest + service worker hazır (önizlemede `activated`); telefonda deneme kullanıcıda. Dikkat: service worker güvenli bağlam ister (https ya da localhost); telefondan LAN IP'si (http) ile açılınca kurulmaz, 21'de https'li yayın ya da tünel gerekir.

### 16 Cevap anahtarı tamam + altın senaryo
**Logic:** `sim/answer_keys/S1.json` v1.0 (A gözden geçirir; S1-O05 mentorla teyit); `tests/fixtures/golden_1421/` PDF'teki 14:21 örneği (kendi yazdığımız 4 mesaj); `docs/how-we-built.md` (nasıl yaptık notu).
**Bitti sayılır:**
- [x] Altın senaryo testi beklenen 5 çıktıyı doğruluyor: `tests/test_golden_1421.py`, `tests/fixtures/golden_1421/` (roster, Teams, WhatsApp, çağrı notu; basın taslağı docx testte üretilir; `extraction.json` = beklenen el çıkarımı) gerçek okuyuculardan ve tam `snapshot`'tan geçiyor; ayrıca ekip C'nin kararı 14:10'dan beri risk altında, müşteri sözü CCNO teyidinden (14:30) sonra.
- Anahtar: `python -m sim.check_key S1` → 43 madde, 101 kanıt referansının hepsi bir mesaja denk geliyor; sürüm `1.0-rc`. Anahtar sistemin çıktısına göre değiştirilmedi. v1.0 için A'nın gözden geçirmesi ve S1-O05'in mentorla teyidi gerekiyor.
- `docs/how-we-built.md` yazıldı (Türkçe; sonuçlar ve sınırları dahil).

## Dilim 3 (Perşembe 20:00): farkımız (her biri ya bütün ya hiç)

### 17 Risk altındaki kararlar + karar-dakika
**Logic:** Kararlar mesajlardan + ACTIES'ten (`DecisionKind`); `depends_on` karar anındaki durumdan kuralla; dayanak değişince `at_risk_since`; karar-dakika = (güncellendiği an − dayanağın değiştiği an).
**Bitti sayılır:**
- [x] S1 E40 kararı 44 dk (itfaiyeye geri arama sözü: risk 16:57, kapanış 17:41; fixture testi `tests/test_decisions.py` ve gerçek S1); karnede araçsız/araçlı karar-dakika: S1 689 / 136 (araç kendi replay'inde 7 karar için 605 dk ölçtü).
- S1 `sim.evaluate`: risk altındaki karar 4/7 (D01, D03, D04, D05), yanlış alarm 0/11. Yakalanmayanlar D02 (ORES 19:22), D06 (19:00 basın taslağı), D07 (E40 şerit tahmini): mesajları henüz çıkarılmadı.

### 18 Kim ne biliyor
**UI:** Duvar ve Hücre'de her hücre × kritik bilgi için gri / sarı / yeşil; detay panelinde 5 seviye (`Level`).
**Bitti sayılır:**
- [x] S1 19:22'de ORES/CC-Sud Arlon–Bastogne için sarı/gri, 19:41'den sonra yeşil: 220.142 için 19:22'de DSO (ORES), Neighbouring TSO (Creos) ve CCC (19:00 basın taslağı) amber, CC-Sud yeşil (kendisi devreye aldı); 19:45'te hepsi yeşil. S1'in 17 Arlon–Bastogne mesajı oturumda elle çıkarıldı (`manual`); bu, O02, B04 ve D02'yi de yakalattı. Duvar'da "Who knows what" sekmesi, Hücre'de kendi satırı vurgulu ızgara; kareye tıklayınca seviye + kaynaklar.

### 19 En az mesaj önerisi
**Logic:** `align/minimal.py` greedy set cover: farkları kapatan en az mesaj; "N gaps, M messages" + her mesaj taslağıyla; onaylanınca düğümler yeşil.
**Bitti sayılır:**
- [x] Testte bilinen küçük örnekte optimuma eşit sonuç (`tests/test_beliefs_minimal.py`: greedy 3 = kaba kuvvet optimumu 3). S1 19:22: 9 boşluk, 7 mesaj (CC-Sud → DSO WhatsApp grubu: 220.142 + Balen-Noord; Creos'a doğrudan…). Duvar'da "Fewest messages: N gaps, M messages" açılır bölümü; onaylanan mesajın kapattığı kareler yeşil kesik çerçeveli ("approved, not sent by the system").

### 20 S2 + S3 kör çalıştırma
**Logic:** Perşembe 20:00'de bir kez çalıştırılır; sonuç olduğu gibi karneye; kod S2/S3'e bakılarak değiştirilmez.
**Bitti sayılır:**
- [ ] `runs/S2`, `runs/S3` bulguları ve karne sütunları dolu; `changelog.md`'ye sonuç satırı.

## Teslim (Perşembe 22:00 özellik dondurma → Cuma 09:00)

### 21 Teslim paketi
**Logic:** `docker-compose.yml` (api + web, tek komut; Docker ekipte birinin makinesinde denenir); `docs/on-prem.md` (değiştirilebilir model katmanı, önbellekten internetsiz replay, veri Elia'dan çıkmaz); README'yi ekip dışından biri temiz makinede dener; pitch, yedek video, 2 kronometreli prova (E, elle).
**Bitti sayılır:**
- [ ] Temiz klonla README adımları çalışıyor.
- [ ] Challenge PDF'indeki 21 satırın hepsi ✓ (`docs/COP-ilot kapsam plani v2.pdf` Bölüm 1 tablosu).

### 22 Görsel yenileme: Elia renkleri + D (Vercel) düzeni
**Seçim (kullanıcı, 2026-12-10):** D (Vercel tarzı), **eski arayüz de kalsın**. Bu yüzden yeni görünüm ayrı sayfa: `/overview` (`web/src/routes/Overview.tsx`, `styles/overview.css`, stiller `.ov` altında, koyu tema token'larına dokunmaz). Wall üst çubuğunda "Overview" linki; `/overview` sekmelerinde Full Wall / Simple / I just walked in / Report / Scorecard.
- [x] `/overview`: 4 sayı kartı (Actions needed, Cells out of sync, Decision-minutes at risk, Channels online), Needs action (taslak aç → Approve), Who knows what (hücre başına en kötü durum), Incidents (checklist adımları); hepsi `Snapshot`'tan, replay saatiyle.
- [ ] Gerçek API ile S1 17:10 ve 19:30'da kontrol (yerelde veri yok, sadece mock denendi).
- [x] **Elia görünümü (tüm uygulama):** `<html data-theme="elia">` ile her ekran (Wall, Hücre, Telefon, `/onizleme`, I just walked in, Karne, Rapor, giriş) açık tema + Elia renkleri; harita açık altlık (positron). Klasik koyu tema varsayılan ve değişmedi. Anahtar: üst çubukta / girişte "Elia look" ↔ "Classic look" düğmesi ya da herhangi bir adrese `?theme=elia` / `?theme=classic` (localStorage `copilot.theme`). Dosyalar: `web/src/api/theme.ts`, `components/ThemeSwitch.tsx`, `styles/theme-elia.css`.
- [x] **Sade Wall (Elia görünümünde `/wall`):** kullanıcı eski düzeni "bilgi yığını, köşeye sıkışmış harita" buldu. Elia görünümünde Wall: üstte tek satır (senaryo, saat, "N channels online" ya da sessiz kanal adı, rol), solda tek liste "Needs action" (her madde tek satır, All/Act/Check filtresi; tıklayınca AlertCard'lar açılır ve harita o varlığa uçar), sağda büyük harita, altında sekmeler (Assets, Who knows what, Incidents, Fewest messages) kapalı gelir. Aynı veri ve aksiyonlar (`Wall.tsx` içinde `eliaLook` dalı, `styles/wall-simple.css`). Klasik Wall değişmedi. Gerçek S1 17:10 ile denendi.
- [ ] Kullanıcı beğenirse demoda Elia görünümü gösterilecek (karar kullanıcıda).
Aşağıdaki eski plan (tüm görünümleri yeni token'lara çevirmek) kullanıcının "eskisi de dursun" kararıyla askıda:
Kullanıcı kararı (2026-12-10): 3 dakikalık sunumda jüri ilk bakışta anlasın ve araç Elia'nın kendi aracı gibi görünsün. **Backend işleri (04 gerçek çıkarım, 20 kör çalıştırma) bitince başlanır**; o zamana kadar mevcut koyu tema kalır, yeni stil parça parça uygulanmaz.
**UI:** `uiSystem.md` (token'lar, Layout, StatusList, butonlar, Yapma) ve `productContext.md` → Duvar (durum bandı, Needs action, Who knows what, Channels, katlanmış bölümler). Önce `?mock=1` ile 1280×800 ve 375×812 ekran görüntüsü, kullanıcı onayı, sonra tüm görünümler.
**Logic:** yeni API yok; durum bandı sayıları `Snapshot`'tan (aksiyon = Needs action satırı, senkron dışı hücre = en az bir amber/kırmızı inanç, karar-dakika = 17). Hücre satırı durumu `Belief`'ten en kötü seviye.
**Bitti sayılır:**
- [ ] `web/src/styles/tokens.css` yeni token'larla; koyu renk token'ı kalmadı.
- [ ] Duvar: bant → Needs action → Who knows what → Channels → katlanmış Assets / Checklists / All alerts; 1280×800'de kaydırmadan bant + Needs action + Who knows what görünüyor.
- [ ] Hücre, Telefon, I just walked in, Karne aynı token'larla.
- [ ] Turuncu sadece birincil buton, aksiyon kenarı ve logo şeridinde; turuncu üstünde beyaz metin yok; Elia logosu yok.
- [ ] 14:21 altın senaryo yeni ekranda baştan sona oynuyor; `npm run lint && npm run build` temiz; `ui-registry.md` güncel.

## Geride kalırsak: kesme sırası (her biri bütünüyle çıkar)
1. Soy ağacı görünümü → çelişki kartındaki iki cümle yeter.
2. 19 En az mesaj → risk altındaki her karar için tek taslak.
3. 18 Kim ne biliyor → sadece "bayat bilgiyle çalışan hücreler" listesi (06 karşılıyor).
4. Canlı mesaj girişi → kayıtlı replay + yedek video.
Asla kesilmez: 01–16, 17.

## Sonraki sürüm adayları
- 17 için not: `Decision.external = message.outbound`; ama gelen bir aramada (itfaiye → Elia) Elia'nın verdiği söz ("geaard olunca geri arayacağız") dış söz olduğu halde `external=False` çıkıyor. 17'de karar sahibi Elia ve muhatap dışarıdaysa `external=True` olmalı.
Teams sekmesi; senaryo üreteci; gerçek giriş (Entra ID); REMIT/IIP yayınlarını `regulatory` kanalı olarak okumak; tatbikat modu.

## Değişiklik Günlüğü
Ayrı dosyada: `memory-bank/changelog.md`.
