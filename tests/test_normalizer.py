from app.normalizer import normalize_text, profile_for
from app.normalizer.lexicon import load_builtin
from app.normalizer.numbers import ordinal, terbilang

ENTRIES = load_builtin()


def norm(text: str, profile: str = "umum", **flags) -> str:
    item = profile_for(profile)
    for key, value in flags.items():
        setattr(item, key, value)
    return normalize_text(text, profile=item, entries=ENTRIES, mode_id=profile, locale="id")


def test_terbilang_range():
    assert terbilang(0) == "nol"
    assert terbilang(10) == "sepuluh"
    assert terbilang(11) == "sebelas"
    assert terbilang(15) == "lima belas"
    assert terbilang(21) == "dua puluh satu"
    assert terbilang(100) == "seratus"
    assert terbilang(101) == "seratus satu"
    assert terbilang(111) == "seratus sebelas"
    assert terbilang(1000) == "seribu"
    assert terbilang(1500) == "seribu lima ratus"
    assert terbilang(2000) == "dua ribu"
    assert terbilang(1_250_000) == "satu juta dua ratus lima puluh ribu"
    assert terbilang(1_000_000) == "satu juta"
    assert terbilang(1_000_000_000) == "satu miliar"
    assert terbilang(1_000_000_000_000) == "satu triliun"
    assert terbilang(-5) == "minus lima"


def test_ordinals():
    assert ordinal(1) == "pertama"
    assert ordinal(3) == "ketiga"
    assert ordinal(11) == "kesebelas"
    assert ordinal(20) == "kedua puluh"
    assert ordinal(100) == "keseratus"


def test_numbers_currency_percent():
    assert norm("1.250.000") == "satu juta dua ratus lima puluh ribu"
    assert norm("3,75") == "tiga koma tujuh lima"
    assert norm("-5") == "minus lima"
    assert norm("Rp99.000") == "sembilan puluh sembilan ribu rupiah"
    assert norm("Rp 1,5 M") == "satu koma lima miliar rupiah"
    assert norm("Rp2 jt") == "dua juta rupiah"
    assert norm("Rp1,5 triliun") == "satu koma lima triliun rupiah"
    assert norm("Rp1,2 jt") == "satu koma dua juta rupiah"
    assert norm("US$10") == "sepuluh dolar Amerika"
    assert norm("12%") == "dua belas persen"
    assert norm("0,5%") == "nol koma lima persen"


def test_dates_times_units():
    spoken = "dua puluh tujuh November dua ribu dua puluh enam"
    assert norm("27/11/2026") == spoken
    assert norm("2026-11-27") == spoken
    assert norm("27 Nov 2026") == spoken
    assert norm("23.50 WIB") == "pukul dua puluh tiga lewat lima puluh menit Waktu Indonesia Barat"
    assert norm("08:00 WITA") == "pukul delapan Waktu Indonesia Tengah"
    assert norm("5 km") == "lima kilometer"
    assert norm("30°C") == "tiga puluh derajat Celsius"
    assert norm("2 + 3 = 5", "edukatif") == "dua tambah tiga sama dengan lima"


def test_roman_and_ordinal_phrases():
    assert norm("ke-3") == "ketiga"
    assert norm("Bab IV") == "Bab empat"
    assert norm("abad XX", "dokumenter") == "abad kedua puluh"
    assert norm("abad ke-7", "dokumenter") == "abad ketujuh"


def test_lexicon_and_markers():
    assert norm("dan lain-lain ditulis dll.") == "dan lain-lain ditulis dan lain-lain"
    assert norm("lembaga DPR dan UNESCO serta DNA") == "lembaga de pe er dan unesko serta de en a"
    assert norm("{{Yogyakarta|Jogjakarta}}") == "Jogjakarta"
    assert norm("kode {{raw:DNA}} tetap") == "kode DNA tetap"
    assert norm("Budi pergi ke Yogyakarta.") == "Budi pergi ke Yogyakarta."
    assert "Jl." not in norm("Jl. Sudirman No. 5")
    assert norm("Jl. Sudirman No. 5") == "jalan Sudirman nomor lima"


def test_urls_and_phones():
    assert norm("www.contoh.com", "iklan") == "w w w titik contoh titik com"
    assert norm("cs@contoh.id", "iklan") == "c s et contoh titik i d"
    phone = norm("0812-3456-7890", "iklan")
    assert phone == "nol delapan satu dua tiga empat lima enam tujuh delapan sembilan nol"


def test_profiles():
    berita = (
        "JAKARTA, 27/11/2026. Pemerintah mengalokasikan Rp1,5 triliun "
        "untuk perbaikan jalan, naik 12% dibanding tahun lalu."
    )
    assert norm(berita, "berita") == (
        "JAKARTA, dua puluh tujuh November dua ribu dua puluh enam. "
        "Pemerintah mengalokasikan satu koma lima triliun rupiah untuk perbaikan jalan, "
        "naik dua belas persen dibanding tahun lalu."
    )
    ivr = norm(
        "Untuk cek pesanan, tekan 1. Untuk bicara dengan petugas, tekan 0. Layanan buka 08.00-17.00 WIB.",
        "cs_ivr",
    )
    assert "tekan satu" in ivr
    assert "tekan nol" in ivr
    assert ivr.endswith("pukul delapan pagi sampai pukul lima sore Waktu Indonesia Barat.")
    ceramah = norm("Rasulullah SAW dalam HR. Bukhari pada 1447 H.", "ceramah")
    assert "shallallahu 'alaihi wa sallam" in ceramah
    assert "hadis riwayat Bukhari" in ceramah
    assert "Hijriah" in ceramah
    qs = norm("QS. Al-Baqarah: 255", "ceramah")
    assert qs == "Quran surat Al-Baqarah ayat dua ratus lima puluh lima"
    assert norm("cuma 3 langkah, yg gampang bgt", "podcast") == "cuma tiga langkah, yang gampang banget"
    assert "dll" in norm("lihat dll ya", "dongeng")
    doc = norm("Pada abad ke-7, lebih dari 2,3 juta orang.", "dokumenter")
    assert doc == "Pada abad ketujuh, lebih dari dua koma tiga juta orang."


def test_normalize_off_keeps_markers_only():
    assert normalize_text("DNA 12%", profile=None, entries=ENTRIES) == "DNA 12%"
    assert (
        normalize_text("{{Yogyakarta|Jogjakarta}} 12", profile=None, entries=ENTRIES)
        == "Jogjakarta 12"
    )
