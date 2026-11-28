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
        surface3: "var(--surface-3)",
        line: "var(--border)",
        lineStrong: "var(--border-strong)",
        ink: "var(--text)",
        muted: "var(--text-muted)",
        accent: "var(--accent)",
        accentHover: "var(--accent-hover)",
        accentSoft: "var(--accent-soft)",
        accentBorder: "var(--accent-border)",
        violet: "var(--violet)",
        ok: "var(--success)",
        warn: "var(--warning)",
        danger: "var(--danger)",
      },
      fontFamily: {
        sans: ["Geist", "-apple-system", "BlinkMacSystemFont", "sans-serif"],
        mono: ["Geist Mono", "ui-monospace", "monospace"],
      },
      boxShadow: {
        lift: "0 12px 32px -12px rgba(0, 0, 0, 0.45)",
        glow: "0 0 0 1px var(--accent-border), 0 8px 24px -8px rgba(0, 153, 255, 0.4)",
      },
      borderRadius: {
        ctrl: "10px",
        card: "16px",
        pill: "999px",
      },
      maxWidth: {
        studio: "1280px",
      },
    },
  },
  plugins: [],
};
