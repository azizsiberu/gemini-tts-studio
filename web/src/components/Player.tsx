import { Copy, Download, Pause, Play, Volume2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import WaveSurfer from "wavesurfer.js";
import { useTheme } from "../lib/theme";

const RATES = [0.75, 1, 1.25, 1.5];

export function Player({
  url,
  mime,
  filename,
  meta,
  onCopy,
}: {
  url: string;
  mime: string;
  filename: string;
  meta: string;
  onCopy: () => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const wave = useRef<WaveSurfer | null>(null);
  const { dark } = useTheme();
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState("00:00");
  const [total, setTotal] = useState("00:00");
  const [rate, setRate] = useState(1);

  useEffect(() => {
    if (!box.current) return;
    const styles = getComputedStyle(document.documentElement);
    const accent = styles.getPropertyValue("--accent").trim() || "#0099ff";
    const waveBase = dark ? "rgba(255,255,255,0.22)" : "rgba(12,14,20,0.22)";
    const ws = WaveSurfer.create({
      container: box.current,
      url,
      height: 76,
      barWidth: 2.5,
      barGap: 2.5,
      barRadius: 4,
      cursorWidth: 1.5,
      cursorColor: accent,
      waveColor: waveBase,
      progressColor: accent,
      normalize: true,
    });
    wave.current = ws;
    const paint = () => {
      setTime(clock(ws.getCurrentTime()));
      setTotal(clock(ws.getDuration() || 0));
    };
    ws.on("ready", paint);
    ws.on("audioprocess", paint);
    ws.on("seeking", paint);
    ws.on("play", () => setPlaying(true));
    ws.on("pause", () => setPlaying(false));
    ws.on("finish", () => setPlaying(false));
    return () => {
      ws.destroy();
      wave.current = null;
    };
  }, [url, dark]);

  useEffect(() => {
    wave.current?.setPlaybackRate(rate);
  }, [rate]);

  function toggle() {
    void wave.current?.playPause();
  }

  function seek(delta: number) {
    const ws = wave.current;
    if (!ws) return;
    ws.setTime(Math.max(0, Math.min(ws.getDuration(), ws.getCurrentTime() + delta)));
  }

  const extLabel = mime.includes("mpeg") ? "MP3" : mime.includes("ogg") ? "OGG" : "WAV";

  return (
    <section
      className="f-card p-5 outline-none"
      onKeyDown={(event) => {
        if (event.key === " ") {
          event.preventDefault();
          toggle();
        } else if (event.key === "ArrowRight") {
          seek(5);
        } else if (event.key === "ArrowLeft") {
          seek(-5);
        }
      }}
      tabIndex={0}
      aria-label="Pemutar audio hasil render"
    >
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="inline-flex items-center gap-2 text-[12px] font-medium text-ink">
          <span className="grid h-6 w-6 place-items-center rounded-lg bg-accentSoft text-accent">
            <Volume2 size={13} />
          </span>
          <span>Meja Putar</span>
        </div>
        <span className="mono rounded-full border border-line bg-surface2 px-2.5 py-0.5 text-[11px] text-muted">
          {time} / {total}
        </span>
      </div>

      <div ref={box} className="mb-4 rounded-xl border border-line bg-surface2/60 px-3 py-2" />

      <div className="flex flex-wrap items-center gap-2.5">
        <button
          className="btn-primary grid h-10 w-10 place-items-center rounded-full"
          onClick={toggle}
          aria-label={playing ? "Jeda pemutaran" : "Putar audio"}
        >
          {playing ? <Pause size={15} strokeWidth={2} /> : <Play size={15} strokeWidth={2} className="ml-0.5" />}
        </button>

        <div
          className="inline-flex items-center rounded-xl border border-line bg-surface2 p-0.5"
          role="radiogroup"
          aria-label="Kecepatan putar"
        >
          {RATES.map((item) => (
            <button
              key={item}
              role="radio"
              aria-checked={rate === item}
              className={`h-8 rounded-lg px-2.5 mono text-[11.5px] transition-colors ${
                rate === item ? "bg-surface text-ink shadow-sm" : "text-muted hover:text-ink"
              }`}
              onClick={() => setRate(item)}
            >
              {item.toString().replace(".", ",")}×
            </button>
          ))}
        </div>

        <div className="ml-auto flex flex-wrap items-center gap-2">
          <a
            className="btn-ghost inline-flex h-9 items-center gap-1.5 px-3 text-[12.5px] text-ink"
            href={url}
            download={filename}
          >
            <Download size={13} strokeWidth={1.75} />
            Unduh {extLabel}
          </a>
          <button className="btn-ghost inline-flex h-9 items-center gap-1.5 px-3 text-[12.5px] text-muted hover:text-ink" onClick={onCopy}>
            <Copy size={13} strokeWidth={1.75} />
            Info Take
          </button>
        </div>
      </div>

      <p className="mt-3.5 border-t border-line pt-3 mono text-[11.5px] text-muted">{meta}</p>
    </section>
  );
}

function clock(seconds: number) {
  if (!Number.isFinite(seconds)) return "00:00";
  const whole = Math.max(0, Math.floor(seconds));
  const m = String(Math.floor(whole / 60)).padStart(2, "0");
  const s = String(whole % 60).padStart(2, "0");
  return `${m}:${s}`;
}
