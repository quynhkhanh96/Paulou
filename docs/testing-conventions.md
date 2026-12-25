# Paulou — Testing Conventions

How the tests are organized, and which kind of test to write for which code. `tests/Test.md` lists the tests themselves. The Decision Log (D16) explains why `tests/` and `experiments/` are separate.

Last checked against the code: 2026-12-25.

---

## Core principle: match the test to the nature of the code

- **Deterministic code** gives the same output for the same input. Test it with exact assertions.
- **Models and online services** can change their output, or depend on a trained model. An exact assertion on them fails for the wrong reasons. Test what must always hold, or replace them with a fake to test the code around them.

---

## Where a test goes

| Folder | For | Needs | When to run |
|---|---|---|---|
| `tests/unit/` | Pure functions; code around a model or service, with a fake in its place | nothing, except ffmpeg, espeak-ng or Lexique400 for a few tests | before every commit |
| `tests/api/` | The backend, with a stub pipeline | ffmpeg | before every commit |
| `tests/model/` | French text analysis with the real spaCy model | `fr_core_news_sm` | when the text analysis changes |
| `tests/contract/` | The optional online services: Gemini, Azure, edge-tts | keys or network | when that code changes |
| `frontend/src/*.test.ts(x)` | The interface (Vitest) | Node | when the frontend changes |

```bash
pytest tests/unit tests/api
pytest tests/model
cd frontend && npm test
```

A test whose tool, model or key is missing is skipped, not failed. The contract tests have their own commands in `tests/Test.md`.

### 1. Unit tests

Liaison rules, elision, unit assembly, hyphenated words, text normalization, chunking rules, alignment, scoring, merge, calibration, feedback, close/far sounds, word timings.

```python
def test_obligatoire_determiner_noun():
    result = apply_liaison_rules([("les", "DET"), ("amis", "NOUN")])
    assert result[0].applies is True
    assert result[0].consonant == "z"
```

The chunking rules and the liaison rules take words with their POS tags, so their tests write the tags by hand and do not need spaCy.

**With a fake.** `test_kokoro_tts.py`, `test_edge_tts_provider.py` and `test_pipeline.py` replace the model or the network, and check the code around it: arguments, errors, locks, caches. They say nothing about the quality of the real output.

### 2. API tests

The stub pipeline in `tests/api/conftest.py` replaces `PaulouPipeline`. "Is the pipeline correct" belongs to the other folders; these tests check that the API wires things together. The stub still uses real audio and the real alignment, so the responses look like real ones.

### 3. Model tests

They run the real spaCy model on whole phrases, because many bugs come from how spaCy splits or tags a sentence. Use this folder when a fix depends on that behaviour (e.g. "Excusez-moi" split in two, D77), in addition to a unit test of the rule. Known tagging errors are also written down as tests, so that a new model version that changes them is noticed.

Mark the module with `pytest.mark.model`, and skip it when the model is missing (see the top of `test_chunk_analyzer.py`).

### 4. Contract tests

They check what must hold for every implementation of a swappable stage, whatever its exact output:
- **Parser:** the chunks put back together give the sentence, and none is empty.
- **TTS:** the audio is not empty, there is about one timing per word, the timings are in order, and slower speech is not shorter.

### 5. Review by hand

Some questions have no assertion: is this chunking natural, does this clip sound right, is this feedback fair? Use `experiments/runners/pipeline_cli.py` to print the units and write the clips, or the app itself. Note what was checked, and on how many examples, in the Decision Log entry.

`frontend/e2e/smoke.mjs` is in between: a real browser with a fake microphone, on the stub backend. Run it by hand after a change to recording or playback.

---

## What is not tested

- **The recognizers.** No contract or model test runs them (Roadmap). They were compared on the diagnostic set by experiment runners (D47).
- **The real Kokoro voice.** Only the code around it is tested. The accuracy of its word timings is not measured (D69).
- **Answer quality.** There is no labelled set of sentences, so a rule change can break a case nobody listed (D70). A golden regression set is in the Roadmap.
- **The Docker images.** Only their Python parts are tested (D75). After a deployment, follow the checks in `space/DEPLOY.md`.
- **Safari and Firefox.**

---

## The diagnostic audio set

`tests/fixtures/diagnostic_audio/` holds short synthetic recordings, in four folders: `native`, `substitution`, `deletion`, `insertion`. `metadata.json` describes them (D43, D44).

The experiment runners `canonicalizer_bias_check.py` and `compare_free_decoder.py` use it. No pytest test does yet; it is the natural data for a recognizer contract test.

The files are committed, not regenerated, so that two comparisons months apart use the same data. If you change the set, say so in the results that use it. How to build a new version is in `experiments/Experiments.md`.

---

## Rules

- A fix comes with a test that fails without it. For a wrong pronunciation, add the learner's own phrase to the test.
- Do not write exact assertions on the output of a model or an online service.
- Do not load a model or use the network in `tests/unit` or `tests/api`.
- Name a test file after the module it tests (see the Codebase Conventions), and add it to `tests/Test.md`.
- Comparisons between implementations and notebooks go in `experiments/`, not in `tests/` (D16).