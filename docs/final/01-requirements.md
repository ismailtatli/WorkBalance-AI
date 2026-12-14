# Gereksinim–uygulama matrisi

Kaynak: Desktop üzerindeki `220303044_IsmailTatli_WorkBalanceAI.pdf`, 41 PDF sayfası, kanıt kesimi 12.11.2026. Aşağıdaki sayfalar **PDF fiziksel sayfasıdır**; örneğin PDF 18 = basılı 10. PASS, belirtilen yerel kapsam içindir. P1/P2 yalnız gerçek açık sınırlamalara atanmıştır; raporun eski cümleleri otomatik olarak eksik özellik sayılmamıştır.

| Gereksinim / rapor kaynağı | Mevcut uygulama | Test / kanıt | Durum / öncelik |
|---|---|---|---|
| Dört rol ve nesne sahipliği; s.10,16 | [security.py](../../backend/app/security.py), müşteri sahipliği, atanmış teknisyen, yönetici kapsamı | E01; `test_workflow.py`, `test_reporting.py`, `tests/users/test_users.py` | PASS |
| Yönetici kimlik yaşam döngüsü; s.16 | [services.py](../../backend/app/services.py), [UserManagement.tsx](../../frontend/src/features/UserManagement.tsx); son etkin yönetici korunur, rol/pasiflik oturumları iptal eder | [Phase 6.2 kabulü](../phase6/acceptance-62.md), E01 | PASS |
| Modele özgü sürümlü form ve değişmez talep anlık görüntüsü; s.10,18 | [models.py](../../backend/app/models.py), talep şablon/sürümünü dondurur | `tests/requests/test_lifecycle.py`, E01 | PASS; servis türüne göre ayrı şablon seçimi iddiası düzeltilmeli |
| Taslak, gönderim, ek bilgi, tekrar gönderim; s.18 | DRAFT → SUBMITTED ↔ NEEDS_INFORMATION; sahiplik ve sürüm kontrolü | `tests/requests/test_lifecycle.py`, `frontend/e2e/phase62.spec.ts` | PASS; IN_REVIEW rapor hatası |
| Kabul/red, tek iş emri; s.18–19 | Tekil request_id, atomik kabul, tekrar istekte ikinci emir yok | Phase 6.2 kabulü; E01 | PASS |
| Öncelik, randevu penceresi, yönlü seyahat; s.19–22 | [dispatch/eligibility.py](../../backend/app/dispatch/eligibility.py), [policy.py](../../backend/app/dispatch/policy.py) | `test_dispatch.py`, E01, E02 | PASS |
| Beceri/sertifika ve rezervasyon güvenliği; s.19,38 | Güncel yeterlilik, geçerlilik sonu; iptal/düşürme kaydedilir, etkilenen rezervasyon incelemeye düşer | `test_qualification_changes.py`, `qualification-review.spec.ts` | PASS; otomatik bildirim/replan vaat edilmez |
| Çalışma, izin ve uygunluk; s.19–20 | Vardiya, izin, tatil ve seyahat aralıkları ortak uygunlukta | `tests/stale/test_calendar.py`, `test_resources.py`, E01 | PASS |
| Gece/tatil desteği; s.10,38'de eski sınırlama | Başlangıç tarihine bağlı gece vardiyası, açık tatil çalışma kuralı, DST sınırları | [Phase 6.3 kabulü](../phase6/acceptance-63.md), E01 | PASS; ara rapor güncellenmeli |
| CP-SAT ve üç ortak-kısıtlı karşılaştırma; s.20–24 | [optimizer.py](../../backend/app/dispatch/optimizer.py), [engine.py](../../backend/app/dispatch/engine.py) | E02: 36/36 eşleşme, 0 sert kısıt ihlali | PASS |
| Ölçek ve gerçek seyahat doğruluğu; s.10,20,38 | İki iş tarihi, 15 dk, en çok 10 iş; sentetik yönlü matris | Üç küçük deterministik benchmark; büyük saha ölçümü yok | PARTIAL / P2; kapsam sınırı |
| Atomik rezervasyon ve eşzamanlılık; s.19,22 | Ortak planlama kilidi, satır kilidi, DB çakışma kısıtı, aday tazeliği | `test_dispatch.py`, `tests/stale/test_replanning.py`, E01 | PASS |
| Eski kararın reddi; s.19 iş akışı güvenliği | [concurrency.py](../../backend/app/concurrency.py); kilit altında sürüm, HTTP 409 | `tests/stale/test_decisions.py`, `StaleDecisions.test.tsx` | PASS |
| Güvenli yeniden atama; s.19,38 istisna yönetimi | [replanning.py](../../backend/app/dispatch/replanning.py); başarısızlıkta eski rezervasyon kalır; başlamış ziyaret korunur | `tests/stale/test_replanning.py`, `frontend/e2e/phase63.spec.ts` | PASS |
| Kaynak değişikliği sonrası kontrol; s.38 | Çalışma/konum/seyahat değişir, yönetici incelemesi ve hareket öncesi yeniden kontrol | `tests/stale/test_resources.py`, E01 | PASS |
| Ziyaret, iade, doğrulama, takip ve kapanış; s.18–19 | [visits.py](../../backend/app/visits.py); teknisyen kendi işini onaylayamaz | `test_visits.py`, E01, E06 | PASS |
| Fotoğraf/belge kanıtı; s.38'de eski eksik | [attachments.py](../../backend/app/attachments.py), özel kalıcı depolama, JPEG/PNG/PDF | `tests/stale/test_attachments.py`, E03, E06 | PASS |
| Denetim ve değişmez tarihçe; s.10,17,23 | Olaylar, rapor anlık görüntüsü, ek dosya metadata korumaları | E01: 50 FK/0 yetim; E03: 4/4 değişmezlik engeli | PASS |
| Açıklanabilir altı metrik ve kanıt paydası; s.23–24 | [reporting/engine.py](../../backend/app/reporting/engine.py), düşük destek Hesaplanamadı; tek toplam personel puanı yok | `test_reporting.py`, E01: 3 rapor yeniden üretimi | PASS; rapordaki belge metriği açıklaması düzeltilmeli |
| Özel rapor erişimi; s.16,23 | Yönetici ekip kapsamı, teknisyen kendi, admin açık rapor yetkisi | `test_reporting.py`, E01 | PASS |
| Türkçe ve duyarlı arayüz; s.25'te İngilizce tarihsel durum | [App.tsx](../../frontend/src/App.tsx), [style.css](../../frontend/src/style.css), [turkish.py](../../backend/app/turkish.py), tr-TR | E07, E08 ve ekran galerisi | PARTIAL / P2; uygulama metinleri Türkçe, tarayıcıya bağlı tarih/dosya kontrolleri İngilizce görünebilir; kapsamlı ekran okuyucu/Firefox/WebKit kabulü doğrulanmadı |
| Yeniden üretilebilir doğrulama; s.10–11 | Sürümlü test/benchmark/geri yükleme raporları | E01–E08; tekrarlar ayrı sayılır | PASS |
| Veritabanı + dosya kurtarma; s.38 | Eşlenmiş yedek, SHA kontrolü, izole geri yükleme, eski revizyona ayrı hedef | E03, E04, E05 | PASS yerel; harici yedek/PITR ve RPO/RTO PARTIAL / P1 dış dağıtım öncesi |
| TLS, sır yönetimi ve en az ayrıcalık; s.38 | Yerel loopback, özel sır dosyası, korumalı sürüm onayı; HTTP ve UID 0 | E08 ve dağıtım evrakı | PARTIAL / P1 internete açılmadan önce |
| Merkezi izleme/olay müdahalesi; s.38 | Sağlık uçları ve konteyner logları; merkezi alarm kanıtı yok | [Dağıtım hazırlığı](../phase7/deployment-staging.md) | MISSING / P1 dış işletim için |

**Öncelikli gerçek açıklar:** Harici dağıtım planlanırsa TLS/secure-cookie/kişisel olmayan sırlar ve yetki daraltması; harici yedek/RPO–RTO; alarm ve müdahale işletimi gerekir. Bunlar akademik yerel uygulamanın yeni özellik gereksinimi gibi sunulmamalıdır. Büyük ölçek, gerçek cihaz/tarayıcı ve kapsamlı erişilebilirlik ölçümü doğrulanmamıştır. Rapor düzeltmeleri [ayrı listelenmiştir](06-demo-and-errata.md).
