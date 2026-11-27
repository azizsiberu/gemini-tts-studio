import { Check, Copy } from "lucide-react";
import { useEffect, useState } from "react";
import { createHighlighterCore, type HighlighterCore } from "shiki/core";
import { createJavaScriptRegexEngine } from "shiki/engine/javascript";
import bash from "shiki/langs/bash.mjs";
import javascript from "shiki/langs/javascript.mjs";
import python from "shiki/langs/python.mjs";
import { useTheme } from "../lib/theme";

const light = {
  name: "studio-light",
  colors: { "editor.background": "#FFFFFF", "editor.foreground": "#111110" },
  tokenColors: [
    { settings: { foreground: "#111110" } },
    { scope: ["comment"], settings: { foreground: "#6B6A65" } },
  ],
};

const dark = {
  name: "studio-dark",
  colors: { "editor.background": "#131312", "editor.foreground": "#EDEDEA" },
  tokenColors: [
    { settings: { foreground: "#EDEDEA" } },
    { scope: ["comment"], settings: { foreground: "#9A9893" } },
  ],
};

let highlighterPromise: Promise<HighlighterCore> | null = null;

function highlighter() {
  if (!highlighterPromise) {
    highlighterPromise = createHighlighterCore({
      themes: [light, dark],
      langs: [bash, python, javascript],
      engine: createJavaScriptRegexEngine(),
    });
  }
  return highlighterPromise;
}

const TABS = [
  { id: "curl", label: "cURL", lang: "bash" },
  { id: "python", label: "Python", lang: "python" },
  { id: "javascript", label: "JavaScript", lang: "javascript" },
] as const;

export function CodePanel({ snippets }: { snippets: Record<(typeof TABS)[number]["id"], string> }) {
  const { theme } = useTheme();
  const [tab, setTab] = useState<(typeof TABS)[number]["id"]>("curl");
  const [html, setHtml] = useState("");
  const [copied, setCopied] = useState(false);
  const current = TABS.find((item) => item.id === tab) ?? TABS[0];

  useEffect(() => {
    let cancel = false;
    highlighter()
      .then((instance) => {
        const marked = instance.codeToHtml(snippets[tab], {
          lang: current.lang,
          theme: theme === "dark" ? "studio-dark" : "studio-light",
        });
        if (!cancel) setHtml(marked);
      })
      .catch(() => {
        if (!cancel) setHtml("");
      });
    return () => {
      cancel = true;
    };
  }, [snippets, tab, theme, current.lang]);

  async function copy() {
    await navigator.clipboard.writeText(snippets[tab]);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1200);
  }

  return (
    <section className="rounded-panel border border-line bg-surface">
      <div className="flex items-center gap-2 border-b border-line px-4 py-3">
        <p className="mr-2 font-sans text-micro uppercase tracking-[0.06em] text-muted">Integrasi</p>
        <div className="flex gap-1" role="tablist" aria-label="Contoh kode">
          {TABS.map((item) => (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={tab === item.id}
              className={`rounded-control border px-3 py-1.5 text-small ${tab === item.id ? "border-ink text-ink" : "border-transparent text-muted"}`}
              onClick={() => setTab(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>
        <button type="button" onClick={copy} className="ml-auto inline-flex items-center gap-1 text-small text-muted">
          {copied ? <Check size={14} strokeWidth={1.5} /> : <Copy size={14} strokeWidth={1.5} />}
          {copied ? "Tersalin" : "Salin"}
        </button>
      </div>
      <p className="border-b border-line px-4 py-2 font-mono text-[12px] text-muted">
        Key disalin sebagai $TTS_API_KEY, bukan nilai di browser.
      </p>
      {html ? (
        <div className="code-block overflow-x-auto px-4 py-4 font-mono text-[13px] leading-5" dangerouslySetInnerHTML={{ __html: html }} />
      ) : (
        <pre className="overflow-x-auto px-4 py-4 font-mono text-[13px] leading-5 text-ink">{snippets[tab]}</pre>
      )}
    </section>
  );
}
