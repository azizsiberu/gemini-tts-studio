import * as Tooltip from "@radix-ui/react-tooltip";
import { Eye, EyeOff, Play } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useMemo, useState } from "react";
import { CodePanel } from "../components/CodePanel";
import { Player } from "../components/Player";
import { Toasts, type ToastItem } from "../components/Toast";
import { WaveMark } from "../components/WaveMark";
import { api, ApiRequestError } from "../lib/api";
import type { Expression, Health, Mode, Preset, TtsResult, Usage } from "../lib/types";

type HistoryItem = {
  id: string;
  url: string;
  mime: string;
  filename: string;
  meta: string;
  text: string;
};

const AGES = [
  { id: "semua", label: "Semua" },
  { id: "anak", label: "Anak" },
  { id: "remaja", label: "Remaja" },
  { id: "dewasa", label: "Dewasa" },
  { id: "lansia", label: "Lansia" },
];

const GENDERS = [
  { id: "semua", label: "Semua" },
  { id: "laki-laki", label: "Laki-laki" },
  { id: "perempuan", label: "Perempuan" },
];

export function Studio() {
  const reduce = useReducedMotion();
  const [presets, setPresets] = useState<Preset[]>([]);
  const [expressions, setExpressions] = useState<Expression[]>([]);
  const [modes, setModes] = useState<Mode[]>([]);
  const [models, setModels] = useState<string[]>([]);
  const [health, setHealth] = useState<Health | null>(null);
  const [apiKey, setApiKey] = useState(() => sessionStorage.getItem("tts_api_key") || "");
  const [showKey, setShowKey] = useState(false);
  const [modeId, setModeId] = useState<string | null>(null);
  const [voiceId, setVoiceId] = useState("dewasa_laki");
  const [expression, setExpression] = useState("normal");
  const [style, setStyle] = useState("");
  const [text, setText] = useState("Selamat pagi, ini kabar terbaru hari ini.");
  const [format, setFormat] = useState("wav");
  const [model, setModel] = useState("gemini-3.8-flash-lite-tts");
  const [age, setAge] = useState("semua");
  const [gender, setGender] = useState("semua");
  const [previewOn, setPreviewOn] = useState(false);
  const [preview, setPreview] = useState("");
  const [usage, setUsage] = useState<Usage | null>(null);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState("");
  const [current, setCurrent] = useState<HistoryItem | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [undo, setUndo] = useState<{ voice: string; name: string } | null>(null);

  const mode = modes.find((item) => item.id === modeId) || null;
  const limit = mode?.max_text_chars || 2500;
  const ratio = text.length / limit;

  useEffect(() => {
    api<{ presets: Preset[]; expressions: Expression[]; models: string[]; default_model: string }>("/api/voices").then((data) => {
      setPresets(data.presets);
      setExpressions(data.expressions);
      setModels(data.models);
      setModel(data.default_model);
    });
    api<{ modes: Mode[] }>("/api/modes").then((data) => setModes(data.modes));
    api<Health>("/api/health").then(setHealth).catch(() => setHealth(null));
  }, []);

  useEffect(() => {
    sessionStorage.setItem("tts_api_key", apiKey);
    if (!apiKey) {
      setUsage(null);
      return;
    }
    api<Usage>("/api/me/usage", {}, { "X-API-Key": apiKey })
      .then(setUsage)
      .catch(() => setUsage(null));
  }, [apiKey]);

  useEffect(() => {
    if (!previewOn || !apiKey || !text.trim()) {
      setPreview("");
      return;
    }
    const handle = window.setTimeout(() => {
      api<{ normalized_text: string }>(
        "/api/normalize",
        { method: "POST", body: JSON.stringify({ text, mode: modeId, normalize: true }) },
        { "X-API-Key": apiKey },
      )
        .then((data) => setPreview(data.normalized_text))
        .catch((error: unknown) => toast(error instanceof ApiRequestError ? error.message : "Pratinjau gagal.", "danger"));
    }, 400);
    return () => window.clearTimeout(handle);
  }, [previewOn, apiKey, text, modeId]);

  useEffect(() => {
    if (!undo) return;
    const handle = window.setTimeout(() => setUndo(null), 5000);
    return () => window.clearTimeout(handle);
  }, [undo]);

  function toast(message: string, tone: "ok" | "danger" = "ok") {
    const id = Date.now();
    setToasts((items) => [...items, { id, message, tone }].slice(-3));
    window.setTimeout(() => setToasts((items) => items.filter((item) => item.id !== id)), 4200);
  }

  function chooseMode(next: Mode) {
    const previous = voiceId;
    setModeId(next.id);
    setExpression(next.default_expression);
    if (next.recommended_model) setModel(next.recommended_model);
    if (next.recommended_format) setFormat(next.recommended_format === "wav_8k_mulaw" ? "wav_8k_mulaw" : next.recommended_format);
    if (next.default_voice && next.default_voice !== voiceId) {
      setVoiceId(next.default_voice);
      const name = presets.find((item) => item.id === next.default_voice)?.name || next.default_voice;
      setUndo({ voice: previous, name });
    }
  }

  async function generate() {
    if (!apiKey) {
      toast("Isi App API Key dulu. Key dibuat dari panel admin.", "danger");
      return;
    }
    if (!text.trim()) {
      toast("Teks masih kosong.", "danger");
      return;
    }
    if (text.length > limit) {
      toast(`Teks melewati batas ${limit.toLocaleString("id-ID")} karakter.`, "danger");
      return;
    }
    setBusy(true);
    const estimate = Math.max(1, Math.ceil(text.length / 800));
    let step = 1;
    setProgress(`Menyusun audio 1/${estimate}`);
    const timer = window.setInterval(() => {
      step = Math.min(estimate, step + 1);
      setProgress(`Menyusun audio ${step}/${estimate}`);
    }, 700);
    try {
      const result = await api<TtsResult>(
        "/api/tts",
        {
          method: "POST",
          body: JSON.stringify({
            text,
            mode: modeId,
            voice: voiceId,
            expression: style.trim() ? undefined : expression,
            style: style.trim() || undefined,
            model,
            format,
            response: "json",
          }),
        },
        { "X-API-Key": apiKey },
      );
      const bytes = Uint8Array.from(atob(result.audio_base64), (char) => char.charCodeAt(0));
      const mime = result.format === "mp3" ? "audio/mpeg" : result.format === "ogg" ? "audio/ogg" : "audio/wav";
      const url = URL.createObjectURL(new Blob([bytes], { type: mime }));
      const item: HistoryItem = {
        id: result.id,
        url,
        mime,
        filename: `${result.id}.${result.format === "wav_8k_mulaw" ? "wav" : result.format}`,
        meta: `${result.model} · ${result.mode || "tanpa mode"} · ${result.voice || result.voice_name} · ${result.cached ? "cache" : "baru"} · ${result.duration_s} dtk`,
        text,
      };
      setCurrent(item);
      setHistory((items) => [item, ...items].slice(0, 10));
      if (usage) {
        setUsage({
          ...usage,
          chars_remaining: result.quota_remaining,
          chars_used_today: usage.quota_chars_per_day - result.quota_remaining,
        });
      }
      if (result.warnings.includes("arabic_script_detected")) {
        toast("Teks Arab terdeteksi. Dengarkan dulu sebelum dipakai.", "ok");
      }
    } catch (error) {
      toast(error instanceof ApiRequestError ? error.message : "Generate gagal.", "danger");
    } finally {
      window.clearInterval(timer);
      setBusy(false);
      setProgress("");
    }
  }

  const visibleVoices = presets.filter((item) => {
    if (age !== "semua" && item.age_group !== age) return false;
    if (gender !== "semua" && item.gender !== gender) return false;
    return true;
  });

  const counterClass = ratio > 1 ? "text-danger" : ratio >= 0.9 ? "text-warn" : "text-muted";

  const fade = (delay: number) =>
    reduce
      ? {}
      : {
          initial: { opacity: 0, y: 8 },
          animate: { opacity: 1, y: 0 },
          transition: { duration: 0.24, ease: [0.22, 1, 0.36, 1] as const, delay },
        };

  const snippet = useMemo(
    () => ({
      text,
      mode: modeId,
      voice: voiceId,
      expression,
      style,
      model,
      format,
    }),
    [text, modeId, voiceId, expression, style, model, format],
  );

  return (
    <Tooltip.Provider delayDuration={250}>
      <main className="mx-auto max-w-studio px-4 pb-28 md:px-6">
        <motion.h1 className="display mt-8" {...fade(0)}>
          Teks menjadi suara.
        </motion.h1>
        <motion.p className="mt-3 max-w-xl text-muted" {...fade(0.04)}>
          Pilih mode dan suara, lalu generate. Kunci Gemini tetap di server.
          {health?.gemini_mock ? " Mode mock aktif, audio berupa nada uji." : ""}
        </motion.p>

        <div className="mt-8 grid items-start gap-6 lg:grid-cols-12">
          <motion.section className="space-y-4 lg:col-span-7" {...fade(0.08)}>
            <label className="block border border-line bg-surface p-4">
              <span className="micro text-muted">Naskah</span>
              <textarea
                value={text}
                onChange={(event) => setText(event.target.value)}
                onKeyDown={(event) => {
                  if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
                    event.preventDefault();
                    void generate();
                  }
                }}
                className="mt-3 min-h-[240px] w-full resize-y bg-transparent outline-none"
                aria-label="Teks yang akan dibaca"
              />
              <span className="mt-3 flex flex-wrap items-center justify-end gap-4">
                <span className={`num small ${counterClass}`}>
                  {text.length.toLocaleString("id-ID")} / {limit.toLocaleString("id-ID")}
                </span>
                <span className="num small text-muted">
                  Sisa kuota {usage ? usage.chars_remaining.toLocaleString("id-ID") : "-"}
                </span>
              </span>
            </label>

            <div className="flex flex-wrap items-center gap-3">
              <label className="inline-flex items-center gap-2 small">
                <input type="checkbox" checked={previewOn} onChange={(event) => setPreviewOn(event.target.checked)} />
                Pratinjau normalisasi
              </label>
              {health?.script_helper_enabled ? (
                <p className="small text-muted">Rapikan jadi naskah ada di endpoint /api/script. Hasilnya tetap direview dulu.</p>
              ) : null}
            </div>
            {previewOn && preview ? (
              <div className="border border-line bg-surface2 p-4 small">
                <p className="micro mb-2 text-muted">Hasil normalisasi</p>
                <p>
                  {diffWords(text, preview).map((part, index) =>
                    part.changed ? (
                      <span key={index} className="underline decoration-accent decoration-1 underline-offset-4">
                        {part.token}
                      </span>
                    ) : (
                      <span key={index}>{part.token}</span>
                    ),
                  )}
                </p>
              </div>
            ) : null}

            <div className="sticky bottom-3 z-10 bg-bg/95 py-2 lg:static lg:bg-transparent lg:py-0">
              <button
                className="btn-accent relative h-12 w-full disabled:opacity-60 sm:w-auto sm:min-w-56"
                disabled={busy}
                onClick={() => void generate()}
              >
                {busy ? progress || "Menyusun audio" : "Generate"}
                {busy ? <span className="absolute inset-x-0 bottom-0 h-0.5 bg-ink/50" /> : null}
              </button>
              <p className="sr-only" aria-live="polite">
                {progress}
              </p>
            </div>

            {current ? (
              <Player
                url={current.url}
                mime={current.mime}
                filename={current.filename}
                meta={current.meta}
                onCopy={() => {
                  void navigator.clipboard.writeText(`${current.id}\n${current.meta}`);
                  toast("Info permintaan tersalin.");
                }}
              />
            ) : (
              <div className="border border-dashed border-line px-4 py-8 text-muted small">Audio akan tampil di sini.</div>
            )}

            {history.length > 0 ? (
              <div>
                <p className="micro mb-2 text-muted">Sesi ini</p>
                <ul className="divide-y divide-line border border-line">
                  {history.map((item) => (
                    <li key={item.id}>
                      <button className="flex w-full items-center justify-between gap-3 px-3 py-2 text-left" onClick={() => setCurrent(item)}>
                        <span className="small line-clamp-1">{item.text}</span>
                        <span className="mono shrink-0 text-muted">{item.id.slice(0, 12)}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </motion.section>

          <motion.aside className="space-y-4 lg:col-span-5" {...fade(0.12)}>
            <section className="border border-line bg-surface p-4">
              <p className="micro text-muted">App API Key</p>
              <div className="mt-3 flex gap-2">
                <input
                  className="mono h-11 min-w-0 flex-1 border border-line bg-transparent px-3"
                  type={showKey ? "text" : "password"}
                  value={apiKey}
                  autoComplete="off"
                  placeholder="gtts_..."
                  aria-label="App API Key"
                  onChange={(event) => setApiKey(event.target.value.trim())}
                />
                <button className="grid h-11 w-11 place-items-center border border-line" onClick={() => setShowKey((value) => !value)} aria-label={showKey ? "Sembunyikan key" : "Tampilkan key"}>
                  {showKey ? <EyeOff size={16} strokeWidth={1.5} /> : <Eye size={16} strokeWidth={1.5} />}
                </button>
              </div>
              <p className="mt-2 small text-muted">Disimpan di tab ini saja. Tidak ada tombol buat key di halaman publik.</p>
            </section>

            <section className="border border-line bg-surface p-4">
              <div className="flex items-center justify-between gap-3">
                <p className="micro text-muted">Mode</p>
                {mode ? (
                  <button className="small text-muted" onClick={() => setModeId(null)}>
                    Lepas mode
                  </button>
                ) : null}
              </div>
              <div className="mt-3 flex gap-2 overflow-x-auto lg:hidden">
                {modes.map((item) => (
                  <button
                    key={item.id}
                    className={`h-10 shrink-0 border px-3 small ${modeId === item.id ? "border-accent bg-accentSoft" : "border-line"}`}
                    onClick={() => chooseMode(item)}
                  >
                    {item.name}
                  </button>
                ))}
              </div>
              <ul className="mt-3 hidden divide-y divide-line border border-line lg:block">
                {modes.map((item) => (
                  <li key={item.id}>
                    <button
                      className={`w-full px-3 py-3 text-left ${modeId === item.id ? "bg-accentSoft" : ""}`}
                      onClick={() => chooseMode(item)}
                      aria-pressed={modeId === item.id}
                    >
                      <span className="block h3">{item.name}</span>
                      <span className="small text-muted">{item.description}</span>
                    </button>
                  </li>
                ))}
              </ul>
              {mode ? (
                <div className="mt-3 space-y-2 small text-muted">
                  <p>
                    Jeda paragraf {mode.paragraph_gap_ms} ms. Ekspresi default {mode.default_expression}. Suara default{" "}
                    {presets.find((item) => item.id === mode.default_voice)?.name || mode.default_voice}.
                  </p>
                  <button className="h-10 border border-line px-3 text-ink" onClick={() => setText(mode.sample_text)}>
                    Pakai contoh teks
                  </button>
                </div>
              ) : null}
              {undo ? (
                <p className="mt-3 small">
                  Suara diganti ke {undo.name}.{" "}
                  <button
                    className="underline"
                    onClick={() => {
                      setVoiceId(undo.voice);
                      setUndo(null);
                    }}
                  >
                    Batalkan
                  </button>
                </p>
              ) : null}
            </section>

            <section className="border border-line bg-surface p-4">
              <p className="micro text-muted">Suara</p>
              <div className="mt-3 flex flex-wrap gap-2" role="radiogroup" aria-label="Usia">
                {AGES.map((item) => (
                  <Seg key={item.id} active={age === item.id} onClick={() => setAge(item.id)} label={item.label} />
                ))}
              </div>
              <div className="mt-2 flex flex-wrap gap-2" role="radiogroup" aria-label="Gender, perlu diverifikasi dengan mendengar">
                {GENDERS.map((item) => (
                  <Seg key={item.id} active={gender === item.id} onClick={() => setGender(item.id)} label={item.label} />
                ))}
              </div>
              <div className="relative mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
                {visibleVoices.map((item) => {
                  const selected = item.id === voiceId;
                  return (
                    <button
                      key={item.id}
                      className={`relative border p-3 text-left ${selected ? "border-accent bg-accentSoft" : "border-line hover:border-lineStrong"}`}
                      onClick={() => setVoiceId(item.id)}
                      aria-pressed={selected}
                    >
                      <span className="flex items-start justify-between gap-2">
                        <span className="h3">{item.name}</span>
                        {item.beta ? <span className="micro border border-line px-1.5 py-0.5 text-muted">Beta</span> : null}
                      </span>
                      <span className="micro mt-1 block text-muted">
                        {item.age_group} · {item.gender} · {item.descriptor}
                      </span>
                      <span className="mt-2 block small text-muted">{item.description}</span>
                      <span className="mt-3 block">
                        <WaveMark seed={item.id} />
                      </span>
                      <span className="mt-2 inline-flex items-center gap-1 small text-muted">
                        <Play size={12} strokeWidth={1.5} />
                        {item.sample_audio_url ? "Sampel tersedia" : "Sampel belum direkam"}
                      </span>
                    </button>
                  );
                })}
              </div>
            </section>

            <section className="border border-line bg-surface p-4">
              <p className="micro text-muted">Ekspresi</p>
              <div className={`mt-3 grid grid-cols-3 gap-2 ${style.trim() ? "opacity-40" : ""}`} role="radiogroup" aria-label="Ekspresi">
                {expressions.map((item) => (
                  <Tooltip.Root key={item.id}>
                    <Tooltip.Trigger asChild>
                      <button
                        role="radio"
                        aria-checked={expression === item.id && !style.trim()}
                        disabled={Boolean(style.trim())}
                        className={`h-11 border small ${expression === item.id && !style.trim() ? "border-accent bg-accentSoft" : "border-line"}`}
                        onClick={() => setExpression(item.id)}
                      >
                        {item.name}
                      </button>
                    </Tooltip.Trigger>
                    {style.trim() ? (
                      <Tooltip.Portal>
                        <Tooltip.Content className="border border-line bg-surface px-2 py-1 small shadow-lift" sideOffset={6}>
                          Ditimpa oleh style custom
                        </Tooltip.Content>
                      </Tooltip.Portal>
                    ) : null}
                  </Tooltip.Root>
                ))}
              </div>
              <label className="mt-4 block">
                <span className="small text-muted">Style custom, maks 300 karakter</span>
                <textarea
                  value={style}
                  maxLength={300}
                  onChange={(event) => setStyle(event.target.value)}
                  className="mt-2 min-h-20 w-full border border-line bg-transparent p-3 outline-none"
                />
              </label>
            </section>

            <section className="border border-line bg-surface p-4">
              <p className="micro text-muted">Opsi</p>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                <label className="block small">
                  Model
                  <select className="mt-1 h-11 w-full border border-line bg-surface px-2" value={model} onChange={(event) => setModel(event.target.value)}>
                    {models.map((item) => (
                      <option key={item}>{item}</option>
                    ))}
                  </select>
                </label>
                <label className="block small">
                  Format
                  <select className="mt-1 h-11 w-full border border-line bg-surface px-2" value={format} onChange={(event) => setFormat(event.target.value)}>
                    <option value="wav">WAV</option>
                    <option value="mp3">MP3</option>
                    <option value="ogg">OGG</option>
                    <option value="wav_8k_mulaw">WAV 8 kHz mulaw</option>
                  </select>
                </label>
              </div>
            </section>
          </motion.aside>
        </div>

        <motion.div className="mt-16 lg:mt-24" {...fade(0.16)}>
          <CodePanel input={snippet} apiKey={apiKey} />
        </motion.div>
        <p className="mt-8 small text-muted">Kuota dihitung per key dan reset pukul 00.00 WIB. Cache hit tidak memotong kuota.</p>
      </main>
      <Toasts items={toasts} />
    </Tooltip.Provider>
  );
}

function Seg({ active, label, onClick }: { active: boolean; label: string; onClick: () => void }) {
  return (
    <button
      role="radio"
      aria-checked={active}
      onClick={onClick}
      className={`h-10 border px-3 small ${active ? "border-accent bg-accentSoft" : "border-line"}`}
    >
      {label}
    </button>
  );
}

function diffWords(source: string, normalized: string) {
  const left = source.split(/(\s+)/);
  const right = normalized.split(/(\s+)/);
  return right.map((token, index) => ({
    token,
    changed: Boolean(token.trim()) && token !== left[index],
  }));
}
