import { label } from "./api";
import {text, errorText} from './locale';
import {
  useEffect,
  useState,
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
      {errorText(message)}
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
      <label htmlFor={id}>{text(name)}</label>
      {isValidElement<{ id?: string }>(children)
        ? cloneElement(children, { id })
        : children}
    </div>
  );
}
/** Keeps wide operational tables navigable without adding tab stops when they fit. */
export function TableScroll({ label, children }: { label: string; children: ReactNode }) {
  const container = useRef<HTMLDivElement>(null);
  const hintId = useId();
  const [overflow, setOverflow] = useState(false);
  useEffect(() => {
    const element = container.current;
    if (!element) return;
    const measure = () => setOverflow(element.scrollWidth > element.clientWidth + 1 || element.scrollHeight > element.clientHeight + 1);
    measure();
    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(measure);
    observer?.observe(element);
    if (element.firstElementChild) observer?.observe(element.firstElementChild);
    window.addEventListener("resize", measure);
    return () => { observer?.disconnect(); window.removeEventListener("resize", measure); };
  }, [children]);
  return <div className="table-region">
    {overflow && <p id={hintId} className="table-scroll-help">Tablonun tamamını görmek için kaydırın.</p>}
    <div ref={container} className="table-scroll" role="region" aria-label={label}
      aria-describedby={overflow ? hintId : undefined} tabIndex={overflow ? 0 : undefined}>{children}</div>
  </div>;
}
export function Modal({
  title,
  close,
  children,
  size = "standard",
  description,
  locale = 'tr',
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
            <span className="eyebrow">WORKBALANCE / OPERASYONLAR</span>
            <h2>{title}</h2>
            {description && (
              <p id={descriptionId} className="modal-context">
                {description}
              </p>
            )}
          </div>
          <button
            className="icon-button"
            aria-label="Pencereyi kapat"
            onClick={close}
          >
            <X size={20} />
          </button>
        </header>
        <div
          className="modal-scroll"
          role="region"
          aria-label={`${title} içeriği`}
          tabIndex={0}
        >
          {children}
        </div>
      </section>
    </div>
  );
}
