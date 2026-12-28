"""Word timings for Kokoro-82M from its predicted phoneme durations (D69).

Pure function -- no Protocol/registry (Decision Log D12), the same category
as `timing_alignment.py`. The model-backed provider that calls it is
`stages/tts/kokoro_tts.py`; keeping this part separate lets it be tested
without torch or the model weights.

Why this exists: the `kokoro` package returns word timestamps for English
only. For every language, though, the model returns `pred_dur`: how many
frames it spends on each input symbol. The input symbols are the characters
of the phoneme string (espeak-ng IPA, via misaki's `EspeakG2P`), so each
word's time window is the sum of the frames of its own characters.

How characters map to `pred_dur` (verified by reading kokoro 0.9.4,
`KModel.forward`): characters missing from the model's vocab are DROPPED
before the model sees them, and a start and an end token are added, so
`pred_dur[0]` is the start token, `pred_dur[k + 1]` is the k-th KEPT
character, and `pred_dur[-1]` is the end token. One frame is 600 samples at
24 kHz = 25 ms (kokoro's own comment in `KPipeline.join_timestamps`).

How phoneme words map to text words: espeak keeps one phoneme word per
whitespace-separated text word for French (checked on 15 sentences with
espeak-ng 1.52 through phonemizer: liaison, elision, hyphens, numbers
written out, « » quotes), so the i-th text token goes with the i-th phoneme
token. The exception is a few fixed phrases that espeak reads as one word
("parce que", "qu'est-ce que"): `group_text_words` finds them, and the phrase
then gets one window (D84). A liaison consonant is written at the END of the first word by
espeak ("les enfants" -> "lez ɑ̃fˈɑ̃z"), so it falls in the first word's
window. If the two token counts ever differ, this raises rather than guess
(same policy as `locate_spans`): a mis-placed window would cut the wrong
audio for the learner to imitate.

Spaces: the model gives the space between two words frames of its own (the
transition between them). That space is split in half between the two words,
as kokoro does for English, so their windows touch. A space next to
punctuation is a pause and belongs to no word.

KNOWN LIMITS (D69, accepted for MVP):
- The windows are the model's PLANNED durations; whether the audio really
  lines up with them was NOT established. The local check (2026-11) found no
  reliable reference: wav2vec2's CTC peaks sit inside the phones and it
  misses short phones at word edges. Checked by ear only.
- kokoro's own English timestamps shift everything 3 frames (75 ms) earlier
  ("TODO: Is -3 an appropriate offset?" in its source); here the shift is
  the `offset_ms` knob, 0 by default.
- Punctuation inside a phoneme token (the "." of "pˈɔm.") gets frames (a
  pause) but is left out of the word's window.
"""

import string
from collections.abc import Callable, Container, Sequence

from core.models import WordTiming

FRAME_MS = 25.0  # 600 samples per frame at 24 kHz

# Characters that never belong to a word's sound: ASCII punctuation plus the
# quotes and dashes espeak passes through.
_PUNCTUATION = frozenset(string.punctuation) | frozenset("«»“”‘’…—–¡¿")


def _has_letters(token: str) -> bool:
    return any(ch.isalnum() for ch in token)


_LONGEST_PHRASE = 4


def group_text_words(
    text: str, phonemes: str, phonemize: Callable[[str], str]
) -> list[str]:
    """The text's words, with the phrases that espeak reads as ONE word joined
    ("Parce que"), so that there is one item per word of `phonemes`.

    Returns the plain words when the counts already agree. Otherwise tries,
    from left to right, whether 4, 3 or 2 neighbouring words come out of
    `phonemize` as a single word, and joins a lone dash, which espeak drops, to
    the word before it. The result can still have the wrong count;
    `word_timings_from_durations` then raises.
    """
    words = text.split()
    target = len(phonemes.split())
    if len(words) == target:
        return words
    groups: list[str] = []
    i = 0
    while i < len(words):
        size = 1
        for n in range(min(_LONGEST_PHRASE, len(words) - i), 1, -1):
            phrase = " ".join(words[i : i + n])
            if all(_has_letters(w) for w in words[i : i + n]) and len(phonemize(phrase).split()) == 1:
                size = n
                break
        if groups and not _has_letters(words[i]) and not phonemize(words[i]).strip():
            groups[-1] += " " + words[i]  # a lone dash: espeak drops it
        else:
            groups.append(" ".join(words[i : i + size]))
        i += size
    return groups


def word_timings_from_durations(
    text: str,
    phonemes: str,
    durations: Sequence[int],
    vocab: Container[str],
    frame_ms: float = FRAME_MS,
    offset_ms: int = 0,
    words: Sequence[str] | None = None,
) -> list[WordTiming]:
    """One WordTiming per text token that has a letter or digit.

    `text` is what was synthesized; `phonemes` is the exact string given to
    the model; `durations` is its `pred_dur` (start token, one entry per
    character of `phonemes` that is in `vocab`, end token); `vocab` is the
    model's symbol table (`KModel.vocab`). `offset_ms` shifts every window
    (positive = later), clamped at 0. `words` replaces `text.split()` when some
    words are read together (`group_text_words`).

    `WordTiming.word` is the text token as written ("enfants", "pommes.",
    "allez-vous"); `locate_spans` compares words letter by letter, so the
    attached punctuation does not matter.

    Raises ValueError if the token counts differ, if `durations` does not
    match the kept characters, or if a word has no phoneme in `vocab`.
    """
    text_tokens = list(words) if words is not None else text.split()
    phoneme_tokens = phonemes.split()
    if len(text_tokens) != len(phoneme_tokens):
        raise ValueError(
            f"Kokoro phonemes have {len(phoneme_tokens)} words for {len(text_tokens)} "
            f"text words: {phonemes!r} vs {text!r}"
        )

    # Owner (phoneme token index) of each KEPT character -- None for spaces
    # and punctuation -- and whether that character is a space.
    owners: list[int | None] = []
    is_space: list[bool] = []
    token_index = -1
    in_token = False
    for ch in phonemes:
        if ch.isspace():
            in_token = False
        elif not in_token:
            in_token = True
            token_index += 1
        if ch in vocab:
            owners.append(None if ch.isspace() or ch in _PUNCTUATION else token_index)
            is_space.append(ch.isspace())

    if len(durations) != len(owners) + 2:
        raise ValueError(
            f"{len(durations)} durations for {len(owners)} kept phoneme characters "
            "(expected one per character plus start and end tokens)"
        )

    # Frame where each kept character starts; character k is durations[k + 1].
    starts: list[int] = []
    cursor = int(durations[0])
    for k in range(len(owners)):
        starts.append(cursor)
        cursor += int(durations[k + 1])

    # Window of each word, in (fractional) frames. A space BETWEEN two words
    # is split in half: the first half ends the word before, the second half
    # starts the word after (as kokoro does for its English timestamps), so
    # consecutive windows touch and a cut keeps the transition between the
    # words. A space next to punctuation (", ", " «") is left out: there it
    # is a pause, not a transition.
    spans: dict[int, list[float]] = {}
    pending_start: float | None = None
    for k, owner in enumerate(owners):
        start, length = starts[k], int(durations[k + 1])
        if owner is None:
            before = owners[k - 1] if k > 0 else None
            after = owners[k + 1] if k + 1 < len(owners) else None
            if is_space[k] and before is not None and after is not None and before != after:
                middle = start + length / 2
                spans[before][1] = middle
                pending_start = middle
            else:
                pending_start = None
            continue
        if owner not in spans:
            spans[owner] = [start if pending_start is None else pending_start, start + length]
        else:
            spans[owner][1] = start + length
        pending_start = None

    timings: list[WordTiming] = []
    for i, word in enumerate(text_tokens):
        if not _has_letters(word):
            continue  # "«", "?", "—": no sound of their own
        if i not in spans:
            raise ValueError(f"Word {word!r} has no phoneme known to the model ({phoneme_tokens[i]!r})")
        first, last = spans[i]
        start = max(0, round(first * frame_ms + offset_ms))
        end = max(0, round(last * frame_ms + offset_ms))
        timings.append(WordTiming(word=word, start_ms=start, end_ms=end))
    return timings

