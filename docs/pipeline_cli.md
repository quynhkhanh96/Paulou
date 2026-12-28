# Running the pipeline from the command line

`experiments/runners/pipeline_cli.py` runs `PaulouPipeline` end to end with **real components**: the rule-based parser, the Lexique lexicon with eSpeak NG as fallback, the Kokoro voice, the wav2vec2 recognizer and, if you want, your microphone. No API key is needed. "D" numbers refer to the project's Decision Log.

It is a manual check, not part of the automated tests (D16, D50). Use it to answer "does it work on a real sentence?", and the tests in `tests/unit/` to answer "did I break something?".

## 1. Installation

Follow [SETUP.md](../SETUP.md). Nothing else is needed, except `sounddevice` to record from the microphone:

```bash
pip install sounddevice          # on Linux, also: sudo apt install libportaudio2
```

Unlike the web app, the CLI does not download the lexicon: put [Lexique400.tsv](https://lexique.org/databases/Lexique400/Lexique400.tsv) in `paulou/data/`, or pass `--lexique-path`. The voice and the recognizer download from Hugging Face on first use, then work offline.

Run everything from the package directory, `paulou/` (the one containing `core/`, `stages/`, `experiments/` and `data/`).

## 2. A first run

```bash
# 1. text analysis only: no voice, no recognizer
python -m experiments.runners.pipeline_cli analyze "Les enfants ont acheté des pommes."

# 2. reference audio, cut into clips: listen to chunk_*.mp3 and to the unit clips
python -m experiments.runners.pipeline_cli reference "Les enfants ont acheté des pommes." --out-dir out/ref --slow

# 3. the full loop without a microphone
python -m experiments.runners.pipeline_cli selftest "Les enfants ont acheté des pommes."

# 4. your own voice, whole sentence
python -m experiments.runners.pipeline_cli score "Les enfants ont acheté des pommes." --record --chunk all --save-recording out/me.wav
```

Do not commit recordings of anyone's voice.

## 3. Commands

`python -m experiments.runners.pipeline_cli <command> "<sentence>" [options]`

| Command | What it does | Uses |
|---|---|---|
| `analyze` | Normalizes the text (numbers, abbreviations), splits it and prints the chunks and units: words, type, phonemes | spaCy, lexicon |
| `reference --out-dir DIR [--slow]` | One voice pass. Writes `reference.mp3`, `spans.json` and one clip per chunk and per unit. `--slow` adds a pass at rate 0.7 under `DIR/slow/` | + voice, ffmpeg |
| `selftest [--json-out FILE]` | No microphone: makes the reference audio, cuts each chunk, then recognizes and scores it against its own phonemes | + recognizer |
| `score --record [--chunk N\|all] [--save-recording FILE]` | Shows the text, records until you press Enter, then scores it. `--chunk` defaults to `0`, the first chunk | + microphone |
| `score --audio FILE [--chunk N\|all]` | Scores an existing recording (wav, flac, ogg, mp3) | |
| `timings [--rate R] [--decode]` | Diagnostic: the voice's raw word timings. With `--decode`, also the word window each recognized phone falls in | voice; recognizer with `--decode` |

`timings` sends the text to the voice exactly as typed, without normalizing it: write numbers as words there.

Options shared by all commands:

| Option | Meaning |
|---|---|
| `--parser`, `--g2p`, `--tts`, `--free-decoder` | Use another implementation than the default (`rule_based`, `lexique_espeak`, `kokoro`, `wav2vec2_cnam`). Alternatives: `gemini`; `edge_tts`, `azure_neural`; `wav2vec2_bofenghuang` |
| `--lexique-path FILE` | Location of the lexicon (default `data/Lexique400.tsv`) |
| `--tts-cache-dir DIR` | Keep the voice output on disk, by text, voice and rate (D7) |
| `--timing-offset-ms N` | Kokoro and edge-tts: shift the word timings later by N ms, or earlier if negative (section 5) |
| `--phone-stats FILE` | Calibration table, `{"a": {"mean": .., "std": .., "sample_size": ..}}`. Without it, placeholder values are used |
| `--hang-dump SECONDS` | If still running after N seconds, print where each thread is |

The alternatives that need a key or an online service are described in [SETUP.md](../SETUP.md#optional-other-parsers-and-voices).

## 4. How to read the output

`analyze` prints the chunks, then their units:

```
Sentence: Les enfants ont acheté des pommes.
  chunk 0: Les enfants
    c0_unit_0    liaison_group  Les + enfants          /l e z ɑ̃ f ɑ̃/
  chunk 1: ont acheté des pommes.
    c1_unit_0    single         ont                    /ɔ̃/
    c1_unit_1    single         acheté                 /a ʃ ə t e/
    c1_unit_2    single         des                    /d e/
    c1_unit_3    single         pommes                 /p ɔ m/
```

A unit is one word, two words joined by a liaison (`liaison_group`), or a shortened word and the next one, as in *l'ami* (`elision_group`). `c1_unit_1` is unit 1 of chunk 1; both count from 0.

`selftest` and `score` print one block per unit:

```
c1_unit_1     79  acheté
    match        a    -> a    score=99
    deletion     ə    -> -    score=0
    substitution e    -> ɛ    score=11
    feedback: Overall: good effort, ...
```

- First line: the unit, its score (the mean of the lines below, D40), its words.
- Then one line per sound (D38): `match`; `substitution` (expected -> heard); `insertion` (`-` -> extra sound); `deletion` (expected -> `-`).
- **The numbers mean nothing yet.** There is no calibration on native speech (D11, D24), so every sound uses a placeholder and a warning is printed. Read which lines appear, not the scores. The web app does not show these numbers.

### "Errors" that are not the speaker's

Check these before concluding that a pronunciation was wrong. All are tracked in the [roadmap](roadmap.md).

- **A liaison the rules do not expect.** In "ont acheté", many speakers link with a /t/, and "aux enfants" always has a /z/. The rules treat both as optional and leave the sound out, so it appears as an `insertion`.
- **An optional *e*.** The lexicon gives "acheté" as [aʃəte]. Real speech usually drops the ə, which appears as a `deletion`.
- **Nasal vowels** (D47). The recognizer can hear a nasal consonant that is not there, just after a nasal vowel.
- **The recording.** A clipped start or end, or a noisy microphone, gives deletions or substitutions at the edges of the sentence.

## 5. Clips cut too early or too late

Clips are cut from the whole-sentence audio at the word timings given by the voice.

- **Kokoro** (default): the timings come from the durations the model predicts, with no shift (D69). Their accuracy has not been measured, only checked by ear. If clips are consistently cut too early or too late, compare a few values, such as `--timing-offset-ms -40` and `25`, on several sentences.
- **edge-tts**: its timings are visibly off. A shift of 50 ms fixed the one sentence tested by ear (D49). The CLI applies no shift unless you ask, while the web app uses 50 ms for this voice.

`timings --decode` shows which word window each recognized phone falls in; `GAP` means outside every window. Use it to look at one odd case, not as a measure of accuracy: the recognizer places phones only roughly and misses some short ones (D69).

## 6. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `Lexique400 not found at ...` | Download it to `data/Lexique400.tsv`, or pass `--lexique-path` |
| `No module named 'kokoro'` | Install `backend/requirements-kokoro.txt` (Python 3.11 or 3.12), or use `--tts edge_tts` |
| `No implementation registered for stage=..., key=...` | Typo in an option, or an implementation missing from `_STAGE_MODULES` in `pipeline.py` |
| `reference` writes 0 chunk and unit clips | The voice read something differently from the written words, usually a symbol the normalization does not cover (D85). Write it as words |
| `Recording needs sounddevice` | See section 1 |
| `Loading weights` progress bar | Normal: the recognizer loads each time a command needs it |
| Slow first run | The models are downloading |
| Hangs with no output | `--hang-dump 30` shows where |
| `403` or `Invalid response status` with `--tts edge_tts` | `pip install -U edge-tts`; check the system clock; try another network |
| `GEMINI_API_KEY is not set` | Only with `--parser gemini`: add the key to `.env` at the repository root |

With `--parser gemini`, the same sentence can be split differently on two runs, so use `--chunk all` with `--audio`. The default parser always gives the same result.

## 7. Automated tests for this code

```bash
pytest tests/unit
```

No network, no model. The most relevant files are `test_pipeline.py` and `test_pipeline_cli.py` (stub stages), `test_registry.py`, `test_timing_alignment.py`, `test_kokoro_timing.py`, `test_kokoro_tts.py` and `test_edge_tts_provider.py`. `test_pipeline_cli.py` cuts real MP3s, so it needs ffmpeg.