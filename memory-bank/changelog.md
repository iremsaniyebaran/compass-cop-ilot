# changelog: değişiklik günlüğü

Her özellik ya da önemli düzeltme bitince bir satır eklenir; otomatik yüklenmez, gerektiğinde okunur. Kullanıcı kararları "(kullanıcı kararı)" diye işaretlenir.

| Tarih | Özellik | Not |
|---|---|---|
| 2026-12-09 | — | Depo iskeleti: `core/schema.py` sözleşmesi, CLAUDE.md kuralları, `.gitignore` (veri seti, `.env`, `cache/`). |
| 2026-12-09 | — | Blockchain iptal (kullanıcı kararı); yerine append-only kayıt. |
| 2026-12-09 | — | Teams okuyucu + roster zenginleştirme (S1'de 137 mesajın hepsi hücreye eşlendi). |
| 2026-12-09 | — | Mentor geri bildirimi 1: güncellik (current/uncertain/expired, `config/freshness.json`), kaynak sınıfı (`config/sources.json`), yükümlülük, dış uyumsuzluk ve CatchUp modelleri, bölge profili (`config/regions.json`). |
| 2026-12-09 | — | Mentor geri bildirimi 2: S1 cevap anahtarı v0.1 (43 madde, 7 kategori) + `sim/evaluate.py`; araçsız S1 karar-dakika tabanı 689. |
| 2026-12-09 | — | Mentor geri bildirimi 3: olay checkpoint kütüphanesi (`config/checkpoints.json`, `core/checkpoints.py`), rol seviyeleri, checkpoint'i saha operatörü ve admin oluşturur, yapay zeka sadece taslak (kullanıcı kararı); 5 dk kanal sinyali (`core/channel_health.py`) (kullanıcı kararı). |
| 2026-12-09 | — | Düzenleme haritası `docs/regulations.md` (+ PDF); yasal süreli checkpoint'ler: NIS2 CCB 24 s / 72 s / 1 ay, kapasite kaybı yayını 60 dk (taraf başına `notify_deadlines`). 22 test geçiyor. |
| 2026-12-09 | — | Uygulama biçimi: tek web uygulaması (PWA), dört görünüm; önerildi, mentor geri bildirimi bölümüyle proje dosyasına girdi. |
| 2026-12-09 | — | Proje hafızası `memory-bank/` (prepamd) kuruldu; eski CLAUDE.md kuralları `systemPatterns.md`'ye taşındı. |
| 2026-12-09 | 06, 08 | Kural düzeltmeleri: replay'de gelecekteki bildirim/adım görülmüyor (`checkpoints`); güncellikte zayıf iddia (teyitsiz, düşük kesinlikli çıkarım) sadece `uncertain` yapar, soru ve `public` kaynak yok sayılır, aynı dakikada sadece düzeltme kazanır; aynı değer başka dil/biçimde değişiklik değil (`core/values.py`, `config/values.json`); `approve_step` sadece Seviye 3, adım başına `approved_by`/`approved_at` (şemaya iki isteğe bağlı alan); sahadan eklenen adım admin onayı bekler; checkpoint tarafları ve hücre eş adları roster'a eşlendi (`config/parties.json`, `core/parties.py`). 34 test geçiyor. |
| 2026-12-09 | 01 | İskelet: `api/main.py` (`GET /api/health`, CORS sadece `localhost:5173`), `web/` (Vite 8 + React 19 + TS 7, token'lar, "COP-ilot is running · API: ok", `/api` ve `/ws` proxy), `.github/workflows/ci.yml`, `pyproject` (`api` paketi, bs4, ruff, `dataset` işareti, ruff ayarı), `.gitignore` `runs/`. 36 test. `httpx` yok: API testleri şimdilik TestClient'sız (09'da `httpx` eklemek için ekibe sor). |
| 2026-12-09 | 02 | Metin okuyucuları: `ingest/whatsapp.py`, `jabber.py`, `email.py`, `calls.py`, `transcripts.py`, ortak `ingest/common.py` (Brüksel saati tzdata'sız, veri yolu, etiket satırı), `ingest/load.py` (`load_scenario`, roster, outbound kuralı, `python -m ingest.load S1`). S1/S2/S3: 298/282/253 mesaj, çözülemeyen gönderen yok. 44 test (1'i veri setli, CI'da atlanır). |
| 2026-12-09 | 03 | `ingest/logging_xlsx.py` (ACTIES + olay sekmeleri; Guideline/overview/Feedback atlanır; 3 saat biçimi, boş saat üst satırı alır, gizli satır "(hidden)"; ACTIES durumu ayrı mesaj: zamanlı kapanış kendi saatine, zamansız durum defterin son saatine), `ingest/eecomm.py` (sürümler arası bölüm farkı; eski damga → dışa aktarım saati), `scenario_date` (README'den), roster'da tekil rolden eşleştirme, `CM` → Main crisis room eş adı. S1/S2/S3: 501/485/453 mesaj. 48 test. |
