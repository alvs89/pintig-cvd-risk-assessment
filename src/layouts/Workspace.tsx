import { useEffect, useState, type ReactNode } from "react";
import { b } from "../components/shared";
import { allowedPages } from "../state/permissions";
import { render, S } from "../state/store";
import type { Page } from "../types/domain";
const icons: Record<Page, string> = {
  Dashboard: "▦",
  "Patient Management": "♧",
  "New Risk Assessment": "♡",
  "Assessment History": "◷",
  Reports: "▤",
  "User Accounts": "♙",
  "Audit Logs": "☷",
  Maintenance: "⚙",
  Help: "?",
  About: "ⓘ",
  "My Account": "♙",
};
export function Workspace({ children }: { children: ReactNode }) {
  const user = S.user!;
  const notice = S.message;
  const noticeId = S.messageId;
  const [noticeLeaving, setNoticeLeaving] = useState(false);
  useEffect(() => {
    if (!notice) return;
    setNoticeLeaving(false);
    const fadeTimer = window.setTimeout(() => setNoticeLeaving(true), S.error ? 6200 : 4200);
    const clearTimer = window.setTimeout(() => {
      if (S.messageId !== noticeId) return;
      S.message = "";
      S.error = false;
      render();
    }, S.error ? 6500 : 4500);
    return () => {
      window.clearTimeout(fadeTimer);
      window.clearTimeout(clearTimer);
    };
  }, [noticeId, notice]);
  return (
    <div className="app">
      <aside className="sidebar">
        <div className="logo">
          <span>♥</span>PINTIG
        </div>
        <div className="brand-subtitle">
          Major Cardiovascular Risk
          <br />
          Assessment System
        </div>
        <small>WORKSPACE</small>
        {allowedPages(user.role).map((page) => (
          <button
            key={page}
            type="button"
            className={"nav-button " + (page === S.page ? "active" : "")}
            aria-current={page === S.page ? "page" : undefined}
            data-act={"nav:" + page}
          >
            {icons[page]} &nbsp; {page}
          </button>
        ))}
        <div className="userinfo">
          <div className="identity-caption">SIGNED IN AS</div>
          <div className="identity-name">{user.name}</div>
          <div className="identity-role">
            {user.role === "admin"
              ? "System Administrator"
              : "Healthcare Worker"}
          </div>
          {b("Sign out", "logout")}
        </div>
      </aside>
      <div className="appmain">
        {notice && <div className={`pintig-toast${S.error ? " is-error" : " is-success"}${noticeLeaving ? " is-leaving" : ""}`} role={S.error ? "alert" : "status"} aria-live={S.error ? "assertive" : "polite"} aria-atomic="true">
          <span>{notice}</span>
          <button type="button" aria-label="Dismiss notification" onClick={() => { S.message = ""; S.error = false; render(); }}>×</button>
        </div>}
        <header className="topbar">
          <div className="muted tiny">PINTIG / {S.page}</div>
          <div className="actions top-actions" style={{ margin: 0 }}>
            <span className="tiny">{user.name}</span>
            {b("Switch account", "switchRole")}
          </div>
        </header>
        <main className="maincontent">
          {children}
          <div
            id="pintigLiveAnnouncement"
            className="pintig-sr-only"
            role="status"
            aria-live="polite"
            aria-atomic="true"
          >
            {S.announcement}
          </div>
        </main>
        <footer className="footer">
          PINTIG • Cardiovascular Risk Assessment &amp; Decision Support
          <span className="database-mode" role="status">Persistent database: {S.databaseMode ?? "Disconnected"}</span>
        </footer>
      </div>
    </div>
  );
}
