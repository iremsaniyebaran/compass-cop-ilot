# Nasıl yaptık (COP-ilot, Takım 18 Compass)

Bu not, COP-ilot'un nasıl kurulduğunu ve sonuçlarına ne kadar güvenilebileceğini anlatır. Veri setinden metin
içermez; sayılar `python -m sim.evaluate S1 runs/S1/findings.json` ve `/scorecard` ile yeniden üretilebilir.

## İlke: yapay zeka okur, kurallar karar verir, insan onaylar
1. **Okuma (model):** her mesaj bir kez Claude'a gider (`core/extract.py`, `prompts/extract_claims.md`). Model
   sadece iddia, karar ve soru çıkarır; her birinin mesajdan **birebir** alıntısı (`evidence_span`) olmak zorunda,
   yoksa atılır. Kimlik, saat, varlık eşleme ve değer normalleştirme kodda.
2. **Durum (kurallar):** teyitli/teyitsiz etiket, Yüksek/Orta/Düşük puan, güncellik, çelişki, bayat ekip, dış
   uyumsuzluk, risk altındaki karar ve karar-dakika deterministik kodda (`core/`, `align/`). Aynı girdi her zaman
   aynı sonucu verir; her kural `memory-bank/systemPatterns.md`'de numarasıyla yazılı.
3. **Eylem (insan):** taslaklar alıcının dilinde hazırlanır ama sistem hiçbir şey göndermez; onay, düzenleme ve
   ret sadece ekleme yapılan bir kayda (`approvals`) yazılır (AB Yapay Zeka Yasası Md. 14).

## Akış
`ingest/` (12 kanal okuyucusu: Teams, WhatsApp, Jabber, e-posta, çağrı notu, transkript, Excel kayıt defteri,
EECOMM PDF, basın, sosyal, NCCN formu, not) → `core/extract` (önbellekli) → `core/ledger` (SQLite, UPDATE ve
DELETE tetikleyiciyle yasak) → `align/snapshot` (bir anın tablosu ve uyarıları) → `api/` (REST + WebSocket replay)
→ `web/` (Duvar, Hücre, Telefon, I just walked in, Karne; kurulabilir web uygulaması).

Replay dürüstlüğü: bir anın görüntüsü sadece o ana kadar kaydedilmiş iddiaları kullanır; Excel'in son durum
satırları ve haberlere sonradan eklenen "update" paragrafları kendi saatlerinde ayrı mesajdır.

## Nasıl doğruladık
- **Altın / kör ayrımı:** S1 geliştirme senaryosu; kendi cevap anahtarımızı (`sim/answer_keys/S1.json`, 43 madde,
  7 kategori, 11 yanlış alarm tuzağı) yazdık. Anahtar sistemin çıktısına göre değiştirilmedi; sadece
  referanslarının gerçekten bir mesaja denk geldiği denetlendi (`python -m sim.check_key S1`: 101/101). S2 ve S3
  kör: kod onlara bakılarak ayarlanmaz, bir kez çalıştırılır ve sonuç olduğu gibi karneye girer.
- **Altın örnek 14:21:** brief'teki durumu kendi kelimelerimizle ve uydurma adlarla yeniden yazdık
  (`tests/fixtures/golden_1421/`). Gerçek okuyuculardan geçer ve beklenen beş çıktıyı verir: bayat ekip (kırmızı,
  taslaklı), basın taslağı çelişkisi, tek satır ve düşük puan, teyit sorusu, teyitten sonra müşteri geri araması;
  ayrıca ekip C'nin kararı risk altında.
- **Testler:** 195 test; hepsi ekibin yazdığı küçük veriyle (Elia metni testlere girmez). CI her PR'da
  `pytest`, `ruff`, `oxlint` ve web derlemesini çalıştırır.

## Sonuçlar ve sınırları (dürüst hali)
- **Gerçek modelle S1 (10 Aralık):** S1'in 552 mesajı Claude Haiku 5.5 ile çıkarıldı (hata/ret yok, yaklaşık
  0,17 $). Kendi cevap anahtarımıza göre (43 madde): çelişki 3/6, eski bilgiyle çalışan dış taraf 4/5, tutarsız dış
  mesaj 3/4, dış tarafın yanlış sözü 1/4, risk altındaki karar 3/7, cevapsız talep 4/6; yanlış alarm tuzağı **3/11**
  tetiklendi (F01, F08, F11). Gün boyunca 78 uyarı üretiliyor; değerlendirici aynı anahtar maddesine denk gelen
  ikinci uyarıyı da "fazla" sayar, bu yüzden isabet oranı (%12-75) alt sınırdır.
- **Neyi düzelttik:** İlk gerçek çalıştırmada 167 uyarı ve 5/11 tuzak çıktı. Model serbest metin yazıyor ("strong
  drop", "heat guns requested") ve kurallar bunu metin olarak karşılaştırıyordu. Artık uyarılar yalnızca
  karşılaştırılabilir değerleri karşılaştırır (eş anlamlı kelime, sayı, saat, mesafe; yuvarlama %10, ETA 30 dk
  tolerans; "kısmi" ile "kapalı" çelişmez); `other`, `cause`, `weather` serbest metindir, uyarı üretmez. Yol
  olayı ("hat yola düştü") sadece anahtar kelimenin ait olduğu hatta açılır; iç operasyon kararları (ithalat,
  rezerv) risk takibinde değildir. Elle çıkarılmış 62 mesajla ölçülen eski sayılar (yanlış alarm 0/11 gibi)
  artık geçerli değildir.
- **Karar-dakika (S1):** yanlış bilgiyle yürüyen kararların süresi araçsız **689** dakika (anahtar). Araçla, kart
  göründüğü anda harekete geçilirse **407**. Aracın kendi replay'inde işaretlediği 25 karar toplam 1756 karar-dakika
  (anahtarda olmayan kararları da sayar). E40'ta itfaiyeye geri arama sözü 44 dakika yanlış bilgiyle bekledi (16:57
  topraklandı, 17:41 haber verildi); araç "itfaiye hâlâ bekliyor" kartını 17:02'de gösterir, 17:10'da kırmızı ve
  "Do now"da ilk sırada.
- **S2 kör çalıştırma (10 Aralık, bir kez, kod değişmeden):** 535 mesaj, Claude Haiku, hata/ret yok, yaklaşık 0,19 $.
  752 iddia, 41 bulgu; izlenebilirlik %100 (41/41 uyarı, 752/752 iddia), harita tutarlılığı 0 sorun, devir notu
  27 satır, açık 6 işten 1'inin sahibi belli (%85). Anahtara dayalı ölçüler jüride. S3 henüz çalıştırılmadı.
- **Uyarı yükü (S1):** 17:10'da 30 uyarı (24 kart, aynı adım/bilgi grupları birleşince), 19:30'da 60 (46 kart).
  Fazlası dürüstçe karnede ve bulgular dosyasında.
- Kural eşikleri (5 dk tolerans, dış soru için 15/30 dk, FOD için 30 dk ritim) ve checkpoint listeleri taslaktır;
  Elia prosedürüyle teyit edilmedi. Resmi cevap anahtarı jüride.

## Gizlilik ve veri
Veri seti, önbellek ve çalışma çıktıları (`data/`, `cache/`, `runs/`) depoya girmez. Giriş yok; rol ve son
görüntü sadece tarayıcının `localStorage`'ında. Model katmanı değiştirilebilir (`COPILOT_MODEL`); önbellekten
internetsiz replay mümkündür (ayrıntı: 21'de `docs/on-prem.md`).
