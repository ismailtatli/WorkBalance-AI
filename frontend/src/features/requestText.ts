const labels: Record<string, string> = {
  DRAFT: 'Taslak', SUBMITTED: 'İnceleme bekliyor', NEEDS_INFORMATION: 'Ek bilgi bekleniyor', ACCEPTED: 'Kabul edildi', REJECTED: 'Reddedildi',
  REPAIR: 'Arıza onarımı', MAINTENANCE: 'Bakım', INSPECTION: 'Kontrol', LOW: 'Düşük', NORMAL: 'Normal', HIGH: 'Yüksek', CRITICAL: 'Kritik',
  REQUEST_DRAFT_CREATED: 'Taslak oluşturuldu', REQUEST_UPDATED: 'Talep düzenlendi', REQUEST_SUBMITTED: 'Talep gönderildi',
  REQUEST_RESUBMITTED: 'Talep yeniden gönderildi', REQUEST_NEEDS_INFORMATION: 'Ek bilgi istendi', REQUEST_ACCEPTED: 'Talep kabul edildi', REQUEST_REJECTED: 'Talep reddedildi', WORK_ORDER_CREATED: 'İş emri oluşturuldu',
  OPEN: 'Açık', ON_HOLD: 'Beklemede', CANCELLED: 'İptal edildi', SCHEDULED: 'Planlandı', IN_SERVICE: 'Serviste', AWAITING_REVIEW: 'İnceleme bekliyor', CLOSED: 'Kapandı', FOLLOW_UP_REQUIRED: 'Takip gerekiyor',
  WORK_ORDER_STATUS_CHANGED: 'İş emri durumu değişti', TRAVELING: 'Yolda', ON_SITE: 'Tesiste', VERIFIED: 'Doğrulandı', RETURNED: 'Düzeltme bekliyor', COMPLETED: 'Tamamlandı', RESOLVED: 'Çözüldü', UNRESOLVED: 'Çözülemedi',
};
export const requestLabel = (value: string) => labels[value] || value;
export function requestError(error: unknown) {
  const message = (error as Error).message;
  if (message.startsWith('This local time')) return 'Seçilen saat, saat dilimi geçişi nedeniyle geçersiz veya belirsiz. Başka bir saat seçin.';
  if (message === 'Sign in to continue.') return 'Oturumunuz sona erdi. Yeniden giriş yapın.';
  if (message === 'Record not found.') return 'Kayıt bulunamadı veya bu kayda erişiminiz yok.';
  if (message === 'No active service template is available for this machine.') return 'Bu makine için etkin bir servis formu yok.';
  if (message === 'Invalid CSRF token.') return 'Oturum doğrulanamadı. Sayfayı yenileyip yeniden deneyin.';
  if (message === 'Account is inactive.') return 'Hesap etkin değil. Yöneticinize başvurun.';
  if (message === 'Invalid IANA timezone.') return 'Geçerli bir IANA saat dilimi girin.';
  if (message === 'Cancel or reassign the confirmed booking before recording leave that overlaps service or travel.') return 'Servis veya yol süresiyle çakışan izni kaydetmeden önce onaylı rezervasyonu iptal edin veya güvenli biçimde yeniden atayın.';
  if (error instanceof TypeError) return 'Bağlantı kurulamadı. Yeniden deneyin.';
  return message.replace(/^STALE_VERSION:\s*/, '');
}
export const requestTime = (value: string | null, timezone = 'Europe/Istanbul') => value
  ? new Intl.DateTimeFormat('tr-TR', {timeZone: timezone, dateStyle: 'medium', timeStyle: 'short'}).format(new Date(value)) : 'Belirtilmedi';
