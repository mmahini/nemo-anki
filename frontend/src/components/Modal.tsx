import { useEffect, useRef, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

/**
 * Centred dialog on desktop, bottom sheet on phones (one component, switched in
 * CSS at 640px — see `.modal*` in styles.css).
 *
 * Closes on backdrop click and Escape; while open the page behind it can't
 * scroll, which is what makes the mobile sheet feel native. Focus moves to the
 * panel so the Escape handler and screen readers both land in the right place.
 */
export default function Modal({
  title,
  onClose,
  children,
  footer,
  labelledBy = "modal-title",
}: {
  title: ReactNode;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
  labelledBy?: string;
}) {
  const { t } = useTranslation();
  const panel = useRef<HTMLDivElement>(null);
  // Callers pass a new onClose on every render; reading it from a ref keeps the
  // effect below from re-running and pulling focus out of a field mid-typing.
  const close = useRef(onClose);
  close.current = onClose;

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") close.current();
      if (e.key !== "Tab" || !panel.current) return;
      // Keep Tab inside the dialog: the page behind it is out of reach.
      const items = [
        ...panel.current.querySelectorAll<HTMLElement>("a[href], button, input, select, textarea, [tabindex='0']"),
      ].filter((el) => !(el as HTMLButtonElement).disabled && el.offsetParent !== null);
      if (!items.length) return;
      const at = items.indexOf(document.activeElement as HTMLElement);
      const next = e.shiftKey ? (at <= 0 ? items.length - 1 : -1) : at === items.length - 1 ? 0 : -1;
      if (next >= 0) {
        e.preventDefault();
        items[next].focus();
      }
    }
    document.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    // An autoFocus field inside already has focus — leave it there.
    if (!panel.current?.contains(document.activeElement)) panel.current?.focus();
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
  }, []);

  return (
    <div className="modal" onClick={onClose}>
      <div
        className="modal__panel"
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        tabIndex={-1}
        ref={panel}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Drag affordance — visible only in the mobile sheet layout. */}
        <span className="modal__grip" aria-hidden />
        <div className="modal__head">
          <h2 className="modal__title" id={labelledBy}>{title}</h2>
          <button
            className="modal__close"
            onClick={onClose}
            aria-label={t("common.close")}
          >
            ✕
          </button>
        </div>
        <div className="modal__body">{children}</div>
        {footer && <div className="modal__foot">{footer}</div>}
      </div>
    </div>
  );
}
