import { Check, Code2, Copy } from "lucide-react";
import { motion } from "motion/react";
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
    window.setTimeout(() => setCopied(false), 1400);
  }

  return (
    <section className="f-card overflow-hidden">
      <div className="flex flex-wrap items-center gap-3 border-b border-line px-5 py-3.5">
        <div className="flex items-center gap-2">
          <span className="grid h-7 w-7 place-items-center rounded-lg bg-surface2 text-accent">
            <Code2 size={14} />
          </span>
          <div>
            <p className="text-[13px] font-semibold text-ink">Cuplikan Integrasi Langsung</p>
            <p className="text-[11px] text-muted">Otomatis mengikuti mode, suara, dan format pilihanmu.</p>
          </div>
        </div>

        <div className="ml-auto flex items-center gap-1 rounded-xl border border-line bg-surface2 p-1" role="tablist">
          {TABS.map((item) => {
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                role="tab"
                aria-selected={active}
                className={`relative h-8 rounded-lg px-3 text-[12px] font-medium transition-colors ${
                  active ? "text-ink" : "text-muted hover:text-ink"
                }`}
                onClick={() => setTab(item.id)}
              >
                {active ? (
                  <motion.span
                    layoutId="code-tab-pill"
                    transition={{ type: "spring", stiffness: 450, damping: 34 }}
                    className="absolute inset-0 rounded-lg border border-lineStrong bg-surface shadow-sm"
                  />
                ) : null}
                <span className="relative z-10">{item.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line bg-surface2/45 px-5 py-2.5">
        <p className="mono text-[11.5px] text-muted">
          Otentikasi: <span className="text-ink">{maskKey(apiKey)}</span> · Variabel env:{" "}
          <span className="text-accent">$SWARA_API_KEY</span>
        </p>
        <button
          className="btn-ghost inline-flex h-8 items-center gap-1.5 px-3 text-[12px] text-ink"
          onClick={() => void copy()}
        >
          {copied ? <Check size={13} className="text-ok" /> : <Copy size={13} />}
          {copied ? "Tersalin" : "Salin Kode"}
        </button>
      </div>

      <div className="bg-surface2/25">
        {html ? (
          <div className="overflow-x-auto p-5" dangerouslySetInnerHTML={{ __html: html }} />
        ) : (
          <pre className="overflow-x-auto p-5 mono text-ink">{code}</pre>
        )}
      </div>
    </section>
  );
}
