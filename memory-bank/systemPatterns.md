# systemPatterns: mimari ve kurallar

## Mimari
```
data/<senaryo>/ (Elia dışa aktarımları, gitignored)
   │  ingest/*  (kanal başına okuyucu, sadece ayrıştırma, model yok)
   ▼
Message[] ──► core/extract (Claude, şemaya bağlı, cache/)
                 │  Claim[] · Decision[] · Question[]
                 ▼
            core/ledger (SQLite, sadece ekleme: runs/<S>/ledger.sqlite)
                 │
   at = t ──►  core/state · score · freshness · conflict · checkpoints · channel_health   (kurallar, deterministik)
                 │
                 ▼
            align/* (kim bilmeli, taslaklar, yükümlülükler, dış bekçi, inançlar, risk, en az mesaj, karne, catchup)
                 │  Snapshot(t)
                 ▼
            api/ (FastAPI REST + WebSocket replay) ──► web/ (React PWA: Duvar, Hücre, Telefon, Yeni geldim, Karne)
                 ▲
            POST /api/actions (insan onayı) ──► ledger.approvals
```

## Klasör yapısı
```
api/            FastAPI: main.py (app), routes_*.py, replay.py (WebSocket)
core/           schema.py (sözleşme), extract.py, ledger.py, state.py, score.py, conflict.py,
                freshness.py, sources.py, checkpoints.py, channel_health.py, pipeline.py
ingest/         kanal başına bir dosya + roster.py + load.py
align/          who_needs.py, drafts.py, obligations.py, incidents.py, outbound_check.py,
                beliefs.py, decisions.py, minimal.py, metrics.py, catchup.py
sim/            answer_keys/, evaluate.py, heartbeats.py
config/         regions.json, sources.json, freshness.json, checkpoints.json (düzenlenebilir kurallar)
prompts/        extract_claims.md, draft_message.md, catchup.md (model talimatları dosyada)
web/            Vite + React + TS (src/routes, src/components, src/api, src/styles)
tests/          pytest; fixtures/ (bizim yazdığımız mini veri)
docs/           ekip içi belgeler (PDF'ler, regulations.md, on-prem.md, how-we-built.md)
memory-bank/    proje hafızası
data/ cache/ runs/   gitignored (veri seti metni içerir)
```

## Katman sınırları
| Katman | Çağırabilir | Çağıramaz |
|---|---|---|
| `ingest/` | `core/schema`, `core/sources`, `config/` | model, `align/`, `api/` |
| `core/extract` | Anthropic SDK, `prompts/`, `cache/` | `align/`, `api/` |
| `core/` (kurallar) | `core/schema`, `config/` | model, `align/`, `api/` |
| `align/` | `core/*`; model sadece `drafts.py` ve `catchup.py`'de (metin yazımı) | `api/`, karar/durum için model |
| `api/` | `core/pipeline`, `align/*` | doğrudan model |
| `web/` | sadece `/api` ve `/ws` | başka her şey |
Sahiplik: herkes kendi klasöründe çalışır; `core/schema.py` sadece ekip anlaşmasıyla değişir.

## Akışlar
1. **Hazırlık (çevrimdışı):** `python -m core.pipeline S1` → load → extract (önbellek) → ledger yaz → `runs/S1/findings.json`. API başlarken ledger'ı belleğe yükler.
2. **Snapshot(t):** ledger'dan `recorded_at ≤ t` olan iddialar → state → score → freshness → conflicts → beliefs → decisions → incidents → obligations → alerts. Sonuç `(scenario, t-dakikaya-yuvarlı)` anahtarıyla bellekte önbelleklenir.
3. **Onay:** `POST /api/actions` → yetki kontrolü → `approvals` tablosuna satır → ilgili `Draft.status` ve `StepState` sonraki snapshot'ta değişir. Sistem dışarı mesaj **göndermez**.
4. **Canlı mesaj:** `POST /api/messages/live` → extract (aynı yol) → ledger → sonraki snapshot.

## Kurallar (tek kaynak)
Bu bölüm eski `CLAUDE.md` 1–18 numaralı kuralların tam halidir.
1. **`core/schema.py` sözleşmedir.** Her yerde onun modelleri. Alan eklemeden önce ekibe haber ver.
2. **Model okur, kurallar karar verir.** Claude sadece mesajı `Claim`/`Decision`/`Question` nesnelerine çevirir (şemaya bağlı yapılandırılmış çıktı). Varlık durumu, puan, çelişki, güncellik, karar riski ve karar-dakika `core/` ve `align/` içindeki deterministik kodla hesaplanır.
3. **Her iddiada `message_id` + `evidence_span`.** `evidence_span` mesaj metninin birebir alt dizgisi; değilse iddia atılır. Kaynak yoksa iddia yok.
4. **Yanlış alarm kuralı:** `assertion=inferred` ve `certainty=low` iddia asla kırmızı uyarı üretmez; `Question` açar. Kırmızı uyarı açık beyan ya da harekete geçmiş bir ekip ister.
5. **Aynı bilgi başka dilde çelişki değildir.**
6. **Ya bitti ya ana dala girmez.** Bitti = kod `main`'de, test geçiyor, arayüzde görünüyor, S1'de doğru, README'de bir satır.
7. **Şeritler = klasörler** (yukarıdaki tablo).
8. **Prompt'lar `prompts/` altında dosya**, satır içi metin değil.
9. **Model çağrıları önbelleklenir** (`cache/`, anahtar: mesaj id + prompt hash); replay internetsiz ve bedava.
10. **Asla commit edilmez:** `data/`, `.env`, `cache/`, `runs/`, Challenge PDF'i ya da Elia metni.
10. `config/*.json` kuralları koda gömülmez; kod okur.
11. **Testler** hızlı pytest; fixture'ları biz yazarız; Elia verisi testlere kopyalanmaz.
12. **Güncellik bir kuraldır:** current / uncertain / expired (`core/freshness.py`, aralıklar `config/freshness.json`). Uncertain bilgide "kim teyit edebilir" gösterilir.
13. **Herkes Elia değil:** her mesajın `SourceClass`'ı var (`config/sources.json`): `authority` talepleri süreli `Obligation`; `partner` raporları teyit edilir; `world` olayları bağlı kararları yeniden kontrol ettirir; `public` (medya, sosyal) izlenir, tabloyu tek başına değiştirmez. Tablomuzla çelişen dış taraf → `ExternalMismatch` + düzeltme önerisi.
14. **Cevaplanmamış dış sorular birinci sınıf:** kim sordu, ne zamandan beri, cevabın sahibi kim.
15. **Yeni gelen her şeyi tek sayfadan anlamalı** (`CatchUp`): ~5 satır durum, dönüm noktaları ve düzeltmeler, risk altındaki kararlar, açık sorular ve yükümlülükler, dışarıya ne söylendi. Her satır kaynaklı.
16. **Yapay zeka karar verici değildir (AB kuralı).** Yapay zekanın oluşturduğu checkpoint adımı taslaktır (`approved=False`), insan onaylayana kadar sayılmaz. Her onay kişi ve saatle kaydedilir.
17. **Checkpoint'ler "ekip hangi aşamada?" sorusunu cevaplar.** Kütüphane `config/checkpoints.json`. Seviye 1 kendi olayına adım ekler; Seviye 2 kendi alanındaki adımı teyit eder; Seviye 3 liste oluşturur, sahadan eklenenleri onaylar, kütüphaneye kaydeder (`core/checkpoints.py`). Geçilen bir adımın `notify` tarafları `notify_within_min` (ya da taraf başına `notify_deadlines`, yasal süreler için) içinde bilgilendirilmediyse uyarı.

18. **Kanal sağlığı:** her okuyucu ve saha cihazı 5 dk'da bir sinyal yollar (`core/channel_health.py`): online ≤5, late 5–10, down >10 dk. Down kanaldan gelen bilgiler `uncertain` olur; ona bağlı ekipler güncellemeyi kaçırmış sayılır; başka kanal önerilir. Veri setinde sinyal yok: `sim/heartbeats.py` simüle eder (S3: Teams 11:20–14:05 kapalı).
19. **Outbound (dışarı giden):** gönderen Elia (`source_class=elia`) ve alıcılardan en az biri roster'a göre Elia dışı bir taraf ise `outbound=True` (`ingest/load.py`). Roster'da olmayan alıcılar (oda adı "Main crisis room", bilinmeyen isim) hesaba girmez. WhatsApp/Jabber'da alıcı = aynı grupta yazan diğer kişiler; brifing transkriptinde alıcı = oda.
20. **Saat:** her `sent_at` Europe/Brussels (`ingest/common.py` → `BRUSSELS`, AB yaz saati kuralı; Windows'ta IANA veritabanı ve `tzdata` paketi olmadığı için kendi tzinfo'muz).
21. **Replay dürüstlüğü (okuyucularda):** bir dosyanın kriz sonundaki hali (Excel ACTIES durumu, sekme rengi, Feedback sekmesi) geçmiş bir anın mesajına yazılmaz. ACTIES: eylem kendi saatinde, durumu ayrı mesaj olarak yazdığı saatte ("closed 17:41"), saatsizse defterin son saatinde. Feedback ve overview okunmaz (geriye dönük bilgi / zamansız özet).
22. **Varlık kimliği (`core/assets.py`):** devre `circuit_id` (`380.141`) ya da paralel grup `circuit_group` (`220.142/143`); trafo merkezi `site_id` (tüm gerilim seviyeleri tek pin; kV ayrımı kaybolur, bilerek); sistem `system:*` (`config/assets.json`: offshore, EMS, load-shedding, adequacy, office IT, PV). Grid'de olmayan devre numarası yakına tahmin edilmez; eşlenemeyen → `None` (unmapped). Model varlığı yazıldığı gibi verir, eşlemeyi kod yapar.
23. **Çıkarım şeması modelden ayrı (`core/extract.py`):** model `ExtractionOut` (id, saat, `depends_on` yok) döndürür; `convert()` id, saat, varlık, kanonik değer (`uit` → `out`) ve `Decision.depends_on=[]` (kurallar 17'de) ekler. `evidence_span` mesajda birebir yoksa öğe atılır. Ham model çıktısı önbellekte; eşleyici değişince API'ye gidilmez.
24. **Dışarı giden metin tabloyu değiştirmez (`core/context.py`):** Elia'nın e-posta, basın, sosyal ve form ile dışarı gönderdiği iddialar tabloya girmez, tabloyla karşılaştırılır (`outbound_check`). Operasyonel mesajlar (çağrı, WhatsApp) tabloya girer.
25. **Kim geçersiz kılabilir:** teyitli bir iddia eski değeri ancak bir Elia hücresinden ya da o özelliği teyit edebilen taraftan (`config/authority.json`, ör. müşteri sayısında DSO) geliyorsa geçersiz kılar. FOD'un "2,8 GW" demesi rapor sayılır: bilgiyi belirsiz yapar, FOD'un inancını gösterir, ama CCP'nin düzeltmesini ezmez.
26. **EECOMM bir özettir:** EECOMM iddiaları rapor sayılır (sekreter saatte bir yeniden yazar, geriden gelir); Teams, kayıt, çağrı ve brifingdeki daha taze bilgiyi ezmez.

### Puan (Yüksek / Orta / Düşük), `core/score.py`
Başlangıç 0; artılar: kaynak yetkili rolde (o özelliği teyit edebilen hücre, `CheckpointDef.confirmed_by_cells` ya da `config/sources.json`) +2; açık beyan +1; bağımsız ikinci kaynak +1 (her ek kaynak +1, en çok +2); eksiler: çelişen güncel iddia −2; `uncertain` −1; `public` kaynak −1; `inferred` −1. **≥3 High, 1–2 Medium, ≤0 Low.** `score_reasons` her artı/eksiyi bir cümleyle yazar (arayüzde tooltip).

### Yetki (`POST /api/actions`)
| kind | En düşük seviye | Ek şart |
|---|---|---|
| `approve_draft`, `edit_draft`, `reject_draft` (Elia içi alıcı) | 2 | |
| aynıları, dış alıcı (`source_class` authority/partner/public) | 3 | |
| `confirm_step` | 2 | `can_confirm(step, cell)` |
| `add_step` | 1 | |
| `approve_step` (AI taslağı ya da sahadan) | 3 | |
Yetkisiz istek → 403 `{"error":"forbidden","message":"Your role can't do this. Ask crisis management."}`.
**Aktör her zaman imzalı oturumdan** (`api/auth.py`, `docs/security.md` S0.1): istek gövdesindeki rol yok sayılır; oturumsuz yazma 401 `no_session`. Rol birleşimleri: seviye 3 = `Main crisis room`, seviye 2 = saha ekibi ve ana oda dışındaki Elia hücreleri (`config/parties.json` `elia_cells`), seviye 1 = saha ekipleri (`field_teams`). `COPILOT_ADMIN_PIN` tanımlıysa seviye 3 PIN ister (tanımsız = demo).
**Canlı mesajın kaynağı** (S0.2): seviye ≥ 2 girer; mesaj kendi hücresi adına ya da (seviye 3) başka bir Elia hücresinin telefonda söylediği olarak `source_class=elia` sayılır; başka biri bir hücre adı verirse mesaj doğrulanmamış olur (`sender_cell=None`, `source_class=None`), değer teyit edemez. Giren kişi `conversation`'da: `live, entered by <ad> (<hücre>)`. Doğrulanmamış canlı mesajdan çıkan iddialar `core/trust.py` ile **teyitsiz + düşük kesinlik** olur, düzeltme sayılmaz ve karar üretmez; bayat ekip kartı da kırmızı değil amber olur (güvenlik S1.4: model kandırılsa bile değer teyit edemez). Yazılan metindeki görünmez ve yön değiştiren karakterler saklanmadan önce temizlenir (`core/textsafe.py`).

**İmzalı onay (güvenlik S2.1):** `COPILOT_SIGNED_APPROVALS=external` iken dış tarafa giden taslağın onayı/düzenlemesi ve `approve_step`, `all` iken her eylem passkey imzası ister; imza eylemin tam içeriğine bağlıdır ve rol yetkisini asla yükseltmez (önce rol, sonra imza). Varsayılan `off` (demo).

### Okuma yetkisi (güvenlik S1.2, `api/scope.py`)
Oturumsuz sadece `GET /api/health` ve `GET /api/auth/*`. Senaryo listesi, checkpoint kütüphanesi, şebeke, geo, karne: her oturum. Snapshot ve replay: seviye 2–3 hepsini, seviye 1 (saha) sadece kendi bölgesini görür (bölge = `field_teams` → bölge hücresi; varlıklar `config/regions.json` `elia_cell`'den): kendi bölgesinin varlıkları, olayları, uyarıları, soruları, kararları, yükümlülükleri; dış uyumsuzluklar hiç. Kaynak mesaj: saha ekibi sadece gördüğü şeyin arkasındaki ya da kendi ekibinin/bölge hücresinin gönderdiği/aldığı mesajı açar (yoksa 403), telefon ve e-posta `[phone]`/`[email]` olarak maskelenir. `/api/align` ve `/api/catchup` seviye ≥ 2.

## Hata sözleşmesi
| Durum | API | Arayüz metni |
|---|---|---|
| Senaryo yok / pipeline çalışmamış | 404 `scenario_not_ready` | "Scenario {id} isn't prepared yet. Run: python -m core.pipeline {id}" |
| Mesaj id yok | 404 `not_found` | "Source message not found." |
| Yetki | 403 `forbidden` | yukarıdaki |
| Doğrulama | 422 (FastAPI) | "Something in this request is invalid." |
| Sunucuya ulaşılamıyor | — | "Can't reach the COP-ilot server. Showing last picture from {time}." |
| Model reddi / hatası (çıkarım) | akış durmaz | mesaj atlanır, `runs/<S>/extract_errors.jsonl` |
Hata gövdesi her zaman `{"error": "<kod>", "message": "<metin>"}`.

## Kod standartları
- Python: tip ipuçları zorunlu, Pydantic v2 modelleri, `ruff` (varsayılan kurallar + `I` import sırası), satır 110. Modül adları `snake_case`, sınıflar `PascalCase`.
- Zaman her yerde tz-aware `datetime`, Europe/Brussels; JSON'da ISO 8601 `+01:00`.
- TypeScript: `strict`; bileşenler `PascalCase.tsx`, tek bileşen tek dosya; API tipleri `web/src/api/types.ts`'te elle, `core/schema.py` ile birlikte değişir (ikisi birlikte güncellenir).
- Yorum: neden'i anlatır, ne'yi değil. Commit: `feat(NN): …`, `fix(NN): …`, `chore: …`.
- Test: her kural fonksiyonu için en az bir test; Elia verisi gerektiren testler `@pytest.mark.dataset` ile işaretlenir ve CI'da atlanır (`data/` yoksa skip).

## Değişmez kurallar
1. Sistem dışarı hiçbir mesaj göndermez; şebekede işlem yapmaz.
2. Kaynaksız iddia, uyarı ya da CatchUp satırı olmaz.
3. Durum, puan, çelişki, risk ve karar-dakikayı model değil kurallar hesaplar.
4. Yapay zekanın önerisi (taslak mesaj, checkpoint adımı) insan onayı olmadan geçerli değildir; onay kişi + saatle kayıtlı.
5. Ledger'a sadece ekleme yapılır.
6. Elia verisi ve türevleri (`data/`, `cache/`, `runs/`) depoya girmez; testlere kopyalanmaz.
7. S2/S3'e bakılarak kod ayarlanmaz.
8. Düşük kesinlikli çıkarım kırmızı uyarı üretmez.
9. `core/schema.py` ile `web/src/api/types.ts` birlikte değişir.
27. **Uyarılar (`align/alerts.py`):** çelişki (iki hücre, iki açık değer, ikisi de geçersizleşmemiş) · bayat ekip (bir hücrenin söylediği ya da duyduğu son değer teyitli tablodan farklı ve yenisini ne söylemiş ne duymuş; brifing tüm hücrelere duyurulmuş sayılır) · teyit edebilecek hücre henüz teyit etmediyse ona açık soru · müşteri/DSO'ya geri arama, ancak yetkili teyitten sonra · dış metin tabloyla çelişiyor · kim bilmeli (`config/notify.json`). Kırmızı: eylem şart; sadece çıkarıma dayanan inanç asla kırmızı değil (açıkça söylenmiş ya da duyulmuşsa kırmızı). Sıra: kırmızı önce, sonra en eski. **Bayat ekip sınırı (kullanıcı kararı):** bir Elia hücresi eski değeri sadece duymuşsa (kendisi söylememiş), ona dayanan bir kararı yoksa ve o bilgi için bildirim listesinde değilse (`config/notify.json` → checkpoint `notify`, bölge DSO'su; `align/who_needs.needed_cells`) kart açılmaz. Böylece kanal geneline yazılmış bir mesaj değişince tüm hücreler kırmızıya dönmez. Dış taraflar ve eski değeri kendisi söyleyen hücreler eskisi gibi kart alır.
28. **Basın, sosyal, form, not (`ingest/press.py`, `social.py`, `forms.py`, `notes.py`):** yayımlanan Elia bülteni, Elia hesabının gönderisi ve Elia'nın NCCN formu okuyucuda `outbound=True` (yükleyici bu işareti korur). Bülten taslağı (`conversation="draft"`) dışarı çıkmamıştır ama yine dış metindir: tabloyu değiştirmez, tabloyla karşılaştırılır (gitmeden yakalanır). Haber siteleri ve Elia dışı gönderiler `public`. Haberde sonradan eklenen "Update/Mise à jour HH:MM" paragrafı o saatte ayrı mesajdır (kural 21). Personel SMS yayını Elia içidir, hücresi yok. Notlarda gönderen, notu yazan/dışa aktaran kişidir.
29. **Dışarıda söylenen (`align/outbound_check.py`, özellik 12):** dış uyumsuzluk = Elia dışı bir taraf bir bilgiyi açıkça ve yüksek kesinlikle söylüyor, o anki teyitli tablo başka diyor ve söylenen değer tablonun hiç tuttuğu bir değer değil (yanlış; sadece eskimişse bayat ekip, kural 27). Söylentiler (teyitsiz/düşük kesinlik) uyumsuzluk değil. Aynı taraf başka değer söyleyince ya da Elia ona doğrusunu söyleyince kapanır. Kart "Said outside: {party}": yetkili/partner kırmızı, halk kaynağı amber; düzeltme taslağı tarafın dilinde; aynı taraf + bilgi için bayat ekip kartının yerine geçer. Sadece dış tarafların söylediği değer teyitli tabloya karşı iç çelişki sayılmaz. Halka açık kaynağın kendi sözü bayat ekip kartı açmaz (duyduğu eski değer açar). "Update needed": Elia'nın yayımladığı metin (basın, gönderi) o an doğruydu, tablo sonra değişti ve yeni bir metin çıkmadı (amber, sahip CCC).
30. **I just walked in (`align/catchup.py`, özellik 13):** Snapshot'tan kurallarla; her satırda en az bir kaynak mesaj (`CatchUpLine.message_ids` boş olamaz). Durum en çok 5 cümle (olayların son adımı ve bekleyen taraflar, hâlâ devre dışı olanlar, temel rakamlar, şimdi eylem isteyen uyarı sayısı); dönüm noktaları = düzeltmeler + geçilen checkpoint adımları; açık işler = cevapsız talepler, açık sorular, eylem isteyen uyarılar (kırmızı önce, sahipleriyle); dışarıda = dış uyumsuzluklar, tabloyla çelişen ya da güncellenmesi gereken metinlerimiz, son 3 giden mesaj. Model sadece cümleyi cilalar, bilgi eklemez.
31. **Karne (`align/metrics.py`, özellik 14):** ölçüler aracın kendi çıktısından, senaryo sonunda: izlenebilirlik (bulguların kaynağı var + iddiaların alıntısı mesajda birebir), çelişki tespiti (anahtara göre `conflict` recall), yanlış alarm (tetiklenen tuzak), ekipler güncel mi (sonda açık bayat ekip + geciken bildirim; halk kaynakları sayılmaz), harita tutarlılığı (birden çok pini olan varlık + rengi tablodan farklı pin), devir kalitesi (I just walked in satırlarında kaynak + açık işlerde sahip), anlama süresi (sayfa satır sayısı + değişikliğin bilinebilir olduğu andan gösterildiği ana medyan dakika), karar-dakika (araçsız: anahtar; araçlı: 17). Anahtar gerektirenler `sim.evaluate.evaluate()` ile aynı `runs/<S>/findings.json` üzerinden: karne ile değerlendirici hep aynı sayıyı verir. Anahtarı olmayan (kör) senaryoda bu ölçüler n/a; çalıştırılmamış senaryo `not_run`.
32. **Görünümler ve cihaz (`web/src/api/session.ts`, özellik 15):** rol, Duvar saati (`copilot.clock`, Hücre ve Telefon izler), son Snapshot ve senaryo listesi sadece `localStorage`'da; giriş yok, kişisel veri cihazdan çıkmaz. Sunucuya ulaşılamazsa son görüntü "Offline – showing {time}" ile gösterilir. Service worker sadece uygulama kabuğunu önbelleğe alır; `/api` ve `/ws` asla önbellekten gelmez.
33. **Risk altındaki kararlar (`align/decisions.py`, özellik 17):** karar = modelin okuduğu karar (dispatch, promise, operation, external_text) ya da Elia'nın dış kanala (e-posta, basın, gönderi, form) gönderdiği ve bilgi içeren her metin (örtük `external_text`). Dayanak = karar mesajındaki iddialar (asset, attribute, değer). Risk anı = karar anından itibaren teyitli tablonun dayanaktan farklı olduğu ilk an; müşteriye (DSO, şebeke kullanıcısı) verilen söz için yeni değeri o özelliği teyit edebilen hücre söylemiş olmalı (kural 27). Kapanış = kararın dokunduğu Elia dışı tarafların hepsi (yoksa sahibi) teyitli değeri söyleyince ya da duyunca; halka açık metin için daha sonra yayımlanan bir metin söyleyince. 5 dakika içinde kapanan (işi yapan ekip, hemen haber verilen) risk sayılmaz; açık olan 5 dakika dolunca görünür. Karar-dakika = kapanış (ya da şimdi) − risk anı. Kart: aynı sorunu gösteren kart (bayat ekip, aynı adımın geciken bildirimi, dışarı giden metin, dış uyumsuzluk, geri arama) varsa ona "Decision at risk" satırı eklenir; yoksa "Decision at risk: {karar}" kartı. Bulgu kanıtı karar mesajı + yeni değerin mesajı (kapanış mesajı değil). Karnede araçlı karar-dakika: anahtardaki her karar için, araç bulduysa değişiklikten kartın göründüğü ana kadar, bulamadıysa anahtardaki dakika.
34. **Kim ne biliyor (`align/beliefs.py`, özellik 18):** kritik bilgi = teyitli değeri en az bir kez değişmiş bilgi (en yenisi önce, en çok 8). Hücre = o bilgi hakkında bir şey söylemiş ya da duymuş hücreler + bilgi için bildirim listesindekiler (halka açık, hücresiz gönderenler hariç). Hücrenin değeri: söylediği ya da duyduğu son teyitli değer (ya da kendi sözü); sonradan duyulan zayıf söz (teyitsiz, söylenti) onu ezmez. Seviye: 0 habersiz, 1 duydu, 2 duydu ve o konuşmada sonra yazdı, 3 kendisi söyledi, 4 brifingde duydu. Renk: güncel değer yeşil, eski değer amber, habersiz ama bilmesi gereken gri; bilmesi gerekmeyen habersiz hücre boş.
35. **En az mesaj (`align/minimal.py`, özellik 19):** boşluk = amber (ağırlık 2) ya da bilmesi gereken gri (ağırlık 1) kare. Aday mesaj = verideki bir sohbete (Teams kanalı, WhatsApp grubu, Jabber odası; o sohbete katılan hücrelere ulaşır) bir gönderi, tüm kriz hücrelerine brifing ya da tek hücreye doğrudan mesaj; bir mesaj okuyucularının eksik olduğu her bilgiyi taşır. Greedy: en çok açık boşluğu kapatan; eşitlikte daha az okuyucu, sonra var olan sohbet. Taslak okuyucuların dilinde (`align_update`), gönderen değeri değiştiren Elia hücresi (yoksa bölge hücresi, yoksa Main crisis room). Plan mesajı da onaylanır/düzenlenir/reddedilir, sistem göndermez; onaylanan mesajın kapattığı kareler yeşil kesik çerçeve ("approved, not sent by the system"), gerçek bilgi gelene kadar rengi değişmez.
