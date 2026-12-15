# Final rapor ekran görüntüleri

**Kalite: PASS · 20 PNG · her biri 3200 × 2000 piksel.**

15 Aralık 2026 tarihinde Chromium ile 1600 × 1000 CSS piksel, 2× cihaz ölçeği ve %100 yakınlaştırmada yakalandı. Dil Türkçe, saat dilimi Europe/Istanbul. Her dosyanın gerçek pikselleri incelendi; SHA-256 değerleri ve kaynak bilgileri [manifest.json](manifest.json) içindedir.

## Kaynak ve doğruluk

Gerçek React/FastAPI uygulaması ve gerçek CP-SAT kullanıldı. Yalnızca yeni, tmpfs tabanlı `workbalance_report_test` veritabanında kurgusal Türkçe veriler oluşturuldu. Var olan uygulama ve diğer altı servis değiştirilmedi. Şema, mevcut izole arşivden geri yüklendi; migration çalıştırılmadı. Geçici uygulama ve veritabanı durduruldu.

CP-SAT çalıştırma **#3: OPTIMAL**, üç aşama OPTIMAL, fallback yok. **WO-2026-121 → Emre Yılmaz**, **WO-2026-122 → Ayşe Demir**, 16 Aralık 2026 10.00–11.00. Ağırlıklı kapsam **10**, toplam tahmini yol/iş yükü maliyeti **150** (85 + 65). Değerler saklanan gerçek API çıktısıyla eşleşti; girdi hash değeri yeniden hesaplandı. Sonraki gerçek çalıştırma #4 ile rezervasyonlar oluşturuldu.

Ziyaret #8 gerçek API geçişleriyle doğrulandı ve iş emri kapandı. Kanıt PDF dosyası yetkili indirmede HTTP 200 ve aynı SHA-256 ile doğrulandı. Ziyaret #9 yönetici incelemesi için gönderilmiş durumda bırakıldı. Analiz, altı açıkça sentetik Ekim ziyaretinin gerçek rapor motoru çıktısıdır; canlı müşteri faaliyeti değildir.

## Görsel dizini

| Dosya | İçerik |
|---|---|
| [01-giris.png](01-giris.png) | Türkçe giriş ekranı |
| [02-musteri-genel-bakis.png](02-musteri-genel-bakis.png) | Müşteri genel bakışı ve incelemedeki talep |
| [03-musteri-talepler.png](03-musteri-talepler.png) | Ek bilgi bekleyen müşteri talebi |
| [04-musteri-talep-ayrinti.png](04-musteri-talep-ayrinti.png) | Müşteri · servis talebi ayrıntıları ve sürümlü değerlendirme |
| [05-yonetici-genel-bakis.png](05-yonetici-genel-bakis.png) | Servis yöneticisi operasyon özeti |
| [06-rezervasyonlar.png](06-rezervasyonlar.png) | Rezervasyon sonuçları · mevcut servis kayıtları |
| [07-planlama-istisnalari.png](07-planlama-istisnalari.png) | Uygun uzman bulunamayan iş emri · planlama istisnası |
| [08-planlama-panosu.png](08-planlama-panosu.png) | Seçili iş emri planlaması ve gerçek atama geçmişi |
| [09-teknisyen-yeterlilikler.png](09-teknisyen-yeterlilikler.png) | Teknisyenin doğrulanmış becerileri ve sertifikaları |
| [10-kullanici-yonetimi.png](10-kullanici-yonetimi.png) | Dört rolün kullanıcı ve hesap yönetimi |
| [12-cp-sat-karsilastirma.png](12-cp-sat-karsilastirma.png) | Gerçek CP-SAT optimizasyonu · yöntem karşılaştırması ve beceri elemesi |
| [13-cp-sat-atamalar.png](13-cp-sat-atamalar.png) | Gerçek CP-SAT · teknisyen önerileri ve uygunluk gerekçesi |
| [14-yonetici-talep-inceleme.png](14-yonetici-talep-inceleme.png) | Servis talebi · yönetici inceleme ve karar alanı |
| [16-teknisyen-ziyaret.png](16-teknisyen-ziyaret.png) | Teknisyen · atanan ziyaretin takibi ve doğrulanmış servis durumu |
| [17-teknisyen-kanit.png](17-teknisyen-kanit.png) | Teknisyen · özel kanıt dosyası ve gönderilen teknik bulgular |
| [18-yonetici-dogrulama.png](18-yonetici-dogrulama.png) | Yönetici · servis bulguları ve doğrulama kararı |
| [20-analiz-genel.png](20-analiz-genel.png) | Gerçek servis kayıtlarından hesaplanan teknisyen analizi |
| [21-rapor-kanit-gecmisi.png](21-rapor-kanit-gecmisi.png) | Analiz kanıtları, destek sayıları ve değişmez rapor geçmişi |
| [22-musteri-talep-formu.png](22-musteri-talep-formu.png) | Müşteri · doldurulmuş servis talebi formu · üst bölüm |
| [23-musteri-talep-degerlendirme.png](23-musteri-talep-degerlendirme.png) | Müşteri · iletişim, tercih edilen aralık ve makine değerlendirmesi |

## Kullanım ve sınırlar

Uzun ekranların devamları ayrı, aynı boyutlu kadrajlardır: talep formu 22–23, CP-SAT 12–13, analiz 20–21. Teknik kimlikler ve değişmez politika sürümleri uygulamadaki biçimiyle korunur. Görseller yeniden boyutlandırılmadı, birleştirilmedi; DOM/CSS değiştirilmedi. Rapor yerleşiminde kaynak PNG oranını koruyun; uzun sayfayı tek kareye küçültmeyin. Yeni kullanıcı formu ve iki eksik/tekrarlı ziyaret kadrajı pakete alınmadı.

Bu paket yalnızca izole ekran görüntüsü ve kalite kanıtıdır; tam test/benchmark ya da canlı veri doğrulaması yeniden çalıştırılmadı. Gizli anahtarlar, parolalar, oturum dosyaları ve DB arşivi pakete dahil değildir. ZIP, Git dışında aynı 20 PNG ve iki manifest dosyasını içerir.
