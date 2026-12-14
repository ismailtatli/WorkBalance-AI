# Dört rollü demo ve nihai rapor düzeltmeleri

## 10 dakikalık sunum akışı

Bu bir **gelecek demo planıdır**, yeni yürütülmüş kabul sonucu değildir. Galeri güncel UI'ı güvenle gösterir. Yazı gerektiren adımlar yalnız önceden onaylanmış, kimliği kanıtlanmış ayrı sentetik ortamda yapılmalıdır; mevcut `localhost:8080` uygulama verilerine uygulanmaz. Hesaplar yetkili operatör tarafından sağlanır; rapora parola veya oturum çerezi konmaz.

| Süre | Rol / anlatım | Gösterilecek sonuç |
|---|---|---|
| 0–1 dk | Giriş ve kapsam | Türkçe arayüz; şirket/kişi/adres verilerinin sentetik olduğu bildirimi. AI'ın CP-SAT olduğu, çalışanları sıralayan öğrenilmiş model olmadığı. |
| 1–2 dk | Sistem yöneticisi | Kullanıcı listesi, dört rol, etkin/pasif, son yönetici koruması. Demo senaryosu mevcut oturum iptalini izole ortamda gösterir; canlı hesabı pasifleştirmez. |
| 2–4 dk | Müşteri | Makine seçimi, sürümlü form, servis türü/iletişim/pencere; taslak → gönderim. Yönetici ek bilgi ister; müşteri tamamlayıp tekrar gönderir. Kabul sonrası tek iş emri. |
| 4–6 dk | Servis yöneticisi | Öncelik/pencere, CP-SAT ve üç baseline; uygun olmayan uzmanlık/izin/tatil adaylarının nedenleri. Uygun rezervasyon, güvenli yeniden atama; başarısız replan'da eski atamanın kalması. |
| 6–8 dk | Teknisyen | Takvim; güncel uygunlukla hareket → varış. Kontrol listesi, sonuç, metin + özel JPEG/PNG/PDF. Güncel yeterlilik kaybı örneğinde hareket409, rezervasyon korunur; düzeltme sonrası devam. |
| 8–9 dk | Servis yöneticisi | Gönderilmiş kanıtı görme, düzeltmeye iade veya doğrulama. Çözümde kapanış; çözümsüzde gerekçeli takip ve yeni ziyaret. Önceki kanıt değişmez. |
| 9–10 dk | Analiz / sınırlar | Altı metrik, payda ve minimum destek; kendi/ekip/ayrı admin rapor yetkisi. Benchmarkın 0 ihlalini, kurtarma özetini ve kapsam sınırlarını göster. |

Canlı sunum ortamı hazır değilse galeriyi ve önceden kayıtlı izole kabul kanıtlarını kullan; ekran görüntüsündeki düğmeye basılmış gibi anlatma. Yetki reddi, eski karar409 ve hata örneklerini güvenli kayıtlarla açıkla.

## Ara raporda zorunlu düzeltmeler

| PDF fiziksel sayfa / yer | Düzeltme |
|---|---|
| 10 §1.4; 38 tablo4.6; 39 sonuç | Tatil/gece vardiyası, binary ekler, yeterlilik sonrası güvenlik ve geri yükleme artık uygulanmış/doğrulanmıştır. Bunları hâlâ yapılacak özellik gibi yazma; otomatik bildirim/replan, ölçek ve dış işletim sınırlarını koru. |
| 11 §1.5 ve 39 sonuç | 100/12/26 sayıları **12 Kasım ara raporunun tarihsel kesimidir**. Son kanıtları aşama ve sürümle E01–E08 olarak ekle; farklı koşuları toplayıp yeni tek bir tam koşu gibi sunma. |
| 17 tablo3.2 | `ServiceVisit.work_order_id` yerine `booking_id → Booking.work_order_id`; Booking başına yalnız bir toplam ziyaret. Yeniden atamada yeni Booking/Visit oluşur. |
| 18 §3.5 | Şablon anahtarı makine modeli+sürümdür. Servis türü ayrı intake alanıdır; servis türüne göre ayrı şablon kataloğu varmış gibi yazma. |
| 18 §3.6 | Uygulamada IN_REVIEW yoktur. SUBMITTED → NEEDS_INFORMATION → SUBMITTED döngüsünü ve ACCEPTED/REJECTED kararlarını göster. |
| 20 §3.7 | Tekrarlanan “not because CP-SAT requires them.” cümlesini çıkar. İki tarih/15dk/10iş sınırını ürün kapsamı olarak açıkla. |
| 20–22 optimizasyon / algoritma | Açık u değişkeni uygulamada yoktur; eşdeğer açıklama olarak işaretle. OPTIMAL aşamalı P/C ve kanonik bağ çözümünü yaz. Non-optimal/UNKNOWN sonucunda motor B3 yedeğini kullanır; FEASIBLE adayın son çıktı olarak tutulduğunu ileri sürme. |
| 23–24 metrik tabloları | Belgeleme oranı, doğrulanmış ziyaretlerden tam belgelenmiş olanların payıdır; tek tek alan oranı değildir. Müşteri puanı 1–5 ortalamadır, yüzde değildir. Destek/payda ve değişmez formül sürümünü belirt. |
| 25 §3.13 ve ekranlar | “İngilizce arayüz” tarihsel durumunu Türkçe son UI ile güncelle. Yeni galeride sentetik API görsellerini gerçek DB iş akışı kanıtından ayır. Şirketlerle gerçek müşteri ilişkisi ima etme. |
| 38 risk tablosu | Yerel kurtarma kapanmıştır; harici yedek/PITR/RPO–RTO, TLS/sır/least privilege ve merkezi izleme hâlâ dış işletim gereksinimleridir. |
| Sonuç ve şekil altyazıları | `f64d4d1` sunum sürümünü, tam regresyonun önceki Phase7.2 sürümünü ve ekranların veri kökenini ayrı belirt. Mobil emülasyonu gerçek iOS/Safari diye tanıtma. |

Son teslim için ayrıca: bu düzeltmeleri tez şablonuna geçir, şekil/tablo numaralarını ve kaynakçayı düzenle, final PDF ve kısa slayt setini üret. Kaynakça erişim tarihi yeni doğrulama yapılmadan değiştirilmemelidir.

Görsel teslim güncellemesi: dolu CP-SAT sonuç ekranı [Phase 7.3A gerçek izole optimizer kanıtıyla](07-cp-sat-screenshot.md) tamamlandı; iki atama seçilen öneridir, rezervasyon değildir. Tarih seçicinin tarayıcı/OS dili, final raporda tamamen denetlenmiş Türkçe yüzey olarak sunulmamalıdır.
