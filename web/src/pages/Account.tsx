import { Check, Copy, KeyRound, Plus, Shield, Trash2, UserCheck } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Toasts, type ToastItem } from "../components/Toast";
import { api, ApiRequestError } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { PersonalKey } from "../lib/types";

export function Account({ go }: { go: (href: string) => void }) {
  const { user, usage, keys, initialKey, clearInitialKey, refresh, openAuth, logout } = useAuth();
  const [keyName, setKeyName] = useState("");
  const [freshKey, setFreshKey] = useState<string | null>(initialKey);
  const [copied, setCopied] = useState(false);
  const [displayName, setDisplayName] = useState(user?.name || "");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  function toast(message: string, tone: "ok" | "danger" = "ok") {
    const id = Date.now();
    setToasts((items) => [...items, { id, message, tone }].slice(-3));
    window.setTimeout(() => setToasts((items) => items.filter((item) => item.id !== id)), 4000);
  }

  if (!user) {
    return (
      <main className="mx-auto max-w-lg px-4 py-20 text-center">
        <div className="f-card p-8">
          <p className="micro text-muted">Akses Terbatas</p>
          <h1 className="h1 mt-3">Masuk untuk melihat akunmu</h1>
          <p className="mt-3 small text-muted">
            Kelola kunci API pribadi, pantau kuota karakter harian, dan atur kata sandi di halaman ini.
          </p>
          <div className="mt-6 flex justify-center gap-3">
            <button className="btn-primary h-10 px-5 text-[13px]" onClick={() => openAuth("login")}>
              Masuk
            </button>
            <button className="btn-ghost h-10 px-5 text-[13px]" onClick={() => openAuth("register")}>
              Daftar Akun
            </button>
          </div>
        </div>
      </main>
    );
  }

  const pct = usage
    ? Math.min(100, Math.round((usage.chars_used_today / Math.max(1, usage.quota_chars_per_day)) * 100))
    : 0;

  async function createKey(event: FormEvent) {
    event.preventDefault();
    if (!keyName.trim()) return;
    setBusy(true);
    try {
      const created = await api<PersonalKey & { key: string }>("/api/auth/me/keys", {
        method: "POST",
        body: JSON.stringify({ name: keyName.trim() }),
      });
      setFreshKey(created.key);
      setKeyName("");
      await refresh();
      toast("Kunci API baru diterbitkan.");
    } catch (err) {
      toast(err instanceof ApiRequestError ? err.message : "Gagal menerbitkan kunci.", "danger");
    } finally {
      setBusy(false);
    }
  }

  async function revokeKey(id: number) {
    try {
      await api(`/api/auth/me/keys/${id}`, { method: "DELETE" });
      await refresh();
      toast("Kunci API berhasil dicabut.");
    } catch (err) {
      toast(err instanceof ApiRequestError ? err.message : "Gagal mencabut kunci.", "danger");
    }
  }

  async function saveProfile(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      const payload: Record<string, string> = {};
      if (displayName.trim() && displayName.trim() !== user?.name) {
        payload.name = displayName.trim();
      }
      if (newPassword) {
        payload.current_password = currentPassword;
        payload.new_password = newPassword;
      }
      await api("/api/auth/me", { method: "PATCH", body: JSON.stringify(payload) });
      setCurrentPassword("");
      setNewPassword("");
      await refresh();
      toast("Pengaturan akun tersimpan.");
    } catch (err) {
      toast(err instanceof ApiRequestError ? err.message : "Gagal memperbarui akun.", "danger");
    } finally {
      setBusy(false);
    }
  }

  async function copyKey(value: string) {
    await navigator.clipboard.writeText(value);
    setCopied(true);
    toast("Kunci API tersalin ke clipboard.");
    window.setTimeout(() => setCopied(false), 1600);
  }

  return (
    <main className="mx-auto max-w-studio px-4 pb-24 pt-10 md:px-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface px-3 py-1 text-[11px] font-medium text-muted">
            <UserCheck size={12} className="text-accent" />
            {user.role === "admin" ? "Admin Ruang Kerja" : "Anggota Studio"}
          </span>
          <h1 className="h1 mt-3">{user.name}</h1>
          <p className="mt-1 small text-muted">{user.email}</p>
        </div>
        <div className="flex items-center gap-2">
          {user.role === "admin" ? (
            <button className="btn-ghost inline-flex h-10 items-center gap-2 px-4 text-[13px]" onClick={() => go("/admin")}>
              <Shield size={14} className="text-accent" />
              Buka Ruang Kontrol
            </button>
          ) : null}
          <button
            className="btn-ghost h-10 px-4 text-[13px] text-danger"
            onClick={async () => {
              await logout();
              go("/");
            }}
          >
            Keluar
          </button>
        </div>
      </div>

      {/* Quota bar */}
      {usage ? (
        <section className="f-card mt-8 p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="micro text-muted">Kuota Produksi Harian</p>
              <p className="mt-1.5 text-[22px] font-semibold tracking-[-0.03em] num">
                {usage.chars_remaining.toLocaleString("id-ID")}{" "}
                <span className="text-[13px] font-normal text-muted">
                  / {usage.quota_chars_per_day.toLocaleString("id-ID")} karakter tersisa
                </span>
              </p>
            </div>
            <div className="text-right small text-muted">
              <p className="num text-ink font-medium">{usage.requests_today} render hari ini</p>
              <p>Reset otomatis 00.00 WIB</p>
            </div>
          </div>
          <div className="mt-4 h-2 w-full overflow-hidden rounded-full bg-surface2">
            <div
              className="h-full rounded-full bg-gradient-to-r from-accent to-violet transition-all duration-300"
              style={{ width: `${Math.max(2, pct)}%` }}
            />
          </div>
        </section>
      ) : null}

      <div className="mt-6 grid gap-6 lg:grid-cols-12">
        {/* Personal API Keys */}
        <section className="f-card p-6 lg:col-span-7">
          <div className="flex items-center gap-2">
            <KeyRound size={16} className="text-accent" />
            <h2 className="h2">Kunci API Pribadi</h2>
          </div>
          <p className="mt-1.5 small text-muted">
            Di browser ini, sesi akunmu sudah otomatis aktif. Buat kunci API hanya jika ingin memanggil endpoint{" "}
            <code className="mono text-ink">/api/tts</code> dari bot, script, atau aplikasi lain.
          </p>

          <form className="mt-5 flex flex-wrap gap-2" onSubmit={(e) => void createKey(e)}>
            <input
              className="f-input h-10 min-w-0 flex-1 px-3.5 text-[13px]"
              value={keyName}
              onChange={(e) => setKeyName(e.target.value)}
              placeholder="Label kunci, mis. Bot Video Harian"
              aria-label="Nama kunci baru"
            />
            <button
              type="submit"
              disabled={busy || !keyName.trim()}
              className="btn-primary inline-flex h-10 items-center gap-1.5 px-4 text-[13px] disabled:opacity-50"
            >
              <Plus size={14} />
              Terbitkan Kunci
            </button>
          </form>

          {freshKey ? (
            <div className="mt-4 rounded-xl border border-accentBorder bg-accentSoft p-4">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[12px] font-semibold text-accent">Simpan sekarang — hanya tampil satu kali</p>
                <button
                  className="text-[11px] text-muted hover:text-ink"
                  onClick={() => {
                    setFreshKey(null);
                    clearInitialKey();
                  }}
                >
                  Tutup
                </button>
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <code className="mono flex-1 break-all rounded-lg bg-surface px-3 py-2 text-ink">{freshKey}</code>
                <button
                  className="btn-ghost inline-flex h-9 items-center gap-1.5 px-3 text-[12px]"
                  onClick={() => void copyKey(freshKey)}
                >
                  {copied ? <Check size={13} className="text-ok" /> : <Copy size={13} />}
                  {copied ? "Tersalin" : "Salin"}
                </button>
              </div>
            </div>
          ) : null}

          <div className="mt-5 divide-y divide-line overflow-hidden rounded-xl border border-line">
            {keys.length === 0 ? (
              <p className="px-4 py-6 text-center small text-muted">Belum ada kunci pribadi.</p>
            ) : (
              keys.map((row) => (
                <div key={row.id} className="flex flex-wrap items-center justify-between gap-3 bg-surface2/40 px-4 py-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-medium text-ink">{row.name}</span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                          row.revoked_at
                            ? "bg-danger/15 text-danger"
                            : row.active
                              ? "bg-ok/15 text-ok"
                              : "bg-warn/15 text-warn"
                        }`}
                      >
                        {row.revoked_at ? "Dicabut" : row.active ? "Aktif" : "Nonaktif"}
                      </span>
                    </div>
                    <p className="mt-0.5 mono text-muted">
                      {row.prefix}•••• · {row.chars_used_today.toLocaleString("id-ID")} kar hari ini
                    </p>
                  </div>
                  {!row.revoked_at ? (
                    <button
                      onClick={() => void revokeKey(row.id)}
                      className="btn-ghost inline-flex h-8 items-center gap-1.5 px-3 text-[12px] text-danger"
                    >
                      <Trash2 size={13} />
                      Cabut
                    </button>
                  ) : null}
                </div>
              ))
            )}
          </div>
        </section>

        {/* Profile & Password */}
        <section className="f-card p-6 lg:col-span-5">
          <h2 className="h2">Profil & Keamanan</h2>
          <p className="mt-1.5 small text-muted">Perbarui nama tampilan atau rotasi kata sandi akunmu.</p>
          <form className="mt-5 space-y-3.5" onSubmit={(e) => void saveProfile(e)}>
            <label className="block">
              <span className="mb-1.5 block text-[12px] font-medium text-muted">Nama Tampilan</span>
              <input
                className="f-input h-10 w-full px-3.5 text-[13px]"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
              />
            </label>
            <div className="border-t border-line pt-3.5">
              <p className="micro text-muted">Ganti Kata Sandi (Opsional)</p>
            </div>
            <label className="block">
              <span className="mb-1.5 block text-[12px] font-medium text-muted">Kata Sandi Saat Ini</span>
              <input
                className="f-input h-10 w-full px-3.5 text-[13px]"
                type="password"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                autoComplete="current-password"
              />
            </label>
            <label className="block">
              <span className="mb-1.5 block text-[12px] font-medium text-muted">Kata Sandi Baru</span>
              <input
                className="f-input h-10 w-full px-3.5 text-[13px]"
                type="password"
                minLength={8}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="Minimal 8 karakter"
                autoComplete="new-password"
              />
            </label>
            <button type="submit" disabled={busy} className="btn-primary h-10 px-5 text-[13px] disabled:opacity-50">
              Simpan Perubahan
            </button>
          </form>
        </section>
      </div>
      <Toasts items={toasts} />
    </main>
  );
}
