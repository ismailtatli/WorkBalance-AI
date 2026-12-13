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
export async function api<T = Row>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const csrf =
    document.cookie
      .split("; ")
      .find((c) => c.startsWith("wb_csrf="))
      ?.split("=")[1] || "";
  const response = await fetch(`/api${path}`, {
    ...options,
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": decodeURIComponent(csrf),
      ...options.headers,
    },
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const detail = Array.isArray(data.detail)
      ? data.detail
          .map((e: Row) => `${e.loc.slice(1).join(".")}: ${e.msg}`)
          .join("; ")
      : typeof data.detail === "object" && data.detail
        ? ["RESOURCE_FEASIBILITY_CHANGED", "QUALIFICATIONS_CHANGED", "REPLANNING_CONFLICT"].includes(data.detail.reason)
          ? data.detail.message || "Kaynak uygunluğu yeniden incelenmeli."
          : `${data.detail.reason || ""}: ${data.detail.message || "Request rejected."}`
        : data.detail;
    throw new Error(detail || `Request failed (${response.status}).`);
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
export function label(value: string) {
  return value
    .toLowerCase()
    .replaceAll("_", " ")
    .replace(/^./, (c) => c.toUpperCase());
}
