# Paulou — Architecture Spec

Internal design reference: data models, stage interfaces, API and folder layout. The README is the public summary; the Decision Log ("D" numbers) explains why things are the way they are. When this note and the README disagree, this note is right. When this note and the code disagree, the code is right and this note needs an update.

Last checked against the code: 2026-12-26.

---

## Overview

```
Sentence typed by the learner
        │
        ▼
[0] Text normalization     — numbers, times, abbreviations, apostrophes → words (D68)
        │
        ▼
[1] Sentence parser        — splits into rhythm groups, "chunks" (D67)
        │
        ▼
[2] Chunk analyzer         — POS tags, liaison, elision, phonemes → practice units
        │
        ▼
[3] TTS                    — one pass per sentence and speed, then cut by word timings (D5, D69)
        │
        ▼
[4] Practice UI            — whole sentence, chunk or unit: listen, record
        │
        ▼
[5] Speech assessment      — free phone recognition, then 3-way alignment with the
        │                    expected phonemes (D36)
        ▼
[6] API and result view    — ops, close/far classification, what to fix first (D63, D64)
```

`PaulouPipeline` (`pipeline.py`) covers 0 to 3 and 5. The backend wraps it; the frontend covers 4 and the display part of 6.

**Current implementations** (`core/config.py`; none needs an API key):

| Stage | Default | Alternatives |
|---|---|---|
| Parser | `rule_based` (D67) | `gemini` (D27; needs a key, not deterministic) |
| G2P | `lexique_espeak` (D30) | — |
| TTS | `kokoro` (D69; local) | `edge_tts` (D31; online, no key), `azure_neural` (needs a key) |
| Free phone recognizer | `wav2vec2_cnam` (D47) | `wav2vec2_bofenghuang` |

---

## Data model

`core/models.py`. All are frozen dataclasses with no ORM or web framework (D14).

```python
Sentence { text: str, chunks: list[Chunk] }     # text is the NORMALIZED sentence (D68); no id (D48)
Chunk    { text: str, units: list[PronunciationUnit] }

PronunciationUnit {
    id: str                       # "c{chunk}_unit_{n}", unique in the sentence
    type: Literal["single", "liaison_group", "elision_group"]
    words: list[str]              # 1 word if single, 2 otherwise
    phonemes: list[str]           # expected sounds, liaison consonant included; what recordings are aligned to
    ipa: str                      # the phonemes joined
    liaison_consonant: str | None # only for liaison_group: "z", "t", "n", "ʁ", "p" or "v"
    scoring_focus: Literal["phoneme_accuracy", "liaison_presence_and_continuity", "elision_correctness"]
    syllables: list[str]          # always [] : no stage produces it (Roadmap)
    note: str                     # always "" : no stage produces it (Roadmap)
}

LiaisonDecision {
    between: tuple[str, str]
    applies: bool                 # True only for "obligatoire"
    consonant: str | None         # None unless it applies
    rule_type: Literal["obligatoire", "interdite", "facultative"]
}

WordTiming { word: str, start_ms: int, end_ms: int }

ReferenceAudio {                  # one TTS pass; the slow pass is a second one (D48)
    audio: bytes                  # MP3 (pipeline.AUDIO_FORMAT)
    chunk_spans: list[tuple[int, int]]          # (start_ms, end_ms) per chunk
    unit_spans: dict[str, tuple[int, int]]      # keyed by unit id
}                                 # both empty: only the whole audio is usable (D85)

AlignmentOp {                     # D37
    op_type: Literal["match", "substitution", "insertion", "deletion"]
    unit_id: str
    canonical_phoneme: str | None # None only for insertion
    decoded_phoneme: str | None   # None only for deletion
    confidence: float | None      # None only for deletion
    start_ms: int | None          # None only for deletion
    end_ms: int | None
}

ScoredAlignmentOp { op: AlignmentOp, accuracy_score: int }      # D40

UnitResult {
    unit_id: str
    calibrated_score: int         # mean of the ops' accuracy_score (D40)
    scored_ops: list[ScoredAlignmentOp]
    feedback_text: str            # D41
}
```

`PhoneStats { mean, std, sample_size }` lives in `stages/speech_assessment/calibration.py`.

**Not in the model:** attempts are scored and returned, not stored (D53), except inside a report the learner sends (D80). An `Attempt` type will be needed for progress tracking (Roadmap).

**Dormant:** `RawPhoneScore`, `PhoneScore` and the `GOPScorer` protocol belong to the design that D36 replaced. Nothing uses them; do not use them in new code.

---

## Stages

"Swappable" stages have a `Protocol` in `core/interfaces.py` and are built through the registry. Everything else is a plain function (D12).

### 0. Text normalization

`stages/parsing/text_normalization.py::normalize_for_speech(text) -> str` — pure (D68).

- Unifies apostrophes to `'` and writes out abbreviations, dates, times, ordinals, euros, degrees, percentages, decimals, integers, "&" and "/". Removes emoji, arrows and bullets (D85).
- Runs in `analyze_sentence`, before any parser. The result is what the learner sees, hears and practises.
- **Limits:** partial coverage (no Roman numerals, e-mail addresses or most units); "un/une" is right only for a short list of nouns.

### 1. Sentence parser — swappable

```python
class SentenceParser(Protocol):
    def parse(self, sentence: str) -> list[str]: ...     # chunk texts
```

Contract: the chunks, put back together, give the input, apart from whitespace.

**`rule_based`** (default, D67): a thin class around `rule_chunker.py::chunk_tokens`, which is pure. It works on spaCy tags.
- Punctuation always ends a chunk.
- Never cuts inside an obligatory liaison, inside an optional one in /z/, /t/ or /n/, after an elided word, across a hyphen, or after a word that leans on the next one (determiner, preposition, etc.).
- Otherwise cuts at a strong boundary from 3 estimated syllables, at a weak one from 5, and keeps chunks under about 10.
- Deterministic, so its output is not cached.
- **Limits:** decides from the two words around each gap, in one pass. Known weak cases are in D67.

**`gemini`** (D27): an LLM call. The same sentence can be split differently on two runs, so its output is cached by sentence text (`caching.py`, D55).

### 2. Chunk analyzer

`stages/chunk_analyzer/chunk_analyzer.py::analyze_chunk(chunk, g2p) -> list[PronunciationUnit]`. Works on one chunk at a time: tags it, drops punctuation, puts hyphenated words back together, decides liaisons, gets the phonemes of each word, assembles the units.

A hyphenated word is one word (`hyphenated_words.py::join_hyphenated_words`, pure, D77): spaCy splits *Excusez-moi* or *a-t-il* into pieces that have no usable pronunciation alone. Lexique400 or eSpeak NG then reads the whole word, with the sounds that appear inside it (*sont-ils* → /sɔ̃til/).

**2a. Phonemes (G2P) — swappable**

```python
class G2PProvider(Protocol):
    def phonemize(self, word: str) -> tuple[list[str], str]: ...   # phonemes, "dict" or "espeak"
```

Lexique400 first, eSpeak NG for words it does not have (D30). A word with several pronunciations gets the most frequent one (D83). The lexicon is passed as a constructor argument through `stage_kwargs` (D48). The source is not kept in the unit, so nothing shows later which words came from eSpeak.

**2b. POS tags** — `pos/spacy_tagger.py::tag_sentence`, spaCy `fr_core_news_sm`. A plain function, not swappable (D26). Also used by the rule-based parser.

**2c. Liaison rules** — `liaison/rule_engine.py::apply_liaison_rules`, pure (D4, D21, D22). One decision per pair of neighbouring words, checked in this order:

1. **Interdite:** the first word has no liaison consonant, or the second cannot take one (starts with a consonant, an aspirated *h*, or a word like *onze*, *oui*); after *et*; a noun followed by a verb.
2. **Obligatoire:** determiner + noun or adjective, pronoun + verb, adjective + noun, one-syllable preposition (*dans, en, sans, chez, sous, dès*) + word, number + noun, *très/trop* + adjective.
3. **Facultative:** everything else where a liaison is possible.

Consonants: s, x, z → /z/; t, d → /t/; n → /n/; and rarely r → /ʁ/, p → /p/. A final f becomes /v/ only in *neuf* before *ans, heures, hommes, autres* (D78).

> **Gap between intent and code.** Optional liaisons were meant to be accepted with or without the consonant. That is not implemented: a facultative pair stays two separate units without the consonant, so a learner who makes the liaison is shown an extra sound. This matters most where the rules say "optional" but speech does not: *aux enfants* (*aux* is tagged as a preposition), *vingt et un*. See the Roadmap.

**Limits:** the word lists are short starter lists (16 words with an aspirated *h*). Rare words and unusual syntax are expected to fail (D4).

**2d. Elision** — `elision/elision.py::detect_elision(word)`, pure (D28). A closed list: l', d', j', m', t', s', n', qu', c', ç'. No consonant is added, so it never competes with liaison. *Enchaînement* (see Glossary) is not modelled.

**2e. Unit assembly** — `assembly/unit_assembler.py::assemble_units`, pure (D23). From left to right: an elided word joins the next one (`elision_group`); a pair whose liaison applies becomes a `liaison_group`, with the consonant between the two words' phonemes; any other word is a `single`. A consonant the first word already ends in is not doubled (*sept heures*, *cet ami*), and a voiceless one becomes voiced (*six heures* → /sizœʁ/, D78).

A unit holds at most two words. In a chain such as *les anciens amis*, both liaisons are obligatory but only the first is kept: the units are *les‿anciens* and *amis*, and the /z/ before *amis* is not expected.

### 3. TTS — swappable

```python
class TTSProvider(Protocol):
    voice: str
    def synthesize(self, text: str, rate: float = 1.0) -> tuple[bytes, list[WordTiming]]: ...
```

One pass for the whole sentence, then cut, so that prosody and liaisons stay natural (D5). The slow version is a second pass at rate 0.7, not a stretched copy (D6). Output is MP3, cached on disk by text, voice and rate (`caching.py`, D7).

**`kokoro`** (default, D69): Kokoro-82M on CPU, French voice `ff_siwis`. Word timings come from the durations the model predicts (`kokoro_timing.py`, pure); words that eSpeak reads as one ("parce que") share one window (D84). One synthesis at a time. A sentence too long for the model raises an error instead of being cut. **Limit:** the accuracy of the word timings has not been measured.

**`edge_tts`**, **`azure_neural`** (D31): online services. edge-tts timings are off and need a shift; the backend applies 50 ms (D49).

**Finding chunks and units in the audio** — `timing_alignment.py::locate_spans(sentence, word_timings)`, pure (D48). Compares letters and digits only and raises `ValueError` if the voice and the units do not spell the same text. If one spoken word covers two units, both get the same span. `synthesize_reference` catches the error and returns the audio with empty spans: the learner can play the whole sentence, not its parts (D85).

**Cutting** — `audio_slicing.py::slice_audio`: 20 ms fades, and 50 ms of silence on each side (D5).

### 4. Practice UI

`frontend/`, Vite + React + TypeScript (D58). It only talks to the API.

- One tab per chunk, plus the whole sentence (D59). In a chunk, the learner practises the whole chunk or one unit.
- Each target: listen (normal or slow), record, see the result.
- A red tie marks the words of a `liaison_group` (`Words.tsx`, D76).
- A separate tab holds the pronunciation guide: static content, with audio from the TTS (D60, D62).
- Not shown: syllables and stress, which no stage produces.

### 5. Speech assessment

`stages/speech_assessment/speech_assessment.py::score_chunk(units, audio, recognizer, phone_stats, ...) -> list[UnitResult]` (D42). Takes any list of units: one unit, a chunk or the whole sentence. This single pass replaced an earlier two-branch design based on GOP scoring; the history is in D8-D10, D19, D20 and D33-D36.

**5a. Free phone recognizer — swappable**

```python
class FreePhoneRecognizer(Protocol):
    def decode(self, audio: bytes) -> tuple[list[str], list[float], list[tuple[int, int]]]: ...
    # phones heard, confidence of each, (start_ms, end_ms) of each
```

"Free" means that it does not know which sounds are expected. Both implementations are wav2vec2 models with greedy CTC decoding, sharing `free_decode/_wav2vec2_ctc_common.py` (D45): audio is resampled to 16 kHz, repeated frames are merged, and confidence is the mean over a phone's frames.

**Limit:** the default can hear a nasal consonant that is not there, after a nasal vowel (D47).

**5b. Alignment** — `align.py::align_phonemes`, pure (D38). Levenshtein with equal costs, giving one `AlignmentOp` per step. On a tie it prefers match or substitution, then deletion, then insertion, so one wrong sound gives one substitution. An op belongs to the unit of its expected phoneme; an insertion belongs to the unit before it, or to the first unit at the start.

**Limit:** no notion of an optional sound, so a dropped *e* (*acheté* said "ach'té") is a deletion.

**5c. Scores** — `scoring.py`, `calibration.py`, `merge.py`, pure (D11, D39, D40).
- Match: the confidence compared with native speakers' for that phone (`100 × CDF(z)`).
- Substitution or insertion: `100 × (1 − confidence)`. Deletion: 0.
- Unit: the mean of its ops.

**These numbers mean nothing yet.** The native statistics (`phone_stats`) do not exist, so placeholders are used. The API returns `null` instead of the scores, and the UI shows counts only (D57).

**5d. Feedback text** — `feedback.py::generate_feedback`, pure (D41). One overall sentence, then deletions, insertions, substitutions, then comments on the matches. Still in the API and the CLI, but **not shown in the web app** (D66). The overall sentence and the comments on matches depend on the placeholder scores.

### 6. Result view

- **Close or far** — `phone_similarity.py::near_reasons(target, produced)`, pure (D64): a hand-written table of close French confusions with their reasons. Any other substitution is far. `backend/api/mappers.py::classify_op` turns each op into a `kind`: `M` match, `S_near`, `S`, `D` deletion, `I` insertion.
- **What to show** — `frontend/src/learnerModel.ts`, pure functions: counts, what to fix first, what went well, one entry per unit (D63).
- **Wording** — all in `frontend/src/learnerText.tsx`, in English (D66).
- **Hear yourself** — the browser cuts the learner's own recording at the unit's first and last op times, plus 80 ms on each side (D65).

---

## Orchestrator

```python
class PaulouPipeline:
    def __init__(self, config, phone_stats, fallback_phone_class=None,
                 tts_cache_dir=None, parser_cache_dir=None, stage_kwargs=None): ...

    def analyze_sentence(self, text: str) -> Sentence: ...                      # stages 0-2
    def synthesize_reference(self, sentence, rate=1.0) -> ReferenceAudio: ...   # stage 3
    def slice_reference(reference, span) -> bytes: ...                          # static
    def synthesize_text(self, text, rate=1.0) -> bytes: ...                     # guide examples (D62)
    def score_attempt(self, units, audio) -> list[UnitResult]: ...              # stage 5
    def warm_up_tts(self) -> None: ...                                          # D69
```

It takes and returns plain data, and knows nothing about HTTP or the UI (D13). Stages are built on first use, so creating a pipeline loads no model.

**Registry** (`core/registry.py`): `@register(stage, key)` on a class, `build(stage, key, **kwargs)` to create it. A class is only registered once its module is imported, so `pipeline.py::_STAGE_MODULES` maps each `(stage, key)` to its module (D48). `PipelineConfig` holds the keys. Constructor arguments such as the lexicon go through `stage_kwargs`, and API keys come from the environment. To add an implementation, see the Codebase Conventions.

---

## Backend

`backend/api/`, FastAPI, one process, no database (D53). Endpoints, error codes and settings are listed in `docs/web_app.md`; the DTOs are in `schemas.py`, separate from the core models (D14).

| Endpoint | Pipeline calls |
|---|---|
| `POST /api/sentences` | `analyze_sentence`, `synthesize_reference` (normal), then the slow pass in the background |
| `GET /api/sentences/{id}/audio` | `slice_reference` |
| `POST /api/attempts` | `score_attempt` |
| `POST /api/reports` | — |
| `GET /api/guide/audio` | `synthesize_text` |
| `GET /api/health` | — |

- **Startup** (`AppState.warm_up`): loads the recognizer, then the voice, then analyses one sentence, and only then reports `ready` (D52, D69, D74).
- **Prepared sentences** stay in memory (`store.py`, the 32 most recently used). After a restart, the page has to prepare the sentence again.
- **One at a time:** scoring behind `decode_lock` (D52), synthesis behind the voice's own lock (D69), background slow passes on one worker (D72).
- **Recordings** are converted to WAV with ffmpeg (D56), scored in memory, and not stored or logged, unless the learner sends one in a report.
- **Reports** (`reports.py`, D80) are folders on disk: what the learner saw, and the recording for a result. Off unless a folder is set; deleted after 180 days. `experiments/runners/review_reports.py` runs them through the current code.
- **Rate limits** per client, in memory (`rate_limit.py`, D71).

---

## Deployment

| | Local (`docker-compose.yml`) | Public (`space/Dockerfile`, D75) |
|---|---|---|
| Where | Two containers | One container, a Hugging Face Space on 2 CPU cores |
| Frontend served by | nginx, which also forwards `/api` | the backend (`PAULOU_STATIC_DIR`) |
| Models and lexicon | downloaded on first start (D73) | downloaded when the image is built (`prefetch.py`) |
| Learners' reports | off | a private Storage Bucket mounted as a folder (D80) |
| Rate limit per | all users together | visitor (`PAULOU_TRUST_FORWARDED_FOR=1`) |

Both install with `backend/constraints.txt`. Measured speed is in D74.

---

## Folder layout

```
repo root
├── README.md, CONTRIBUTING.md, SETUP.md, LICENSE
├── requirements-dev.txt            # points to paulou/backend/requirements-dev.txt
├── .env.example                    # keys for the optional Gemini and Azure stages
├── docs/                           # this file, codebase-conventions, roadmap, web_app, pipeline_cli, assets/
└── paulou/                         # the Python package; run everything from here
    ├── pipeline.py                 # PaulouPipeline
    ├── core/                       # models, interfaces, registry, config
    ├── stages/
    │   ├── parsing/                # text_normalization, rule_chunker, rule_based_parser, gemini_parser, caching
    │   ├── chunk_analyzer/         # chunk_analyzer, and g2p/ pos/ liaison/ elision/ assembly/
    │   ├── tts/                    # kokoro_tts, kokoro_timing, edge_tts_provider, azure_tts, caching,
    │   │                           #   timing_alignment, audio_slicing
    │   └── speech_assessment/      # speech_assessment, align, scoring, calibration, merge, feedback,
    │                               #   phone_similarity, and free_decode/ (the recognizers)
    ├── backend/
    │   ├── constraints.txt, requirements*.txt
    │   └── api/                    # main, settings, dependencies, schemas, mappers, store, rate_limit,
    │                               #   audio_convert, phone_stats, pipeline_factory, lexique_download,
    │                               #   prefetch, reports, and routers/ (health, sentences, attempts, guide, reports)
    ├── frontend/                   # src/, e2e/ (browser smoke test), Dockerfile, nginx.conf
    ├── space/                      # Dockerfile, README, DEPLOY.md, sync_to_space.py
    ├── docker-compose.yml, docker-compose.bench.yml, Dockerfile.backend
    ├── data/                       # [git-ignored] Lexique400.tsv, cache/
    ├── tests/                      # unit/ api/ model/ contract/ fixtures/
    └── experiments/                # diagnostic_set/ runners/ results/
```