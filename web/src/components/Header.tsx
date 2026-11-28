import { Lock, LogOut, Moon, Shield, Sun } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useTheme } from "../lib/theme";
import type { Health } from "../lib/types";

export function Header({ path, go }: { path: string; go: (href: string) => void }) {
  const { dark, toggle } = useTheme();
  const { user, usage, loading, registrationOpen, privateMode, openAuth, logout } = useAuth();
  const locked = privateMode && !user;
  const [health, setHealth] = useState<Health | null>(null);

  useEffect(() => {
    api<Health>("/api/health")
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  const linked = health?.status === "ok";
  const gemini = health?.gemini_configured || health?.gemini_mock;
  const statusLabel = !linked
    ? "Offline"
    : health?.gemini_mock
      ? "Mode Uji Nada"
      : gemini
        ? "Mesin Siap"
        : "Kunci Gemini Kosong";

  const navItems = [
    { id: "studio", href: "/", label: "Studio" },
    { id: "docs", href: "/docs", label: "API" },
    { id: "admin", href: "/admin", label: "Kontrol" },
  ];

  const initials = user
    ? user.name
        .split(" ")
        .map((w) => w[0])
        .join("")
        .slice(0, 2)
        .toUpperCase()
    : "";

  return (
    <header className="sticky top-0 z-30 px-3 pt-3 md:px-6">
      <div className="f-card-glass mx-auto flex h-14 max-w-studio items-center gap-3 rounded-2xl px-3.5 md:px-4">
        {/* Brand */}
        <button
          className="group flex items-center gap-2.5 rounded-xl px-1.5 py-1 text-left transition-opacity hover:opacity-90"
          onClick={() => go("/")}
        >
          <span className="grid h-8 w-8 place-items-center rounded-xl bg-gradient-to-br from-accent to-violet text-white shadow-glow">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden>
              <path
                d="M4 10v4M8.5 6.5v11M13 4v16M17.5 7.5v9M21 10.5v3"
                stroke="currentColor"
                strokeWidth="2.2"
                strokeLinecap="round"
              />
            </svg>
          </span>
          <span className="flex flex-col leading-none">
            <span className="text-[14px] font-semibold tracking-[-0.03em] text-ink">Swara</span>
            <span className="hidden text-[10px] font-medium text-muted sm:inline">Audio Studio ID</span>
          </span>
        </button>

        {/* Live status chip */}
        <div className="hidden items-center gap-1.5 rounded-full border border-line bg-surface2/80 px-2.5 py-1 text-[11px] font-medium text-muted lg:flex">
          <span
            className="inline-block h-1.5 w-1.5 rounded-full"
            style={{
              background: !linked ? "var(--danger)" : gemini ? "var(--success)" : "var(--warning)",
              boxShadow: linked && gemini ? "0 0 8px var(--success)" : undefined,
            }}
            aria-hidden
          />
          <span>{statusLabel}</span>
        </div>

        {/* Center Framer pill nav */}
        {!locked ? (
          <nav className="ml-auto flex items-center gap-0.5 rounded-xl border border-line bg-surface2/70 p-1 md:ml-4">
            {navItems.map((item) => {
              const active = path === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => go(item.href)}
                  aria-current={active ? "page" : undefined}
                  className={`inline-flex h-8 items-center gap-1.5 rounded-lg border px-3 text-[12.5px] font-medium transition-all ${
                    active
                      ? "border-lineStrong bg-surface text-ink shadow-sm"
                      : "border-transparent text-muted hover:text-ink"
                  }`}
                >
                  {item.id === "admin" && user?.role === "admin" ? <Shield size={11} className="text-accent" /> : null}
                  {item.label}
                </button>
              );
            })}
          </nav>
        ) : (
          <div className="ml-4 hidden items-center gap-1.5 rounded-full border border-line bg-surface2/70 px-3 py-1 text-[11.5px] text-muted sm:inline-flex">
            <Lock size={11} className="text-accent" />
            <span>Mode Pribadi</span>
          </div>
        )}

        {/* Right actions */}
        <div className="ml-auto flex items-center gap-2">
          <button
            className="grid h-9 w-9 place-items-center rounded-xl border border-line bg-surface2/70 text-muted transition-colors hover:border-lineStrong hover:text-ink"
            onClick={toggle}
            aria-label={dark ? "Beralih ke mode terang" : "Beralih ke mode gelap"}
            title={dark ? "Mode terang" : "Mode gelap"}
          >
            {dark ? <Sun size={15} strokeWidth={1.75} /> : <Moon size={15} strokeWidth={1.75} />}
          </button>

          {loading ? (
            <div className="h-9 w-24 animate-pulse rounded-xl bg-surface2" />
          ) : user ? (
            <div className="flex items-center gap-1.5">
              <button
                onClick={() => go("/account")}
                className={`flex h-9 items-center gap-2 rounded-xl border px-2.5 text-left transition-colors ${
                  path === "account"
                    ? "border-accentBorder bg-accentSoft text-ink"
                    : "border-line bg-surface2/70 hover:border-lineStrong"
                }`}
              >
                <span className="grid h-6 w-6 place-items-center rounded-lg bg-accent/20 text-[11px] font-semibold text-accent">
                  {initials}
                </span>
                <span className="hidden flex-col leading-tight sm:flex">
                  <span className="max-w-[110px] truncate text-[12px] font-medium text-ink">{user.name}</span>
                  {usage ? (
                    <span className="num text-[10px] text-muted">
                      {usage.chars_remaining.toLocaleString("id-ID")} kar
                    </span>
                  ) : null}
                </span>
              </button>
              <button
                onClick={async () => {
                  await logout();
                  go("/");
                }}
                className="grid h-9 w-9 place-items-center rounded-xl border border-line bg-surface2/70 text-muted transition-colors hover:border-danger/40 hover:text-danger"
                aria-label="Keluar dari akun"
                title="Keluar"
              >
                <LogOut size={14} strokeWidth={1.75} />
              </button>
            </div>
          ) : (
            <div className="flex items-center gap-1.5">
              {registrationOpen ? (
                <>
                  <button
                    onClick={() => openAuth("login")}
                    className="btn-ghost hidden h-9 px-3.5 text-[12.5px] sm:inline-flex sm:items-center"
                  >
                    Masuk
                  </button>
                  <button onClick={() => openAuth("register")} className="btn-primary h-9 px-3.5 text-[12.5px]">
                    Mulai
                  </button>
                </>
              ) : (
                <button onClick={() => openAuth("login")} className="btn-primary h-9 px-3.5 text-[12.5px]">
                  Masuk
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
