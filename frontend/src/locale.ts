import catalog from './tr.json';

const labels: Record<string, string> = catalog.labels;
const texts: Record<string, string> = catalog.text;
const errors: Record<string, string> = catalog.errors;
export const number = (value: number, digits = 2) => Number.isFinite(value) ? new Intl.NumberFormat('tr-TR', {maximumFractionDigits: digits}).format(value) : '—';
export const percentage = (value: number) => new Intl.NumberFormat('tr-TR', {style: 'percent', maximumFractionDigits: 2}).format(value / 100);
export const date = (value: string) => new Intl.DateTimeFormat('tr-TR', {timeZone: 'UTC', dateStyle: 'short'}).format(new Date(value));
// Known published labels only. Free-text notes, answers and identifiers stay intact.
export function text(value: string): string {
  if (texts[value]) return texts[value];
  if (value.endsWith(' *')) return text(value.slice(0, -2)) + ' *';
  if (value.endsWith(' · Demo TR')) return text(value.slice(0, -10)) + ' · Sentetik';
  const skill = value.match(/^(.*) service competency #(\d+)$/);
  return skill ? `${skill[1]} servis yetkinliği #${skill[2]}` : value;
}
export function label(value: string | null | undefined): string {
  if (!value) return 'Belirtilmedi';
  if (labels[value]) return labels[value];
  for (const [prefix, title] of [['VISIT_', 'Ziyaret'], ['WORK_ORDER_', 'İş emri']] as const)
    if (value.startsWith(prefix) && labels[value.slice(prefix.length)]) return `${title}: ${labels[value.slice(prefix.length)]}`;
  return text(value);
}
export function errorText(value: string) {
  if (/Failed to fetch|NetworkError|Load failed|Network request failed/.test(value))
    return 'Sunucuya bağlanılamadı. Bağlantınızı kontrol edip yeniden deneyin.';
  return errors[value] || value;
}
export function validationMessage(input: HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement) {
  const v = input.validity;
  if (v.valueMissing) return 'Bu alan zorunludur.';
  if (v.typeMismatch) return 'Geçerli bir e-posta adresi veya bağlantı girin.';
  if (v.tooShort) return `En az ${(input as HTMLInputElement).minLength} karakter girin.`;
  if (v.tooLong) return `En fazla ${(input as HTMLInputElement).maxLength} karakter girin.`;
  if (v.rangeUnderflow) return `En küçük değer: ${(input as HTMLInputElement).min}.`;
  if (v.rangeOverflow) return `En büyük değer: ${(input as HTMLInputElement).max}.`;
  if (v.stepMismatch) return 'Belirtilen aralığa uygun bir sayı girin.';
  return 'Geçerli biçimde bir değer girin.';
}
export function installValidation(target: Document) {
  const control = (e: Event) => e.target instanceof HTMLInputElement || e.target instanceof HTMLSelectElement || e.target instanceof HTMLTextAreaElement ? e.target : null;
  const invalid = (e: Event) => {const input = control(e); if (input) input.setCustomValidity(validationMessage(input));};
  const clear = (e: Event) => control(e)?.setCustomValidity('');
  target.addEventListener('invalid', invalid, true); target.addEventListener('input', clear, true); target.addEventListener('change', clear, true);
  return () => {target.removeEventListener('invalid', invalid, true); target.removeEventListener('input', clear, true); target.removeEventListener('change', clear, true);};
}
