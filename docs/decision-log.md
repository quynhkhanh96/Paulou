# Paulou — Decision Log

Chronological record of major design/architecture decisions, why they were made, and what alternatives were considered. Update this note whenever a new significant decision is made — append, don't rewrite history. If a decision is later reversed, add a new entry noting the reversal and link back to the original; don't delete the original entry.

---

## Product

### D1 — Free-input sentences as the core product bet
**Decision:** Users type in any French sentence they want to practice, rather than choosing from app-provided content.
**Rationale:** Existing pronunciation apps (Duolingo, Babbel, ELSA Speak) only offer pre-scripted sentences. Free-input covers use cases those apps can't (e.g. practicing a presentation script, a specific sentence someone got wrong) and is the main product differentiator.
**Tradeoff accepted:** Every downstream pipeline stage must handle unconstrained input in real time (no manual curation/QA possible per-sentence), which is a meaningfully harder engineering problem than curated content. Edge cases (proper nouns, technical/borrowed vocabulary, out-of-dictionary words) are explicitly deferred post-MVP — see Roadmap note.
**Status:** Locked in for product direction; edge-case handling deferred.

### D2 — Chunking by rhythmic group (groupe rythmique), not punctuation
**Decision:** Sentences are split into chunks based on French rhythmic/prosodic groups, not commas/periods.
**Rationale:** Liaison and enchaînement happen *within* a rhythmic group, not at arbitrary punctuation boundaries — splitting any other way would separate sounds that are pronounced as one unit.
**Alternatives considered:** Punctuation-based splitting (rejected — doesn't match how liaison actually behaves).
**Status:** Locked in.

### D27 — Sentence parser uses the Gemini API, not Claude API
**Decision:** The LLM-based sentence parser (Architecture Spec stage 1) calls the Gemini API (`GeminiSentenceParser`, `stages/parsing/gemini_parser.py`) instead of the Claude API as the Architecture Spec originally named.
**Rationale:** Cost — the Gemini API is significantly cheaper than the Claude API for this stage's usage pattern. Quality has not been compared between the two at this point.
**Status:** Locked in for now; revisit if quality issues surface once real usage/chunking output can be evaluated (see the unverified round-trip note in `gemini_parser.py`).

### D31 — edge-tts added as a second TTS implementation, alongside Azure
**Decision:** `stages/tts/edge_tts_provider.py` (`EdgeTTSProvider`, `register("tts", "edge_tts")`) implements TTSProvider using the unofficial `edge-tts` library, registered alongside the existing `AzureTTSProvider` (`register("tts", "azure_neural")`) — both kept, swappable via registry (same spirit as Kaldi vs gop-ft for the GOP scorer).
**Rationale:** Setup friction with Azure API key/credential provisioning. Quality/reliability not yet compared between the two.
**Known risk:** edge-tts reverse-engineers Microsoft Edge browser's "Read Aloud" WebSocket protocol — not a published/supported API. No SLA; could break or be blocked at any time without notice. Uses the same underlying neural voices as Azure (Edge's Read Aloud runs on Azure Cognitive Services), so voice names are interchangeable between the two implementations.
**Status:** Locked in as an available alternative; no default chosen yet (no `PipelineConfig` exists to set one — `pipeline.py` not built).

---

## Liaison modeling

### D3 — Liaison as a first-class `PronunciationUnit` type, not word-level metadata
**Decision:** Introduced `PronunciationUnit` with `type: "single" | "liaison_group"`. A liaison group spans 2+ words and is scored/practiced as one block, not as separate words with a note attached.
**Rationale:** Liaison is a resyllabification phenomenon (the consonant migrates to become part of the next word's onset). Treating it as two words with a footnote loses the exact thing being taught. Practicing "deux" and "amis" separately would strip the liaison entirely.
**Status:** Locked in; this is the model's core structural idea.

### D4 — Rule-based liaison detection for MVP, not a learned model
**Decision:** Liaison (obligatoire/interdite/facultative) is determined via a rule engine (POS-pattern rules + closed lists for exceptions like h-aspiré), not a trained classifier.
**Rationale:** Sufficient because MVP sentences are either app-authored or short, structurally ordinary user sentences.
**Known limitation (accepted, not a gap to be "discovered" later):** Purely rule-based liaison detection is known to break down on unconstrained free-form input with rare vocabulary or unusual syntax. Prior research (Microsoft) needed a fine-tuned BERT model to handle liaison edge cases at scale. This is an accepted tradeoff for MVP scope, not an oversight.
**Status:** Locked in for MVP; revisit if/when free-input edge cases become a real usage pattern.

### D21 — Interdite checks run before obligatoire checks in the liaison rule engine
**Decision:** `apply_liaison_rules` evaluates structural-impossibility and grammar/closed-list interdite rules *before* checking obligatoire POS patterns, not after.
**Rationale:** A pair like ("les", "héros") matches the DET+NOUN obligatoire pattern, but "héros" is h-aspiré (interdite, closed list) and must override it. If obligatoire were checked first, this case would be misclassified.
**Status:** Locked in.

### D22 — "Subject noun + verb" interdite rule simplified to POS-adjacency only
**Decision:** The interdite rule "no liaison after a singular noun acting as subject, before its verb" is implemented as "NOUN directly followed by VERB/AUX", without checking number (singular vs. plural).
**Rationale:** POS tags alone (spaCy `fr_core_news`) don't carry number agreement in the tuple shape `apply_liaison_rules` currently accepts (`word, POS`). Getting this fully correct would require morphological features, not just POS.
**Tradeoff accepted:** Plural subject nouns before a vowel-initial verb (where liaison IS actually optional/facultative, not strictly forbidden) will be incorrectly marked interdite. Rare in practice for MVP scope; revisit if this rule engine's input signature gains morphological features.
**Status:** Locked in for MVP.

### D23 — Unit assembly resolves consecutive liaison decisions greedily, left-to-right
**Decision:** When two adjacent LiaisonDecisions both apply (e.g. "les anciens amis" — les|anciens and anciens|amis both obligatoire), `assemble_units` merges the first pair and consumes both its words; the second decision is then skipped because its left-hand word has already been consumed.
**Rationale:** `PronunciationUnit.liaison_consonant` is a single value, not a list, implying each liaison_group spans exactly one liaison boundary (2 words) as specced. A 3+ word chain has no defined schema to hold two consonants in one unit.
**Tradeoff accepted:** "anciens" is only drilled as part of "les anciens", never as part of "anciens amis" — the second liaison boundary is silently dropped rather than taught. Rare in practice for MVP-length sentences; revisit if chains turn out to matter (would require extending `PronunciationUnit.liaison_consonant` to a list).
**Status:** Locked in for MVP.

---

## TTS

### D5 — Sentence-level TTS synthesis, sliced by timestamp — not per-chunk or per-unit synthesis
**Decision:** Synthesize the full sentence once, retrieve word-boundary timestamps from the TTS engine, and slice the single audio file into chunk-level and unit-level clips.
**Rationale:**
- Synthesizing chunks independently causes the TTS engine to apply full-sentence intonation to what is actually a mid-sentence fragment (e.g. dropping pitch at the end of a non-final chunk, as if it were sentence-final).
- Independently synthesized chunks/words won't reliably produce liaison, since the engine has no lookahead to the next fragment.
**Alternatives considered:** Per-chunk synthesis (rejected — breaks prosody and liaison); per-unit synthesis (same problem, worse).
**Implementation note:** Add short silence padding + fade-in/out at slice boundaries, since natural continuous speech has no pause where a slice cut is made.
**Status:** Locked in.

### D6 — Slow-playback audio generated via TTS `prosody rate`, not time-stretching
**Decision:** Generate a separate slow-rate TTS pass (via SSML `<prosody rate="0.7">`) rather than time-stretching the normal-speed audio.
**Rationale:** Time-stretching degrades audio quality/naturalness; a dedicated slow synthesis pass sounds better.
**Cost implication:** Doubles the characters synthesized per sentence — mitigated by caching (see D7).
**Status:** Locked in.

### D7 — Cache TTS output by `hash(text + voice + rate)`
**Rationale:** Same sentence/chunk may be practiced repeatedly by the same or different users; avoids redundant API calls and cost.
**Status:** Locked in.

---

## Speech assessment

### D8 — Rejected Azure Pronunciation Assessment as the scoring engine
**Decision:** Build a custom phoneme-level scoring pipeline instead of using Azure's API.
**Rationale (from direct investigation, not assumption):**
- Azure's `ReferenceText` parameter only accepts plain text, not a custom phoneme sequence — no way to control what phoneme string is scored against, which is essential for liaison.
- SSML `<phoneme>` tags are a Text-to-Speech feature, not usable with Pronunciation Assessment — easy to confuse, confirmed not applicable.
- For `fr-FR` specifically: no `ProsodyScore`, no phoneme names returned, no `Syllables`, no `NBestPhonemes` — these exist only for `en-US` (partially `zh-CN`). Only per-phoneme `AccuracyScore` is usable.
- Microsoft's own support forum acknowledges French nasal vowels and liaison are challenging for their model — no guarantee of correct liaison handling even if usable.
**Status:** Locked in — custom pipeline is being built instead.

### D9 — Two parallel branches for speech assessment: GOP (substitution) + free phone recognition (insertion/deletion)
**Decision:** Run two separate scoring paths on the same audio:
- **Branch 1 (GOP, forced-align):** Detects substitution errors (e.g. said /s/ instead of /z/). Uses Kaldi GOP-DNN or `gop-ft` (PyTorch reimplementation) with a French acoustic model (`fr_kaldi-rhasspy` as candidate base).
- **Branch 2 (free phone recognition):** Detects insertion/deletion errors (e.g. dropped or added a liaison sound). Uses unconstrained CTC decoding (`Cnam-LMSSC/wav2vec2-french-phonemizer` as candidate model), aligned to canonical phonemes via Levenshtein to classify DEL/INS.
**Rationale:** Forced-align GOP is structurally bound to the expected number/order of reference phones — it's good at "wrong phone in the right place" but nearly blind to "phone missing/added entirely," which is precisely the failure mode liaison errors take (a liaison consonant dropped or wrongly added).
**Alternative considered and explicitly deferred:** Alignment-free unified scoring (GOP-CTC-AF, Cao et al. Interspeech 2024; improved by Parikh et al. 2025) would catch substitution+deletion+insertion in one formula. Not chosen for MVP because: (1) the original authors report the full SDI variant underperforms narrower variants, (2) compute scales quadratically with phone count — conflicts with CPU/mobile-friendly requirement, (3) no packaged implementation exists yet, meaning the formula would need to be implemented from the paper — high engineering risk for MVP. Flagged as a future upgrade path, not rejected outright.
**Status:** Architecture locked in for MVP; **Branch 2's core assumption is unverified — see D10.**

### D10 — [OPEN / UNVERIFIED] Canonicalizer bias risk in the free-decode branch
**Issue:** Branch 2's entire value rests on an unverified assumption: that the free-decode model honestly reports what the user actually pronounced, rather than "correcting" it toward the canonical form it learned during training. This is a documented failure mode in mispronunciation detection (MDD) literature — standard ASR training optimizes for *invariance* to pronunciation variation (recognize the word regardless of accent), which is the opposite of what pronunciation assessment needs (sensitivity to every deviation).
**Supporting evidence found:** A Mandarin MDD study showed models trained only on native speech (same setup as `Cnam-LMSSC`, trained on Common Voice) had increased False Acceptance Rate on learner speech — i.e., missed real errors, consistent with "canonicalizer" behavior.
**Concrete failure case of concern:** Audio that actually contains /leami/ (liaison dropped) could be "hallucinated" by the model into /lezami/ — a false negative on exactly the error type Paulou is designed to catch.
**Why published PER numbers don't answer this:** The model's published Phone Error Rate (4.75% on Common Voice French, 5.97% on French MLS v2) measures recognition accuracy on normal speech, not error-detection sensitivity on learner speech — a different question entirely.
**Mitigation direction (not yet implemented):** Instead of taking CTC argmax (top-1 phoneme), retain the full posterior distribution at each position and let the alignment step use it — a GOP-like approach applied to free decoding, giving both the model's "lean" and its confidence.
**Status:** **This is the #1 priority validation task before further investment in Branch 2.** Requires running a small diagnostic set (native / substitution / deletion / insertion recordings) through the model to determine whether it behaves as an honest recognizer or a canonicalizer. See Experiment Log and `experiments/runners/canonicalizer_bias_check.py`.

### D11 — Unsupervised percentile/z-score calibration, not a supervised regressor
**Decision:** Convert raw GOP scores to a 0–100 scale using per-phone mean/std (or percentile breakpoints) computed offline from a native French corpus (e.g. Common Voice fr), then `score = 100 × CDF_normal(z)` at runtime.
**Rationale for rejecting supervised approach:** A supervised regressor (like the one used for `speechocean762`) needs phone-level expert-labeled mispronunciation data, which doesn't exist for French (speechocean762 is English-only). Building one would require significant expert annotation effort.
**Tradeoff accepted:** Unsupervised calibration only measures "how different from native speech," not "how severe does this sound to a human listener" — the latter is what supervised labels would capture. Accepted for MVP; supervised approach deferred until there's traction and real usage data to justify the annotation cost.
**Status:** Locked in for MVP.

### D24 — Calibration stats passed as a parameter; sample-size threshold is an unvalidated placeholder
**Decision:** `calibrate_score` takes `phone_stats: dict[str, PhoneStats]` and `fallback_phone_class` as parameters rather than embedding a mean/std table in code. `min_sample_size` defaults to 30.
**Rationale:** The native French corpus run that D11 calls for (offline GOP pass over Common Voice fr to get per-phone mean/std) hasn't happened yet — there is no real data to embed. Passing it as a parameter keeps the formula itself testable now without pretending placeholder numbers are real calibration data.
**Tradeoff accepted:** `min_sample_size=30` is a guess (common statistical rule-of-thumb), not derived from anything specific to phone-level GOP distributions. Must be revisited once the actual corpus run produces real per-phone sample sizes.
**Status:** Locked in for MVP structure; the threshold value itself is not locked in and should be revisited.

### D30 — G2P dictionary wired to Lexique400, not Lexique383
**Decision:** `LexiqueEspeakG2P.from_lexique400()` loads the real Lexique400 database (lexique.org), not Lexique383 as the Architecture Spec originally named. Uses columns `1_Mot` (word) and `3_Phono_IPA` (IPA transcription).
**Rationale:** Lexique400 is more up-to-date (a "major upgrade" per its 2026 publication). It also provides real IPA directly, unlike Lexique383's ASCII phonetic code, simplifying integration.
**Implementation note:** IPA phoneme segmentation (grouping base character + Unicode combining marks, e.g. nasal tilde, into one phoneme) was empirically verified against Lexique400's own ASCII phonetic column across all 189,863 rows — 0 mismatches.
**Known limitation:** ~719 words (0.4%) have more than one distinct pronunciation in the file (minor phonetic variants, not true heteronyms in sampled cases); loader keeps whichever appears last, no disambiguation attempted.
**Not committed to the repo:** the 33MB file is git-ignored, expected at `paulou/data/Lexique400.tsv`, downloaded separately.
**Status:** Locked in.

### D19 — MVP scope excludes Branch 2 (free phone recognition / insertion-deletion detection)
**Decision:** MVP ships with only Branch 1 (GOP forced-align scoring). `liaison_group` units remain fully present in the UI (IPA, pedagogical notes, TTS sample, recording) but do not get a trustworthy automated score for "was the liaison sound present/absent" — either no auto-score is shown for that specific error type, or raw GOP is shown with an explicit low-confidence caveat.
**Rationale:** Forced-align GOP is structurally near-blind to insertion/deletion (see D9) — shipping it as the sole scorer for `liaison_group` units would mean confidently displaying feedback ("missing liaison /z/") that isn't actually reliable, for precisely the error type Paulou's liaison modeling (D3) exists to catch. Rather than fake reliability, MVP scopes the automated scoring down to what Branch 1 can honestly support (`single` units, `phoneme_accuracy`), while keeping the liaison teaching/UI content intact.
**Status:** Locked in.

### D25 — Feedback templating signature and weakest-phone selection
**Decision:** `generate_feedback` takes `(unit_type, calibrated_score, phone_scores)` directly instead of a full `UnitResult` as the Architecture Spec's stage table literally states. When a `single` unit has multiple phones, the phone named in the `[X]` placeholder is the one with the lowest `calibrated_score`.
**Rationale:** `UnitResult.feedback_text` is exactly what this function produces — accepting `UnitResult` as input would be circular (the caller would need `feedback_text` before it exists). The weakest-phone rule is the most natural reading of "watch the [X] sound" but isn't specified anywhere in the notes.
**Status:** Locked in for MVP; weakest-phone selection may need revisiting if a unit has multiple similarly-low phones and naming just one turns out to be poor pedagogy.

### D33 — MEAN aggregation for stage 5e, phoneme-to-unit score merging
**Decision:** `merge_to_unit_result` aggregates a unit's phone-level calibrated scores into the unit's `calibrated_score` via MEAN (rounded to nearest int), not MIN.
**Rationale:** MIN was the original instinct to keep score and feedback consistent when feedback could only name one weakest phone (see original D25). D32's feedback redesign (grouping all phones by score bracket, not just the weakest) removed that constraint — mean score + per-bracket feedback breakdown together surface both strengths and weaknesses, without one harsh phone dragging the displayed score down disproportionately.
**Status:** Locked in for MVP.

### D34 — GOPScorer returns uncalibrated RawPhoneScore, not PhoneScore
**Decision:** `GOPScorer.score(audio, canonical_phonemes)` returns `list[RawPhoneScore]` (phone, raw_gop, start_ms, end_ms — no calibrated_score), not `list[PhoneScore]` as the Architecture Spec originally specced. A new orchestration function, `score_chunk` (`stages/speech_assessment/speech_assessment.py`), calls `calibrate_score` on each entry to build real `PhoneScore`s, analogous to `analyze_chunk` for stage 2.
**Rationale:** Same reasoning D25 already applied to feedback templating (D12): a model-backed, swappable stage (GOPScorer) shouldn't call a separate pure-function stage's logic (calibration) itself — that couples two things meant to be independently swappable/testable. `KaldiGOPScorer` and `GopFtScorer` (Stage B, not built yet) will both return the same uncalibrated shape regardless of which is active.
**Status:** Locked in for MVP.

### D32 — Feedback templating redesigned: per-bracket phone grouping, applies to all unit types
**Decision:** `generate_feedback(calibrated_score, phone_scores)` now groups all phones by score bracket (85-100 / 60-84 / 0-59) and produces one sentence per non-empty bracket plus one overall sentence, instead of picking a single template and naming only the weakest phone. The `unit_type` parameter is removed — the function no longer special-cases or rejects `liaison_group`.
**Rationale:** Surfaces both strong and weak phones in the same unit, rather than only the weakest point (the original design's problem, which forced the stage 5e phone-to-unit aggregation toward MIN to keep score and feedback consistent — see the design discussion preceding D32). This also exercises D19's second explicitly-allowed option for `liaison_group` ("raw GOP shown with an explicit low-confidence caveat") instead of its first ("no auto-score shown"), since GOP can score individual phones in a liaison sequence for substitution accuracy even though it can't reliably confirm insertion/deletion. The caveat itself is not expressed by this function — attaching it in the UI, keyed on `PronunciationUnit.type`, is the caller's responsibility.
**Consequence for D25:** the weakest-phone-selection choice in D25 no longer applies (there's no single named phone anymore — phones are grouped, not ranked to one). D25's other point (function signature avoiding circularity with `UnitResult`) still stands.
**Status:** Locked in.

---

### D20 — `GOPScorer` accepts audio + canonical phonemes at any granularity, not just per-unit
**Decision:** The `GOPScorer` interface takes `audio: bytes, canonical_phonemes: list[str]` for whatever span is passed in (a single unit, a full chunk, or a full sentence) and returns per-phoneme scores with boundaries for that whole span. Grouping the returned per-phoneme scores into individual `PronunciationUnit` results happens as a separate merge step at the application layer, not by calling the scorer once per unit.
**Rationale:** GOP/forced-alignment doesn't care about linguistic unit boundaries — it only needs an audio signal and a reference phoneme sequence, and works the same whether that sequence is 3 phonemes or 30. Running one forced-align pass per chunk/sentence (rather than one per unit) preserves surrounding acoustic context for alignment (coarticulation — neighboring phones influence each other, including at liaison boundaries), which is the same reasoning already applied to sentence-level TTS synthesis (D5). Calling the scorer once per small unit would needlessly re-run forced-alignment with less context each time, and is unnecessary — the phoneme-boundary output already lets scores be grouped by unit afterward.
**Consequence:** A new pure merge step is needed — mapping the flat per-phoneme output of a chunk/sentence-level GOP call back onto each `PronunciationUnit`'s phonemes, using the phoneme sequence order (and boundaries, once fixed) to know which scores belong to which unit. This sits alongside the existing 5e merge (which combines Branch 1 + Branch 2 per unit) — not a replacement for it, but a step that happens before it.
**No change to calibration (5d):** calibration remains per-phoneme (z-score/percentile lookup keyed by phone identity), independent of what granularity the GOP call was made at.
**Status:** Locked in.

### D35 — Optional silence (SIL) inserted between units in canonical_phonemes
**Decision:** `score_chunk` inserts a `SIL_PHONE = "SIL"` marker between every pair of adjacent `PronunciationUnit`s when building `canonical_phonemes` for the GOP call — NOT within a `liaison_group`/`elision_group`'s own merged phoneme sequence. SIL entries are stripped from the result before calibration.
**Rationale:** Without a silence marker between units, a real forced aligner has no way to account for a pause/breath a learner (not a native speaker) might take between words — it would fold that silence into the timing/scoring of an adjacent real phone, corrupting both. Not inserted within liaison/elision groups, since those specifically represent phonemes meant to be pronounced with no gap.
**Known unresolved caveat:** inserting the literal string "SIL" only achieves true optional-silence behavior if the GOPScorer implementation's own alignment mechanism specifically treats it as skippable/zero-duration-allowed (normally a property of FST/lexicon construction, e.g. Kaldi's optional-silence handling) — not something a naive "align this reference, every phone mandatory" implementation gets for free. This is unverified with the current simulated stub (Stage A) and must be confirmed against the real GOPScorer implementation's behavior, and against `fr_kaldi-rhasspy`'s actual phone symbol table (to confirm "SIL" is the right token), once Stage B is built.
**Explicitly NOT addressed:** SIL within liaison/elision groups, which could help distinguish the Architecture Spec's "Smooth liaison, right rhythm" vs. "Liaison present but slightly separated" feedback cases — flagged as a possible future refinement, out of scope now.
**Status:** Locked in for the plumbing (insertion position, stripping); the alignment-semantics correctness is open pending Stage B.

### D36 — [REVERSAL of D9] Single free-decode + 3-way alignment pipeline,
replacing the two-branch GOP/free-decode architecture

**Decision:** Speech Assessment abandons the two-branch design (D9: Branch 1 GOP forced-align for substitution, Branch 2 free-decode for insertion/deletion). Instead: one free-phone-recognition pass per chunk/sentence, aligned to the canonical phoneme sequence via full three-operation Levenshtein alignment (substitution + insertion + deletion — not just DEL/INS as D9 originally scoped stage 5c). This single alignment result is now the sole source of both "was this phone right" and "was a phone missing/added" — no separate GOP/forced-align branch.

**Rationale:**
- Priority is the fastest path to a working MVP that stays legible and controllable end-to-end for a solo developer without prior GOP/Kaldi experience — not the most linguistically-established option.
- Direct verification of two currently-maintained open-source pronunciation-assessment tools with real French support (OpenPronounce, Echoic) shows both use exactly this pattern — free phone-decode + alignment, not GOP/Kaldi — a real community precedent, not just a theoretical preference.
- Eliminates the entire category of engineering risk carried by the GOP options investigated (Kaldi GOP-DNN, gop-ft): no Kaldi/PyKaldi toolchain, no acoustic-model-format conversion from fr_kaldi-rhasspy, no need to verify optional-silence semantics against an unfamiliar Kaldi FST/lexicon convention (D35's open caveat becomes moot under this design).
- A single 3-way Levenshtein alignment against one free-decode pass structurally catches everything D9's two branches were built to catch.

**Tradeoff accepted:**
- Score is inherently more binary (matched / substituted / missing / extra) than GOP's continuous log-likelihood-ratio. A graded 0-100 score needs a new design using the decoder's own per-position confidence — not GOP's ratio. Not yet designed.
- Canonicalizer bias (D10) risk is now concentrated on the ONE scoring mechanism for ALL error types, not just Branch 2 as D10 originally scoped it. The diagnostic validation D10 calls for is now MVP-blocking, not post-MVP — see Roadmap.

**Status:** Locked in for direction; implementation blocked on the follow-up redesign (AlignmentOp schema, confidence-based scoring — see Roadmap open design questions).

**Consequences (flagged, not resolved here):**
- D19 (MVP excludes Branch 2) — moot as written; see Roadmap.
- D20 (phoneme-to-unit grouping by flat order+count) — breaks under insertions/deletions; grouping must move to the alignment output itself.
- D33 (MEAN aggregation of calibrated phone scores) — concept may survive, but "a phone's score" needs redefining for deletion/insertion ops.
- D34 (`GOPScorer` returns uncalibrated `RawPhoneScore`) — `GOPScorer` Protocol and `RawPhoneScore` are obsolete for this pipeline; `FreePhoneRecognizer` becomes the sole model-backed interface for this stage.
- D35 (SIL_PHONE relying on Kaldi optional-silence FST semantics) — no longer applies; representing inter-word pauses in this pipeline is a new open question.
- Architecture Spec stage 5 and the Roadmap's MVP scope/build order need rewriting to match — see those notes.

### D37 — AlignmentOp schema, and FreePhoneRecognizer Protocol simplified to drop the full posterior vector
**Decision:** Introduced `AlignmentOp` (`core/models.py`) — one op per position in the optimal edit path between a chunk's canonical phonemes and a free-phone-recognizer's decoded output: `op_type` (match/substitution/insertion/deletion), `unit_id`, `canonical_phoneme` (None only for insertion), `decoded_phoneme` (None only for deletion), `confidence` (None only for deletion), `start_ms`/`end_ms` (None only for deletion). Also simplified the Architecture Spec's stage 5b `FreePhoneRecognizer` Protocol from `decode() -> tuple[list[str], list[list[float]]]` (phones + full posterior distribution per position) to `tuple[list[str], list[float], list[tuple[int, int]]]` (phones, per-position top-1 confidence, per-position time boundaries).
**Rationale:** `AlignmentOp` replaces `RawPhoneScore`/`PhoneScore` (D34) as the atomic unit of Speech Assessment output under D36. `start_ms`/`end_ms` were added even though nothing currently consumes them, on the expectation that Practice UI (stage 4, not yet built) will want to highlight the matching audio span during playback — confirmed useful when discussing color-coded pronunciation visualization (green/red/yellow/gray by op_type) during this design pass, though that visualization needs the CANONICAL view (fixed text/IPA) for deletion (no audio span exists) and the DECODED view (timeline) for match/substitution/insertion — see Roadmap. The Protocol simplification follows directly from deciding (see D39) that insertion scoring reuses plain confidence rather than posterior entropy — nothing downstream needs more than one float per position, so carrying the full vector was unused weight. `FreePhoneRecognizer` has no implementation yet, so this was a free edit, not a breaking change.
**Tradeoff accepted:** insertion attribution (no canonical counterpart) is a product convention, not a technical necessity — attaches to the PRECEDING unit's `unit_id` (last one consumed), or the first unit if nothing precedes it. Chosen for simplicity over computing time-distance to the nearest neighboring unit, since the goal is surfacing "an extra sound was added" rather than precisely which word it belongs to.
**Status:** Locked in. `RawPhoneScore`/`PhoneScore`/`GOPScorer` Protocol remain dormant in code (not deleted — `GOPScorer` Protocol still imports `RawPhoneScore`, and both need a coordinated removal not yet done).

### D38 — align_phonemes: equal-weight 3-way Levenshtein, with a deterministic tie-break order
**Decision:** `stages/speech_assessment/align.py::align_phonemes` uses classic Levenshtein DP with equal edit weights (sub_cost = del_cost = ins_cost = 1), replacing the old DEL/INS-only alignment (Architecture Spec stage 5c, originally scoped for Branch 2 alone under D9). Backtrace tie-breaking (needed because equal weights create ties often) follows a fixed priority: diagonal (match/substitution) > deletion > insertion. `unit_id` is assigned to each op DURING alignment, from a `unit_ids` array kept parallel to `canonical_phonemes` — not as a separate post-hoc grouping step.
**Rationale:** Equal weights were chosen for MVP simplicity (explicitly considered and rejected weighting deletion more heavily, e.g. for liaison-drop, to keep the algorithm's behavior easy to reason about for a solo developer new to this — same MVP-speed priority behind D36 overall). A genuinely useful emergent property of equal weights, not something special-cased: a single real mispronunciation always resolves as ONE substitution (cost 1) rather than a deletion+insertion pair for the same event (cost 2) — the more pedagogically useful reading. The tie-break order was chosen because reading a frame as "a phone was actually produced there" (match/substitution) is the more natural interpretation of the same acoustic evidence than "the expected phone vanished and an unrelated one appeared from nowhere" — and because backtrace ties are otherwise nondeterministic, which would break exact-match unit tests.
**Consequence:** Fully replaces D20 (count-based phoneme-to-unit grouping) — D20's approach breaks once insertions/deletions can make the canonical and decoded sequences different lengths; `phoneme_grouping.py` has no successor file, since `align_phonemes` absorbs its job outright.
**Status:** Locked in for MVP; edit weights are the most likely thing to revisit if real usage shows equal weighting produces poor pedagogical results for some error type.

### D39 — score_alignment_op: per-op-type scoring, and calibration.py's raw_gop renamed to raw_value
**Decision:** `stages/speech_assessment/scoring.py::score_alignment_op` converts one `AlignmentOp` into a 0-100 `accuracy_score`, kept as a separate pure function from alignment itself (same D34-style separation: alignment is structural, scoring is policy). Per op_type:
- `match`: `calibrate_score` (D11), reused as-is — only the parameter/field renamed from `raw_gop` to `raw_value` in `calibration.py` (and its tests), since this module has nothing to do with GOP anymore.
- `substitution` / `insertion`: `100 * (1 - confidence)` — deliberately NOT calibrated against a native reference distribution, since native speech has no substitutions/insertions by definition; there's nothing to build that distribution from.
- `deletion`: always `0`.
**Rationale:** For `match`, D11's z-score/CDF math still applies: a phone's `confidence` needs comparing against ITS OWN native distribution (some phones are naturally less "confident" to the decoder even when perfectly pronounced), not used as a raw score. For `substitution`, a confident wrong guess is unambiguous evidence of an error (score low); a hesitant one may be an honest near-miss (score higher) — the inverse relationship a first heuristic ("confidence cao → phạt cố định") failed to capture, corrected during design discussion. `insertion` reuses the same formula rather than a separate entropy-based "how sharp was the extra sound" measure (considered, rejected for MVP simplicity — see D37's Protocol simplification, which removed the full posterior vector this would have needed).
**Related framing (see Glossary's "Anomaly detection framing" entry):** D11's z-score calibration is itself a simple one-class/anomaly-detection model (fit only on native data, score deviation) — noted for the Publication Plan's contribution framing, not a reason to change this design.
**Status:** Locked in for MVP.

### D40 — merge_to_unit_result: MEAN aggregation carried over via ScoredAlignmentOp
**Decision:** Introduced `ScoredAlignmentOp` (`core/models.py`) — an `AlignmentOp` paired with its `accuracy_score` — kept separate from `AlignmentOp` for the same reason scoring is kept separate from alignment (D39). `UnitResult.phone_scores: list[PhoneScore] | None` is replaced by `UnitResult.scored_ops: list[ScoredAlignmentOp]`. The new `stages/speech_assessment/merge.py::merge_to_unit_result` scores every op via `score_alignment_op`, then aggregates via MEAN — D33's choice, carried over unchanged (a deletion's 0 pulls a unit's average down without one harsh op dominating the way MIN would). Adds one new guard not in the pre-D36 version: raises if any op's `unit_id` doesn't match the function's `unit_id` argument.
**Rationale:** D33's flagged D36 consequence ("a phone's score needs redefining for deletion/insertion") is resolved by D39 giving every op_type a real 0-100 `accuracy_score` — MEAN needed no change in kind, only in what it aggregates over. The new mismatched-`unit_id` guard was added because this function is now the point where a real integration bug (ops from the wrong unit reaching a merge call) would otherwise silently produce a wrong average instead of failing loudly.
**Status:** Locked in for MVP.

### D41 — generate_feedback redesigned: structural ops get explicit sentences, match ops keep D32's bracket grouping
**Decision:** `stages/speech_assessment/feedback.py::generate_feedback` produces, in this order: an overview sentence (from `calibrated_score`, same 85/60/0 boundaries as D32), then one sentence each for deletion, insertion, and substitution ops (if any — omitted if none of that type is present), then D32's bracket-grouped sentences for `match` ops only (good/close/needs-work). The overview sentence always appears, even for a unit with a single op that is itself a structural error (e.g. a one-phone unit that was dropped entirely) — confirmed as a product decision, not assumed.
**Rationale:** `match` still carries a continuous 0-100 score suited to D32's bracket idea (surface both strengths and weaknesses, not just the weakest phone — D25's original problem). `substitution`/`insertion`/`deletion` are different in kind: alignment already says exactly what happened (which sound was missing, extra, or wrong) — bucketing them into score brackets would throw away the most specific, useful information alignment provides. Structural-error sentences are ordered before match brackets because they're the more actionable, specific feedback.
**Consequence:** Resolves D32's flagged D36 consequence — bracket boundaries now apply ONLY to `match` ops, not to every phone regardless of op_type as D32 originally specified.
**Status:** Locked in for MVP. Exact sentence wording (e.g. "You substituted a sound: s→ʃ") is a first draft, not user-tested — revisit if real usage suggests clearer phrasing.

### D42 — Chunk-level orchestration (score_chunk) written as Stage A, not deferred to Stage B
**Decision:** Added `stages/speech_assessment/speech_assessment.py::score_chunk` (wires a `FreePhoneRecognizer` through `align_phonemes` and `merge_chunk_results` to score a whole chunk in one call) and `core/interfaces.py::FreePhoneRecognizer` (the real Protocol, per D37's simplified signature — previously only specced in the Architecture Spec, not in code). `GOPScorer` in `core/interfaces.py` is now explicitly commented as dormant/obsolete alongside it.
**Rationale:** `score_chunk` calls `FreePhoneRecognizer.decode()` — a model-backed dependency — but is fully testable via a stub implementing the Protocol (`_StubFreePhoneRecognizer`, same pattern as the pre-D36 `_StubGOPScorer`), with zero dependency on a real model existing. This was initially miscategorized as Stage B work in the turn that closed out D37-D41; the mistake was caught when checking whether `merge_to_unit_result` (unit-level only) and `align_phonemes` (chunk-level) actually connected end to end. Writing it now means Stage B is reduced to exactly what D36 always intended it to be: a real `FreePhoneRecognizer` implementation, and the diagnostic audio set to validate it (D10) — no orchestration glue left to write once a real model exists.
**Status:** Locked in. Stage A (pure functions + stub-testable orchestration) is complete for the redesigned Speech Assessment pipeline.

### D43 — Diagnostic audio set (D10) generated via open-source local TTS phoneme injection (Piper), not Azure/edge-tts/real recordings; storage split between experiments/ and tests/fixtures/

**Decision:** For the D10 canonicalizer-bias diagnostic set (native/substitution/deletion/insertion), audio is generated for MVP by feeding hand-edited phoneme sequences directly into an open-source, locally-run neural TTS model (Piper, MIT license), bypassing its text/G2P frontend, rather than using Azure Speech's SSML `<phoneme>` override, `edge-tts`, or real human recordings. Real human-recorded samples are explicitly deferred past MVP, to be collected once the app's own UI/recording flow is testable end-to-end. The generator code and all exploratory iterations live under `experiments/`, not `stages/` — Piper here is diagnostic tooling for stage 5, not a fourth candidate for the stage-3 `TTSProvider` registry (D31), and must not be confused with one. Once a version is judged good enough, the chosen audio files and their `metadata.json` are promoted (copied) into `tests/fixtures/diagnostic_audio/`, which remains the single pinned fixture shared by `tests/model/` regression checks and future `experiments/` comparisons across `FreePhoneRecognizer` candidates, per the existing Testing Conventions note. A new dependency extras group, `paulou[experiments]`, is introduced for dependencies (Piper, onnxruntime) that belong to `experiments/` tooling rather than to any registered stage — extending the existing per-stage extras pattern (Codebase Conventions) to cover this case.

**Rationale:**
- Azure Speech SSML natively supports `<phoneme alphabet="ipa" ph="...">` override, which would be the most direct approach, but no Azure Speech API key is currently provisioned.
- `edge-tts` (the existing no-API-key TTS provider, D31) was investigated as a substitute and confirmed, via its official repository README, to have removed all custom SSML support (including `<phoneme>`) since v5.0.0 — only `<prosody>` rate/volume/pitch remains. Ruled out.
- The raw `espeak-ng` CLI was tested directly (installed and probed in this session) and confirmed to support phoneme-sequence synthesis via its `[[...]]` bracket input, empirically verified by producing a measurably shorter WAV file for a liaison-deletion case (0.667s) versus the native case (0.741s) for the same words. However, `[[...]]` only accepts espeak-ng's own internal mnemonic/Kirshenbaum-style ASCII phoneme codes (confirmed: feeding real IPA characters directly produced broken/truncated output), which would require building and maintaining a full mapping table against Lexique400's IPA notation (D30), and espeak-ng's formant synthesis is audibly robotic.
- Piper was investigated instead by installing the package and reading its source directly (not from documentation alone): its phonemizer (`phonemize_espeak.py`) produces real IPA characters via espeak-ng, decomposed by Unicode NFD (base character and combining diacritics as separate codepoints) — the same IPA character family Lexique400 already uses (`LexiqueEspeakG2P._segment_ipa`), differing only in that Lexique400 groups a base character with its combining marks into one phoneme unit while Piper's phoneme-id map (`phoneme_ids.py`) keys each codepoint separately. Converting between the two is a mechanical NFD decomposition, not a hand-built symbol mapping table.
- Piper additionally exposes two ways to inject a custom phoneme sequence directly, bypassing its own text frontend entirely: the `[[...]]` raw-phoneme syntax inside `voice.phonemize()`, and the lower-level `phonemes_to_ids()` plus `phoneme_ids_to_audio()` pair, which accepts a hand-built phoneme list with no text/G2P step at all. Piper is MIT-licensed and runs fully locally, with no API key and no network call at synthesis time.
- Real human recordings, while closer to the production domain (learner audio), are deferred: MVP only needs a go/no-go signal on canonicalizer bias, and a much more convenient, realistic opportunity to validate with real speech will exist once the app's own UI/recording pipeline can be tested end-to-end post-MVP.
- Storing generated audio only under `experiments/results/` (as initially proposed) would conflict with the existing Testing Conventions requirement that the diagnostic set be a stable, version-pinned fixture shared between `tests/model/` regression checks and future `experiments/` comparisons — a folder meant for one-off, iterating comparison output does not give `tests/model/` the stable reference it needs. Splitting into an iteration phase (`experiments/`) and a promoted, pinned fixture (`tests/fixtures/diagnostic_audio/`) preserves both the freedom to iterate and the stability the fixture concept requires.
- Committing the promoted `.wav`/`metadata.json` files directly to git, rather than git-ignoring them and relying on regenerating from a script as D30 does for the large third-party Lexique400 file, is necessary because neural TTS synthesis (Piper's VITS/ONNX inference) is not guaranteed bit-identical across `onnxruntime` versions or hardware — committing the actual generated files is the only reliable way to pin them, matching the existing precedent of committing the small, self-authored `tests/fixtures/g2p_golden.tsv`. Generated audio under `experiments/results/` stays git-ignored (reproducible, one-off exploration artifacts), while `experiments/results/` JSON/markdown result summaries stay committed, per the existing Codebase Conventions expectation that such summaries are linked in PR descriptions.
- Case selection for the diagnostic set is informed by real literature rather than assumption: general MDD corpora (L2-ARCTIC, English) show substitution as the dominant phoneme-level error type (roughly 76% substitution / 19% deletion / 6% insertion across annotated subsets in multiple papers), but SLA/phonology literature specific to French liaison acquisition shows the opposite emphasis for liaison itself — omission (deletion) is repeatedly reported as the dominant liaison error type, with insertion notably rarer (one child-corpus study reports roughly 5.3% substitution, 4.8% omission, but only 0.8% insertion of total liaison productions), and liaison insertion errors, when they do occur, often take specific forms (glottal-stop or /l/-insertion) rather than substituting one liaison consonant for another. No ready-made annotated corpus exists specifically for French liaison MDD, unlike L2-ARCTIC for general English, so this is production-study literature, not a reusable labeled dataset.

**Tradeoff accepted:**
- Piper's suitability is confirmed only at the code level in this session, by reading the installed package's source directly, not yet with a real French voice model — the sandbox used could not reach huggingface.co to download an actual voice and run a real synthesis-plus-listening check. This remains open until verified locally: checking a French voice's `config.json` for `phoneme_type`/`phoneme_id_map`, and reproducing the native-vs-deletion duration/listening check already done with espeak-ng.
- The diagnostic set built this way is synthetic TTS-generated audio, not real learner speech; this is accepted for the MVP go/no-go question but is a known deviation from the production domain, to be revisited once real recordings are collected post-MVP.
- This diagnostic set is explicitly not the rigorous, multi-speaker, publication-grade set the Publication Plan calls for — that remains a separate, later task.
- Weighting diagnostic cases toward deletion for liaison specifically, per the SLA literature above, is a deliberate departure from what a naive reading of general MDD literature (substitution-dominant) would suggest; if this weighting turns out to be wrong for this specific `FreePhoneRecognizer` model's failure modes, the case set may need rebalancing once real results come in.

**Status:** Locked in. Local verification (Piper phoneme injection, determinism, and case content) completed — see D44 for the verified case list, synthesis parameters, and word-boundary technique.

### D44 — Diagnostic audio set (D43) verified locally; final Tranche 1+2 case list, deterministic synthesis parameters, and word-boundary technique

**Decision:** D43's pending local verification is complete: Piper (a French voice, `fr_FR-siwis-medium`) runs successfully end to end via the phonemes_to_ids/phoneme_ids_to_audio path, producing distinguishable native-vs-perturbed audio confirmed by both duration measurement and direct listening. The diagnostic case list (`experiments/diagnostic_set/cases.py`) is finalized at 12 cases across two tranches: Tranche 1 (6 cases) covers Paulou's core liaison focus (D3/D9) — all three common liaison consonants (z, t, n) across obligatoire (les amis, petit ami), interdite (un héros for h-aspiré, et amis for the after-"et" rule), and a genuine two-boundary liaison chain (les anciens amis, reusing D23's own worked example); Tranche 2 (6 cases) covers broader, non-liaison error types in scope per D36's expanded framing — final-consonant deletion (table, porte), weak-cluster-internal deletion (spectacle), and substitution beyond the original single consonant case (nasal-vowel confusion in bonjour, oral-vowel confusions in lune and deux). Synthesis is pinned to `noise_scale=0.0, noise_w_scale=0.0` (removing Piper's built-in stochastic noise) and exposes a `--length-scale` CLI flag (default 1.3x slower) for easier manual review. A word-boundary pause token is inserted, at the phoneme-list level, between two words in whichever rendering (native or perturbed) does not have an intact liaison connecting them.

**Rationale:**
- The case list was expanded from an initial 3 cases to 12 after reviewing an external (Grok-authored) ~48-case proposal brought into the discussion. One concrete error in that proposal was caught and corrected before use: its "un petit ami" case was labeled a liaison "chain", but direct verification via espeak-ng showed "un" and "petit" have no liaison at all ("petit" is consonant-initial) — only one liaison boundary exists in that phrase, not two. The genuine chain example used instead, "les anciens amis", was not invented for this purpose — it is D23's own pre-existing worked example, directly verified via espeak-ng to produce two consecutive liaison consonants.
- The case list was deliberately split into two tranches rather than building the external proposal's full ~48 cases at once: Tranche 1 stays scoped to liaison, matching D9/D19/D36's actual concern; Tranche 2 picks 6 representative cases from the proposal's remaining categories (final-consonant deletion, weak-cluster deletion, broader substitution) rather than all ~20 of them, as a first pass sized for an MVP go/no-go signal rather than population-representative coverage (per D43's own already-stated scope).
- Determinism required an explicit fix, not just a default: Piper's VITS decoder samples Gaussian noise inside the ONNX graph itself (`noise_scale` for the decoder, `noise_w_scale` for the stochastic duration predictor), confirmed by reading `piper/voice.py::phoneme_ids_to_audio` directly. Left at voice-config defaults, two consecutive runs of the identical phoneme input produced different per-file durations; in one observed run, native and deletion renderings of "les amis" coincidentally landed on the exact same duration, erasing the expected signal entirely. Zeroing both parameters was confirmed, across two consecutive full runs, to produce byte-for-byte-consistent durations per file.
- The word-boundary technique follows directly from D35's existing rule (a pause belongs between separate PronunciationUnits, never within a liaison_group) applied to whichever rendering currently lacks liaison: deletion cases get the boundary in the perturbed rendering only (the native rendering keeps its real liaison, no gap); insertion cases get it in the native rendering only (the perturbed rendering wrongly sounds connected via the inserted consonant, so it gets none). This models how a learner would actually produce each error — someone unaware of a liaison treats the two words as unconnected; someone wrongly applying a liaison produces a connected-sounding pair.

**Tradeoff accepted:**
- The word-boundary technique has a confirmed failure mode: for `un_héros`, a pause immediately after the nasal vowel `œ̃` produces a nasal-release artifact that is perceptually similar to /n/ — confirmed by direct listening, and exactly backwards from what that case needs to demonstrate (no consonant in the native rendering). `et_amis` (an oral vowel precedes its boundary) does not show this problem. Rather than abandon the technique for all insertion cases, only `un_héros`'s native rendering was reverted to no boundary; the underlying phoneme data fed to `FreePhoneRecognizer` is unaffected either way (this technique only aids manual listening verification) — a future liaison-insertion case ending in a nasal vowel should avoid this same trap.
- Duration is confirmed unreliable as a manual-verification signal for longer, multi-word utterances: `les_anciens_amis`'s native-vs-deletion durations differed by only 0.02s (1.17s vs 1.15s) despite listening confirming the correct phoneme was missing — far smaller than the 0.10-0.16s gap seen in the short 2-word cases. Piper's duration predictor appears to partially compensate elsewhere in a longer sequence when one phoneme is removed. Listening, not duration, is the verification method to rely on for anything longer than a two-word case.
- Tranche 2's 6 cases are a judgment call on which sub-categories matter most, not full coverage of the external proposal; the remaining categories it raised (schwa insertion, isolated word-initial insertion, additional substitution pairs) stay available as a Tranche 3 if 12 cases don't produce a clear enough canonicalizer-bias signal once run against a real `FreePhoneRecognizer`.

**Status:** Locked in.

### D45 — Real FreePhoneRecognizer implementations: Cnam-LMSSC and bofenghuang, sharing a common CTC decoding module

**Decision:** Stage B's real `FreePhoneRecognizer` is implemented for both Nhóm A candidates identified earlier: `stages/speech_assessment/free_decode/wav2vec2_cnam.py` (`Wav2Vec2CnamPhoneRecognizer`, registered as `wav2vec2_cnam`) and `wav2vec2_bofenghuang.py` (`Wav2Vec2BofenghuangPhoneRecognizer`, registered as `wav2vec2_bofenghuang`). Both are thin subclasses of a shared `Wav2Vec2CTCPhoneRecognizerBase` (`_wav2vec2_ctc_common.py`), since both models use the same HuggingFace `AutoModelForCTC`/`AutoProcessor` pattern and the same character-level, espeak-derived IPA vocabulary convention (combining marks as separate tokens), confirmed by fetching both models' real `vocab.json` files rather than assumed from family resemblance. `audio: bytes` is treated as raw WAV file bytes (matching `TTSProvider`'s own output shape) and resampled internally to each model's required 16kHz, since Piper's own diagnostic audio (D43) is 22050Hz and the Protocol exposes no separate sample-rate parameter. A CTC-collapsed phone spanning multiple raw model frames takes the MEAN of those frames' confidences, consistent with D33/D40's existing MEAN-aggregation precedent elsewhere in Speech Assessment. The model's decomposed output (combining marks as separate tokens) is recomposed into Lexique400's grouped-phoneme convention before being returned, using the same `unicodedata.combining()` check as `LexiqueEspeakG2P._segment_ipa` (D30), applied in the opposite direction from Piper's synthesis-side decomposition (D43).

**Rationale:**
- Sharing the CTC-collapse and recompose logic in one module (`_wav2vec2_ctc_common.py`) avoids duplicating identical decoding logic across two vendor-specific files, while still keeping the `@register(...)` decorator on each concrete, vendor-named class per file, per Codebase Conventions ("a file with multiple candidate implementations should be split... so the registry decorator per file stays easy to find").
- bofenghuang's own model card confirms it was trained with the same ground-truth phonemizer convention (Python `phonemizer` package, `EspeakBackend("fr-fr")`, word-separated/phone-unseparated) as the convention already used throughout this project (Piper's synthesis input, D43; Lexique400's own segmentation, D30) — not assumed, fetched and read directly.
- Every phoneme needed by the diagnostic set (D43/D44) was confirmed present in both models' real vocab.json before writing any implementation code, following the same phoneme-compatibility-first principle already established for Piper.
- Two Nhóm B candidates (`facebook/wav2vec2-lv-60-espeak-cv-ft`, `kgnlp/allophant`) were investigated and deliberately NOT implemented: the former's vocabulary is not character-level (many multi-character tokens such as diphthongs and affricates as single atomic units, several without any direct Lexique400 equivalent, e.g. length-marked vowels), requiring a real hand-built mapping table rather than a mechanical decompose/recompose step; the latter uses an entirely different framework (the bespoke `allophant` Python package, not `transformers`) and publishes substantially worse PER (34.34% best case vs. Cnam-LMSSC's 4.36-5.52%). Both remain candidates for a later Tranche if the two Nhóm A implementations turn out insufficient.

**Tradeoff accepted:**
- A real infrastructure gap was found and fixed during verification: `@register(...)` decorators only run when their module is imported, and no `pipeline.py`/`PipelineConfig` exists yet to import every registered implementation centrally (per the Roadmap) — every prior test in this codebase imported concrete classes directly, so this gap had never been exercised before these were the first callers of `core.registry.build()`. Fixed by having `stages/speech_assessment/free_decode/__init__.py` import all of its submodules, and having any caller of `build("free_decoder", ...)` import that package first. This same gap will recur for any future registered stage's runner until a real `pipeline.py` exists; the fix pattern should be reused rather than rediscovered.
- Neither implementation has been benchmarked for inference latency; this remains relevant to D15's still-tentative sync-vs-async API decision.

**Status:** Locked in.

### D46 — canonicalizer_bias_check.py: automated verdict methodology for D10, using real align_phonemes

**Decision:** `experiments/runners/canonicalizer_bias_check.py` (named and located per D10's own original text) automates the canonicalizer-bias check by running a real `FreePhoneRecognizer` over the D43/D44 diagnostic set and classifying each perturbed case as `honest`, `biased`, or `ambiguous` using the real `align_phonemes` (D38) output, rather than reading decoded phonemes by eye as was done for the first real result (chat discussion). Verdict rules, per perturbation type: deletion — locate the `AlignmentOp` consuming `canonical_phonemes` at the case's `target_index` (counting only non-insertion ops, since only those consume a canonical phoneme, D38); `deletion` op-type is honest, `match` is biased, `substitution` is ambiguous. Insertion — require an `insertion` op whose `decoded_phoneme` equals the case's specific `injected_phoneme`, not merely any insertion anywhere; absent, it's biased. Substitution — locate the op at `target_index`; a `substitution` op with the expected `decoded_phoneme` is honest, `match` is biased, anything else is ambiguous. Native (unperturbed) cases are reported separately as a baseline `match_rate` plus an explicit list of any non-match anomalies, not folded into the bias rate. `experiments/runners/compare_free_decoder.py` reuses `run_bias_check` to compare multiple registered candidates side by side, per Codebase Conventions' `compare_<stage>.py` pattern.

**Rationale:**
- The insertion rule was tightened after real data: `bofenghuang`'s decode of `et_amis` contained an insertion op for an unrelated recognition slip (`'l'`, an apparent mishearing of "et" as "le") that happened to co-occur with the real injected `/z/`. The original, looser rule ("any insertion op exists anywhere") gave the correct verdict there, but only by coincidence — a case with an unrelated insertion and no real one would have been wrongly marked honest. Verified against both the real case (still correctly honest, now for the right reason) and a constructed adversarial version (correctly flipped to biased once the real insertion was removed, leaving only the unrelated one).
- Native cases needed explicit anomaly surfacing, not just a match-rate percentage: real data showed `un_héros`'s NATIVE (genuinely liaison-free) audio produced a spurious `insertion` op for both Cnam-LMSSC and bofenghuang (a hallucinated nasal consonant after the nasal vowel `œ̃`), while the match_rate over its other phones still read as a clean 1.00 — an average would have silently hidden exactly the failure mode D10 was written to catch.
- Deletion and substitution verdicts are positionally precise by construction (indexed directly via `target_index` into the canonical-consuming ops), so they didn't need the same tightening the insertion rule did — the insertion rule is structurally different because an inserted phoneme has no canonical position to index into.

**Tradeoff accepted:**
- `final_consonant_deletion_table` produced garbage decoded output from both models on both native and perturbed audio (unrelated to the intended /l/ deletion), most likely a Piper synthesis artifact at a word-final cut rather than a genuine recognizer signal — this case's ambiguous verdict should not be read as evidence either way until the underlying audio is investigated.
- The ambiguous category (substitution op where a `deletion` or `substitution` verdict was expected but the decoded phoneme didn't match any expected value) is reported but not further diagnosed automatically; a human still needs to read these individually.

**Status:** Locked in.

### D47 — [RESULT of D10] Canonicalizer-bias check run against real models: Cnam-LMSSC selected as the default free_decoder candidate, with a known residual bias caveat

**Decision:** D10's required diagnostic validation has been run against both real Nhóm A candidates over the full 12-case Tranche 1+2 diagnostic set (D43/D44), via `canonicalizer_bias_check.py`/`compare_free_decoder.py` (D46). Results: Cnam-LMSSC produced a 25.0% bias rate (3 biased / 7 honest / 2 ambiguous, of 12 perturbed cases) and bofenghuang produced 33.3% (4 biased / 6 honest / 2 ambiguous). Cnam-LMSSC is selected as the default `free_decoder` candidate for continued MVP work, on two grounds: the lower overall bias rate, and — more importantly — Cnam-LMSSC was HONEST on `liaison_deletion_les_anciens_amis_chain` (the structurally most important case, a genuine two-boundary liaison chain reusing D23's own worked example) while bofenghuang was BIASED on it (hallucinating the deleted first liaison consonant back). This is a "go, with a documented caveat" outcome, not an unqualified "go": a real, cross-model bias signal was found on `liaison_insertion_un_heros`'s NATIVE (genuinely liaison-free) audio — both Cnam-LMSSC and bofenghuang independently hallucinated a nasal consonant after the nasal vowel `œ̃` (decoding `/m/` and `/n/` respectively) despite no liaison being present in the audio at all. This is the exact concrete failure case D10 was originally written to guard against ("audio that actually contains /leami/... could be hallucinated... into /lezami/"), now confirmed to occur in practice, on real models, independent of which of the two architectures is used.

**Rationale:**
- Both models independently failing the same way on `un_héros` native and on `substitution_bonjour` (both "corrected" the injected `/ɑ̃/` back to canonical `/ɔ̃/`) suggests these are more likely genuine model-family bias patterns (both trained on similar espeak-transcribed Common Voice data) than an artifact of one specific implementation — a single-model result could plausibly have been dismissed as an implementation bug; two independently-implemented models agreeing raises confidence this is a real finding.
- `final_consonant_deletion_porte` and `final_consonant_deletion_table` also failed similarly across both models on NATIVE audio, but these look more like an audio-quality issue (Piper synthesis artifacts) than a bias finding, per D46 — not counted as supporting evidence either way.
- Choosing between the two candidates on the liaison-chain result specifically (rather than the aggregate bias rate alone) follows directly from D3/D9's own stated priority: liaison handling, not general phoneme accuracy, is Paulou's actual differentiator, so a candidate's behavior on the hardest real liaison case is weighted more heavily than one point of aggregate bias-rate difference would otherwise justify.

**Tradeoff accepted:**
- D10's status is resolved to the extent that its required action (run a real model through the diagnostic set before trusting it for scoring) has now been performed with a documented, data-backed outcome — but the underlying canonicalizer-bias RISK is only partially closed, not eliminated: the nasal-vowel-adjacent hallucination pattern is a confirmed, real, cross-model limitation, not a hypothetical one anymore. Downstream scoring (D39's confidence-based `accuracy_score` for substitution/insertion ops) should not yet be treated as fully trustworthy specifically for insertion errors adjacent to nasal vowels until a mitigation is designed (e.g. a caveat surfaced in feedback text for that specific context, similar in spirit to D19/D32's liaison_group caveat, or further diagnostic work isolating whether this is specific to nasal vowels generally or to `œ̃` alone).
- This result rests on a 12-case MVP-scope diagnostic set (D43's own stated tradeoff), not the rigorous multi-speaker set the Publication Plan calls for — a stronger version of this same finding (or its absence) would need that larger set to be fully convincing for publication purposes.
- `PipelineConfig` doesn't exist yet, so "selected as the default" is a stated intention for when it's built, not an enforced config value anywhere yet.

**Status:** Locked in for the candidate choice (Cnam-LMSSC); the residual bias caveat stays open, tracked here rather than re-opening D10 itself.

### D48 — PaulouPipeline composes the stages; PipelineConfig, lazy stage construction, stage-to-module map, sentence-level span location

**Decision:** Added the orchestration layer the Architecture Spec always planned, with several deliberate deviations from the spec's illustrative example. (1) `core/config.py::PipelineConfig` has four fields: `parser="gemini"` (D27), `g2p="lexique_espeak"` (D30), `tts="edge_tts"` (D31) and `free_decoder="wav2vec2_cnam"` (D47); the spec's `gop_scorer` field is dropped (dormant since D36) and the default TTS is edge-tts rather than the spec's `azure_neural`. (2) `pipeline.py::PaulouPipeline(config, phone_stats, fallback_phone_class=None, tts_cache_dir=None, stage_kwargs=None)` exposes `analyze_sentence(text) -> Sentence`, `synthesize_reference(sentence, rate=1.0) -> ReferenceAudio`, `score_attempt(units, audio) -> list[UnitResult]` and `slice_reference(reference, span) -> bytes`. `score_attempt` takes a list of units (it wraps `score_chunk`, D42), not the spec's single `unit`, and `phone_stats` is injected (D24). The slow pass (D6) is a second `synthesize_reference` call with a lower `rate`. (3) Stages are built lazily on first use (`cached_property`), so creating a pipeline imports no model library and needs no API key. (4) `pipeline.py::_STAGE_MODULES` maps each known `(stage, key)` to the module that registers it, and imports that module only if the key is not yet registered; this resolves the registry-import problem D45 flagged (decorators run only when their module is imported). (5) `stage_kwargs` passes constructor kwargs per stage name, because `build()` constructs with no arguments and the G2P needs its lexicon. (6) New models `Chunk(text, units)`, `Sentence(text, chunks)` and `ReferenceAudio(audio, chunk_spans, unit_spans)` in `core/models.py`; they deviate from the spec by naming the field `units` (not `pronunciation_units`), having no `id`, and having no `ipa_full`/`stress_syllable` (no stage owns them, same gap as `PronunciationUnit.syllables`/`.note`). `ReferenceAudio` carries no audio format; `pipeline.AUDIO_FORMAT = "mp3"` is the single place that states it (both providers return MP3). (7) `analyze_sentence` re-namespaces unit ids as `c{chunk}_unit_{n}` so they are unique across the sentence (`assemble_units` numbers from 0 in every chunk), and drops chunks that yield no units (punctuation only). (8) `stages/tts/timing_alignment.py::locate_spans(sentence, word_timings)` finds each chunk's and unit's `(start_ms, end_ms)` in the single TTS pass by comparing normalized character streams (lowercase, letters and digits only), not word by word. (9) `core/registry.py` gained `is_registered`, and `build` no longer reports a `KeyError` raised inside an implementation's constructor as "No implementation registered".

**Rationale:**
- Word-by-word matching cannot work: providers tokenize on whitespace ("l'ami" is one token) while the Chunk Analyzer does not (an elision unit holds ["l'", "ami"]), and one token may span two units ("est-ce"). Character streams are tokenization-independent.
- `locate_spans` raises `ValueError` on any mismatch instead of guessing, because a mis-placed span silently slices the wrong audio for the learner to imitate.
- Lazy construction keeps `analyze_sentence` usable without torch or a TTS connection, and keeps tests free of heavy imports.
- `stage_kwargs` was found by running the real stages: with stub stages `build("g2p", "lexique_espeak")` looked fine, with the real class it raised `ValueError: Must provide either lexicon_path or lexicon`. `load_lexique400` was made public in `lexique_espeak.py` for the CLI to use (the private name remains as an alias).
- Chunks without units are dropped because nothing can be practiced, scored or located in them.

**Tradeoff accepted:**
- Dropping empty chunks means chunk texts no longer always concatenate back to the input sentence (the parser's own invariant, tests/contract/test_chunking_invariants.py, applies to the parser's output, not to `Sentence.chunks`).
- `_STAGE_MODULES` is a second place to update when an implementation is added (alongside the implementation's own `@register`), and `stage_kwargs` is an untyped dict. Both are glue inside `pipeline.py`, not a new abstraction layer (D12), but they are exactly the kind of thing to flag.
- Spans are word-granular (the finest the providers give); a token straddling two units gives both the same span, so their spans overlap.
- `Chunk`/`Sentence` lack the persistence-oriented fields (`id`) until a backend exists.

**Status:** Locked in for MVP. Verified with stub stages (tests/unit/test_pipeline.py, test_timing_alignment.py) and by one real end-to-end run on one sentence (D50). The unit-boundary accuracy of the spans is not locked in: see D49.

### D49 — EdgeTTSProvider stops using stream_sync(); optional timing_offset_ms; boundary accuracy is OPEN

**Decision:** (1) `EdgeTTSProvider.synthesize` no longer calls `edge_tts.Communicate.stream_sync()`; it drives the async `stream()` itself (`asyncio.run` inside a worker thread, so it also works from inside a running event loop) and lets any exception propagate. (2) `EdgeTTSProvider(voice, timing_offset_ms=0)` shifts every returned `WordTiming` later by that many milliseconds (negative values clamp at 0); exposed on the CLI as `--timing-offset-ms`. The default stays 0 (service timings unchanged). (3) Whether a constant offset is enough is an OPEN question: by-ear checks accepted 50 ms and 80 ms on one sentence, but no default has been chosen.

**Rationale:**
- Reproduced on edge-tts 7.3.1: when the underlying `stream()` raises (HTTP 403, blocked WebSocket, `NoAudioReceived`, timeout), the worker thread dies before enqueuing the end-of-stream sentinel and the caller blocks forever on `queue.get()`, so every service error looked like a silent hang (`pipeline_cli reference` printed nothing and wrote no files). The first real error behind it was an HTTP 403 that went away after `pip install -U edge-tts`. This also explains the "HANG, not fail cleanly" note already in tests/contract/test_edge_tts_provider_contract.py.
- Measured on "Les enfants ont acheté des pommes." (edge-tts 7.3.1, wav2vec2 phone times from `pipeline_cli timings --decode`): all gaps between consecutive word windows were 12-13 ms, which suggests window ends are derived from the next word's start rather than measured; word-final vowels sat at or after their window's end (the /e/ of "acheté" decoded at 1231-1251 ms against a window ending at 1212 ms), so slicing at the windows cut the vowel and the next clip began with the tail of the previous word. Needed shifts at the five word boundaries were roughly 15-70 ms (mean about 50). With the raw timings, /t e/ of "acheté" was heard at the start of the following chunk; with 50 ms and with 80 ms it no longer was.
- A possible, unverified contributor is MP3 decoder delay without a LAME header (about 1105 samples, 46 ms at 24 kHz).

**Tradeoff accepted:**
- One sentence, one voice, and CTC phone times that are themselves only accurate to tens of milliseconds: this is a lead, not a result. A constant offset would not help if the needed shift varies a lot per boundary (here 15-70 ms); the fallback would be snapping each boundary to the lowest-energy point within about +/-100 ms (a new pure function, which would need its own entry).
- Starting later also trims the start of a clip: a liaison consonant that belongs acoustically to the next word can fall just before a shifted start.
- The sync API was simpler; the replacement costs a thread per call.

**Status:** (1) is locked in (bug fix, covered by tests/unit/test_edge_tts_provider.py). (2) is available but its default is not chosen; revisit with many sentences and voices once the UI makes collecting them cheap. (3) open.

### D50 — Manual end-to-end harness in experiments/runners/pipeline_cli.py; placeholder calibration stats are allowed there, loudly

**Decision:** Added `experiments/runners/pipeline_cli.py`, a CLI that runs `PaulouPipeline` with real components: `analyze`, `reference`, `timings`, `selftest` (TTS audio scored against its own canonical phonemes) and `score` (a recording from `--audio` or recorded from the microphone with `--record`). It lives in `experiments/` and is not part of CI (D16); `tests/unit/test_pipeline_cli.py` covers its argument handling and file output with a stub pipeline. Until real native-corpus statistics exist (D11/D24), the CLI fills `phone_stats` with a placeholder (mean 0.5, std 0.2, sample size 1000) for the phones in play, and prints a warning to stderr; `--phone-stats FILE` supplies a real table instead. Usage and installation are documented in `docs/pipeline_cli.md`.

**Rationale:**
- Stub-based tests cannot catch integration mistakes: the first real runs found the G2P construction failure (D48), the edge-tts hang (D49), and the span problem (D49), none of which any stub test could have shown.
- `calibrate_score` raises if a phone is missing from `phone_stats`, so without a placeholder nothing can be scored at all before the native-corpus run exists. The placeholder is confined to the experiments CLI and always announced.
- `selftest` gives a microphone-free regression check for the whole chain: scoring a TTS clip against its own phonemes should come out high, so a low score points at the pipeline, not at a learner. The first real runs produced a list of findings that do not depend on recording quality (see Roadmap): liaisons the rule engine does not predict, optional schwa scored as deletion, non-deterministic chunking.

**Tradeoff accepted:**
- Scores printed under placeholder statistics are not meaningful; only the structure of the alignment ops is. The CLI says so on every such run.
- `--record` and the real-model paths are untested in CI (hardware, network, model downloads); only their plumbing is.
- The Gemini parser is not deterministic, so two runs of the same sentence can produce different chunks; `score --record` analyzes and records in one run to avoid mismatched chunks.

**Status:** Locked in as the manual validation tool until a UI exists; replace the placeholder with real `phone_stats` after the native-corpus run.

### D51 — Liaison across chunk boundaries accepted as an MVP limitation
**Decision:** A liaison whose two words fall in different chunks (e.g. "Les enfants | ont acheté", where "enfants‿ont" [z] crosses the boundary drawn by the parser) is not modeled for MVP: neither the parser nor `analyze_chunk` is changed to handle it, and the resulting liaison consonant in real speech is reported as an `insertion` attached to the preceding unit.
**Rationale:** `analyze_chunk` evaluates liaison only between words of the same chunk, and `PronunciationUnit`s never span chunks; modeling cross-chunk liaison would require reworking both the parser (e.g. forbidding chunk boundaries inside a liaison) and the analyzer/unit model (units crossing chunks), a large change at the parser/analyzer boundary that is not needed to get an MVP working end to end. Observed in the first real run (D50) on "Les enfants ont acheté des pommes.".
**Tradeoff accepted:** Learners who correctly produce such a liaison get a false "Extra sound heard" error, which contradicts D2's premise that liaison happens within a rhythmic group (here the parser's split itself is arguably wrong, since "enfants ont" is liaison-bearing). The same false positive appears in `selftest` on TTS audio. A cheaper partial fix (prompting the parser not to split before a vowel-initial word after a liaison-capable consonant) was considered but not attempted.
**Status:** Locked in for MVP; revisit with the parser prompt fix first, before considering units that cross chunks.

### D52 — [RESOLVES D15] Synchronous scoring for /attempts; model warmed at startup; sentence preparation is the slow path
**Decision:** `/attempts` scores synchronously within the request (no background job), replacing D15's tentative async design. The backend must build `free_decoder` and run one warm-up decode at startup, since `PaulouPipeline` constructs stages lazily (D48). Sentence preparation (`analyze_sentence` + `synthesize_reference`) is identified as the slow path; for MVP it stays synchronous behind a loading state, with parse results cached by sentence text.
**Rationale:** Measured with `experiments/runners/benchmark_latency.py` (results in `experiments/results/latency/RESULTS.md`; Windows, 16 logical CPUs, torch CPU, 8 threads, 5 repeats, one request at a time): `score_attempt` took 0.075-0.114 s median per chunk (p90 ≤ 0.115 s) and ≤ 0.63 s p90 for a whole 7 s sentence, RTF 0.08-0.16, far under D15's ~1-2 s threshold; align/merge/feedback added no measurable time over decode. Cold model construction took 12.24 s plus a 0.38 s first decode, which would otherwise land on the first user's request. `analyze_sentence` took 2.60-13.43 s median (p90 up to 14.82 s), growing with sentence length, while one TTS pass took 0.85-0.97 s. Caching parses also removes the run-to-run chunking differences observed in D50.
**Tradeoff accepted:** Measured on a development machine, single process, no concurrent requests; decode is CPU-bound, so concurrent attempts will queue and per-request latency will grow with load. The parser vs. `analyze_chunk` split inside `analyze_sentence` was not measured, so "the Gemini call dominates" is an inference, not a measurement. Sentence preparation of up to ~16 s is slow for an interactive UI; it is accepted for MVP rather than moved to a background job, to keep the API simple.
**Status:** Locked in for MVP. Revisit if concurrent load testing shows queueing, or if parser latency cannot be reduced and the loading wait proves unacceptable in user testing.

### D53 — MVP web app is local, single-user, packaged with Docker Compose; no auth, no database, no Attempt persistence
**Decision:** The MVP backend and frontend run locally for one user (`docker compose up --build`, or two dev processes). There is no authentication, no database and no stored `Attempt`: prepared sentences live in an in-memory LRU (`backend/api/store.py`, 32 sentences) and the only persistence is the two on-disk caches (TTS, D7; parser, D55) under `data/cache`. The `Attempt` model of the Architecture Spec (`user_id`, `audio_url`) is not used. Progress tracking stays deferred (Roadmap).
**Rationale:** The Roadmap defers progress tracking, and nothing in the MVP needs identity. D52 measured scoring on one machine with one request at a time, so a single-process server is what the numbers support. Because parses and TTS are cached on disk, a restart only costs re-preparing a sentence from cache, which is fast. Docker Compose was chosen over bare processes so a collaborator can run the app without installing ffmpeg, espeak-ng, spaCy and torch by hand.
**Tradeoff accepted:** Not deployable to the public as is: no auth, no concurrency limit beyond one decode at a time, and decode requests queue (D52 "not measured"). Browsers allow the microphone only on `localhost` or https, so Compose must be opened as `http://localhost:8080`. The images are heavy (torch, model cache volume). The Docker files were validated with `docker compose config` only; they were not built in the session that wrote them (no daemon, no access to the PyTorch wheel index), so the first real build may need small fixes. A restart drops the in-memory store, so a client holding an old `sentence_id` gets `404 sentence_not_found` and the UI offers "Prepare again".
**Status:** Locked in for MVP. Revisit before any public deployment (auth, storage, concurrency measurement).

### D54 — API shape: sync prepare, audio as bytes, units resolved server-side, scores nullable, model warm-up in the background
**Decision:** The API (all under `/api`) is `GET /health`, `POST /sentences`, `GET /sentences/{id}/audio` and `POST /attempts`. `POST /sentences {text}` is synchronous (analyze + normal-speed TTS) and returns `sentence_id` plus chunks and units; the id is a hash of the whitespace/NFC-normalized text, so the same sentence is prepared once even if submitted twice or in parallel. `GET .../audio?speed=normal|slow` with optional `chunk=N` or `unit=ID` returns MP3 bytes, cut with `slice_reference` on demand and kept in memory; the slow pass (rate 0.7, D6) is synthesized on first request, not at submit time. `POST /attempts` (multipart: `sentence_id`, `chunk_index` or `unit_id`, `audio`) scores synchronously (D52) and returns per unit the ops in canonical order, `feedback_text`, and nullable `score` fields. The client never sends phonemes: units are looked up from the prepared sentence. Decoder confidence is never exposed. Errors are `{detail: {code, message}}` with stable codes, and internal detail goes to the log only (D14). At startup a background thread builds `free_decoder` and runs one decode (D52); `/health` reports `warming_up` until then and `/attempts` answers `503 model_not_ready`. One `threading.Lock` serializes decodes.
**Rationale:** Resolving units on the server removes a tampering and size problem and keeps the contract small. Serving bytes from an endpoint (instead of static files) lets `<audio src>` work without a file store and lets the slow pass cost nothing until used. The warm-up runs in the background so the server accepts requests at once and the UI can show "Loading the speech model" instead of a refused connection for ~12 s. Decode is CPU-bound with torch using all cores, so concurrent decodes only oversubscribe the machine. Nullable scores mean the real `phone_stats` file (D24) can be supplied later without any schema or frontend change.
**Tradeoff accepted:** The Architecture Spec's `POST /attempts {attempt_id, status: processing}` shape is replaced (D15 resolved by D52). The first request for a slow clip waits ~1 s for the extra TTS pass. A sentence the TTS spells differently (digits, symbols) is rejected at submit time with `text_not_supported`, because `locate_spans` is strict (D48). `/sentences` is not rate limited and can take up to ~16 s.
**Status:** Locked in for MVP.

### D55 — Parse results are cached by sentence text with `CachingSentenceParser`, wired through `PaulouPipeline(parser_cache_dir=...)`
**Decision:** Added `stages/parsing/caching.py::CachingSentenceParser`, a wrapper that implements `SentenceParser` structurally, in the same pattern as `CachingTTSProvider` (D7); it is not registered (D12). Key: sha256 of `namespace|text`, where the namespace is the parser's registry key. One JSON file per sentence, written atomically; a corrupt entry is a miss; an empty parse is never stored. `PaulouPipeline` gained a `parser_cache_dir` argument (default None, behavior unchanged) that wraps the parser the same way `tts_cache_dir` wraps the TTS.
**Rationale:** D50 observed the same sentence chunked two different ways on two runs, and D52 measured `analyze_sentence` as the slowest step. Caching fixes both for repeat sentences, across requests and restarts. The Gemini call has no temperature set and its API could not be checked here, so lowering temperature is not a substitute. Placing it in `stages/parsing/` (not in `backend/`) keeps the CLI able to use it and keeps `core/` and `stages/` free of backend knowledge (D13).
**Tradeoff accepted:** This touches `pipeline.py`, which the backend brief otherwise avoided. A bad first chunking is now pinned for that sentence until the cache entry is deleted. Changing the parser prompt or model does not invalidate entries (clear `data/cache/parser`). The first run of a sentence is still non-deterministic. No eviction.
**Status:** Locked in. The CLI does not enable it yet; add a flag if wanted.

### D56 — Recordings keep the browser's native container; the backend converts to WAV with ffmpeg, without a format hint
**Decision:** The frontend records with `MediaRecorder` in whatever container the browser supports (preference order webm/opus, webm, mp4, ogg/opus) and uploads it as is. The backend (`backend/api/audio_convert.py::convert_to_wav`) decodes it with pydub/ffmpeg, letting ffmpeg detect the container, and re-exports WAV at the source sample rate and channel count; the recognizer already downmixes and resamples (`_wav2vec2_ctc_common.decode`), as for CLI input. Uploads under 300 ms, over 45 s or over 15 MB are rejected.
**Rationale:** Verified instead of assumed: headless Chromium with a fake microphone produced `audio/webm;codecs=opus`; `soundfile` fails on it ("Format not recognised"); pydub converts it to a 48 kHz mono WAV that `soundfile` reads. That recording is committed as `tests/fixtures/browser_recording.webm` and used by the tests. Not resampling in the backend keeps scores independent of the entry point (CLI vs web). ffmpeg is already a dependency (TTS clips).
**Tradeoff accepted:** Only Chromium was tested; Safari (`audio/mp4`) and Firefox (`audio/ogg`) should work because ffmpeg detects containers, but that is untested. Client-side PCM capture (AudioWorklet writing WAV) would remove the ffmpeg step and the codec question, but is more frontend code; deferred. Opus is lossy, and its effect on the recognizer's confidences versus lossless audio is not measured; relevant when `phone_stats` are computed from native corpus audio.
**Status:** Locked in for MVP.

### D57 — While calibration is placeholder, scores are hidden; `feedback_text` is shown unchanged with an explicit caveat
**Decision:** The API returns `calibrated=false` and every `score` null unless `PAULOU_PHONE_STATS_PATH` is set. The UI shows the ops and `feedback_text` as produced by `generate_feedback` (D41), plus a note that the overall wording ("good effort", "needs work") is a placeholder until scoring is calibrated, and a legend that does not rely on colour alone. Known limits are shown next to a result when their pattern appears (`frontend/src/hints.ts`): extra sounds that may be a liaison across chunks (D51), a dropped schwa counted as missing, an extra consonant after a nasal vowel (D47).
**Rationale:** D41's overview sentence and its good/close/needs-work sentences for `match` ops are derived from `accuracy_score`, which is meaningless under placeholder stats (D50); only the deletion, insertion and substitution sentences are purely structural. The brief asked for `feedback_text` to be displayed, so it is passed through unchanged and the caveat makes its status visible rather than hiding part of it.
**Tradeoff accepted:** The UI can still say "good effort" or "needs work" on the strength of placeholder numbers, which could mislead a user who ignores the note. Alternatives considered: return only the structural sentences until stats are real (needs a flag in `generate_feedback`), or build the wording in the backend from ops (splits stage 5f in two). The first is the likely follow-up if user testing shows the wording misleads.
**Status:** Open to revision: this reading of "use placeholder stats and show feedback_text" should be confirmed. Locked in only until real `phone_stats` exist (Roadmap MVP-blocking item 1).

### D58 — Frontend: Vite + React + TypeScript, same-origin `/api`, canonical-view visualization only
**Decision:** The frontend (`frontend/`) uses Vite, React 18 and TypeScript, tested with Vitest and Testing Library, plus one browser smoke script (`frontend/e2e/smoke.mjs`, Playwright core, fake microphone). In dev, Vite proxies `/api` to the backend; in Docker, nginx serves the build and proxies `/api`, so there is no CORS. Practice flow: submit sentence, loading screen, choose a chunk, listen (normal or slow), choose the whole chunk or one unit, record, see results. The visualization is the canonical view of D37 (view 1): the expected sounds in order, each marked match, substitution (with the heard sound), extra sound or missing, using a glyph and a word as well as colour. The audio-timeline view (D37 view 2) is not built, but `start_ms`/`end_ms` are already in the API. UI text is English, like `feedback_text`. The visual style follows the stated preference (pink-peach-purple glassmorphism).
**Rationale:** Vite/React keeps state manageable as the Practice UI grows toward the timeline view and progress screens. The canonical view needs only the ordered ops and shows every op type, including deletions, which have no audio span. Same-origin proxying avoids CORS and keeps `http://localhost` a secure context for the microphone.
**Tradeoff accepted:** A Node toolchain is now required for development. The timeline view, which would help learners see where an extra sound occurred, is deferred. `PronunciationUnit.syllables` and stress have no owning stage (Roadmap open question), so the Architecture Spec's "syllable breakdown + stress marking" is not shown; only IPA and phonemes are. English-only UI.
**Status:** Locked in for MVP.

### D59 — Whole-sentence practice is a target of `/attempts`; chunks and the sentence are tabs
**Decision:** `POST /api/attempts` accepts a third target, `whole_sentence=true`, besides `chunk_index` and `unit_id` (exactly one is required). The backend concatenates the units of every chunk in order and calls the unchanged `PaulouPipeline.score_attempt`. The response carries `whole_sentence: bool`. In the UI the chunks and a "Whole sentence" entry are real tabs (WAI-ARIA tablist, attached to their panel), with the sentence tab last and the first chunk selected by default; results of a sentence attempt are grouped by chunk.
**Rationale:** `score_attempt` already takes a flat list of units and `score_chunk` aligns one canonical sequence against one recording, so no pipeline change was needed. The earlier pill-shaped buttons looked like tags (the same `chip` style as the example sentences) and were not read as separate practice areas. Sentence last mirrors the learning path (parts, then the whole).
**Tradeoff accepted:** Not tested on a real long recording with the real model: pauses between chunks and decoder behaviour on 5-15 s of speech are unverified. A liaison across a chunk boundary is still shown as an extra sound (D51). Attempt results are cleared when the tab changes.
**Status:** Locked in for MVP; verify with real recordings.

### D60 — Pronunciation guide is static frontend content in its own top-level tab
**Decision:** A "Pronunciation guide" tab next to "Practice" (always visible, including on the start page). Its content (vowels, nasal vowels, semi-vowels, consonants, linking and rhythm, each with IPA, how to make the sound, spellings and examples) is plain data in `frontend/src/guideData.ts`. Both tabs stay mounted, so opening the guide does not lose a recording or a result. No audio examples yet.
**Rationale:** The guide needs no pipeline or backend; static data keeps it testable (a test checks that the whole French phoneme inventory is covered) and independent of D13/D14. Audio examples would need a new endpoint that synthesizes arbitrary words, which is a separate decision.
**Tradeoff accepted:** Content is written for standard Parisian French and in English only; it has not been reviewed by a phonetician or native speaker.
**Status:** Locked in for MVP; revisit with audio examples.

### D61 — Small shared `Tabs` UI component
**Decision:** One accessible `Tabs` component (`frontend/src/Tabs.tsx`: roles, roving tabindex, arrow/Home/End keys) is used for both the top-level tabs and the practice tabs. Panels are rendered by the caller.
**Rationale:** Two places need identical keyboard and ARIA behaviour; duplicating it risks drift. This is a UI helper, not a new backend abstraction layer, so it does not touch the module boundary rules.
**Status:** Locked in.

### D62 — Guide examples are read by the reference TTS on demand; the sounds themselves have no audio
**Decision:** Each example word in the pronunciation guide has a play button. It calls `GET /api/guide/audio?text=…`, which the backend answers with `PaulouPipeline.synthesize_text` (new thin method: `tts.synthesize(text, rate)[0]`), so the audio goes through the same TTS provider and disk cache as sentence audio (D7). The text is restricted to letters, spaces, apostrophes and hyphens, at most 40 characters. The isolated sounds (/i/, /y/, ...) get no button.
**Rationale:** Reading a word needs no new stage and no static audio files in the repo. TTS cannot pronounce a bare IPA symbol: the alternatives (a hand-picked carrier syllable, playing the three examples in a row, Azure SSML `<phoneme>` with an Azure key) were offered and the user chose examples only. The restriction keeps the endpoint from being an open text-to-speech proxy, since the backend port is published by Docker Compose (D53).
**Tradeoff accepted:** Needs the same network access as sentence preparation (edge-tts, D31); offline, the buttons show "audio unavailable". Not verified with the real voice: the sandbox that built it cannot reach edge-tts, so the buttons were tested only with a stub pipeline, and how each isolated word sounds is unchecked. Examples are read as single words, so a word like "y" or "eau" may be read oddly by the TTS.
**Status:** Locked in for MVP; revisit with isolated-sound audio if Azure becomes a provider in use.

### D63 — Learner result view replaces the phoneme strip: summary boxes plus per-word drill-down
**Decision:** After an attempt, the web UI shows, top to bottom:
- a counts-only score line, "x/y words correct · a/b sounds correct · n close";
- two boxes, "Needs fixing" first and "You did well" second, each with at most 2 items (far errors before close ones); an empty box is hidden and the other takes the full width;
- one chip per pronunciation unit (word, liaison group or elision group), marked correct / close / "N errors"; whole-sentence attempts group the chips by chunk;
- clicking a chip opens a card in place with that unit's sound-by-sound track changes, its own "Needs fixing" and "Already good" boxes, "Hear the model" (the unit's reference TTS clip) and "Hear yourself" (the learner's own recording, cut to that unit, D65). The first unit with a problem opens by itself.

Track changes keep the expected sounds as the spine and give each op kind its own colour and shape, so the kind is readable without colour: correct = plain teal; close = yellow highlight on the lower half with the heard sound above; replaced = orange-red highlight with a wavy underline and the heard sound above; missing = purple dashed frame with a strike-through; extra = blue "+x" pill above a ‸ caret between two expected sounds (consecutive extras merged into one pill). `Results.tsx` and `PhonemeStrip.tsx` are removed; the new view is `LearnerResults.tsx`, `TrackChanges.tsx`, `HearYourself.tsx`, with the logic in `learnerModel.ts` (pure functions) and the wording in `learnerText.tsx` (D66).
**Rationale:** The phoneme strip showed every op but did not say what to fix first. Showing a short prioritised summary, then letting the learner open one word at a time, keeps the first screen short while keeping the full detail one click away. Praise is concrete (a hard sound done right, an all-correct word, a list of correct sounds) so it carries information; there is deliberately no comparison with earlier attempts.
**Alternatives considered:** Keep the strip and add text under it (rejected: no prioritisation). Show numeric scores (rejected: D57, scores are not calibrated). A detailed expert/debug panel (edit-distance matrix, costs) was left out of the learner UI.
**Tradeoff accepted:**
- The "hard sounds" used for praise (ʁ y ø œ ɔ̃ ɑ̃ ɛ̃ œ̃ ʒ ɥ, `learnerData.ts`) are an assumption, not measured.
- The audio-timeline view (D37 view 2) is still not built; this view is canonical-order only.
- No dark mode for the new view.
**Status:** Locked in for MVP. Resolves the Roadmap's open "color-coded visualization" item for the canonical view.

### D64 — Close vs far substitutions decided by a short confusion table in the backend
**Decision:** `stages/speech_assessment/phone_similarity.py::near_reasons(target, produced)` is a pure function that looks up the (target, produced) pair in `CONFUSION_REASONS`, a hand-written, directional table of close French confusions, each with its reason codes (primary first: `missing_nasality`, `not_rounded`, `too_open`, `wrong_place`, `extra_voicing`…). A pair in the table is close (`S_near`); any other pair, a vowel against a consonant, or an unknown phone is far (`S`). Inputs are normalised first (Unicode NFD; ASCII `g` → `ɡ` U+0261). `backend/api/mappers.py::classify_op` turns each op into `kind` (`M` / `S_near` / `S` / `D` / `I`) and `near_reasons`, both added to the op DTO; the frontend only maps codes to sentences (D66). `confidence` stays out of the API (D14, D54).
**Rationale:** "Close" is a teaching judgment: the learner is one fix away. An explicit list makes each judgment visible and fixable on its own line. Deciding it in the backend keeps it tested in pytest and keeps the display components free of phonetics.
**Alternatives considered:**
- A feature-distance formula (vowels: height, backness, rounding, nasality; consonants: place, manner, voicing; close under a threshold). It was the first implementation and was replaced before release: its weights and thresholds had no source, and it called 57 of 120 vowel pairs close, including i→a, while calling ʁ→r far.
- Computing it in the frontend (rejected: the display must not do phonetics).
- Listing every pair exhaustively (rejected for MVP: a short list with "far" as default covers the cases that matter).
**Tradeoff accepted:**
- The table is not validated on learner data, and is missing pairs that may be common (ʁ→ɣ, i/e, u/o, b/v…); missing pairs count as far.
- Common but distant confusions (ʁ→l, ʁ→ɡ: place and manner both differ) are left out on purpose, so they show as far without an explanation; explaining them needs a third level ("common but not close") post-MVP.
- `S_near` is still shown in the UI as "close", which matches this table only because the distant pairs were removed.
**Status:** Locked in for MVP; extend and validate post-MVP (Roadmap).

### D65 — "Hear yourself" is cut in the browser with Web Audio
**Decision:** The frontend keeps the recorded blob, decodes it with `AudioContext.decodeAudioData`, and plays the slice from the unit's earliest to latest op timestamp, padded by 80 ms each side, through an `AudioBufferSourceNode`. A shared `audioFocus.ts` makes sure only one clip (model or own voice) plays at a time. The button is disabled when none of the unit's ops has a time (all deletions).
**Rationale:** Seeking an `<audio>` element on a MediaRecorder webm file is unreliable (no seek index), and sending the recording back to the server to cut it would add a round trip for audio the browser already has.
**Tradeoff accepted:** Depends on the recognizer timestamps (D37) lining up with the uploaded audio; verified only with the stub pipeline, not with the real model, and not in Safari or Firefox.
**Status:** Locked in for MVP.

### D66 — Feedback sentences are generated in the frontend, in English, from the ops
**Decision:** All learner-facing sentences in the result view ("/ɔ̃/ is close, heard as /o/: missing nasality", praise items, hints) are built in `frontend/src/learnerText.tsx` from op kinds and reason codes; every UI string of that view lives in that one file. The backend `feedback_text` (D41) stays in the API response but this view does not display it.
**Rationale:** The wording needs context the backend sentence does not have (which word, what to fix first, what was done well), and keeping all strings in one file makes a later rewrite or translation easy.
**Tradeoff accepted:** Partly supersedes D57: the "placeholder wording" note next to `feedback_text` was removed because that text is no longer shown. Two sources of feedback text now exist (backend `feedback_text`, frontend `learnerText.tsx`) until `feedback_text` is removed or reused.
**Status:** Locked in for MVP.

### D67 — [REVERSAL of D27] Rule-based chunker replaces the Gemini sentence parser as the default
**Decision:** The default sentence parser becomes a deterministic, rule-based chunker. Order of work: normalize the text (D68), tag POS with spaCy (D26), compute liaison and elision decisions over the WHOLE sentence, then cut chunks. Chunking heuristic: a function word (determiner, preposition, clitic pronoun) joins the content word after it; cut at punctuation, and after a content word once the group is long enough; cap the group length. Hard rule: a chunk boundary never falls inside a liaison or an elision. `GeminiSentenceParser` stays registered as an alternative (D12) but is no longer the default, so no API key is needed.

Implementation: `stages/parsing/rule_chunker.py` (pure `chunk_tokens`) + `stages/parsing/rule_based_parser.py` (`RuleBasedSentenceParser`, registered `("parser", "rule_based")`; chunk texts are cut out of the input string). The sentence is split at punctuation first, and liaison decisions are computed per punctuation segment (no liaison across punctuation); elision is read from the spelling (a word ending in `'`). Each segment is then cut in one left-to-right pass, deciding each gap between two words:
- Hard rules — no cut: inside an obligatory liaison; inside an optional liaison in /z/, /t/ or /n/; after an elided word; across a hyphen; after a word that leans forward (DET, ADP, CCONJ, SCONJ, AUX, ne/n', a pronoun before a verb/pronoun/ne, an adverb before an adjective/adverb).
- Soft rules — cut at a strong boundary (before a preposition, conjunction or ne/n'; noun/adjective → verb, pronoun or adverb) once the group has ≥ 3 estimated syllables; at a weak boundary (before a determiner; a numeral after a verb; verb → adverb) once ≥ 5; never before de/d'/du/des after a noun.
- Cap — cut at any allowed gap if the next word would take the group past 10 syllables.
- A last group of a segment under 3 syllables is merged into the previous one if the result stays ≤ 10.
Syllables are estimated from the spelling (vowel-letter groups, minus a final mute e or a verb's "-ent"). The rule-based parser is not wrapped in the parse cache (D55): it is deterministic, and a cache would keep stale chunks after a rule change.
**Rationale:**
- Gemini gives different chunks for the same sentence on different runs (D50); the parse cache (D55) only hides this for repeated sentences.
- Gemini sometimes cuts a chunk inside a liaison (D51), which makes a correct liaison show as an extra sound.
- The Gemini call dominates sentence preparation (`analyze_sentence` 2.6-13.4 s median, D52). With the rule-based parser, Khanh measured about 5 s for the first sentence and about 1 s for the following ones, long sentences included (2026-11-09).
- An API key makes local setup harder for collaborators and adds a secret to a public deployment.
**Alternatives considered:** Keep Gemini with temperature 0 and the cache (rejected: still slow on first use, still needs a key, still free to cut inside a liaison). An ML prosodic-phrasing model (rejected for MVP: heavier, nothing ready for French found).
**Tradeoff accepted:**
- Heuristic groups follow syntax, not real prosody, so they match D2's "groupe rythmique" only approximately.
- No regression set: the chunker is checked by hand on about 20 sentences, and the thresholds (3/5/10 syllables) and the strong/weak classes were tuned on them, so a rule that fixes one case may break another.
- The rules are local: each cut is decided from the two words around the gap (their POS) plus the running group length. They cannot see where a phrase starts or ends, so they miss:
  - a noun phrase ending in an adjective: "de la mobilisation sociale | du cinq novembre" (the "no cut before de/du after a noun" exception only checks the word just before);
  - multiword prepositions: "rencontrés lors | de la mobilisation" ("lors" tagged ADV, then ADV → ADP counts as a strong boundary);
  - correlative constructions ("trop … pour", "si … que"): "C'est trop de mépris | pour rester chez soi" is acceptable here only by chance;
  - coordination: "lycéens et étudiants" stays together only because of the optional liaison "lycéens‿et".
- One greedy pass with no lookahead: two strong boundaries in a row can leave a one-word group, e.g. "A l'appel d'une intersyndicale | associée | aux mouvements lycéens et étudiants," (the participle is cut off from its complement). The tail merge only fixes the last group of a segment.
- Every punctuation mark ends a segment, including quotation marks, which are not prosodic breaks. spaCy may tag "«" as PROPN; it then counts as a word, so a liaison across it ("aux « amis »") is never considered.
- Optional liaisons in /ʁ/, /p/, /v/ ("promener‿au") do NOT block a cut — a narrowing of the "never inside a liaison" rule, because the rule engine allows them broadly and they are rare in speech; a learner who makes one at a cut gets an extra sound.
- Depends on `fr_core_news_sm` tags; mistags move cuts ("quarante" as PRON in "sept heures | quarante-cinq", "habite" as ADJ, "lors" as ADV, "portraits" as ADJ at the start of a sentence without a determiner).
- Each chunk is still re-tagged on its own by `analyze_chunk`; on the hand-test set the chunk-level and sentence-level obligatory liaisons agreed. D51 (liaison across chunks) cannot happen any more: `analyze_chunk` never sees two chunks together, and the hard rule keeps liaisons inside one chunk.
**Status:** Implemented (2026-11-07; hand-checked, no regression set). Possible later directions in the MVP handoff ("Rule-based parser — later directions").

### D68 — Text normalization before parsing; the learner practises the normalized text
**Decision:** A pure normalization step runs before chunking: apostrophe variants (’ ‘ ʼ ´ `) become `'` (this fixes elision detection, which only recognizes U+0027); numbers are written out with `num2words` (`lang="fr"`); a few hand-written rules cover times ("14 h") and common abbreviations (M., Mme, etc.). The normalized sentence is what the UI shows and what the learner practises.

Implementation: `stages/parsing/text_normalization.py::normalize_for_speech`, called in `PaulouPipeline.analyze_sentence`, so it applies to any parser; `Sentence.text` (shown by the UI) is the normalized text. Rules, most specific first: apostrophes, abbreviations (M., MM., Mme, Mmes, Mlle, Mlles, Dr, Pr, n°, etc.), times ("14 h", "14h30"), ordinals ("1er", "1re", "2e", "3ème"), percentages, decimals ("3,5"), grouped thousands ("10 000"), remaining integers. "un" becomes "une" in times and before a short list of feminine nouns (`_FEMININE_NOUNS`). `analyze_chunk` drops tokens with no letter or digit (spaCy splits "quarante-cinq" into "quarante", "-", "cinq" and may tag "-" as a word).
**Rationale:** The liaison rules, elision lookup and G2P all work on written words; "21 ans" must reach them as "vingt et un ans" for the liaison in "vingt‿et" / "un‿an" to be considered at all. The learner has to see what they are expected to say.
**Alternatives considered:** `spokenform` (Apache-2.0, covers dates, times, currencies and abbreviations for French) — not chosen for now: alpha status (0.4.5, Sept 2026), one maintainer, extra unrelated dependencies; revisit if the hand-written rules prove too thin. Letting espeak normalize numbers inside G2P (rejected: the liaison engine and unit assembly would never see the words).
**Tradeoff accepted:** Coverage is partial (dates, currencies, ordinals in context, rare abbreviations, units, Roman numerals); the gender of "un" is only fixed for the listed nouns ("21 pommes" is fine, an unlisted feminine noun is not); checked by hand on a few inputs only.
**Status:** Implemented (2026-11-07); showing the normalized text confirmed by Khanh (2026-11-09). Checked with the real G2P and edge-tts on "J’ai 21 ans." and "Il est 14 h.".

### D69 — Kokoro-82M is the MVP TTS, run locally, with word timings computed from its predicted durations
**Decision:** `KokoroTTSProvider` (registry key `kokoro`, D31 pattern) runs Kokoro-82M (Apache-2.0, CPU, one French voice `ff_siwis`) and is the default TTS for MVP since 2026-12-04 (`PipelineConfig.tts = "kokoro"`); `edge_tts` and `azure_neural` stay registered as alternatives. The `kokoro` package (0.9.4; the 0.7.16 named in the first draft of this entry was outdated) returns word timestamps only for English, but returns per-symbol predicted durations (`pred_dur`) for every language; word timings are computed from those.

Implementation:
- `stages/tts/kokoro_timing.py` (pure): `word_timings_from_durations(text, phonemes, durations, vocab, offset_ms)`. Characters missing from `KModel.vocab` are dropped (as the model does); `pred_dur[0]` is the start token; one frame = 25 ms; the i-th whitespace token of the text goes with the i-th phoneme token; any count mismatch raises ValueError (same strict policy as `locate_spans`). A space between two words is split in half between them (as kokoro does for English), so consecutive windows touch; a space next to punctuation, and the punctuation itself, is a pause and belongs to no word. `offset_ms` = 0.
- `stages/tts/kokoro_tts.py`: uses `KPipeline(lang_code="f")` only for its G2P (misaki `EspeakG2P("fr-fr")`) and `load_voice`, and calls `KModel` directly with `return_output=True` to get `pred_dur` (`KPipeline.__call__` gives no timings for French). Lazy loading, one lock around inference, MP3 output (64 kb/s) via pydub. A phoneme string over the model context (510 symbols) raises instead of being truncated. `warm_up()` loads the model and runs one short synthesis; the backend calls it at startup (`PaulouPipeline.warm_up_tts`, around the TTS cache) before reporting ready; a failure there is logged, not fatal.
- `backend/requirements-kokoro.txt` (pinned `kokoro==0.9.4`, `misaki[en]==0.9.4`), installed by `Dockerfile.backend`; the model and voice are downloaded into the `hf-cache` volume (`HF_HOME=/models`) on the first start.
**Rationale:** edge-tts is an unofficial protocol that can break or block (D31, D49), and the server calls it from one IP for every user; a local model removes that network dependency and gives the same audio for the same sentence. edge-tts's own word timings were never better established: D49's 15-70 ms figure was measured with the same wav2vec2 method found unreliable below.
**Alternatives considered:**
- Keep edge-tts as the default (rejected: its timings are no better established, and it keeps the network dependency and the blocking risk).
- Piper (rejected: no documented way to get word timings; the maintained `piper1-gpl` is GPL, which may conflict with FSL, D18). Azure (rejected: needs a key, D31).
- Verify the word windows against a forced aligner (e.g. Montreal Forced Aligner) or hand-labelled boundaries before choosing (deferred post-MVP: real work for a small, unmeasured gain).
**Tradeoff accepted:**
- The accuracy of the word windows was NOT established. The local check (Khanh, 2026-11-13, 12 sentences) showed that every sentence synthesizes, that frames are exactly 25 ms, and that misaki's French G2P keeps one phoneme word per text word (also on liaison, elision, hyphens, « »); espeak writes a liaison consonant at the end of the first word ("lez ɑ̃fˈɑ̃z"), so it falls in that word's window. It could not measure alignment: wav2vec2's CTC peak positions sit inside the phones and it misses short phones at word edges (which shrinks a unit's window), and the check's "GAP" metric mostly counted the empty space frames between Kokoro's windows (fixed since by splitting the spaces). Unit and chunk clips may be cut a few tens of ms early or late, with no measured bound; checked by ear only (`pipeline_cli reference "..." --out-dir ...`). The check script (`experiments/runners/kokoro_check.py`) was removed for that reason.
- kokoro's own English timestamps shift windows 3 frames (75 ms) earlier, marked "TODO" in its source; here `timing_offset_ms` stays 0.
- Synthesis takes about 1-3 s per sentence on Khanh's machine after a ~43 s first load (download included); slower on 2 vCPU (re-measure, Roadmap "MVP — next work" item 4). One synthesis at a time (lock). The slow pass made the first "Listen slowly" wait; see D72.
- One French voice, graded B- by its authors, trained on under 11 h of data.
- kokoro 0.9.4 and misaki 0.9.4 require Python < 3.13 (the backend image uses 3.11); a setup on 3.13 must switch `PipelineConfig.tts` to `edge_tts`. misaki uses its own bundled espeak-ng (espeakng-loader), separate from the system espeak-ng the G2P stage calls. The Docker image with Kokoro was not built in the sandbox (no access to the kokoro/misaki 0.9.4 packages there).
**Status:** Locked in for MVP and implemented (Khanh, 2026-12-04). Revisit the timings with a forced aligner post-MVP.

### D70 — MVP priorities: technical readiness first; quality heuristics accepted without a regression set; calibration moved post-MVP
**Decision:** For MVP, work goes first to response time, ease of local setup and deployability; answer quality (chunking, liaison, schwa, normalization) uses the lightest workable rule and is checked by hand on a few examples. Two release targets: (1) a public link that opens the app with nothing to install (HTTPS is required for the microphone; rate limiting; latency re-measured on the target hardware, e.g. 2 vCPU, before choosing a host); (2) `git clone` + `docker compose up` for collaborators, with Lexique400 and models downloaded automatically and no API key. Native-corpus calibration (`phone_stats`, D11/D24) moves to post-MVP. The startup warm-up already exists (`backend/api/dependencies.py::warm_up()`, D52).
**Rationale:** Calibration changes nothing the learner sees: scores are hidden (D57) and the result view uses op kinds and counts only (D63). The quality items need a labelled test set to be judged properly; building one is real work that does not block a first release.
**Alternatives considered:** Build a golden regression set (sentences with expected chunks, units, liaisons and phonemes) before any rule change (deferred to post-MVP, see Roadmap). Keep calibration MVP-blocking (rejected: no visible effect).
**Tradeoff accepted:** Rule changes made without a regression set may fix one case and break another unnoticed. The backend keeps filling placeholder statistics internally (D50) so that `calibrate_score` does not fail; removing them, and the always-null `score` fields of the API, goes with the calibration work post-MVP. Free Docker hosting is limited (e.g. Hugging Face Spaces now requires a paid plan to create a Docker Space; free CPU hardware sleeps after about 48 h idle). [Update 2026-12-21: confirmed when creating the Space; a PRO subscription was taken, see D75.]
**Status:** Locked in for MVP. Supersedes the Roadmap's "Native-corpus calibration" MVP-blocking item and build-order step 7.

### D71 — Per-client rate limits on the TTS-backed endpoints and on scoring
**Decision:** The backend limits requests per client IP with an in-memory sliding window (`backend/api/rate_limit.py::SlidingWindowLimiter`, applied as a FastAPI dependency `rate_limit(bucket)` in `backend/api/dependencies.py`). Two buckets, each with a per-minute and a per-hour limit:
- "tts": `POST /api/sentences` and `GET /api/guide/audio` (D62) — every request that can make the server call the TTS service — 20 per minute, 200 per hour;
- "attempt": `POST /api/attempts` — 30 per minute, 300 per hour.
Every request to a limited endpoint counts, including one answered from a cache or rejected as invalid. Reference clips (`GET /api/sentences/{id}/audio`) are not limited. Over a limit the backend answers 429 with code `rate_limited` and a `Retry-After` header; the body does not say which limit was hit. Limits come from `Settings` (`PAULOU_TTS_LIMIT_PER_MINUTE`, `PAULOU_TTS_LIMIT_PER_HOUR`, `PAULOU_ATTEMPT_LIMIT_PER_MINUTE`, `PAULOU_ATTEMPT_LIMIT_PER_HOUR`; 0 turns a limit off). The client key is the peer IP; with `PAULOU_TRUST_FORWARDED_FOR=1` it is the rightmost X-Forwarded-For address (the one appended by our own proxy), and the frontend nginx now sets that header. The frontend shows one friendly message for any 429, whichever endpoint (`SERVER_BUSY_MESSAGE` in `frontend/src/api.ts`): "Paulou is a little busy right now. Take a short breather and try again in a moment."
**Rationale:**
- The server calls edge-tts, an unofficial protocol (D31, D49), from one IP for every user: one client sending hundreds of sentences could get that IP blocked, and every user would lose TTS. The guide audio endpoint reaches the same service, so it shares the same count.
- Scoring is the most CPU per request (wav2vec2 decode). Decodes already run one at a time (`decode_lock`, D52); the per-client limit stops one client from filling that queue.
- The MVP's first release target is a public link (D70), so the endpoints will be reachable by anyone.
- Limits sized from practice pace: a sentence attempt takes at least about 6-10 s (record, wait, read), word or chunk drilling up to about 15 per minute; 30 per minute leaves twice that, and 300 per hour is a very dense hour. 20 sentences per minute is far above what a learner types.
- One message for every 429, with no number in it: the learner does not need to know which limit exists, and "the server is busy" is true from their side.
**Alternatives considered:**
- `slowapi` or another library (not chosen: one more dependency for about 60 lines of code; the limiter is easy to test with a fake clock).
- Not counting requests answered from a cache (rejected for now: needs the limit check after the cache lookup, inside each endpoint; counting everything is simpler and still far above normal use).
- Limiting reference clips too (rejected: they belong to an already-counted sentence; each prepared sentence makes at most one extra TTS call, for the slow speed).
- A global cap on concurrent scoring across all clients (deferred: decodes are already serialized by `decode_lock`; whether a queue limit or a timeout is needed depends on the latency re-measure on 2 vCPU, Roadmap "MVP — next work" item 4).
- Leftmost X-Forwarded-For (rejected: written by the client, can be forged).
**Tradeoff accepted:**
- In memory, one process: counts reset on restart, and several workers would each keep their own counts (fine for the single-process MVP deployment, D53).
- Per IP: users behind one NAT (a school, a company) share a count; a client with many IPs is not stopped. Without `PAULOU_TRUST_FORWARDED_FOR`, every user behind the frontend nginx shares ONE count, which is fine for local `docker compose` (one user) but wrong for a public deployment. The public deployment must set it and must not expose the backend port directly (`docker-compose.yml` still publishes 8000 for local use). If another proxy sits in front of nginx (e.g. the host's HTTPS proxy), the rightmost address is that proxy's: the setting then needs revisiting with the chosen host.
- Thresholds are a first guess, not measured on real use; adjust after the first public release.
- Guide audio is played through an `<audio>` element, so a 429 there only shows the existing "Audio unavailable" state, not the busy message.
**Status:** Implemented (2026-11-11). Implements the rate-limit part of D69. Since Kokoro became the default TTS (D69, 2026-12-04), the "tts" bucket mainly protects the server's CPU (Kokoro takes about 1-3 s per sentence) rather than edge-tts's IP; the limits are unchanged. The background slow pass (D72) is not counted.

### D72 — The slow reference pass is synthesized in the background right after a sentence is prepared
**Decision:** After `POST /api/sentences` has prepared a sentence (analysis plus the normal-speed reference pass, as before), the backend queues the slow pass (rate 0.7, D6) as a background job and returns at once; the learner's first "Listen slowly" usually finds it ready. Jobs run on one worker (`AppState.background`, a `ThreadPoolExecutor(max_workers=1)`), so they queue up instead of running several TTS passes at once. `PreparedSentence.reference` now holds one lock per speed: while the slow pass is being made, the normal pass and its clips are served at once, and a "Listen slowly" click that comes before the job finishes waits for that same job (one synthesis per speed). A background failure is only logged; nothing is stored, so the first click tries again and reports the error as before. The background job is not counted by the rate limit (D71): it is not a request. `PAULOU_PRECOMPUTE_SLOW=0` (`Settings.precompute_slow`) restores the old behaviour (slow pass made on first request only).
**Rationale:** With Kokoro (D69) the slow pass is a local synthesis of the whole sentence, a few seconds on CPU (longer than the normal pass, since the audio is ~1.4 times longer), and a clip of any chunk or unit needs the whole pass (one full-sentence pass per speed, D5). Made on first request, as with edge-tts, the first "Listen slowly" on any sentence or chunk left the learner waiting (observed by Khanh, 2026-12-04); edge-tts hid this because Microsoft's servers synthesize in well under a second.
**Alternatives considered:**
- Synthesize the slow pass inside `POST /api/sentences`, before answering (rejected: adds a few seconds to every sentence's preparation, even for learners who never use the slow speed).
- Time-stretch the normal pass (e.g. ffmpeg `atempo`) instead of a second synthesis (rejected: instant and exact timings, but every sound is stretched evenly, unlike real slow speech, which mostly lengthens vowels; it would reverse D6).
- Keep making it on first request (rejected: the wait above).
**Tradeoff accepted:**
- While a background slow pass runs, the TTS is busy (one synthesis at a time, D69): a sentence prepared in those seconds, by the same learner or another, waits for it. Re-measure on 2 vCPU (Roadmap "MVP — next work", latency item).
- A slow pass is synthesized for every new sentence, used or not: more CPU per sentence than before.
- A "Listen slowly" click during the job still waits, for the rest of the job only. Checked by Khanh in Docker (2026-12-10): clicking right after preparation still shows "Loading…" on every sentence, short for short sentences and longer for long ones (Kokoro's synthesis time grows with the audio length), and noticeably shorter than before this change. Accepted for MVP.
- Making the Kokoro model itself faster on CPU (e.g. an ONNX or quantized build), which would shorten every wait, is deferred post-MVP: it changes how the model runs and needs its audio quality checked again.
**Status:** Implemented and kept for MVP (Khanh, 2026-12-10). Changes when the slow pass of D6 is made; the slow pass itself (Kokoro at rate 0.7) is unchanged. Re-check the wait on the target hardware (2 vCPU, Roadmap "MVP — next work" latency item).

### D73 — Lexique400 is downloaded by the backend at startup when missing (Docker only)
**Decision:** When `PAULOU_LEXIQUE_AUTO_DOWNLOAD=1`, `build_pipeline` calls `backend/api/lexique_download.py::ensure_lexique400(path, url)` before loading the lexicon. If the file at `PAULOU_LEXIQUE_PATH` exists, it is used as is. Otherwise `Lexique400.tsv` is fetched directly (not the zip) from `PAULOU_LEXIQUE_URL`, default `https://lexique.org/databases/Lexique400/Lexique400.tsv`. The fetch uses stdlib `urllib` (no new dependency) and writes to `<name>.part` next to the target. The header is checked for `1_Mot` and `3_Phono_IPA`, the two columns `load_lexique400` reads, and the file is then renamed into place. On any failure the partial file is removed and startup stops with a `RuntimeError` naming the URL, the cause, and what to do. `docker-compose.yml` sets the variable, so the file lands in the mounted `./data` folder once. Local setups keep it off and get the old "Lexique400 not found" error, which now names the setting.
**Rationale:** D70's second release target is `git clone` + `docker compose up` with nothing to download by hand. The 33 MB file is git-ignored (D30) and kept out of the image, so it has to come from somewhere at runtime. A download in Python is testable with a fake fetch, and it sits next to the code that reads the file.
**Alternatives considered:**
- Download during `docker build` and bake the file into the image (rejected: a 33 MB layer rebuilt whenever the step's cache is invalidated, and a build that needs lexique.org to be up).
- An entrypoint shell script with curl (rejected: not testable in pytest, and it duplicates the "where is the file" logic in a second language).
- Download the zip (`Lexique400.zip`, 49 MB) and extract the TSV (rejected: the TSV is published on its own, and the zip is larger. The zip was updated in May 2026 and the TSV in February 2026, so they may differ, which was not checked).
- Pin a SHA-256 (rejected for now: a new upstream release would break every first start; the header check catches the likely failures, an error page or a moved file).
**Tradeoff accepted:**
- The download happens before uvicorn accepts connections, so `/api/health` is unreachable meanwhile and the UI shows "Connecting to the server…" for the length of a 33 MB download. The download is not retried in-process; `restart: unless-stopped` restarts the container after a failure.
- The content is only checked by its header: a truncated file with a correct header would be accepted. It would then load with fewer words, and the missing words would fall back to eSpeak.
- First starts depend on lexique.org being reachable; `PAULOU_LEXIQUE_URL` allows a mirror.
- Lexique 4 is distributed under CC BY-SA 4.0 according to a third-party mirror's copy of its README; the license was not checked on lexique.org itself. Fetching it at runtime does not redistribute it.
- The tests use a fake fetch only; the real download from lexique.org was checked by hand in Docker (Khanh, 2026-12-16).
**Status:** Implemented (2026-12-15); checked in Docker by Khanh (2026-12-16). Resolves Roadmap "MVP — next work" item 3.

### D74 — Latency on 2 cores is acceptable for MVP: no global scoring queue limit; the warm-up also analyses one sentence
**Decision:** Measured end to end through the HTTP API with `experiments/runners/benchmark_http.py` and `docker-compose.bench.yml`. The backend was pinned to 2 cores with 2 torch threads and 4 GB, on Khanh's laptop (2026-12-17); results are in `experiments/results/latency_http/RESULTS.md`. Two consequences:
1. **No global queue limit or timeout on scoring for MVP.** The question was left open in D71. Decodes stay serialized by `decode_lock` with no cap; the per-client limits of D71 stay as they are.
2. **The startup warm-up analyses one sentence** (`WARM_UP_SENTENCE`, in `AppState.warm_up` after the TTS warm-up, before `ready`; a failure is logged, not fatal). spaCy, the G2P and num2words load lazily on the first analysis, so the first sentence after startup took 8.75 s instead of ~2.5 s.
**Rationale:**
- Preparation takes 2-5.3 s (it grows with length) and scoring takes 0.44 s per chunk and 0.78 s per whole sentence (median). Both are within what the UI's loading states already cover (D52).
- With 4 clients scoring at the same instant, the worst wait was 5.5 s. Expected early traffic is a handful of learners, and a 4-way collision within one second is rare at that scale. A queue cap would turn those rare waits into errors.
- The first-sentence cost is paid by the first learner after every restart. On a host that sleeps when idle, that is the first learner of every session, and moving the cost to startup is free.
**Alternatives considered:**
- A queue cap, e.g. 503 "busy" when more than N decodes wait (deferred: no evidence it is needed; revisit with real traffic).
- A request timeout on scoring (deferred, same reason).
- A second worker process (rejected: one model in memory per process; the rate limiter and the sentence store are per process, D53/D71).
**Tradeoff accepted:**
- Measured on a laptop, not on a cloud vCPU. A shared vCPU may be slower than a pinned laptop core, so re-run the benchmark once on the chosen host.
- Memory use was not measured.
- A sentence prepared while another sentence's slow pass runs takes about twice as long (~5 s), and "Listen slowly" right after preparation can wait up to 8 s on long sentences. Both come from D69/D72 (one synthesis at a time) and are accepted.
- The analysis warm-up adds a few seconds before `ready`. Re-measured by Khanh after the change (2026-12-17): the first sentence takes 1.77 s instead of 8.75 s; the other series are unchanged within noise.
**Status:** Draft (2026-12-17). The warm-up change is implemented and confirmed by the re-measure. Closes the measurement part of Roadmap "MVP — next work" item 4; the host is chosen in D75.

### D75 — The public MVP runs as a Hugging Face Docker Space: one container, models baked into the image
**Decision:** The first public deployment is a Hugging Face Space (Docker SDK) on CPU Basic (2 vCPU, 16 GB). It has its own image, `space/Dockerfile`, separate from the local `docker-compose.yml`:
- **One container, one process.** A Space exposes one port (7860), so a Node stage builds the frontend, and the backend serves the build itself. When `PAULOU_STATIC_DIR` is set, `create_app` mounts it at `/` with FastAPI `StaticFiles`, after the `/api` routers. With docker compose the setting stays unset and nginx serves the frontend as before.
- **Everything fetched at build time.** `python -m backend.api.prefetch` runs `build_pipeline` (which downloads Lexique400 through D73) and then the three startup warm-up steps: one decode, the Kokoro warm-up, and one analysis. The wav2vec2 recognizer, Kokoro and its voice end up in the image's Hugging Face cache. Unlike the runtime warm-up, any failure fails the build.
- **Runtime settings in the image:** the container runs as UID 1000 (required by Spaces); `PAULOU_TRUST_FORWARDED_FOR=1` (the Space proxy is the only peer); `OMP_NUM_THREADS` and `MKL_NUM_THREADS` are 2; the TTS cache goes in `/tmp`. Every `PAULOU_*` value can be overridden with a Space variable.
- **Deployment:** `space/sync_to_space.py` copies `core/`, `stages/`, `backend/`, `pipeline.py` and `frontend/` (without `node_modules`, `dist`, `e2e` or caches), plus `space/Dockerfile` and `space/README.md` (the Space metadata), into a local clone of the Space repo. Committing and pushing is done by hand. Steps and checks are in `space/DEPLOY.md`.
**Rationale:**
- D70's first release target is a public HTTPS link with nothing to install. A Space gives an `*.hf.space` HTTPS address with no domain and no server to manage.
- CPU Basic is the hardware D74 measured (2 cores: preparation 2-5.5 s, scoring ≤ 0.8 s median). Its cost is fixed. Since mid-2026, a free account can create only Static Spaces and up to two Gradio Spaces on ZeroGPU; a Docker Space on CPU Basic needs a PRO subscription ($9 a month), and the hardware itself has no hourly charge. Khanh chose PRO on 2026-12-21. If more speed is needed, CPU Upgrade (8 vCPU) is the next step, at about $22 a month at most; a single Space never scales out, so the bill cannot grow with traffic.
- A Space has no persistent disk unless paid for, and CPU Basic sleeps after 48 h idle. Runtime downloads (about 1.5 GB of models plus 33 MB of Lexique) would happen again on every wake-up and depend on lexique.org and the Hub being up at that moment. Baked in, a wake-up only loads from disk.
- Serving the static files from FastAPI avoids running nginx and uvicorn under a process supervisor in one container.
**Alternatives considered:**
- A VPS (e.g. Hetzner CPX22, 2 vCPU / 4 GB, about €19.49 a month excluding VAT since the June 2026 price increase) running the existing docker compose plus Caddy for HTTPS (not chosen for MVP: more expensive, needs a domain and server upkeep).
- nginx and uvicorn in one container with a start script (rejected: two processes to supervise for no gain at this traffic).
- Downloading the models at runtime into a paid persistent storage (rejected: billed even when the Space is not running).
- Pushing the whole repository to the Space (rejected: the Space only needs the app, and test fixtures and data would bloat it).
- Staying free with a Gradio Space on ZeroGPU, with an empty GPU function and all work on CPU (rejected: ZeroGPU only supports the Gradio SDK and is meant for GPU inference. It would mean rewriting how the FastAPI + React app is served, the CPU share is unknown, and it uses the platform against its purpose).
**Tradeoff accepted:**
- The image is large (torch, about 1.5 GB of models), and a rebuild downloads everything again; the first build takes a while.
- Fresh builds are exposed to new upstream releases. The first Space build (2026-12-21) failed because torch was unpinned and torch 2.16.0 has no `torch.jit.script`, which `spacy-curated-transformers` (pulled in by `misaki[en]`) uses at import. Both Dockerfiles now apply `backend/constraints.txt`: torch 2.15.0, transformers 5.26.0 and spacy 3.8.18, the versions in Khanh's working local image. Other packages still float within the lower bounds of `requirements*.txt` until a lock file exists (Roadmap "Packaging").
- `PAULOU_TRUST_FORWARDED_FOR=1` assumes the rightmost X-Forwarded-For address is the learner's, as appended by the Space proxy. Checked by Khanh on the live Space (2026-12-23), with a temporary limit of 2 sentences per minute: the laptop's third sentence was refused, and a phone on mobile data prepared one in the same minute. So each client has its own count (D71). If Hugging Face changes its proxy chain, re-run the check in `space/DEPLOY.md`.
- uvicorn serves the static files without the long-lived cache headers nginx could add; the bundle is small.
- After 48 h without visitors, the next visitor waits for the container to start and load the models (about the startup time measured locally).
- The image was not built in the sandbox: Docker Hub cannot be reached from there. Only the Python parts are tested (static mount, prefetch, sync).
- Recordings are not stored (`POST /attempts` scores them in memory), as the Space README says; this must stay true if logging changes.
**Status:** Draft (2026-12-17); PRO chosen (2026-12-21); deployed as a private Space and working on laptop and phone (2026-12-23); per-client rate limits checked behind the Space proxy (2026-12-23); public since 2026-12-24 at https://khanhdtq-paulou.hf.space/. Resolves the host part of Roadmap "MVP — next work" item 4 once the checks in `space/DEPLOY.md` pass.

### D76 — [REVERSAL of the visual style in D58] The interface follows the README hero image
**Decision:** The pink-peach-purple glassmorphism of D58 is replaced by the look of the README hero image:
- **Colour:** a flat cream page (`#fdf6e6`), off-white panels with a thin sand border, slate blue for actions, vermilion for the active tab, the liaison tie and the recording state. No gradient, blur or shadow.
- **Type:** Literata (serif, `@fontsource-variable/literata`) for the French being practised; Figtree stays for the interface.
- **Mascot:** redrawn as inline SVG (`frontend/src/Mascot.tsx`). It stands on the line under the main tabs, and its leaf and sound waves move while a sentence is being prepared (still under `prefers-reduced-motion`).
- **Liaison tie:** `frontend/src/Words.tsx` draws a red tie between the words of a `liaison_group`, in the unit buttons and the result chips. The space stays real text, so accessible names are unchanged.
- **Result kinds (D63):** each keeps its own colour and shape, with hues adjusted to the cream page (correct is green instead of teal). Emoji are removed, except 🔊 and 🐢 on "Listen" and "Listen slowly" (kept at Khanh's request).
- **Slow playback note:** a line under the two listen buttons says that "Listen slowly" can take a few seconds to start the first time on a long sentence (the wait accepted in D72).
- **Elision text:** `frontend/src/unitText.ts` writes elision groups without a space ("l'ami", previously "l' ami").
**Rationale:** The app and its public presentation (README, Space, posts) should look like one product, and the red tie shows a liaison where the learner reads it.
**Alternatives considered:**
- Cropping the mascot out of the hero JPEG (rejected: about 170 px wide, letters overlap it, and a binary file may be refused by a plain git push to the Space).
- Fraunces, Young Serif or Gelasio for the French (not chosen: compared side by side, Literata was the closest to the hero lettering).
**Tradeoff accepted:**
- The tie marks only liaisons that the rule engine merges into a group; missed ones (e.g. "aux agriculteurs") show no tie.
- The sentence title and the chunk tabs are plain text, without ties.
- One more font to load (about 50 kB for Latin text). Light theme only.
**Status:** Locked in for MVP (Khanh, 2026-12-24). Checked with Vitest, a production build and the browser smoke test on the stub backend, then by Khanh on the live Space, on laptop and phone.

### D77 — A hyphenated word is one word in the Chunk Analyzer
**Decision:** `stages/chunk_analyzer/hyphenated_words.py::join_hyphenated_words` (pure) puts back together the pieces spaCy makes of a hyphenated word ("Excusez-moi", "puis-je", "a-t-il", "Allez-y", "quarante-cinq"), before the liaison rules and G2P. The word becomes one unit and keeps the POS of its first piece. Lexique400 is tried on the whole word, then eSpeak NG. In the eSpeak fallback: leading hyphens are removed, a final "-y" is read as "-i" (eSpeak says "i grec" otherwise), and /y/ before /i/ is written /ɥ/, as in Lexique.
**Rationale:**
- Found by Khanh on the live Space (2026-12-25): "-moi" and "-je" had no phonemes. The pieces are not in Lexique, and eSpeak read the leading hyphen as a command-line option and failed silently.
- The sounds between the pieces exist only in the whole word: "sont-ils" is /sɔ̃til/, "prends-en" /pʁɑ̃zɑ̃/.
- The TTS times a hyphenated word as one word, so the clip of "-moi" was already the clip of "Excusez-moi".
- User text no longer reaches the eSpeak command line with a hyphen in front.
**Alternatives considered:** Keep the pieces as units and only strip the hyphen (rejected: "sont" + "ils" loses the /t/, "-t" is read as the letter "té", and the clips cannot be separated).
**Tradeoff accepted:**
- The parts cannot be practised separately, and no red tie shows the liaison inside the word.
- These words now often come from eSpeak, whose vowels may differ from Lexique's in some words.
- Checked on about 15 phrases with the real spaCy and eSpeak, and on one sentence on the live Space ("Excusez-moi, où puis-je trouver le bus ?"). Scoring of these words was not checked separately.
**Status:** Implemented (2026-12-25); checked by Khanh on the live Space the same day.

### D78 — A liaison consonant already pronounced in the first word is not added again
**Decision:** When `assemble_units` builds a `liaison_group`, it looks at the last phoneme of the first word:
- already the liaison consonant: nothing is added ("sept heures" /sɛtœʁ/, "cet ami" /sɛtami/, "leur ami" /lœʁami/);
- its voiceless form (/s/ for /z/, /f/ for /v/): it is replaced ("six heures" /sizœʁ/, "neuf ans" /nœvɑ̃/);
- otherwise the consonant is inserted, as before ("les amis" /lezami/).
In the rule engine, a final "f" links only in "neuf" before "ans", "heures", "hommes" and "autres" ("neuf amis" stays /nœf ami/).
**Rationale:** The consonant was always inserted, on the assumption that it is silent in the first word alone. For words that pronounce it, the expected phonemes held it twice (/sɛttœʁ/, /siszœʁ/, /lœʁʁami/), so a correct reading was shown with a missing sound. Times, ages, "cet" and "leur" are common in learners' sentences.
**Alternatives considered:** A list of the words concerned (rejected: the phonemes already tell, and a list would miss some).
**Tradeoff accepted:**
- "sept heures" or "cet ami" is really an enchaînement (the consonant is always pronounced), but is still shown as a liaison with a red tie.
- "premier étage" keeps /e/ before the /ʁ/, where speakers say /ɛ/.
**Status:** Implemented (2026-12-25); checked by Khanh on the live Space the same day ("Il est sept heures.", "J'ai dix ans.", "Cet ami est là.").

### D79 — Models are pinned to a Hugging Face commit
**Decision:** The two recognizers and Kokoro (config, weights and voice) are loaded at a fixed commit, written in the file of each implementation. Kokoro's package has no `revision` argument, so `kokoro_tts.py` downloads the three files with `hf_hub_download(..., revision=...)` and passes their paths.
**Rationale:** The Space image downloads the models at build time (D75), so any rebuild could bring in a changed model unnoticed, as happened with torch (D75). A changed recognizer would also invalidate a future calibration (D11).
**Tradeoff accepted:** Model fixes published upstream no longer arrive by themselves; the commit has to be changed by hand. Lexique400 is still not pinned (D73).
**Status:** Implemented (2026-12-25). The commits are the latest ones on that date, older than the first Space build, so the models in use do not change. The Space was rebuilt with the pinned downloads and runs (2026-12-25).

### D80 — Learners can report a result or a lesson; reports are weak signals, stored in a private bucket for 6 months at most
**Decision:** Two buttons, shown only when the server has a reports folder and a contact address (`PAULOU_REPORTS_DIR`, `PAULOU_REPORTS_CONTACT`):
- **"I don't agree with this result"**, in a word's result card. Nothing to choose. It sends the recording, the whole attempt as shown and the unit the card belongs to.
- **"Something wrong in this lesson?"**, under the sentence. The learner ticks one or more kinds of problem (split, liaison, number/date/abbreviation, phonetic symbols, voice, something else), without saying where. The tab and unit on screen are sent along as a hint. No recording.

Both also send the sentence as typed, because the text shown is already normalized (D68). A text above each send button says what is sent, that it is used only to find and fix mistakes, that it is deleted after 6 months at most, and where to write to have it deleted earlier, with the report number.

Storage is one folder per report (`backend/api/reports.py`). On the Space the folder is a private Hugging Face Storage Bucket mounted as a volume. Reports over 180 days are deleted at startup and after each new report. `experiments/runners/review_reports.py` runs downloaded reports through the current code and writes a page with the old and new answers side by side.
**Rationale:**
- The rules were checked by hand on few sentences (D70). Real cases show where they fail, and a recording lets a scoring case be run again after a fix.
- Reporting is voluntary, so each extra question loses reports. One word can hold several wrong labels of different kinds at once, so a choice such as "I said it correctly" / "it missed my mistake" does not fit a word either. Finding the wrong sound is left to whoever reviews.
- The report carries what was on screen, since the prepared sentence may already have left the store (D53).
- The Space's own disk is lost at every restart. A bucket has no history, so deleting a recording removes it; in a Git-based dataset it would stay in past commits. Mounted as a folder, it needs no new dependency and no token in the Space.
**Alternatives considered:**
- Tapping the wrong word or gap in the sentence and choosing the correction (a first draft; rejected by Khanh: too much to ask from a volunteer, better suited to an annotator).
- A private dataset repo (rejected: history, see above). GitHub issues only (rejected: public, and needs an account).
- Storing every attempt (rejected: people's voices without a reason they agreed to).
**Tradeoff accepted:**
- Reports do not say which sound or which gap is wrong, and are not a sample of all attempts: they cannot give an error rate.
- The recordings may only be used to find and fix mistakes. A dataset or a publication would need a separate consent, asked before sending.
- Deletion on request is done by hand, and only the report number links a report to a person.
- The contact address is public on the page.
- Nothing is deleted while the Space sleeps or is stopped: expired reports go at the next start, or have to be removed by hand if the Space is shut down for good.
- `review_reports` scores again only when the current code still groups the reported words into whole units; otherwise it shows the new lesson without a score.
**Status:** Implemented (2026-12-26), not deployed yet. Tested with the stub pipeline and a real browser; not tested with the real models or a real bucket. Changes D75 ("Recordings are not stored"): true for attempts, except those a learner sends.

### D81 — Lighter report buttons: no categories to read, no contact address, no report number; new example sentences
**Decision:** Changes to D80, before its first release:
- Both entry points are real buttons with a flag icon ("I don't agree", "Report a mistake") instead of underlined text.
- The list of six kinds of problem is replaced by three optional taps: "Where it is split", "Pronunciation", "Audio". A lesson report can be sent without choosing any.
- The contact address (`PAULOU_REPORTS_CONTACT`) and the report number shown after sending are removed. Reports are on when `PAULOU_REPORTS_DIR` is set. The panel still says what is sent, that it is used only to fix mistakes, and that it is deleted after 6 months at most.
- The two example sentences of the start page become "Mes amis arrivent à huit heures." and "J'adore les animaux, et vous ?".
**Rationale:**
- Underlined text looks like a link that leaves the page (Khanh).
- The six kinds followed the pipeline's stages: the learner had to sort the mistake the way a developer would, and a long list puts people off (Khanh). The three words name what a learner sees, says and hears. The sentence and its lesson are in the report, so the exact kind can be found when reading it.
- Deleting one person's recording needs the report number, and nobody would keep it (Khanh). The 6-month limit covers the need.
- The old examples held an optional *e* ("acheté", "petit") and "ont‿acheté", so correct speech was often marked wrong on the first try. The new ones have none of these and no nasal vowel, and show a liaison, an elision and two chunks each.
**Alternatives considered:** No choice at all for a lesson (not chosen: one tap says where to look, and it is optional).
**Tradeoff accepted:**
- A lesson report may say nothing about what is wrong.
- A recording sent by mistake cannot be taken back by the learner. Privacy law may still require a way to reach the maker; the Space page links to the GitHub repository. Not checked with a lawyer.
**Status:** Implemented (2026-12-26), not deployed yet. The lessons of the two new sentences were checked on the live Space (chunks, liaisons, phonemes); reading them aloud was not.

### D82 — Example sentences where the voice and the lesson agree; index.html is revalidated on every visit
**Decision:**
- The two example sentences of the start page are "Il est six heures, tout est fermé." and "Vous avez l'heure, s'il vous plaît ?". They replace those of D81.
- When the backend serves the frontend (`PAULOU_STATIC_DIR`), `index.html` is sent with `Cache-Control: no-cache`: the browser asks the server at each visit whether it changed. The files under `assets/` have a hash in their name and keep the default behaviour.
**Rationale:**
- Kokoro reads eSpeak's phonemes, not the lesson's, and the two can differ on links: eSpeak says "arrivent‿à" with /t/ where the lesson expects none, and the /z/ of "les animaux" is not heard in the audio (Khanh). An example where the voice contradicts the lesson is a bad first impression. For the two chosen sentences, eSpeak's links are the same as the lesson's. They have no optional *e* and no nasal vowel, and show liaisons in /z/ and /t/, elisions, and two chunks each.
- Without a `Cache-Control` header, a browser may reuse an old page without asking. After a deployment, Khanh's normal window kept the old app while a private window had the new one.
**Tradeoff accepted:**
- Only the examples avoid the mismatch; it remains for the sentences learners type (Roadmap).
- Browsers that hold a page from before this change keep it until their own cache expires or the page is reloaded.
- nginx (local Docker) is unchanged.
**Status:** Implemented (2026-12-26). Khanh checked the audio of "Vous avez l'heure, s'il vous plaît ?" by ear, chose the other sentence, and saw a new version on the live Space without a forced reload.

### D83 — A word with several pronunciations gets the most frequent one
**Decision:** `load_lexique400` adds up the frequency (`10_FreqMot`) of the entries that share a pronunciation, and keeps the pronunciation with the highest total. On a tie, or without a usable frequency, the last entry wins, as before. This replaces the last-entry rule of D30.
**Rationale:** Lexique has one entry per word and category. "est" is the verb /ɛ/ and the noun /ɛst/ (east), and the noun came last: "Il est six heures" expected /ɛst/ on the live Space, so correct speech was shown with two missing sounds. "est" is among the most common words of French, and "c'est" uses the same entry. D30 had judged the ~719 words concerned to be minor variants from a sample.
**Alternatives considered:** Choosing by part of speech (not done now: it would also separate "à l'est" from "il est", but `G2PProvider.phonemize` receives only the word, and spaCy's tags are sometimes wrong). A hand-written list of exceptions (rejected: it would miss some).
**Tradeoff accepted:** The rarer word gets the pronunciation of the common one: "à l'est" now expects /ɛ/, and two words such as "les fils" (sons or threads) are not told apart.
**Status:** Implemented (2026-12-26), not deployed yet. Tested on small made-up files; the real Lexique400 could not be reached from the sandbox.

### D84 — Interjections, "parce que" and "qu'est-ce que" no longer make a sentence refused
**Decision:** Three fixes for sentences the app refused with "The voice reads part of this text differently from how it is written":
- `tag_sentence` never returns a token with a letter or digit as punctuation; it becomes INTJ.
- `group_text_words` (pure, `kokoro_timing.py`) joins the neighbouring words that eSpeak reads as one ("parce que", "qu'est-ce que", "tout le monde", "tant pis") before the timings are computed. The words of such a phrase share one audio clip. A lone dash, which eSpeak drops, joins the word before it.
- "ç'" is added to the elided words ("ç'a été").
**Rationale:**
- Reported by a friend of Khanh's with "Ah la la ç'est quoi ça?" (2026-12-27). spaCy tags "Ah" as punctuation there, so the lesson lost a word that the voice read, and the strict check of `locate_spans` (D48) refused the sentence.
- Looking for the cause showed a more common one: eSpeak writes "parce que" as one word, so D69's one-to-one match between words and phonemes failed. Confirmed on the live Space with "Je reste ici parce que je suis malade."
- On 123 everyday sentences written for this check, 13 were refused before and 1 after.
**Alternatives considered:** A fixed list of the phrases (rejected: eSpeak's own list is longer and may change). Asking eSpeak word by word (rejected: it would lose the liaisons).
**Tradeoff accepted:**
- "Listen" on "parce" or on "que" plays "parce que".
- A slash between words ("mon/ma") is still refused.
- The strict check stays: a new mismatch refuses the sentence rather than cutting the wrong audio.
**Status:** Implemented (2026-12-27), not deployed yet. Checked with the real spaCy, eSpeak and misaki 0.9.4; not with Kokoro itself.

### D85 — A mismatch between voice and lesson gives a warning, not a refusal; more symbols written out; Vietnamese marks dropped for eSpeak
**Decision:**
- **Warning.** When the words of the audio cannot be matched with the lesson, the learner still gets the lesson, the whole-sentence audio, recording and results. Chunks and units have no clip of their own: their tabs play the whole sentence, "Hear the model" is hidden, and a note says so. The API answers `parts_audio: false`.
- **Normalization** (extends D68). Written out: dates with a year, day first ("15/03/2026"), euros ("12,50 €"), "°C", "n°5" and "&". Emoji, arrows and bullets are removed. "/" becomes "sur" before a number ("18/20") and a space elsewhere ("mon/ma", "15/03").
- **Vietnamese names.** `drop_vietnamese_marks` (pure) removes the marks of letters that French does not use, only where eSpeak reads the text: the G2P fallback and Kokoro's phonemes. The screen keeps "Nguyễn".
**Rationale:**
- A refusal gave the learner nothing, although only the cuts were unknown (Khanh, 2026-12-28).
- With "5 €" or "Tom & Jerry" the voice said a word ("euros", "et") that the lesson did not have.
- eSpeak spells out a word with a letter it does not know: "Nguyễn" was read letter by letter.
- On 186 difficult inputs written for this check, 28 could not be matched before and 14 after; on the 123 everyday sentences of D84, 1 before and 0 after. The rest now gets the warning.
**Alternatives considered:** Guessing the cuts (rejected: a clip of the wrong word teaches a mistake). Removing every foreign mark (rejected: eSpeak reads "Señor" well, "Senor" less well).
**Tradeoff accepted:**
- Vietnamese names are read the French way.
- "15/03" without a year is read "quinze trois", and a real fraction such as "1/2" is read "un sur deux".
- Audio without word timings is not cached, so that a later fix takes effect.
- Not covered: Roman numerals, e-mail addresses, "@name", "ami·e·s", "m²", "+" and "=". These get the warning, and the lesson can expect other sounds than the voice says.
**Status:** Implemented (2026-12-28), not deployed yet. Changes the last tradeoff of D84: a mismatch no longer refuses the sentence. Checked with the real spaCy, eSpeak and misaki 0.9.4; not with Kokoro itself.

---

## Engineering / codebase architecture

### D12 — Protocol interfaces + registry for swappable, model-backed stages; plain functions for deterministic logic
**Decision:** Every stage with an external/model dependency likely to be swapped or compared (sentence parser, G2P source, TTS provider, GOP scorer, free-phone recognizer) is defined as a `typing.Protocol` and resolved via a small registry + config, so implementations can be swapped by changing one config value. Pure, deterministic logic (liaison rules, unit assembly, alignment, merge, calibration, feedback templating) stays as plain functions — no interface/registry layer.
**Rationale:** The stages likely to need experimentation (e.g. Kaldi GOP vs. `gop-ft`) benefit from being swappable without touching pipeline code or other stages' tests. Applying the same abstraction to pure functions would be over-engineering — there's no real expectation of swapping the liaison rule algorithm itself.
**Status:** Locked in.

### D28 — Elision modeled as a third PronunciationUnit type, distinct from liaison
**Decision:** Introduced `PronunciationUnit.type = "elision_group"` and `scoring_focus = "elision_correctness"`, with detection in a new `stages/chunk_analyzer/elision/elision.py` (closed-list lookup, no rule engine needed). `assemble_units` checks elision before liaison at each position — no new parameter needed, since elision detection depends only on the word's own spelling.
**Rationale:** Elision (le/la/de/je/me/te/se/ne/que/ce → l'/d'/j'/m'/t'/s'/n'/qu'/c') is linguistically distinct from liaison — no consonant is added, it's a closed list rather than a POS pattern, and it's not a "decision" (seeing the elided orthographic form is itself proof it already happened). Confirmed empirically to never conflict with liaison at the same word (elided words have no liaison-capable final consonant).
**Explicitly NOT modeled:** enchaînement (already noted as deferred in the Glossary) — unlike elision, it requires knowing whether a word's final consonant is already pronounced, which needs G2P output rather than orthography/POS alone, and would require reordering the pipeline (G2P before the junction decision).
**Status:** Locked in.

### D29 — Chunk Analyzer sub-stages nested under stages/chunk_analyzer/, not flat under stages/
**Decision:** `g2p/`, `pos/`, `liaison/`, `elision/`, `assembly/` moved from flat siblings under `stages/` to nested children of a new `stages/chunk_analyzer/` folder.
**Rationale:** The Architecture Spec's own codebase structure was internally inconsistent — `speech_assessment/` (also a composite, multi-sub-module stage) already nests its sub-modules (`gop/`, `free_decode/`), but the Chunk Analyzer's sub-modules were flat, ranked alongside top-level stages like `parsing/` and `tts/`. Nesting makes the four top-level pipeline stages (Sentence Parser, Chunk Analyzer, TTS, Speech Assessment) visible directly in `stages/`'s folder listing, matching the Architecture Spec's own pipeline overview.
**Note:** `tests/` directory structure is unaffected — test files mirror module names, not directory nesting (Codebase Conventions), so only import statements inside test files changed, not test file locations.
**Status:** Locked in.

### D26 — POS tagging implemented as a plain class, not via Protocol/registry
**Decision:** POS tagging (spaCy `fr_core_news_sm`) is implemented as a plain class, not wrapped in a Protocol + registry like G2P/TTS/GOP scorer/free-phone recognizer, despite D12 not explicitly placing it in either category.
**Rationale:** D12's criterion is "likely to be swapped or compared" (e.g. GOP scorer's live Kaldi-vs-gop-ft question). Published UPOS accuracy for spaCy fr_core_news models (~96–97% on UD French Sequoia) is well above what's needed for the coarse POS categories the liaison rule engine consumes (DET/NOUN/ADJ/VERB/PRON/ADP/NUM/CCONJ/AUX); there's no live comparison question against Stanza the way there is for GOP scorers. Adding swap infrastructure with no anticipated swap would be over-engineering (same reasoning D12 already applies to pure functions).
**Status:** Locked in; revisit if French POS accuracy on liaison-relevant categories turns out to be a real problem in practice (AUX/VERB confusion is a known spaCy issue and directly touches two of our obligatoire/interdite patterns).

### D13 — Core pipeline fully decoupled from UI
**Decision:** `core/` and `stages/` have zero knowledge of `backend/` or `frontend/`. Dependency direction is one-way: UI layers import/call the pipeline, never the reverse.
**Rationale:** Keeps the pipeline callable directly from a notebook or pytest without any UI/DB/HTTP dependency, and means UI can be added later without refactoring core logic.
**Status:** Locked in.

### D14 — Separate DB models and API schemas from core data models
**Decision:** `core/models.py` stays plain dataclass/Pydantic with no ORM inheritance. `backend/db/models.py` (SQLAlchemy) and `backend/api/schemas.py` (Pydantic DTOs) are separate layers, mapped to/from core models explicitly.
**Rationale:**
- Core models must remain usable without a DB connection (for notebook/test use).
- API responses shouldn't leak internal debug detail (e.g. raw GOP posteriors) that core models may carry for internal use.
- Core models can evolve during algorithm experimentation without breaking the API contract with the frontend.
**Status:** Locked in.

### D15 — [TENTATIVE] Async job architecture for speech assessment
**Decision (tentative, pending benchmark):** Design the `/attempts` API to return an `attempt_id` + status immediately, process GOP/free-decode scoring as a background job, and have the frontend poll or receive a push update — rather than scoring synchronously within the request.
**Rationale:** GOP and free-decode inference latency is currently unknown/unbenchmarked; designing the API contract as async-ready from the start avoids a breaking API shape change later if synchronous scoring turns out to be too slow.
**Status:** Tentative — will be simplified to synchronous if latency benchmarking (see Experiment Log) shows response times are consistently low (~1–2s).

### D16 — Tests vs. experiments are separate concerns, separate directories
**Decision:** `tests/` contains only pass/fail assertions meant to run in CI (unit, contract/invariant, model, api, db). `experiments/` contains comparative, reproducible evaluations between candidate implementations (e.g. Kaldi vs. `gop-ft`), plus qualitative review notebooks — none of this runs in CI.
**Rationale:** Experiments are inherently non-binary (no fixed "correct" answer, just data to inform a decision) and often expensive/slow — mixing them into `tests/` would make CI slow and unstable. Notebooks are decision-support tools, not proof of pipeline correctness.
**Status:** Locked in. See Testing Conventions note and Experiment Log.

---

## Publishing / licensing

### D17 — Public repository from day one
**Decision:** Keep the repo public from the start rather than building privately first.
**Context:** An earlier discussion leaned toward "keep it private for now" reasoning that the real moat is pipeline robustness accumulated through testing, not the architecture itself, and that a not-yet-validated product doesn't need to decide open vs. closed yet. This was reconsidered in favor of public-from-day-one, likely for portfolio visibility given the industry research career goal.
**Status:** Locked in (supersedes the earlier private-first leaning).

### D18 — License: Functional Source License (FSL), not MIT
**Decision:** Use FSL instead of a fully permissive license.
**Rationale:** FSL keeps the source public and usable for non-competing purposes while restricting direct competitive use for a fixed period (2 years), after which it auto-converts to Apache 2.0. Chosen over MIT given the app is a real product idea, not just a reference implementation; chosen over BSL for simplicity (FSL has two fixed permission options rather than BSL's freeform "additional use grant" that has to be authored per-project).
**Status:** Locked in.
