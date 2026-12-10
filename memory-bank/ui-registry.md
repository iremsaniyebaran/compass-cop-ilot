# ui-registry: arayüz kalıpları

Her yeni arayüz bileşeni bittiğinde buraya bir kayıt eklenir: bileşen adı, dosya yolu, aldığı props, hangi token'ları kullandığı ve varsa kullanım örneği. Yeni bir ekran yapmadan önce burada benzeri var mı bakılır; varsa o kullanılır.

| Bileşen | Dosya | Props | Token'lar | Not |
|---|---|---|---|---|
| `StatusDot` | `web/src/components/StatusDot.tsx` | `color: 'red' \| 'amber' \| 'green' \| 'grey'`, `label: string` | `--c-*`, `--sp-2` | `uiSystem.md` → Durum noktası: 10 px daire + her zaman metin. Örnek: `<StatusDot color="green" label="API: ok" />`. Kanal şeridi, tablo durumu, stage listesi bunu kullanır. |
| `SourceChip` | `web/src/components/SourceChip.tsx` | `messageId`, `onOpen(id)` | `--mono`, `--fs-xs`, `--line`, `--surface-2` | `16:57 · Teams · CCI`; mesajı `useMessage` ile (önbellekli) alır. |
| `AlertCard` | `web/src/components/AlertCard.tsx` | `alert`, `compact?`, `onOpenSource(ids)`, `onAct(alert, kind, text?)`, `onEdit(alert)` | `--surface`, `--c-red/amber/green/grey`, `--radius`, `--sp-*` | Her yerde aynı kart; taslak 3 satıra kısaltılır (tıkla: tamamı); onay/ret satırı; `compact` = kapalı liste satırı. |
| `ChannelStrip` | `web/src/components/ChannelStrip.tsx` | `channels`, `downMinutes?` | `StatusDot`, `--c-red` | down: "Teams down 12 min". |
| `TopBar` | `web/src/components/TopBar.tsx` | `scenarios`, `scenario`, `onScenario`, `at`, `channels`, `role` | `--fs-clock`, `--mono` | Ortak üst çubuk; rol rozeti `/`'a gider (15'te "Who are you?"). |
| `AssetTable` | `web/src/components/AssetTable.tsx` | `assets`, `names`, `at`, `selected`, `onSelect(id)` | `.table` (`wall.css`) | Varlık başına tek satır; durum önce, diğer özellikler yanında; seçili satıra kayar. |
| `GridMap` | `web/src/components/GridMap.tsx` | `geo`, `status`, `selected`, `onSelect(id)` | `--bg`, `--c-*`, `--c-blue` (okunup MapLibre'ye verilir) | Karo yok; nokta + çizgi (kV'a göre kalınlık); seçili = mavi halka; lejant. |
| `ReplayBar` | `web/src/components/ReplayBar.tsx` | `start`, `end`, `at`, `playing`, `speed`, `onPlay`, `onSpeed`, `onSeek`, `liveEnabled`, `onLive` | `--c-blue` (kaydırıcı) | ▶/❚❚, 1× 10× 60× 300×, kaydırıcı, "Live input". |
| `MessagePanel` | `web/src/components/MessagePanel.tsx` | `ids`, `title`, `onClose` | `.drawer` | Sağdan açılan kaynak paneli; mesaj olduğu gibi. |
| `EditDraftDialog` | `web/src/components/EditDraftDialog.tsx` | `draft`, `onSave(text)`, `onCancel` | `.dialog` | "Save and approve" / "Cancel". |
| `LiveInputDialog` | `web/src/components/LiveInputDialog.tsx` | `at`, `onSave(LiveMessage)`, `onCancel` | `.dialog`, `.field` | "Live input": ad, hücre (boş = Elia dışı), mesaj; "Add message" / "Cancel". Hiçbir şey gönderilmez. |
| `CatchUpSection` | `web/src/components/CatchUpSection.tsx` | `title`, `lines: CatchUpLine[]`, `onOpen(ids, title)`, `className?` | `.panel`, `.cu-*` (`catchup.css`), `--c-red/amber` | I just walked in bölümü: işaret, saat, metin, sahip rozeti, kaynak çipleri (2 + "+N"); boşsa "Nothing here." |
| `RolePicker` (route `/`) | `web/src/routes/RolePicker.tsx` | — | `.roles*` (`roles.css`), `.field`, `.btn` | "Who are you?": üç seviye (radio), hücre listesi / ekip adı, ad, "Continue"; altta bağlantılar ve API durumu. |
| `RequireRole` | `web/src/routes/RequireRole.tsx` | `children` | — | Rol yoksa `/`'a yönlendirir. |
| `ScorecardPage` (route `/scorecard`) | `web/src/routes/Scorecard.tsx` | `mock?` | `.sc-*` (`scorecard.css`), `StatusDot` | Ölçü × senaryo tablosu, hedef sütunu, "Not run yet". |
| `CellPage`, `PhonePage` | `web/src/routes/Cell.tsx`, `Phone.tsx` | `mock?` | `.view*`, `.stages` (`views.css`), `AlertCard`, `SourceChip`, `TopBar` | Hücre: 3 bölüm; Telefon: alan kartı + `Stages` (✓●○, geciken bildirim kırmızı). |
| `useSnapshot`, `useScenario` | `web/src/api/useSnapshot.ts`, `useScenario.ts` | `(scenario, at, tick?, paused?)`, `()` | — | Snapshot + çevrimdışı yedek (`offlineAt`); senaryo listesi + Duvar'ın paylaşılan saati. |
| `BeliefGrid` | `web/src/components/BeliefGrid.tsx` | `beliefs`, `names`, `highlight?`, `approved?: Set<gapId>`, `onOpen(ids, title)` | `.bg-*` (`wall.css`), `--c-grey/amber/green`, `--focus` | Kim ne biliyor: 24 px kareler, harf yok, tooltip; onaylı plan mesajının kapattığı kare yeşil kesik çerçeve. |
| `AlignPanel` | `web/src/components/AlignPanel.tsx` | `plan: AlignPlan`, `onAct(m, kind)`, `onEdit(m)` | `.card`, `.draft`, `.align-*` | "Fewest messages: N gaps, M messages" açılır kartı; mesaj başına taslak + Approve/Edit/Reject ya da onay satırı. |
| `OverviewPage` (route `/overview`) | `web/src/routes/Overview.tsx` | — | `.ov-*` (`overview.css`, kendi açık tema renkleri `.ov` altında) | Özellik 22, D (Vercel) düzeni: sekmeler, 4 sayı kartı, Needs action (aç → taslak → Approve), Who knows what (hücre başına en kötü durum), Incidents (adım şeridi). Eski Wall'a dokunmaz. |
| `ThemeSwitch` | `web/src/components/ThemeSwitch.tsx` | `className?` | `.btn` | "Elia look" ↔ "Classic look"; `api/theme.ts` ile localStorage'a yazar ve sayfayı yeniler (harita altlığı açılışta seçilir). TopBar, `/overview`, giriş ekranında. |
