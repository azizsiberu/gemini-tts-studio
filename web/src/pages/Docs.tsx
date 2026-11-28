export function Docs() {
  return (
    <main className="mx-auto max-w-studio px-4 py-10 md:px-6">
      <p className="micro text-muted">Dokumen</p>
      <h1 className="h1 mt-2">API singkat</h1>
      <p className="mt-4 max-w-2xl text-muted">
        Klien mengirim App API Key. Gemini API Key hanya ada di server. Semua error berbentuk
        {" "}
        <span className="mono">error.code</span> dan pesan bahasa manusia.
      </p>
      <section className="mt-10 space-y-4">
        <h2 className="h2">Generate</h2>
        <pre className="overflow-x-auto border border-line bg-surface p-4 mono">{`curl -s $TTS_BASE/api/tts \\
  -H "X-API-Key: $TTS_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"text":"Selamat pagi.","mode":"berita","format":"mp3","response":"json"}'`}</pre>
        <p className="small text-muted">
          Respons JSON memuat audio_base64, normalized_text, style_used, dan sisa kuota. Respons audio
          mengirim byte langsung plus header X-Request-Id, X-Chars, X-Cached, X-Quota-Remaining.
        </p>
      </section>
      <section className="mt-10">
        <h2 className="h2">Batas</h2>
        <ul className="mt-3 divide-y divide-line border border-line">
          {[
            ["401 missing_api_key", "Header key atau admin secret tidak ada."],
            ["403 invalid_api_key", "Key salah, nonaktif, atau admin secret salah."],
            ["413 text_too_long", "Melebihi batas karakter mode."],
            ["429 rate_limited", "Terlalu sering. Header Retry-After terisi."],
            ["429 quota_exceeded", "Kuota harian habis. Reset pukul 00.00 WIB."],
            ["502 upstream_error", "Gemini gagal setelah percobaan ulang."],
            ["503 gemini_not_configured", "Kunci Gemini belum dipasang di server."],
            ["504 upstream_timeout", "Gemini timeout setelah percobaan ulang."],
          ].map(([code, text]) => (
            <li key={code} className="grid gap-1 px-4 py-3 md:grid-cols-[240px_1fr]">
              <span className="mono">{code}</span>
              <span className="small text-muted">{text}</span>
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
