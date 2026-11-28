import * as Tooltip from "@radix-ui/react-tooltip";
import {
  AudioLines,
  ChevronDown,
  ChevronUp,
  Eye,
  EyeOff,
  KeyRound,
  Lock,
  Mic2,
  Pause,
  Play,
  Sliders,
  Sparkles,
  Users,
  Wand2,
} from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useMemo, useRef, useState } from "react";
import { CodePanel } from "../components/CodePanel";
import { Player } from "../components/Player";
import { Toasts, type ToastItem } from "../components/Toast";
import { WaveMark } from "../components/WaveMark";
import { api, ApiRequestError } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { Expression, Health, Mode, Preset, TtsResult, Usage } from "../lib/types";

type HistoryItem = {
  id: string;
  url: string;
  mime: string;
  filename: string;
  meta: string;
  modeLabel: string;
  duration: number;
  text: string;
};

const DEFAULT_SCRIPT =
  "Pukul 07.30 WIB, arus logistik di koridor Pantura terpantau ramai lancar. Pemerintah menyiapkan Rp1,5 triliun untuk perbaikan ruas prioritas, naik 12% dari kuartal lalu.";

const AGES = [
  { id: "semua", label: "Semua" },
  { id: "anak", label: "Anak" },
  { id: "remaja", label: "Remaja" },
  { id: "dewasa", label: "Dewasa" },
  { id: "lansia", label: "Lansia" },
];

const GENDERS = [
  { id: "semua", label: "Semua" },
  { id: "laki-laki", label: "Pria" },
  { id: "perempuan", label: "Wanita" },
];

const FORMATS = [
  { id: "wav", label: "WAV", hint: "Lossless" },
  { id: "mp3", label: "MP3", hint: "Ringan" },
  { id: "ogg", label: "OGG", hint: "Web" },
  { id: "wav_8k_mulaw", label: "IVR 8k", hint: "Telepon" },
];

export function Studio({ go }: { go: (href: string) => void }) {
  const reduce = useReducedMotion();
  const { user, usage: authUsage, setUsage: setAuthUsage, openAuth, refresh: refreshAuth } = useAuth();
  const [presets, setPresets] = useState<Preset[]>([]);
  const [expressions, setExpressions] = useState<Expression[]>([]);
  const [modes, setModes] = useState<Mode[]>([]);
  const [models, setModels] = useState<string[]>([]);
  const [health, setHealth] = useState<Health | null>(null);

  // Optional external API key override for devs testing raw keys
  const [apiKey, setApiKey] = useState(() => sessionStorage.getItem("tts_api_key") || "");
  const [showKey, setShowKey] = useState(false);
  const [showKeyDrawer, setShowKeyDrawer] = useState(false);
  const [keyUsage, setKeyUsage] = useState<Usage | null>(null);

  const [modeId, setModeId] = useState<string | null>("berita");
  const [voiceId, setVoiceId] = useState("narator_berita");
  const [voice2Id, setVoice2Id] = useState("dewasa_perempuan");
  const [editingSpeaker, setEditingSpeaker] = useState<1 | 2>(1);
  const [expression, setExpression] = useState("tegas");
  const [style, setStyle] = useState("");
  const [text, setText] = useState(DEFAULT_SCRIPT);
  const [format, setFormat] = useState("wav");
  const [model, setModel] = useState("gemini-3.8-flash-lite-tts");
  const [age, setAge] = useState("semua");
  const [gender, setGender] = useState("semua");
  const [previewOn, setPreviewOn] = useState(false);
  const [preview, setPreview] = useState("");
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState("");
  const [current, setCurrent] = useState<HistoryItem | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [undo, setUndo] = useState<{ voice: string; name: string } | null>(null);
  const [playingSampleId, setPlayingSampleId] = useState<string | null>(null);
  const sampleAudioRef = useRef<HTMLAudioElement | null>(null);
  const blobUrlsRef = useRef<string[]>([]);

  const mode = modes.find((item) => item.id === modeId) || null;
  const limit = mode?.max_text_chars || 2500;
  const ratio = text.length / limit;
  const hasAuth = Boolean(user || apiKey);
  const effectiveUsage = apiKey ? keyUsage : authUsage;
  const authHeaders: Record<string, string> = apiKey ? { "X-API-Key": apiKey } : {};

  useEffect(() => {
    api<{ presets: Preset[]; expressions: Expression[]; models: string[]; default_model: string }>("/api/voices")
      .then((data) => {
        setPresets(data.presets);
        setExpressions(data.expressions);
        setModels(data.models);
        setModel(data.default_model);
      })
      .catch(() => undefined);
    api<{ modes: Mode[] }>("/api/modes")
      .then((data) => setModes(data.modes))
      .catch(() => undefined);
    api<Health>("/api/health")
      .then(setHealth)
      .catch(() => setHealth(null));
    return () => {
      sampleAudioRef.current?.pause();
      for (const u of blobUrlsRef.current) URL.revokeObjectURL(u);
    };
  }, []);

  useEffect(() => {
    sessionStorage.setItem("tts_api_key", apiKey);
    if (!apiKey) {
      setKeyUsage(null);
      return;
    }
    api<Usage>("/api/me/usage", {}, { "X-API-Key": apiKey })
      .then(setKeyUsage)
      .catch(() => setKeyUsage(null));
  }, [apiKey]);

  useEffect(() => {
    if (!previewOn || !hasAuth || !text.trim()) {
      setPreview("");
      return;
    }
    const handle = window.setTimeout(() => {
      api<{ normalized_text: string }>(
        "/api/normalize",
        { method: "POST", body: JSON.stringify({ text, mode: modeId, normalize: true }) },
        authHeaders,
      )
        .then((data) => setPreview(data.normalized_text))
        .catch((error: unknown) =>
          toast(error instanceof ApiRequestError ? error.message : "Pratinjau normalisasi gagal.", "danger"),
        );
    }, 380);
    return () => window.clearTimeout(handle);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [previewOn, hasAuth, apiKey, user?.id, text, modeId]);

  useEffect(() => {
    if (!undo) return;
    const handle = window.setTimeout(() => setUndo(null), 5000);
    return () => window.clearTimeout(handle);
  }, [undo]);

  function toast(message: string, tone: "ok" | "danger" = "ok") {
    const id = Date.now() + Math.floor(Math.random() * 100);
    setToasts((items) => [...items, { id, message, tone }].slice(-3));
    window.setTimeout(() => setToasts((items) => items.filter((item) => item.id !== id)), 4200);
  }

  function chooseMode(next: Mode | null) {
    if (!next) {
      setModeId(null);
      setEditingSpeaker(1);
      return;
    }
    const previous = voiceId;
    setModeId(next.id);
    setExpression(next.default_expression);
    if (next.recommended_model) setModel(next.recommended_model);
    if (next.recommended_format) {
      setFormat(next.recommended_format === "wav_8k_mulaw" ? "wav_8k_mulaw" : next.recommended_format);
    }
    if (next.default_voice_2) {
      setVoice2Id(next.default_voice_2);
    }
    if (!next.multi_speaker) {
      setEditingSpeaker(1);
    }
    if (next.default_voice && next.default_voice !== voiceId) {
      setVoiceId(next.default_voice);
      const name = presets.find((item) => item.id === next.default_voice)?.name || next.default_voice;
      setUndo({ voice: previous, name });
    }
  }

  function toggleSample(preset: Preset) {
    if (!preset.sample_audio_url) return;
    if (playingSampleId === preset.id && sampleAudioRef.current) {
      sampleAudioRef.current.pause();
      sampleAudioRef.current = null;
      setPlayingSampleId(null);
      return;
    }
    sampleAudioRef.current?.pause();
    const audio = new Audio(preset.sample_audio_url);
    sampleAudioRef.current = audio;
    setPlayingSampleId(preset.id);
    audio.onended = () => setPlayingSampleId(null);
    audio.onerror = () => {
      setPlayingSampleId(null);
      toast("Sampel suara tidak dapat diputar.", "danger");
    };
    void audio.play();
  }

  async function generate() {
    if (!hasAuth) {
      openAuth("login");
      return;
    }
    if (!text.trim()) {
      toast("Tulis atau tempel naskah dulu sebelum render.", "danger");
      return;
    }
    if (text.length > limit) {
      toast(`Naskah melebihi batas ${limit.toLocaleString("id-ID")} karakter untuk mode ini.`, "danger");
      return;
    }
    setBusy(true);
    const estimate = Math.max(1, Math.ceil(text.length / 800));
    let step = 1;
    setProgress(`Meracik audio ${step}/${estimate}…`);
    const timer = window.setInterval(() => {
      step = Math.min(estimate, step + 1);
      setProgress(`Meracik audio ${step}/${estimate}…`);
    }, 700);
    try {
      const bodyPayload: Record<string, unknown> = {
        text,
        mode: modeId,
        expression: style.trim() ? undefined : expression,
        style: style.trim() || undefined,
        model,
        format,
        response: "json",
      };
      if (mode?.multi_speaker) {
        bodyPayload.voices = [voiceId, voice2Id];
      } else {
        bodyPayload.voice = voiceId;
      }

      const result = await api<TtsResult>(
        "/api/tts",
        {
          method: "POST",
          body: JSON.stringify(bodyPayload),
        },
        authHeaders,
      );
      const bytes = Uint8Array.from(atob(result.audio_base64), (char) => char.charCodeAt(0));
      const mime = result.format === "mp3" ? "audio/mpeg" : result.format === "ogg" ? "audio/ogg" : "audio/wav";
      const url = URL.createObjectURL(new Blob([bytes], { type: mime }));
      blobUrlsRef.current.push(url);
      const activeModeName = mode?.name || "Bebas";
      const item: HistoryItem = {
        id: result.id,
        url,
        mime,
        filename: `swara-${result.id.slice(0, 12)}.${result.format === "wav_8k_mulaw" ? "wav" : result.format}`,
        meta: `${result.model} · ${activeModeName} · ${result.voice || result.voice_name} · ${result.cached ? "dari cache" : "render baru"} · ${result.duration_s} dtk`,
        modeLabel: activeModeName,
        duration: result.duration_s,
        text,
      };
      setCurrent(item);
      setHistory((items) => [item, ...items].slice(0, 8));
      if (apiKey && keyUsage) {
        setKeyUsage({
          ...keyUsage,
          chars_remaining: result.quota_remaining,
          chars_used_today: keyUsage.quota_chars_per_day - result.quota_remaining,
        });
      } else if (authUsage) {
        setAuthUsage({
          ...authUsage,
          chars_remaining: result.quota_remaining,
          chars_used_today: authUsage.quota_chars_per_day - result.quota_remaining,
          requests_today: authUsage.requests_today + 1,
        });
      } else if (user) {
        void refreshAuth();
      }
      if (result.warnings.includes("arabic_script_detected")) {
        toast("Aksara Arab terdeteksi—dengarkan pelafalannya sebelum ekspor.", "ok");
      } else {
        toast(result.cached ? "Take diambil instan dari cache." : `Audio selesai (${result.duration_s} dtk).`, "ok");
      }
    } catch (error) {
      toast(error instanceof ApiRequestError ? error.message : "Gagal merender audio.", "danger");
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

  const activeVoiceSlot = mode?.multi_speaker && editingSpeaker === 2 ? voice2Id : voiceId;
  const wordCount = text.trim() ? text.trim().split(/\s+/).length : 0;
  const estSeconds = Math.max(1, Math.round((wordCount / 140) * 60));
  const counterClass = ratio > 1 ? "text-danger" : ratio >= 0.9 ? "text-warn" : "text-muted";

  const fade = (delay: number) =>
    reduce
      ? {}
      : {
          initial: { opacity: 0, y: 12 },
          animate: { opacity: 1, y: 0 },
          transition: { duration: 0.38, ease: [0.22, 1, 0.36, 1] as const, delay },
        };

  const snippet = useMemo(
    () => ({
      text,
      mode: modeId,
      voice: voiceId,
      voice2: voice2Id,
      multiSpeaker: Boolean(mode?.multi_speaker),
      expression,
      style,
      model,
      format,
    }),
    [text, modeId, voiceId, voice2Id, mode?.multi_speaker, expression, style, model, format],
  );

  return (
    <Tooltip.Provider delayDuration={200}>
      <main className="mx-auto max-w-studio px-4 pb-28 pt-8 md:px-6 md:pt-12">
        {/* Framer Hero */}
        <section className="mx-auto max-w-3xl text-center">
          <motion.div {...fade(0)} className="inline-flex items-center gap-2 rounded-full border border-line bg-surface/90 px-3.5 py-1.5 text-[12px] font-medium text-muted shadow-sm">
            <Sparkles size={13} className="text-accent" />
            <span>
              Gemini 3.8 TTS · Pelafalan Bahasa Indonesia
              {health?.gemini_mock ? " · Mode Uji Nada Aktif" : ""}
            </span>
          </motion.div>

          <motion.h1 className="display display-gradient mt-5" {...fade(0.05)}>
            Naskah mentah jadi audio siap tayang.
          </motion.h1>

          <motion.p className="mx-auto mt-4 max-w-xl text-[15px] leading-relaxed text-muted" {...fade(0.1)}>
            Rupiah, jam WIB, singkatan kementerian, hingga jeda napas antar paragraf—dinormalisasi otomatis sebelum
            menyentuh mesin suara.
          </motion.p>

          {!user ? (
            <motion.div className="mt-6 flex flex-wrap items-center justify-center gap-2.5" {...fade(0.14)}>
              <button className="btn-primary h-10 px-5 text-[13.5px]" onClick={() => openAuth("register")}>
                Buka Ruang Kerja Gratis
              </button>
              <button className="btn-ghost h-10 px-5 text-[13.5px]" onClick={() => openAuth("login")}>
                Sudah punya akun? Masuk
              </button>
            </motion.div>
          ) : null}
        </section>

        {/* Quick Mode Bar */}
        <motion.div className="mt-10" {...fade(0.16)}>
          <div className="flex flex-wrap items-center justify-center gap-2">
            <button
              onClick={() => chooseMode(null)}
              className={`h-9 shrink-0 rounded-full border px-3.5 text-[12.5px] font-medium transition-all ${
                modeId === null
                  ? "border-accentBorder bg-accentSoft text-ink shadow-glow"
                  : "border-line bg-surface text-muted hover:border-lineStrong hover:text-ink"
              }`}
            >
              Bebas
            </button>
            {modes.map((item) => {
              const active = modeId === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => chooseMode(item)}
                  className={`h-9 shrink-0 rounded-full border px-3.5 text-[12.5px] font-medium transition-all ${
                    active
                      ? "border-accentBorder bg-accentSoft text-ink shadow-glow"
                      : "border-line bg-surface text-muted hover:border-lineStrong hover:text-ink"
                  }`}
                >
                  {item.name}
                </button>
              );
            })}
          </div>
        </motion.div>

        {/* Main Canvas + Right Inspector */}
        <div className="mt-4 grid items-start gap-5 lg:grid-cols-12">
          {/* LEFT STAGE: Script Canvas + Player + History */}
          <motion.section className="space-y-4 lg:col-span-7" {...fade(0.18)}>
            {!hasAuth ? (
              <div className="f-card flex flex-wrap items-center justify-between gap-3 border-accentBorder/60 bg-accentSoft/60 px-4 py-3">
                <div className="flex items-center gap-2.5">
                  <span className="grid h-8 w-8 shrink-0 place-items-center rounded-xl bg-accent/20 text-accent">
                    <Lock size={14} />
                  </span>
                  <div className="small">
                    <p className="font-medium text-ink">Masuk untuk mulai merender suara</p>
                    <p className="text-[12px] text-muted">
                      Kamu bisa meracik naskah dan suara dulu, lalu masuk sekali klik saat siap ekspor.
                    </p>
                  </div>
                </div>
                <button className="btn-primary h-9 px-4 text-[12.5px]" onClick={() => openAuth("login")}>
                  Masuk / Daftar
                </button>
              </div>
            ) : null}

            {/* Script Editor Canvas */}
            <div className="f-card overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-3">
                <div className="flex items-center gap-2">
                  <span className="h-2 w-2 rounded-full bg-accent" />
                  <span className="text-[12.5px] font-semibold text-ink">
                    {mode ? mode.name : "Naskah Bebas"}
                  </span>
                  {mode?.multi_speaker ? (
                    <span className="inline-flex items-center gap-1 rounded-full bg-violet/15 px-2 py-0.5 text-[10.5px] font-medium text-violet">
                      <Users size={11} /> 2 Pembicara
                    </span>
                  ) : null}
                </div>
                <div className="flex items-center gap-2">
                  {mode?.sample_text ? (
                    <button
                      type="button"
                      onClick={() => setText(mode.sample_text)}
                      className="btn-ghost inline-flex h-8 items-center gap-1.5 px-2.5 text-[12px] text-muted hover:text-ink"
                    >
                      <Wand2 size={12} className="text-accent" />
                      Pakai Contoh
                    </button>
                  ) : null}
                  <button
                    type="button"
                    onClick={() => {
                      if (!hasAuth) {
                        openAuth("login");
                        return;
                      }
                      setPreviewOn((v) => !v);
                    }}
                    className={`inline-flex h-8 items-center gap-1.5 rounded-lg border px-2.5 text-[12px] font-medium transition-colors ${
                      previewOn
                        ? "border-accentBorder bg-accentSoft text-ink"
                        : "border-line bg-surface2 text-muted hover:text-ink"
                    }`}
                  >
                    <AudioLines size={12} />
                    Cek Pelafalan
                  </button>
                </div>
              </div>

              <div className="p-4">
                {mode ? (
                  <p className="mb-3 text-[12px] text-muted">
                    {mode.description} · Jeda paragraf <span className="num text-ink">{mode.paragraph_gap_ms} ms</span>
                  </p>
                ) : null}

                <textarea
                  value={text}
                  onChange={(event) => setText(event.target.value)}
                  onKeyDown={(event) => {
                    if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
                      event.preventDefault();
                      void generate();
                    }
                  }}
                  placeholder="Ketik atau tempel naskah Bahasa Indonesia di sini..."
                  className="min-h-[220px] w-full resize-y bg-transparent text-[15px] leading-[1.7] text-ink placeholder:text-muted/60 outline-none"
                  aria-label="Naskah yang akan dibacakan"
                />

                {undo ? (
                  <div className="mt-2 inline-flex items-center gap-2 rounded-full border border-line bg-surface2 px-3 py-1 text-[12px] text-muted">
                    <span>Suara disesuaikan ke {undo.name}.</span>
                    <button
                      className="font-medium text-accent hover:underline"
                      onClick={() => {
                        setVoiceId(undo.voice);
                        setUndo(null);
                      }}
                    >
                      Kembalikan
                    </button>
                  </div>
                ) : null}
              </div>

              {/* Normalization Live Diff Drawer */}
              {previewOn && preview ? (
                <div className="border-t border-line bg-surface2/55 px-4 py-3.5">
                  <p className="micro mb-1.5 text-accent">Pratinjau Teks Terbaca Mesin</p>
                  <p className="small leading-relaxed text-ink">
                    {diffWords(text, preview).map((part, index) =>
                      part.changed ? (
                        <span
                          key={index}
                          className="rounded bg-accentSoft px-1 py-0.5 font-medium text-accent underline decoration-accent/50 underline-offset-4"
                        >
                          {part.token}
                        </span>
                      ) : (
                        <span key={index}>{part.token}</span>
                      ),
                    )}
                  </p>
                </div>
              ) : null}

              {/* Canvas Telemetry & Render Bar */}
              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line bg-surface2/40 px-4 py-3">
                <div className="flex flex-wrap items-center gap-3 text-[12px] text-muted">
                  <span className={`num font-medium ${counterClass}`}>
                    {text.length.toLocaleString("id-ID")} / {limit.toLocaleString("id-ID")} kar
                  </span>
                  <span className="num">~{estSeconds} dtk</span>
                  {effectiveUsage ? (
                    <span className="hidden num sm:inline">
                      Sisa kuota {effectiveUsage.chars_remaining.toLocaleString("id-ID")}
                    </span>
                  ) : null}
                </div>

                <div className="flex items-center gap-2.5">
                  <span className="hidden rounded-md border border-line bg-surface px-2 py-1 mono text-[10.5px] text-muted sm:inline">
                    Ctrl ↵
                  </span>
                  <button
                    className="btn-primary relative inline-flex h-10 min-w-[152px] items-center justify-center gap-2 overflow-hidden px-5 text-[13.5px] disabled:opacity-60"
                    disabled={busy}
                    onClick={() => void generate()}
                  >
                    <Mic2 size={14} />
                    <span>{busy ? progress || "Meracik audio…" : "Render Suara"}</span>
                    {busy ? (
                      <motion.span
                        className="absolute inset-x-0 bottom-0 h-0.5 bg-white/80"
                        initial={{ x: "-100%" }}
                        animate={{ x: "100%" }}
                        transition={{ repeat: Infinity, duration: 1.1, ease: "linear" }}
                      />
                    ) : null}
                  </button>
                </div>
              </div>
              <p className="sr-only" aria-live="polite">
                {progress}
              </p>
            </div>

            {/* Waveform Deck */}
            {current ? (
              <Player
                url={current.url}
                mime={current.mime}
                filename={current.filename}
                meta={current.meta}
                onCopy={() => {
                  void navigator.clipboard.writeText(`${current.id}\n${current.meta}`);
                  toast("Metadata take tersalin.");
                }}
              />
            ) : (
              <div className="f-card framer-grid flex flex-col items-center justify-center px-6 py-10 text-center">
                <span className="grid h-11 w-11 place-items-center rounded-2xl border border-line bg-surface2 text-muted">
                  <AudioLines size={18} />
                </span>
                <p className="mt-3 text-[13.5px] font-medium text-ink">Belum ada rekaman di meja putar</p>
                <p className="mt-1 max-w-sm small text-muted">
                  Tekan <span className="text-ink font-medium">Render Suara</span> atau{" "}
                  <span className="mono text-ink">Ctrl+Enter</span> untuk mendengar take pertama.
                </p>
              </div>
            )}

            {/* Take History */}
            {history.length > 0 ? (
              <div className="f-card overflow-hidden">
                <div className="flex items-center justify-between border-b border-line px-4 py-2.5">
                  <p className="micro text-muted">Riwayat Take Sesi Ini ({history.length})</p>
                  <span className="text-[11px] text-muted">Klik untuk muat ulang di pemutar</span>
                </div>
                <ul className="divide-y divide-line">
                  {history.map((item) => {
                    const active = current?.id === item.id;
                    return (
                      <li key={item.id}>
                        <button
                          className={`flex w-full items-center justify-between gap-3 px-4 py-2.5 text-left transition-colors ${
                            active ? "bg-accentSoft/60" : "hover:bg-surface2/60"
                          }`}
                          onClick={() => setCurrent(item)}
                        >
                          <div className="min-w-0 flex-1">
                            <p className="truncate small font-medium text-ink">{item.text}</p>
                            <p className="text-[11px] text-muted">
                              {item.modeLabel} · {item.duration} dtk
                            </p>
                          </div>
                          <span className="mono shrink-0 rounded-md border border-line bg-surface2 px-2 py-0.5 text-[11px] text-muted">
                            {item.id.slice(0, 10)}
                          </span>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ) : null}
          </motion.section>

          {/* RIGHT INSPECTOR RAIL */}
          <motion.aside className="space-y-4 lg:col-span-5" {...fade(0.22)}>
            {/* Voice Inspector */}
            <section className="f-card p-4">
              <div className="flex items-center justify-between gap-2">
                <p className="micro text-muted">Katalog Suara</p>
                <span className="num text-[11px] text-muted">{visibleVoices.length} karakter</span>
              </div>

              {/* Dual-speaker slot picker for Podcast mode */}
              {mode?.multi_speaker ? (
                <div className="mt-3 grid grid-cols-2 gap-2 rounded-xl border border-line bg-surface2 p-1">
                  {([1, 2] as const).map((slot) => {
                    const active = editingSpeaker === slot;
                    const chosenId = slot === 1 ? voiceId : voice2Id;
                    const chosenName = presets.find((p) => p.id === chosenId)?.name.split(",")[0] || chosenId;
                    return (
                      <button
                        key={slot}
                        type="button"
                        onClick={() => setEditingSpeaker(slot)}
                        className={`rounded-lg px-2.5 py-1.5 text-left transition-colors ${
                          active ? "border border-lineStrong bg-surface text-ink shadow-sm" : "text-muted hover:text-ink"
                        }`}
                      >
                        <span className="block text-[10px] uppercase tracking-wider text-muted">
                          Host {slot}
                        </span>
                        <span className="block truncate text-[12.5px] font-medium">{chosenName}</span>
                      </button>
                    );
                  })}
                </div>
              ) : null}

              {/* Segmented Age & Gender Filters */}
              <div className="mt-3 flex flex-wrap gap-1.5" role="radiogroup" aria-label="Filter usia">
                {AGES.map((item) => (
                  <Seg key={item.id} active={age === item.id} onClick={() => setAge(item.id)} label={item.label} />
                ))}
              </div>
              <div className="mt-1.5 flex flex-wrap gap-1.5" role="radiogroup" aria-label="Filter karakter suara">
                {GENDERS.map((item) => (
                  <Seg key={item.id} active={gender === item.id} onClick={() => setGender(item.id)} label={item.label} />
                ))}
              </div>

              <div className="mt-3.5 grid max-h-[340px] grid-cols-1 gap-2.5 overflow-y-auto pr-1 sm:grid-cols-2">
                {visibleVoices.map((item) => {
                  const selected = item.id === activeVoiceSlot;
                  const shortName = item.name.split(",")[0];
                  const isPlaying = playingSampleId === item.id;
                  return (
                    <div
                      key={item.id}
                      role="button"
                      tabIndex={0}
                      onClick={() => {
                        if (mode?.multi_speaker && editingSpeaker === 2) {
                          setVoice2Id(item.id);
                        } else {
                          setVoiceId(item.id);
                        }
                      }}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          if (mode?.multi_speaker && editingSpeaker === 2) setVoice2Id(item.id);
                          else setVoiceId(item.id);
                        }
                      }}
                      aria-pressed={selected}
                      className={`group relative cursor-pointer rounded-xl border p-3 text-left transition-all ${
                        selected
                          ? "border-accentBorder bg-accentSoft/70 shadow-glow"
                          : "border-line bg-surface2/45 hover:border-lineStrong hover:bg-surface2"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <span className="h3 text-ink">{shortName}</span>
                        {item.beta ? (
                          <span className="rounded-full border border-warn/40 bg-warn/15 px-1.5 py-0.5 text-[9.5px] font-semibold uppercase tracking-wider text-warn">
                            Beta
                          </span>
                        ) : null}
                      </div>
                      <p className="mt-0.5 text-[11px] text-muted">
                        {item.age_group} · {item.descriptor}
                      </p>
                      <p className="mt-1.5 line-clamp-2 text-[12px] leading-snug text-muted">{item.description}</p>
                      <div className="mt-2.5">
                        <WaveMark seed={item.id} active={selected} />
                      </div>
                      {item.sample_audio_url ? (
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            toggleSample(item);
                          }}
                          className="mt-2 inline-flex items-center gap-1 rounded-full border border-line bg-surface px-2 py-0.5 text-[11px] font-medium text-ink hover:border-accentBorder"
                        >
                          {isPlaying ? <Pause size={10} /> : <Play size={10} />}
                          {isPlaying ? "Hentikan" : "Dengar Sampel"}
                        </button>
                      ) : null}
                    </div>
                  );
                })}
              </div>
            </section>

            {/* Expression & Custom Direction Inspector */}
            <section className="f-card p-4">
              <div className="flex items-center justify-between gap-2">
                <p className="micro text-muted">Ekspresi & Arahan Sutradara</p>
                <Sliders size={13} className="text-muted" />
              </div>

              <div
                className={`mt-3 grid grid-cols-3 gap-1.5 transition-opacity ${style.trim() ? "opacity-40" : ""}`}
                role="radiogroup"
                aria-label="Ekspresi suara"
              >
                {expressions.map((item) => {
                  const active = expression === item.id && !style.trim();
                  return (
                    <Tooltip.Root key={item.id}>
                      <Tooltip.Trigger asChild>
                        <button
                          role="radio"
                          aria-checked={active}
                          disabled={Boolean(style.trim())}
                          className={`h-9 rounded-lg border text-[12.5px] font-medium transition-all ${
                            active
                              ? "border-accentBorder bg-accentSoft text-ink"
                              : "border-line bg-surface2/60 text-muted hover:border-lineStrong hover:text-ink"
                          }`}
                          onClick={() => setExpression(item.id)}
                        >
                          {item.name}
                        </button>
                      </Tooltip.Trigger>
                      {style.trim() ? (
                        <Tooltip.Portal>
                          <Tooltip.Content
                            className="z-50 rounded-lg border border-lineStrong bg-surface px-2.5 py-1.5 text-[12px] text-ink shadow-lift"
                            sideOffset={6}
                          >
                            Dinonaktifkan saat arahan custom terisi
                          </Tooltip.Content>
                        </Tooltip.Portal>
                      ) : null}
                    </Tooltip.Root>
                  );
                })}
              </div>

              <label className="mt-3.5 block">
                <div className="mb-1.5 flex items-center justify-between text-[12px] text-muted">
                  <span>Arahan Gaya Bebas (opsional)</span>
                  <span className="num text-[11px]">{style.length}/300</span>
                </div>
                <textarea
                  value={style}
                  maxLength={300}
                  onChange={(event) => setStyle(event.target.value)}
                  placeholder="cth. Pembawa acara radio malam, hangat, tempo santai, senyum terdengar di suara"
                  className="f-input min-h-[76px] w-full resize-none px-3 py-2.5 text-[13px] placeholder:text-muted/60"
                />
              </label>
            </section>

            {/* Engine & Output Format Inspector */}
            <section className="f-card p-4">
              <p className="micro text-muted">Mesin & Format Ekspor</p>
              <div className="mt-3 space-y-3">
                <div>
                  <span className="mb-1.5 block text-[12px] text-muted">Model Sintesis</span>
                  <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
                    {models.map((item) => {
                      const active = model === item;
                      const isLite = item.includes("lite");
                      return (
                        <button
                          key={item}
                          type="button"
                          onClick={() => setModel(item)}
                          className={`rounded-xl border px-3 py-2 text-left transition-all ${
                            active
                              ? "border-accentBorder bg-accentSoft text-ink"
                              : "border-line bg-surface2/50 text-muted hover:border-lineStrong hover:text-ink"
                          }`}
                        >
                          <span className="block text-[12.5px] font-semibold">
                            {isLite ? "Flash Lite" : "Flash Pro"}
                          </span>
                          <span className="block truncate mono text-[10.5px] text-muted">{item}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div>
                  <span className="mb-1.5 block text-[12px] text-muted">Format Berkas</span>
                  <div className="grid grid-cols-4 gap-1.5">
                    {FORMATS.map((f) => {
                      const active = format === f.id;
                      return (
                        <button
                          key={f.id}
                          type="button"
                          onClick={() => setFormat(f.id)}
                          className={`rounded-xl border py-2 text-center transition-all ${
                            active
                              ? "border-accentBorder bg-accentSoft text-ink"
                              : "border-line bg-surface2/50 text-muted hover:border-lineStrong hover:text-ink"
                          }`}
                        >
                          <span className="block text-[12px] font-semibold">{f.label}</span>
                          <span className="block text-[10px] text-muted">{f.hint}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>
            </section>

            {/* Session Status & Optional Raw API Key Override */}
            <section className="f-card p-4">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <KeyRound size={14} className="text-accent" />
                  <p className="text-[12.5px] font-medium text-ink">
                    {user ? `Sesi aktif · ${user.name}` : "Otentikasi Studio"}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setShowKeyDrawer((v) => !v)}
                  className="inline-flex items-center gap-1 text-[11.5px] text-muted hover:text-ink"
                >
                  <span>{apiKey ? "Pakai Key Manual" : "Override Key"}</span>
                  {showKeyDrawer ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
                </button>
              </div>

              {user && !showKeyDrawer ? (
                <p className="mt-1.5 text-[12px] text-muted">
                  Permintaan studio memakai sesi akunmu.{" "}
                  <button className="font-medium text-accent hover:underline" onClick={() => go("/account")}>
                    Kelola kunci API pribadi
                  </button>
                  .
                </p>
              ) : null}

              {showKeyDrawer ? (
                <div className="mt-3">
                  <div className="flex gap-2">
                    <input
                      className="f-input mono h-10 min-w-0 flex-1 px-3 text-[12.5px]"
                      type={showKey ? "text" : "password"}
                      value={apiKey}
                      autoComplete="off"
                      placeholder="gtts_... (opsional)"
                      aria-label="App API Key eksternal"
                      onChange={(event) => setApiKey(event.target.value.trim())}
                    />
                    <button
                      type="button"
                      className="btn-ghost grid h-10 w-10 place-items-center text-muted hover:text-ink"
                      onClick={() => setShowKey((value) => !value)}
                      aria-label={showKey ? "Sembunyikan key" : "Tampilkan key"}
                    >
                      {showKey ? <EyeOff size={15} /> : <Eye size={15} />}
                    </button>
                  </div>
                  <p className="mt-1.5 text-[11.5px] text-muted">
                    Kosongkan untuk memakai sesi akun. Key manual hanya tersimpan di tab ini.
                  </p>
                </div>
              ) : null}
            </section>
          </motion.aside>
        </div>

        {/* Integration Code Deck */}
        <motion.div className="mt-12" {...fade(0.26)}>
          <CodePanel input={snippet} apiKey={apiKey} />
        </motion.div>

        <footer className="mt-10 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-6 text-[12px] text-muted">
          <p>Kuota dihitung per akun/kunci dan direset setiap 00.00 WIB. Cache hit gratis tanpa memotong kuota.</p>
          <p className="mono">Swara v{health?.version || "0.1.0"}</p>
        </footer>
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
      className={`h-7 rounded-full border px-2.5 text-[11.5px] font-medium transition-all ${
        active
          ? "border-accentBorder bg-accentSoft text-ink"
          : "border-line bg-surface2/60 text-muted hover:border-lineStrong hover:text-ink"
      }`}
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
