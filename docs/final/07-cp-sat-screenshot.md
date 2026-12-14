# Phase 7.3A — Gerçek CP-SAT sonuç ekranı: PASS

14 Aralık 2026 · kaynak HEAD `02d72b051698c5e37315fdba1bd140774b84f7f2` (uygulama arayüzü `f64d4d1` ile aynı).

![Gerçek CP-SAT çalıştırması: iki seçilen öneri ve uzmanlık nedeniyle elenen aday](screenshots/cp-sat-optimization-tr.png)

## Kaynak ve izolasyon

Yeni PostgreSQL16 hedefi `workbalance_phase73a_test`, sistem kimliği **7719194533962588195**; yalnız tmpfs, kalıcı volume yok. Uygulama sistem kimliği `7706900682057609250` açıkça dışlandı. Yeni konteyner kimliği/mount/localhost15473 eşlemesi ve SQL database/user/system ID **şema yazısından önce** kanıtlandı; mevcut Alembic yalnız bu yeni hedefte `e64a1b7c903d` revizyonuna uygulandı.

Mevcut `app.benchmark.fixture(..., 'scarce_specialist')` kullanıldı; yalnız bu yeni sentetik kayıtlarda gelecek servis tarihi ve Türkçe sunum adları ayarlandı. İki etkin teknisyen, iki eşzamanlı 60 dakikalık iş, doğrulanmış yeterlilikler, geçerli sertifikalar, çalışma/uygunluk ve yönlü seyahat matrisi gerçektir. İş mili uzmanlığı yalnız Ayşe Demir'dedir. Şirket/kişi/servis verileri kurgusaldır; sentetik veri bildirimi arayüzde korunmuştur.

Güncel değiştirilmemiş kaynakla geçici backend `127.0.0.1:8007`, Vite frontend `127.0.0.1:5177` kullanıldı; otomatik başlangıç migrasyonu çalıştırılmadı. Mevcut Chromium **158.0.8127.18**, `tr-TR`, `Europe/Istanbul`, **1440×1700** viewport. Gerçek yönetici girişi → Akıllı atama → iki iş seçimi → CP-SAT düğmesi; **tek gerçek POST /api/dispatch/runs → HTTP201**. API interception/mock/hardcoded solver cevabı yoktur. Ekran, CSS/DOM/metin düzenlemesi veya kırpma olmadan alındı; tüm modal içeriği görünürdür. Teknik politika kimliği ve SHA değerleri korunur.

## Gerçek sonuç ve eşleşme

- Durum **OPTIMAL**; raporlanan üç aşama **OPTIMAL → OPTIMAL → OPTIMAL**; `fallback_used=false`.
- **WO-2026-121 → Emre Yılmaz**, **WO-2026-122 → Ayşe Demir**; ikisi de **15.12.2026 10:00–11:00 Europe/Istanbul** (07:00–08:00 UTC).
- Seçilen **2 iş**, ağırlıklı kapsama **10 = HIGH7 + NORMAL3**; tahmini gidiş/dönüş yol + mevcut iş yükü maliyeti **120 dk =55+65+0+0**. Bu, servis sürelerinin toplamı veya gerçek trafik ölçümü değildir.
- Emre Yılmaz ikinci işte **“Zorunlu beceri bulunmuyor.”** gerekçesiyle kapsam dışıdır. Ayşe her iki işe uygundur; çakışmayı önleyip uzmanı ikinci işe ayıran çözüm gösterilir.
- B1/B3: **1 iş, kapsam7, maliyet65dk**. B2 ve CP-SAT: **2 iş, kapsam10, maliyet120dk**. Bu örnekte CP-SAT B2 ile eşittir; genel üstünlük iddiası yoktur.
- Otomatik rezervasyon bilerek kapalıdır: bunlar **seçilen önerilerdir**; **0 Booking**, iki iş de OPEN. Gerçek rezervasyon yapılmış gibi sunulmaz.

[Doğrulama JSON'u](evidence/cp-sat-verification.json): **34/34 odaklı kontrol PASS**, **0 sert kısıt ihlali**. Saklanan DispatchRun/candidates ile [HTTP201 yanıtı](evidence/cp-sat-api-response.json) birebir aynı; kanonik input SHA ile ekrandaki hash aynı. Dört yöntem satırının tüm ölçümleri, dört aday kartının isim/referans/zaman/yol/iş yükü/seçilme/gerekçe alanları [gerçek DOM gözlemleriyle](evidence/cp-sat-browser-observations.json) karşılaştırıldı.

Üç uygun seçeneğin **8 alt kümesi** bağımsız olarak mevcut uygunluk/seyahat/çakışma doğrulayıcısından geçirildi: **5 uygulanabilir** alt küme; en yüksek kapsama10, bunun altında minimum maliyet120 çıktı. Böylece yalnız rozet değil, küçük örneğin optimum değeri de doğrulandı. Bir geçici doğrulayıcı çağrısı Python3.9'da desteklenmeyen `zip(strict=True)` nedeniyle durdu; yalnız geçici script düzeltildi ve doğrulama tamamlandı. Uygulama/çözücü tekrar çalıştırılmadı; ürün değişikliği yoktur.

## Koruma ve temizlik

Canlı frontend/backend/PostgreSQL konteyner ID, image ID, başlangıç zamanı ve restart sayıları önce/sonra aynıdır. **Canlı DB bağlantısı, gerçek iş verisi yazısı, dağıtım veya canlı rebuild yapılmadı.** Canlı iş satırlarının hash'i tekrar okunmadığından yeni bir satır-hash karşılaştırması iddia edilmez. İzole giriş, fixture ve DispatchRun/audit yazıları yalnız yeni hedefte gerçekleşti. İş bitiminde yalnız yeni önizleme süreçleri ve yeni tmpfs PostgreSQL durduruldu; mevcut test DB'ler/volume'lar değiştirilmedi. Tam regresyon veya benchmark paketi yeniden koşulmadı.

PNG/API/DOM kaynak SHA'ları ve uygulama dosya hash'leri doğrulama kaydında; paket özeti [manifesttedir](evidence/package-sha256.json). Bu ek yalnız bir masaüstü sonuç görselidir; mobil veya genel kabul kapsamını genişletmez. Phase7.3'teki “dolu güncel CP-SAT görseli eksik” teslim kalemi bu kanıtla kapanır.
