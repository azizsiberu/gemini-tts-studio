# Swara — Studio TTS Bahasa Indonesia

Web app dan REST API yang mengubah naskah Bahasa Indonesia menjadi audio siap tayang di atas Gemini TTS. Kunci Gemini (`GEMINI_API_KEY`) hanya disimpan di server. Akses pengguna dikunci lewat **akun sesi pribadi** dan **App API Key (`gtts_...`)**.

Model default: `gemini-3.8-flash-lite-tts`. Opsi kualitas tinggi: `gemini-3.8-flash-tts`. Keduanya dipanggil lewat Interactions API (`google-genai` >= 2.25, `api_version=v1beta`). Gaya bicara dikirim terpisah di `speech_metadata.style`. Audio per potongan diambil sebagai `audio/l16`, digabung menjadi WAV, atau dikonversi ke MP3, OGG, dan WAV 8 kHz mulaw lewat `ffmpeg`.

---

## Fitur Utama

- **Autentikasi & Mode Kunci Pemilik (`PRIVATE_MODE=true`, `ALLOW_PUBLIC_REGISTRATION=false`)**:
  - Pendaftar pertama otomatis menjadi **Admin Ruang Kontrol**.
  - Setelah akun pemilik dibuat, pendaftaran publik otomatis tertutup (`403 registration_closed`) dan halaman web menampilkan layar login pribadi.
  - Sesi memakai cookie `HttpOnly`, sandi di-hash dengan PBKDF2-HMAC-SHA256.
- **Pemisahan Kunci Gemini & App API Key**:
  - `GEMINI_API_KEY` (`AIza...`) hanya ada di `.env` server.
  - `SWARA_API_KEY` (`gtts_...`) adalah App API Key buatan server Swara (disimpan sebagai hash SHA-256 di SQLite). Dipakai klien/bot lewat header `X-API-Key` atau `Authorization: Bearer`.
- **Rate Limit & Kuota Harian**: per key/akun, reset pukul 00.00 WIB. Cache hit tidak memotong kuota.
- **Antrean Gemini**: setiap panggilan Gemini (bukan cache hit) melewati pembatas proses — konkurensi global, pacer RPM, dan slot per app key. Burst menunggu di antrean. Antrean penuh atau menunggu terlalu lama dibalas `429` + `Retry-After`. `429`/`500`/`503` dari Gemini diulang dengan backoff; kalau tetap gagal, responsnya `503` + `Retry-After`.
- **Normalisasi Bahasa Indonesia**: rupiah, angka, tanggal, jam WIB/WITA/WIT, singkatan, istilah Islami/gaul, plus kamus custom di Ruang Kontrol (`/admin`).
- **10 Preset Suara, 6 Ekspresi, 9 Mode Produksi** (termasuk Podcast 2 pembicara dan Audiobook hingga 20.000 karakter).

---

## Katalog Suara (`voice`)

Daftar preset bawaan di `app/presets.yaml` (bisa juga dicek live di `GET /api/voices`):

| ID `voice` | Nama | Usia & Karakter | Suara Engine | Status |
| --- | --- | --- | --- | --- |
| `dewasa_laki` | Budi | Dewasa, laki-laki, tegas — cocok narasi & penjelasan | `Orus` | Stabil |
| `dewasa_perempuan` | Sari | Dewasa, perempuan, hangat & ramah — penjelasan & dongeng | `Sulafat` | Stabil |
| `narator_berita` | Ardi Pro | Dewasa, laki-laki, artikulasi jelas & stabil — berita/dokumenter | `Charon` | Stabil |
| `asisten_ceria` | Gadis AI | Dewasa, perempuan, cerah & jelas — asisten virtual/IVR/iklan | `Zephyr` | Stabil |
| `remaja_laki` | Dimas | Remaja, laki-laki, lincah & natural | `Sadachbia` | Stabil |
| `remaja_perempuan` | Tiara | Remaja, perempuan, ringan & antusias | `Laomedeia` | Stabil |
| `anak_laki` | Rafi | Anak laki-laki (~8 thn), ceria & polos | `VOICE_ID_ANAK_LAKI` / `Puck` | Beta |
| `anak_perempuan` | Nadia | Anak perempuan (~8 thn), ceria & ringan | `VOICE_ID_ANAK_PEREMPUAN` / `Leda` | Beta |
| `lansia_laki` | Kakek Harto | Lansia laki-laki, matang, tenang, sedikit berat | `VOICE_ID_LANSIA_LAKI` / `Gacrux` | Beta |
| `lansia_perempuan` | Nenek Ratna | Lansia perempuan, lembut, hangat, sabar | `VOICE_ID_LANSIA_PEREMPUAN` / `Vindemiatrix` | Beta |

> **Ekspresi (`expression`)**: `normal`, `ceria`, `tenang`, `tegas`, `sedih`, `berbisik`.
> **Mode produksi (`mode`)**: `berita`, `edukatif`, `dongeng`, `iklan`, `podcast`, `audiobook`, `ceramah`, `cs_ivr`, `dokumenter`.
> **Suara prebuilt langsung (`voice_name`)**: opsional, bisa memilih langsung dari 30 suara prebuilt Gemini (mis. `Kore`, `Zephyr`, `Puck`, `Charon`, `Orus`, `Fenrir`) tanpa preset gaya Indonesia.

---

## Persyaratan & Konfigurasi

- Python 3.12+ dan `ffmpeg` (untuk MP3/OGG/mulaw)
- Node 22+ untuk build UI (`web/dist`)

Salin konfigurasi awal:

```bash
cp .env.example .env
```

Isi variabel penting di `.env` (jangan pernah commit `.env`):

```env
# Kunci asli dari Google AI Studio (hanya di server)
GEMINI_API_KEY=AIzaSy...
# Biarkan kosong kecuali membaca key dari file secret Docker/K8s
GEMINI_API_KEY_FILE=

# String acak minimal 32 karakter untuk otorisasi darurat admin
ADMIN_SECRET=ganti-dengan-string-acak-minimal-32-karakter

# Mode kunci khusus pemilik (default)
PRIVATE_MODE=true
ALLOW_PUBLIC_REGISTRATION=false

# Set true jika ingin uji lokal tanpa koneksi ke Gemini (output nada uji)
GEMINI_MOCK=false

# Antrean ke Gemini. Cache hit tidak masuk antrean.
GEMINI_MAX_CONCURRENCY=2
GEMINI_RPM=10
GEMINI_PER_KEY_CONCURRENCY=1
GEMINI_QUEUE_TIMEOUT_S=30
GEMINI_MAX_QUEUE=16
GEMINI_MAX_RETRIES=4
```

---

## Menjalankan Lokal

```bash
python -m venv .venv
# Linux/macOS: . .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1

pip install -e ".[dev]"
cd web && npm ci && npm run build && cd ..
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

1. Buka `http://127.0.0.1:8000`.
2. Buat akun pertama pada layar **Setup Akun Pemilik** (otomatis menjadi **Admin**).
3. Setelah akun pertama dibuat, pendaftaran otomatis tertutup untuk orang lain.

Menambah akun manual lewat CLI (tanpa membuka registrasi publik):

```bash
python -m app.cli create-user --email user@domain.com --name "Nama" --password "sandi-minimal-8-karakter"
# Tambahkan --admin jika ingin menjadikannya admin
```

---

## Cara Mendapatkan & Memakai API Key (`SWARA_API_KEY`)

Perlu dibedakan:
- **`GEMINI_API_KEY`** → kunci Google AI Studio (hanya di `.env` server).
- **`SWARA_API_KEY`** (`gtts_...`) → App API Key dari server Swara untuk memanggil endpoint `/api/tts` dan `/api/normalize`.

Key lengkap hanya muncul **satu kali** saat dibuat (server hanya menyimpan hash SHA-256). Cara membuat key baru:

1. **Dari Web App (`/account`)**: klik profilmu di pojok kanan atas → **Kunci API Pribadi** → isi label → **Terbitkan Kunci** → salin key `gtts_...`.
2. **Dari Ruang Kontrol (`/admin`)**: tab **Kunci API** → isi label, RPM/kuota opsional → **Buat Key**.
3. **Dari CLI**:
   ```bash
   python -m app.cli create-key --name bot-voiceover
   ```

Kirim key lewat header `X-API-Key: $SWARA_API_KEY` atau `Authorization: Bearer $SWARA_API_KEY`.

---

## Contoh Pemakaian API

Swagger interaktif tersedia di `http://127.0.0.1:8000/api/docs`.

### 1. Cek kesehatan server (tanpa key)

```bash
curl -s http://127.0.0.1:8000/api/health
```

### 2. Cek katalog suara & ekspresi

```bash
curl -s http://127.0.0.1:8000/api/voices
```

### 3. Pratinjau normalisasi Bahasa Indonesia

```bash
curl -s http://127.0.0.1:8000/api/normalize \
  -H "X-API-Key: $SWARA_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"text":"Pukul 07.30 WIB. Alokasi Rp1,5 triliun, naik 12%.","mode":"berita"}'
```

### 4. Render teks menjadi audio (pilih suara & ekspresi)

```bash
curl -s http://127.0.0.1:8000/api/tts \
  -H "X-API-Key: $SWARA_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Pukul 07.30 WIB, alokasi anggaran mencapai Rp1,5 triliun.",
    "mode": "berita",
    "voice": "dewasa_perempuan",
    "expression": "tegas",
    "format": "mp3",
    "response": "json"
  }'
```

- Gunakan `"response": "audio"` jika ingin langsung menerima file audio biner (plus header `X-Request-Id`, `X-Chars`, `X-Cached`, `X-Quota-Remaining`).
- Gunakan `"style": "arahan bebas maks 300 karakter"` untuk menimpa gaya bawaan mode & ekspresi.

### 5. Mode Podcast (2 pembicara)

```bash
curl -s http://127.0.0.1:8000/api/tts \
  -H "X-API-Key: $SWARA_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "mode": "podcast",
    "voices": ["dewasa_laki", "dewasa_perempuan"],
    "text": "Budi: Eh, sudah coba fitur barunya belum?\nSari: Sudah dong, ternyata cuma 3 langkah.",
    "format": "mp3",
    "response": "json"
  }'
```

### 6. Suara prebuilt Gemini langsung (tanpa preset Indonesia)

```bash
curl -s http://127.0.0.1:8000/api/tts \
  -H "X-API-Key: $SWARA_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"text":"Halo dunia.","voice_name":"Kore","format":"wav","response":"json"}'
```

### Kode Error

Semua error berbentuk `{"error":{"code":"...","message":"..."}}`:
`invalid_request`, `invalid_mode`, `too_many_speakers`, `missing_api_key`, `invalid_api_key`, `key_disabled`, `invalid_admin_secret`, `unauthenticated`, `invalid_credentials`, `email_taken`, `registration_closed`, `account_disabled`, `forbidden`, `script_helper_disabled`, `text_too_long`, `rate_limited`, `quota_exceeded`, `cost_limit_reached`, `gemini_queue_full`, `gemini_queue_timeout`, `gemini_daily_quota`, `upstream_unavailable`, `upstream_error`, `gemini_not_configured`, `upstream_timeout`.

`429` dari antrean (`gemini_queue_full`, `gemini_queue_timeout`) dan `503` setelah retry habis (`upstream_unavailable`) selalu membawa header `Retry-After`. `gemini_daily_quota` juga `429` + `Retry-After`.

### Antrean Gemini

Panggilan TTS dan Script Helper yang benar-benar mengenai Gemini lewat satu antrean di proses:

| Variabel | Default | Arti |
| --- | --- | --- |
| `GEMINI_MAX_CONCURRENCY` | `2` | Slot Gemini yang boleh terpakai bersamaan |
| `GEMINI_RPM` | `10` | Permintaan baru per menit. `10` supaya burst antre, bukan langsung menabrak batas RPM per menit. Sesuaikan dengan kuota proyek dan sisakan headroom. `0` mematikan pacer |
| `GEMINI_PER_KEY_CONCURRENCY` | `1` | Slot per app key, supaya satu key tidak menghabiskan slot key lain |
| `GEMINI_QUEUE_TIMEOUT_S` | `30` | Detik maksimum menunggu slot |
| `GEMINI_MAX_QUEUE` | `16` | Permintaan yang boleh menunggu. Selebihnya langsung `429` |
| `GEMINI_MAX_RETRIES` | `4` | Ulangan setelah `429`/`500`/`503` (plus timeout). Delay memakai `Retry-After` atau `retryDelay` dari Gemini bila ada; kalau tidak, backoff eksponensial dengan jitter |

Cache hit tidak mengambil slot. Log per panggilan hanya memuat prefix key, lama antre (`wait_ms`), jumlah percobaan, dan status akhir — bukan teks, bukan API key. `GET /api/health` dan `GET /api/admin/usage` memuat `gemini_queue`: `queued`, `in_flight`, `per_key`, `rejects`, `retries`.

`429` dari Interactions API (`RateLimitError`, field `status_code`) dan `ClientError` `RESOURCE_EXHAUSTED` diulang dengan backoff. `Retry-After` atau `retryDelay` dipakai sebagai jeda kalau Gemini mengirimnya. Setelah percobaan habis, batas per menit membalas `503` `upstream_unavailable` + `Retry-After`. Kuota harian (pesan "exceeded your current quota" atau quotaId `PerDay`) juga diulang dulu; kalau tetap habis, responsnya `429` `gemini_daily_quota` dengan `Retry-After` sampai tengah malam Pacific (`America/Los_Angeles`), karena kuota harian Gemini direset pada waktu itu. Keduanya tidak pernah menjadi `502`.

---

## Tes & Docker

Menjalankan linter, unit test, dan build UI:

```bash
ruff check app tests scripts
pytest
cd web && npm run build
```

Deploy dengan Docker + Caddy:

```bash
docker compose config
docker compose up -d --build
```

Volume `./data` menyimpan database `data/app.db` (wajib backup rutin) dan folder `data/cache`.
