import {
  Activity,
  BookOpen,
  Check,
  Copy,
  KeyRound,
  Lock,
  Plus,
  Shield,
  Sliders,
  Trash2,
  Users,
} from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Toasts, type ToastItem } from "../components/Toast";
import { api, ApiRequestError } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { AdminMode, AdminUserRow, KeyRow, LexEntry, Preset } from "../lib/types";

type Summary = {
  today: { requests: number; tts_chars: number; script_chars: number; cost_estimate_usd: number };
  month: { requests: number; tts_chars: number; script_chars: number; cost_estimate_usd: number };
  by_day: { date: string; requests: number; tts_chars: number; cost_estimate_usd: number }[];
  currency_note: string;
};

const emptyMode = {
  id: "",
  name: "",
  description: "",
  style: "",
  default_voice: "dewasa_laki",
  default_expression: "normal",
  normalizer_profile: "umum",
  paragraph_gap_ms: 400,
  sample_text: "",
  multi_speaker: false,
  active: true,
  chunking: "sentence",
  recommended_format: "wav",
};

export function Admin() {
  const { user, openAuth } = useAuth();
  const [secret, setSecret] = useState("");
  const [secretAuthed, setSecretAuthed] = useState(false);
  const [tab, setTab] = useState<"keys" | "users" | "modes" | "lexicon" | "usage">("keys");

  const [keys, setKeys] = useState<KeyRow[]>([]);
  const [users, setUsers] = useState<AdminUserRow[]>([]);
  const [freshKey, setFreshKey] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState(false);
  const [name, setName] = useState("");
  const [quotaOverride, setQuotaOverride] = useState("");
  const [rpmOverride, setRpmOverride] = useState("");
  const [scriptAllowed, setScriptAllowed] = useState(false);

  const [modes, setModes] = useState<AdminMode[]>([]);
  const [profiles, setProfiles] = useState<string[]>([]);
  const [presets, setPresets] = useState<Preset[]>([]);
  const [draft, setDraft] = useState(emptyMode);
  const [lexicon, setLexicon] = useState<LexEntry[]>([]);
  const [term, setTerm] = useState("");
  const [replacement, setReplacement] = useState("");
  const [lexType, setLexType] = useState("singkatan");
  const [probe, setProbe] = useState("Alokasi Rp1,5 triliun utk DPR, dll.");
  const [probeOut, setProbeOut] = useState("");
  const [summary, setSummary] = useState<Summary | null>(null);
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const isSessionAdmin = user?.role === "admin";
  const authed = isSessionAdmin || secretAuthed;
  const headers: Record<string, string> = secretAuthed && secret ? { "X-Admin-Secret": secret } : {};

  function toast(message: string, tone: "ok" | "danger" = "danger") {
    const id = Date.now() + Math.floor(Math.random() * 100);
    setToasts((items) => [...items, { id, message, tone }].slice(-3));
    window.setTimeout(() => setToasts((items) => items.filter((item) => item.id !== id)), 4000);
  }

  async function loadAll(customHeaders: Record<string, string> = headers) {
    const [keyRes, userRes, modeRes, lexRes, useRes, voiceRes] = await Promise.all([
      api<{ keys: KeyRow[] }>("/api/keys", {}, customHeaders),
      api<{ users: AdminUserRow[] }>("/api/admin/users", {}, customHeaders),
      api<{ modes: AdminMode[]; profiles: string[] }>("/api/admin/modes", {}, customHeaders),
      api<{ entries: LexEntry[] }>("/api/lexicon", {}, customHeaders),
      api<Summary>("/api/admin/usage", {}, customHeaders),
      api<{ presets: Preset[] }>("/api/voices"),
    ]);
    setKeys(keyRes.keys);
    setUsers(userRes.users);
    setModes(modeRes.modes);
    setProfiles(modeRes.profiles);
    setLexicon(lexRes.entries);
    setSummary(useRes);
    setPresets(voiceRes.presets);
  }

  async function enterWithSecret(event: FormEvent) {
    event.preventDefault();
    try {
      const h = { "X-Admin-Secret": secret };
      await api("/api/keys", {}, h);
      setSecretAuthed(true);
      await loadAll(h);
    } catch (error) {
      toast(error instanceof ApiRequestError ? error.message : "Verifikasi Admin Secret gagal.");
    }
  }

  useEffect(() => {
    if (!authed) return;
    loadAll().catch((error: unknown) =>
      toast(error instanceof ApiRequestError ? error.message : "Gagal memuat data ruang kontrol."),
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authed, user?.id]);

  if (!authed) {
    return (
      <main className="mx-auto flex min-h-[calc(100vh-80px)] max-w-md flex-col justify-center px-4 py-12">
        <div className="f-card p-7">
          <div className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface2 px-2.5 py-1 text-[11px] font-medium text-muted">
            <Shield size={12} className="text-accent" />
            <span>Ruang Kontrol</span>
          </div>
          <h1 className="mt-4 text-[24px] font-semibold tracking-[-0.03em] text-ink">Otorisasi Admin</h1>
          <p className="mt-2 small text-muted">
            Masuk dengan akun berstatus Admin, atau buka sementara memakai <span className="mono text-ink">ADMIN_SECRET</span>{" "}
            server (hanya disimpan di memori tab ini).
          </p>

          {!user ? (
            <button
              className="btn-primary mt-5 h-10 w-full text-[13.5px]"
              onClick={() => openAuth("login")}
            >
              Masuk dengan Akun Admin
            </button>
          ) : (
            <div className="mt-4 rounded-xl border border-warn/30 bg-warn/10 px-3.5 py-2.5 small text-warn">
              Akun <span className="font-medium">{user.email}</span> berstatus Anggota. Gunakan Admin Secret di bawah jika
              perlu akses darurat.
            </div>
          )}

          <div className="my-5 flex items-center gap-3">
            <span className="h-px flex-1 bg-line" />
            <span className="micro text-muted">Atau Secret Server</span>
            <span className="h-px flex-1 bg-line" />
          </div>

          <form className="space-y-3" onSubmit={(event) => void enterWithSecret(event)}>
            <div className="relative">
              <Lock size={14} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-muted" />
              <input
                className="f-input mono h-11 w-full pl-9 pr-3"
                type="password"
                value={secret}
                onChange={(event) => setSecret(event.target.value)}
                placeholder="Tempel ADMIN_SECRET"
                aria-label="Admin secret"
                autoComplete="off"
              />
            </div>
            <button className="btn-ghost h-10 w-full text-[13px] text-ink" type="submit">
              Buka dengan Secret
            </button>
          </form>
        </div>
        <Toasts items={toasts} />
      </main>
    );
  }

  const maxDay = Math.max(1, ...(summary?.by_day.map((row) => row.tts_chars) || [1]));

  const TABS = [
    { id: "keys", label: "Kunci API", icon: KeyRound, count: keys.length },
    { id: "users", label: "Pengguna", icon: Users, count: users.length },
    { id: "modes", label: "Mode Produksi", icon: Sliders, count: modes.length },
    { id: "lexicon", label: "Kamus Pelafalan", icon: BookOpen, count: lexicon.length },
    { id: "usage", label: "Statistik", icon: Activity, count: null },
  ] as const;

  return (
    <main className="mx-auto max-w-studio px-4 pb-24 pt-10 md:px-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface px-3 py-1 text-[11px] font-medium text-muted">
            <Shield size={12} className="text-accent" />
            {isSessionAdmin ? `Sesi Admin · ${user?.name}` : "Sesi Secret Server"}
          </span>
          <h1 className="h1 mt-3">Ruang Kontrol</h1>
          <p className="mt-1.5 small text-muted">
            Kelola kunci API, peran pengguna, kurasi mode produksi, dan kamus pelafalan Bahasa Indonesia.
          </p>
        </div>
      </div>

      {/* Framer Segmented Tab Bar */}
      <div className="mt-7 flex flex-wrap gap-1.5 rounded-2xl border border-line bg-surface p-1.5" role="tablist">
        {TABS.map((item) => {
          const Icon = item.icon;
          const active = tab === item.id;
          return (
            <button
              key={item.id}
              role="tab"
              aria-selected={active}
              onClick={() => setTab(item.id)}
              className={`inline-flex h-9 items-center gap-2 rounded-xl border px-3.5 text-[13px] font-medium transition-all ${
                active
                  ? "border-lineStrong bg-surface2 text-ink shadow-sm"
                  : "border-transparent text-muted hover:text-ink"
              }`}
            >
              <Icon size={14} className={active ? "text-accent" : ""} />
              <span>{item.label}</span>
              {item.count !== null ? (
                <span className="rounded-full bg-surface3 px-1.5 py-0.5 mono text-[10px] text-muted">
                  {item.count}
                </span>
              ) : null}
            </button>
          );
        })}
      </div>

      {/* TAB: KEYS */}
      {tab === "keys" ? (
        <section className="mt-6 space-y-4">
          <form
            className="f-card grid gap-3 p-4 sm:grid-cols-12"
            onSubmit={async (event) => {
              event.preventDefault();
              try {
                const payload: Record<string, unknown> = {
                  name,
                  script_helper_allowed: scriptAllowed,
                };
                if (rpmOverride.trim()) payload.rate_limit_rpm = Number(rpmOverride);
                if (quotaOverride.trim()) payload.quota_chars_per_day = Number(quotaOverride);
                const created = await api<KeyRow & { key: string }>(
                  "/api/keys",
                  { method: "POST", body: JSON.stringify(payload) },
                  headers,
                );
                setFreshKey(created.key);
                setName("");
                setRpmOverride("");
                setQuotaOverride("");
                setScriptAllowed(false);
                await loadAll();
                toast("Kunci API baru diterbitkan.", "ok");
              } catch (error) {
                toast(error instanceof ApiRequestError ? error.message : "Gagal menerbitkan kunci.");
              }
            }}
          >
            <input
              className="f-input h-10 px-3 text-[13px] sm:col-span-4"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="Label kunci (mis. Pipeline Berita)"
              aria-label="Nama kunci"
              required
            />
            <input
              className="f-input num h-10 px-3 text-[13px] sm:col-span-2"
              type="number"
              min={1}
              value={rpmOverride}
              onChange={(e) => setRpmOverride(e.target.value)}
              placeholder="RPM (default)"
              aria-label="Batas RPM"
            />
            <input
              className="f-input num h-10 px-3 text-[13px] sm:col-span-2"
              type="number"
              min={100}
              value={quotaOverride}
              onChange={(e) => setQuotaOverride(e.target.value)}
              placeholder="Kuota/hari"
              aria-label="Kuota karakter harian"
            />
            <label className="inline-flex h-10 items-center gap-2 rounded-xl border border-line bg-surface2 px-3 text-[12px] text-muted sm:col-span-2">
              <input
                type="checkbox"
                checked={scriptAllowed}
                onChange={(e) => setScriptAllowed(e.target.checked)}
              />
              Script Helper
            </label>
            <button className="btn-primary inline-flex h-10 items-center justify-center gap-1.5 px-4 text-[13px] sm:col-span-2" type="submit">
              <Plus size={14} /> Buat Key
            </button>
          </form>

          {freshKey ? (
            <div className="f-card flex flex-wrap items-center gap-3 border-accentBorder bg-accentSoft px-4 py-3">
              <p className="small font-medium text-accent">Simpan kunci ini sekarang — hanya tampil satu kali.</p>
              <code className="mono rounded-lg bg-surface px-3 py-1.5 text-ink">{freshKey}</code>
              <button
                className="btn-ghost ml-auto inline-flex h-8 items-center gap-1.5 px-3 text-[12px]"
                onClick={async () => {
                  await navigator.clipboard.writeText(freshKey);
                  setCopiedKey(true);
                  window.setTimeout(() => setCopiedKey(false), 1500);
                }}
              >
                {copiedKey ? <Check size={13} className="text-ok" /> : <Copy size={13} />}
                {copiedKey ? "Tersalin" : "Salin"}
              </button>
            </div>
          ) : null}

          <div className="f-card overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[780px] text-left">
                <thead className="border-b border-line bg-surface2/60 text-[11px] uppercase tracking-wider text-muted">
                  <tr>
                    {["Prefix", "Label", "Status", "RPM", "Kuota Harian", "Terpakai", "Aktivitas", "Aksi"].map((label) => (
                      <th key={label} className="px-4 py-3 font-medium">
                        {label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {keys.map((row) => (
                    <tr key={row.id} className="hover:bg-surface2/40">
                      <td className="px-4 py-3 mono text-ink">{row.prefix}</td>
                      <td className="px-4 py-3 small font-medium text-ink">{row.name}</td>
                      <td className="px-4 py-3">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                            row.revoked_at
                              ? "bg-danger/15 text-danger"
                              : row.active
                                ? "bg-ok/15 text-ok"
                                : "bg-warn/15 text-warn"
                          }`}
                        >
                          {row.revoked_at ? "Dicabut" : row.active ? "Aktif" : "Jeda"}
                        </span>
                      </td>
                      <td className="px-4 py-3 num small">{row.rate_limit_rpm}</td>
                      <td className="px-4 py-3 num small">{row.quota_chars_per_day.toLocaleString("id-ID")}</td>
                      <td className="px-4 py-3 num small">{row.chars_used_today.toLocaleString("id-ID")}</td>
                      <td className="px-4 py-3 small text-muted">{row.last_used_at || "Belum dipakai"}</td>
                      <td className="px-4 py-3">
                        <div className="flex gap-2">
                          {!row.revoked_at ? (
                            <button
                              className="btn-ghost h-7 px-2.5 text-[11.5px]"
                              onClick={async () => {
                                try {
                                  await api(
                                    `/api/keys/${row.id}`,
                                    { method: "PATCH", body: JSON.stringify({ active: !row.active }) },
                                    headers,
                                  );
                                  await loadAll();
                                  toast(row.active ? "Key dijeda." : "Key diaktifkan.", "ok");
                                } catch (error) {
                                  toast(error instanceof ApiRequestError ? error.message : "Gagal mengubah status key.");
                                }
                              }}
                            >
                              {row.active ? "Jeda" : "Aktifkan"}
                            </button>
                          ) : null}
                          {!row.revoked_at ? (
                            <button
                              className="btn-ghost h-7 px-2.5 text-[11.5px] text-danger"
                              onClick={async () => {
                                try {
                                  await api(`/api/keys/${row.id}`, { method: "DELETE" }, headers);
                                  await loadAll();
                                  toast("Key dicabut permanen.", "ok");
                                } catch (error) {
                                  toast(error instanceof ApiRequestError ? error.message : "Gagal mencabut key.");
                                }
                              }}
                            >
                              Cabut
                            </button>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      ) : null}

      {/* TAB: USERS */}
      {tab === "users" ? (
        <section className="mt-6">
          <div className="f-card overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[720px] text-left">
                <thead className="border-b border-line bg-surface2/60 text-[11px] uppercase tracking-wider text-muted">
                  <tr>
                    {["Pengguna", "Peran", "Status", "Kunci", "Login Terakhir", "Aksi"].map((label) => (
                      <th key={label} className="px-4 py-3 font-medium">
                        {label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {users.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-4 py-8 text-center small text-muted">
                        Belum ada akun terdaftar.
                      </td>
                    </tr>
                  ) : (
                    users.map((row) => (
                      <tr key={row.id} className="hover:bg-surface2/40">
                        <td className="px-4 py-3">
                          <p className="small font-medium text-ink">{row.name}</p>
                          <p className="text-[12px] text-muted">{row.email}</p>
                        </td>
                        <td className="px-4 py-3">
                          <span
                            className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                              row.role === "admin"
                                ? "bg-accentSoft text-accent"
                                : "bg-surface2 text-muted"
                            }`}
                          >
                            {row.role === "admin" ? "Admin" : "Anggota"}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          <span
                            className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                              row.active ? "bg-ok/15 text-ok" : "bg-danger/15 text-danger"
                            }`}
                          >
                            {row.active ? "Aktif" : "Nonaktif"}
                          </span>
                        </td>
                        <td className="px-4 py-3 num small">{row.keys_count}</td>
                        <td className="px-4 py-3 small text-muted">{row.last_login_at || "-"}</td>
                        <td className="px-4 py-3">
                          <div className="flex gap-2">
                            <button
                              className="btn-ghost h-7 px-2.5 text-[11.5px]"
                              onClick={async () => {
                                try {
                                  const nextRole = row.role === "admin" ? "member" : "admin";
                                  await api(
                                    `/api/admin/users/${row.id}`,
                                    { method: "PATCH", body: JSON.stringify({ role: nextRole }) },
                                    headers,
                                  );
                                  await loadAll();
                                  toast(`Peran diubah ke ${nextRole}.`, "ok");
                                } catch (error) {
                                  toast(error instanceof ApiRequestError ? error.message : "Gagal mengubah peran.");
                                }
                              }}
                            >
                              {row.role === "admin" ? "Jadikan Anggota" : "Jadikan Admin"}
                            </button>
                            <button
                              className={`btn-ghost h-7 px-2.5 text-[11.5px] ${row.active ? "text-danger" : "text-ok"}`}
                              onClick={async () => {
                                try {
                                  await api(
                                    `/api/admin/users/${row.id}`,
                                    { method: "PATCH", body: JSON.stringify({ active: !row.active }) },
                                    headers,
                                  );
                                  await loadAll();
                                  toast(row.active ? "Akun dinonaktifkan." : "Akun diaktifkan.", "ok");
                                } catch (error) {
                                  toast(error instanceof ApiRequestError ? error.message : "Gagal memperbarui akun.");
                                }
                              }}
                            >
                              {row.active ? "Nonaktifkan" : "Aktifkan"}
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      ) : null}

      {/* TAB: MODES */}
      {tab === "modes" ? (
        <section className="mt-6 grid gap-6 lg:grid-cols-12">
          <div className="f-card divide-y divide-line overflow-hidden lg:col-span-7">
            {modes.map((item) => (
              <div key={item.id} className="flex items-start justify-between gap-3 px-4 py-3.5 hover:bg-surface2/40">
                <div>
                  <div className="flex items-center gap-2">
                    <p className="h3 text-ink">{item.name}</p>
                    <span className="rounded-full bg-surface2 px-2 py-0.5 text-[10.5px] text-muted">
                      {item.builtin ? "Bawaan" : "Custom"}
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10.5px] font-medium ${
                        item.active ? "bg-ok/15 text-ok" : "bg-surface2 text-muted"
                      }`}
                    >
                      {item.active ? "Aktif" : "Nonaktif"}
                    </span>
                  </div>
                  <p className="mt-1 small text-muted">{item.description || item.id}</p>
                </div>
                <div className="flex shrink-0 gap-1.5">
                  <button
                    className="btn-ghost h-8 px-2.5 text-[12px]"
                    onClick={async () => {
                      try {
                        await api(
                          `/api/modes/${item.id}`,
                          { method: "PATCH", body: JSON.stringify({ active: !item.active }) },
                          headers,
                        );
                        await loadAll();
                        toast("Status mode diperbarui.", "ok");
                      } catch (error) {
                        toast(error instanceof ApiRequestError ? error.message : "Gagal memperbarui mode.");
                      }
                    }}
                  >
                    {item.active ? "Sembunyikan" : "Aktifkan"}
                  </button>
                  {!item.builtin ? (
                    <button
                      className="btn-ghost h-8 px-2.5 text-[12px] text-danger"
                      onClick={async () => {
                        try {
                          await api(`/api/modes/${item.id}`, { method: "DELETE" }, headers);
                          await loadAll();
                          toast("Mode custom dihapus.", "ok");
                        } catch (error) {
                          toast(error instanceof ApiRequestError ? error.message : "Gagal menghapus mode.");
                        }
                      }}
                    >
                      Hapus
                    </button>
                  ) : (
                    <button
                      className="btn-ghost h-8 px-2.5 text-[12px]"
                      onClick={() =>
                        setDraft({
                          ...emptyMode,
                          id: `${item.id}_v2`,
                          name: `${item.name} Custom`,
                          style: item.style,
                          description: item.description,
                          default_voice: item.default_voice,
                          default_expression: item.default_expression,
                          normalizer_profile: item.normalizer_profile,
                          paragraph_gap_ms: item.paragraph_gap_ms,
                          sample_text: item.sample_text,
                          multi_speaker: item.multi_speaker,
                        })
                      }
                    >
                      Duplikasi
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>

          <form
            className="f-card space-y-3.5 p-5 lg:col-span-5"
            onSubmit={async (event) => {
              event.preventDefault();
              try {
                await api("/api/modes", { method: "POST", body: JSON.stringify(draft) }, headers);
                setDraft(emptyMode);
                await loadAll();
                toast("Mode produksi baru tersimpan.", "ok");
              } catch (error) {
                toast(error instanceof ApiRequestError ? error.message : "Gagal menyimpan mode.");
              }
            }}
          >
            <p className="h2">Racik Mode Baru</p>
            <Field label="Slug ID (huruf kecil)" value={draft.id} onChange={(value) => setDraft({ ...draft, id: value })} />
            <Field label="Nama Mode" value={draft.name} onChange={(value) => setDraft({ ...draft, name: value })} />
            <Field
              label="Deskripsi Singkat"
              value={draft.description}
              onChange={(value) => setDraft({ ...draft, description: value })}
            />
            <label className="block">
              <span className="mb-1 block text-[12px] font-medium text-muted">Arahan Gaya Baca</span>
              <textarea
                className="f-input min-h-[84px] w-full px-3 py-2 text-[13px]"
                value={draft.style}
                onChange={(event) => setDraft({ ...draft, style: event.target.value })}
              />
            </label>
            <div className="grid grid-cols-2 gap-3">
              <label className="block">
                <span className="mb-1 block text-[12px] font-medium text-muted">Suara Default</span>
                <select
                  className="f-input h-10 w-full px-2.5 text-[13px]"
                  value={draft.default_voice}
                  onChange={(event) => setDraft({ ...draft, default_voice: event.target.value })}
                >
                  {presets.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block">
                <span className="mb-1 block text-[12px] font-medium text-muted">Profil Normalisasi</span>
                <select
                  className="f-input h-10 w-full px-2.5 text-[13px]"
                  value={draft.normalizer_profile}
                  onChange={(event) => setDraft({ ...draft, normalizer_profile: event.target.value })}
                >
                  {profiles.map((item) => (
                    <option key={item}>{item}</option>
                  ))}
                </select>
              </label>
            </div>
            <Field
              label="Contoh Naskah"
              value={draft.sample_text}
              onChange={(value) => setDraft({ ...draft, sample_text: value })}
            />
            <button className="btn-primary h-10 w-full text-[13px]" type="submit">
              Simpan Mode
            </button>
          </form>
        </section>
      ) : null}

      {/* TAB: LEXICON */}
      {tab === "lexicon" ? (
        <section className="mt-6 grid gap-6 lg:grid-cols-12">
          <div className="f-card p-5 lg:col-span-7">
            <h2 className="h2">Kamus Pengucapan</h2>
            <p className="mt-1 small text-muted">
              Tambahkan singkatan, merek, atau istilah lokal agar mesin membacanya persis sesuai lidah Indonesia.
            </p>
            <form
              className="mt-4 flex flex-wrap gap-2"
              onSubmit={async (event) => {
                event.preventDefault();
                try {
                  await api(
                    "/api/lexicon",
                    { method: "POST", body: JSON.stringify({ term, replacement, type: lexType }) },
                    headers,
                  );
                  setTerm("");
                  setReplacement("");
                  await loadAll();
                  toast("Entri kamus ditambahkan.", "ok");
                } catch (error) {
                  toast(error instanceof ApiRequestError ? error.message : "Gagal menambah kamus.");
                }
              }}
            >
              <input
                className="f-input mono h-10 w-28 px-3"
                value={term}
                onChange={(event) => setTerm(event.target.value)}
                placeholder="Istilah"
                aria-label="Istilah"
              />
              <input
                className="f-input h-10 min-w-0 flex-1 px-3 text-[13px]"
                value={replacement}
                onChange={(event) => setReplacement(event.target.value)}
                placeholder="Cara baca (mis. dan lain-lain)"
                aria-label="Ucapan"
              />
              <select
                className="f-input h-10 px-2.5 text-[12.5px]"
                value={lexType}
                onChange={(event) => setLexType(event.target.value)}
              >
                <option value="singkatan">singkatan</option>
                <option value="akronim">akronim</option>
                <option value="istilah">istilah</option>
              </select>
              <button className="btn-primary h-10 px-4 text-[13px]" type="submit">
                Tambah
              </button>
            </form>
            <ul className="mt-4 max-h-[440px] divide-y divide-line overflow-y-auto rounded-xl border border-line">
              {lexicon.map((item) => (
                <li
                  key={`${item.source}-${item.id}-${item.term}`}
                  className="flex items-center justify-between gap-3 px-3.5 py-2.5 hover:bg-surface2/50"
                >
                  <span className="small">
                    <span className="mono font-medium text-ink">{item.term}</span>{" "}
                    <span className="text-muted">→</span> {item.replacement}{" "}
                    <span className="rounded-full bg-surface2 px-2 py-0.5 text-[10.5px] text-muted">{item.source}</span>
                  </span>
                  {item.id ? (
                    <button
                      className="btn-ghost grid h-7 w-7 place-items-center text-danger"
                      aria-label={`Hapus ${item.term}`}
                      onClick={async () => {
                        try {
                          await api(`/api/lexicon/${item.id}`, { method: "DELETE" }, headers);
                          await loadAll();
                          toast("Entri dihapus.", "ok");
                        } catch (error) {
                          toast(error instanceof ApiRequestError ? error.message : "Gagal menghapus entri.");
                        }
                      }}
                    >
                      <Trash2 size={12} />
                    </button>
                  ) : null}
                </li>
              ))}
            </ul>
          </div>

          <div className="f-card p-5 lg:col-span-5">
            <h2 className="h2">Lab Uji Normalisasi</h2>
            <p className="mt-1 small text-muted">Cek langsung bagaimana kalimat mentah diubah sebelum dikirim ke Gemini.</p>
            <textarea
              className="f-input mt-4 min-h-[120px] w-full p-3 text-[13.5px]"
              value={probe}
              onChange={(event) => setProbe(event.target.value)}
            />
            <button
              className="btn-primary mt-3 h-10 px-4 text-[13px]"
              onClick={async () => {
                try {
                  const data = await api<{ normalized_text: string }>(
                    "/api/normalize",
                    { method: "POST", body: JSON.stringify({ text: probe }) },
                    headers,
                  );
                  setProbeOut(data.normalized_text);
                } catch (error) {
                  toast(error instanceof ApiRequestError ? error.message : "Uji normalisasi gagal.");
                }
              }}
            >
              Jalankan Uji
            </button>
            {probeOut ? (
              <div className="mt-4 rounded-xl border border-accentBorder bg-accentSoft p-3.5">
                <p className="micro mb-1 text-accent">Hasil Normalisasi</p>
                <p className="small text-ink">{probeOut}</p>
              </div>
            ) : null}
          </div>
        </section>
      ) : null}

      {/* TAB: USAGE */}
      {tab === "usage" && summary ? (
        <section className="mt-6 space-y-5">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Render Hari Ini" value={summary.today.requests.toLocaleString("id-ID")} unit="permintaan" />
            <Stat label="Karakter Hari Ini" value={summary.today.tts_chars.toLocaleString("id-ID")} unit="karakter" />
            <Stat label="Render Bulan Ini" value={summary.month.requests.toLocaleString("id-ID")} unit="permintaan" />
            <Stat label="Karakter Bulan Ini" value={summary.month.tts_chars.toLocaleString("id-ID")} unit="karakter" />
          </div>

          <div className="f-card p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="h2">Volume Karakter Harian</h2>
              <p className="small text-muted">{summary.currency_note}</p>
            </div>
            {summary.by_day.length === 0 ? (
              <p className="py-10 text-center small text-muted">Belum ada catatan render bulan ini.</p>
            ) : (
              <ul className="mt-5 space-y-2.5">
                {summary.by_day.map((row) => (
                  <li key={row.date} className="grid grid-cols-[105px_1fr_90px] items-center gap-3">
                    <span className="mono text-muted">{row.date}</span>
                    <span className="h-2.5 overflow-hidden rounded-full bg-surface2">
                      <span
                        className="block h-full rounded-full bg-gradient-to-r from-accent to-violet"
                        style={{ width: `${Math.max(4, (row.tts_chars / maxDay) * 100)}%` }}
                      />
                    </span>
                    <span className="num text-right small font-medium text-ink">
                      {row.tts_chars.toLocaleString("id-ID")}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      ) : null}

      <Toasts items={toasts} />
    </main>
  );
}

function Field({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  return (
    <label className="block">
      <span className="mb-1 block text-[12px] font-medium text-muted">{label}</span>
      <input
        className="f-input h-10 w-full px-3 text-[13px]"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </label>
  );
}

function Stat({ label, value, unit }: { label: string; value: string; unit: string }) {
  return (
    <div className="f-card p-5">
      <p className="micro text-muted">{label}</p>
      <p className="mt-2 text-[26px] font-semibold tracking-[-0.03em] num text-ink">{value}</p>
      <p className="mt-0.5 text-[12px] text-muted">{unit}</p>
    </div>
  );
}
