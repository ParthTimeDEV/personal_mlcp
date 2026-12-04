import { useEffect, useRef } from "react";
import { IconClose, IconExternal } from "./icons.jsx";
import { safeUrl } from "../lib.js";

export const Badge = ({ tone = "neutral", children }) => <span className={`badge ${tone}`}>{children}</span>;

export const PageHead = ({ kicker, title, children, right }) => (
  <div className="head-row">
    <div className="page-head">
      {kicker && <div className="kicker">{kicker}</div>}
      <h1>{title}</h1>
      {children && <p>{children}</p>}
    </div>
    {right && <div className="head-actions">{right}</div>}
  </div>
);

export const SectionHead = ({ kicker, no, title, children, right }) => (
  <div className="head-row">
    <div className="section-head">
      {(no || kicker) && <div className="kicker">{no || kicker}</div>}
      <h2>{title}</h2>
      {children && <p>{children}</p>}
    </div>
    {right && <div className="head-actions">{right}</div>}
  </div>
);

export const Loading = ({ children = "Loading..." }) => (
  <div className="loading" role="status"><div className="spinner" />{children}</div>
);

export const ErrorBanner = ({ error }) => (
  <div className="banner error" role="alert">
    {error?.message || String(error)}
    {error?.detail && <div className="detail">{error.detail}</div>}
  </div>
);

export const Empty = ({ children }) => <div className="empty">{children}</div>;

export const StatTile = ({ label, value, note }) => (
  <div className="stat-tile">
    <div className="label">{label}</div>
    <div className="value">{value}</div>
    {note && <div className="note">{note}</div>}
  </div>
);

export const SourceLink = ({ url, children = "Open source" }) => {
  const href = safeUrl(url);
  return href ? <a className="link" href={href} target="_blank" rel="noopener noreferrer">{children} <IconExternal /></a> : null;
};

/** Shows loading / error / content for a useAsync result. */
export function Async({ state, children, loading }) {
  if (state.loading && !state.data) return <Loading>{loading}</Loading>;
  if (state.error) return <ErrorBanner error={state.error} />;
  return children(state.data);
}

/**
 * A panel that slides in over the page, from the right (details) or the left (the menu on small screens).
 * Closes with Esc, the close button or a click on the dimmed page. Focus moves into the panel when it opens and
 * back to where it was when it closes; the page behind does not scroll while it is open.
 */
export function Drawer({ open, onClose, side = "right", title, subtitle, children, footer, label }) {
  const panel = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const before = document.activeElement;
    const onKey = (e) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    panel.current?.focus();
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
      before?.focus?.();
    };
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className={`drawer-layer ${side}`}>
      <div className="drawer-scrim" onClick={onClose} aria-hidden />
      <aside className="drawer" role="dialog" aria-modal="true" aria-label={label || title} tabIndex={-1} ref={panel}>
        {title && (
          <header className="drawer-head">
            <div style={{ minWidth: 0 }}>
              <h2>{title}</h2>
              {subtitle && <div className="drawer-sub">{subtitle}</div>}
            </div>
            <button className="icon-btn" onClick={onClose} aria-label="Close"><IconClose /></button>
          </header>
        )}
        <div className="drawer-body">{children}</div>
        {footer && <footer className="drawer-foot">{footer}</footer>}
      </aside>
    </div>
  );
}
