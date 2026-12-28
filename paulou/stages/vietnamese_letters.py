"""Vietnamese letters, for eSpeak only (Decision Log D85).

Pure function. eSpeak NG's French voice spells out a word that holds a letter
it does not know: "Nguyễn" becomes "n, g, u, y, lettre 1EC5, n". The marks are
therefore dropped where eSpeak reads the text (the G2P fallback and Kokoro's
phonemes), never in the text shown to the learner.

Only letters used by Vietnamese and not by French are touched. "ê" or "à" stay
as they are, and so does "ñ", which eSpeak already reads well.
"""

import re
import unicodedata

# U+1EA0-U+1EF9 is the Unicode block of Vietnamese precomposed letters.
_VIETNAMESE_RE = re.compile("[\u1ea0-\u1ef9ăĂđĐĩĨơƠưƯũŨ]")
_NOT_DECOMPOSED = {"đ": "d", "Đ": "D"}


def drop_vietnamese_marks(text: str) -> str:
    """"Nguyễn" -> "Nguyen", "Đà Nẵng" -> "Dà Nang". Same number of letters
    and words as `text` (NFC)."""
    return _VIETNAMESE_RE.sub(
        lambda m: _NOT_DECOMPOSED.get(m.group()) or unicodedata.normalize("NFD", m.group())[0],
        unicodedata.normalize("NFC", text),
    )
