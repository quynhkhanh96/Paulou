# Paulou — Roadmap / Backlog

Forward-looking list of what's not done yet — deferred decisions, open design questions, and build order. Complements the Decision Log (which explains decisions already made) and Architecture Spec (which describes the target design). Update by moving items between sections as they progress, not by deleting — a completed item can move to the "Done" section or just get linked to its Decision Log entry.

---

## Where things stand (2026-12-26)

**The MVP is public: <https://khanhdtq-paulou.hf.space/>** (Hugging Face Space, D75). Both release targets of D70 are met: (1) a public link that needs no install, and (2) `git clone` + `docker compose up` for collaborators, with no API key and nothing to download by hand.

What the MVP is: one free-decode + 3-way alignment pipeline for Speech Assessment (D36), covering substitution, insertion and deletion in one pass; rule-based chunking (D67); a local TTS (D69); no numeric scores (D57), only what matched, was close, replaced, missing or extra (D63).

What it is not yet: its answer quality (chunking, liaison, schwa, close/far sounds) was checked by hand on a few examples only (D70), never measured on a labelled set or on real learners.

---

## Next — around the launch

1. **Report buttons** (D80, D81): live on the Space and checked by Khanh (2026-12-26). Still to do: read the reports with `review_reports` and the real models.
2. **Demo video**, recorded after that so that it shows the current interface, and added to the README after "How it works for a learner".
3. **Remaining docs** (list under "Documentation" below). README, `LICENSE`, `CONTRIBUTING.md`, `SETUP.md`, `requirements-dev.txt`, `docs/web_app.md`, `docs/pipeline_cli.md`, the Codebase Conventions and the Architecture Spec are up to date (2026-12-25).
4. **Browser check.** Chrome works on a laptop and a phone (2026-12-24). Safari and Firefox are still untested (D56); once they are, update the browser line in the README and in `space/README.md`.
5. **"Hear yourself" timing by ear** with the real model: does the cut match the word (D65)? Same check for the reference clips of about 5 sentences (D69): `python -m experiments.runners.pipeline_cli reference "..." --out-dir out/ref`; if they are consistently early or late, try `--timing-offset-ms`.
6. **Numbers from the live Space** (optional): peak memory while scoring, and one `benchmark_http.py` run. All latency figures so far come from a laptop pinned to 2 cores (D74). Steps in `space/DEPLOY.md`.
7. **Watch the first real traffic**: are the rate limits (D71) too tight, and do scoring requests pile up (D74)? Both thresholds are guesses.

---

## After the launch — candidates, not planned yet

To be decided once the launch is done; the order below is not a priority order.

- **Golden regression set** (D70). Sentences with expected chunks, units, liaisons and canonical phonemes, plus `(canonical, decoded) -> ops` cases for alignment, run as one pytest test. Without it, a rule change that fixes one case can break another unnoticed.
- **Liaisons the rule engine gets wrong.** Each fix needs its own decision entry.
   - "aux" / "des" + noun is classified as optional instead of obligatory: spaCy tags "aux" as ADP (and "des" in some contexts), so the DET + NOUN rule does not fire ("aux agriculteurs", "parle aux enfants", "acheté des oranges"). The /z/ is then not part of the unit, and a learner who links correctly can be shown an extra sound.
   - "ont‿acheté" and "vingt‿et" (in "vingt et un") stay optional and are not merged; the second is always pronounced.
   - Optional liaisons in general: the design was to accept them with or without the consonant, but the code only expects the version without it, so making the liaison shows an extra sound.
   - Chains: in "les anciens amis" both liaisons are obligatory, but a unit holds two words, so only the first is kept (D23) and the /z/ before "amis" shows as an extra sound.
- **The voice and the lesson disagree on some links.** Kokoro reads eSpeak's phonemes, not ours. On "les animaux" eSpeak asks for the /z/ but it is not heard (Khanh, 2026-12-26). On "arrivent à" and "voudrais un" eSpeak makes an optional liaison that the lesson does not expect, so copying the voice can show an extra sound. To look at: give Kokoro the lesson's own phonemes, and check whether the /z/ is lost in the synthesis or in the cut (D82).
- **Give Kokoro the lesson's own phonemes** (Khanh, 2026-12-28), instead of letting eSpeak transcribe the sentence a second time. The voice would then be asked to say exactly what the lesson teaches, and the word-count mismatches between the two (D84, D85) would disappear. The audio quality has to be checked by ear first.
- **A fourth kind of unit: fixed phrases ("locutions")** such as "parce que", "tout le monde", "tant pis" (Khanh, 2026-12-28), next to single words, liaisons and elisions. Practised, played and scored as one, with their usual short form: eSpeak says "tout le monde" as /tulmɔ̃d/, while the lesson builds it word by word.
- **Optional schwa.** Lexique gives "acheté" as [aʃəte]; natural speech usually drops the schwa, which is shown as a missing `ə`. Needs a decision, e.g. treat schwa as an optional phoneme in `align_phonemes` (D38's equal-weight Levenshtein has no notion of optional phones).
- **Chunking** (known weak cases in D67): split multiword prepositions ("rencontrés lors | de la mobilisation"), noun phrases cut after an adjective, one-word groups ("| associée |"), and cuts moved by spaCy mistags. Two directions:
   - use the dependency parse `fr_core_news_sm` already computes, and cut only between subtrees;
   - replace the greedy pass with dynamic programming over the whole segment (score every possible cut, keep the best segmentation).
- **Canonicalizer bias near nasal vowels** (D47 caveat): insertions next to nasal vowels should not be fully trusted until a mitigation is designed.

The interface already warns the learner about optional schwa, nasal vowels and sounds linking to the next chunk. That softens the symptom; the items stay open.

---

## Open design questions

- **Speed of the TTS** (D69, D72). One synthesis at a time: "Listen slowly" right after preparation waits up to about 8 s on long sentences, and a sentence prepared during another one's slow pass takes about twice as long. Accepted for MVP, with a note in the interface (D76). An ONNX or quantized Kokoro would shorten every wait; its audio quality would need checking.
- **Accuracy of the TTS word windows** (D69). Not established. Verify against a forced aligner (e.g. Montreal Forced Aligner) or hand-labelled boundaries.
- **Accent, microphone or model?** An early self-recording scored `e -> ɛ` on "acheté" and a deleted `p` in "pommes", with no audio kept to tell which it was. Collect recordings with `score --record --save-recording` before drawing conclusions. The public app stores a recording only when the learner sends it in a report (D80); these are cases someone disagreed with, not a sample of all attempts.
- **Audio-timeline view** (D37 view 2), using `start_ms`/`end_ms`. Not built; only the canonical view exists (D63).
- **Browser recording to WAV: client-side vs server-side.** Converted on the server for now (`audio_convert.py`, D56).
- **UX flow beyond the practice screens.** Onboarding and a post-practice review/summary are not designed.
- **`PronunciationUnit.syllables` and `.note` have no owning stage** (also `Chunk.ipa_full`/`stress_syllable`, dropped from the model in D48 for the same reason).
- **Packaging.** No `pyproject.toml`, so the `paulou[free-decode]`, `paulou[experiments]` and `paulou[record]` extras mentioned in D43/D45 do not exist yet. No lock file either: `backend/constraints.txt` pins torch, transformers and spaCy only, after an unpinned torch broke the first Space build (D75). The model files are pinned to a Hugging Face commit (D79).
- **Registry-import convention for Codebase Conventions.** `pipeline.py::_STAGE_MODULES` (D48) is how implementations get imported now; `free_decode/__init__.py` still imports its two modules for the experiments runners. Decide whether to keep both or document one.

---

## Later (deferred on purpose, not forgotten)

**Assessment**
- **Native-corpus calibration (`phone_stats`)** (D11, D24, D70). Run the free-phone recognizer over a native French corpus (e.g. Common Voice fr) to get per-phone mean/std of the match-op confidence; settles `min_sample_size` and `fallback_phone_class`. Until then the backend fills placeholder statistics internally (D50) and the API returns `score: null`. Remove the placeholders and the always-null `score` fields together with this work. Showing scores afterwards would also need a decision reversing D57.
- **Confusion table** (D64). Extend from real attempts or a learner corpus (e.g. IFCASL): ʁ->ɣ, i/e, u/o, b/v… Decide whether "near" means almost-right or common confusion, and add a third feedback level for common-but-distant confusions (ʁ->l, ʁ->ɡ), which today show as replaced without an explanation.
- **Larger, multi-speaker diagnostic set** (D43's tradeoff; required for publication-grade evidence, Publication Plan).
- **Group B recognizer candidates** — not tried; the D47 selection compared only two Group A models.
- **Supervised calibration** (replacing the unsupervised percentile/z-score approach, D11) — until real usage justifies the cost of expert-labelled French pronunciation data.
- **Alignment-free unified scoring (GOP-CTC-AF)** — future upgrade path (D9).

- **Annotation screen for reports** (D80). Reports say that something is wrong, not which sound. A screen to label each sound (false rejection, false acceptance, wrong diagnosis; see the Glossary) would turn them into test data. Using recordings for anything else than finding mistakes, such as a published dataset, needs a separate consent.

**Input and practice**
- **Text normalization coverage** (D68, D85): units, Roman numerals, e-mail addresses, currencies other than the euro, rare abbreviations, and "un/une" beyond the short noun list.
- **Free-input edge cases** — proper nouns, technical or borrowed words not covered by Lexique400 or the liaison rules. Accepted limitation (D1, D4).
- **Paragraph-level practice** (several consecutive sentences, cross-sentence prosody and liaison).
- **Progress tracking / attempt history** — never designed. Needs its own data model beyond `Attempt`.
- **Dark mode** (D63, D76).

**Serving**
- **Scoring queue cap or timeout** (D74): only if real traffic shows waits that are too long.
- **Bigger or always-on hardware** (D75): the free CPU sleeps after 48 h without visitors, and the next visitor waits for the models to load. CPU Upgrade is the next step if speed becomes a problem.

---

## Documentation / repo hygiene

- **Contract test for free-phone recognizers** — not written; the diagnostic set is the natural data for it (Testing Conventions).
- **Third-party licenses** — list the components and their licenses. To check: `misaki[en]`, which Kokoro uses, brings in `phonemizer-fork` (GPL-3.0-or-later).
- Link `docs/pipeline_cli.md` from `experiments/README.md`.
- Add `.pytest_cache/` to `.gitignore` if missing.

---

## Collaboration

Looking for a collaborator on the **TTS and Speech Assessment** components. The public link is the quickest way to see the app, `docker compose up` to run it locally, and `docs/pipeline_cli.md` to follow the whole pipeline step by step. Useful before they join: separate dependency extras (see Packaging), and self-contained decision entries for those two stages (see Codebase Conventions).

---

## Done

**Pipeline**
- **Pure functions** — liaison rule engine, elision, unit assembly, alignment (D38), scoring (D39), merge (D40), feedback (D41), calibration math (D11/D24).
- **G2P + POS tagging** (D26, D30), **Gemini sentence parser** (D27; an optional alternative since D67), **TTS providers + cache + slicing** (D5-D7, D31).
- **Diagnostic audio set and canonicalizer-bias check** (D10 -> D43-D47): resolved with a documented caveat; `wav2vec2_cnam` is the default free decoder. **`FreePhoneRecognizer` implementations** (D45): Cnam-LMSSC and bofenghuang.
- **`PipelineConfig`, `PaulouPipeline`, span location** (D48); **edge-tts hang fix** (D49); **manual end-to-end CLI** (D50, `docs/pipeline_cli.md`); **parser cache by sentence text** (D55, used by the Gemini parser only).
- **Close vs far substitutions** (D64): `phone_similarity.py`, a short confusion table with reason codes.
- **Rule-based chunker** (D67) replaces Gemini as the default: no API key, the same sentence always gives the same chunks, and a chunk boundary never falls inside an obligatory liaison or an elision. Resolves "Parser non-determinism" and, for the liaisons covered by the hard rule, "Liaison across chunk boundaries" (D51).
- **Text normalization** (D68, D85): apostrophes, numbers, times, dates, euros, common abbreviations and symbols. The learner sees and practises the normalized text.
- **Hyphenated words** (D77): "Excusez-moi" or "puis-je" is one word; its pieces used to have no phonemes. **Liaison consonants already pronounced** (D78): "sept heures", "six heures", "cet ami" no longer expect the consonant twice. Both checked on the live Space (2026-12-25).
- **Local TTS** (D69): Kokoro-82M is the default voice, with word timings from its predicted durations. The slow version is made in the background after preparation (D72).

**Web app**
- **Backend API and frontend** (D52-D58): FastAPI backend, Vite + React + TS frontend, `docs/web_app.md`.
- **Whole-sentence practice tab, real tabs, pronunciation guide with example audio** (D59-D62).
- **Learner result view** (D63): counts, "Needs fixing" / "You did well", one chip per unit opening its sound-by-sound view, "Hear the model" / "Hear yourself" (D65); wording generated in the frontend (D66).
- **Theme based on the hero image** (D76): cream page, serif for the French, mascot, red tie on liaisons.

**Deployment**
- **Latency**: synchronous scoring (D15 -> D52, `experiments/results/latency/`). Re-measured on 2 cores through the HTTP API (D74, `experiments/results/latency_http/`): preparation 2-5.3 s, scoring 0.44 s per chunk and 0.78 s per sentence (median), at most 5.5 s with 4 learners scoring at once. Resolves "Sentence preparation latency" and "Concurrent load" for MVP.
- **Rate limits per client** (D71), checked behind the Space proxy with a laptop and a phone (2026-12-23).
- **Lexique400 downloaded automatically in Docker** (D73).
- **Hosting** (D75): one-container Hugging Face Space with the models baked into the image. Public since 2026-12-24.
- **Model files pinned** to a Hugging Face commit (D79); the Space was rebuilt with them on 2026-12-25.