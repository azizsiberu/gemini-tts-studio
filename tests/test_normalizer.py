from pathlib import Path

from app.db import Database
from app.normalizer import normalize_text
from app.normalizer.lexicon import DEFAULT_DIR, Lexicon
from app.normalizer.numbers import ordinal_word, terbilang

ROOT = Path(__file__).resolve().parents[1]


def lex(tmp_path):
    return Lexicon(Database(str(tmp_path / "n.db")), DEFAULT_DIR)


def norm(tmp_path, text, profile="umum", **kwargs):
    value, warnings = normalize_text(text, profile=profile, lexicon=lex(tmp_path), **kwargs)
    return value, warnings


def test_terbilang_range():
    assert terbilang(0) == "nol"
    assert terbilang(1) == "satu"
    assert terbilang(10) == "sepuluh"
    assert terbilang(11) == "sebelas"
    assert terbilang(12) == "dua belas"
    assert terbilang(21) == "dua puluh satu"
    assert terbilang(100) == "seratus"
    assert terbilang(101) == "seratus satu"
    assert terbilang(111) == "seratus sebelas"
    assert terbilang(200) == "dua ratus"
    assert terbilang(1000) == "seribu"
    assert terbilang(1001) == "seribu satu"
    assert terbilang(2000) == "dua ribu"
    assert terbilang(1_250_000) == "satu juta dua ratus lima puluh ribu"
    assert terbilang(1_000_000) == "satu juta"
    assert terbilang(1_000_000_000) == "satu miliar"
    assert terbilang(1_000_000_000_000) == "satu triliun"
    assert terbilang(-5) == "minus lima"
    assert ordinal_word(1) == "pertama"
    assert ordinal_word(3) == "ketiga"
    assert ordinal_word(7) == "ketujuh"
    assert ordinal_word(20) == "kedua puluh"


def test_numbers_currency_percent(tmp_path):
    assert norm(tmp_path, "1.250.000")[0] == "satu juta dua ratus lima puluh ribu"
    assert norm(tmp_path, "3,75")[0] == "tiga koma tujuh lima"
    assert norm(tmp_path, "-5")[0] == "minus lima"
    assert norm(tmp_path, "Rp99.000")[0] == "sembilan puluh sembilan ribu rupiah"
    assert norm(tmp_path, "Rp 1,5 M")[0] == "satu koma lima miliar rupiah"
    assert norm(tmp_path, "Rp2 jt")[0] == "dua juta rupiah"
    assert norm(tmp_path, "Rp1,5 triliun")[0] == "satu koma lima triliun rupiah"
    assert norm(tmp_path, "US$10")[0] == "sepuluh dolar Amerika"
    assert norm(tmp_path, "12%")[0] == "dua belas persen"
    assert norm(tmp_path, "0,5%")[0] == "nol koma lima persen"


def test_dates_times_ordinals(tmp_path):
    assert (
        norm(tmp_path, "27/11/2026")[0]
        == "dua puluh tujuh November dua ribu dua puluh enam"
    )
    assert norm(tmp_path, "2026-11-27")[0] == "dua puluh tujuh November dua ribu dua puluh enam"
    assert norm(tmp_path, "27 Nov 2026")[0] == "dua puluh tujuh November dua ribu dua puluh enam"
    assert (
        norm(tmp_path, "23.50 WIB")[0]
        == "pukul dua puluh tiga lewat lima puluh menit Waktu Indonesia Barat"
    )
    assert norm(tmp_path, "08:00 WITA")[0] == "pukul delapan Waktu Indonesia Tengah"
    assert norm(tmp_path, "ke-3")[0] == "ketiga"
    hours, _ = norm(tmp_path, "08.00-17.00 WIB", profile="cs_ivr")
    assert hours == "pukul delapan pagi sampai pukul lima sore Waktu Indonesia Barat"


def test_units_formula_url_phone(tmp_path):
    assert norm(tmp_path, "5 km")[0] == "lima kilometer"
    assert norm(tmp_path, "30°C")[0] == "tiga puluh derajat Celsius"
    assert norm(tmp_path, "2 + 3 = 5", profile="edukatif")[0] == "dua tambah tiga sama dengan lima"
    assert norm(tmp_path, "www.contoh.com", profile="iklan")[0] == "w w w titik contoh titik com"
    assert norm(tmp_path, "cs@contoh.id", profile="iklan")[0] == "c s et contoh titik i d"
    phone, _ = norm(tmp_path, "0812-3456-7890", profile="iklan")
    assert phone == "nol delapan satu dua tiga empat lima enam tujuh delapan sembilan nol"
    assert norm(tmp_path, "roti & selai")[0] == "roti dan selai"


def test_lexicon_acronyms_and_islamic(tmp_path):
    assert norm(tmp_path, "dll")[0] == "dan lain-lain"
    assert norm(tmp_path, "DPR")[0] == "de pe er"
    assert norm(tmp_path, "UNESCO")[0] == "unesko"
    assert norm(tmp_path, "DNA")[0] == "de en a"
    assert norm(tmp_path, "Sari dan Budi")[0] == "Sari dan Budi"
    assert norm(tmp_path, "CO2")[0] == "CO2"
    spoken, warnings = norm(tmp_path, "Rasulullah SAW dan HR. Bukhari", profile="ceramah")
    assert "shallallahu 'alaihi wa sallam" in spoken
    assert "hadis riwayat Bukhari" in spoken
    qs, _ = norm(tmp_path, "QS. Al-Baqarah: 255", profile="ceramah")
    assert qs == "Quran surat Al-Baqarah ayat dua ratus lima puluh lima"
    assert norm(tmp_path, "1447 H", profile="ceramah")[0] == "seribu empat ratus empat puluh tujuh Hijriah"
    arabic, warnings = norm(tmp_path, "بسم الله", profile="ceramah")
    assert warnings == ["arabic_script_detected"]


def test_roman_and_slang(tmp_path):
    assert norm(tmp_path, "Bab IV", profile="audiobook")[0] == "Bab empat"
    assert norm(tmp_path, "abad XX", profile="dokumenter")[0] == "abad kedua puluh"
    assert norm(tmp_path, "abad ke-7", profile="dokumenter")[0] == "abad ketujuh"
    assert norm(tmp_path, "gpp bgt", profile="podcast")[0] == "nggak apa-apa banget"
    assert norm(tmp_path, "yg", profile="podcast")[0] == "yang"


def test_markers_and_disable(tmp_path):
    assert norm(tmp_path, "{{Yogyakarta|Jogjakarta}}")[0] == "Jogjakarta"
    assert norm(tmp_path, "{{raw:1.250}}")[0] == "1.250"
    assert norm(tmp_path, "12%", enabled=False)[0] == "12%"
    assert norm(tmp_path, "30/11", profile="iklan")[0] == "tiga puluh November"


def test_english_locale(tmp_path):
    assert norm(tmp_path, "1,250,000", locale="en")[0] == "satu juta dua ratus lima puluh ribu"
    assert norm(tmp_path, "3.75", locale="en")[0] == "tiga koma tujuh lima"


def test_sqlite_override(tmp_path):
    store = lex(tmp_path)
    store.db.execute(
        "INSERT INTO lexicon (term, replacement, type, mode_scope, case_sensitive) VALUES (?, ?, ?, ?, 0)",
        ("dll", "dan lain lain", "singkatan", ""),
    )
    text, _ = normalize_text("dll", lexicon=store)
    assert text == "dan lain lain"
