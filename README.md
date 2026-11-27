# Studio Suara

Web app dan REST API yang mengubah teks Bahasa Indonesia menjadi suara lewat Gemini TTS. Kunci Gemini hanya ada di server. Klien memakai App API Key yang diterbitkan admin.

## Yang perlu disiapkan

- Python 3.12
- Node.js 22, hanya untuk membangun UI
- ffmpeg
- Kunci Gemini berbayar di `GEMINI_API_KEY`
- `ADMIN_SECRET` minimal 32 karakter

Tidak ada demo key bawaan. Key pertama dibuat lewat CLI atau panel admin.

## Menjalankan lokal

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
chmod 600 .env
```

Isi `ADMIN_SECRET` dan `GEMINI_API_KEY` di `.env`. Jangan commit file itu.

```bash
cd web && npm ci && npm run build && cd ..
python -m app.cli create-key --name lokal
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

Buka `http://127.0.0.1:8000/`. Tempel key di kolom App API Key. Panel admin ada di `/admin`.

Untuk mencoba UI tanpa memanggil Gemini, set `GEMINI_MOCK=true`. Mode ini hanya untuk mesin lokal. Jangan nyalakan di produksi. Health tetap melaporkan apakah kunci Gemini sungguhan terpasang.

## Uji

```bash
ruff check app tests
pytest
cd web && npm run build
```

## Deploy dengan Docker

```bash
cp .env.example .env
chmod 600 .env
# isi ADMIN_SECRET, GEMINI_API_KEY, dan SITE_ADDRESS=tts.contoh.com
docker compose up -d --build
```

Caddy membalikkan proxy ke app dan mengurus HTTPS otomatis kalau `SITE_ADDRESS` berisi domain. Untuk lokal, biarkan `localhost` supaya Caddy melayani HTTP di port 80.

Volume `./data` menyimpan SQLite dan cache audio. Cadangkan `data/app.db` setiap hari. Cache tidak perlu dicadangkan.

Perintah berguna:

```bash
docker compose exec app python -m app.cli create-key --name produksi
docker compose exec app python -m app.cli list-keys
docker compose exec app python -m app.cli revoke --id 1
docker compose exec app python -m app.cli cleanup-cache
```

## Contoh API

Buat key (header admin, nilai lengkap hanya di respons ini):

```bash
curl -s http://127.0.0.1:8000/api/keys \
  -H "X-Admin-Secret: $ADMIN_SECRET" \
  -H "Content-Type: application/json" \
  -d '{"name":"bot-voiceover","rate_limit_rpm":30,"quota_chars_per_day":100000}'
```

Teks menjadi audio:

```bash
curl -s http://127.0.0.1:8000/api/tts \
  -H "X-API-Key: $TTS_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"text":"Selamat pagi, ini kabar terbaru hari ini.","mode":"berita","format":"mp3","response":"json"}'
```

Pratinjau normalisasi, tanpa biaya Gemini:

```bash
curl -s http://127.0.0.1:8000/api/normalize \
  -H "X-API-Key: $TTS_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"text":"JAKARTA, 27/11/2026. Anggaran Rp1,5 triliun, naik 12%.","mode":"berita"}'
```

Respons error selalu berbentuk `{"error":{"code":"...","message":"..."}}`.

## Model

Default `gemini-3.8-flash-lite-tts`. Opsi pro `gemini-3.8-flash-tts`. Keduanya dipanggil lewat Interactions API `v1beta`. Teks dibaca apa adanya. Gaya bicara dikirim di `speech_metadata.style`. Suara dipilih lewat `speech_config`. Potongan diminta sebagai `audio/l16`, digabung polos tanpa fade, lalu dibungkus WAV. MP3 dan OGG lewat ffmpeg.

Daftar model yang boleh dipilih ada di `ALLOWED_MODELS`.

## Suara dan mode

Sepuluh preset dan sembilan mode bawaan ada di `app/presets.yaml` dan `app/modes.yaml`. Preset anak dan lansia memakai Voice design kalau `VOICE_ID_*` diisi, jika tidak jatuh ke suara bawaan, dan ditandai beta sampai didengar manual.

```bash
python scripts/design_voices.py
python scripts/render_samples.py
```

## Script Helper

Mati secara default (`SCRIPT_HELPER_ENABLED=false`). Kalau dinyalakan, tiap key juga harus diizinkan. Endpoint `POST /api/script` tidak dipanggil otomatis oleh `/api/tts`.

## Yang sengaja ditunda

- Streaming audio
- Podcast dengan suara Voice design (ditolak di versi ini)
- Uji dengar konsistensi lima kali per preset
- Perbandingan gaya bahasa Indonesia dan bahasa Inggris
- Playwright, Vitest, dan axe di CI
- Progres per potongan di tombol susun audio
- Pustaka suara tambahan, PostgreSQL, Redis, dan notifikasi kuota
