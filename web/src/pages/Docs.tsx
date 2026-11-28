import { Check, Copy, KeyRound, ShieldCheck, Terminal } from "lucide-react";
import { useState } from "react";

const ENDPOINTS = [
  { method: "POST", path: "/api/tts", desc: "Konversi naskah menjadi audio WAV, MP3, OGG, atau WAV 8 kHz mulaw." },
  { method: "POST", path: "/api/normalize", desc: "Pratinjau hasil normalisasi angka, mata uang, tanggal, dan kamus lokal." },
  { method: "GET", path: "/api/voices", desc: "Daftar 10 preset suara Indonesia, 6 ekspresi, dan model aktif." },
  { method: "GET", path: "/api/modes", desc: "Daftar mode produksi aktif beserta konfigurasi jeda dan suara bawaan." },
  { method: "GET", path: "/api/me/usage", desc: "Cek sisa kuota karakter harian dan waktu reset WIB." },
  { method: "POST", path: "/api/auth/login", desc: "Masuk dengan email & kata sandi untuk menerbitkan cookie sesi HttpOnly." },
];

const ERRORS = [
  ["401", "missing_api_key", "Belum masuk sesi akun dan header X-API-Key / Bearer tidak dikirim."],
  ["403", "invalid_api_key", "Kunci API tidak dikenal, sudah dicabut, atau nonaktif."],
  ["409", "email_taken", "Alamat email sudah terdaftar saat registrasi akun baru."],
  ["413", "text_too_long", "Panjang naskah melewati batas karakter untuk mode terpilih."],
  ["429", "rate_limited", "Melebihi batas permintaan per menit. Cek header Retry-After."],
  ["429", "quota_exceeded", "Kuota karakter harian habis. Reset otomatis pukul 00.00 WIB."],
  ["502", "upstream_error", "Mesin Gemini gagal merespons setelah beberapa kali percobaan ulang."],
  ["503", "gemini_not_configured", "GEMINI_API_KEY belum terpasang di konfigurasi server."],
  ["504", "upstream_timeout", "Batas waktu tunggu ke Gemini tercapai."],
];

export function Docs() {
  const [copied, setCopied] = useState(false);
  const origin =
    typeof window !== "undefined" && window.location.origin ? window.location.origin : "https://swara.example.com";

  const sampleCurl = `curl -s ${origin}/api/tts \\
  -H "X-API-Key: $SWARA_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{
    "text": "Pukul 07.30 WIB, alokasi anggaran mencapai Rp1,5 triliun.",
    "mode": "berita",
    "format": "mp3",
    "response": "json"
  }'`;

  async function copy() {
    await navigator.clipboard.writeText(sampleCurl);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1400);
  }

  return (
    <main className="mx-auto max-w-studio px-4 pb-24 pt-10 md:px-6">
      <div className="max-w-2xl">
        <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface px-3 py-1 text-[11px] font-medium text-muted">
          <Terminal size={12} className="text-accent" />
          REST API v1
        </span>
        <h1 className="h1 mt-3">Referensi Integrasi</h1>
        <p className="mt-3 text-[15px] leading-relaxed text-muted">
          Semua panggilan ke Gemini dibungkus di sisi server. Aplikasi klien cukup mengirim{" "}
          <span className="mono text-ink">X-API-Key</span> atau cookie sesi akun—error selalu konsisten berbentuk{" "}
          <span className="mono text-ink">{"{ error: { code, message } }"}</span>.
        </p>
      </div>

      {/* Dual Auth Overview */}
      <div className="mt-8 grid gap-4 md:grid-cols-2">
        <div className="f-card p-5">
          <div className="flex items-center gap-2 text-accent">
            <ShieldCheck size={16} />
            <h2 className="h3 text-ink">Otentikasi Sesi Browser</h2>
          </div>
          <p className="mt-2 small text-muted">
            Cocok untuk UI web. Endpoint <span className="mono text-ink">/api/auth/login</span> dan{" "}
            <span className="mono text-ink">/api/auth/register</span> menerbitkan cookie{" "}
            <span className="mono text-ink">HttpOnly</span> yang otomatis menautkan kuota ke akun pengguna.
          </p>
        </div>

        <div className="f-card p-5">
          <div className="flex items-center gap-2 text-accent">
            <KeyRound size={16} />
            <h2 className="h3 text-ink">Otentikasi App API Key</h2>
          </div>
          <p className="mt-2 small text-muted">
            Cocok untuk bot, pipeline video, dan backend. Terbitkan kunci di halaman{" "}
            <span className="text-ink font-medium">Akun</span> atau <span className="text-ink font-medium">Ruang Kontrol</span>,
            lalu kirim via header <span className="mono text-ink">X-API-Key</span> atau{" "}
            <span className="mono text-ink">Authorization: Bearer</span>.
          </p>
        </div>
      </div>

      {/* Quickstart curl */}
      <section className="f-card mt-6 overflow-hidden">
        <div className="flex items-center justify-between border-b border-line px-5 py-3">
          <p className="text-[13px] font-semibold text-ink">Contoh Render Audio via cURL</p>
          <button
            className="btn-ghost inline-flex h-8 items-center gap-1.5 px-3 text-[12px]"
            onClick={() => void copy()}
          >
            {copied ? <Check size={13} className="text-ok" /> : <Copy size={13} />}
            {copied ? "Tersalin" : "Salin"}
          </button>
        </div>
        <pre className="overflow-x-auto bg-surface2/40 p-5 mono text-ink">{sampleCurl}</pre>
        <p className="border-t border-line px-5 py-3 small text-muted">
          Mode <span className="mono text-ink">response: &quot;json&quot;</span> mengembalikan{" "}
          <span className="mono text-ink">audio_base64</span>, <span className="mono text-ink">normalized_text</span>,{" "}
          <span className="mono text-ink">style_used</span>, dan <span className="mono text-ink">quota_remaining</span>. Mode{" "}
          <span className="mono text-ink">audio</span> mengirim stream byte langsung beserta header{" "}
          <span className="mono text-ink">X-Request-Id</span>, <span className="mono text-ink">X-Cached</span>, dan{" "}
          <span className="mono text-ink">X-Quota-Remaining</span>.
        </p>
      </section>

      {/* Endpoints table */}
      <section className="mt-8">
        <h2 className="h2">Daftar Endpoint Utama</h2>
        <div className="f-card mt-3 divide-y divide-line overflow-hidden">
          {ENDPOINTS.map((ep) => (
            <div key={ep.path} className="grid items-center gap-2 px-5 py-3.5 md:grid-cols-[260px_1fr]">
              <div className="flex items-center gap-2.5">
                <span
                  className={`rounded-md px-2 py-0.5 mono text-[11px] font-semibold ${
                    ep.method === "POST" ? "bg-accentSoft text-accent" : "bg-ok/15 text-ok"
                  }`}
                >
                  {ep.method}
                </span>
                <span className="mono text-ink">{ep.path}</span>
              </div>
              <p className="small text-muted">{ep.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Error codes */}
      <section className="mt-8">
        <h2 className="h2">Kode Status & Penanganan Error</h2>
        <div className="f-card mt-3 divide-y divide-line overflow-hidden">
          {ERRORS.map(([status, code, desc]) => (
            <div key={code} className="grid items-center gap-2 px-5 py-3 md:grid-cols-[260px_1fr]">
              <div className="flex items-center gap-2.5">
                <span className="rounded-md bg-surface2 px-2 py-0.5 mono text-[11px] text-muted">{status}</span>
                <span className="mono text-ink">{code}</span>
              </div>
              <p className="small text-muted">{desc}</p>
            </div>
          ))}
        </div>
      </section>
    </main>
  );
}
