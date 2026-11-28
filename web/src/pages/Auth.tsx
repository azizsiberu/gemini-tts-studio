import * as Dialog from "@radix-ui/react-dialog";
import { ArrowRight, Eye, EyeOff, Lock, Mail, ShieldCheck, Sparkles, User, X } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useState, type FormEvent } from "react";
import { ApiRequestError } from "../lib/api";
import { useAuth } from "../lib/auth";

export function AuthCard({
  initialMode = "login",
  onSuccess,
  compact = false,
}: {
  initialMode?: "login" | "register";
  onSuccess?: () => void;
  compact?: boolean;
}) {
  const { login, register, hasUsers, registrationOpen, privateMode } = useAuth();
  const resolvedInitial: "login" | "register" = !hasUsers
    ? "register"
    : !registrationOpen
      ? "login"
      : initialMode;
  const [mode, setMode] = useState<"login" | "register">(resolvedInitial);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setMode(!hasUsers ? "register" : !registrationOpen ? "login" : initialMode);
    setError(null);
  }, [initialMode, hasUsers, registrationOpen]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (mode === "register") {
        await register(name, email, password);
      } else {
        await login(email, password);
      }
      onSuccess?.();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Gagal memproses autentikasi.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={`f-card relative overflow-hidden ${compact ? "p-6" : "p-7 sm:p-8"}`}>
      <div
        className="pointer-events-none absolute -top-24 left-1/2 h-44 w-72 -translate-x-1/2 rounded-full opacity-40 blur-3xl"
        style={{ background: "radial-gradient(circle, var(--accent), transparent 70%)" }}
        aria-hidden
      />

      <div className="relative">
        <div className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface2 px-2.5 py-1 text-[11px] font-medium text-muted">
          {!registrationOpen ? (
            <Lock size={12} className="text-accent" />
          ) : (
            <Sparkles size={12} className="text-accent" />
          )}
          <span>
            {!hasUsers
              ? "Setup Akun Pemilik"
              : !registrationOpen
                ? "Akses Terkunci Khusus Pemilik"
                : mode === "register"
                  ? "Ruang Produksi Pribadi"
                  : "Sesi Terenkripsi"}
          </span>
        </div>

        <h1 className="mt-4 text-[24px] font-semibold leading-tight tracking-[-0.03em] text-ink">
          {!hasUsers
            ? "Klaim ruang kerja Swara."
            : mode === "login"
              ? "Masuk ke meja produksi."
              : "Buka ruang kerjamu di Swara."}
        </h1>
        <p className="mt-2 small text-muted">
          {!hasUsers
            ? "Buat satu akun Admin utama. Setelah akun ini terbuat, pendaftaran otomatis ditutup untuk orang lain."
            : !registrationOpen && privateMode
              ? "Aplikasi ini dikunci dalam mode pribadi. Hanya pemilik akun yang bisa masuk dan memakai studio."
              : mode === "login"
                ? "Lanjutkan take suara, pantau sisa kuota harian, dan kelola kunci API pribadimu."
                : "Satu akun langsung mendapat kunci studio otomatis—kunci Gemini tetap aman di server."}
        </p>

        {/* Framer-style segmented mode toggle (only shown when public registration is open) */}
        {registrationOpen && hasUsers ? (
          <div className="mt-5 grid grid-cols-2 rounded-xl border border-line bg-surface2 p-1" role="tablist">
            {(
              [
                ["login", "Masuk"],
                ["register", "Daftar Akun"],
              ] as const
            ).map(([id, label]) => {
              const active = mode === id;
              return (
                <button
                  key={id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => {
                    setMode(id);
                    setError(null);
                  }}
                  className={`relative h-9 rounded-lg text-[13px] font-medium transition-colors ${
                    active ? "text-ink" : "text-muted hover:text-ink"
                  }`}
                >
                  {active ? (
                    <motion.span
                      layoutId="auth-tab-pill"
                      transition={{ type: "spring", stiffness: 420, damping: 32 }}
                      className="absolute inset-0 rounded-lg border border-lineStrong bg-surface shadow-sm"
                    />
                  ) : null}
                  <span className="relative z-10">{label}</span>
                </button>
              );
            })}
          </div>
        ) : null}

        {mode === "register" && !hasUsers ? (
          <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-accentBorder bg-accentSoft px-3.5 py-2.5 small">
            <ShieldCheck size={16} className="mt-0.5 shrink-0 text-accent" />
            <p className="text-ink">
              Belum ada akun di server ini. Pendaftar pertama otomatis menjadi{" "}
              <span className="font-semibold">Admin Ruang Kontrol</span>.
            </p>
          </div>
        ) : null}

        <form className="mt-5 space-y-3.5" onSubmit={(event) => void submit(event)}>
          {mode === "register" ? (
            <label className="block">
              <span className="mb-1.5 block text-[12px] font-medium text-muted">Nama Tampilan</span>
              <div className="relative">
                <User size={15} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-muted" />
                <input
                  className="f-input h-11 w-full pl-10 pr-3.5 text-[14px]"
                  type="text"
                  required
                  minLength={2}
                  maxLength={80}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="cth. Raka Pratama"
                  autoComplete="name"
                />
              </div>
            </label>
          ) : null}

          <label className="block">
            <span className="mb-1.5 block text-[12px] font-medium text-muted">Alamat Email</span>
            <div className="relative">
              <Mail size={15} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-muted" />
              <input
                className="f-input h-11 w-full pl-10 pr-3.5 text-[14px]"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="nama@studio.id"
                autoComplete="email"
              />
            </div>
          </label>

          <label className="block">
            <span className="mb-1.5 block text-[12px] font-medium text-muted">Kata Sandi</span>
            <div className="relative">
              <Lock size={15} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-muted" />
              <input
                className="f-input h-11 w-full pl-10 pr-11 text-[14px]"
                type={showPw ? "text" : "password"}
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={mode === "register" ? "Minimal 8 karakter" : "••••••••"}
                autoComplete={mode === "register" ? "new-password" : "current-password"}
              />
              <button
                type="button"
                onClick={() => setShowPw((v) => !v)}
                className="absolute right-2 top-1/2 grid h-8 w-8 -translate-y-1/2 place-items-center rounded-lg text-muted hover:text-ink"
                aria-label={showPw ? "Sembunyikan sandi" : "Tampilkan sandi"}
              >
                {showPw ? <EyeOff size={15} /> : <Eye size={15} />}
              </button>
            </div>
          </label>

          {error ? (
            <p className="rounded-xl border border-danger/30 bg-danger/10 px-3.5 py-2.5 small text-danger" role="alert">
              {error}
            </p>
          ) : null}

          <button
            type="submit"
            disabled={busy}
            className="btn-primary mt-2 flex h-11 w-full items-center justify-center gap-2 text-[14px] disabled:opacity-60"
          >
            <span>
              {busy
                ? mode === "register"
                  ? "Menyiapkan ruang kerja…"
                  : "Memverifikasi…"
                : mode === "register"
                  ? "Buat Akun & Masuk"
                  : "Masuk ke Studio"}
            </span>
            {!busy ? <ArrowRight size={15} /> : null}
          </button>
        </form>
      </div>
    </div>
  );
}

export function AuthPage({
  initialMode = "login",
  go,
}: {
  initialMode?: "login" | "register";
  go: (href: string) => void;
}) {
  return (
    <main className="mx-auto flex min-h-[calc(100vh-72px)] max-w-md flex-col justify-center px-4 py-12">
      <AuthCard initialMode={initialMode} onSuccess={() => go("/")} />
    </main>
  );
}

export function AuthModal() {
  const { modalOpen, modalMode, closeAuth } = useAuth();
  return (
    <Dialog.Root open={modalOpen} onOpenChange={(open) => (!open ? closeAuth() : undefined)}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/65 backdrop-blur-md" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[min(440px,calc(100%-2rem))] -translate-x-1/2 -translate-y-1/2 outline-none">
          <Dialog.Title className="sr-only">Autentikasi Swara</Dialog.Title>
          <Dialog.Description className="sr-only">Masuk atau buat akun baru di Swara.</Dialog.Description>
          <div className="relative">
            <Dialog.Close asChild>
              <button
                className="absolute right-4 top-4 z-20 grid h-8 w-8 place-items-center rounded-full border border-line bg-surface2 text-muted hover:border-lineStrong hover:text-ink"
                aria-label="Tutup dialog"
              >
                <X size={15} />
              </button>
            </Dialog.Close>
            <AuthCard initialMode={modalMode} onSuccess={closeAuth} compact />
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
