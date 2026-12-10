# Sunum için doğrulanmış sayılar (10 Aralık 2026, `main`)

Pitch'te, slaytlarda ve videoda **yalnızca bu sayfadaki sayılar** kullanılır. Hepsi gerçek model çıkarımıyla
(Claude Haiku 5.5, `cache/`) ve aşağıdaki komutlarla yeniden üretilebilir. Elle çıkarılmış 62 mesajla ölçülen
eski sayılar (yanlış alarm 0/11, "3 mesaj herkesi hizalar", karar-dakika 136) **geçersizdir**.

## S1 Kış fırtınası (altın senaryo, kendi cevap anahtarımız, 43 madde)

| Ne | Sayı | İngilizce cümle |
|---|---|---|
| Okunan mesaj | 552 mesaj, 11 kanal, 3 dil | "552 messages from 11 channels in Dutch, French and English" |
| Model maliyeti | yaklaşık 0,17 $ (bir kez; sonra önbellekten bedava) | "about 17 cents for the whole day" |
| İzlenebilirlik | %100: 78/78 uyarı kaynaklı, 820/820 iddia mesajdan birebir alıntılı | "every line on screen opens its source message" |
| Çelişki tespiti | 6'da 3 | "3 of the 6 planted conflicts" |
| Yanlış alarm tuzakları | 11'de 3 tetikleniyor | "3 of 11 traps still fire; we show them" |
| Karar-dakika | araçsız 689 → araçla 407 | "689 decision-minutes on wrong information; 407 if the team acts when the card appears" |
| E40 | itfaiye 44 dk bekledi (16:57 → 17:41); kart 17:02'de, 17:10'da "Do now"da ilk | "the fire brigade waited 44 minutes; COP-ilot shows it 5 minutes after earthing" |
| Kontrol sorusu | 16:57'de 380.141 topraklı = evet | |
| En az mesaj (19:30) | 17 boşluk, 4 mesajla kapanıyor | "17 gaps, closed by 4 messages" |
| Uyarı yükü | 17:10'da 24 kart, 19:30'da 46 kart (gruplanmış) | |
| Devir notu | 29 satır, hepsi kaynaklı; açık 6 işin 3'ünün sahibi belli (%91) | |

## S2 Trafo merkezi yangını (kör, bir kez, kod değişmeden)

| Ne | Sayı |
|---|---|
| Okunan mesaj | 535; hata/ret yok; yaklaşık 0,19 $ |
| Bulgular | 41 (18 cevapsız talep, 10 eski bilgideki dış taraf, 6 risk altındaki karar, 5 çelişki) |
| İzlenebilirlik | %100 (41/41 uyarı, 752/752 iddia) |
| Harita tutarlılığı | 0 sorun (21 varlık) |
| Devir notu | 27 satır; açık 6 işin 1'inin sahibi belli (%85) |
| Doğruluk | jüride (resmi anahtar onlarda) |

S3 (siber + sabotaj) henüz çalıştırılmadı.

## Mühendislik

- 195 otomatik test; CI her PR'da Python, web ve tedarik zinciri kontrolleri.
- Kayıt defteri zinciri doğrulanıyor: S1 1719 satır, S2 1550 satır (`python -m core.ledger verify`).

## Yeniden üretmek

```bash
python -m core.pipeline S1 --offline && python -m sim.evaluate S1 runs/S1/findings.json
python -m core.pipeline S2 --offline
python -m core.ledger verify runs/S1/ledger.sqlite runs/S2/ledger.sqlite
```

Karne sayıları uygulamadaki Scorecard ekranıyla aynıdır. Uyarı ve "en az mesaj" sayıları Duvar'da zaman
çubuğu o saate getirilince görünür.
