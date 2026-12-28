"""Unit tests for stages/tts/kokoro_timing.py (Decision Log D69).

The phoneme strings are real misaki 0.9.4 `EspeakG2P("fr-fr")` output
(espeak-ng 1.52), copied here so the tests need neither espeak nor the
model. Durations are made up.
"""

import pytest

from stages.tts.kokoro_timing import group_text_words, word_timings_from_durations

LES_ENFANTS_TEXT = "Les enfants ont acheté des pommes."
LES_ENFANTS_PS = "lez ɑ̃fˈɑ̃z ˈɔ̃t aʃtˈe de pˈɔm."


def _vocab_of(*strings: str, drop: str = "") -> set[str]:
    return {ch for s in strings for ch in s} - set(drop)


def _durations(phonemes: str, vocab, per_char: int = 2, bos: int = 4, eos: int = 3) -> list[int]:
    kept = [ch for ch in phonemes if ch in vocab]
    return [bos] + [per_char] * len(kept) + [eos]


def test_one_window_per_word_in_order_without_overlap():
    vocab = _vocab_of(LES_ENFANTS_PS)
    timings = word_timings_from_durations(
        LES_ENFANTS_TEXT, LES_ENFANTS_PS, _durations(LES_ENFANTS_PS, vocab), vocab
    )
    assert [t.word for t in timings] == LES_ENFANTS_TEXT.split()
    assert all(t.start_ms < t.end_ms for t in timings)
    assert all(a.end_ms <= b.start_ms for a, b in zip(timings, timings[1:]))


def test_window_is_the_sum_of_the_word_characters_frames_plus_half_spaces():
    # "lez" = 3 characters, each 2 frames, after a 4-frame start token:
    # frames 4..10. The following space (frames 10..12) is split: "lez"
    # ends at 11 (275 ms) and "ɑ̃fˈɑ̃z" (7 characters: ɑ and the combining
    # tilde count separately) starts there and ends at 12 + 14 = 26 frames,
    # plus half the next space: 27 frames = 675 ms.
    vocab = _vocab_of(LES_ENFANTS_PS)
    timings = word_timings_from_durations(
        LES_ENFANTS_TEXT, LES_ENFANTS_PS, _durations(LES_ENFANTS_PS, vocab), vocab
    )
    assert (timings[0].start_ms, timings[0].end_ms) == (100, 275)
    assert (timings[1].start_ms, timings[1].end_ms) == (275, 675)


def test_consecutive_words_touch():
    vocab = _vocab_of(LES_ENFANTS_PS)
    timings = word_timings_from_durations(
        LES_ENFANTS_TEXT, LES_ENFANTS_PS, _durations(LES_ENFANTS_PS, vocab), vocab
    )
    assert all(a.end_ms == b.start_ms for a, b in zip(timings, timings[1:]))


def test_odd_space_duration_is_split_in_half_frames():
    vocab = _vocab_of(LES_ENFANTS_PS)
    durations = _durations(LES_ENFANTS_PS, vocab)
    durations[4] = 3  # the space after "lez" (start token + 3 characters before it)
    timings = word_timings_from_durations(LES_ENFANTS_TEXT, LES_ENFANTS_PS, durations, vocab)
    assert timings[0].end_ms == timings[1].start_ms == round((10 + 1.5) * 25)


def test_characters_missing_from_vocab_are_skipped_like_the_model_does():
    # Drop the stress mark: the model filters it out, so it has no duration
    # entry, and the windows must shift accordingly.
    vocab = _vocab_of(LES_ENFANTS_PS, drop="ˈ")
    durations = _durations(LES_ENFANTS_PS, vocab)
    timings = word_timings_from_durations(LES_ENFANTS_TEXT, LES_ENFANTS_PS, durations, vocab)
    assert (timings[1].start_ms, timings[1].end_ms) == (275, 275 + (1 + 12 + 1) * 25)


def test_trailing_punctuation_is_not_in_the_word_window():
    vocab = _vocab_of(LES_ENFANTS_PS)
    durations = _durations(LES_ENFANTS_PS, vocab)
    durations[-2] = 40  # a long pause on the final "."
    timings = word_timings_from_durations(LES_ENFANTS_TEXT, LES_ENFANTS_PS, durations, vocab)
    total_without_pause = sum(durations[:-2])
    assert timings[-1].end_ms == total_without_pause * 25  # ends with "m", not after the pause


def test_space_next_to_punctuation_is_a_pause_not_a_transition():
    text = "Je voudrais un café, s'il vous plaît."
    ps = "ʒə vudʁˈɛz œ̃ kafˈe, sil vu plˈɛ."
    vocab = _vocab_of(ps)
    durations = _durations(ps, vocab)
    comma = [ch for ch in ps if ch in vocab].index(",")
    durations[comma + 1] = 10  # the comma pause
    durations[comma + 2] = 6  # the space after it
    timings = word_timings_from_durations(text, ps, durations, vocab)
    cafe, sil = timings[3], timings[4]
    assert sil.start_ms - cafe.end_ms == (10 + 6) * 25


def test_punctuation_only_tokens_get_no_window():
    text = "aux « gilets jaunes » et aux agriculteurs"
    ps = "o “ ʒilˈɛ ʒˈon ” e oz aɡʁikyltˈœʁ"
    vocab = _vocab_of(ps)
    timings = word_timings_from_durations(text, ps, _durations(ps, vocab), vocab)
    assert [t.word for t in timings] == ["aux", "gilets", "jaunes", "et", "aux", "agriculteurs"]


def test_hyphenated_and_elided_words_keep_their_text_token():
    text = "Bonjour, comment allez-vous aujourd'hui ?"
    ps = "bɔ̃ʒˈuʁ, kɔmˌɑ̃ alˈevuz oʒuʁdyˈi ?"
    vocab = _vocab_of(ps)
    timings = word_timings_from_durations(text, ps, _durations(ps, vocab), vocab)
    assert [t.word for t in timings] == ["Bonjour,", "comment", "allez-vous", "aujourd'hui"]


def test_offset_shifts_every_window_and_clamps_at_zero():
    vocab = _vocab_of(LES_ENFANTS_PS)
    durations = _durations(LES_ENFANTS_PS, vocab)
    base = word_timings_from_durations(LES_ENFANTS_TEXT, LES_ENFANTS_PS, durations, vocab)
    late = word_timings_from_durations(LES_ENFANTS_TEXT, LES_ENFANTS_PS, durations, vocab, offset_ms=30)
    early = word_timings_from_durations(LES_ENFANTS_TEXT, LES_ENFANTS_PS, durations, vocab, offset_ms=-150)
    assert [t.start_ms + 30 for t in base] == [t.start_ms for t in late]
    assert early[0].start_ms == 0


def test_word_count_mismatch_raises():
    with pytest.raises(ValueError, match="words"):
        word_timings_from_durations("les amis", "lezami", [1, 1, 1, 1, 1, 1, 1, 1], set("lezami"))


def test_duration_count_mismatch_raises():
    vocab = _vocab_of(LES_ENFANTS_PS)
    durations = _durations(LES_ENFANTS_PS, vocab)[:-1]
    with pytest.raises(ValueError, match="durations"):
        word_timings_from_durations(LES_ENFANTS_TEXT, LES_ENFANTS_PS, durations, vocab)


def test_word_with_no_known_phoneme_raises():
    vocab = _vocab_of(LES_ENFANTS_PS, drop="lez")
    with pytest.raises(ValueError, match="no phoneme"):
        word_timings_from_durations(
            LES_ENFANTS_TEXT, LES_ENFANTS_PS, _durations(LES_ENFANTS_PS, vocab), vocab
        )


# --- Phrases espeak reads as one word (D84); real misaki output ------------

_ESPEAK = {
    "parce que": "paʁskˌə",
    "Qu'est-ce que": "kɛskˌə",
    "je suis": "ʒə syˈi",
    "–": "",
}


def _phonemize(phrase):
    return _ESPEAK.get(phrase, "x " * len(phrase.split()))


def test_words_read_as_one_get_one_shared_window():
    # "Je reste ici parce que je suis malade." was refused by the live app.
    text, ps = "ici parce que je suis là.", "isˈi paʁskˌə ʒə syˌi lˈa."
    words = group_text_words(text, ps, _phonemize)
    assert words == ["ici", "parce que", "je", "suis", "là."]

    vocab = _vocab_of(ps)
    timings = word_timings_from_durations(text, ps, _durations(ps, vocab), vocab, words=words)
    assert [t.word for t in timings] == words
    assert all(a.end_ms == b.start_ms for a, b in zip(timings, timings[1:]))


def test_grouping_keeps_the_question_mark_apart():
    assert group_text_words("Qu'est-ce que c'est ?", "kɛskˌə sˈɛ ?", _phonemize) == ["Qu'est-ce que", "c'est", "?"]


def test_a_lone_dash_joins_the_word_before_it():
    assert group_text_words("Paris – Marseille", "paʁˈi maʁsˈɛj", _phonemize) == ["Paris –", "Marseille"]


def test_matching_counts_are_left_alone_without_asking_espeak():
    def never(_):
        raise AssertionError("not needed")

    assert group_text_words("les enfants", "lez ɑ̃fˈɑ̃", never) == ["les", "enfants"]


def test_an_unexplained_difference_still_raises():
    words = group_text_words("un deux trois", "a b", _phonemize)
    vocab = _vocab_of("a b")
    with pytest.raises(ValueError, match="words"):
        word_timings_from_durations("un deux trois", "a b", _durations("a b", vocab), vocab, words=words)
