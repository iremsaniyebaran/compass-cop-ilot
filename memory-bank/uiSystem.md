# uiSystem: arayüz sistemi

## Tasarım yönü
Gerçek bir kontrol odası ekranı: koyu, sakin, yüksek kontrast; renk sadece anlam taşır (kırmızı = eylem şart, amber = kontrol et, yeşil = herkes biliyor / devrede, gri = bilinmiyor). Duvar ekranında 3 metreden okunur; telefonda tek elle. Süs yok, gradyan yok, gölge neredeyse yok; bilgi yoğun ama her ekranda "şu an ne yapılmalı" en üstte. Rakamlar ve saatler monospace (tablo hizası ve "bu bir veri" hissi). Elia'nın markası taklit edilmez.

Tasarım kaynağı: mockup yok; bu dosya tek kaynak. Tema: sadece koyu.

## Token'lar (`web/src/styles/tokens.css`, olduğu gibi kopyala)
```css
@import "@fontsource/ibm-plex-sans/400.css";
@import "@fontsource/ibm-plex-sans/600.css";
@import "@fontsource/ibm-plex-mono/400.css";
@import "@fontsource/ibm-plex-mono/600.css";

:root {
  --bg: #0E1116;          /* sayfa */
  --surface: #161B22;     /* kart, panel */
  --surface-2: #1F2630;   /* hover, seçili satır */
  --line: #2A3340;        /* ayırıcı, kenarlık */
  --text: #E6EDF3;
  --text-dim: #9AA7B4;
  --c-red: #FF5A4E;       /* eylem şart, devre dışı */
  --c-amber: #F2B33D;     /* kontrol et, kısmi, uncertain */
  --c-green: #3FB27F;     /* devrede, herkes biliyor, approved */
  --c-grey: #6B7785;      /* bilinmiyor, bilgisi yok */
  --c-blue: #4EA1FF;      /* sadece bağlantı ve odak halkası */
  --font: "IBM Plex Sans", system-ui, sans-serif;
  --mono: "IBM Plex Mono", ui-monospace, monospace;
  --fs-xs: 12px; --fs-s: 14px; --fs-m: 16px; --fs-l: 20px; --fs-xl: 28px; --fs-clock: 40px;
  --sp-1: 4px; --sp-2: 8px; --sp-3: 12px; --sp-4: 16px; --sp-6: 24px; --sp-8: 32px;
  --radius: 6px;
  --focus: 0 0 0 2px var(--c-blue);
  --dur: 150ms;
}
@media (min-width: 1600px) { :root { --fs-s: 16px; --fs-m: 18px; --fs-l: 24px; --fs-xl: 34px; --fs-clock: 56px; } }
html, body { background: var(--bg); color: var(--text); font-family: var(--font); font-size: var(--fs-m); margin: 0; }
```
Doğru: `color: var(--c-red)`. Yanlış: `color: #ff0000`, `color: red`, yeni renk uydurmak. Yeni token gerekiyorsa önce bu dosyaya yaz.

## Tipografi
| Kullanım | Font | Boyut | Ağırlık |
|---|---|---|---|
| Saat (üst çubuk) | mono | `--fs-clock` | 600 |
| Bölüm başlığı ("Do now") | sans | `--fs-l` | 600, büyük harf değil |
| Kart başlığı | sans | `--fs-m` | 600 |
| Gövde | sans | `--fs-m` | 400 |
| Tablo, saat, MW, id, kaynak çipi | mono | `--fs-s` | 400 |
| Yardımcı metin | sans | `--fs-xs` | 400, `--text-dim` |

## Layout
- **Duvar (≥1280 px):** üst çubuk 64 px; altında "Do now" şeridi (3 kart yan yana, eşit genişlik, `gap: var(--sp-4)`); altında iki sütun: sol %58 harita (üst) + tablo (alt), sağ %42 uyarı listesi (kaydırılır); en altta replay çubuğu 56 px. Sayfa kenar boşluğu `--sp-4`.
- **Hücre (≥768 px):** tek sütun, max genişlik 960 px, ortalı; üç bölüm alt alta.
- **Telefon (<768 px):** tek sütun, kenar `--sp-3`; üst çubuk 56 px (saat `--fs-xl`), kanal şeridi tek satır kaydırılabilir.

## Bileşenler
- **AlertCard:** `background: var(--surface)`, sol kenar 4 px `--c-red` ya da `--c-amber`, `border-radius: var(--radius)`, iç boşluk `--sp-4`. Satır aralığı `--sp-2`. Etiketler ("What changed:") `--text-dim`, değer `--text`.
- **SourceChip:** mono `--fs-xs`, `border: 1px solid var(--line)`, `border-radius: 999px`, `padding: 2px 8px`; tıklanabilir; hover `--surface-2`.
- **Butonlar:** yükseklik 40 px (telefonda 48), radius `--radius`. Birincil "Approve": `background: var(--c-green); color: #0E1116`. İkincil "Edit": şeffaf, `border: 1px solid var(--line)`. "Reject": şeffaf, metin `--c-red`. Odak `box-shadow: var(--focus)`.
- **Durum noktası:** 10 px daire; renk tokenları; yanında metin her zaman var (renk tek başına anlam taşımaz).
- **Tablo:** satır yüksekliği 36 px, başlık `--text-dim` `--fs-xs`, satır ayırıcı `--line`, seçili satır `--surface-2`.
- **Kim ne biliyor ızgarası:** hücre başına 24 px kare: gri (bilmiyor), amber (eski değeri biliyor), yeşil (güncel değeri biliyor); kare içinde harf yok, tooltip'te hücre + değer + kaynak.
- **Stage listesi:** ✓ (`--c-green`) geçti, ● (`--c-amber`) sıradaki, ○ (`--c-grey`) bekliyor; geciken bildirim satırı `--c-red` + "{party} waiting {n} min".
- **Kanal şeridi:** her kanal: nokta + ad (`--fs-xs`); down: nokta kırmızı + "Teams down 12 min".
- **Harita:** arka plan `--bg`; çizgi kalınlığı 380 kV: 3 px, 220 kV: 2 px, daha düşük: 1 px; seçili varlık `--c-blue` halka.
- **Dialog (Edit taslak):** ortada, max 640 px, `--surface`, metin alanı mono değil sans; butonlar "Save and approve", "Cancel".

## Durumlar
| Durum | Görünüm |
|---|---|
| Yükleniyor | iskelet kutular (`--surface-2`), metin "Loading scenario…" |
| Boş | `--text-dim` tek satır (metinler `productContext.md`'de) |
| Hata | üstte `--c-red` kenarlı şerit, metin hata sözleşmesinden |
| Çevrimdışı | üstte `--c-amber` şerit "Offline – showing {time}" |
| Onaylandı | kart sol kenarı `--c-green`, butonlar gizli, onay satırı görünür |

## Duyarlılık
| Genişlik | Görünüm |
|---|---|
| <768 | Telefon düzeni; Duvar route'u açılırsa tek sütuna düşer (Do now → uyarılar → harita → tablo) |
| 768–1279 | Hücre düzeni; Duvar iki sütun yerine üst üste |
| ≥1280 | Duvar tam düzen |
| ≥1600 | büyük ekran tipografisi (token medya sorgusu) |

## Erişilebilirlik
Metin/arka plan kontrastı ≥ 4.5:1 (token'lar buna göre seçildi); renk her zaman metinle birlikte; tüm butonlar klavyeyle erişilir, odak halkası görünür; dokunma hedefi ≥ 44 px; `aria-live="polite"` "Do now" şeridinde.

## Yapma
- Açık tema, gradyan, cam efekti, büyük gölge, emoji ikon, animasyonlu grafik.
- Inter/Roboto, mavi ana renk, beyaz yuvarlak kart görünümü.
- Aynı ekranda 3'ten fazla kırmızı kart ("bombardıman yok"); fazlası listede kalır.
- Harita karosu (internet ister) ve Elia logosu.
