import { label } from "./api";
import {
  useEffect,
  useRef,
  useId,
  cloneElement,
  isValidElement,
  type ReactNode,
} from "react";
import { X } from "lucide-react";
export const priorities = ["LOW", "NORMAL", "HIGH", "CRITICAL"];
export function Badge({ value }: { value: string }) {
  return (
    <span className={`badge ${value.toLowerCase()}`}>
      <i />
      {label(value)}
    </span>
  );
}
export function ErrorMessage({ message }: { message: string }) {
  return message ? (
    <div role="alert" className="error">
      {message}
    </div>
  ) : null;
}
export function Field({
  name,
  children,
}: {
  name: string;
  children: ReactNode;
}) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{name}</label>
      {isValidElement<{ id?: string }>(children)
        ? cloneElement(children, { id })
        : children}
    </div>
  );
}
export function Modal({
  title,
  close,
  children,
  size = "standard",
  description,
  locale = 'en',
}: {
  title: string;
  size?: "standard" | "wide";
  description?: string;
  locale?: 'en' | 'tr';
  close: () => void;
  children: ReactNode;
}) {
  const container = useRef<HTMLElement>(null);
  const descriptionId = useId();
  useEffect(() => {
    const previousFocus = document.activeElement as HTMLElement | null;
    const focusable = () =>
      Array.from(
        container.current?.querySelectorAll<HTMLElement>(
          'button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex="0"]',
        ) || [],
      );
    focusable()[0]?.focus();
    const listener = (e: KeyboardEvent) => {
      if (e.key === "Escape") close();
      if (e.key === "Tab") {
        const items = focusable(),
          first = items[0],
          last = items[items.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last?.focus();
        }
        if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first?.focus();
        }
      }
    };
    document.addEventListener("keydown", listener);
    const old = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", listener);
      document.body.style.overflow = old;
      previousFocus?.focus();
    };
  }, []);
  return (
    <div className="overlay" onClick={close}>
      <section
        ref={container}
        className={`modal ${size === "wide" ? "modal-wide" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-describedby={description ? descriptionId : undefined}
        aria-label={title}
        onClick={(e) => e.stopPropagation()}
      >
        <header>
          <div>
            <span className="eyebrow">WORKBALANCE / {locale === 'tr' ? 'OPERASYONLAR' : 'OPERATIONS'}</span>
            <h2>{title}</h2>
            {description && (
              <p id={descriptionId} className="modal-context">
                {description}
              </p>
            )}
          </div>
          <button
            className="icon-button"
            aria-label={locale === 'tr' ? 'Pencereyi kapat' : 'Close dialog'}
            onClick={close}
          >
            <X size={20} />
          </button>
        </header>
        <div
          className="modal-scroll"
          role="region"
          aria-label={`${title} ${locale === 'tr' ? 'içeriği' : 'content'}`}
          tabIndex={0}
        >
          {children}
        </div>
      </section>
    </div>
  );
}
