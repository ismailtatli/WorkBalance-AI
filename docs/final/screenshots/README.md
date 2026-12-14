# Türkçe ekran galerisi

Phase 7.3 ana galerisindeki **13 mevcut PNG**, son `f64d4d1` frontend varlıklarının masaüstü/mobil Chromium görselleridir; yeni ekran çekimi yapılmadı. Kaynak, onaylı frontend rollout sırasında alınan görsellerdir. Tüm API yanıtları sentetik okuma fixture'larıyla karşılanmıştır: **0 DB bağlantısı, 0 yazma isteği**. Bu yüzden bunlar sunum/görünüm kanıtıdır; gerçek oturum, yetkilendirme veya uçtan uca DB testi değildir. Gerçek izole API/DB iş akışı kanıtı [E01/E06](../04-verification.md) raporlarındadır.

Kişi, adres ve servis kayıtları kurgusaldır. Arayüzdeki sentetik veri bildirimi korunmuştur. Görseller kırpılmadan/değiştirilmeden kopyalandı; dosya hash'i, boyut, kaynak ve viewport [manifestte](manifest.json) bulunur. Mobil, gerçek cihaz/Safari testi değildir.

### Giriş · masaüstü

![Giriş · masaüstü](login-desktop.png)

### Giriş · mobil

![Giriş · mobil](login-mobile.png)

### Sistem yöneticisi · kullanıcı yönetimi

![Sistem yöneticisi · kullanıcı yönetimi](admin-desktop-user-form.png)

### Sistem yöneticisi · kullanıcı yönetimi · mobil

![Sistem yöneticisi · kullanıcı yönetimi · mobil](admin-mobile-user-form.png)

### Müşteri · servis talebi

![Müşteri · servis talebi](CUSTOMER-desktop-request-form.png)

### Müşteri · talep ayrıntısı · mobil

![Müşteri · talep ayrıntısı · mobil](CUSTOMER-mobile-request-detail.png)

### Servis yöneticisi · operasyon özeti

![Servis yöneticisi · operasyon özeti](SERVICE_MANAGER-desktop-overview.png)

### Servis yöneticisi · operasyon özeti · mobil

![Servis yöneticisi · operasyon özeti · mobil](SERVICE_MANAGER-mobile-overview.png)

### Servis yöneticisi · ziyaret kanıtı

![Servis yöneticisi · ziyaret kanıtı](SERVICE_MANAGER-desktop-visit-evidence.png)

### Servis yöneticisi · analiz

![Servis yöneticisi · analiz](SERVICE_MANAGER-desktop-analytics.png)

### Teknisyen · ziyaret kanıtı

![Teknisyen · ziyaret kanıtı](TECHNICIAN-desktop-visit-evidence.png)

### Teknisyen · ziyaret kanıtı · mobil

![Teknisyen · ziyaret kanıtı · mobil](TECHNICIAN-mobile-visit-evidence.png)

### Teknisyen · kendi analizleri · mobil

![Teknisyen · kendi analizleri · mobil](TECHNICIAN-mobile-analytics.png)

## Görsel sınırlar

Kaynak klasördeki iki atama ekranı yükleme anında yakalandığı için galeride kullanılmadı; güncel operasyon özeti seçildi. Bu eski seçkinin dolu CP-SAT görseli açığı aşağıdaki Phase 7.3A gerçek optimizer çekimiyle kapatıldı; önceki 13 görüntünün sentetik API kökeni değişmedi. Modalların ekran görüntüsü kaydırılabilir gövdenin yalnız görünen kısmını gösterir. Yerel HTML tarih seçicilerinde tarayıcı/OS dili nedeniyle `mm/dd/yyyy` veya ay/gün sırası görülebilir; tüm yerel kontrol yüzeyleri için yüzde yüz Türkçe iddiası yapılmaz. UI değişikliği bu görevin kapsamı dışındadır.

## Phase 7.3A · Gerçek CP-SAT sonucu (E09)

Bu **14. görsel**, yukarıdaki 13 intercepted API görselinden farklı olarak **gerçek izole PostgreSQL + gerçek API + gerçekten çalıştırılmış CP-SAT** sonucudur. Ayrı sentetik hedef, tr-TR Chromium, 1440×1700; OPTIMAL, 2 öneri, kapsam10, maliyet120dk; 34/34 eşleşme kontrolü. [İzolasyon, çıktı ve sınırlar](../07-cp-sat-screenshot.md).

![Gerçek izole CP-SAT optimizasyon sonucu](cp-sat-optimization-tr.png)
