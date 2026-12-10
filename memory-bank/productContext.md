# productContext: ekranlar, akışlar, metinler

## Neden var (cevapladığı sorular)
1. **Is this still up to date?** Her bilgi current / uncertain / expired; kim teyit edebilir.
2. **Who knows what, and which decisions are now wrong?** Hücre inançları + risk altındaki kararlar.
3. **Which stage is the team at?** Olay checkpoint'leri.
4. **What did we say outside, and is it still true?** Dış mesaj bekçisi.
5. **I just walked in.** Tek sayfada tüm kriz.

Elia'nın 7 ölçüsü (karne): Traceability (→ %100), Conflict detection (→ %100), False alarms (→ 0), Teams up to date (eski bilgiyle kalan ekip → 0), Map coherence (çift pin / eski durum → 0), Handover quality, Time to understand. Bizim ek ölçümüz: **decision-minutes on wrong information**.

## Sözlük (kod ↔ arayüz)
| Kod | Arayüz (EN) | Anlam |
|---|---|---|
| `Claim` | "report" | Bir mesajdan çıkan tek iddia |
| `AssetState` | satır | Varlık + özellik başına güncel değer |
| `ClaimKind.confirmed / unconfirmed / question` | "Confirmed" / "Unconfirmed" / "Open question" | Etiket |
| `Score.high / medium / low` | "High" / "Medium" / "Low" | Geçerlilik puanı |
| `Freshness.current / uncertain / expired` | "Current" / "Not confirmed for N min" / "Out of date" | Güncellik |
| `Alert` | kart | Uyarı kartı |
| `Draft` | "Draft" | Onay bekleyen mesaj taslağı |
| `Obligation` | "Asked by …" | Yetkili/partner talebi |
| `ExternalMismatch` | "Said outside" | Dış taraf yanlış ya da eski söylüyor |
| `Incident` + `StepState` | "Stage" | Olay checkpoint'leri |
| `ChannelHealth` | kanal şeridi | Online / Late / Down |
| `CatchUp` | "I just walked in" | Devir sayfası |
| `RoleLevel.field / cell / admin` | "Field" / "Cell" / "Crisis management" | Rol seviyesi |

Hücre kodları (roster ile aynı): `Main crisis room`, `CCC` (communication room), `CCI` (infrastructure room), `CCP` (planning / dispatch), `CCNO` (CC Noord), `CC-Sud`, `NCC` (national dispatch). Arayüzde kod gösterilir, yanında tam ad tooltip.

`Alert.kind` sabit listesi (ikon + başlık):
| kind | Başlık kalıbı |
|---|---|
| `conflict` | "Conflict: {asset} {attribute}" |
| `stale_team` | "{cell} is working with old information" |
| `who_needs_to_know` | "{n} parties need to know: {asset} {value}" |
| `customer_callback` | "Call back {party}" |
| `late_notification` | "{party} still waiting: {step}" |
| `obligation_due` | "{requester} asked {age} ago" |
| `external_mismatch` | "Said outside: {party}" |
| `outbound_check` | "Outgoing text contradicts the picture" |
| `decision_at_risk` | "Decision at risk: {decision}" |
| `channel_down` | "{channel} silent for {n} min" |
| `update_needed` | "Update needed: what we published on {asset}" |
| `question` | "Open question: {text}" |
Severity: `red` (eylem şart), `amber` (kontrol et). Düşük kesinlikli çıkarım asla `red` olmaz.

## Ekranlar ve route'lar
| Route | Ekran | Kim | Özellik |
|---|---|---|---|
| `/` | Who are you? | herkes | 15 |
| `/wall` | Duvar | Main crisis room, Seviye 3 | 10 |
| `/cell/:cellId` | Hücre | Seviye 2 | 15 |
| `/phone` | Telefon | Seviye 1 | 15 |
| `/catchup` | I just walked in | herkes | 13 |
| `/scorecard` | Karne | jüri, ekip | 14 |
Yönlendirme: rol seçilmemişse her route `/?next=<istenen sayfa>`'ya gider (güvenlik S1.2: API oturumsuz veri vermez; `/scorecard` ve `/catchup` dahil), rol seçilince istenen sayfaya döner; `?mock=1` rolsüz açılır. Kurumsal giriş açıkken (`COPILOT_AUTH=oidc`) "Who are you?" sadece "Sign in with your organisation account. Your role comes from your groups." + "Sign in" düğmesi gösterir; rol sunucudan gelir. Rol seçimi `localStorage["copilot.role"] = {"level":3,"cell":"Main crisis room","name":"…"}`. Seçimden sonra: Seviye 3 → `/wall`, Seviye 2 → `/cell/<cell>`, Seviye 1 → `/phone`.

## API (FastAPI, `api/`)
| Uç | Döner | Not |
|---|---|---|
| `GET /api/health` | `{"status":"ok"}` | oturumsuz. **Diğer bütün uçlar oturum ister** (401 `no_session`); kim neyi okur: `systemPatterns.md` → Okuma yetkisi |
| `GET /api/scenarios` | `[{"id":"S1","label":"Winter storm","date":"2027-01-19","start":"13:45","end":"21:00"}, …S2 "Substation fire" 2027-02-11 07:35–13:00, S3 "Cyber + sabotage" 2027-02-25 08:50–16:30]` | |
| `GET /api/snapshot?scenario=S1&at=<ISO>` | `Snapshot` | `at` yoksa senaryo sonu |
| `GET /api/messages/{id}` | `Message` | kaynak paneli |
| `GET /api/geo?scenario=S1` | GeoJSON FeatureCollection | `properties.asset_id` |
| `GET /api/catchup?scenario=S1&at=<ISO>` | `CatchUp` | |
| `GET /api/align?scenario=S1&at=<ISO>` | `{"gaps","messages":[AlignmentAction],"decided":{id:{status,by,at}}}` | en az mesaj (19); plan mesajı `POST /api/actions` (`approve_draft` vb., `target_id` = mesaj id) |
| `GET /api/scorecard` | `{"S1":{…},"S2":{…},"S3":{…}}` | |
| `POST /api/session` | `{"name","cell","level"}` + HttpOnly `copilot_session` çerezi | "Who are you?": gövde `{"name","cell","level","pin"?}`; sunucu rolü denetler ve imzalar (`docs/security.md` S0.1). Hatalar: 403 `bad_role`, 401 `pin_required` / `bad_pin` (yalnız `COPILOT_ADMIN_PIN` tanımlıysa, seviye 3) |
| `GET /api/session`, `DELETE /api/session` | rol / `{"ok":true}` | oturumu oku / bitir; oturum yoksa 401 `no_session`. Çerez `Path=/` (replay WebSocket'i de taşır, S1.2) |
| `GET /api/auth/mode` | `{"mode":"demo"\|"oidc"}` | oturumsuz; "Who are you?" hangi ekranı göstereceğini buradan bilir (S1.1) |
| `GET /api/auth/login`, `GET /api/auth/callback` | 302 | kurumsal giriş (OIDC, kod + PKCE); dönüş `/?signin=ok` ya da `/?signin=<hata kodu>`. `oidc` modunda `POST /api/session` 403 `oidc_only` |
| `GET /api/passkeys` | `{"policy","registered"}` | passkey politikası ve kişinin kayıtlı passkey sayısı (S2.1) |
| `POST /api/passkeys/register/options`, `POST /api/passkeys/register` | `{"options"}` / `{"ok","credential_id"}` | passkey oluşturma (tarayıcı `navigator.credentials.create`); gövde `{"credential"}` |
| `POST /api/actions/sign-options` | `{"options"}` | `POST /api/actions` ile aynı gövde; bu eylemi imzalatacak istek (tarayıcı `navigator.credentials.get`). Politika imza isterse `POST /api/actions` 403 `signature_required`; web passkey penceresini açar ve gövdeye `signature` ekleyip yeniden gönderir. Hatalar: 403 `no_passkey`, 400 `bad_signature` / `challenge_expired`; cevapta `signed: true/false` |
| `GET /api/integrity?scenario=S1` | `{"ok","rows","head","broken_at","anchors"}` | ledger hash zincirini şimdi yürür; `COPILOT_ANCHOR_PUB` varsa imzalı çapaları da (`anchors: {ok,count,last_at,problems}`, yoksa `null`); seviye ≥ 2; kopukluk güvenlik uyarısı |
| `POST /api/actions` | `{"ok":true,"approval_id":…}` | **oturum gerekir** (yoksa 401 `no_session`); gövde: `{"scenario","kind":"approve_draft|edit_draft|reject_draft|confirm_step|add_step|approve_step|set_eta|open_incident","target_id","payload":{}}`; aktör gövdeden değil oturumdan (gövdedeki `actor` yok sayılır); yetki kuralları `systemPatterns.md` |
| `POST /api/messages/live` | `Message` | canlı mesaj girişi (`channel=live`); **oturum, seviye ≥ 2**; `text` ≤ 4000. Kaynak kuralı `systemPatterns.md` → Yetki |
| `WS /ws/replay?scenario=S1&speed=60&from=<ISO>` | her saniye `Snapshot` | speed: 1, 10, 60, 300 |

## Ortak üst çubuk (tüm görünümler)
Soldan sağa: "COP-ilot" · senaryo seçici ("S1 Winter storm") · saat (büyük, `16:57`) · kanal şeridi (her kanal için nokta + ad; Down olan kırmızı ve "Teams down 12 min") · sağda rol rozeti ("CCI · Cell", tıklayınca "Switch role").
Alt replay çubuğu (Duvar ve Karne'de): ▶/❚❚, hız düğmeleri "1×" "10×" "60×" "300×", zaman kaydırıcısı, "Live input" butonu.

## Akışlar ve metinler
### Who are you? (`/`)
Başlık "Who are you?"; alt satır "Pick your role. You can switch any time."
Üç büyük düğme: "Crisis management" (alt: "Whole picture, approve outgoing messages"), "Cell" (alt: "Your cell's alerts and drafts"), "Field" (alt: "Only your assets and tasks"). Cell seçilince hücre listesi; Field seçilince ekip adı alanı "Your team name". İsim alanı "Your name" (onay kaydı için). Buton "Continue".
Altta: "I just walked in →" (`/catchup`) ve "Scorecard →".

### Duvar (`/wall`)
- **Düzen (2026-12-10, A seçeneği; düzen henüz seçilmedi, bkz. `uiSystem.md`):** üstten alta durum bandı → "Needs action" → "Who knows what" → "Channels" → katlanmış "Assets" / "Checklists" / "All alerts" → replay çubuğu. Ayrıntı `uiSystem.md` → Layout.
- **Durum bandı metni:** "{a} actions needed · {c} cells out of sync" (sıfır olan kısım yazılmaz); sağda "{n} decision-minutes at risk". Hepsi sıfırsa "Everyone has the same picture".
- **Needs action:** başlık "Needs action", sağda "AI drafts, a person approves". Satır: başlık (tek cümle, sade dil: "Fire brigade thinks line 380.141 is live") + altında kanıt ("Earthed 16:57 by NCC · not told for 33 min") + tek buton ("Review draft" / "Align"). Satıra tıklayınca aşağıdaki uyarı kartı açılır. Boşsa "Nothing needs action right now."
- **Who knows what:** başlık "Who knows what", sağda "per crisis cell". Hücre başına satır; durum metinleri "Up to date", "Outdated figure", "Believes {kısa yanlış inanç}", "No info".
- **Channels:** başlık "Channels"; satır "Teams" → "Online" / "Late {n} min" / "Silent {n} min".
- Needs action sırası: red önce, sonra en eski; en fazla 3 satır.
- **Uyarı kartı** (her yerde aynı): 1. satır ikon + başlık; "What changed:" + bir cümle + kaynak çipi (`16:57 · Teams · CCI`); "Decision at risk:" (yoksa satır yok); "Who should act:" hücre; taslak kutusu (alıcı, dil, metin) + butonlar "Approve", "Edit", "Reject". Onaydan sonra kart: "Approved by {name} at {time}. Not sent automatically – send it from your usual channel."
- **Tablo:** sütunlar "Asset", "Status", "Since", "Label", "Score", "Freshness", "Sources". Satıra tıkla → sağ panelde kaynak mesajlar.
- **Harita:** varlık başına tek pin/çizgi; renk: out `--c-red`, degraded `--c-amber`, in service `--c-green`, unknown `--c-grey`. Tıklayınca tablo satırına kayar.
- **Durumlar:** yükleniyor "Loading scenario…"; API hatası "Can't reach the COP-ilot server. Showing last picture from {time}."; işlem kaydedilemezse "Your action was not saved. Try again."; mock modunda üstte amber şerit "Mock data – the Wall is not connected to the API yet."
- **All alerts (katlanmış):** başlık "All alerts" + sayı; Needs action'a girmeyen kartlar kapalı (başlık + tek satır), tıklayınca açılır, "Collapse" ile kapanır; boşsa "Nothing else right now." Kart başında önem etiketi: kırmızı "ACT", amber "CHECK" (renk tek başına anlam taşımasın diye).
- **Live input diyaloğu:** başlık "Live input"; alanlar "Your name", "Cell (empty: outside Elia)", "Message"; butonlar "Add message", "Cancel". Mock modunda düğme kapalı ("Live input needs the API (not in mock mode)").
- **Reddedilen taslak:** kart sol kenarı gri, satır "Rejected by {name} at {time}." Tablo boşsa "No assets reported yet."

- Uygulama: hücre seçiminde "Main crisis room" yok (o Seviye 3); Field seçilince "Your team name" alanında öneri listesi (Field North, Field South). Rol yoksa "Continue" kapalı. Altta API durumu ("API: ok" / "API: Can't reach the COP-ilot server.").

- **Kim ne biliyor (18) ve en az mesaj (19):** Ayrıntılı ızgara katlanmış "Who knows what – details" bölümünde. Izgara: satır hücre, sütun kritik bilgi (varlık + özellik), 24 px kare; tooltip "{cell} · {asset} {attribute}: {value} · {level}"; kareye tıklayınca panel "{cell} · {level} · {value}" + kaynaklar. Lejant: "needs to know, doesn't" · "old value" · "current value". Hiç değişen bilgi yoksa "Nothing has changed yet: everyone works from the same picture." "Needs action" kutusunun üstünde açılır kart "Fewest messages: {gaps} gaps, {n} messages" (etiket "PLAN"); her mesaj "From {from} to {to} · {dil} · closes {k} gaps", taslak ve Approve/Edit/Reject.

### Hücre (`/cell/:cellId`)
Üç bölüm: "Your alerts" · "Drafts waiting for you" · "Asked by outside parties". Her biri boşsa "Nothing here."
- Your alerts: o hücrenin yapması gereken (`who_should_act`) ya da o hücreyle ilgili (bayat ekip vb.) uyarılar, kapalı kart; taslağı bekleyenler hariç. Drafts waiting for you: bu hücrenin onayını bekleyen taslaklı kartlar (Approve/Edit/Reject). Asked by outside parties: bu hücreye düşen cevapsız talepler ("{requester} asked: {request} · due HH:MM", kaynak çipi). Saat Duvar'ı izler (`copilot.clock`). En altta "Who knows what" ızgarası, hücrenin kendi satırı en üstte ve vurgulu.

### Telefon (`/phone`)
Tek sütun; sadece kullanıcının ekibine ait varlıklar/olaylar. Üstte "Stage" listesi (✓ geçti, ● sıradaki, ○ bekliyor). Kart örneği metni: "380.141 is earthed. You may approach." Çevrimdışı şerit: "Offline – showing {time}".
- Uygulama: ekip → bölge hücresi: Field North → CCNO, Field South → CC-Sud; o hücrenin sahibi olduğu olaylar görünür. En üstte her olay için alan kartı, son geçilen adımdan: topraklandıysa "{asset} is earthed. You may approach.", değilse "{asset}: {adım}."; altında "Stage · {asset}" listesi ve geciken bildirim kırmızı "{party} waiting {n} min"; sonra ekibin yapması gereken en çok 3 kart. Geciken bildirim satırı: "{party} waiting {n} min · {adım}". Saat Duvar'ı izler.

### I just walked in (`/catchup`)
Bölümler sırayla: "Situation now" (≤5 cümle) · "Turning points and corrections" · "Decisions at risk" · "Still open" (sahipleriyle) · "Said outside". Her satır sonunda kaynak çipi. Üstte "As of {time}" ve zaman kaydırıcısı ("What did we know at 16:30?").

- Satır biçimi: işaret ("ACT" kırmızı, "CHECK" amber, ya da gri etiket "corrected", "contradicts the picture", "update needed") · saat · metin · sahip rozeti (mono) · kaynak çipleri (en çok 2, fazlası "+N"). Boş bölüm: "Nothing here." Mock modunda (`/catchup?mock=1`) amber şerit "Mock data – this page is not connected to the API yet." Varsayılan an: senaryo sonu. Bölüm başına en çok 6 satır (durum 5), satırda 1 kaynak çipi + "+N" (tek ekran).
- Yerleşim: iki sütun (sol: Situation now, Turning points and corrections, Decisions at risk; sağ: Still open, Said outside); 1024 px altında tek sütun, aynı sıra. "COP-ilot" yazısı Duvar'a döner.

### Karne (`/scorecard`)
Satırlar: 7 ölçü + "Decision-minutes on wrong information (without tool / with tool)". Sütunlar "S1 (golden)", "S2 (blind)", "S3 (blind)". Kör sütunlar çalıştırılmadıysa "Not run yet".
- Uygulama: her satırda "Target" sütunu (100%, 0, one screen, lower with the tool); hücrede değer (yeşil/amber nokta) + tek satır açıklama; anahtar gerektiren ölçü kör senaryoda "n/a (blind: the jury holds the key)". Altta: "S1 is scored against our own answer key; S2 and S3 run once, blind, and are reported as they come out." Replay çubuğu yok (karne senaryo sonunu gösterir; Ortak üst çubuktaki "Duvar ve Karne'de" notundan sapma). `/scorecard?mock=1`, `/cell/:id?mock=1`, `/phone?mock=1` mock veriyle açar.

## Görüntüleme biçimleri
| Veri | Biçim |
|---|---|
| Saat | `HH:MM` 24 saat, Europe/Brussels; tarih sadece senaryo seçicide `19 Jan 2027` |
| Süre | `44 min`, `1 h 12 min` |
| Güç | `1.9 GW`, `350 MW` (nokta ondalık) |
| Müşteri sayısı | `38,000 customers` |
| Varlık | `380.141` (devre id) ya da istasyon adı; tooltip'te tam ad + kV |
| Kaynak çipi | `16:57 · Teams · CCI` |
