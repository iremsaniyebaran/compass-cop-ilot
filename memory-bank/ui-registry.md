# ui-registry: arayüz kalıpları

Her yeni arayüz bileşeni bittiğinde buraya bir kayıt eklenir: bileşen adı, dosya yolu, aldığı props, hangi token'ları kullandığı ve varsa kullanım örneği. Yeni bir ekran yapmadan önce burada benzeri var mı bakılır; varsa o kullanılır.

| Bileşen | Dosya | Props | Token'lar | Not |
|---|---|---|---|---|
| `StatusDot` | `web/src/components/StatusDot.tsx` | `color: 'red' \| 'amber' \| 'green' \| 'grey'`, `label: string` | `--c-*`, `--sp-2` | `uiSystem.md` → Durum noktası: 10 px daire + her zaman metin. Örnek: `<StatusDot color="green" label="API: ok" />`. Kanal şeridi, tablo durumu, stage listesi bunu kullanır. |
