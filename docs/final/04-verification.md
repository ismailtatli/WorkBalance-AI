# Doğrulama ve güvenlik kanıtları

**Phase 7.3 ana derlemesinde yeni test çalıştırılmadı.** Phase 7.3A E09 eki yalnız bir gerçek izole optimizer/browser çalıştırması ve buna ilişkin odaklı kontrollerdir; tam suite/benchmark tekrarı değildir. Sayılar farklı aşamaların sonuçlarıdır; aşamalar birbirine eklenmez. Ham JUnit/trace/SQL veya oturum verileri paylaşılmaz. [Taşınabilir özet](evidence/regression-summary.json), [benchmark](evidence/benchmark-comparison.json), [kaynak özetleri](evidence/sources.json) ve aşağıdaki özgün raporlar izlenebilirlik sağlar.

| Kimlik | Mevcut kanıt | Kesin sonuç ve sınır |
|---|---|---|
| E01 | [Phase 7.2 tam kabul](../phase7/final-system-acceptance.md) | Backend ilk tam koşu **364 geçti / 1 kaldı**, yalnız kalan **1/1** geçti → **365 farklı vaka başarılı**. Frontend **90/90**, 12 dosya. TS + build başarılı, 1650 modül. Chromium ilk tam koşu **32 geçti / 4 kaldı**; iki CSP regresyonu önce beklendiği gibi kaldı; düzeltmeden sonra ilgili **6/6** geçti → **38 farklı vaka başarılı**. Tek seferde 38/38 tam koşu iddia edilmez. |
| E02 | [Tarihsel benchmark](../benchmarks/benchmark-results.json), mevcut karşılaştırma | **36/36** kayıt beş işlevsel alanda eşleşti; **0** sert kısıt ihlali; **12/12** senaryo/yöntem tekrarı tutarlı. Süre eşitliği karşılaştırılmadı. |
| E03 | [Eşlenmiş kurtarma](../phase7/paired-recovery-acceptance.md) | **34/34** tablo yükü, 24 sıra, 141 kısıt, 14 tetikleyici eşleşti; JPEG/PNG/PDF SHA ve metadata tam. **14/14** odaklı test; **8/8** olumsuz doğrulama beklenen başarısızlık; **6/6** yetkili indirme; **15/15** yetkisiz ret; bozuk/eksik nesnede **8/8** HTTP 503; **4/4** değişmezlik engeli. |
| E04 | [İzole migrasyon ve geri dönüş provası](../phase7/isolated-migration-rehearsal.md) | Beş migrasyon başarılı; **555** özgün iş verisi satırı korundu; FK **48→50**; **45** güncel API + **8** eski sürüm geri dönüş API kontrolü; **8** koruma testi. Eski yedek ayrı hedefte eski revizyona döndü, canlı DB düşürülmedi. |
| E05 | [Korumalı uygulama migrasyonu](evidence/migration-summary.json); kaynak kimliği dökümde | Uygulama `4977dcf39129→e64a1b7c903d`: özgün **555** veri satırı/22 sıra korundu; Alembic dahil toplam **556→557**, 32→34 tablo, FK48→50; 0 yetim/e-posta çakışması/rezervasyon çakışması. Yeni takvim varsayılanı tek ek satırdır. Bu eski yetkili uygulama migrasyonudur; Phase 7.3A’da yalnız yeni izole hedef şeması kuruldu. |
| E06 | [Tamamlanan izole başlangıç kabulü](../phase7/startup-acceptance-completed.md) | **8 zorunlu +1 ek =9 başarılı** senaryo; toplam 11 tarayıcı yürütmesindeki iki ilk hata düzeltildi. Dört rol, ek dosya, onay/kapanış/analiz; **8/8** dosya hash'i; izole PG sentetik kayıtları. Önceki BLOCKED raporu tarihsel fixture eksikliğidir. |
| E07 | Son corporate UI, `f64d4d1`; kayıtlı oturum sonucu | Etkilenen 7 dosya ilk **50 geçti/1 kaldı**, ilgili dosya **5/5** tekrar → **51 farklı hedefli vaka**; son metin sonrası ilgili **17/17** alt küme; TS/build başarılı. Bu sayılar kayıtlı geliştirme oturumundan gelir; yeni ham JUnit dosyası üretilmemiştir. Tam 90 testin bu HEAD'de tekrarlandığı iddia edilmez. |
| E08 | [Son frontend rollout özeti](evidence/rollout-summary.json) | **6 HTTP** kontrolü, **3 varlık hash'i**, **86** masaüstü/mobil görsel kontrol başarılı. Görseller gerçek frontend varlıkları + sentetik intercepted API yanıtlarıdır, gerçek giriş testi değildir. Öncesi/sonrası **34 tablo,558 satır,24 sıra,21 oturum,106 denetim,0 özel nesne** aynıdır. Backend/PG değişmedi. |
| E09 | [Phase 7.3A gerçek CP-SAT ekranı](07-cp-sat-screenshot.md) | **1 gerçek optimizer POST201**, OPTIMAL/3 aşama OPTIMAL, **34/34** odaklı doğrulama; 2 öneri/kapsam10/maliyet120dk; **0** sert ihlal; 8 alt kümenin 5'i uygulanabilir. Gerçek izole PG/API, **0 mock**; canlı konteynerler değişmedi. |

E01 JUnit XML süreleri: tam backend **282.906 s**, kalan vaka **0.883 s**; insan raporunda pytest terminal süreleri 282.95/0.88 s olarak yuvarlanmıştır. Playwright tam **145.315 s**, ilgili tekrar **8.093 s**. Kaynak hash'leri doğrulama çıktısının sonradan değiştirilmesini ayırt eder; logların taşınabilir arşivinin yerine geçmez.

## Benchmark yorumu

| Sentetik senaryo | B1 ağırlıklı kapsam | B2 | B3 | B4 CP-SAT |
|---|---:|---:|---:|---:|
| scarce_specialist | 7 (1 iş) | 10 (2 iş) | 7 (1 iş) | 10 (2 iş) |
| travel_and_window | 22 (2 iş) | 22 (2 iş) | 22 (2 iş) | 22 (2 iş) |
| no_valid_certificates | 0 | 0 | 0 | 0 |

Üç senaryo × üç tekrar × dört yöntem =36 kayıt. CP-SAT ilk senaryoda B1/B3'ü geçer, B2 ile eşittir; genel üstünlük, istatistiksel saha etkililiği veya büyük ölçek SLA'sı çıkarılamaz. Baseline 11.11.2026 kaydıdır; değiştirilmemiştir.

## Güvenlik ve veri bütünlüğü

- RBAC/nesne kapsamı, pasif hesabın mevcut oturumda engellenmesi, son etkin yönetici, eski HTTP 409, eşzamanlı rezervasyon ve geri alınabilir replan: E01 ile Phase 6 kabul raporları. Bu, harici penetrasyon testi değildir.
- Ek dosya: gerçek içerik doğrulaması, JPEG/PNG/PDF; 8 MiB, ziyaret başına 10 dosya, görüntü 16 MP/PDF 100 sayfa sınırları. Güvenli üretilmiş ad; özel dizin; nesne kapsamlı kimlik doğrulamalı indirme; nosniff/disposition başlıkları. Kapalı ziyaretin değişmezliğinde 409, büyük istek için 413 kanıtı E01'dedir.
- E01'de 50 FK, sıfır yetim/geçersiz kısıt/rezervasyon çakışması; ek dosya yeniden başlatma kalıcılığı ve üç rapor hash yeniden üretimi vardır. E03 negatif kurtarma denemeleri sessiz başarı yerine hata verdi.
- E08 canlı anonim uçlar 401 ve sağlık 200 kontrolüdür; canlı dört rolün mutasyonlu kabul testi yerine konamaz. Canlı auth denetim satırı yazabileceğinden bu handoff sırasında tekrarlanmadı.

**Sınırlar:** Yalnız kurulu Chromium; mobil emülasyon gerçek iOS/Safari değildir. Firefox/WebKit, kapsamlı ekran okuyucu incelemesi, dış saldırı testi, gerçek müşteri/rota performansı ve dış üretim işletimi doğrulanmamıştır. Paket sır, parola, oturum çerezi, yedek dump veya gerçek iş kaydı içermez.
