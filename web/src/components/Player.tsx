import { Download, Pause, Play } from "lucide-react";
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
    const accent = styles.getPropertyValue("--accent").trim();
    const muted = styles.getPropertyValue("--text-muted").trim();
    const ws = WaveSurfer.create({
      container: box.current,
      url,
      height: 72,
      barWidth: 2,
      barGap: 2,
      cursorWidth: 1,
      cursorColor: accent,
      waveColor: muted,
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

  return (
    <section
      className="border border-line bg-surface p-4"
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
      aria-label="Pemutar audio"
    >
      <div ref={box} className="mb-3" />
      <div className="flex flex-wrap items-center gap-2">
        <button className="grid h-11 w-11 place-items-center border border-line" onClick={toggle} aria-label={playing ? "Jeda" : "Putar"}>
          {playing ? <Pause size={16} strokeWidth={1.5} /> : <Play size={16} strokeWidth={1.5} />}
        </button>
        <p className="mono text-muted">
          {time} / {total}
        </p>
        <div className="ml-auto flex flex-wrap items-center gap-1" role="radiogroup" aria-label="Kecepatan">
          {RATES.map((item) => (
            <button
              key={item}
              role="radio"
              aria-checked={rate === item}
              className={`h-9 px-2 mono ${rate === item ? "bg-accentSoft text-ink" : "text-muted"}`}
              onClick={() => setRate(item)}
            >
              {item.toString().replace(".", ",")}x
            </button>
          ))}
        </div>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <a className="inline-flex h-10 items-center gap-2 border border-line px-3 small" href={url} download={filename}>
          <Download size={14} strokeWidth={1.5} />
          Unduh {mime.includes("mpeg") ? "MP3" : mime.includes("ogg") ? "OGG" : "WAV"}
        </a>
        <button className="h-10 border border-line px-3 small" onClick={onCopy}>
          Salin info
        </button>
        <p className="small text-muted">{meta}</p>
      </div>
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
