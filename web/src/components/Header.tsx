import { Moon, Sun } from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import type { Health } from "../lib/types";
import { useTheme } from "../lib/theme";

export function Header({ health }: { health: Health | null }) {
  const { theme, toggle } = useTheme();
  const location = useLocation();
  const connected = health?.gemini_configured || health?.gemini_mock;
  const label = !health
    ? "Memeriksa server"
    : health.gemini_mock
      ? "Mode uji"
      : health.gemini_configured
        ? "Terhubung"
        : "Gemini key belum terpasang";

  return (
    <header className="sticky top-0 z-20 h-14 border-b border-line bg-bg">
      <div className="mx-auto flex h-full max-w-[1200px] items-center gap-6 px-4 md:px-6">
        <Link to="/" className="font-sans text-[15px] font-semibold tracking-tight text-ink">
          Studio Suara
        </Link>
        <p className="hidden items-center gap-2 text-small text-muted sm:flex">
          <span
            className="inline-block h-1.5 w-1.5 rounded-full"
            style={{ background: connected ? "var(--success)" : "var(--warning)" }}
            aria-hidden="true"
          />
          <span>{label}</span>
          {health?.model ? <span className="font-mono text-[12px] text-muted">{health.model}</span> : null}
        </p>
        <nav className="ml-auto flex items-center gap-1 text-small">
          <Link
            to="/panduan"
            className={`rounded-control px-3 py-2 ${location.pathname === "/panduan" ? "text-ink" : "text-muted"}`}
          >
            Panduan
          </Link>
          <Link
            to="/admin"
            className={`rounded-control px-3 py-2 ${location.pathname === "/admin" ? "text-ink" : "text-muted"}`}
          >
            Admin
          </Link>
          <button
            type="button"
            onClick={toggle}
            className="grid h-11 w-11 place-items-center rounded-control text-ink"
            aria-label={theme === "dark" ? "Ganti ke tema terang" : "Ganti ke tema gelap"}
          >
            {theme === "dark" ? <Sun size={16} strokeWidth={1.5} /> : <Moon size={16} strokeWidth={1.5} />}
          </button>
        </nav>
      </div>
    </header>
  );
}

export function Toast({ message, onClose }: { message: string | null; onClose: () => void }) {
  if (!message) return null;
  return (
    <div className="fixed bottom-4 right-4 z-40 max-w-sm rounded-panel border border-line bg-surface px-4 py-3 text-small shadow-lift" role="status" aria-live="polite">
      <div className="flex items-start gap-3">
        <p className="text-ink">{message}</p>
        <button type="button" className="text-muted" onClick={onClose} aria-label="Tutup pemberitahuan">
          Tutup
        </button>
      </div>
    </div>
  );
}
