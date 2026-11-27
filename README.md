# Studio TTS

Web app dan REST API yang mengubah teks Bahasa Indonesia menjadi suara dengan Gemini TTS. Kunci Gemini hanya ada di server. Klien memakai App API Key yang diterbitkan admin.

Model default: `gemini-3.8-flash-lite-tts`. Opsi kualitas: `gemini-3.8-flash-tts`. Keduanya dipanggil lewat Interactions API (`google-genai` >= 2.25, `api_version=v1beta`). Teks dibaca apa adanya. Gaya bicara dikirim terpisah di `speech_metadata.style`. Audio per potongan diminta sebagai `audio/l16`, digabung tanpa fade, lalu dibungkus WAV. MP3, OGG, dan WAV 8 kHz mulaw lewat ffmpeg.

## Yang ada di MVP

- Auth App API Key (SHA-256 di SQLite). Tidak ada demo key. Key lengkap hanya muncul sekali saat dibuat.
- `ADMIN_SECRET` wajib, minimal 32 karakter. Endpoint key, mode tulis, dan kamus hanya untuk admin.
- Rate limit per menit dan kuota karakter harian per key. Cache hit tidak memotong kuota. Reset kuota pukul 00.00 WIB.
- 10 preset suara, 6 ekspresi, 9 mode konten, plus mode custom dari panel admin.
- Normalisasi Bahasa Indonesia dan kamus yang bisa ditambah admin. `POST /api/normalize`.
- Chunking per kalimat (audiobook per paragraf, podcast per giliran), retry dengan backoff untuk 429 dan 5xx, timeout jadi 504.
- WAV, MP3, OGG, `wav_8k_mulaw`. Cache file di `data/cache`.
- Script Helper ada, tetapi mati secara default (`SCRIPT_HELPER_ENABLED=false`) dan harus diizinkan per key.
- UI studio dan panel admin (Vite, React, TypeScript, Tailwind, Motion). Font di-host sendiri.

## Yang ditunda

- Uji dengar konsistensi suara sebelum rilis publik. Preset anak dan lansia ditandai beta karena masih fallback prebuilt sampai `VOICE_ID_*` diisi lewat `scripts/design_voices.py`.
- Perbandingan style Indonesia dan Inggris. Keduanya tersimpan. Default `STYLE_LOCALE=id`.
- Streaming audio, podcast dengan suara voice design (v1 menolaknya), Extended Voice Library, PostgreSQL, Redis, notifikasi kuota, impor kamus CSV, dan endpoint MCP.
- Tes UI otomatis Playwright dan axe. Build frontend dan pytest backend yang dijaga di CI.

## Persyaratan

- Python 3.12, ffmpeg
- Node 22 hanya untuk build UI. Server produksi menjalankan Python.
- Untuk deploy: Docker dan Caddy.

## Konfigurasi

```bash
cp .env.example .env
chmod 600 .env
```

Isi `ADMIN_SECRET` dengan string acak minimal 32 karakter. Isi `GEMINI_API_KEY` dari Google AI Studio. Jangan commit `.env` dan jangan menempel secret di chat.

Untuk mencoba tanpa jaringan ke Gemini:

```bash
GEMINI_MOCK=true
```

Mock mengembalikan nada uji, bukan suara manusia. Health tetap melaporkan `gemini_mock`.

Key pertama:

```bash
python -m app.cli create-key --name studio
```

Perintah itu mencetak key lengkap satu kali. Simpan di tempat aman.

## Menjalankan lokal

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
cd web && npm ci && npm run build && cd ..
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Buka `http://127.0.0.1:8000`. Panel admin di `/admin`.

## Tes

```bash
ruff check app tests scripts
pytest
cd web && npm run build
```

## Docker

```bash
docker compose config
docker compose up -d --build
```

Caddy memegang port 80 dan 443, lalu meneruskan ke app di jaringan internal. Set `DOMAIN` ke subdomain yang sudah mengarah ke server supaya sertifikat Let's Encrypt terbit. `ACME_EMAIL` diisi alamat yang valid.

Volume `./data` menyimpan SQLite dan cache. Entrypoint menyesuaikan pemilik folder itu lalu menjalankan proses sebagai user `appuser` (uid 10001). Backup yang perlu disalin harian: `data/app.db`. Cache tidak perlu di-backup.

## Contoh API

Health, tanpa key:

```bash
curl -s http://127.0.0.1:8000/api/health
```

Pratinjau normalisasi:

```bash
curl -s http://127.0.0.1:8000/api/normalize \
  -H "X-API-Key: $TTS_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"text":"JAKARTA, 27/11/2026. Alokasi Rp1,5 triliun, naik 12%.","mode":"berita"}'
```

Teks menjadi audio:

```bash
curl -s http://127.0.0.1:8000/api/tts \
  -H "X-API-Key: $TTS_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"text":"Selamat pagi, ini kabar terbaru hari ini.","mode":"berita","format":"mp3","response":"json"}'
```

Buat key (admin):

```bash
curl -s http://127.0.0.1:8000/api/keys \
  -H "X-Admin-Secret: $ADMIN_SECRET" \
  -H "Content-Type: application/json" \
  -d '{"name":"bot-voiceover","quota_chars_per_day":100000}'
```

Error selalu berbentuk `{"error":{"code":"...","message":"..."}}`. Kode yang dipakai: `invalid_request`, `invalid_mode`, `too_many_speakers`, `missing_api_key`, `invalid_api_key`, `key_disabled`, `invalid_admin_secret`, `script_helper_disabled`, `text_too_long`, `rate_limited`, `quota_exceeded`, `cost_limit_reached`, `upstream_error`, `gemini_not_configured`, `upstream_timeout`.

## Keamanan

- Hash key yang disimpan, bukan key mentah. List key hanya menampilkan prefix 8 karakter.
- Log memuat panjang teks dan sidik hash, bukan isi teks dan bukan secret.
- `/api/health` hanya bilang kunci Gemini terpasang atau tidak.
- CORS mengikuti `CORS_ORIGINS`. Kosong berarti tidak membuka origin lain.
- Header `Content-Security-Policy` dan `X-Content-Type-Options` dipasang di setiap respons.

## Suara sebelum rilis publik

Dokumentasi Gemini hanya memberi deskriptor (Firm, Warm, dan seterusnya), bukan gender. Gender di preset masih perlu didengar. Untuk anak dan lansia, jalankan `scripts/design_voices.py` sekali, simpan `voice_...` di env, lalu `scripts/render_samples.py` untuk sampel statis. Ulangi tiap preset beberapa kali dengan kalimat yang sama sebelum badge beta dilepas.
