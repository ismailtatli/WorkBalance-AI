# Yaşam döngüsü ve CP-SAT yöntemi

## Durum geçişleri

API enum değerleri korunur; ekranda Türkçe gösterilir. Kaynaklar: [services.py](../../backend/app/services.py), [visits.py](../../backend/app/visits.py), [replanning.py](../../backend/app/dispatch/replanning.py).

| Nesne | İzinli ana geçiş / koşul |
|---|---|
| Talep | Müşteri DRAFT oluşturur/düzenler → SUBMITTED; yönetici SUBMITTED → NEEDS_INFORMATION; sahibi düzenleyip SUBMITTED yapar; yönetici ACCEPTED veya REJECTED kararı verir. Kabul tek iş emri üretir. Doğrudan gönderim de desteklenir. |
| İş emri | OPEN → planlama ile SCHEDULED → ziyaretle IN_SERVICE → gönderimle AWAITING_REVIEW; doğrulanan çözüme göre CLOSED veya FOLLOW_UP_REQUIRED. OPEN ↔ ON_HOLD ve izinli iptal yolları ayrı kurallıdır. |
| Ziyaret | SCHEDULED → TRAVELING → ON_SITE → SUBMITTED; yönetici SUBMITTED → RETURNED veya VERIFIED. RETURNED tekrar gönderilebilir. Teknik personel doğrulama/kapanış yapamaz. |
| Takip | Çözülemeyen doğrulanmış ziyaret → FOLLOW_UP_REQUIRED; yeni pencere ve uygun atama sonrası yeni ziyaret. Önceki kanıt saklanır. |
| İptal / yeniden atama | İzinli aktif durumlarda yönetici işlemi; başlamış ziyarette yeniden atama engeli. Başarısız değişimde eski rezervasyon kalır; başarılı değişim yeni rezervasyon/ziyaretle tarihçelenir. |

Her geçişte RBAC, nesne kapsamı, beklenen sürüm, yaşam döngüsü ve denetim uygulanır. Eski sürüm HTTP 409'dur; otomatik yeniden okuyup eski kararı zorla uygulama yoktur. Tekrarlanan kabul/rezervasyon istekleri mevcut idempotent sonuç kurallarını korur.

**Hareket öncesi:** Yeterlilik ve kaynak uygulanabilirliği mevcut kayıtlarla yeniden kontrol edilir. Sertifika bitiş eşitliği ve geciken başlangıcın seyahat/servis aralığı dikkate alınır. Mevcut rezervasyon kendi kendisiyle çakıştırılmaz; tam yeni-rezervasyon doğrulaması kullanılmaz. Beceri iptali/çalışma/konum/seyahat değişikliği reddedilmez: güncel gerçek kayıt ve denetim saklanır, uygunsuz rezervasyon yöneticinin incelemesine düşer, hareket 409 ile engellenir. Otomatik iptal veya sessiz atama yoktur.

## CP-SAT

[Uygunluk](../../backend/app/dispatch/eligibility.py), [çözücü](../../backend/app/dispatch/optimizer.py), [motor](../../backend/app/dispatch/engine.py) ve [rezervasyon doğrulaması](../../backend/app/dispatch/booking.py) ayrı katmanlardır. AI burada kısıt programlamadır; öğrenilmiş performans modeli, LLM veya çalışan sıralama puanı değildir.

1. İki iş tarihli ufukta 15 dakikalık başlangıçlar üretilir; en çok 10 iş ele alınır. Tatil uygunluğu açık kuralla belirlenir; tatil otomatik çalışma günü sayılmaz. Gece vardiyası başlangıç gününe bağlıdır; zamanlar UTC aralıklarına dönüştürülür. DST'de belirsiz/var olmayan vardiya sınırları reddedilir.
2. Beceri/seviye, sertifika, çalışma, izin, tatil, site, yönlü seyahat ve mevcut rezervasyonlara uygun seçenekler enumerate edilir. Her uygun `(iş, teknisyen, başlangıç)` seçeneğine bir Boole `x_o` verilir. Uygun olmayan seçenek için değişken oluşturulmaz.
3. Her iş için `Σ x_o ≤ 1`. Aynı teknisyende çakışan veya aradaki seyahat süresi yetmeyen çiftler için `x_a + x_b ≤ 1`. Aralıklar yarı açıktır; ardışık bitiş/başlangıç seyahat kuralıyla değerlendirilir.
4. Önce `P = Σ öncelik_ağırlığı(iş(o)) × x_o` maksimize edilir. Ağırlıklar LOW=1, NORMAL=3, HIGH=7, CRITICAL=15'tir. Yalnız OPTIMAL olduğunda P sabitlenip `C = Σ (tahmini_seyahat_dk(o) + iş_yükü_dk(o)) × x_o` minimize edilir. Bu, tüm rota uzunluğunu küresel minimize etme iddiası değildir.
5. C de kanıtlı optimumsa, `(iş kimliği, teknisyen kimliği, başlangıç)` sırasındaki değişkenler tek tek maksimize edilip sabitlenerek deterministik bağ çözümü yapılır. Tek işçi, sabit seed=0 ve bütün aşamalar için ortak zaman bütçesi kullanılır; API varsayılanı 3 saniye, kayıtlı benchmark bütçesi 2 saniyedir.
6. Son çözücü sonucu OPTIMAL değilse veya aşama UNKNOWN ise motor deterministik **B3 erken uygun** yedeğini seçer. İçeride bulunan FEASIBLE çözümün mutlaka son CP-SAT cevabı olarak döndüğü ileri sürülmemelidir.
7. B1 ilk uygun, B2 en yakın uygun ve B3 en erken uygun aynı uygunluk/çift uyumluluk kurallarını paylaşır. Seçilen öneri tekrar kanonik doğrulanır; güncel girdiler/politika hash'i, 300 saniye tazelik, kilitler ve DB kısıtları rezervasyon anında yeniden denetlenir.

Ara rapordaki `Σx + u = 1` atanamama değişkeni açıklama için eşdeğerdir; uygulamada açık `u` yoktur, `u = 1 − Σx` olarak türetilebilir. [Benchmark özeti](04-verification.md) küçük sentetik senaryolardaki sonucu verir; genel saha üstünlüğü kanıtı değildir.

## Analiz

Altı ayrı ölçüt: doğrulanmış ziyaret sayısı, çözüm oranı, geçerli varış verisinde zamanında varış, tam belgeli ziyaret oranı, zorunlu kontrol başarısı, yeterli sayıda 1–5 müşteri puanının ortalaması. Payda ve destek eşiği gösterilir; eksik veri sıfır başarı gibi yazılmaz. Anlık görüntüler formül sürümünü ve kaynak kanıtları dondurur; tüm çalışanları tek puanla sıralayan model yoktur.
