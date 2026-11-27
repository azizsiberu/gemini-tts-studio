import * as Tooltip from "@radix-ui/react-tooltip";
import { Check, Copy, Download, Eye, EyeOff, Pause, Play } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import WaveSurfer from "wavesurfer.js";
import { CodePanel } from "../components/CodePanel";
import { Header, Toast } from "../components/Header";
import { api } from "../lib/api";
import { buildSnippets } from "../lib/snippets";
import type { Health, Mode, Preset, TTSJson, Usage, VoicesPayload } from "../lib/types";
import { ApiError } from "../lib/types";

const AGES = [
  { id: "semua", label: "Semua" },
  { id: "dewasa", label: "Dewasa" },
  { id: "remaja", label: "Remaja" },
  { id: "anak", label: "Anak" },
  { id: "lansia", label: "Lansia" },
];
const GENDERS = [
  { id: "semua", label: "Semua" },
  { id: "laki-laki", label: "Laki-laki" },
  { id: "perempuan", label: "Perempuan" },
];
const SPEEDS = [0.75, 1, 1.25, 1.5];
const WARNING_TEXT: Record<string, string> = {
  arabic_script_detected: "Teks Arab terdeteksi. Disarankan transliterasi Latin, lalu uji dengar.",
};

type Clip = {
  id: string;
  url: string;
  blob: Blob;
  format: string;
  meta: string;
  cached: boolean;
  duration: number;
};

function limitFor(modeId: string) {
  return modeId === "audiobook" ? 20000 : 2500;
}

export function StudioPage() {
  const reduce = useReducedMotion();
  const seeded = useRef(false);
  const [health, setHealth] = useState<Health | null>(null);
  const [catalog, setCatalog] = useState<VoicesPayload | null>(null);
  const [modes, setModes] = useState<Mode[]>([]);
  const [apiKey, setApiKey] = useState(() => sessionStorage.getItem("studio_api_key") || "");
  const [showKey, setShowKey] = useState(false);
  const [text, setText] = useState("");
  const [modeId, setModeId] = useState("");
  const [voiceId, setVoiceId] = useState("dewasa_laki");
  const [expression, setExpression] = useState("normal");
  const [customStyle, setCustomStyle] = useState("");
  const [model, setModel] = useState("gemini-3.8-flash-lite-tts");
  const [format, setFormat] = useState("mp3");
  const [age, setAge] = useState("semua");
  const [gender, setGender] = useState("semua");
  const [previewOn, setPreviewOn] = useState(false);
  const [normalized, setNormalized] = useState("");
  const [usage, setUsage] = useState<Usage | null>(null);
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [voiceNote, setVoiceNote] = useState<string | null>(null);
  const [undoVoice, setUndoVoice] = useState<string | null>(null);
  const [clip, setClip] = useState<Clip | null>(null);
  const [history, setHistory] = useState<Clip[]>([]);
  const [status, setStatus] = useState("Siap.");

  useEffect(() => {
    api<Health>("/api/health").then(setHealth).catch(() => setToast("Server tidak merespons."));
    api<VoicesPayload>("/api/voices").then((data) => {
      setCatalog(data);
      setModel(data.default_model);
    });
    api<{ modes: Mode[] }>("/api/modes").then((data) => setModes(data.modes));
  }, []);

  useEffect(() => {
    if (!modes.length || seeded.current) return;
    seeded.current = true;
    const berita = modes.find((item) => item.id === "berita");
    if (!berita) return;
    setModeId(berita.id);
    setVoiceId(berita.default_voice);
    setExpression(berita.default_expression);
    setText(berita.sample_text);
    setFormat(berita.recommended_format || "mp3");
  }, [modes]);

  useEffect(() => {
    sessionStorage.setItem("studio_api_key", apiKey);
    if (!apiKey) {
      setUsage(null);
      return;
    }
    api<Usage>("/api/me/usage", {}, { "X-API-Key": apiKey })
      .then(setUsage)
      .catch(() => setUsage(null));
  }, [apiKey, clip]);

  useEffect(() => {
    if (!previewOn || !text.trim()) {
      setNormalized("");
      return;
    }
    const handle = window.setTimeout(() => {
      const headers: Record<string, string> = {};
      if (apiKey) headers["X-API-Key"] = apiKey;
      api<{ normalized_text: string }>("/api/normalize", { method: "POST", body: JSON.stringify({ text, mode: modeId || null }) }, headers)
        .then((data) => setNormalized(data.normalized_text))
        .catch((error: unknown) => {
          if (error instanceof ApiError) setToast(error.message);
        });
    }, 350);
    return () => window.clearTimeout(handle);
  }, [previewOn, text, modeId, apiKey]);

  const mode = modes.find((item) => item.id === modeId) || null;
  const presets = catalog?.presets ?? [];
  const visible = presets.filter((item) => (age === "semua" || item.age_group === age) && (gender === "semua" || item.gender === gender));
  const limit = limitFor(modeId);
  const ratio = text.length / limit;
  const counterClass = text.length > limit ? "text-danger" : ratio >= 0.9 ? "text-warning" : "text-muted";
  const snippets = useMemo(
    () =>
      buildSnippets({
        origin: window.location.origin,
        text,
        mode: modeId,
        voice: voiceId,
        expression,
        style: customStyle,
        model,
        format,
      }),
    [text, modeId, voiceId, expression, customStyle, model, format],
  );

  function selectMode(next: Mode) {
    setModeId(next.id);
    setExpression(next.default_expression);
    if (next.recommended_format) setFormat(next.recommended_format);
    if (next.default_voice && next.default_voice !== voiceId) {
      setUndoVoice(voiceId);
      setVoiceId(next.default_voice);
      const name = presets.find((item) => item.id === next.default_voice)?.name.split(" - ")[0] || next.default_voice;
      setVoiceNote(`Suara diganti ke ${name}.`);
      window.setTimeout(() => setVoiceNote(null), 5000);
    }
  }

  async function generate() {
    if (!apiKey) {
      setToast("Isi App API Key terlebih dahulu. Key dibuat dari panel admin.");
      return;
    }
    setBusy(true);
    setStatus("Menyusun audio.");
    try {
      const body: Record<string, unknown> = {
        text,
        voice: voiceId,
        model,
        format,
        response: "json",
        normalize: true,
      };
      if (modeId) body.mode = modeId;
      if (customStyle.trim()) body.style = customStyle.trim();
      else body.expression = expression;
      const result = await api<TTSJson>("/api/tts", { method: "POST", body: JSON.stringify(body) }, { "X-API-Key": apiKey });
      const binary = Uint8Array.from(atob(result.audio_base64), (char) => char.charCodeAt(0));
      const type = format === "mp3" ? "audio/mpeg" : format === "ogg" ? "audio/ogg" : "audio/wav";
      const blob = new Blob([binary], { type });
      const url = URL.createObjectURL(blob);
      const next: Clip = {
        id: result.id,
        url,
        blob,
        format: result.format,
        meta: `${result.model} · ${result.mode || "tanpa mode"} · ${result.voice} · ${result.cached ? "cache" : "baru"}`,
        cached: result.cached,
        duration: result.duration_s,
      };
      setClip(next);
      setHistory((items) => [next, ...items].slice(0, 10));
      setStatus(`Selesai. ${result.chunks} potongan, ${result.duration_s.toFixed(1)} detik.`);
      if (result.warnings.length) {
        setToast(result.warnings.map((item) => WARNING_TEXT[item] || item).join(" "));
      }
    } catch (error) {
      const message = error instanceof ApiError ? error.message : "Gagal menyusun audio.";
      setToast(message);
      setStatus(message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Tooltip.Provider delayDuration={250}>
      <div className="min-h-screen bg-bg text-ink">
        <Header health={health} />
        <main className="mx-auto max-w-[1200px] px-4 pb-24 md:px-6">
          <motion.header
            className="pb-10 pt-12 md:pt-16"
            initial={reduce ? false : { opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
          >
            <p className="font-sans text-micro uppercase tracking-[0.06em] text-muted">Bahasa Indonesia</p>
            <h1 className="mt-3 font-serif text-[2.5rem] leading-[2.75rem] tracking-[-0.02em] md:text-[3.5rem] md:leading-[3.75rem]">
              Teks menjadi suara.
            </h1>
            <p className="mt-4 max-w-xl text-body text-muted">Pilih mode baca, sunting naskah, lalu dengarkan hasilnya.</p>
          </motion.header>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <section className="flex flex-col gap-6 lg:col-span-7">
              <div className="rounded-panel border border-line bg-surface p-6">
                <div className="mb-3 flex items-center justify-between gap-3">
                  <h2 className="font-sans text-h2 font-medium tracking-[-0.01em]">Naskah</h2>
                  <label className="flex items-center gap-2 text-small text-muted">
                    <input type="checkbox" checked={previewOn} onChange={(event) => setPreviewOn(event.target.checked)} />
                    Pratinjau normalisasi
                  </label>
                </div>
                <textarea
                  value={text}
                  onChange={(event) => setText(event.target.value)}
                  onKeyDown={(event) => {
                    if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
                      event.preventDefault();
                      void generate();
                    }
                  }}
                  className="min-h-[240px] w-full resize-y bg-transparent text-body text-ink outline-none"
                  aria-label="Naskah"
                />
                {previewOn && normalized ? (
                  <div className="mt-4 border-t border-line pt-4">
                    <p className="mb-2 text-micro uppercase tracking-[0.06em] text-muted">Hasil normalisasi</p>
                    <p className="text-body text-ink">
                      {normalized.split(/(\s+)/).map((part, index) => {
                        const source = text.split(/(\s+)/)[index];
                        const changed = source !== part;
                        return (
                          <span key={`${index}-${part}`} className={changed ? "underline decoration-accent decoration-1 underline-offset-4" : ""}>
                            {part}
                          </span>
                        );
                      })}
                    </p>
                  </div>
                ) : null}
                <div className="mt-4 flex items-end justify-between gap-3">
                  <p className="text-small text-muted">Ctrl + Enter untuk menyusun.</p>
                  <p className={`font-mono text-[13px] ${counterClass}`}>
                    {text.length.toLocaleString("id-ID")} / {limit.toLocaleString("id-ID")}
                    {usage ? <span className="ml-3 text-muted">sisa {usage.remaining_chars.toLocaleString("id-ID")}</span> : null}
                  </p>
                </div>
              </div>

              <div className="sticky bottom-0 z-10 -mx-4 border-t border-line bg-bg px-4 py-3 sm:static sm:mx-0 sm:border-0 sm:bg-transparent sm:p-0">
                <button
                  type="button"
                  onClick={() => void generate()}
                  disabled={busy}
                  className="relative h-11 w-full overflow-hidden rounded-control bg-accent text-[15px] font-medium text-[#111110]"
                >
                  {busy ? "Menyusun audio" : "Susun audio"}
                  {busy ? <span className="loadbar absolute inset-x-0 bottom-0 h-px origin-left bg-[#111110]" /> : null}
                </button>
                <p className="sr-only" aria-live="polite">
                  {status}
                </p>
              </div>

              <Player clip={clip} />
              {history.length > 0 ? (
                <div className="rounded-panel border border-line bg-surface p-6">
                  <h2 className="mb-3 text-small text-muted">Riwayat sesi</h2>
                  <ul className="divide-y divide-line">
                    {history.map((item) => (
                      <li key={item.id}>
                        <button type="button" className="flex w-full items-center justify-between py-2 text-left text-small" onClick={() => setClip(item)}>
                          <span className="font-mono">{item.id}</span>
                          <span className="text-muted">{item.meta}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </section>

            <aside className="flex flex-col gap-6 lg:col-span-5">
              <Panel title="App API Key">
                <div className="flex gap-2">
                  <input
                  type={showKey ? "text" : "password"}
                  value={apiKey}
                  onChange={(event) => setApiKey(event.target.value.trim())}
                    className="h-11 w-full rounded-control border border-line bg-transparent px-3 font-mono text-[13px]"
                    aria-label="App API Key"
                    autoComplete="off"
                    placeholder="gtts_"
                  />
                  <button type="button" className="grid h-11 w-11 shrink-0 place-items-center rounded-control border border-line" onClick={() => setShowKey((value) => !value)} aria-label={showKey ? "Sembunyikan key" : "Tampilkan key"}>
                    {showKey ? <EyeOff size={16} strokeWidth={1.5} /> : <Eye size={16} strokeWidth={1.5} />}
                  </button>
                </div>
                <p className="mt-2 text-small text-muted">Disimpan di sesi tab ini. Tidak ada tombol buat key di halaman publik.</p>
              </Panel>

              <Panel title="Mode">
                <div className="flex gap-2 overflow-x-auto lg:flex-col lg:overflow-visible" role="listbox" aria-label="Mode konten">
                  {modes.map((item) => {
                    const selected = item.id === modeId;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => selectMode(item)}
                        className={`min-w-[180px] rounded-panel border px-3 py-3 text-left lg:min-w-0 ${selected ? "border-accent bg-accentSoft" : "border-line hover:border-lineStrong"}`}
                      >
                        <span className="block text-h3">{item.name}</span>
                        <span className="mt-1 hidden text-small text-muted lg:block">{item.description}</span>
                      </button>
                    );
                  })}
                </div>
                {mode ? (
                  <div className="mt-4 border-t border-line pt-4 text-small text-muted">
                    <p>Tempo {mode.tempo}. Ekspresi {mode.default_expression}. Jeda paragraf {mode.paragraph_gap_ms} ms.</p>
                    <div className="mt-3 flex flex-wrap gap-2">
                      <button type="button" className="rounded-control border border-line px-3 py-2 text-ink" onClick={() => setText(mode.sample_text)}>
                        Pakai contoh teks
                      </button>
                      {mode.sample_audio_url ? (
                        <audio controls src={mode.sample_audio_url} className="h-10" />
                      ) : (
                        <span className="self-center">Sampel mode belum direkam.</span>
                      )}
                    </div>
                    {voiceNote ? (
                      <p className="mt-3 text-ink">
                        {voiceNote}{" "}
                        <button
                          type="button"
                          className="underline"
                          onClick={() => {
                            if (undoVoice) setVoiceId(undoVoice);
                            setVoiceNote(null);
                          }}
                        >
                          Batalkan
                        </button>
                      </p>
                    ) : null}
                  </div>
                ) : null}
              </Panel>

              <Panel title="Suara">
                <Segmented value={age} options={AGES} onChange={setAge} label="Usia" />
                <div className="mt-2">
                  <Segmented value={gender} options={GENDERS} onChange={setGender} label="Gender" />
                </div>
                <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  {visible.map((preset) => (
                    <VoiceCard key={preset.id} preset={preset} selected={preset.id === voiceId} onSelect={() => setVoiceId(preset.id)} />
                  ))}
                </div>
              </Panel>

              <Panel title="Ekspresi">
                <Tooltip.Root>
                  <Tooltip.Trigger asChild>
                    <div className={customStyle.trim() ? "opacity-40" : ""}>
                      <Segmented
                        value={expression}
                        options={(catalog?.expressions ?? []).map((item) => ({ id: item.id, label: item.name }))}
                        onChange={setExpression}
                        label="Ekspresi"
                        disabled={Boolean(customStyle.trim())}
                      />
                    </div>
                  </Tooltip.Trigger>
                  {customStyle.trim() ? (
                    <Tooltip.Portal>
                      <Tooltip.Content className="rounded-control border border-line bg-surface px-2 py-1 text-small shadow-lift">
                        Ditimpa oleh style custom
                      </Tooltip.Content>
                    </Tooltip.Portal>
                  ) : null}
                </Tooltip.Root>
                <label className="mt-4 block text-small text-muted">
                  Style custom
                  <textarea
                    value={customStyle}
                    maxLength={300}
                    onChange={(event) => setCustomStyle(event.target.value)}
                    className="mt-1 min-h-[72px] w-full rounded-control border border-line bg-transparent p-3 text-body text-ink"
                  />
                </label>
              </Panel>

              <Panel title="Opsi">
                <label className="block text-small text-muted">
                  Model
                  <select value={model} onChange={(event) => setModel(event.target.value)} className="mt-1 h-11 w-full rounded-control border border-line bg-surface px-3 text-ink">
                    {(catalog?.models ?? [model]).map((item) => (
                      <option key={item} value={item}>
                        {item}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="mt-3 block text-small text-muted">
                  Format
                  <select value={format} onChange={(event) => setFormat(event.target.value)} className="mt-1 h-11 w-full rounded-control border border-line bg-surface px-3 text-ink">
                    <option value="wav">WAV</option>
                    <option value="mp3">MP3</option>
                    <option value="ogg">OGG</option>
                    <option value="wav_8k_mulaw">WAV 8 kHz mu-law</option>
                  </select>
                </label>
              </Panel>
            </aside>
          </div>

          <div className="mt-16 md:mt-24">
            <CodePanel snippets={snippets} />
          </div>
        </main>
        <Toast message={toast} onClose={() => setToast(null)} />
      </div>
    </Tooltip.Provider>
  );
}

function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-panel border border-line bg-surface p-6">
      <h2 className="mb-4 font-sans text-[1.125rem] font-medium leading-[26px]">{title}</h2>
      {children}
    </section>
  );
}

function Segmented({
  value,
  options,
  onChange,
  label,
  disabled,
}: {
  value: string;
  options: { id: string; label: string }[];
  onChange: (id: string) => void;
  label: string;
  disabled?: boolean;
}) {
  return (
    <div role="radiogroup" aria-label={label} className="flex flex-wrap gap-1">
      {options.map((option) => {
        const selected = option.id === value;
        return (
          <button
            key={option.id}
            type="button"
            role="radio"
            aria-checked={selected}
            disabled={disabled}
            onClick={() => onChange(option.id)}
            className={`h-11 rounded-control border px-3 text-small ${selected ? "border-accent bg-accentSoft text-ink" : "border-line text-muted"}`}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}

function VoiceCard({ preset, selected, onSelect }: { preset: Preset; selected: boolean; onSelect: () => void }) {
  return (
    <button
      type="button"
      onClick={onSelect}
      className={`rounded-panel border p-3 text-left ${selected ? "border-accent bg-accentSoft" : "border-line hover:border-lineStrong"}`}
    >
      <div className="flex items-start justify-between gap-2">
        <span className="text-[1.125rem] leading-[26px]">{preset.name.split(" - ")[0]}</span>
        {preset.beta ? <span className="rounded-control border border-line px-1.5 py-0.5 text-micro uppercase tracking-[0.06em]">Beta</span> : null}
      </div>
      <p className="mt-1 text-micro uppercase tracking-[0.06em] text-muted">
        {preset.age_group} · {preset.gender}
      </p>
      <p className="mt-2 text-small text-muted">{preset.blurb}</p>
      <MiniWave />
      {preset.sample_audio_url ? (
        <audio src={preset.sample_audio_url} className="mt-2 h-8 w-full" controls />
      ) : (
        <span className="mt-2 block text-small text-muted">Sampel belum direkam.</span>
      )}
    </button>
  );
}

function MiniWave() {
  const heights = [8, 14, 10, 18, 12, 20, 9, 16, 11, 15];
  return (
    <svg viewBox="0 0 100 24" className="mt-3 h-6 w-full text-muted" aria-hidden="true">
      {heights.map((height, index) => (
        <rect key={index} x={index * 10} y={(24 - height) / 2} width="2" height={height} fill="currentColor" />
      ))}
    </svg>
  );
}

function Player({ clip }: { clip: Clip | null }) {
  const host = useRef<HTMLDivElement>(null);
  const wave = useRef<WaveSurfer | null>(null);
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState("00:00 / 00:00");
  const [speed, setSpeed] = useState(1);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!host.current || !clip) return;
    const styles = getComputedStyle(document.documentElement);
    const instance = WaveSurfer.create({
      container: host.current,
      height: 72,
      barWidth: 2,
      barGap: 2,
      cursorWidth: 1,
      normalize: true,
      waveColor: styles.getPropertyValue("--text-muted").trim() || "#6B6A65",
      progressColor: styles.getPropertyValue("--accent").trim() || "#E5482A",
      cursorColor: styles.getPropertyValue("--accent").trim() || "#E5482A",
    });
    wave.current = instance;
    instance.loadBlob(clip.blob);
    const paint = () => {
      const current = formatTime(instance.getCurrentTime());
      const total = formatTime(instance.getDuration() || clip.duration);
      setTime(`${current} / ${total}`);
    };
    instance.on("timeupdate", paint);
    instance.on("ready", paint);
    instance.on("play", () => setPlaying(true));
    instance.on("pause", () => setPlaying(false));
    instance.on("finish", () => setPlaying(false));
    return () => instance.destroy();
  }, [clip]);

  useEffect(() => {
    wave.current?.setPlaybackRate(speed);
  }, [speed]);

  function toggle() {
    void wave.current?.playPause();
  }

  function onKey(event: KeyboardEvent) {
    if (!wave.current) return;
    if (event.key === " ") {
      event.preventDefault();
      toggle();
    }
    if (event.key === "ArrowRight") wave.current.skip(5);
    if (event.key === "ArrowLeft") wave.current.skip(-5);
  }

  if (!clip) {
    return (
      <section className="rounded-panel border border-line bg-surface p-6">
        <h2 className="font-sans text-[1.125rem] font-medium">Pemutar</h2>
        <p className="mt-6 border-t border-line pt-6 text-body text-muted">Audio akan tampil di sini.</p>
      </section>
    );
  }

  return (
    <section className="rounded-panel border border-line bg-surface p-6" tabIndex={0} onKeyDown={onKey} aria-label="Pemutar audio">
      <div ref={host} />
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button type="button" onClick={toggle} className="grid h-11 w-11 place-items-center rounded-control border border-line" aria-label={playing ? "Jeda" : "Putar"}>
          {playing ? <Pause size={16} strokeWidth={1.5} /> : <Play size={16} strokeWidth={1.5} />}
        </button>
        <span className="font-mono text-[13px]">{time}</span>
        <div className="flex gap-1" role="radiogroup" aria-label="Kecepatan">
          {SPEEDS.map((item) => (
            <button key={item} type="button" onClick={() => setSpeed(item)} className={`h-11 rounded-control border px-2 font-mono text-[13px] ${speed === item ? "border-accent" : "border-line text-muted"}`}>
              {item.toLocaleString("id-ID")}x
            </button>
          ))}
        </div>
        <a className="ml-auto inline-flex h-11 items-center gap-1 rounded-control border border-line px-3 text-small" href={clip.url} download={`suara-${clip.id}.${clip.format === "wav_8k_mulaw" ? "wav" : clip.format}`}>
          <Download size={14} strokeWidth={1.5} /> Unduh
        </a>
        <button
          type="button"
          className="inline-flex h-11 items-center gap-1 rounded-control border border-line px-3 text-small"
          onClick={() => {
            void navigator.clipboard.writeText(`${window.location.origin}/#${clip.id}`);
            setCopied(true);
            window.setTimeout(() => setCopied(false), 1200);
          }}
        >
          {copied ? <Check size={14} strokeWidth={1.5} /> : <Copy size={14} strokeWidth={1.5} />}
          Salin tautan sesi
        </button>
      </div>
      <p className="mt-3 text-small text-muted">{clip.meta}</p>
    </section>
  );
}

function formatTime(value: number) {
  if (!Number.isFinite(value)) return "00:00";
  const total = Math.max(0, Math.floor(value));
  const minutes = String(Math.floor(total / 60)).padStart(2, "0");
  const seconds = String(total % 60).padStart(2, "0");
  return `${minutes}:${seconds}`;
}
