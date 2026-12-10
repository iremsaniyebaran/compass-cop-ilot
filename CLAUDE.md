# COP-ilot

Takım 18 Compass'ın Elia Group Grid Infrastructure Hackathon'u (Challenge 3, Brüksel, 9–11 Aralık 2026; teslim **Cuma 2026-12-11 09:00**) için yaptığı araç: kriz odası dışa aktarımlarını (NL/FR/EN) okur, tek kaynaklı tablo kurar, her hücrenin neye inandığını çıkarır, değişmiş bilgiye dayanan kararları işaretler ve herkesi en az mesajla hizalayacak taslakları önerir. **Yapay zeka sadece okur ve önerir; durumu kurallar hesaplar; kararı ve gönderimi insan yapar.** Veri Elia'nın sentetik, sadece katılımcılara açık veri setidir: depoya, testlere ve dışarıya asla girmez. Stack: Python 3.12 + FastAPI + Pydantic + SQLite (append-only), React + Vite + TS + MapLibre (PWA), Claude API (`claude-haiku-5-5`, maliyet kararı; `COPILOT_MODEL` ile değişir). 5 kişilik ekip, her biri Claude ile kod yazıyor.

## Proje Hafızası
`memory-bank/` projenin tek doğru kaynağıdır; çelişki varsa kod değil hafıza doğrudur (ya da ekibe sor). Sadece şu üçü her oturumda otomatik yüklenir:

@memory-bank/projectBrief.md
@memory-bank/activeContext.md
@memory-bank/progress.md

Diğerleri otomatik yüklenmez. İşe başlamadan önce ilgili olanı oku: arayüz işinde `productContext.md` + `uiSystem.md` + `ui-registry.md`; okuyucu, kural, çıkarım ya da API işinde `systemPatterns.md` + `databaseSchema.md`; paket, komut, Claude çağrısı, veri seti yolu ya da CI işinde `techContext.md`; dışarıya bir şey yayımlayan, kişisel veri tutan ya da yapay zekanın karara etkisini değiştiren işte ayrıca `docs/regulations.md`; kimlik, yetki, ağ, şifreleme ya da ledger işinde `docs/security.md`.

| Dosya | Ne zaman bak |
|---|---|
| `projectBrief.md` | Kapsam: ne var, ne yok, başarı kriterleri |
| `activeContext.md` | **Her oturumun başında**: şu an neredeyiz, sıradaki iş, son kararlar |
| `progress.md` | Yol haritası; her özelliğin sahibi ve UI / Logic / Bitti sayılır kriterleri |
| `productContext.md` | Ekranlar, route'lar, API uçları, akışlar, tüm arayüz metinleri, Elia'nın 7 ölçüsü |
| `systemPatterns.md` | Mimari, klasörler, katman sınırları, kurallar (eski 1–18), puan, yetki, hata sözleşmesi, kod standartları |
| `techContext.md` | Sürümler, komutlar, Claude kod kalıbı, veri seti yolları ve S1 kanıtları, CI, tuzaklar |
| `databaseSchema.md` | SQLite ledger şeması (tam SQL), eklenecek Pydantic modelleri (Draft, Alert, Snapshot) |
| `uiSystem.md` | Tasarım yönü, token'lar (tam CSS), bileşen ölçüleri, durumlar, yapma listesi |
| `ui-registry.md` | Yapılmış arayüz bileşenleri; yeni bileşenden önce bak, bitince ekle |
| `changelog.md` | Değişiklik günlüğü (tarihçe). Otomatik yüklenmez. |

## Çalışma Şekli
1. Oturum başında `activeContext.md` → "Sıradaki iş"i bul; `progress.md`'de o özelliğin kriterlerini ve sahibini oku. Kullanıcı başka bir özellik söylerse onu yap.
2. **`main`'de çalışma.** Dal aç: `feat/NN-kisa-ad`, düzeltme `fix/NN-…`, hafıza/ayar `chore/…`. Sadece kendi özelliğinin klasörlerine dokun (`systemPatterns.md` → Katman sınırları); `core/schema.py` değişecekse önce kullanıcıya söyle ki ekibe haber versin.
3. Kullanıcıya bir cümleyle ne yapacağını söyle, sonra başla.
4. Arayüz işinde önce **mock veriyle** göster (1280×800 ve 375×812). Onaylanınca API'ye bağla.
5. "Bitti sayılır" maddelerini tek tek doğrula: `pytest -q`, `ruff check .`, gerekirse `python -m core.pipeline S1` + `python -m sim.evaluate S1 runs/S1/findings.json` (recall düşmemeli), web için `npm run lint && npm run build`.
6. Bitince: `progress.md`'de `[x]`, `changelog.md`'ye bir satır, `activeContext.md`'yi sıradaki işe çevir (kısa tut: Durum birkaç satır, oturum notları en fazla 5; eskiyen bilgi changelog'a), README "Status" tablosunda satırı ✅ yap, arayüz bileşeni eklendiyse `ui-registry.md`'ye yaz, commit (`feat(NN): …`).
7. **Push her seferinde kullanıcıya sorulur.** Onaylanınca push + `gh pr create`. CI yeşilse kullanıcı birleştirir; agent `main`'e kendisi birleştirmez.
8. Bir seferde tek özellik; bitip doğrulanmadan sonrakine geçme. Yarım iş ana dala girmez. Adımlara sadece özellik numarasıyla (NN) atıf yap.

## Ajanlar ve Korumalar
Başta `.claude/agents/` ve hook yok; ihtiyaç çıkınca eklenir. Aynı denetimi (kural uyumu, S1 değerlendirmesi, hafıza güncelleme) üçüncü kez yapıyorsan kullanıcıya onu `.claude/agents/` altında bir ajana çevirmeyi öner. Mekanik bir kural (push onayı, `data/` ya da `.env` commit etmemek) unutulmaya başlarsa `.claude/settings.json` + hook öner.

## Tahmin Etme
Hafızada yazmayan bir karar gerekiyorsa (route, alan, renk, metin, eşik, klasör, paket) **tahmin etme, dur ve sor.** Cevabı önce ilgili hafıza dosyasına yaz, sonra kodla. Zaman çok kısıtlı: soruları az ve net tut, gereksiz özellik önerme; iyi fikirleri `progress.md` → "Sonraki sürüm adayları"na yaz.

## Asla Değişmeyen Kurallar
- Sistem dışarı hiçbir mesaj göndermez, şebekede işlem yapmaz; yapay zekanın her önerisi (taslak, checkpoint adımı) insan onayı olmadan geçerli değildir (AB Yapay Zeka Yasası Md. 14).
- Model okur, kurallar karar verir: durum, puan, çelişki, güncellik, risk ve karar-dakika deterministik koddadır.
- Kaynaksız iddia, uyarı ya da CatchUp satırı yok; `evidence_span` mesajın birebir alt dizgisi.
- Düşük kesinlikli çıkarım kırmızı uyarı üretmez; aynı bilgi başka dilde çelişki değildir.
- `data/`, `cache/`, `runs/`, `.env`, Challenge PDF'i ve Elia metni hiçbir zaman commit edilmez, testlere kopyalanmaz, dışarıya gönderilmez. S2/S3'e bakılarak kod ayarlanmaz.
- Gizli anahtarlar hiçbir dosyaya yazılmaz; sadece env değişkeni isimleri. `ANTHROPIC_API_KEY` web tarafına asla girmez.
- Testlerde gerçek hesap ya da gerçek kişi verisi yok; fixture'ları biz yazarız.
- `techContext.md`'de olmayan paket eklemek, major sürüm yükseltmek, mimariyi değiştirmek → önce sor.
- Kullanıcının yapması gerekenleri (collaborator ekleme, API anahtarı, veri setini açma, dal koruması) kendin yapmaya çalışma; tarif et.
- Aynı hata bir düzeltme denemesinden sonra sürüyorsa dur, sebebi teşhis et ve kullanıcıya özetle.

## Komutlar
```bash
pip install -e ".[dev]"                                   # Python bağımlılıkları
pytest -q                                                 # testler
ruff check .                                              # lint (özellik 01'den sonra)
python -m core.pipeline S1                                # yükle + çıkar + ledger + bulgular
python -m sim.evaluate S1 runs/S1/findings.json           # kendi anahtarımıza göre puan
uvicorn api.main:app --reload --port 8000                 # API
cd web && npm install && npm run dev                      # arayüz http://localhost:5173
cd web && npm run lint && npm run build                   # web kontrol
```

## Kullanılabilir Skill'ler (İrem'in makinesinde; başka makinede yoksa yok say)
- `prepamd`: "hafızayı denetle" dendiğinde memory-bank bakımı.
- `claude-api`: Claude çağrısı yazarken ya da değiştirirken önce oku (model, effort, yapılandırılmış çıktı, önbellek).
