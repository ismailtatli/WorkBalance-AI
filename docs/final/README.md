# WorkBalance AI — Akademik final teslim paketi

14 Aralık 2026 · kaynak sürümü `f64d4d1ea1842878f1da7d2c75280947e45fda84`.
Phase 7.3 ana paket mevcut kaynakları derledi; o derlemede test, tarayıcı senaryosu, veritabanı işlemi veya dağıtım çalıştırılmadı. Phase 7.3A eki, yalnız yeni izole sentetik hedefte bir gerçek CP-SAT/browser çalıştırması ve 34 odaklı doğrulama ekler; canlı uygulamaya dokunmaz. Ara rapor kaynak kimliği [kaynak dökümünde](evidence/sources.json) kayıtlıdır; telifli PDF ve özel yedekler kopyalanmadı.

1. [Gereksinim–uygulama matrisi](01-requirements.md)
2. [Mimari ve veri ilişkileri](02-architecture.md)
3. [Durum geçişleri ve CP-SAT](03-workflows-and-cp-sat.md)
4. [Test, benchmark ve güvenlik kanıtları](04-verification.md)
5. [Yerel dağıtım ve kurtarma](05-delivery-and-recovery.md)
6. [Dört rollü sunum ve rapor düzeltmeleri](06-demo-and-errata.md)
7. [Türkçe ekran galerisi ve veri kökeni](screenshots/README.md)
8. [Gerçek CP-SAT ekranı ve 34/34 doğrulama — E09](07-cp-sat-screenshot.md)

**Kanıt sınırı:** Tam regresyon Phase 7.2 sürümünde, son arayüz kontrolleri daha sonraki `f64d4d1` sürümündedir. Bu HEAD için yeni bir tam regresyon sonucu iddia edilmez. İzole gerçek API testleri, sentetik API yanıtlarıyla alınan görseller ve canlı salt okunur kontroller ayrı gösterilmiştir. Yerel kabul, internete açık üretim güvenliği sertifikası değildir.

Teslim bekleyenler: nihai akademik raporun düzenlenip PDF olarak üretilmesi, sunum slaytları ve izole ortamda canlı sunum provası. Bu paket bunların kaynak malzemesidir. Dosyaların SHA-256 değerleri [manifestte](evidence/package-sha256.json) bulunur; manifest kendi özetini içermez.
