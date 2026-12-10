# uiSystem: arayüz sistemi

## Tasarım yönü
**Elia renkleri, açık tema** (kullanıcı kararı, 2026-12-10). **Düzen: D (Vercel), ayrı sayfa `/overview` (kullanıcı kararı, 2026-12-10); eski koyu Wall ve `/onizleme` olduğu gibi kalır.** Prototip `docs/ui-prototype-22-vercel.html`. `/overview` renkleri `web/src/styles/overview.css` içinde `.ov` altında tanımlı (tokens.css'e dokunulmadı). **Elia görünümü tüm uygulamada bir tema anahtarıdır** (`data-theme="elia"`, `styles/theme-elia.css`: sadece token'ları ve birkaç açık tema düzeltmesini ezer; düzen aynı). Yeni bileşen sabit renk kullanmaz, token kullanır; yoksa iki temada da bakılır. Aşağıdaki Layout bölümü A'yı (GitHub Status) anlatır ve artık sadece referans; renkler, kontrast ve Yapma listesi kesin.
 Hedef: 3 dakikalık sunumda jüri ekrana ilk bakışta "ne oluyor, kim yanlış biliyor, ne yapmalıyım" sorularını cevaplasın ve aracı Elia'nın kendi aracı gibi hissetsin.
- Açık tema, beyaz zemin, ince gri çizgiler, bol boşluk; her bilgi tek satır, satır sonunda tek durum ya da tek buton.
- Ekranın en üstünde tek cümlelik **durum bandı** (GitHub'daki "All Systems Operational" gibi), altında çerçeveli listeler.
- Renk sadece anlam taşır: kırmızı = yanlış biliyor / eylem şart, amber = eski ya da sessiz, yeşil = güncel. **Elia turuncusu = senin yapacağın şey** (birincil buton, aksiyon kartının sol kenarı, logo şeridi); durum rengi olarak kullanılmaz.
- Teknik kelimeler (kaynak sınıfı, katman, güven puanı) ilk ekranda yok; satıra tıklayınca açılan detayda.
- Elia'nın **renkleri** kullanılır; Elia **logosu** ve "Elia" adıyla resmi ürün izlenimi verilmez. Üst çubukta "for Elia crisis rooms" yazılabilir.
- Rakamlar ve saatler monospace.

Renk kaynağı: Elia Group logosunun SVG dosyası (wordmark `#394D55`, dalga sembolü `#FF7300`), 2026-12-10. Diğer tonlar kontrast için türetildi (hepsi beyaz üstünde ≥ 4.5:1).
**Uygulama durumu:** mevcut kod (10, 13–19) hâlâ eski koyu temada; bu dosya hedef tasarım. Geçiş özellik 22'de, backend bitince; o zamana kadar yeni bileşen yazan mevcut koyu token'ları kullanır.
Görsel referans: `docs/ui-prototype-22.html` (tek dosya, mock sayılar; tarayıcıda aç). Çelişirse bu dosya geçerli. Tema: sadece açık.

## Token'lar (`web/src/styles/tokens.css`, olduğu gibi kopyala)
```css
@import "@fontsource/ibm-plex-sans/400.css";
@import "@fontsource/ibm-plex-sans/600.css";
@import "@fontsource/ibm-plex-mono/400.css";
@import "@fontsource/ibm-plex-mono/600.css";

:root {
  --elia-orange: #FF7300;   /* marka: birincil buton zemini, aksiyon kenarı, logo şeridi */
  --elia-slate: #394D55;    /* marka: durum bandı zemini, başlıklar */
  --on-orange: #1E2A30;     /* turuncu üstünde metin (5.4:1); beyaz kullanma (2.7:1) */
  --orange-text: #B35000;   /* beyaz üstünde turuncu metin (5.2:1) */
  --bg: #FFFFFF;
  --surface: #F6F8F9;       /* liste başlık satırı, hover */
  --line: #DDE3E6;          /* çerçeve, satır ayırıcı */
  --text: #1E2A30;
  --text-dim: #5F6F76;      /* 5.2:1 */
  --c-red: #C62828;         /* yanlış biliyor, eylem şart (5.6:1) */
  --c-amber: #9A6700;       /* eski, sessiz, kontrol et (4.9:1) */
  --c-amber-dot: #F2C200;   /* sadece nokta/şerit, metin değil */
  --c-green: #1E7A46;       /* güncel, approved (5.4:1) */
  --c-grey: #5F6F76;        /* bilinmiyor */
  --font: "IBM Plex Sans", system-ui, sans-serif;
  --mono: "IBM Plex Mono", ui-monospace, monospace;
  --fs-xs: 12px; --fs-s: 14px; --fs-m: 16px; --fs-l: 20px; --fs-xl: 28px;
  --sp-1: 4px; --sp-2: 8px; --sp-3: 12px; --sp-4: 16px; --sp-6: 24px; --sp-8: 32px;
  --radius: 8px;
  --focus: 0 0 0 3px rgba(255, 115, 0, .45);
  --dur: 150ms;
}
@media (min-width: 1600px) { :root { --fs-s: 16px; --fs-m: 18px; --fs-l: 24px; --fs-xl: 34px; } }
html, body { background: var(--bg); color: var(--text); font-family: var(--font); font-size: var(--fs-m); margin: 0; }
```
Doğru: `color: var(--c-red)`. Yanlış: `color: #ff0000`, `color: red`, yeni renk uydurmak. Yeni token gerekiyorsa önce bu dosyaya yaz.

## Tipografi
| Kullanım | Font | Boyut | Ağırlık |
|---|---|---|---|
| Durum bandı cümlesi | sans | `--fs-l` | 600, beyaz, `--elia-slate` zemin |
| Saat (üst çubuk) | mono | `--fs-l` | 600 |
| Bölüm başlığı ("Do now") | sans | `--fs-l` | 600, büyük harf değil |
| Kart başlığı | sans | `--fs-m` | 600 |
| Gövde | sans | `--fs-m` | 400 |
| Tablo, saat, MW, id, kaynak çipi | mono | `--fs-s` | 400 |
| Yardımcı metin | sans | `--fs-xs` | 400, `--text-dim` |

## Layout
- **Duvar (≥1280 px), yukarıdan aşağı tek sütun, max 1120 px, ortalı (GitHub Status gibi):**
  1. Üst çubuk 56 px: solda 24×6 px turuncu şerit + "COP-ilot" + "for Elia crisis rooms" (`--text-dim`); sağda senaryo · saat · rol rozeti.
  2. **Durum bandı:** `--elia-slate` zemin, beyaz metin, radius `--radius`, iç boşluk `--sp-4`. Solda tek cümle ("2 actions needed · 3 cells out of sync"), sağda "{n} decision-minutes at risk". Her şey yolundaysa zemin `--c-green`, metin "Everyone has the same picture".
  3. **Needs action** listesi (çerçeveli kutu, en fazla 3 satır).
  4. **Who knows what** listesi: kriz hücresi başına tek satır, sağda durum metni + ikon.
  5. **Channels** listesi: kanal başına tek satır (Online / Late / Silent {n} min).
  6. Katlanmış bölümler: "Assets" (harita + tablo), "Checklists", "All alerts". Tıklayınca açılır.
  7. En altta replay çubuğu 56 px.
- **Hücre (≥768 px):** aynı düzen, sadece o hücrenin satırları.
- **Telefon (<768 px):** aynı düzen, kenar `--sp-3`; durum bandı iki satıra kırılır.

## Bileşenler
- **StatusList (GitHub Status kutusu):** `border: 1px solid var(--line)`, radius `--radius`, taşma gizli; başlık satırı `--surface` zemin, solda başlık (600), sağda `--text-dim` açıklama; satırlar 48 px, `padding: 0 var(--sp-4)`, aralarında `--line`; solda ad (+ altında `--fs-xs` `--text-dim` tek satır kanıt), sağda durum (ikon + metin, renk token'ı) ya da tek buton.
- **AlertCard (Needs action satırı açıldığında):** sol kenar 4 px `--elia-orange` (radius 0), iç boşluk `--sp-4`, beyaz zemin. Etiketler ("What changed:") `--text-dim`, değer `--text`. Önem ikonu kırmızı/amber.
- **SourceChip:** mono `--fs-xs`, `border: 1px solid var(--line)`, `border-radius: 999px`, `padding: 2px 8px`; tıklanabilir; hover `--surface-2`.
- **Butonlar:** yükseklik 40 px (telefonda 48), radius `--radius`. Birincil ("Review draft", "Align", "Approve"): `background: var(--elia-orange); color: var(--on-orange)`, 600; ekranda satır başına tek birincil buton. İkincil "Edit": beyaz, `border: 1px solid var(--line)`. "Reject": şeffaf, metin `--c-red`. Odak `box-shadow: var(--focus)`.
- **Durum noktası:** 10 px daire; renk tokenları; yanında metin her zaman var (renk tek başına anlam taşımaz).
- **Tablo:** satır yüksekliği 36 px, başlık `--text-dim` `--fs-xs`, satır ayırıcı `--line`, seçili satır `--surface-2`.
- **Zaman çubukları (GitHub Status'un uptime çubukları gibi):** her hücre satırının altında senaryo başından şimdiye kadar eşit dilimler (≈ 8 dk), yükseklik 28 px, aralık 2 px, radius 2 px; yeşil = Duvar ile aynı bilgi, `--c-amber-dot` = eski değer ya da bekliyor, kırmızı = yanlış değer, `#C9D1D5` = henüz dahil değil. Altında solda başlangıç saati, sağda "now". Lejant listenin altında.
- **Who knows what satırı:** hücre adı ("CCC · Communication"), sağda: `--c-green` ✓ "Up to date" · `--c-amber` saat ikonu "Outdated figure" · `--c-red` ✗ "Believes line is live" (en kritik yanlış inanç, kısa) · `--c-grey` "No info". Tıklayınca o hücrenin bildikleri ve kaynakları açılır. Ayrıntılı ızgara (hücre × bilgi, 24 px kare) sadece katlanmış "Who knows what – details" içinde.
- **Stage listesi:** ✓ (`--c-green`) geçti, ● (`--c-amber`) sıradaki, ○ (`--c-grey`) bekliyor; geciken bildirim satırı `--c-red` + "{party} waiting {n} min".
- **Kanal şeridi:** her kanal: nokta + ad (`--fs-xs`); down: nokta kırmızı + "Teams down 12 min".
- **Harita:** katlanmış "Assets" bölümünde; arka plan `--surface`; çizgi kalınlığı 380 kV: 3 px, 220 kV: 2 px, daha düşük: 1 px; seçili varlık `--c-blue` halka.
- **Dialog (Edit taslak):** ortada, max 640 px, `--surface`, metin alanı mono değil sans; butonlar "Save and approve", "Cancel".

## Durumlar
| Durum | Görünüm |
|---|---|
| Yükleniyor | iskelet kutular (`--surface-2`), metin "Loading scenario…" |
| Boş | `--text-dim` tek satır (metinler `productContext.md`'de) |
| Hata | üstte `--c-red` kenarlı şerit, metin hata sözleşmesinden |
| Çevrimdışı | üstte `--c-amber-dot` şerit, metin `--text` "Offline – showing {time}" |
| Onaylandı | kart sol kenarı `--c-green`, butonlar gizli, onay satırı görünür |

## Duyarlılık
| Genişlik | Görünüm |
|---|---|
| <768 | Telefon düzeni; sıra aynı (bant → Needs action → Who knows what → Channels → katlanmış bölümler) |
| 768–1279 | Aynı tek sütun, kenar boşluğu `--sp-4` |
| ≥1280 | Tek sütun, max 1120 px ortalı |
| ≥1600 | büyük ekran tipografisi (token medya sorgusu) |

## Erişilebilirlik
Metin/arka plan kontrastı ≥ 4.5:1 (token'lar buna göre seçildi); renk her zaman metinle birlikte; tüm butonlar klavyeyle erişilir, odak halkası görünür; dokunma hedefi ≥ 44 px; `aria-live="polite"` durum bandında ve "Needs action" listesinde.

## Yapma
- Koyu tema, gradyan, cam efekti, büyük gölge, emoji ikon, animasyonlu grafik.
- Turuncuyu durum rengi olarak kullanmak (amber ile karışır); turuncu üstüne beyaz metin.
- İlk ekranda harita, tablo, ızgara ya da puan; onlar katlanmış bölümlerde.
- Aynı ekranda 3'ten fazla kırmızı satır ("bombardıman yok"); fazlası "All alerts" içinde.
- Harita karosu (internet ister); Elia logosu ya da Elia'nın resmi ürünüymüş gibi görünen ifade.
