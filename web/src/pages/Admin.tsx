import { Copy } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Toasts, type ToastItem } from "../components/Toast";
import { api, ApiRequestError } from "../lib/api";
import type { AdminMode, KeyRow, LexEntry, Preset } from "../lib/types";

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
  const [secret, setSecret] = useState("");
  const [authed, setAuthed] = useState(false);
  const [tab, setTab] = useState<"keys" | "modes" | "lexicon" | "usage">("keys");
  const [keys, setKeys] = useState<KeyRow[]>([]);
  const [freshKey, setFreshKey] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [modes, setModes] = useState<AdminMode[]>([]);
  const [profiles, setProfiles] = useState<string[]>([]);
  const [presets, setPresets] = useState<Preset[]>([]);
  const [draft, setDraft] = useState(emptyMode);
  const [lexicon, setLexicon] = useState<LexEntry[]>([]);
  const [term, setTerm] = useState("");
  const [replacement, setReplacement] = useState("");
  const [lexType, setLexType] = useState("singkatan");
  const [probe, setProbe] = useState("lihat dll di DPR");
  const [probeOut, setProbeOut] = useState("");
  const [summary, setSummary] = useState<Summary | null>(null);
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  function toast(message: string, tone: "ok" | "danger" = "danger") {
    const id = Date.now();
    setToasts((items) => [...items, { id, message, tone }].slice(-3));
    window.setTimeout(() => setToasts((items) => items.filter((item) => item.id !== id)), 4000);
  }

  const headers = { "X-Admin-Secret": secret };

  async function loadAll() {
    const [keyRes, modeRes, lexRes, useRes, voiceRes] = await Promise.all([
      api<{ keys: KeyRow[] }>("/api/keys", {}, headers),
      api<{ modes: AdminMode[]; profiles: string[] }>("/api/admin/modes", {}, headers),
      api<{ entries: LexEntry[] }>("/api/lexicon", {}, headers),
      api<Summary>("/api/admin/usage", {}, headers),
      api<{ presets: Preset[] }>("/api/voices"),
    ]);
    setKeys(keyRes.keys);
    setModes(modeRes.modes);
    setProfiles(modeRes.profiles);
    setLexicon(lexRes.entries);
    setSummary(useRes);
    setPresets(voiceRes.presets);
  }

  async function enter(event: FormEvent) {
    event.preventDefault();
    try {
      await api("/api/keys", {}, { "X-Admin-Secret": secret });
      setAuthed(true);
      await loadAll();
    } catch (error) {
      toast(error instanceof ApiRequestError ? error.message : "Login gagal.");
    }
  }

  useEffect(() => {
    if (!authed) return;
    loadAll().catch((error: unknown) => toast(error instanceof ApiRequestError ? error.message : "Gagal memuat."));
    // secret is fixed once authed
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authed]);

  if (!authed) {
    return (
      <main className="mx-auto max-w-md px-4 py-16">
        <p className="micro text-muted">Admin</p>
        <h1 className="h1 mt-2">Masuk panel</h1>
        <p className="mt-3 small text-muted">Secret hanya disimpan di memori tab ini, tidak di browser storage.</p>
        <form className="mt-6 space-y-3" onSubmit={(event) => void enter(event)}>
          <input
            className="mono h-11 w-full border border-line bg-surface px-3"
            type="password"
            value={secret}
            onChange={(event) => setSecret(event.target.value)}
            aria-label="Admin secret"
            autoComplete="off"
          />
          <button className="btn-accent h-11 px-4" type="submit">
            Masuk
          </button>
        </form>
        <Toasts items={toasts} />
      </main>
    );
  }

  const maxDay = Math.max(1, ...(summary?.by_day.map((row) => row.tts_chars) || [1]));

  return (
    <main className="mx-auto max-w-studio px-4 py-8 md:px-6">
      <p className="micro text-muted">Admin</p>
      <h1 className="h1 mt-2">Operasi studio</h1>
      <div className="mt-6 flex flex-wrap gap-2" role="tablist">
        {(
          [
            ["keys", "Key"],
            ["modes", "Mode"],
            ["lexicon", "Kamus"],
            ["usage", "Pemakaian"],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            role="tab"
            aria-selected={tab === id}
            className={`h-10 border px-3 small ${tab === id ? "border-accent bg-accentSoft" : "border-line"}`}
            onClick={() => setTab(id)}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "keys" ? (
        <section className="mt-6">
          <form
            className="flex flex-wrap gap-2"
            onSubmit={async (event) => {
              event.preventDefault();
              try {
                const created = await api<KeyRow & { key: string }>("/api/keys", { method: "POST", body: JSON.stringify({ name }) }, headers);
                setFreshKey(created.key);
                setName("");
                await loadAll();
              } catch (error) {
                toast(error instanceof ApiRequestError ? error.message : "Gagal membuat key.");
              }
            }}
          >
            <input className="h-11 flex-1 border border-line bg-surface px-3" value={name} onChange={(event) => setName(event.target.value)} placeholder="Nama key" aria-label="Nama key" />
            <button className="btn-accent h-11 px-4" type="submit">
              Buat key
            </button>
          </form>
          {freshKey ? (
            <div className="mt-3 flex flex-wrap items-center gap-2 border border-line bg-surface px-3 py-3">
              <p className="small">Key ini hanya tampil sekali.</p>
              <code className="mono">{freshKey}</code>
              <button
                className="inline-flex h-9 items-center gap-1 border border-line px-2 small"
                onClick={() => void navigator.clipboard.writeText(freshKey)}
              >
                <Copy size={14} strokeWidth={1.5} /> Salin
              </button>
            </div>
          ) : null}
          <div className="mt-4 overflow-x-auto border border-line">
            <table className="w-full min-w-[760px] text-left">
              <thead className="bg-surface2 small text-muted">
                <tr>
                  {["Prefix", "Nama", "Status", "RPM", "Kuota", "Hari ini", "Terakhir", "Skrip", ""].map((label) => (
                    <th key={label} className="px-3 py-2 font-medium">
                      {label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {keys.map((row) => (
                  <tr key={row.id} className="border-t border-line">
                    <td className="px-3 py-2 mono">{row.prefix}</td>
                    <td className="px-3 py-2 small">{row.name}</td>
                    <td className="px-3 py-2 small">{row.revoked_at ? "Dicabut" : row.active ? "Aktif" : "Nonaktif"}</td>
                    <td className="px-3 py-2 num">{row.rate_limit_rpm}</td>
                    <td className="px-3 py-2 num">{row.quota_chars_per_day.toLocaleString("id-ID")}</td>
                    <td className="px-3 py-2 num">{row.chars_used_today.toLocaleString("id-ID")}</td>
                    <td className="px-3 py-2 small text-muted">{row.last_used_at || "-"}</td>
                    <td className="px-3 py-2 small">{row.script_helper_allowed ? "Ya" : "Tidak"}</td>
                    <td className="px-3 py-2">
                      <div className="flex gap-2">
                        {!row.revoked_at ? (
                          <button
                            className="small underline"
                            onClick={async () => {
                              await api(`/api/keys/${row.id}`, { method: "PATCH", body: JSON.stringify({ active: !row.active }) }, headers);
                              await loadAll();
                            }}
                          >
                            {row.active ? "Nonaktifkan" : "Aktifkan"}
                          </button>
                        ) : null}
                        {!row.revoked_at ? (
                          <button
                            className="small text-danger underline"
                            onClick={async () => {
                              await api(`/api/keys/${row.id}`, { method: "DELETE" }, headers);
                              await loadAll();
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
        </section>
      ) : null}

      {tab === "modes" ? (
        <section className="mt-6 grid gap-6 lg:grid-cols-2">
          <ul className="divide-y divide-line border border-line">
            {modes.map((item) => (
              <li key={item.id} className="px-3 py-3">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="h3">{item.name}</p>
                    <p className="small text-muted">
                      {item.id} · {item.builtin ? "bawaan" : "custom"} · {item.active ? "aktif" : "nonaktif"}
                    </p>
                  </div>
                  <div className="flex gap-2">
                    <button
                      className="small underline"
                      onClick={async () => {
                        await api(`/api/modes/${item.id}`, { method: "PATCH", body: JSON.stringify({ active: !item.active }) }, headers);
                        await loadAll();
                      }}
                    >
                      {item.active ? "Nonaktifkan" : "Aktifkan"}
                    </button>
                    {!item.builtin ? (
                      <button
                        className="small text-danger underline"
                        onClick={async () => {
                          await api(`/api/modes/${item.id}`, { method: "DELETE" }, headers);
                          await loadAll();
                        }}
                      >
                        Hapus
                      </button>
                    ) : (
                      <button
                        className="small underline"
                        onClick={() =>
                          setDraft({
                            ...emptyMode,
                            id: `${item.id}_salinan`,
                            name: `${item.name} salinan`,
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
              </li>
            ))}
          </ul>
          <form
            className="space-y-3 border border-line bg-surface p-4"
            onSubmit={async (event) => {
              event.preventDefault();
              try {
                await api("/api/modes", { method: "POST", body: JSON.stringify(draft) }, headers);
                setDraft(emptyMode);
                await loadAll();
                toast("Mode tersimpan.", "ok");
              } catch (error) {
                toast(error instanceof ApiRequestError ? error.message : "Gagal menyimpan mode.");
              }
            }}
          >
            <p className="h3">Mode baru</p>
            <Field label="ID" value={draft.id} onChange={(value) => setDraft({ ...draft, id: value })} />
            <Field label="Nama" value={draft.name} onChange={(value) => setDraft({ ...draft, name: value })} />
            <Field label="Deskripsi" value={draft.description} onChange={(value) => setDraft({ ...draft, description: value })} />
            <label className="block small">
              Style
              <textarea className="mt-1 min-h-20 w-full border border-line bg-transparent p-2" value={draft.style} onChange={(event) => setDraft({ ...draft, style: event.target.value })} />
            </label>
            <label className="block small">
              Suara default
              <select className="mt-1 h-10 w-full border border-line bg-surface" value={draft.default_voice} onChange={(event) => setDraft({ ...draft, default_voice: event.target.value })}>
                {presets.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="block small">
              Profil normalisasi
              <select className="mt-1 h-10 w-full border border-line bg-surface" value={draft.normalizer_profile} onChange={(event) => setDraft({ ...draft, normalizer_profile: event.target.value })}>
                {profiles.map((item) => (
                  <option key={item}>{item}</option>
                ))}
              </select>
            </label>
            <Field label="Contoh teks" value={draft.sample_text} onChange={(value) => setDraft({ ...draft, sample_text: value })} />
            <button className="btn-accent h-11 px-4" type="submit">
              Simpan mode
            </button>
          </form>
        </section>
      ) : null}

      {tab === "lexicon" ? (
        <section className="mt-6 grid gap-6 lg:grid-cols-2">
          <div>
            <form
              className="flex flex-wrap gap-2"
              onSubmit={async (event) => {
                event.preventDefault();
                try {
                  await api("/api/lexicon", { method: "POST", body: JSON.stringify({ term, replacement, type: lexType }) }, headers);
                  setTerm("");
                  setReplacement("");
                  await loadAll();
                } catch (error) {
                  toast(error instanceof ApiRequestError ? error.message : "Gagal menambah kamus.");
                }
              }}
            >
              <input className="h-11 w-28 border border-line bg-surface px-2" value={term} onChange={(event) => setTerm(event.target.value)} placeholder="Istilah" aria-label="Istilah" />
              <input className="h-11 min-w-0 flex-1 border border-line bg-surface px-2" value={replacement} onChange={(event) => setReplacement(event.target.value)} placeholder="Ucapan" aria-label="Ucapan" />
              <select className="h-11 border border-line bg-surface px-2" value={lexType} onChange={(event) => setLexType(event.target.value)}>
                <option value="singkatan">singkatan</option>
                <option value="akronim">akronim</option>
                <option value="istilah">istilah</option>
              </select>
              <button className="h-11 border border-line px-3" type="submit">
                Tambah
              </button>
            </form>
            <ul className="mt-3 max-h-[480px] divide-y divide-line overflow-auto border border-line">
              {lexicon.map((item) => (
                <li key={`${item.source}-${item.id}-${item.term}`} className="flex items-center justify-between gap-3 px-3 py-2">
                  <span className="small">
                    <span className="mono">{item.term}</span> → {item.replacement}{" "}
                    <span className="text-muted">({item.source})</span>
                  </span>
                  {item.id ? (
                    <button
                      className="small text-danger"
                      onClick={async () => {
                        await api(`/api/lexicon/${item.id}`, { method: "DELETE" }, headers);
                        await loadAll();
                      }}
                    >
                      Hapus
                    </button>
                  ) : null}
                </li>
              ))}
            </ul>
          </div>
          <div className="border border-line bg-surface p-4">
            <p className="h3">Uji normalisasi</p>
            <textarea className="mt-3 min-h-24 w-full border border-line bg-transparent p-2" value={probe} onChange={(event) => setProbe(event.target.value)} />
            <button
              className="mt-3 h-10 border border-line px-3 small"
              onClick={async () => {
                try {
                  const data = await api<{ normalized_text: string }>("/api/normalize", { method: "POST", body: JSON.stringify({ text: probe }) }, headers);
                  setProbeOut(data.normalized_text);
                } catch (error) {
                  toast(error instanceof ApiRequestError ? error.message : "Uji gagal.");
                }
              }}
            >
              Lihat hasil
            </button>
            {probeOut ? <p className="mt-3 small">{probeOut}</p> : null}
          </div>
        </section>
      ) : null}

      {tab === "usage" && summary ? (
        <section className="mt-6">
          <div className="grid gap-3 sm:grid-cols-2">
            <Stat label="Hari ini" value={`${summary.today.requests} permintaan · ${summary.today.tts_chars.toLocaleString("id-ID")} karakter`} />
            <Stat label="Bulan ini" value={`${summary.month.requests} permintaan · ${summary.month.tts_chars.toLocaleString("id-ID")} karakter`} />
          </div>
          <p className="mt-3 small text-muted">{summary.currency_note}</p>
          <ul className="mt-4 space-y-2">
            {summary.by_day.map((row) => (
              <li key={row.date} className="grid grid-cols-[110px_1fr_80px] items-center gap-3">
                <span className="mono">{row.date}</span>
                <span className="h-2 bg-surface2">
                  <span className="block h-2 bg-accent" style={{ width: `${Math.max(4, (row.tts_chars / maxDay) * 100)}%` }} />
                </span>
                <span className="num text-right">{row.tts_chars}</span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      <Toasts items={toasts} />
    </main>
  );
}

function Field({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  return (
    <label className="block small">
      {label}
      <input className="mt-1 h-10 w-full border border-line bg-transparent px-2" value={value} onChange={(event) => onChange(event.target.value)} />
    </label>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="border border-line bg-surface p-4">
      <p className="micro text-muted">{label}</p>
      <p className="mt-2">{value}</p>
    </div>
  );
}
