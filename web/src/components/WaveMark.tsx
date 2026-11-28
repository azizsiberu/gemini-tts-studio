export function WaveMark({ seed, active = false }: { seed: string; active?: boolean }) {
  const n = seed.split("").reduce((sum, char) => sum + char.charCodeAt(0), 0);
  const bars = Array.from({ length: 24 }, (_, index) => {
    const wave = Math.sin((index + (n % 7)) * 0.65) * 0.5 + 0.5;
    const jitter = ((n * (index + 3) * 17) % 10) / 10;
    return Math.round(5 + (wave * 0.65 + jitter * 0.35) * 19);
  });
  return (
    <svg viewBox="0 0 96 26" className="h-6 w-full" aria-hidden>
      {bars.map((height, index) => (
        <rect
          key={index}
          x={index * 4}
          y={(26 - height) / 2}
          width="2.2"
          height={height}
          rx="1.1"
          fill="currentColor"
          className={active ? "text-accent transition-colors" : "text-muted/45 transition-colors"}
        />
      ))}
    </svg>
  );
}
