# Dağıtım ve kurtarma teslim bilgisi

Bu sayfa mevcut kayıtları aktarır; servis başlatma veya dağıtım talimatını çalıştırma yetkisi vermez. Son yerel rollout kaydı **14.12.2026 18:37 +03**: [E08](evidence/rollout-summary.json).

| Bileşen | Kayıtlı sürüm / adres |
|---|---|
| Frontend | `workbalance-ai-frontend:stage-f64d4d1`, `sha256:554368c38f1fee4ac0da03d84658cf761999d4e2a3c15044e10e749449e8db33` |
| Backend | `workbalance-ai-backend:stage-9c33bc8`, `sha256:0e16ea7514c7a3712efc4e6041673a5979aa30f325be0a4c7c4ba598e901e28e` |
| Frontend geri dönüş | `workbalance-ai-frontend:stage-96e286b`, `sha256:86f0e02d7e3220d0ed38eec9b94ad4cb34c68a056c73e984362bcfff5919a4ee` |
| UI / sağlık | `http://127.0.0.1:8080`, `/api/health`; API sağlık `http://127.0.0.1:8000/api/health` |
| PostgreSQL | workbalance, PG16.15, sistem kimliği `7706900682057609250`, Alembic `e64a1b7c903d` |

Bunlar kaydedilmiş kimliklerdir; güncel çalışma durumu bu dokümantasyon görevinde yeniden yoklanmadı. Backend'in eski etiketli olması frontend değişikliklerini kaçırdığı anlamına gelmez; sonraki doğrulanmış değişiklikler frontend/nginx ve sürüm konfigürasyonuyla sınırlıdır.

Revizyon zinciri: `4977dcf39129 → 82d15a1e61a0 → 9a72f6d31b04 → c4a28f9d6e12 → d8e71c4a902f → e64a1b7c903d`. E04/E05 bu **mevcut beş migrasyonu** doğrular; burada yeni revizyon veya migrasyon çalıştırması yoktur.

## Güvenli işletim sırası

1. Temiz kaynak ve sürüm/image kimlikleri, loopback portları, mevcut yedek ve özel dosya izinleri doğrulanır. Sırlar terminale basılmaz.
2. [Korumalı yerel compose](../../deployment/local/compose.yaml), mevcut özel environment dosyası ve **onaylı frontend override** birlikte kullanılır. Aktif onay dosyası ve tam komut korumalı `WorkBalance-AI-Deployment-Staging/frontend-f64d4d1-l6ra2uny/ACTIVE-FRONTEND.md` kaydındadır; bu pakete sır dosyası kopyalanmaz. [Dağıtım hazırlığı](../phase7/deployment-staging.md) güvenlik kapısını açıklar.
3. Normal kök Compose/startup yolu Alembic'i otomatik çalıştırabildiğinden mevcut uygulamada gelişigüzel `docker compose up`, seed veya startup komutu kullanılmaz. Onaylı çalışma yolunda otomatik migrasyon kapalıdır. Bir sonraki sürüm için tekrar kesin revizyon/image onayı gerekir; kapı atlanmaz.
4. Yalnız yetkili bileşen güncellenir. Sağlık, Nginx varlık hash'leri, CSP/nosniff, anonim 401, loopback, log ve veri hash korunumu kontrol edilir. İş verisi yazan demo yalnız ayrı izole ortamda yapılır.
5. Frontend başarısızlığında yalnız korunmuş eski image, kendi onaylı release konfigürasyonuyla geri alınır. Backend/DB geriye indirilmez. Bu rollback image'ı hazırdır; son rollout'ta gerçekten geri dönüldüğü iddia edilmez.

## Depolama ve kurtarma

Özel kanıt volume'u `workbalance-ai_service_evidence`; backend nesne yolu `/var/lib/workbalance/evidence/objects`. Kaydedilmiş çalışma UID/GID=0:0; dizin0700/dosya0600. Yol istemciye veya herkese açık URL'ye sunulmaz. E08 anında uygulamada **0 dosya** olması işlev eksikliği değildir; dosyalı kurtarma testi E03'te üç temsilî formatla yapıldı. Backend kök dosya sistemi salt okunur; özel nesne volume'u kalıcıdır.

**Tutarlı eşlenmiş yedek:** DB ve dosya yazarlarını durdur; revizyon/sistem kimliği ve DB–dosya metadata eşleşmesini kaydet; aynı duraklatma aralığında korumalı mantıksal DB dump + özel nesneleri yeni hedefe al; SHA-256 manifestini doğrula. Canlı PGDATA normal dosya kopyasıyla alınmaz. Ayrı yeni PG16 hedefi ve ayrı nesne kökü kimliği kanıtlanmadan restore yazısı yapılmaz. [Kesin komut ve hata kontrolleri](../phase7/paired-recovery-acceptance.md), [eski fiziksel yedek geri dönüş provası](../phase7/isolated-migration-rehearsal.md) değiştirilmeden korunur.

Yeni restore'da revizyon, özgün satırlar, sıralar, FK, yetimler, e-posta çakışması ve booking çakışmaları; her nesnenin kimliği/boyutu/SHA'sı; sahiplikli indirme ve değişmez raporlar doğrulanır. Eksik/bozuk/yanlış çift başarısız sayılır. Kurtarma kaynağı doğrulanmadan canlıya geri yazılmaz; bunun için ayrıca açık yetki gerekir.

**Kayıtlı yedekler:** E03 eşlenmiş sentetik kurtarma paketi ve E04 eski revizyon fiziksel yedek provası uygulama güncelliğinin kanıtı değildir. E05 gerçek migrasyon öncesi mantıksal dump SHA `a16a5e42e91ca165ee6d338eb05fd42a9a916175c97451faba6a9b2f37acd82f`; korunmuş dizini [kaynak dökümünde](evidence/sources.json). Sonraki iş yazılarını içerdiği varsayılmaz. Yedekler Git'e alınmaz.

**Dış dağıtım öncesi:** TLS, Secure cookie politikası, demo dışı sırlar, asgari OS/DB yetkileri, izleme/olay müdahalesi, harici şifreli yedek ve ölçülmüş RPO/RTO ayrı işletim gereksinimleridir. Yerel HTTP, UID0 ve yerel geri yükleme provası bu ihtiyaçları kapatmaz. Hiçbir bulut/Internet yayını kabul edilmiş sayılmaz.
