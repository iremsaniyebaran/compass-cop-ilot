# projectBrief: COP-ilot

**Tek cümle:** Kriz odasının zaten ürettiği mesajları (NL/FR/EN) okuyup tek, kaynaklı bir tablo kuran; her hücrenin neye inandığını çıkaran; artık değişmiş bir bilgiye dayanan kararları işaretleyen ve herkesi en az mesajla hizalayacak taslakları öneren araç. Son kararı her zaman insan verir.

**Proje boyutu:** Orta
**Etkinlik:** Elia Group Grid Infrastructure Hackathon, Challenge 3 "Crisis Response Intelligence", Brüksel (BeCentral), 9–11 Aralık 2026. Takım 18 Compass (5 kişi, kodu Claude ile yazıyor). **Teslim: Cuma 2026-12-11 09:00, sunum 10:00.** Mekân Çarşamba ve Perşembe 24:00'te kapanır, 08:30'da açılır. Hedef: birincilik.

## Arka plan
Büyük bir şebeke krizinde (birden çok bölge) bilgi Teams, WhatsApp, Jabber, telefon, brifing, e-posta, Excel kayıt defteri ve Elia'nın kriz aracı (EECOMM) arasında dağılır. Ekipler eski bilgiyle karar verir, dışarıya yanlış rakam gider (S1: 2,8 GW yerine 1,9 GW), itfaiye "hat topraklandı" haberini 44 dk geç alır (S1 E40). Challenge PDF'inin ana cümlesi: iletişim işin özü; tablo ve harita onu destekler.

## Kullanıcılar
- **Elia kriz organizasyonu:** ana kriz odası, iletişim odası (CCC), altyapı odası (CCI), planlama/dispatch (CCP), bölge merkezleri (CC Noord = CCNO, CC-Sud), bakım/saha ekipleri.
- **Rol seviyeleri:** 1 Saha · 2 Hücre · 3 Kriz yönetimi (admin). Ayrıntı: `systemPatterns.md` → Kurallar.
- Polis, itfaiye, NCCN, DSO'lar aracı **kullanmaz**; onlar mesajların kaynağı ya da alıcısıdır.
- **Veri:** Elia'nın sentetik veri seti (sadece katılımcılara açık; depoya asla girmez). Gerçek kişisel veri yok. Demo girişsizdir: kullanıcı "Who are you?" ekranında rolünü seçer.
- **Jüri:** QR ile kendi telefonunda açabilmeli.

## Kapsam (v1, teslimde olacaklar)
1. Veri setindeki tüm kanallar için okuyucu (Teams, WhatsApp, Jabber, e-posta, çağrı, transkript, Excel kayıt defteri, EECOMM PDF, basın, sosyal, NCCN formu, not).
2. Claude ile iddia ve karar çıkarımı (şemaya bağlı, önbellekli, her iddianın kaynağı ve birebir alıntısı var).
3. Kurallarla durum: varlık başına tek satır; teyitli / teyitsiz / açık soru etiketi; Yüksek/Orta/Düşük puan; güncellik (current/uncertain/expired); çelişki.
4. Uyarı kartları (ne değişti → hangi karar risk altında → kim yapmalı → hazır taslak [Approve]): çelişki, bayat bilgiyle çalışan ekip, kim bilmeli, müşteri arama hatırlatması, geciken checkpoint bildirimi, yetkili talebi (süreli), dış taraf yanlış söylüyor, kanal koptu.
5. Olay checkpoint'leri ("ekip hangi aşamada?") ve 5 dk kanal sinyali.
6. Dış mesaj bekçisi (basın/tweet/NCCN formu ↔ tablo), gönderim kaydı.
7. "I just walked in" sayfası (devir notu), zaman kaydırıcısıyla geri oynatma.
8. Duvar, Hücre, Telefon, Yeni geldim görünümleri; harita (varlık başına tek pin); kurulabilir web uygulaması (PWA).
9. Farkımız: kim ne biliyor (3 renk), risk altındaki kararlar, en az mesaj, karar-dakika.
10. Karne: Elia'nın 7 ölçüsü + karar-dakika; S1 (altın) / S2+S3 (kör).
11. Teslim paketi: kod + README, cevap anahtarı + not, on-prem notu, Docker Compose.

## Kapsam dışı (bilerek)
- **Blockchain** (kullanıcı iptal etti; değişmezlik için append-only kayıt yeter).
- Yapay zekanın karar vermesi, mesaj göndermesi ya da şebekede işlem yapması (AB kuralı; sistem asla kendi başına göndermez).
- Gerçek sistemlere bağlantı (Teams/WhatsApp API'leri), Teams sekmesi (yol haritası), gerçek giriş/kimlik doğrulama, Almanca.
- Admiralty puanı (yerine kural tabanlı puan), OR-Tools (yerine greedy), senaryo üreteci (yol haritası).
- S2/S3'ü okuyarak kod ayarlamak.

## Öncelik
1. Elia'nın açık istekleri (Challenge PDF'indeki 21 satır) asla kesilmez. 2. Farkımız bunların üstüne gelir; zaman daralırsa bir fark özelliği **bütünüyle** çıkar (kesme sırası `progress.md`'de). 3. "Ya bitti ya ana dala girmez": yarım iş yok.

## v1 başarı kriterleri
- S1'de `python -m sim.evaluate S1 runs/S1/findings.json`: yanlış alarm tuzaklarından (F01–F11) hiçbiri tetiklenmez; çelişki ve risk altındaki karar kategorilerinde recall ≥ 0,8.
- Her iddia ve uyarının kaynağı tıklanınca açılır (izlenebilirlik %100).
- E40 (16:57 topraklandı → itfaiye bekliyor), 38.000/83.000 ve 2,8/1,9 GW ekranda doğru uyarıyı veriyor.
- Jüri telefonunda 30 saniyede "şu an ne yapılmalı"yı söyleyebiliyor.
- S2 ve S3 kör çalıştırması karneye olduğu gibi giriyor.
