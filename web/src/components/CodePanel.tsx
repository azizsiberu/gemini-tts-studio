import { Check, Copy } from "lucide-react";
import { useEffect, useState } from "react";
import bash from "shiki/langs/bash.mjs";
import javascript from "shiki/langs/javascript.mjs";
import python from "shiki/langs/python.mjs";
import { createHighlighterCore, type HighlighterCore } from "shiki/core";
import { createOnigurumaEngine } from "shiki/engine/oniguruma";
import minDark from "shiki/themes/min-dark.mjs";
import minLight from "shiki/themes/min-light.mjs";
import { maskKey, snippets, type SnippetInput } from "../lib/snippets";
import { useTheme } from "../lib/theme";

const TABS = [
  { id: "curl", label: "cURL", lang: "bash" },
  { id: "python", label: "Python", lang: "python" },
  { id: "javascript", label: "JavaScript", lang: "javascript" },
] as const;

let highlighterPromise: Promise<HighlighterCore> | null = null;

function highlighter() {
  if (!highlighterPromise) {
    highlighterPromise = createHighlighterCore({
      themes: [minLight, minDark],
      langs: [bash, python, javascript],
      engine: createOnigurumaEngine(import("shiki/wasm")),
    });
  }
  return highlighterPromise;
}

export function CodePanel({ input, apiKey }: { input: SnippetInput; apiKey: string }) {
  const { dark } = useTheme();
  const [tab, setTab] = useState<(typeof TABS)[number]["id"]>("curl");
  const [html, setHtml] = useState("");
  const [copied, setCopied] = useState(false);
  const all = snippets(input);
  const code = all[tab === "curl" ? "curl" : tab];
  const lang = TABS.find((item) => item.id === tab)?.lang || "bash";

  useEffect(() => {
    let live = true;
    highlighter()
      .then((engine) => {
        if (!live) return;
        setHtml(
          engine.codeToHtml(code, {
            lang,
            theme: dark ? "min-dark" : "min-light",
          }),
        );
      })
      .catch(() => {
        if (live) setHtml("");
      });
    return () => {
      live = false;
    };
  }, [code, lang, dark]);

  async function copy() {
    await navigator.clipboard.writeText(code);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1200);
  }

  return (
    <section className="border border-line bg-surface">
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-3">
        <p className="micro text-muted">Integrasi</p>
        <div className="ml-auto flex gap-1" role="tablist">
          {TABS.map((item) => (
            <button
              key={item.id}
              role="tab"
              aria-selected={tab === item.id}
              className={`h-9 border px-3 small ${tab === item.id ? "border-accent bg-accentSoft text-ink" : "border-transparent text-muted"}`}
              onClick={() => setTab(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>
      <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-2">
        <p className="mono text-muted">Key di layar: {maskKey(apiKey)}. Salin memakai $TTS_API_KEY.</p>
        <button className="inline-flex h-9 items-center gap-2 px-2 small" onClick={() => void copy()}>
          {copied ? <Check size={14} strokeWidth={1.5} /> : <Copy size={14} strokeWidth={1.5} />}
          {copied ? "Tersalin" : "Salin"}
        </button>
      </div>
      {html ? (
        <div className="overflow-x-auto p-4" dangerouslySetInnerHTML={{ __html: html }} />
      ) : (
        <pre className="overflow-x-auto p-4 mono text-ink">{code}</pre>
      )}
    </section>
  );
}
