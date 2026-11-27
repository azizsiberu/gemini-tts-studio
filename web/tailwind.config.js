/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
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
        success: "var(--success)",
        warning: "var(--warning)",
        danger: "var(--danger)",
      },
      fontFamily: {
        sans: ["Geist Variable", "Geist", "sans-serif"],
        serif: ["Instrument Serif", "serif"],
        mono: ["Geist Mono Variable", "ui-monospace", "monospace"],
      },
      fontSize: {
        body: ["0.9375rem", { lineHeight: "1.5rem" }],
        small: ["0.8125rem", { lineHeight: "1.25rem" }],
        micro: ["0.6875rem", { lineHeight: "1rem" }],
        h2: ["1.5rem", { lineHeight: "1.875rem", letterSpacing: "-0.01em" }],
        h3: ["1.125rem", { lineHeight: "1.625rem" }],
      },
      boxShadow: {
        lift: "0 1px 2px rgba(0,0,0,0.04)",
      },
      borderRadius: {
        control: "6px",
        panel: "10px",
      },
    },
  },
  plugins: [],
};
