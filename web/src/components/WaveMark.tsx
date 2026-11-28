export function WaveMark({ seed }: { seed: string }) {
  const bars = Array.from({ length: 28 }, (_, index) => {
    const n = seed.split("").reduce((sum, char) => sum + char.charCodeAt(0), 0);
    const height = 6 + ((n * (index + 3) * 17) % 22);
    return height;
  });
  return (
    <svg viewBox="0 0 112 28" className="h-7 w-full" aria-hidden>
      {bars.map((height, index) => (
        <rect
          key={index}
          x={index * 4}
          y={(28 - height) / 2}
          width="2"
          height={height}
          fill="currentColor"
          className="text-muted"
        />
      ))}
    </svg>
  );
}
