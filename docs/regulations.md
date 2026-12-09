# Düzenleme haritası: AB ve Belçika kuralları COP-ilot için ne demek?

> Durum: 9 Aralık 2026, web araştırması. **Hukuki görüş değildir.** Her satırın yanında güven düzeyi var; "teyit" yazanları ilk gün Elia mentoruna ya da hukuk birimine sorun.
> Mentor notu: "Avrupa'daki regülasyonlardan dolayı yapay zeka karar verici olamaz." Bu dosya o cümlenin arkasındaki kuralları ve ürüne etkisini topluyor.

## Tek bakışta

| # | Kural | Kim denetler | COP-ilot'a etkisi (tek cümle) | Güven |
|---|---|---|---|---|
| 1 | **AB Yapay Zeka Yasası** (Reg. 2024/1689) | AB / ulusal piyasa gözetim otoritesi | Elektrik arzında "güvenlik bileşeni" olan yapay zeka yüksek riskli; insan gözetimi şart. Bizde yapay zeka sadece önerir. | Yüksek (kapsam), Orta (tarih) |
| 2 | **REMIT** (Reg. 1227/2011, REMIT II 2024/1106) | ACER + **CREG** | Arıza / kullanılamazlık bilgisi "içeriden bilgi"; hızlı, doğru ve herkese aynı anda yayımlanmalı. Yanlış ya da eksik yayın da ihlal. | Yüksek |
| 3 | **Şeffaflık Yönetmeliği** (Reg. 543/2013, Md. 10) | ENTSO-E platformu, CREG | Sınırlar arası kapasiteyi ≥100 MW etkileyen iletim kesintileri en geç 1 saat içinde yayımlanır. | Yüksek |
| 4 | **NC ER: Acil durum ve yeniden kurulum şebeke kodu** (Reg. 2017/2196) | CREG, Enerji Bakanı | Elia'nın sistem savunma planı, yeniden kurulum planı, kriz anında bilgi paylaşımı, iletişim sistemlerinin dayanıklılığı. | Yüksek (kapsam), Orta (madde no) |
| 5 | **Belçika Federal Şebeke Kodu** (KB 22.04.2019) + **yük atma planı** (BB 03.06.2005, savunma planı içinde) | Enerji Bakanı, CREG | Savunma/yeniden kurulum/test planlarını Bakan onaylıyor; yük atma kademeleri ("tranche") bu çerçevede. | Yüksek (zincir), Orta (2005 kararının güncelliği) |
| 6 | **Risk-hazırlık Yönetmeliği** (Reg. 2019/941) | Yetkili otorite (Belçika: FOD Economie) | "Elektrik krizi" senaryoları ve ulusal risk-hazırlık planı; komşu ülkelerle koordinasyon. | Yüksek |
| 7 | **NIS2** (Belçika yasası, 2024) | **CCB** (Centre for Cybersecurity Belgium) | Ciddi siber olayda 24 saatte erken uyarı, 72 saatte bildirim, 1 ayda nihai rapor. COP-ilot'un kendisi de tedarik zinciri güvenliğine girer. | Yüksek (süreler) |
| 8 | **CER / Kritik Kuruluşların Dayanıklılığı yasası** (Ocak 2026, eski KI-wet'in yerine) | Sektör otoritesi, NCCN | Enerji kritik sektör; kuruluşlar dayanıklılık planı ve olay bildirimi yapar. | Orta (yayım tarihi kaynaklarda farklı) |
| 9 | **Belçika acil durum planlaması** (KB 22.05.2019) | Belediye, il valisi, **NCCN** (federal faz) | Olay iki ili aşınca federal faza geçer; NCCN değerlendirme, koordinasyon ve bilgi hücrelerini açar. | Orta |
| 10 | **GDPR** (Reg. 2016/679) | Belçika Veri Koruma Otoritesi | Mesajlarda kişisel veri var: veri minimizasyonu, saklama süresi, erişim yetkisi, DPIA. | Yüksek |

Belçika'da enerji düzenleyicileri dört tane: **CREG** (federal: iletim, Elia, tarifeler, REMIT gözetimi) ve bölgesel **VREG** (Flaman), **CWaPE** (Valon), **BRUGEL** (Brüksel); bölgeseller dağıtımı (Fluvius, ORES/RESA, Sibelga) düzenler ve FORBEG'de birlikte çalışır. Bu bölünme, `config/regions.json` içindeki bölge profiline birebir karşılık geliyor.

---

## 1. AB Yapay Zeka Yasası: "yapay zeka karar verici olamaz"

**Ne diyor**
- Ek III, madde 2: elektrik arzının yönetimi ve işletiminde **güvenlik bileşeni** olarak kullanılan yapay zeka sistemleri **yüksek riskli**.
- Md. 14 (insan gözetimi): sistem, bir insanın onu etkin şekilde izleyebileceği, sonuçlarını doğru yorumlayabileceği, **kullanmamaya karar verebileceği, geçersiz kılabileceği ve durdurabileceği** biçimde tasarlanmalı; "otomasyon yanlılığına" karşı önlem gerekir.
- Md. 12 (kayıt tutma): olaylar otomatik kaydedilmeli, izlenebilir olmalı.
- Md. 13 (şeffaflık): kullanan kişi çıktıyı ve sınırlarını anlayabilmeli.
- Md. 6(3): yalnızca "dar, usule ilişkin bir görev" yapan ya da insan kararının sonucunu **esaslı şekilde etkilemeyen** sistemler yüksek riskli sayılmayabilir. Ama bu istisnaya güvenmeyin: biz kriz kararlarını etkilemek için varız.
- Md. 50(4): kamuyu bilgilendirmek için yapay zekayla üretilen metin, "yapay zeka üretti" diye işaretlenmeli; **insan incelemesinden geçmiş ve editoryal sorumluluğu bir kişinin taşıdığı** metinler bu yükümlülükten muaf.
- Md. 4 (yapay zeka okuryazarlığı): Şubat 2025'ten beri geçerli; kullanan personelin yeterli bilgisi olmalı.

**Tarih:** Ek III yükümlülükleri ilk planda 2 Ağustos 2026'da başlayacaktı; 2026'daki "Digital Omnibus" değişikliğiyle **2 Aralık 2027**'ye ertelendiği bildiriliyor (Resmi Gazete'den teyit edin). Yani Elia bir aracı bugün kurarsa, kuralların tam uygulandığı döneme denk gelir: tasarımı şimdiden uyumlu yapmak doğru.

**COP-ilot'ta karşılığı**
| Yasa gereği | Ürünümüzde | Dosya |
|---|---|---|
| İnsan izleyebilir, geçersiz kılabilir, durdurabilir | Yapay zeka sadece iddia çıkarır ve taslak önerir; her taslak "Onayla / Düzenle / Reddet". Şebekede hiçbir işlem yapılmaz. | `CLAUDE.md` kural 16 |
| Otomasyon yanlılığına karşı önlem | Her öneri yanında kaynağı (mesaj, saat) ve güven etiketi; düşük kesinlikli iddialar ayrı renkte. | `core/schema.py` `Claim.certainty` |
| Kayıt tutma | Ek-yalnız (append-only) kayıt; her onay kim/ne zaman. | `core/schema.py`, ledger (yapılacak) |
| Kurallar hesaplar, model değil | Güncellik, çelişki, geciken bildirim deterministik kurallarla. | `core/freshness.py`, `core/checkpoints.py` |
| Yapay zeka checkpoint yazamaz | Yapay zekanın eklediği adım `approved=False` taslak; kütüphaneye giremez. | `core/checkpoints.py` |
| Md. 50(4) muafiyeti | Dışarı giden her metin insan onayından geçer; onaylayan kişi kayıtlı. | mesaj taslakları (yapılacak) |

**Sunumda tek cümle:** "Yapay zeka okur ve önerir, kurallar hesaplar, insan karar verir; AB Yapay Zeka Yasası'nın Madde 14'ü tasarımın içinde."

---

## 2. REMIT ve CREG: yanlış rakam yayımlamak da ihlal

**Ne diyor**
- Md. 4(1): piyasa katılımcıları, tesisleriyle ilgili **içeriden bilgiyi** (ör. planlı ya da plansız kesinti, kapasite kaybı) **etkin ve zamanında** kamuya açıklar. REMIT II ile bu yayın ACER'in yetkilendirdiği **içeriden bilgi platformları (IIP)** üzerinden yapılmalı. Elia Grubu'nun kendi IIP hizmeti var.
- ACER'in görüşü: **eksik ya da yanlış açıklama "etkin değildir", yani Md. 4(1) ihlali.** Kesinti planlıya dönüşürse geçmiş yayınlarla birlikte güncellenmeli.
- Belçika'da REMIT gözetimi **CREG**'de; REMIT II ACER'e sınır ötesi soruşturma yetkisi verdi.

**Neden bizim için önemli:** S1'de açık deniz rüzgârı kaybı 15:05'te 2,8 GW'tan 1,9 GW'a düzeltiliyor ama eski rakam saatlerce dışarıda dolaşıyor. Krizde iç gerçeklik değiştiği halde dışarıya giden rakam güncellenmezse bu sadece itibar sorunu değil, **düzenleyici risk** de olabilir.

**COP-ilot'ta karşılığı**
- "Dışarıya ne söyledik" listesine **kanal tipi `regulatory`** eklenebilir: REMIT/IIP mesajları ve ENTSO-E şeffaflık yayınları da dışa açıklamadır.
- Bir dış açıklamanın dayandığı iddia geçersiz olunca (`Freshness.expired`) **"bu yayın güncellenmeli"** uyarısı: tam da `ExternalMismatch` mantığı.
- COP-ilot **kendisi yayın yapmaz**; sadece "şu açıklama artık iç tabloyla çelişiyor" der ve düzeltme taslağını Elia'nın yetkili ekibine (piyasa/iletişim) önerir.
- Dikkat: S1 verisinde gerçek bir UMM/IIP yayını var mı bilmiyoruz; yoksa demoda "olsaydı" diye anlatın, kanıt uydurmayın.

## 3. Şeffaflık Yönetmeliği (543/2013) Md. 10

- Sınırlar arası kapasiteyi **≥100 MW** azaltan iletim altyapısı kesintileri, karar ya da değişiklikten sonra **en geç 1 saat içinde** ENTSO-E Şeffaflık Platformu'nda yayımlanır; açık deniz şebekesinde rüzgâr beslemesini ≥100 MW azaltan değişiklikler de benzer şekilde.
- ACER: bu veriler REMIT anlamında içeriden bilgidir.
- **Ürüne etkisi:** checkpoint kütüphanesine "yayın" adımı eklenebilir: ör. `iced_substation` ya da `offshore_trip` listesinde **"Şeffaflık/IIP yayını yapıldı (≤60 dk)"** adımı, `notify_within_min: 60`. Böylece mevcut "geciken bildirim" kuralı bu yasal süreyi de otomatik izler. (Hangi olayların eşiği geçtiğini Elia'nın piyasa ekibi belirler; biz sadece saat tutarız.)

## 4. NC ER: Acil durum ve yeniden kurulum şebeke kodu (2017/2196)

**Ne diyor (genel)**
- TSO'lar acil durum, karartma ve yeniden kurulum hallerini yönetir; **sistem savunma planı** ve **yeniden kurulum planı** hazırlar (dağıtım şirketleri, önemli şebeke kullanıcıları, düzenleyici ve komşu TSO'larla danışarak).
- Bu hallerde **bilgi alışverişi ve iletişim** için özel kurallar; kritik araç ve tesislerin kullanılabilirliği.
- İletişim sistemleri için yedek güç ve yedeklilik şartı (sesli iletişimde en az 24 saat yedek güç olarak bilinir; madde numarası ve süre **teyit**).
- Testler ve tatbikatlar için test planı.

**COP-ilot'ta karşılığı**
- **Kanal sağlığı** (`core/channel_health.py`): iletişim sistemlerinin kullanılabilirliğini izlemek NC ER'in ruhuna uygun; S3'te Teams kapandığında hangi kanalın canlı olduğunu göstermek doğrudan bu konu.
- **Yük atma kademeleri:** S1'deki "7. kademe devrede" hatası (NCCN 18:05) tam bu çerçeveye ait; kademe durumu iddia türü olarak tutulmalı ve dışarıya giden her bahis kontrol edilmeli.
- **Tatbikat:** checkpoint kütüphanesi ve S1/S2/S3 tekrar oynatma, test planı kapsamındaki tatbikatlara malzeme olabilir (sunumda "tatbikat modu").
- COP-ilot Elia'nın savunma ya da yeniden kurulum planını **değiştirmez**; onların aşamalarını checkpoint olarak izleyebilir.

## 5. Belçika: Federal Şebeke Kodu ve yük atma planı

- **Federal Şebeke Kodu** (Kraliyet Kararnamesi, 22 Nisan 2019): iletim şebekesinin yönetimi ve erişimi; Elia'nın **sistem savunma planı, yeniden kurulum planı ve test planı** Enerji Bakanı'nın onayına tabi.
- **Yük atma planı** (Bakanlık Kararnamesi, 3 Haziran 2005): tüketicilerin hangi sırayla kesileceği ve geri bağlanacağı; savunma planının içinde. Güncel savunma planı 25 Ocak 2024 tarihli bakanlık kararıyla onaylandı (2005 kararının hâlâ aynen geçerli olup olmadığını **teyit**).
- **Elektrik Yasası** (29 Nisan 1999): CREG'i kurar (Md. 23 civarı görevler), Elia'nın TSO lisansı ve tarifeler.
- **Ürüne etkisi:** "kademe" (tranche) ve "plan aşaması" iddiaları **yetkili** kaynaktan (Elia/Bakanlık) gelmeli; medya ya da partner beyanı bunları tek başına değiştiremez. Bu, `config/sources.json` içindeki kaynak sınıfı mantığıyla aynı.

## 6. Risk-hazırlık Yönetmeliği (2019/941)

- Her üye devlet **elektrik krizi senaryolarını** belirler (yaklaşık 4 yılda bir güncellenir) ve dağıtım şirketlerine danışarak **risk-hazırlık planı** yapar; bölgesel ve ikili tedbirler (komşu ülkelerle koordinasyon) da plana girer.
- Belçika'da yetkili otorite FOD Economie (Enerji Genel Müdürlüğü) olarak bilinir (**teyit**).
- **Ürüne etkisi:** FOD Economie'nin S1'de istediği 30 dakikalık güncelleme ritmi bu çerçevede yetkili talebi; `config/freshness.json` içindeki `cadence_requests` bunu takip ediyor. Komşu TSO ve Creos (Lüksemburg) bildirimleri checkpoint "kim bilmeli" sütunlarında var.

## 7. NIS2 (Belçika, CCB)

- Önemli ya da temel kuruluş (enerji, Elia dahil) **ciddi bir olayı** CCB'ye bildirir:
  - **24 saat** içinde erken uyarı,
  - **72 saat** içinde olay bildirimi,
  - **1 ay** içinde nihai rapor (CCB arada ara rapor isteyebilir).
- Bildirim yükümlülüğü 18 Ekim 2024'ten beri uygulanıyor; uygulama kararnamesi 9 Haziran 2024.
- **Ürüne etkisi (S3 siber senaryosu):**
  - `cyber_incident` checkpoint listesi: "CCB erken uyarı (≤24 saat)", "CCB bildirim (≤72 saat)", "nihai rapor (≤1 ay)". Mevcut geciken-bildirim kuralı bu süreleri izler.
  - COP-ilot **Elia'nın tedarik zincirinin parçası** olur: Elia'nın kendi sunucusunda çalışır, dışarıya veri göndermez; model çağrıları için Elia'nın onayladığı uç nokta; erişim rollere göre; kayıtlar değiştirilemez. Sunumda "güvenlik ve gizlilik" kriterine bu cevap.

## 8. CER / Kritik Kuruluşların Dayanıklılığı (Belçika, 2026)

- AB CER Direktifi Belçika'da 2011 tarihli kritik altyapı yasasının (KI-wet) yerine geçen yasayla aktarıldı; kaynaklar tarihte ayrışıyor (Aralık 2025'te kabul, Ocak 2026'da Resmi Gazete'de yayım olarak bildiriliyor, **teyit**).
- Enerji 11 kritik sektörden biri; belirlenen kuruluşlar risk değerlendirmesi, dayanıklılık tedbirleri ve **olay bildirimi** yapar; genelde NIS2'de de "temel kuruluş" sayılırlar.
- **Ürüne etkisi:** kriz sonrası "Yeni geldim" sayfası ve kaynaklı zaman çizelgesi, olay sonrası raporlamaya ve ders çıkarmaya hazır malzeme.

## 9. Belçika acil durum planlaması ve NCCN

- Kraliyet Kararnamesi (22 Mayıs 2019): belediye ve il düzeyinde acil durum planlaması ve kriz yönetimi. Planlama belediye → il → federal katmanlı.
- Olay **iki ya da daha fazla ili** etkilerse ya da valinin imkânları yetmezse **federal faz**: İçişleri Bakanı koordine eder, **NCCN** değerlendirme, koordinasyon ve bilgi hücrelerini açar.
- **Ürüne etkisi:** NCCN, vali ve FOD **yetkili** kaynak sınıfında; talepleri süreli yükümlülük (`Obligation`). Federal faza geçiş bir checkpoint ya da durum değişikliği olarak izlenebilir: kime ne raporlanacağı (ve hangi ritimde) değişir.

## 10. GDPR

- Mesajlarda kişi adları, telefonlar, konumlar var.
- **Hukuki dayanak** büyük olasılıkla yasal yükümlülük / kamu yararı (Md. 6(1)(c)/(e)); Elia'nın DPO'su belirler (**teyit**).
- **Ürüne etkisi:**
  - Veri minimizasyonu: iddiaya sadece görev için gereken alanlar girer; ekranlarda kişi değil **rol/hücre** öne çıkar.
  - Saklama süresi yapılandırılabilir; kriz kapandıktan sonra ham mesajlar kurumun saklama kuralına göre silinir, iddia ve kararların kaydı kalır.
  - Rol seviyesine göre erişim (Seviye 1 sadece kendi varlıkları).
  - Elia kendi DPIA'sını yapar; biz veri akış şemasını hazır veririz.
  - Hackathon kuralı zaten aynı yönde: veri seti asla depoya girmez (`CLAUDE.md`).

---

## Ürüne eklenecekler (öneri, öncelik sırasıyla)

1. **Sunum:** "AB Yapay Zeka Yasası Md. 14 tasarımın içinde" cümlesi + tek slaytlık bu tablo (Güvenlik ve Gizlilik + Uygulanabilirlik kriterleri).
2. ✅ **Checkpoint kütüphanesine yasal süreli adımlar:** `cyber_incident` (CCB erken uyarı 24 saat, bildirim 72 saat, nihai rapor 1 ay) ve `capacity_loss` (kayıp teyidinden sonra şeffaflık/IIP yayını ≤60 dk, dış açıklamalar teyitli rakamla uyumlu). Taraf başına süre: `notify_deadlines`.
3. **Dış açıklamalara `regulatory` türü:** REMIT/IIP ve ENTSO-E yayınları da "dışarıya ne söyledik" listesinde; dayandıkları iddia geçersizleşince düzeltme uyarısı.
4. **Kayıt ve onay izi:** append-only ledger'da her onayın kişisi ve saati (zaten planda).
5. **Saklama süresi ve rol bazlı erişim** yapılandırması (yol haritası).

## Mentora sorulacaklar

1. Elia bu tür bir aracı Yapay Zeka Yasası'nda yüksek riskli mi sayar, yoksa "karar destek, güvenlik bileşeni değil" mi?
2. Krizde REMIT/IIP ve ENTSO-E yayınlarını kim yapıyor; kriz hücresiyle (CCC/CCP) bağı nasıl?
3. NC ER kapsamındaki iletişim sistemleri için Elia'nın yedek kanal kuralı ne (Teams kapanınca Jabber mı, telefon mu)?
4. Yük atma planında hâlâ 2005 kararnamesi mi esas, yoksa 2024 savunma planı mı?

## Kaynaklar

- AB Yapay Zeka Yasası Ek III: https://artificialintelligenceact.eu/annex/3/
- Ek III ertelemesi (Digital Omnibus): https://eur-lex.europa.eu/eli/reg/2026/1744/oj · https://www.gov.ie/en/department-of-enterprise-tourism-and-employment/publications/eu-artificial-intelligence-ai-act · https://www.bayern-innovativ.de/en/emagazine/detail/eu-postpones-ai-regulations-for-critical-infrastructure
- Kritik altyapı ve yüksek risk sınıflandırma taslak kılavuzu: https://www.mccannfitzgerald.com/knowledge/data-privacy-and-cyber-risk/critical-infrastructure-spotlight-eu-ai-act-draft-guidelines-on-high-risk-ai-classification
- REMIT Md. 4 ve IIP: https://acer.europa.eu/iii723 · https://www.acer.europa.eu/remit-knowledge-base/qas-remit/iii-questions-and-answers-qa-implementation-remit-and-commission-implementing-regulation-eu-no-13482014/iii7-inside-information/iii710 · https://www.e-control.at/en/remit/veroffentlichung-von-insider-information · https://www.ofgem.gov.uk/policy/publishing-inside-information-under-remit-article-4
- REMIT II değişikliği: https://www.acer.europa.eu/sites/default/files/REMIT/REMIT%20Legislation/Regulation%20amending%20REMIT.pdf
- Elia Grubu IIP hizmet sözleşmesi: https://www.eliagroup.eu/-/media/project/elia/shared/documents/elia-group/elia-group-iip/20251014_contract_transparency-services.pdf
- Şeffaflık Yönetmeliği Md. 10: https://legislation.gov.uk/eur/2013/543/article/10?view=plain · https://eur-lex.europa.eu/eli/reg/2013/543/oj
- NC ER 2017/2196: https://eur-lex.europa.eu/EN/legal-content/summary/network-code-on-electricity-emergency-and-restoration.html · https://www.legislation.gov.uk/eur/2017/2196/chapter/III
- Risk-hazırlık 2019/941: https://eur-lex.europa.eu/eli/reg/2019/941/oj
- Elia hukuki çerçeve ve düzenleyiciler: https://elia.be/company/legal-framework/belgium · https://www.elia.be/company/regulators
- Federal Şebeke Kodu (PDF): https://www.elia.be/-/media/project/elia/elia-site/company/legal-framework/20190422_federal-grid-code-of-22-april-2019.pdf
- Elia sistem savunma ve yeniden kurulum planları (2024): https://www.elia.be/-/media/project/elia/elia-site/electricity-market-and-system---document-library/restoration-services---rsp-and-emergency-situations/2024/20240301_system_defence_plan_non-confidential-website_en.pdf · https://www.elia.be/-/media/project/elia/elia-site/electricity-market-and-system---document-library/restoration-services---rsp-and-emergency-situations/2024/20240301_restoration-plan_non-confidential_website_en.pdf
- Yük atma (LFDD) teknik konsept 2024: https://elia.be/-/media/project/elia/elia-site/electricity-market-and-system/emergency-situations/20240522_lfdd_technical-concept-for-selective-automatic-load-shedding-for-industries-v06-1.pdf
- IEA, Belçika elektrik güvenliği politikası: https://www.iea.org/articles/belgium-electricity-security-policy
- Belçika elektrik hukuku (CMS): https://cms.law/en/int/expert-guides/cms-expert-guide-to-electricity/belgium
- VREG: https://vlaamsenutsregulator.be/en/energy-market · BRUGEL: https://be.brussels/en/about-region/structure-and-organisations/overview-administrations-and-institutions-region/brugel
- NIS2 bildirim (CCB): https://ccb.belgium.be/cert/report-incident/nis2-notifications-howto · https://ccb.belgium.be/sites/default/files/2025-08/NIS2_Notification_guide_v1.3-EN.pdf · https://cms.law/en/bel/legal-updates/belgian-nis-2-cybersecurity-authority-releases-guidelines-on-incident-reporting-obligations
- CER Belçika: https://cms.law/en/bel/legal-updates/new-legislation-for-critical-entities-belgium-s-proposed-implementation-of-the-cer-directive · https://kpmg.com/be/en/insights/risk/the-critical-entities-resilience-cer-directive-and-the-belgian-transposition.html · https://www.ey.com/en_be/insights/risk/implementing-the-cer-directive-strengthening-belgiums-resilience
- Belçika acil durum yönetimi: https://civil-protection-humanitarian-aid.ec.europa.eu/what/civil-protection/national-disaster-management-system/belgium_en · https://crisiscentrum.be/en/what-does-national-crisis-center-do/contingency-planning/national-contingency-plans · https://www.vvsg.be/node/2006

Güven notu: NC ER iletişim maddesinin numarası ve 24 saat süresi, Md. 50(4) muafiyeti, GDPR dayanağı ve FOD Economie'nin yetkili otorite oluşu bu araştırmada birincil kaynaktan okunmadı; genel bilgiye dayanıyor.
