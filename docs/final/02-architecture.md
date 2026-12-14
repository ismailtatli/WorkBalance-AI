# Son mimari ve veri modeli

Ara rapor §3.2–3.4 temel mimarisi korunmuştur: React/TypeScript istemci, FastAPI modüler monolit, SQLAlchemy/Alembic ve PostgreSQL 16. Aşağıdaki şemalar bu modelin son ek dosya ve kullanıcı yönetimi kapsamını gösterir; geçmiş diyagramların yerine yeni ürün tasarımı değildir.

```mermaid
flowchart LR
  U[Tarayıcı · dört rol · Türkçe] --> N[Nginx · React varlıkları]
  N -->|/api · aynı köken| A[FastAPI · oturum / RBAC / nesne kapsamı]
  A --> W[Talep / iş emri / ziyaret / denetim]
  A --> D[Uygunluk / CP-SAT / rezervasyon]
  A --> R[Kanıt tabanlı analiz / rapor]
  W --> P[(PostgreSQL 16)]
  D --> P
  R --> P
  A -->|yalnız yetkili indirme| F[(Özel kanıt dosyaları)]
```

Oturum, CSRF/köken kontrolü ve güncel etkin hesap/rol sunucuda uygulanır. UI görünürlüğü yetkilendirme sınırı değildir. Rapor okumaları da denetim kaydı üretebildiği için, salt görsel çekimler canlı oturumlarla tekrarlanmamıştır.

```mermaid
erDiagram
  CUSTOMER ||--o{ USER : kurum
  CUSTOMER ||--o{ SITE : tesis
  SITE ||--o{ INSTALLED_MACHINE : konum
  MACHINE_MODEL ||--o{ INSTALLED_MACHINE : model
  MACHINE_MODEL ||--o{ SERVICE_TEMPLATE : surum
  INSTALLED_MACHINE ||--o{ SERVICE_REQUEST : talep
  SERVICE_TEMPLATE ||--o{ SERVICE_REQUEST : sablon_anlik_goruntusu
  SERVICE_REQUEST ||--o| WORK_ORDER : tekil_kabul
  WORK_ORDER ||--o{ BOOKING : rezervasyon_tarihcesi
  TECHNICIAN_PROFILE ||--o{ BOOKING : atama
  BOOKING ||--o| SERVICE_VISIT : tekil_booking_id
  SERVICE_VISIT ||--o{ VISIT_ATTACHMENT : degismez_ek
  SERVICE_VISIT ||--o{ SERVICE_EVENT : olay
  USER ||--o{ VISIT_ATTACHMENT : yukleyen
  USER ||--o| TECHNICIAN_PROFILE : profil
  TECHNICIAN_PROFILE ||--o{ TECHNICIAN_SKILL : yeterlilik
  SKILL ||--o{ TECHNICIAN_SKILL : beceri
```

Çizim çekirdek ilişkileri gösterir; fiziksel 34 tablonun tamamı değildir. Yetkilendirme/ekip, oturum, çalışma–izin–tatil, seyahat matrisi, politika ve rapor erişim tabloları [model kaynağında](../../backend/app/models.py) yer alır. Son revizyonda 50 FK vardır (E01/E05). Tek talep için en çok bir iş emri; **tek Booking için en çok bir ServiceVisit** bulunur. Ziyaretin iş emrine yolu `ServiceVisit.booking_id → Booking.work_order_id` şeklindedir; `ServiceVisit.work_order_id` yoktur. Yeniden atama eski rezervasyon/ziyareti silmez; yeni kayıt zinciri oluşturur.

Eşzamanlılık: planlama yazıları ortak kilit sırasını, sonra ilgili satır kilitlerini kullanır; düzenleme/inceleme sürümü kilit altında denetlenir. DB rezervasyon çakışma ve tek etkin rezervasyon kuralları son güvenlik katmanıdır. Denetim, servis olayı, geri bildirim, ek dosya metadata ve rapor anlık görüntüsü korumaları tarihçeyi saklar.

Dosyalar statik web dizininde değildir. Metadata DB'de, nesneler özel kalıcı volume'dedir. DB commit belirsizliğinde tarihsel dosya silinmez; eşlenmiş kurtarma doğrulayıcısı yetim/eksik/bozuk nesneyi raporlar. Disk ve DB için dağıtık atomik işlem iddiası yoktur.
