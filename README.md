# WorkBalance AI

**Akıllı saha servis yönetimi, kısıt tabanlı iş gücü planlama ve kanıta dayalı servis analizi.**

WorkBalance AI; servis talebinin oluşturulmasından teknisyen atamasına, saha ziyaretinden yönetici doğrulamasına kadar tüm servis sürecini tek bir uygulamada yönetir. Teknisyen yeterliliklerini, çalışma takvimlerini, müşteri randevu aralıklarını ve tahmini seyahat sürelerini birlikte değerlendirerek uygulanabilir atamalar üretir.

Proje, Türkçe ve mobil ekranlara uyumlu bir arayüz ile rol tabanlı erişim sunar. Demo hesapları ve operasyon kayıtları sentetiktir.

[Proje raporu (PDF)](docs/220303044-ismailtatli-workbalanceai.pdf) · [Teknik dokümantasyon](docs/final/README.md) · [Doğrulama kayıtları](docs/final/04-verification.md)

## Temel Özellikler

- **Servis talebi yönetimi:** Makine modeline özgü sürümlü formlar, taslak kaydı, ek bilgi talebi, yeniden gönderim ve kabul/ret süreci.
- **İş emri takibi:** Önceliklendirme, randevu aralığı, durum geçişleri ve talep geçmişi üzerinden izlenebilir operasyon yönetimi.
- **Akıllı atama:** Beceri düzeyi, sertifika geçerliliği, çalışma saatleri, izinler, tatiller, gece vardiyaları ve seyahat sürelerini dikkate alan CP-SAT optimizasyonu.
- **Güvenli planlama:** Çakışma kontrolleri, güncel uygunluğun yeniden doğrulanması, kaynak değişikliği sonrası inceleme ve güvenli yeniden atama.
- **Saha ziyareti yönetimi:** Yolculuk, varış, kontrol listesi, servis sonucu, düzeltme, yönetici doğrulaması ve takip ziyareti.
- **Servis kanıtları:** Yetkili erişimle sunulan JPEG, PNG ve PDF ekleri; metin açıklamaları ve değişmez servis geçmişi.
- **Açıklanabilir analiz:** Doğrulanmış servis kayıtlarına dayanan metrikler, veri yeterliliği kontrolleri ve sürümlü JSON/CSV rapor çıktıları.
- **Kullanıcı ve erişim yönetimi:** Dört kullanıcı rolü, hesap etkinleştirme/pasifleştirme, ekip kapsamı ve özel rapor yetkileri.

## Kullanıcı Rolleri

| Rol | Sorumluluklar |
| --- | --- |
| Sistem yöneticisi | Kullanıcıları, rolleri, makine kataloğunu, form şablonlarını ve rapor erişim yetkilerini yönetir. |
| Servis yöneticisi | Talepleri değerlendirir, iş emirlerini planlar, atamaları inceler ve servis sonuçlarını doğrular. |
| Teknisyen | Kendisine atanmış ziyaretleri takip eder, servis işlemlerini ve kanıtlarını kaydeder. |
| Müşteri | Kendi makineleri için talep oluşturur, talep durumunu izler ve servis sonrası geri bildirim verir. |

Erişim kontrolleri API katmanında uygulanır. Müşteri sahipliği, teknisyen ataması ve yönetici ekip kapsamı denetlenir. Sistem yöneticisi rolü, özel teknisyen raporlarını okumak için kendiliğinden yetki sağlamaz.

## Servis İş Akışı

1. Müşteri, ilgili makine için servis talebini hazırlar ve gönderir.
2. Servis yöneticisi talebi inceler; ek bilgi ister, reddeder veya kabul ederek iş emri oluşturur.
3. Planlama motoru uygun teknisyenleri ve zaman aralıklarını değerlendirir. Uygun atama rezervasyona dönüştürülür; uygun çözüm bulunamazsa gerekçeli planlama istisnası kaydedilir.
4. Teknisyen ziyareti yürütür; kontrol listesini, servis sonucunu ve gerekli kanıtları gönderir.
5. Servis yöneticisi sonucu doğrular veya düzeltme ister. Çözümlenen iş kapanır; çözümlenemeyen iş için takip ziyareti planlanabilir.
6. Doğrulanmış kayıtlar, erişim yetkileri ve veri yeterliliği kuralları çerçevesinde raporlamaya dahil edilir.

## Planlama ve Analiz Yaklaşımı

Planlama motoru, Google OR-Tools CP-SAT kullanır. Önce öncelik ağırlıklı iş kapsamını artırmayı, ardından tahmini seyahat süresi ve mevcut günlük servis yükünden oluşan maliyeti azaltmayı hedefler. Eşit sonuçlar belirlenmiş bir sıralamayla çözülür.

CP-SAT; ilk uygun atama, en yakın uygun teknisyen ve en erken uygun zaman yaklaşımlarıyla aynı uygunluk kuralları altında karşılaştırılır. Çözücü aşamaları optimum sonucu kanıtlayamazsa bağımsız uygunluk kontrolünden geçen deterministik yedek yaklaşım kullanılır. Rezervasyon sırasında kısıtlar yeniden doğrulanır.

Analizler; formül sürümü, kaynak kayıtları, pay/payda ve raporlama dönemiyle birlikte sunulur. Yetersiz veriyle metrik üretilmez. Uygulama tek bir toplam çalışan puanı üretmez; AI kapsamı kısıt tabanlı optimizasyondur ve harici bir büyük dil modeli entegrasyonu içermez.

## Teknoloji Yığını

| Katman | Teknolojiler |
| --- | --- |
| Arayüz | React, TypeScript, Vite |
| API | Python, FastAPI, Pydantic |
| Veri katmanı | PostgreSQL, SQLAlchemy, Alembic |
| Optimizasyon | Google OR-Tools CP-SAT |
| Kimlik doğrulama | Argon2id, veritabanı destekli oturumlar, HttpOnly çerezler, CSRF koruması |
| Test | pytest, Vitest, Testing Library, Playwright |
| Yerel çalıştırma | Docker Compose, Nginx |

## Hızlı Başlangıç

Docker Engine ve Docker Compose gereklidir. Komutları proje kök dizininde çalıştırın:

```sh
git clone https://github.com/ismailtatli/WorkBalance-AI.git
cd WorkBalance-AI
cp .env.example .env
docker compose up --build -d
docker compose exec -e DEMO_PASSWORD='Synthetic-Demo-2026!' backend python -m app.seed_demo_tr
```

Veritabanı migration'ları backend başlatılırken uygulanır. Demo verileri son komutla açıkça oluşturulur; tekrar çalıştırma mevcut parola, değerlendirme ve operasyon geçmişini korur.

| Servis | Adres |
| --- | --- |
| Web uygulaması | <http://localhost:8080> |
| Etkileşimli API dokümantasyonu | <http://localhost:8000/docs> |
| API sağlık kontrolü | <http://localhost:8000/api/health> |
| Yerel PostgreSQL bağlantısı | `localhost:5433` |

### Demo Hesapları

Aşağıdaki hesaplar yalnızca yerel gösterim içindir. Parola, ilk demo veri oluşturma işleminde verilen `DEMO_PASSWORD` değeridir; yukarıdaki örnekte `Synthetic-Demo-2026!` kullanılır.

| Rol | E-posta |
| --- | --- |
| Sistem yöneticisi | `admin@workbalance.test` |
| Servis yöneticisi | `manager@workbalance.test` |
| Teknisyen | `technician@workbalance.test` |

Müşteri hesapları da demo veri oluşturma işlemiyle hazırlanır. Müşteri rolü için kullanılacak hesabı sistem yöneticisi olarak kullanıcı yönetimi ekranında görebilirsiniz.

Servisleri durdurmak için:

```sh
docker compose --profile test --profile benchmark down
```

Bu komut kalıcı uygulama veritabanı ve servis kanıtı birimlerini silmez.

## Yerel Geliştirme

Python 3.12, Node.js 22+ ve Docker Compose önerilir. Proje kökünde bağımlılıkları kurup veritabanını başlatın:

```sh
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
npm --prefix frontend ci
docker compose up -d --wait db
```

Backend için bir terminalde:

```sh
cd backend
../.venv/bin/alembic upgrade head
DEMO_PASSWORD='Synthetic-Demo-2026!' ../.venv/bin/python -m app.seed_demo_tr
../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Arayüz için ayrı bir terminalde:

```sh
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

Uygulama <http://localhost:5173> adresinden açılır. Vite, `/api` isteklerini backend'e yönlendirir. Docker ile başlatılan backend zaten `8000` portunu kullanıyorsa yerel backend'i başlatmadan önce durdurun.

Docker Compose `.env` dosyasını okur; doğrudan çalıştırılan Python komutları ortam değişkenlerini kullanır. Varsayılan veritabanı ayarlarını değiştirirseniz yerel komutlar için `DATABASE_URL` değerini de tanımlayın.

## Test ve Doğrulama

Testler uygulama veritabanından ayrı bir PostgreSQL veritabanı kullanır. `workbalance_test`, `5434` portunda; benchmark veritabanı `5435` portunda çalışır. Test hazırlığı test verilerini temizlediğinden `TEST_DATABASE_URL` yalnızca ayrılmış test veritabanını göstermelidir.

Yerel geliştirme bağımlılıkları kurulduktan sonra Playwright tarayıcısını frontend üzerinden kurun ve testleri sırayla çalıştırın:

```sh
cd frontend
npx playwright install chromium
cd ..
make test
```

`make test`; izole veritabanlarını başlatır, backend testlerini, frontend derlemesini ve birim testlerini, ardından masaüstü ve mobil görünümde Chromium senaryolarını çalıştırır. Backend ve tarayıcı testleri aynı test veritabanını kullandığı için paralel yürütülmemelidir.

Planlama yaklaşımlarını karşılaştırmak için:

```sh
make benchmark
```

Sonuçlar `docs/benchmarks/` altında JSON ve CSV olarak üretilir. Kayıtlı test sonuçları, çalıştırıldıkları sürüm ve ortam için geçerlidir; ayrıntılar [doğrulama dokümanında](docs/final/04-verification.md) yer alır.

## Depo Yapısı

```text
WorkBalance-AI/
├── backend/          # API, veri modelleri, migration'lar, planlama ve testler
├── frontend/         # React arayüzü, birim testleri ve tarayıcı senaryoları
├── deployment/       # Kontrollü yerel başlatma araçları
├── docs/             # Proje raporu, teknik dokümanlar ve doğrulama kayıtları
├── compose.yaml      # Uygulama, test ve benchmark servisleri
├── Makefile          # Geliştirme ve doğrulama komutları
└── .env.example      # Örnek yerel ortam ayarları
```

Kaynak kodlar, testler, bağımlılık tanımları ve kurulum dosyaları depoda bulunur. Kurulu bağımlılıklar, yerel veriler, özel ortam dosyaları ve derleme çıktıları `.gitignore` kapsamındadır.

## Dokümantasyon

- [Proje raporu (PDF)](docs/220303044-ismailtatli-workbalanceai.pdf)
- [Gereksinimler ve uygulama kapsamı](docs/final/01-requirements.md)
- [Sistem mimarisi ve veri ilişkileri](docs/final/02-architecture.md)
- [Servis iş akışları ve CP-SAT yaklaşımı](docs/final/03-workflows-and-cp-sat.md)
- [Test, benchmark ve güvenlik doğrulamaları](docs/final/04-verification.md)
- [Yerel dağıtım ve veri kurtarma](docs/final/05-delivery-and-recovery.md)

## Kapsam ve Çalıştırma Sınırları

Planlama, iki iş tarihinden oluşan bir ufukta, 15 dakikalık başlangıç aralıkları ve en fazla 10 iş içeren açık gruplarla çalışır. Seyahat süreleri sentetik, sürümlü ve yönlü bir matristen alınır; gerçek zamanlı trafik veya GPS verisi kullanılmaz. Kaynak değişiklikleri yönetici incelemesine yansır; sürekli çalışan otomatik yeniden planlama veya bildirim servisi bulunmaz.

Depodaki Compose yapılandırması yerel geliştirme ve akademik gösterim içindir. İnternete açık bir uygulama dağıtımı için HTTPS, güvenli çerezler, ortama özgü gizli değerler, demo dışı hesap yönetimi, harici yedekleme ve merkezi izleme ayrıca yapılandırılmalıdır. PostgreSQL verileri ile özel servis kanıtları birlikte yedeklenmeli ve geri yükleme süreci doğrulanmalıdır.
