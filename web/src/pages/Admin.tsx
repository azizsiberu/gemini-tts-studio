import * as Dialog from "@radix-ui/react-dialog";
import { useEffect, useState, type FormEvent } from "react";
import { Header, Toast } from "../components/Header";
import { api } from "../lib/api";
import type { ApiKeyRow, Health, LexiconEntry, Mode, UsageSummary } from "../lib/types";
import { ApiError } from "../lib/types";

type Tab = "key" | "mode" | "kamus" | "pakai";

export function AdminPage() {
  const [health, setHealth] = useState<Health | null>(null);
  const [secret, setSecret] = useState("");
  const [authed, setAuthed] = useState(false);
  const [tab, setTab] = useState<Tab>("key");
  const [toast, setToast] = useState<string | null>(null);
  const headers = { "X-Admin-Secret": secret };

  useEffect(() => {
    api<Health>("/api/health").then(setHealth).catch(() => setHealth(null));
  }, []);

  async function login(event: FormEvent) {
    event.preventDefault();
    try {
      await api("/api/keys", {}, headers);
      setAuthed(true);
    } catch (error) {
      setToast(error instanceof ApiError ? error.message : "Gagal masuk.");
    }
  }

  return (
    <div className="min-h-screen bg-bg text-ink">
      <Header health={health} />
      <main className="mx-auto max-w-[1200px] px-4 py-10 md:px-6">
        <p className="text-micro uppercase tracking-[0.06em] text-muted">Admin</p>
        <h1 className="mt-2 font-serif text-[2.5rem] leading-[2.75rem] tracking-[-0.02em]">Panel kendali</h1>
        {!authed ? (
          <form onSubmit={login} className="mt-10 max-w-md rounded-panel border border-line bg-surface p-6">
            <label className="block text-small text-muted">
              Admin secret
              <input
                type="password"
                value={secret}
                onChange={(event) => setSecret(event.target.value)}
                className="mt-2 h-11 w-full rounded-control border border-line bg-transparent px-3 font-mono"
                autoComplete="off"
              />
            </label>
            <button type="submit" className="mt-4 h-11 rounded-control bg-accent px-4 font-medium text-[#111110]">
              Masuk
            </button>
            <p className="mt-3 text-small text-muted">Secret hanya disimpan di memori tab ini.</p>
          </form>
        ) : (
          <>
            <div className="mt-8 flex flex-wrap gap-2" role="tablist">
              {(
                [
                  ["key", "Key"],
                  ["mode", "Mode"],
                  ["kamus", "Kamus"],
                  ["pakai", "Pemakaian"],
                ] as const
              ).map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  role="tab"
                  aria-selected={tab === id}
                  onClick={() => setTab(id)}
                  className={`h-11 rounded-control border px-4 text-small ${tab === id ? "border-accent bg-accentSoft" : "border-line"}`}
                >
                  {label}
                </button>
              ))}
            </div>
            <div className="mt-6">
              {tab === "key" ? <KeysPanel headers={headers} onToast={setToast} /> : null}
              {tab === "mode" ? <ModesPanel headers={headers} onToast={setToast} /> : null}
              {tab === "kamus" ? <LexiconPanel headers={headers} onToast={setToast} /> : null}
              {tab === "pakai" ? <UsagePanel headers={headers} /> : null}
            </div>
          </>
        )}
      </main>
      <Toast message={toast} onClose={() => setToast(null)} />
    </div>
  );
}

function KeysPanel({ headers, onToast }: { headers: Record<string, string>; onToast: (message: string) => void }) {
  const [rows, setRows] = useState<ApiKeyRow[]>([]);
  const [name, setName] = useState("");
  const [quota, setQuota] = useState("50000");
  const [rpm, setRpm] = useState("20");
  const [fresh, setFresh] = useState<{ key: string; name: string } | null>(null);

  async function load() {
    const data = await api<{ keys: ApiKeyRow[] }>("/api/keys", {}, headers);
    setRows(data.keys);
  }
  useEffect(() => {
    load().catch((error: unknown) => onToast(error instanceof ApiError ? error.message : "Gagal memuat key."));
  }, []);

  async function create(event: FormEvent) {
    event.preventDefault();
    try {
      const created = await api<{ key: string; name: string }>("/api/keys", {
        method: "POST",
        body: JSON.stringify({
          name,
          quota_chars_per_day: Number(quota),
          rate_limit_rpm: Number(rpm),
        }),
      }, headers);
      setFresh({ key: created.key, name: created.name });
      setName("");
      await load();
    } catch (error) {
      onToast(error instanceof ApiError ? error.message : "Gagal membuat key.");
    }
  }

  return (
    <div className="space-y-6">
      <form onSubmit={create} className="grid gap-3 rounded-panel border border-line bg-surface p-6 md:grid-cols-4">
        <input value={name} onChange={(event) => setName(event.target.value)} placeholder="Nama" className="h-11 rounded-control border border-line bg-transparent px-3" required />
        <input value={rpm} onChange={(event) => setRpm(event.target.value)} aria-label="Permintaan per menit" className="h-11 rounded-control border border-line bg-transparent px-3 font-mono" />
        <input value={quota} onChange={(event) => setQuota(event.target.value)} aria-label="Kuota karakter" className="h-11 rounded-control border border-line bg-transparent px-3 font-mono" />
        <button type="submit" className="h-11 rounded-control bg-accent font-medium text-[#111110]">Buat key</button>
      </form>
      {fresh ? (
        <div className="rounded-panel border border-line bg-surface p-6">
          <p className="text-small text-muted">Simpan key {fresh.name}. Nilai ini tidak akan ditampilkan lagi.</p>
          <p className="mt-2 break-all font-mono text-[13px]">{fresh.key}</p>
          <button type="button" className="mt-3 h-11 rounded-control border border-line px-3 text-small" onClick={() => void navigator.clipboard.writeText(fresh.key)}>
            Salin
          </button>
        </div>
      ) : null}
      <div className="overflow-x-auto rounded-panel border border-line">
        <table className="w-full border-collapse text-left text-small">
          <thead className="bg-surface2 text-muted">
            <tr>
              {["Prefix", "Nama", "Status", "RPM", "Kuota", "Hari ini", "Terakhir", ""].map((label) => (
                <th key={label} className="border-b border-line px-3 py-2 font-medium">{label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className="bg-surface">
                <td className="border-b border-line px-3 py-2 font-mono">{row.prefix}</td>
                <td className="border-b border-line px-3 py-2">{row.name}</td>
                <td className="border-b border-line px-3 py-2">{row.revoked ? "revoke" : row.active ? "aktif" : "nonaktif"}</td>
                <td className="border-b border-line px-3 py-2 font-mono">{row.rate_limit_rpm ?? "-"}</td>
                <td className="border-b border-line px-3 py-2 font-mono">{row.quota_chars_per_day ?? "-"}</td>
                <td className="border-b border-line px-3 py-2 font-mono">{row.used_chars_today}</td>
                <td className="border-b border-line px-3 py-2 font-mono">{row.last_used_at ? row.last_used_at.slice(0, 16) : "-"}</td>
                <td className="border-b border-line px-3 py-2">
                  <div className="flex gap-2">
                    {!row.revoked ? (
                      <button
                        type="button"
                        className="underline"
                        onClick={() =>
                          api(`/api/keys/${row.id}`, { method: "PATCH", body: JSON.stringify({ active: !row.active }) }, headers)
                            .then(load)
                            .catch((error: unknown) => onToast(error instanceof ApiError ? error.message : "Gagal."))
                        }
                      >
                        {row.active ? "Nonaktifkan" : "Aktifkan"}
                      </button>
                    ) : null}
                    {!row.revoked ? <RevokeButton id={row.id} headers={headers} onDone={load} /> : null}
                  </div>
                </td>
              </tr>
            ))}
            {rows.length === 0 ? (
              <tr>
                <td colSpan={8} className="px-3 py-6 text-muted">Belum ada key.</td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function RevokeButton({ id, headers, onDone }: { id: number; headers: Record<string, string>; onDone: () => Promise<void> }) {
  return (
    <Dialog.Root>
      <Dialog.Trigger className="text-danger underline">Revoke</Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 bg-black/40" />
        <Dialog.Content className="fixed left-1/2 top-1/2 w-[min(420px,calc(100%-2rem))] -translate-x-1/2 -translate-y-1/2 rounded-panel border border-line bg-surface p-6 shadow-lift">
          <Dialog.Title className="font-serif text-[1.75rem] leading-8">Revoke key ini?</Dialog.Title>
          <Dialog.Description className="mt-2 text-small text-muted">Key tidak bisa dipakai lagi. Riwayat pemakaian tetap tersimpan.</Dialog.Description>
          <div className="mt-6 flex justify-end gap-2">
            <Dialog.Close className="h-11 rounded-control border border-line px-3">Batal</Dialog.Close>
            <Dialog.Close
              className="h-11 rounded-control bg-accent px-3 font-medium text-[#111110]"
              onClick={() => void api(`/api/keys/${id}`, { method: "DELETE" }, headers).then(onDone)}
            >
              Revoke
            </Dialog.Close>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function ModesPanel({ headers, onToast }: { headers: Record<string, string>; onToast: (message: string) => void }) {
  const [modes, setModes] = useState<Mode[]>([]);
  async function load() {
    const data = await api<{ modes: Mode[] }>("/api/modes?include_inactive=true", {}, headers);
    setModes(data.modes);
  }
  useEffect(() => {
    load().catch((error: unknown) => onToast(error instanceof ApiError ? error.message : "Gagal memuat mode."));
  }, []);

  return (
    <ul className="divide-y divide-line rounded-panel border border-line bg-surface">
      {modes.map((mode) => (
        <li key={mode.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
          <div className="min-w-[200px] flex-1">
            <p>{mode.name}</p>
            <p className="font-mono text-[12px] text-muted">{mode.id}{mode.builtin ? " · bawaan" : " · custom"}</p>
          </div>
          <span className="text-small text-muted">{mode.active ? "aktif" : "nonaktif"}</span>
          <button
            type="button"
            className="h-11 rounded-control border border-line px-3 text-small"
            onClick={() =>
              api(`/api/modes/${mode.id}`, { method: "PATCH", body: JSON.stringify({ active: !mode.active }) }, headers)
                .then(load)
                .catch((error: unknown) => onToast(error instanceof ApiError ? error.message : "Gagal."))
            }
          >
            {mode.active ? "Nonaktifkan" : "Aktifkan"}
          </button>
          {!mode.builtin ? (
            <button
              type="button"
              className="h-11 text-small text-danger"
              onClick={() => api(`/api/modes/${mode.id}`, { method: "DELETE" }, headers).then(load)}
            >
              Hapus
            </button>
          ) : (
            <button
              type="button"
              className="h-11 text-small"
              onClick={() => {
                const id = window.prompt("Id mode baru", `${mode.id}_salinan`);
                if (!id) return;
                api("/api/modes", { method: "POST", body: JSON.stringify({ duplicate_from: mode.id, id, name: `${mode.name} salinan` }) }, headers)
                  .then(load)
                  .catch((error: unknown) => onToast(error instanceof ApiError ? error.message : "Gagal menyalin mode."));
              }}
            >
              Duplikasi
            </button>
          )}
        </li>
      ))}
    </ul>
  );
}

function LexiconPanel({ headers, onToast }: { headers: Record<string, string>; onToast: (message: string) => void }) {
  const [entries, setEntries] = useState<LexiconEntry[]>([]);
  const [term, setTerm] = useState("");
  const [replacement, setReplacement] = useState("");
  const [kind, setKind] = useState("singkatan");
  const [probe, setProbe] = useState("DPR dan dll");
  const [result, setResult] = useState("");

  async function load() {
    const data = await api<{ entries: LexiconEntry[] }>("/api/lexicon", {}, headers);
    setEntries(data.entries);
  }
  useEffect(() => {
    load().catch((error: unknown) => onToast(error instanceof ApiError ? error.message : "Gagal memuat kamus."));
  }, []);

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <form
        className="rounded-panel border border-line bg-surface p-6"
        onSubmit={(event) => {
          event.preventDefault();
          api("/api/lexicon", { method: "POST", body: JSON.stringify({ term, replacement, type: kind }) }, headers)
            .then(() => {
              setTerm("");
              setReplacement("");
              return load();
            })
            .catch((error: unknown) => onToast(error instanceof ApiError ? error.message : "Gagal menambah."));
        }}
      >
        <h2 className="text-h3 font-medium">Tambah entri</h2>
        <input value={term} onChange={(event) => setTerm(event.target.value)} placeholder="Istilah" className="mt-3 h-11 w-full rounded-control border border-line bg-transparent px-3" required />
        <input value={replacement} onChange={(event) => setReplacement(event.target.value)} placeholder="Pengucapan" className="mt-3 h-11 w-full rounded-control border border-line bg-transparent px-3" required />
        <select value={kind} onChange={(event) => setKind(event.target.value)} className="mt-3 h-11 w-full rounded-control border border-line bg-surface px-3">
          <option value="singkatan">Singkatan</option>
          <option value="akronim">Akronim</option>
          <option value="istilah">Istilah</option>
          <option value="gaul">Gaul</option>
        </select>
        <button type="submit" className="mt-4 h-11 rounded-control bg-accent px-4 font-medium text-[#111110]">Simpan</button>
        <ul className="mt-6 divide-y divide-line text-small">
          {entries.map((entry) => (
            <li key={entry.id ?? entry.term} className="flex items-center justify-between py-2">
              <span><span className="font-mono">{entry.term}</span> → {entry.replacement}</span>
              {entry.id ? (
                <button type="button" className="text-danger" onClick={() => api(`/api/lexicon/${entry.id}`, { method: "DELETE" }, headers).then(load)}>
                  Hapus
                </button>
              ) : null}
            </li>
          ))}
          {entries.length === 0 ? <li className="py-2 text-muted">Belum ada entri tambahan. Kamus bawaan tetap aktif.</li> : null}
        </ul>
      </form>
      <form
        className="rounded-panel border border-line bg-surface p-6"
        onSubmit={(event) => {
          event.preventDefault();
          api<{ normalized_text: string }>("/api/normalize", { method: "POST", body: JSON.stringify({ text: probe }) }, headers)
            .then((data) => setResult(data.normalized_text))
            .catch((error: unknown) => onToast(error instanceof ApiError ? error.message : "Gagal menguji."));
        }}
      >
        <h2 className="text-h3 font-medium">Uji normalisasi</h2>
        <textarea value={probe} onChange={(event) => setProbe(event.target.value)} className="mt-3 min-h-[120px] w-full rounded-control border border-line bg-transparent p-3" />
        <button type="submit" className="mt-3 h-11 rounded-control border border-line px-4">Lihat hasil</button>
        {result ? <p className="mt-4 border-t border-line pt-4">{result}</p> : null}
      </form>
    </div>
  );
}

function UsagePanel({ headers }: { headers: Record<string, string> }) {
  const [data, setData] = useState<UsageSummary | null>(null);
  useEffect(() => {
    api<UsageSummary>("/api/usage", {}, headers).then(setData).catch(() => setData(null));
  }, []);
  if (!data) return <p className="text-muted">Memuat pemakaian.</p>;
  const max = Math.max(1, ...data.per_day.map((row) => row.tts_chars));
  return (
    <div className="space-y-6">
      <div className="grid gap-4 md:grid-cols-2">
        <Stat title="Hari ini" stat={data.today} />
        <Stat title="Bulan ini" stat={data.month} />
      </div>
      <div className="rounded-panel border border-line bg-surface p-6">
        <h2 className="text-h3 font-medium">Per hari</h2>
        <ul className="mt-4 space-y-2">
          {data.per_day.length === 0 ? <li className="text-small text-muted">Belum ada pemakaian.</li> : null}
          {data.per_day.map((row) => (
            <li key={`${row.date}-${row.key_id}`} className="grid grid-cols-[110px_1fr_80px] items-center gap-3 text-small">
              <span className="font-mono">{row.date}</span>
              <span className="h-2 bg-surface2">
                <span className="block h-2 bg-accent" style={{ width: `${(row.tts_chars / max) * 100}%` }} />
              </span>
              <span className="text-right font-mono">{row.tts_chars}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

function Stat({ title, stat }: { title: string; stat: UsageSummary["today"] }) {
  return (
    <section className="rounded-panel border border-line bg-surface p-6">
      <h2 className="text-small text-muted">{title}</h2>
      <p className="mt-2 font-mono text-[1.5rem]">{stat.requests} permintaan</p>
      <p className="mt-1 font-mono text-small text-muted">{stat.tts_chars} karakter TTS · estimasi {stat.cost_estimate_usd} USD</p>
    </section>
  );
}
