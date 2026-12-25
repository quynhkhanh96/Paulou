"""Put hyphenated words back together after spaCy has split them (D77).

Pure, deterministic logic -- no Protocol/registry wrapper (D12).

spaCy splits most words at a hyphen, in several ways: "Excusez-moi" ->
"Excusez", "-moi"; "a-t-il" -> "a", "-t", "-il"; "Allez-y" -> "Allez", "-",
"y"; but "Est-il" and "rendez-vous" stay whole. Taken alone, the pieces have
no usable pronunciation ("-t", "-moi") and the sounds that appear between
them are lost ("sont-ils" is /sɔ̃til/). The TTS also times a hyphenated word
as ONE word, so its pieces could not be played separately anyway. A
hyphenated word is therefore one word for the rest of the Chunk Analyzer.
"""

_HYPHENS = "-\u2010\u2011"


def join_hyphenated_words(text: str, tagged: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Words of `text` with their POS: punctuation dropped, hyphenated words whole.

    `tagged` is the (token, POS) list spaCy gives for `text`. Pieces are joined
    only when nothing separates them in `text`, so a spaced dash ("Paris - Lyon")
    joins nothing. A joined word keeps the POS of its first piece, the one that
    counts for a liaison with its neighbours ("quarante-deux ans": NUM).
    """
    words: list[tuple[str, str]] = []
    end_of_word = -1  # where the last word stops in `text`; -1 = nothing to join to
    cursor = 0
    for token, pos in tagged:
        start = text.find(token, cursor)
        if start < 0:  # spaCy never rewrites token text; guard anyway
            raise ValueError(f"Token {token!r} not found in {text!r} after {cursor}")
        cursor = start + len(token)

        has_letters = any(ch.isalnum() for ch in token)
        is_hyphen = bool(token) and all(ch in _HYPHENS for ch in token)
        if words and start == end_of_word:
            previous, previous_pos = words[-1]
            after_hyphen = previous[-1] in _HYPHENS
            # "va-t'en" -> "Va", "-", "t'", "en": "en" follows the apostrophe
            after_elision = previous[-1] == "'" and any(ch in _HYPHENS for ch in previous)
            if is_hyphen or (has_letters and (token[0] in _HYPHENS or after_hyphen or after_elision)):
                words[-1] = (previous + token, previous_pos)
                end_of_word = cursor
                continue

        if has_letters and pos != "PUNCT":
            words.append((token, pos))
            end_of_word = cursor
        else:
            end_of_word = -1

    cleaned = []
    for word, pos in words:
        for hyphen in _HYPHENS[1:]:
            word = word.replace(hyphen, "-")
        cleaned.append((word.strip("-"), pos))
    return cleaned
