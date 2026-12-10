# databaseSchema: kayıt (ledger) ve yeni modeller

Senaryo başına bir SQLite dosyası: `runs/<S>/ledger.sqlite` (gitignored). **Sadece ekleme:** satırlar güncellenmez, silinmez; düzeltme yeni satırdır (`Claim.is_correction`). Nesneler JSON olarak saklanır; sorgu için gereken alanlar ayrı sütun. Tek doğru şema `core/schema.py`; buradaki tablolar onun kaydıdır.

## Model özeti
```
messages ─┬─< claims        (message_id)
          ├─< decisions     (message_id)
          └─< questions     (message_id … ilk soran)
approvals   insan eylemleri (taslak onayı, adım teyidi, adım ekleme/onaylama)
heartbeats  kanal / cihaz sinyalleri
chain       hash zinciri: yukarıdaki her satır için bir kayıt (docs/security.md S0.4)
signatures  passkey imzası, onay başına en fazla bir (S2.1)
tombstones  saklama kuralıyla karartılan satırın kaydı (S2.5)
```

## Şema kuralları
- Zamanlar ISO 8601 metin, `+01:00` dahil; sıralama metin üzerinden doğru çalışır çünkü hepsi aynı ofsette (Ocak–Şubat, CET).
- `json` sütunu Pydantic `model_dump_json()`; okuma `Model.model_validate_json()`.
- Her tabloda UPDATE ve DELETE tetikleyiciyle reddedilir.
- **Hash zinciri (2026-12-10, güvenlik S0.4):** `Ledger` her yazdığı satır için `chain`'e bir kayıt ekler: `row_hash = SHA-256(json([tablo, *satır]))`, `link = SHA-256(önceki link + row_hash)`. Satır anahtarı birincil anahtar (rowid değil; VACUUM değiştirebilir). Zincirden önce yapılmış bir ledger açılınca var olan satırlar bir kez mühürlenir. `python -m core.ledger verify <dosya>` değişen, silinen ya da zincir dışı eklenen satırı bulur (çıkış kodu 1). Sınır: dosyayı yeniden yazabilen yepyeni bir zincir de kurabilir; zincir başını dışarıda saklamak Faz 2 (S2.2).
- **İmzalı çapa (S2.2):** zincir başı Ed25519 ile imzalanıp ayrı depoya yazılır (`core/anchor.py`); `Ledger.link_at(n)` "ilk n satırdan sonraki halka". Baştan kurulmuş sahte zincir çapayla uyuşmaz.
- **Şifreli dosya (S2.3):** `COPILOT_LEDGER_KEY` varsa ledger SQLCipher (AES-256) dosyasıdır (`core/dbcrypt.py`); anahtarsız açılmaz, düz ledger anahtarla açılmaz (`python -m core.ledger encrypt` çevirir).
- **İmzalı onay (S2.1):** `signatures` satırı onayın tam içeriğini (`action_json`), tek kullanımlık `nonce`'u, açık anahtarı ve doğrulayıcının imzaladığı veriyi tutar; `python -m core.passkeys verify` sadece bu satırlarla kanıtlar.
- **Saklama (S2.5):** ham mesaj silinmez, karartılır: önce zincirlenen `tombstones` satırı (asıl ve karartılmış satırın özeti, neden, rol, zaman), sonra `messages.json` güncellenir. `messages_no_update` tetikleyicisi sadece mezar taşı olan satıra izin verir; `verify()` karartılmış satırın tam olarak duyurulan özetle aynı olduğunu denetler. Eski ledger açılınca tetikleyici yükseltilir.

## Migration (tam SQL, `core/ledger.py` bunu çalıştırır)
```sql
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS messages (
  id          TEXT PRIMARY KEY,
  scenario    TEXT NOT NULL,
  channel     TEXT NOT NULL,
  sent_at     TEXT NOT NULL,
  sender_cell TEXT,
  source_class TEXT,
  outbound    INTEGER NOT NULL DEFAULT 0 CHECK (outbound IN (0, 1)),
  json        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_messages_sent ON messages (scenario, sent_at);

CREATE TABLE IF NOT EXISTS claims (
  id          TEXT PRIMARY KEY,
  message_id  TEXT NOT NULL REFERENCES messages (id),
  asset_id    TEXT,
  attribute   TEXT NOT NULL,
  recorded_at TEXT NOT NULL,
  json        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_claims_asset ON claims (asset_id, attribute, recorded_at);

CREATE TABLE IF NOT EXISTS decisions (
  id          TEXT PRIMARY KEY,
  message_id  TEXT NOT NULL REFERENCES messages (id),
  owner_cell  TEXT NOT NULL,
  json        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS questions (
  id          TEXT PRIMARY KEY,
  message_id  TEXT NOT NULL REFERENCES messages (id),
  json        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS approvals (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  scenario    TEXT NOT NULL,
  kind        TEXT NOT NULL CHECK (kind IN ('approve_draft','edit_draft','reject_draft','confirm_step','add_step','approve_step','set_eta','open_incident')),
  target_id   TEXT NOT NULL,
  actor_name  TEXT NOT NULL,
  actor_cell  TEXT NOT NULL,
  actor_level INTEGER NOT NULL CHECK (actor_level BETWEEN 1 AND 3),
  at          TEXT NOT NULL,
  payload     TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS ix_approvals_target ON approvals (scenario, target_id, at);

CREATE TABLE IF NOT EXISTS heartbeats (
  source      TEXT NOT NULL,
  scenario    TEXT NOT NULL,
  at          TEXT NOT NULL,
  PRIMARY KEY (scenario, source, at)
);

CREATE TABLE IF NOT EXISTS signatures (
  approval_id        INTEGER PRIMARY KEY REFERENCES approvals (id),
  credential_id      TEXT NOT NULL,
  public_key         TEXT NOT NULL,
  alg                INTEGER NOT NULL,
  action_json        TEXT NOT NULL,
  nonce              TEXT NOT NULL,
  client_data        TEXT NOT NULL,
  authenticator_data TEXT NOT NULL,
  signature          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tombstones (
  tbl           TEXT NOT NULL,
  row_id        TEXT NOT NULL,
  original_hash TEXT NOT NULL,
  redacted_hash TEXT NOT NULL,
  reason        TEXT NOT NULL,
  by_role       TEXT NOT NULL,
  at            TEXT NOT NULL,
  PRIMARY KEY (tbl, row_id)
);

CREATE TABLE IF NOT EXISTS chain (
  seq         INTEGER PRIMARY KEY AUTOINCREMENT,
  tbl         TEXT NOT NULL,
  row_key     TEXT NOT NULL,
  row_hash    TEXT NOT NULL,
  link        TEXT NOT NULL,
  UNIQUE (tbl, row_key)
);

CREATE TRIGGER IF NOT EXISTS messages_no_update  BEFORE UPDATE ON messages  WHEN NOT EXISTS (SELECT 1 FROM tombstones WHERE tbl = 'messages' AND row_id = OLD.id) BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS signatures_no_update BEFORE UPDATE ON signatures BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS signatures_no_delete BEFORE DELETE ON signatures BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS tombstones_no_update BEFORE UPDATE ON tombstones BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS tombstones_no_delete BEFORE DELETE ON tombstones BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS messages_no_delete  BEFORE DELETE ON messages  BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS claims_no_update    BEFORE UPDATE ON claims    BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS claims_no_delete    BEFORE DELETE ON claims    BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS decisions_no_update BEFORE UPDATE ON decisions BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS decisions_no_delete BEFORE DELETE ON decisions BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS questions_no_update BEFORE UPDATE ON questions BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS questions_no_delete BEFORE DELETE ON questions BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS approvals_no_update BEFORE UPDATE ON approvals BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS approvals_no_delete BEFORE DELETE ON approvals BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS heartbeats_no_update BEFORE UPDATE ON heartbeats BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS heartbeats_no_delete BEFORE DELETE ON heartbeats BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS chain_no_update     BEFORE UPDATE ON chain     BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS chain_no_delete     BEFORE DELETE ON chain     BEGIN SELECT RAISE(ABORT, 'append-only'); END;
```
Tekrarlı kayıt: `INSERT OR IGNORE` (aynı id ikinci kez yazılmaz; pipeline yeniden çalışınca güvenli). Yeniden kurmak için `runs/<S>/ledger.sqlite` dosyası silinir ve pipeline baştan çalışır (silme dosya seviyesinde, tabloda değil).

## `core/schema.py`'ye eklenecek modeller (özellik 07 ve 09; ekibe haber verilerek)
```python
class DraftStatus(str, Enum):
    proposed = "proposed"; approved = "approved"; edited = "edited"; rejected = "rejected"

class Draft(BaseModel):
    id: str
    to: str                      # alıcı taraf ya da hücre
    lang: str                    # nl | fr | en (alıcının dili)
    text: str
    based_on_claim_ids: list[str]
    status: DraftStatus = DraftStatus.proposed
    approved_by: str | None = None
    approved_at: datetime | None = None

class Severity(str, Enum):
    red = "red"; amber = "amber"

class Alert(BaseModel):
    id: str
    kind: str                    # productContext.md → Alert.kind listesi
    severity: Severity
    title: str
    what_changed: str
    decision_at_risk: str | None = None
    who_should_act: str | None = None
    draft: Draft | None = None
    evidence_message_ids: list[str]
    created_at: datetime

class Snapshot(BaseModel):
    scenario: str
    at: datetime
    assets: list[AssetState]
    alerts: list[Alert]          # sıralı: red önce, sonra en eski
    incidents: list[Incident]
    beliefs: list[Belief]
    obligations: list[Obligation]
    mismatches: list[ExternalMismatch]
    channels: dict[str, ChannelHealth]
    questions: list[Question]
    decisions: list[Decision] = []    # özellik 17: risk altında ya da kapanmış kararlar
    # beliefs: list[Belief]           # özellik 18: Belief'e current: bool, needs_to_know: bool eklendi
```
```python
class CatchUpLine(BaseModel):          # özellik 13: her satır kaynaklı
    text: str
    message_ids: list[str]             # en az 1
    at: datetime | None = None
    owner: str | None = None
    flag: str | None = None            # "red" | "amber" | "corrected" | "contradicts the picture" | "update needed"

class CatchUp(BaseModel):
    scenario: str
    as_of: datetime
    situation: list[CatchUpLine]       # ≤ 5
    turning_points: list[CatchUpLine]
    decisions_at_risk: list[CatchUpLine]
    still_open: list[CatchUpLine]
    said_outside: list[CatchUpLine]
```
TypeScript karşılığı `web/src/api/types.ts`'te elle yazılır; ikisi birlikte değişir.

## Bilinen sınırlar
- Tek süreç, tek yazar (pipeline); API okurken WAL modu yeterli.
- Ofset sabit `+01:00` varsayımı yaz saatine geçen bir senaryoda bozulur (bu veri setinde yok).

Doğrulandı (2026-12-09): migration Python `sqlite3` ile boş veritabanında çalıştırıldı; INSERT çalışıyor, UPDATE/DELETE "append-only" hatası veriyor, `INSERT OR IGNORE` tekrarı yutuyor, `approvals.kind` CHECK geçersiz değeri reddediyor.
