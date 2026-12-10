# techContext: teknik bağlam

**Sürümler kontrol tarihi: 2026-12-09** (`pip index versions`, `npm view`, `create-vite` React-TS şablonu).

## Ortam
- Python 3.12 (ekipte 3.12.6 denendi), venv `.venv`, `pip install -e ".[dev]"`.
- Node 24 (24.15.0) + npm 11.
- Windows'ta Git Bash ya da PowerShell; komutlar ikisinde de aynı (aşağıda).
- Docker isteğe bağlı (özellik 21); İrem'in makinesinde yok.

## Stack: çalışma zamanı
| Paket | Sürüm | Amaç |
|---|---|---|
| pydantic | 2.14 | şema (`core/schema.py`) |
| fastapi | 0.166 | API + WebSocket |
| uvicorn[standard] | 0.56 | sunucu |
| anthropic | 2.18+ (son 2.19.0) | Claude çağrıları |
| openpyxl | 3.1.5 | Excel kayıt defteri |
| pymupdf | 2.2 | EECOMM PDF |
| python-docx | 1.2.0 | basın, NCCN formu |
| beautifulsoup4 | 4.15 | basın html (özellik 01'de eklenir) |
| python-dotenv | 1.2 | `.env` |
| joserfc | 1.8 | kurumsal girişte (OIDC) kimlik sağlayıcının imzalı ID belirtecini doğrulama (`api/oidc.py`, güvenlik S1.1; kullanıcı onayı 2026-12-10) |
| cryptography | 46+ (kilitte 51) | şifreli yedek, AES-256-GCM (`core/backup.py`, S1.7; joserfc de kullanır); hibrit Ed25519 + ML-DSA-65 imza (çapa, arşiv; `core/pqc.py`, Faz 3). SLH-DSA henüz yok. Tüm algoritmalar `config/crypto.json` |
| webauthn | 3.0 | passkey ile imzalı onay (`core/passkeys.py`, güvenlik S2.1; kullanıcı "ikinci yarıyı yap" dedi, 2026-12-10) |
| sqlcipher3-wheels | 0.5.7 (SQLCipher 4.12) | ledger diskte şifreli (`core/dbcrypt.py`, S2.3); anahtar yoksa standart sqlite3 |
| react / react-dom | 19.3.1 | arayüz |
| react-router | 8.5.3 | route'lar |
| maplibre-gl | 6.21.0 | harita |
| vite-plugin-pwa | 2.0.0 | kurulabilir uygulama (Vite 8 destekli) |
| @fontsource/ibm-plex-sans, @fontsource/ibm-plex-mono | 5.3 | yazı tipleri pakette (internetsiz çalışır) |

## Stack: geliştirme
| Paket | Sürüm | Amaç |
|---|---|---|
| pytest | 9.2 | test |
| ruff | 0.17 | Python lint (özellik 01'de eklenir) |
| httpx | 0.28+ | `fastapi.testclient` için (özellik 09, kullanıcı kararı) |
| vite | 8.4 | geliştirme sunucusu, build |
| @vitejs/plugin-react | 6.3 | |
| typescript | ~7.0.2 | `tsc -b` |
| oxlint | 1.94 | web lint (create-vite şablonunun seçimi) |
| @types/react, @types/react-dom, @types/node | şablondaki | |

**Bilerek kullanılmayanlar:** OR-Tools, LangChain, ORM (SQLAlchemy), CSS framework (Tailwind/MUI), state kütüphanesi (Redux/Zustand: React state + fetch yeter), blockchain.

## Env değişkenleri (sadece isimler)
| İsim | Nerede | Not |
|---|---|---|
| `ANTHROPIC_API_KEY` | sunucu `.env` | **asla** web'e girmez. Alternatif: `ant auth login` (anahtarsız) |
| `COPILOT_MODEL` | sunucu | varsayılan `claude-haiku-5-5` (maliyet kararı, 2026-12-09; Opus 5.5 S1–S3 ~37 $, Haiku ~1 $, kaba tahmin). Haiku 5.5'te sunucu taraflı ret yedeği yok, kod kendiliğinden kapatır. |
| `COPILOT_DATA_DIR` | sunucu | varsayılan `data/1_dataset_for_teams` |
| `COPILOT_EFFORT` | sunucu | çıkarım için `low` (S1'de ölçmeden yükseltme) |
| `COPILOT_SESSION_SECRET` | sunucu, isteğe bağlı | oturum imzası (HMAC-SHA256); boşsa her açılışta rastgele (yeniden başlatınca web kayıtlı rolle sessizce yeniden oturum açar). `docs/security.md` S0.1 |
| `COPILOT_ADMIN_PIN` | sunucu, isteğe bağlı | kriz yönetimi (seviye 3) PIN'i; boş = PIN yok (demo, "giriş yok" kararı) |
| `COPILOT_MODEL_HOSTS` | sunucu, isteğe bağlı | modelin çağrılabileceği https sunucuları (virgüllü); varsayılan `api.anthropic.com,generativelanguage.googleapis.com`; on-prem'de kendi model sunucusu. Liste dışı çağrı reddedilir ve güvenlik uyarısı (S1.3) |
| `COPILOT_SECURITY_LOG` | sunucu, isteğe bağlı | güvenlik olay günlüğü; varsayılan `runs/security.jsonl` (S1.6) |
| `COPILOT_BACKUP_KEY` | yedeği alan makine | AES-256 anahtarı (base64); `python -m core.backup keygen` üretir (S1.7) |
| `COPILOT_ANCHOR_KEY`, `COPILOT_ANCHOR_PUB`, `COPILOT_ANCHOR_DIR`, `COPILOT_ANCHOR_EVERY` | sunucu, isteğe bağlı | zincir başını imzalayan Ed25519 anahtarı (gizli), doğrulama için açık anahtar, çapa deposu (varsayılan `anchors/`, gitignore), aralık (300 sn). `python -m core.anchor keygen` (güvenlik S2.2) |
| `COPILOT_LEDGER_KEY` | sunucu, isteğe bağlı | ledger ve passkey deposu SQLCipher ile şifreli (base64 32 bayt; `python -m core.ledger keygen`). Boş = düz SQLite (S2.3) |
| `COPILOT_SIGNED_APPROVALS`, `COPILOT_RP_ID`, `COPILOT_RP_ORIGINS`, `COPILOT_PASSKEY_DB` | sunucu, isteğe bağlı | passkey imzası politikası `off`/`external`/`all` (varsayılan `off`), passkey'in bağlı olduğu site adı (`localhost`), izinli origin'ler, kimlik bilgisi deposu (`runs/passkeys.sqlite`) (S2.1) |
| `COPILOT_REQUIRE_PQ_TLS` | sunucu, isteğe bağlı | `1`: OpenSSL < 3.5 ise (hibrit X25519MLKEM768 yok) model çağrısı reddedilir; boş = `config/crypto.json` `outbound_tls.require_pq` (Faz 3) |
| `COPILOT_AUTH` | sunucu, isteğe bağlı | `demo` (varsayılan, rol seçimi) ya da `oidc` (kurumsal giriş, S1.1) |
| `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`, `OIDC_REDIRECT_URI`, `OIDC_ROLE_MAP`, `OIDC_REQUIRE_MFA` | sunucu, sadece `oidc` | Entra ID uygulama kaydı; grup → rol eşlemesi `config/oidc_roles.json` (gitignore; örnek `config/oidc_roles.example.json`); MFA varsayılan zorunlu |
| `COPILOT_HTTPS_PORT` | docker compose | varsayılan `8443`; `COPILOT_PORT` (8080) buraya yönlendirir. Sertifika `certs/tls.crt` + `tls.key` (gitignore), yoksa nginx kendinden imzalı üretir |
Web tarafında env yok; API adresi Vite proxy ile.

## Komutlar
| Komut | Ne yapar |
|---|---|
| `pip install -e ".[dev]"` | Python bağımlılıkları |
| `pytest -q` | testler |
| `ruff check .` | lint |
| `python -m ingest.load S1` | okuyucuları çalıştır, kanal sayıları |
| `python -m core.extract S1` | çıkarım (önbellekli) |
| `python -m core.pipeline S1` | yükle + çıkar + ledger + `runs/S1/findings.json` |
| `python -m sim.evaluate S1 runs/S1/findings.json` | kendi anahtarımıza göre puan |
| `uvicorn api.main:app --reload --port 8000` | API |
| `cd web && npm install && npm run dev` | arayüz `http://localhost:5173` |
| `cd web && npm run lint && npm run build` | web lint + build |
| `python -m core.ledger verify runs/S1/ledger.sqlite` | hash zincirini doğrula (güvenlik S0.4) |
| `python -m core.backup keygen` / `create` / `restore <dosya> --to <boş klasör>` | şifreli yedek ve doğrulanmış geri yükleme (S1.7) |
| `python -m core.anchor keygen` / `stamp` / `verify` | imzalı zincir çapası (S2.2); Faz 3'ten beri hibrit Ed25519 + ML-DSA-65, anahtar satırı `Ed25519:<b64>,ML-DSA-65:<b64>` |
| `python -m core.pqc report` / `cbom` | kripto envanteri ve post-kuantum hazırlık raporu; CycloneDX 1.6 CBOM (Faz 3) |
| `python -m core.ledger keygen` / `encrypt <dosya>` | ledger şifreleme (S2.3) |
| `python -m core.passkeys verify <ledger>` | imzalı onayları sunucusuz kanıtla (S2.1) |
| `python -m core.retention plan|purge <S> --days N --by <rol> --reason <neden> --yes` | saklama süresi dolan ham mesajları karart (S2.5; süre DPO'dan) |
| `uv pip compile pyproject.toml --universal --generate-hashes --python-version 3.12 -o requirements.lock` (+ `--extra dev -o requirements-dev.lock`) | bağımlılık değişince kilit dosyalarını yenile (S1.5); `uv` sadece geliştirici aracı |

## Kurulum sırası
01: `api/`, `web/` (`npm create vite@latest web -- --template react-ts`, sonra `react-router`, `maplibre-gl`, `vite-plugin-pwa`, `@fontsource/ibm-plex-sans`, `@fontsource/ibm-plex-mono`), `ruff`, `beautifulsoup4`, CI. 04: Claude. 10: MapLibre. 15: PWA.

## Veri seti ve değerlendirme
- Yer: `data/1_dataset_for_teams/` (gitignored, sadece katılımcılar). Senaryolar: S1 kış fırtınası 2027-01-19 13:45–21:00 (**altın**: geliştirme ve kendi anahtarımız), S2 380 kV trafo yangını 2027-02-11 07:35–13:00 ve S3 siber + sabotaj 2027-02-25 08:50–16:30 (**kör**: bir kez çalıştırılır, olduğu gibi raporlanır).
- Kanallar: `eecomm/` PDF, `logging/Crisis_Logging_*.xlsx`, `teams/*.json`, `whatsapp/*.txt`, `jabber/`, `email/*.eml`, `calls/*.txt`, `transcripts/*.txt`, `press/` (docx, html), `social/` (csv), `forms/` (NCCN docx), `notes/`, `roster_crisis_contacts.csv`. Şebeke: `grid/stations.csv`, `grid/circuits.csv`, `grid/Belgium_synthetic_named.geo.json`.
- Veri seti başka bir klasördeyse kopyalamak yerine bağla: Windows'ta `New-Item -ItemType Junction -Path data\1_dataset_for_teams -Target <zip'in açıldığı klasör>` ya da `.env`'de `COPILOT_DATA_DIR=<yol>`.
- `python -m ingest.load S1`: S1 501, S2 485, S3 453 mesaj (metin kanalları + Excel kayıt defteri + EECOMM); üçünde de gönderenlerin hepsi çözülüyor (Excel ve EECOMM'da gönderen hücre ya da rol: "CCP secretary", "CM").
- Excel mesajlarının `source_file`'ı sekmeyi de taşır: `logging/Crisis_Logging_SYN-2027-S1.xlsx#SOC Security` (cevap anahtarındaki "SOC" gibi ipuçları eşleşsin diye).
- Mesaj id ve `source_file` veri setindeki göreli yolu korur (`teams/General.json`, `calls/1741_call_CCNO_to_Fire_rescue.txt`) ki bulgular anahtarla eşleşsin.
- Değerlendirme: `sim/answer_keys/S1.json` (43 madde, 7 kategori; resmi anahtar jüride). Her birleştirmeden sonra `python -m sim.evaluate S1 runs/S1/findings.json`; recall düşmemeli. Araçsız S1 karar-dakika tabanı: 689.
- S1 kanıtları (demo): E40 hattı 16:57 topraklandı, itfaiye 17:41'de öğrendi (44 dk); 38.000 ↔ 83.000 müşteri (16:52 telefonda yanlış duyuldu, 17:20 haber sitesi); açık deniz kaybı 2,8 → 1,9 GW (15:05 düzeltme, dışarıda 20:14'e kadar eski); NCCN 18:05 "tranche 7 activated" (yanlış, 18:32 düzeltme); ORES 19:22'de Arlon–Bastogne'u hâlâ kapalı sanıyor (18:48'den beri açık, 19:41'de bilgilendirildi); FOD Economie 30 dk güncelleme ritmi istiyor.

## Kütüphane kalıpları

### Claude çıkarımı (`core/extract.py`)
**Uygulanan hali (04):** `client.beta.messages.parse(betas=["server-side-fallback-2026-07-01"], fallbacks="default", output_format=ExtractionOut, output_config={"effort": ...}, system=[... cache_control ...])`; SDK `output_format`'ı `output_config.format`'a birleştirir (anthropic 2.19 kaynağından doğrulandı). Ret yedeği varsayılan açık (`--no-fallback` ile kapanır; Batches API bu parametreyi kabul etmez). Hata yakalama: `anthropic.APIError`, `OSError`, `ValidationError` → mesaj atlanır, `runs/<S>/extract_errors.jsonl`. Paralel `--workers 8` (SDK 429'da kendisi yeniden dener). `python -m core.extract S1 --dry-run` önbelleğe alınmamış mesaj sayısı + kaba maliyet. Aşağıdaki kalıp ilk plandı; `ExtractionResult` yerine sade `ExtractionOut` kullanıldı (tuple / id / saat yok).
Yapılandırılmış çıktı Pydantic modeline bağlı (`messages.parse`). Sabit önek (talimat + şema + varlık listesi) `system` bloğunda önbelleklenir; mesaj sonda (değişken kısım). Düşünme Opus 5.5'te kapatılamaz; derinlik `effort` ile.
```python
import anthropic, os
from pydantic import BaseModel
from core.schema import Claim, Decision, Question

class ExtractionResult(BaseModel):
    claims: list[Claim]
    decisions: list[Decision]
    questions: list[Question]

client = anthropic.Anthropic()          # ANTHROPIC_API_KEY ya da `ant auth login`
SYSTEM = [{"type": "text", "text": PROMPT + ASSET_LIST,      # sabit; içinde saat/uuid yok
           "cache_control": {"type": "ephemeral"}}]

def extract(msg) -> ExtractionResult | None:
    r = client.messages.parse(
        model=os.getenv("COPILOT_MODEL", "claude-opus-5-5"),
        max_tokens=16000,
        system=SYSTEM,
        output_config={"effort": os.getenv("COPILOT_EFFORT", "low")},
        messages=[{"role": "user", "content": msg.model_dump_json()}],
        output_format=ExtractionResult,
    )
    if r.stop_reason == "refusal":       # stop_details.category'yi logla, mesajı atla
        return None
    return r.parsed_output              # sonra: evidence_span ⊂ msg.text kontrolü
```
Tuzaklar: `budget_tokens` ve `thinking={"type":"disabled"}` Opus 5.5'te 400 verir. `tool_choice` any/tool 400 verir (yapılandırılmış çıktı kullan). Assistant prefill yok. Önbellek isabeti `r.usage.cache_read_input_tokens` ile kontrol edilir; sistem metnine zaman/uuid koyma. Hata yakalama sırası: `RateLimitError` → `APIStatusError` → `APIConnectionError` (SDK zaten 2 kez yeniden dener).

### FastAPI WebSocket replay (`api/main.py`)
```python
@app.websocket("/ws/replay")
async def replay(ws: WebSocket, scenario: str, speed: int = 60, start: datetime | None = None):
    await ws.accept()
    t = start or scenario_start(scenario)
    while t <= scenario_end(scenario):
        await ws.send_text(snapshot(scenario, t).model_dump_json())
        await asyncio.sleep(1); t += timedelta(seconds=speed)
```
(`from` Python'da ayrılmış kelime: sorgu parametresi `Query(alias="from")` ile.)

### MapLibre (`web/src/components/GridMap.tsx`)
Arka plan harita karosu **yok** (internetsiz çalışsın): stil sadece `background` katmanı + `/api/geo` kaynağı; istasyonlar `circle`, devreler `line`; renk `match ["get","status"]` ile token renkleri. `import "maplibre-gl/dist/maplibre-gl.css"`.

### PWA (`web/vite.config.ts`)
`VitePWA({ registerType: "autoUpdate", manifest: { name: "COP-ilot", short_name: "COP-ilot", theme_color: "#0E1116", background_color: "#0E1116", display: "standalone", icons: [192, 512 png] } })`. Son `Snapshot` `localStorage["copilot.lastSnapshot"]`'ta; ağ yoksa ondan gösterilir.
Uygulandı (15): `workbox.navigateFallback: "/index.html"`, `navigateFallbackDenylist: [/^\/api/, /^\/ws/]`, `maximumFileSizeToCacheInBytes` 3 MB (MapLibre paketi ~1,4 MB); `main.tsx` → `registerSW({ immediate: true })` (`virtual:pwa-register`, tsconfig `types`: `vite-plugin-pwa/client`). Simgeler `web/public/pwa-192.png`, `pwa-512.png` (token renkleri; Python ile üretildi). Service worker geliştirmede kapalı: denemek için `npm run build` + `.claude/launch.json` → `web-preview` (port 4173).

## CI (`.github/workflows/ci.yml`, özellik 01'de eklenir; güvenlik Faz 1'de genişledi)
Güncel hali dosyanın kendisi. Faz 1 (S1.5) farkları: Action'lar commit özetine sabit; Python `pip install --require-hashes -r requirements-dev.lock` + `pip install --no-deps -e .`; üçüncü iş `supply-chain`: gitleaks (sır taraması), `pip-audit` (kilitli sürümler), `npm audit --audit-level=high`, CycloneDX SBOM (yapıt olarak saklanır). Dependabot: `.github/dependabot.yml` (pip, npm, actions, docker; haftalık). Docker imajları özetle sabit (`Dockerfile`, `web/Dockerfile`). İlk hali:
```yaml
name: ci
on:
  pull_request:
  push:
    branches: [main]
jobs:
  python:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -e ".[dev]"
      - run: ruff check .
      - run: pytest -q -m "not dataset"
  web:
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: web
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: "24"
          cache: npm
          cache-dependency-path: web/package-lock.json
      - run: npm ci
      - run: npm run lint
      - run: npm run build
```
CI'da API anahtarı ve Elia verisi yok: model çağıran ve veri seti isteyen testler `dataset` işaretli ve atlanır. `pyproject.toml` → `[tool.pytest.ini_options] markers = ["dataset: needs Elia data in data/"]`.

## Yayın
Demo: ekip bilgisayarında `uvicorn` + `npm run build && npm run preview -- --host` (jüri aynı Wi-Fi'de QR ile açar). Elia için: `docker compose up` (özellik 21), model katmanı değiştirilebilir, önbellekten internetsiz replay.

## Bilinen tuzaklar
- `anthropic` 2.x `httpx` değil `httpx2` kullanıyor; `fastapi.testclient` `httpx` ister: 09'da dev bağımlılığına eklendi (`pip install -e ".[dev]"`).
- Mesaj id'lerinde `#` var (`S1/teams/General#34`): `/api/messages/...` çağrısında `%23` olarak kodlanmalı (`encodeURIComponent` parça parça).
- Replay testleri `interval=0` ile beklemeden çalışır; gerçek replay 1 sn tik.
- MapLibre 6 + Vite 8: worker yolu elle verilmezse "Worker failed to load" ve harita boş kalır. `import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'` + `setWorkerUrl(workerUrl)` (`GridMap.tsx`). Varsayılan export yok: `import * as maplibregl from 'maplibre-gl'`.
- MapLibre konteyner boyutu grid'le değişince kendini boyutlandırmaz (sadece pencere): `ResizeObserver` → `map.resize()` + yeniden `fitBounds` (`GridMap.tsx`).
- Yeni Chromium'da `scrollIntoView` Promise döndürebilir: `useEffect(() => el.scrollIntoView())` kısa yazımı React'te "destroy is not a function" ile sayfayı düşürür; efekt gövdesini süslü parantezle yaz.
- API kodunu değiştirince `uvicorn` (`--reload` olmadan) yeniden başlatılmalı; Vite modül önbelleği bozulursa (beyaz sayfa) dev sunucusunu yeniden başlat.
- `vite.config.ts` değişince çalışan dev sunucusu kendini yeniden başlatamayabilir ("failed to load config", `virtual:pwa-register` çözülemez, beyaz sayfa): dev sunucusunu durdurup başlat.
- Service worker güvenli bağlam ister: telefondan LAN IP'siyle (http) açılan uygulama kurulamaz; telefonda deneme için https (yayın ya da tünel).
- React StrictMode haritayı geliştirmede iki kez kurar: hazır olmayan haritaya bekleyen işler cleanup'ta temizlenmeli (`GridMap.tsx` → `pending`).
- Build ~1,4 MB tek parça (MapLibre); uyarı zararsız, 15'te route bazlı `import()` ile bölünebilir.
- Windows'ta `zoneinfo.ZoneInfo("Europe/Brussels")` `ZoneInfoNotFoundError` verir (IANA veritabanı yok, `tzdata` paketi bağımlılık değil). Her yerde `ingest.common.BRUSSELS` kullan.
- `ingest/email.py` stdlib `email` ile aynı adı taşır: paket içinden `from email import ...` mutlak import'tur ve stdlib'i alır; dosyayı doğrudan `python ingest/email.py` diye çalıştırma.
- react-router 8 Node ≥ 22.22 istiyor; daha eski Node'da `npm install` 7.x'e düşebilir (EBADENGINE). Node 24 kullan.
- Windows konsolu cp1254: Python'da `print` ile ok/özel karakter basınca `UnicodeEncodeError` → `python -X utf8` ya da `PYTHONUTF8=1`.
- Git satır sonu: `.gitattributes` `eol=lf`; uyarılar zararsız.
- Excel'de gizli satırlar ve sekme renkleri anlam taşır; `openpyxl` `row_dimensions[i].hidden` ile okunur.
- EECOMM her anlık görüntüde bölümün tamamını yeniden yazar; fark alınmazsa aynı bilgi tekrar tekrar "yeni" görünür.
