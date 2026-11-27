import { Moon, Sun } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { Health } from "../lib/types";
import { useTheme } from "../lib/theme";

export function Header({ path, go }: { path: string; go: (href: string) => void }) {
  const { dark, toggle } = useTheme();
  const [health, setHealth] = useState<Health | null>(null);

  useEffect(() => {
    api<Health>("/api/health")
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  const linked = health?.status === "ok";
  const gemini = health?.gemini_configured || health?.gemini_mock;
  const status = !linked ? "Server tidak terjangkau" : gemini ? "Terhubung" : "Gemini key belum terpasang";

  return (
    <header className="sticky top-0 z-20 h-14 border-b border-line bg-bg">
      <div className="mx-auto flex h-full max-w-studio items-center gap-6 px-4 md:px-6">
        <button className="text-[15px] font-semibold tracking-tight" onClick={() => go("/")}>
          Studio TTS
        </button>
        <p className="hidden items-center gap-2 text-[13px] text-muted sm:flex">
          <span
            className="inline-block h-1.5 w-1.5 rounded-full"
            style={{ background: linked && gemini ? "var(--success)" : "var(--warning)" }}
            aria-hidden
          />
          <span>{status}</span>
        </p>
        <nav className="ml-auto flex items-center gap-1">
          <NavButton active={path === "studio"} onClick={() => go("/")}>
            Studio
          </NavButton>
          <NavButton active={path === "docs"} onClick={() => go("/docs")}>
            Dokumen
          </NavButton>
          <NavButton active={path === "admin"} onClick={() => go("/admin")}>
            Admin
          </NavButton>
          <button
            className="ml-2 grid h-11 w-11 place-items-center rounded-ctrl border border-line"
            onClick={toggle}
            aria-label={dark ? "Ganti ke tema terang" : "Ganti ke tema gelap"}
          >
            {dark ? <Sun size={16} strokeWidth={1.5} /> : <Moon size={16} strokeWidth={1.5} />}
          </button>
        </nav>
      </div>
    </header>
  );
}

function NavButton({
  active,
  children,
  onClick,
}: {
  active: boolean;
  children: string;
  onClick: () => void;
}) {
  return (
    <button
      onClick={onClick}
      className={`h-11 rounded-ctrl px-3 text-[13px] ${active ? "text-ink" : "text-muted"}`}
      aria-current={active ? "page" : undefined}
    >
      {children}
    </button>
  );
}
