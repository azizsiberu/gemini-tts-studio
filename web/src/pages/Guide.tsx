import { useEffect, useState } from "react";
import { Header } from "../components/Header";
import { api } from "../lib/api";
import type { Health } from "../lib/types";

export function GuidePage() {
  const [health, setHealth] = useState<Health | null>(null);
  useEffect(() => {
    api<Health>("/api/health").then(setHealth).catch(() => setHealth(null));
  }, []);

  return (
    <div className="min-h-screen bg-bg text-ink">
      <Header health={health} />
      <main className="mx-auto max-w-[760px] px-4 py-16 md:px-6">
        <p className="text-micro uppercase tracking-[0.06em] text-muted">Panduan</p>
        <h1 className="mt-3 font-serif text-[2.5rem] leading-[2.75rem] tracking-[-0.02em]">Cara memakai API</h1>
        <div className="mt-10 space-y-8 text-body">
          <section>
            <h2 className="font-sans text-h3 font-medium">Autentikasi</h2>
            <p className="mt-2 text-muted">
              Kirim App API Key lewat header X-API-Key atau Authorization Bearer. Key dibuat admin. Nilai lengkap hanya muncul sekali saat dibuat.
            </p>
          </section>
          <section>
            <h2 className="font-sans text-h3 font-medium">Ubah teks jadi audio</h2>
            <pre className="mt-3 overflow-x-auto rounded-panel border border-line bg-surface p-4 font-mono text-[13px] leading-5">{`curl -s $ORIGIN/api/tts \\
  -H "X-API-Key: $TTS_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"text":"Selamat pagi.","mode":"berita","format":"mp3","response":"json"}'`}</pre>
          </section>
          <section>
            <h2 className="font-sans text-h3 font-medium">Pratinjau bacaan</h2>
            <p className="mt-2 text-muted">POST /api/normalize merapikan angka, tanggal, dan singkatan tanpa memanggil Gemini.</p>
          </section>
          <section>
            <h2 className="font-sans text-h3 font-medium">Batas</h2>
            <p className="mt-2 text-muted">
              Tiap key punya batas permintaan per menit dan kuota karakter harian. Kuota reset pukul 00.00 WIB. Hasil dari cache tidak memotong kuota karakter.
            </p>
          </section>
        </div>
      </main>
    </div>
  );
}
