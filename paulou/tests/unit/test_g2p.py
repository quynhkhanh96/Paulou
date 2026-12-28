import shutil
from pathlib import Path

import pytest

from stages.chunk_analyzer.g2p.lexique_espeak import LexiqueEspeakG2P, _load_lexicon, _parse_espeak_ipa, load_lexique400

FIXTURE_LEXICON = Path(__file__).parent.parent / "fixtures" / "g2p_golden.tsv"

espeak_installed = pytest.mark.skipif(
    shutil.which("espeak-ng") is None,
    reason="espeak-ng is a system dependency, not installed in this environment",
)


# --- Dictionary lookup path (fast, no external dependency) ------------------

def test_dict_lookup_returns_source_dict():
    g2p = LexiqueEspeakG2P(FIXTURE_LEXICON)
    phonemes, source = g2p.phonemize("bonjour")
    assert phonemes == ["b", "ɔ̃", "ʒ", "u", "ʁ"]
    assert source == "dict"


def test_dict_lookup_is_case_insensitive():
    g2p = LexiqueEspeakG2P(FIXTURE_LEXICON)
    phonemes, source = g2p.phonemize("Bonjour")
    assert source == "dict"
    assert phonemes == ["b", "ɔ̃", "ʒ", "u", "ʁ"]


def test_load_lexicon_raises_on_malformed_line(tmp_path):
    bad_file = tmp_path / "bad_lexicon.tsv"
    bad_file.write_text("this line has no tab\n", encoding="utf-8")
    with pytest.raises(ValueError):
        _load_lexicon(bad_file)


def test_missing_lexicon_file_raises():
    with pytest.raises(FileNotFoundError):
        LexiqueEspeakG2P("/nonexistent/path/lexicon.tsv")


def test_parse_espeak_ipa_writes_the_glide_like_lexique():
    # "lui" -> l_y_ˈi
    assert _parse_espeak_ipa("l_y_ˈi") == ["l", "ɥ", "i"]
    assert _parse_espeak_ipa("l_ˈy") == ["l", "y"]


# --- _parse_espeak_ipa (pure function, tested on canned strings — no ------
# --- binary needed; strings taken from real `espeak-ng --ipa=1` output) ----

def test_parse_espeak_ipa_simple_word():
    # "bonjour" -> b_ɔ̃_ʒ_ˈu_ʁ
    assert _parse_espeak_ipa("b_ɔ̃_ʒ_ˈu_ʁ") == ["b", "ɔ̃", "ʒ", "u", "ʁ"]


def test_parse_espeak_ipa_strips_leading_empty_token():
    # "onze" -> _ˈɔ̃_z (leading underscore produces an empty first token)
    assert _parse_espeak_ipa("_ˈɔ̃_z") == ["ɔ̃", "z"]


def test_parse_espeak_ipa_strips_trailing_hyphen():
    # "les" -> l_ˈe- (trailing hyphen is a liaison hint, not a phoneme)
    assert _parse_espeak_ipa("l_ˈe-") == ["l", "e"]


def test_parse_espeak_ipa_single_phoneme_word():
    # "un" -> ˈœ̃ (no underscores at all — single phoneme)
    assert _parse_espeak_ipa("ˈœ̃") == ["œ̃"]


# --- eSpeak-ng fallback path (requires the real binary) ---------------------

@espeak_installed
def test_fallback_to_espeak_for_unknown_word():
    g2p = LexiqueEspeakG2P(FIXTURE_LEXICON)
    phonemes, source = g2p.phonemize("xylophone")  # not in the fixture lexicon
    assert source == "espeak"
    assert len(phonemes) > 0


@espeak_installed
def test_espeak_fallback_output_has_no_stress_marks():
    g2p = LexiqueEspeakG2P(FIXTURE_LEXICON)
    phonemes, _ = g2p.phonemize("xylophone")
    assert all("ˈ" not in p and "ˌ" not in p for p in phonemes)


@espeak_installed
def test_a_vietnamese_name_is_not_spelled_out():
    # D85: "Nguyễn" came out as "n, g, u, y, lettre 1EC5, n".
    g2p = LexiqueEspeakG2P(FIXTURE_LEXICON)
    assert g2p.phonemize("Nguyễn") == g2p.phonemize("Nguyen")
    assert len(g2p.phonemize("Nguyễn")[0]) < 9
    assert g2p.phonemize("Señor") != g2p.phonemize("Senor")  # "ñ" is kept: read well as it is


@espeak_installed
def test_espeak_fallback_never_raises_for_unknown_word():
    # Codebase Conventions: phonemize() must never raise for "word not
    # found" — falling back to eSpeak is the designed behavior.
    g2p = LexiqueEspeakG2P(FIXTURE_LEXICON)
    phonemes, source = g2p.phonemize("anticonstitutionnellement")
    assert source == "espeak"
    assert len(phonemes) > 0


def test_espeak_not_found_gives_actionable_error(monkeypatch):
    # Confirmed real failure mode: on a machine without espeak-ng on PATH
    # (e.g. a fresh Windows install), subprocess.run raised a bare
    # FileNotFoundError ("[WinError 2] The system cannot find the file
    # specified") with no indication of what was actually missing. This
    # locks in the fix: a clear, actionable RuntimeError instead.
    import subprocess as subprocess_module

    def _raise_not_found(*args, **kwargs):
        raise FileNotFoundError()

    monkeypatch.setattr(subprocess_module, "run", _raise_not_found)

    g2p = LexiqueEspeakG2P(FIXTURE_LEXICON)
    with pytest.raises(RuntimeError, match="espeak-ng executable not found"):
        g2p.phonemize("xylophone")


# --- Several pronunciations for one spelling (D83) -------------------------


def _lexique(tmp_path, *rows, header="1_Mot\t3_Phono_IPA\t10_FreqMot"):
    path = tmp_path / "lexique.tsv"
    path.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")
    return load_lexique400(path)


def test_the_most_frequent_pronunciation_wins_whatever_the_order(tmp_path):
    # Found on "Il est six heures": the noun (east) came last and replaced the verb.
    assert _lexique(tmp_path, "est\tɛ\t9000", "est\tɛst\t20")["est"] == ["ɛ"]
    assert _lexique(tmp_path, "est\tɛst\t20", "est\tɛ\t9000")["est"] == ["ɛ"]


def test_entries_with_the_same_pronunciation_add_up(tmp_path):
    rows = ("mot\ta\t4", "mot\tb\t5", "mot\ta\t4")  # e.g. a verb and an auxiliary
    assert _lexique(tmp_path, *rows)["mot"] == ["a"]


def test_without_a_usable_frequency_the_last_entry_wins(tmp_path):
    assert _lexique(tmp_path, "mot\ta\t", "mot\tb\t?")["mot"] == ["b"]
    assert _lexique(tmp_path, "mot\ta", "mot\tb", header="1_Mot\t3_Phono_IPA")["mot"] == ["b"]


# --- Real Lexique400 database (Decision Log D30) ---------------------------
# 33MB, not committed to the repo (.gitignore) — skipped automatically if
# the file isn't present at the expected path. Download separately.

LEXIQUE400_PATH = Path(__file__).parent.parent.parent / "data" / "Lexique400.tsv"

lexique400_available = pytest.mark.skipif(
    not LEXIQUE400_PATH.exists(),
    reason="Lexique400.tsv not present (git-ignored, download separately — see SETUP.md)",
)


@lexique400_available
def test_from_lexique400_loads_known_words():
    g2p = LexiqueEspeakG2P.from_lexique400(LEXIQUE400_PATH)
    phonemes, source = g2p.phonemize("bonjour")
    assert phonemes == ["b", "ɔ̃", "ʒ", "u", "ʁ"]
    assert source == "dict"


@lexique400_available
def test_from_lexique400_reads_est_as_the_verb():
    g2p = LexiqueEspeakG2P.from_lexique400(LEXIQUE400_PATH)
    assert g2p.phonemize("est") == (["ɛ"], "dict")  # not /ɛst/, the noun (D83)


@lexique400_available
def test_from_lexique400_nasal_vowel_is_one_phoneme():
    # Verifies the combining-mark segmentation: "ɔ̃" (base + combining
    # tilde) must be ONE phoneme, not two.
    g2p = LexiqueEspeakG2P.from_lexique400(LEXIQUE400_PATH)
    phonemes, _ = g2p.phonemize("avons")
    assert phonemes == ["a", "v", "ɔ̃"]
    assert len(phonemes[-1]) == 2  # base char + combining tilde, one phoneme


@lexique400_available
def test_from_lexique400_has_substantial_coverage():
    g2p = LexiqueEspeakG2P.from_lexique400(LEXIQUE400_PATH)
    assert len(g2p._lexicon) > 100_000


@lexique400_available
def test_from_lexique400_elided_clitics_are_real_dictionary_entries():
    # If Lexique400 has its own entries for elided forms, dict lookup
    # returns them directly — the eSpeak fallback (confirmed to mishandle
    # "l'" as the letter name "elle", see elision.py) is never reached.
    g2p = LexiqueEspeakG2P.from_lexique400(LEXIQUE400_PATH)
    phonemes, source = g2p.phonemize("l'")
    assert source == "dict"
    assert phonemes == ["l"]


@espeak_installed
@pytest.mark.parametrize(
    "word, expected",
    [
        ("Excusez-moi", "ɛkskyzemwa"),
        ("puis-je", "pɥiʒ"),
        ("a-t-il", "atil"),
        ("sont-ils", "sɔ̃til"),
        ("est-ce", "ɛs"),
        ("allez-y", "alezi"),
        ("vas-y", "vazi"),
    ],
)
def test_espeak_reads_hyphenated_words_as_one(word, expected):
    phonemes, source = LexiqueEspeakG2P(lexicon={}).phonemize(word)
    assert source == "espeak"
    assert "".join(phonemes) == expected


@espeak_installed
def test_leading_hyphen_is_not_read_as_an_espeak_option():
    # "-moi" used to give no phonemes at all
    g2p = LexiqueEspeakG2P(lexicon={})
    assert g2p.phonemize("-moi")[0] == ["m", "w", "a"]
    assert g2p.phonemize("-")[0] == []
