/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        bg: "var(--bg)",
        surface: "var(--surface)",
        surface2: "var(--surface-2)",
        line: "var(--border)",
        lineStrong: "var(--border-strong)",
        ink: "var(--text)",
        muted: "var(--text-muted)",
        accent: "var(--accent)",
        accentSoft: "var(--accent-soft)",
        ok: "var(--success)",
        warn: "var(--warning)",
        danger: "var(--danger)",
      },
      fontFamily: {
        sans: ["Geist", "sans-serif"],
        serif: ["Instrument Serif", "serif"],
        mono: ["Geist Mono", "ui-monospace", "monospace"],
      },
      boxShadow: {
        lift: "0 1px 2px rgba(17, 17, 16, 0.04)",
      },
      borderRadius: {
        ctrl: "6px",
        card: "10px",
      },
      maxWidth: {
        studio: "1200px",
      },
    },
  },
  plugins: [],
};
