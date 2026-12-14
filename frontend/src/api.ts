import {errorText} from './locale';
export {label} from './locale';
export type User = {
  id: number;
  name: string;
  email: string;
  role: string;
  customer_id: number | null;
};
export type Row = Record<string, any>;
export type TemplateField = {
  key: string;
  label: string;
  type: "text" | "number" | "boolean" | "select";
  required: boolean;
  options: string[];
};
export class ApiError extends Error { constructor(message: string, public status = 0) {super(message);} }
export async function responseError(response: Response, path = ''): Promise<ApiError> {
  const data = await response.json().catch(() => ({}));
  const detail = Array.isArray(data.detail)
    ? data.detail.map((e: Row) => errorText(e.msg)).join(' ')
    : typeof data.detail === 'object' && data.detail ? data.detail.message : data.detail;
  if (response.status === 401 && !['/auth/login', '/auth/me'].includes(path))
    window.dispatchEvent(new Event('wb-session-expired'));
  return new ApiError(errorText(detail || (response.status === 403 ? 'Bu işlem için erişim izniniz bulunmuyor.' : `İstek tamamlanamadı (${response.status}).`)), response.status);
}
export async function api<T = Row>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const csrf =
    document.cookie
      .split("; ")
      .find((c) => c.startsWith("wb_csrf="))
      ?.split("=")[1] || "";
  let response: Response;
  try {response = await fetch(`/api${path}`, {
    ...options,
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": decodeURIComponent(csrf),
      ...options.headers,
    },
  });} catch {throw new ApiError('Sunucuya bağlanılamadı. Bağlantınızı kontrol edip yeniden deneyin.');}
  if (!response.ok) {
    throw await responseError(response, path);
  }
  return response.status === 204 ? (undefined as T) : response.json();
}
export const send = (method: string, body: unknown): RequestInit => ({
  method,
  body: JSON.stringify(body),
});
export const sendVersioned = (method: string, body: unknown, version: number): RequestInit => {
  if (!Number.isInteger(version) || version < 0)
    throw new Error('Sürüm bilgisi eksik. Sayfayı yenileyip işlemi yeniden değerlendirin.');
  return { ...send(method, body), headers: { 'If-Match': `"${version}"` } };
};
