# Tests

Companion to the project's Testing Conventions note — this README is a
per-test index (purpose + expected outcome), not a restatement of the
testing philosophy.

## How to run

Run from the package directory (`paulou/`), with the environment of
`SETUP.md` active.

```bash
pytest tests/unit tests/api        # fast suite, before every commit
pytest tests/model                 # loads the real spaCy model
pytest tests/contract --ignore=tests/contract/test_edge_tts_provider_contract.py
pytest tests/contract/test_edge_tts_provider_contract.py
cd frontend && npm test            # frontend (Vitest)
```

- **`tests/unit/`**: pure functions, plus code whose model or network is
  replaced by a fake. A few tests call `espeak-ng` (`test_g2p.py`) or `ffmpeg`
  (`test_audio_slicing.py`), or read the real Lexique400 file; they are skipped
  when it is missing.
- **`tests/api/`**: the FastAPI backend with a stub pipeline (`conftest.py`), so
  no model is loaded. The audio is real, so ffmpeg is needed. `e2e_app.py` is
  not a test: it is the stub app for the browser smoke test.
- **`tests/model/`**: needs spaCy's `fr_core_news_sm`, and is skipped without
  it. Marked `pytest.mark.model`. The recognizers and Kokoro have no test here.
- **`tests/contract/`**: calls the real Gemini, Azure and edge-tts services,
  which the default setup does not use. Gemini and Azure need keys in `.env`
  and cost quota; they are skipped without keys. The edge-tts test needs no
  key, but can hang on a restricted network, so run it on its own.
- **Browser smoke test**: `frontend/e2e/smoke.mjs`, run by hand; the commands
  are at the top of that file and of `tests/api/e2e_app.py`.

There is no `tests/db`: the backend has no database (D53).

---

## Files without a section of their own

The test names in these files say what is checked.

| File | Covers |
|---|---|
| `unit/test_benchmark_latency.py` | Statistics and report of `benchmark_latency.py`, with a stub pipeline. |
| `unit/test_edge_tts_provider.py` | `EdgeTTSProvider` with a fake stream: errors surface instead of hanging, rate, timing offset (D49). |
| `unit/test_parser_caching.py` | Parse cache used by the Gemini parser (D55). |
| `unit/test_phone_similarity.py` | Table of close confusions and its reason codes (D64). |
| `unit/test_pipeline.py` | `PaulouPipeline` with stub stages: lazy loading, normalization, unit ids, caches, warm-up (D48). |
| `unit/test_pipeline_cli.py` | `pipeline_cli.py` with a stub pipeline: arguments and output files (D50). |
| `unit/test_registry.py` | `register`, `build`, `is_registered`. |
| `unit/test_review_reports.py` | `review_reports.py` with the stub pipeline: same / changed / failed, escaping, matching words after a rule change (D80). |
| `unit/test_timing_alignment.py` | `locate_spans`: finds units in the audio, raises when the texts differ (D48). |
| `api/test_attempts.py` | `POST /attempts`: targets, bad recordings, hidden scores, one decode at a time. |
| `api/test_audio_convert.py` | A real browser recording converted to WAV (D56). |
| `api/test_guide.py` | `GET /guide/audio`: accepted texts, speeds, errors (D62). |
| `api/test_health.py` | `GET /health` while loading, ready or failed. |
| `api/test_mappers.py` | Core models to API responses: five op kinds, no confidence, scores hidden (D57, D64). |
| `api/test_reports.py` | `POST /reports` and its storage (D80): what is stored, what is refused, limits, deletion after 180 days, off by default. |
| `api/test_sentences.py` | `POST /sentences` and its audio clips (background pass: see D72 below). |
| `api/test_settings_and_stats.py` | Settings, placeholder statistics, startup warm-up. |
| `api/test_store.py` | Store of prepared sentences: eviction, retry, locks. |

---

## `test_liaison_rules.py`

Tests `apply_liaison_rules` and `get_liaison_consonant` in
`stages/chunk_analyzer/liaison/rule_engine.py`.

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_obligatoire_determiner_noun` | Verify the textbook DET+NOUN obligatoire pattern ("les amis"). | `applies=True`, `consonant="z"`, `rule_type="obligatoire"`. |
| `test_interdite_before_h_aspire` | Verify a closed-list h-aspiré word ("héros") overrides an otherwise-matching DET+NOUN obligatoire pattern (Decision Log D21). | `applies=False`, `consonant=None`, `rule_type="interdite"`. |
| `test_interdite_after_et` | Verify the fixed grammar rule "liaison never occurs after et". | `applies=False`, `rule_type="interdite"`. |
| `test_interdite_subject_noun_before_verb` | Verify the (simplified, D22) subject-noun-before-verb interdite rule fires on POS adjacency alone. | `applies=False`, `rule_type="interdite"`. |
| `test_facultative_not_predicted` | Verify a pair matching no obligatoire/interdite rule ("pas encore") falls through to the facultative category, not silently defaulted to one of the other two. | `rule_type="facultative"` (`applies` is a placeholder `False`, not a real prediction). |
| `test_no_liaison_before_consonant_initial_word` | Verify liaison never triggers when the next word starts with an ordinary consonant, regardless of POS pattern. | `applies=False`, `consonant=None`, `rule_type="interdite"`. |
| `test_no_liaison_when_word_has_no_liaison_consonant` | Verify a word with no liaison-capable final consonant ("amie") never produces liaison, even before a vowel-initial word. | `applies=False`, `consonant=None`, `rule_type="interdite"`. |
| `test_pronoun_clitic_before_verb` | Verify the PRON+VERB obligatoire pattern ("nous avons"). | `applies=True`, `consonant="z"`, `rule_type="obligatoire"`. |
| `test_adjective_before_noun` | Verify the prenominal ADJ+NOUN obligatoire pattern ("petit ami"). | `applies=True`, `consonant="t"`. |
| `test_monosyllabic_preposition` | Verify the monosyllabic-preposition obligatoire pattern ("dans un"). | `applies=True`, `consonant="z"`. |
| `test_multiple_pairs_in_a_chunk` | Verify `apply_liaison_rules` returns exactly one decision per adjacent word pair for a longer, 3-word chunk ("les anciens amis"). | `len(result) == 2`; both decisions `rule_type="obligatoire"`. |
| `test_get_liaison_consonant_mapping` | Verify the raw final-letter → consonant table directly, independent of full rule logic. | `"les"→"z"`, `"grand"→"t"`, `"un"→"n"`, `"amie"→None`. |

---

## `test_unit_assembler.py`

Tests `assemble_units` in `stages/chunk_analyzer/assembly/unit_assembler.py`, using
synthetic `LiaisonDecision`s (per Testing Conventions — the assembler is
tested without needing the real rule engine).

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_all_single_words_when_no_liaison_applies` | Baseline: no liaison anywhere in the chunk. | 2 `single` units; `scoring_focus="phoneme_accuracy"`; `liaison_consonant=None`; IPA is each word's own phonemes joined. |
| `test_single_liaison_group_formed` | Basic pair-merge: one applying decision groups exactly 2 words. | 1 `liaison_group` unit; `words=["les","amis"]`; `ipa="lezami"`; `liaison_consonant="z"`; `scoring_focus="liaison_presence_and_continuity"`. |
| `test_mixed_single_and_liaison_group_in_one_chunk` | Verify the assembler correctly interleaves `single` and `liaison_group` units within one 4-word chunk. | `[u.type for u in units] == ["single", "liaison_group", "single"]`. |
| `test_consecutive_applicable_decisions_only_merge_first_pair` | Locks in the greedy left-to-right resolution for the unresolved consecutive-liaison edge case (Decision Log D23). | First pair merges into one `liaison_group`; the third word stands alone as `single` (second decision is not applied). |
| `test_single_word_input_with_no_decisions` | Degenerate case: one word, no decisions to process. | 1 `single` unit, no exception. |
| `test_unit_ids_are_sequential` | Verify the deterministic id scheme. | `ids == ["unit_0", "unit_1", "unit_2"]`. |
| `test_raises_on_mismatched_decision_count` | Guard against a real integration bug: decision count must match `len(words) - 1`. | Raises `ValueError`. |
| `test_elision_group_formed` | Verify basic elision fusion (added after the original design — see `elision.py`): an elided clitic ("l'") merges with the next word into its own unit type. | 1 `elision_group` unit; `words=["l'","ami"]`; `ipa="lami"`; `liaison_consonant=None`; `scoring_focus="elision_correctness"`. |
| `test_elision_overrides_possibly_wrong_g2p_phonemes` | Verify a real practical benefit: even if G2P produced the wrong phonemes for "l'" (per the confirmed eSpeak-ng bug — isolated "l'" mispronounced as the letter name "elle"), `assemble_units` ignores that and substitutes the correct closed-list phoneme. | `ipa == "lami"`, NOT `"ɛlami"`, even when the input phonemes for "l'" are the wrong `["ɛ","l"]`. |
| `test_elision_takes_priority_over_liaison_decision_at_same_position` | Defensively lock in the documented priority order: elision is checked before liaison at each position, using a synthetic (unrealistic) `LiaisonDecision` to prove it's ignored. | Result is still `elision_group`, `liaison_consonant=None` — the synthetic liaison decision has no effect. |
| `test_mixed_elision_single_and_liaison_group` | Verify elision and liaison grouping compose correctly in one 4-word sequence ("j'ai un ami"). | 2 units: `elision_group` (`["j'","ai"]`), then `liaison_group` (`["un","ami"]`, consonant `"n"`). |
| `test_elision_as_last_word_raises` | Guard against malformed input: an elided clitic with no following word to fuse with. | Raises `ValueError`. |

---

A liaison consonant that the first word already pronounces is not doubled
("sept heures", "cet ami", "leur ami"), and a voiceless one becomes voiced
("six heures", "neuf ans") (D78).

## `test_elision.py`

Tests `detect_elision` in `stages/chunk_analyzer/elision/elision.py` — a small closed-list
lookup, distinct from liaison and enchaînement (see that module's
docstring and the Glossary's "Elision" entry).

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_recognized_clitics` | Verify all 9 closed-list elided forms map to their correct phoneme. | `"l'"→["l"]`, `"d'"→["d"]`, `"j'"→["ʒ"]`, `"m'"→["m"]`, `"n'"→["n"]`, `"qu'"→["k"]`, `"s'"→["s"]`, `"t'"→["t"]`, `"c'"→["s"]`. |
| `test_case_insensitive` | Verify lookup normalizes case. | `"L'"→["l"]`, `"Qu'"→["k"]`. |
| `test_ordinary_word_returns_none` | Verify non-elided words (including the un-elided base form "le") don't match. | `None` for `"amis"` and `"le"`. |
| `test_word_kept_whole_by_tokenizer_returns_none` | Verify a word that happens to contain an apostrophe but isn't an elided clitic ("aujourd'hui", confirmed NOT split by spaCy's tokenizer) doesn't false-positive. | `None`. |
| `test_typographic_apostrophe_does_not_match` | Verify only the straight ASCII apostrophe (U+0027) is recognized, matching what spaCy's tokenizer actually produces — not the typographic U+2019. | `None` for `"l’"` (U+2019). |

---

## `test_alignment.py`

Tests `align_phonemes` in `stages/speech_assessment/align.py`
(3-way Levenshtein alignment, Decision Log D36, D38). Runs the algorithm on directly-constructed
canonical/decoded phoneme sequences — no real audio, `FreePhoneRecognizer`,
or `PronunciationUnit`s involved; `unit_ids` is passed as a plain parallel
array, exactly like a caller who's already flattened a chunk's units would.

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_all_match_when_sequences_are_identical` | Baseline: identical canonical and decoded sequences produce only `match` ops. | All ops are `match`; `confidence` passed through unchanged. |
| `test_single_deletion_detected_for_dropped_liaison` | The worked "les amis" -> /leami/ example (liaison consonant dropped) — verifies the exact op sequence end to end. | `[match, match, deletion, match, match, match]`; the deletion op has `canonical_phoneme="z"`, `decoded_phoneme=None`, `confidence=None`. |
| `test_single_real_error_resolves_as_substitution_not_delete_plus_insert` | Verify the equal-weights (1,1,1) tie-break: one real error is read as ONE substitution, not a costlier deletion+insertion pair for the same event. | `[substitution]`, not `[deletion, insertion]`. |
| `test_substitution_and_trailing_insertion_together` | Combines a mid-sequence substitution with a trailing insertion in one alignment — verifies both are detected correctly together, not just in isolation. | Correct op sequence; substitution's `(canonical_phoneme, decoded_phoneme)` pair and insertion's fields match expectations. |
| `test_insertion_attaches_to_preceding_unit_across_a_unit_boundary` | Verify the insertion-attribution convention: an inserted phone between two `PronunciationUnit`s attaches to the PRECEDING unit, not the following one. | Insertion's `unit_id` equals the unit ending just before it, not the one starting just after. |
| `test_insertion_with_nothing_preceding_attaches_to_first_unit` | Edge case: an insertion at the very start of the chunk, before any canonical phoneme has been consumed. | Insertion's `unit_id` equals the first unit's id. |
| `test_deletions_across_two_units_each_keep_their_own_unit_id` | Verify deletion attribution is per-phone, not collapsed to one unit, when an entire chunk goes undecoded across 2 units. | Each deletion's `unit_id` matches its own canonical phoneme's owning unit, in order. |
| `test_raises_on_empty_canonical_phonemes` | Guard against a malformed chunk with nothing to align against. | Raises `ValueError`. |
| `test_raises_on_unit_ids_length_mismatch` | Guard against a real integration bug: `unit_ids` must be the same length as `canonical_phonemes`. | Raises `ValueError`. |
| `test_raises_on_decoded_lists_length_mismatch` | Guard against a real integration bug: `decoded_phonemes`, `decoded_confidences`, and `decoded_boundaries` must all be the same length. | Raises `ValueError`. |

## `test_calibration.py`

Tests `calibrate_score` and `PhoneStats` in
`stages/speech_assessment/calibration.py`, using synthetic stats tables
(no real French corpus data exists yet — see Decision Log D24).

**Resolved per Decision Log D36** (was an open question as of the previous
version of this file): the module's math is kept and reused as-is for the
new single free-decode + 3-way alignment pipeline, scoring `AlignmentOp`
"match" ops (see `test_scoring.py` below) — only the parameter/field name
changed, from `raw_gop` to `raw_value`, since this module no longer has
anything to do with GOP. Test names below were updated to match
(`test_raw_gop_*` -> `test_raw_value_*`); the assertions themselves are
unchanged.

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_raw_value_equal_to_mean_gives_score_50` | Verify the z-score/CDF formula at its center point (`z=0`). | `score == 50`. |
| `test_raw_value_far_below_mean_gives_low_score` | Verify a native-atypical (poor) pronunciation yields a low score. | `score < 5`. |
| `test_raw_value_far_above_mean_gives_high_score` | Verify a very native-like pronunciation yields a high score. | `score > 95`. |
| `test_score_is_clamped_to_0_100_range` | Verify the final score is always clamped to `[0, 100]`, even for extreme raw values. | `high == 100`, `low == 0`. |
| `test_missing_phone_with_no_fallback_raises` | Verify the function fails loudly rather than guessing when a phone has no stats and no fallback. | Raises `ValueError`. |
| `test_undersampled_phone_falls_back_to_broader_class` | Verify the D11 fallback-to-broader-phone-class mechanism actually uses the fallback's stats, not the undersampled phone's own. | Score computed from the fallback class's mean (`0.0`), i.e. `50` — not from the undersampled phone's own mean (`-5.0`). |
| `test_undersampled_phone_without_fallback_uses_its_own_stats_anyway` | Verify the soft-degradation policy: use what data exists rather than hard-failing when there's no better option. | Score computed from the phone's own (undersampled) stats. |
| `test_zero_std_does_not_crash` | Guard against division-by-zero on a degenerate (`std=0`) distribution. | `z` forced to `0.0`; `score == 50`; no exception. |

---

## `test_scoring.py`

Tests `score_alignment_op` in the new `stages/speech_assessment/
scoring.py` (Decision Log D36's replacement scoring mechanism, design not
yet written up in the Decision Log). Kept deliberately separate from the
alignment algorithm itself (same D34-style reasoning: alignment is
structural, scoring is policy) — uses directly-constructed `AlignmentOp`s
via a `_op(...)` test helper, not a real aligner or free-phone recognizer
output.

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_deletion_scores_zero` | Verify a `deletion` op always scores 0, regardless of phone_stats. | `score == 0`. |
| `test_deletion_ignores_missing_confidence` | Verify `deletion` (the one op_type allowed `confidence=None`) doesn't raise on that account. | `score == 0`, no exception. |
| `test_match_delegates_to_calibrate_score` | Verify a `match` op's score equals calling `calibrate_score` directly with the same confidence/phone/stats — not a divergent inline copy of the formula. | Exact match to the direct `calibrate_score` call. |
| `test_match_uses_canonical_phoneme_to_look_up_stats` | Documents the intended contract (canonical_phoneme, not decoded_phoneme, keys the stats lookup) — the two are equal for a match, so this doesn't distinguish the two possible implementations, but records the intent for future edits. | `score == 50` at `z=0`. |
| `test_match_without_confidence_raises` | Guard against a malformed `match` op with no confidence. | Raises `ValueError`. |
| `test_substitution_high_confidence_gives_low_score` | Verify the core substitution heuristic: a confident wrong guess scores low. | `confidence=0.9` -> `score == 10`. |
| `test_substitution_low_confidence_gives_high_score` | Verify the inverse: a hesitant wrong guess scores higher. | `confidence=0.1` -> `score == 90`. |
| `test_substitution_without_confidence_raises` | Guard against a malformed `substitution` op with no confidence. | Raises `ValueError`. |
| `test_insertion_uses_same_formula_as_substitution` | Verify insertion and substitution deliberately share the same `100 * (1 - confidence)` formula. | Same score for the same confidence value, regardless of op_type. |
| `test_insertion_without_confidence_raises` | Guard against a malformed `insertion` op with no confidence. | Raises `ValueError`. |
| `test_unknown_op_type_raises` | Guard against an invalid `op_type` string reaching this function — `AlignmentOpType` is a `Literal`, not enforced at runtime by a plain dataclass. | Raises `ValueError`. |

---

## `test_merge.py`

Tests `merge_to_unit_result` in the new `stages/speech_assessment/
merge.py` — replaces the pre-D36 version (Architecture Spec stage 5e,
Decision Log D33), keeping D33's MEAN-not-MIN choice but aggregating
`ScoredAlignmentOp.accuracy_score` instead of `PhoneScore.calibrated_score`.

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_mean_aggregation_not_min` | Verify the D33 choice (MEAN, not MIN) still holds under the new input shape. | `(90+70+40)/3 = 66.67` rounds to `67`, not `40`. |
| `test_mean_rounds_to_nearest_int` | Flags the same real gotcha as before: Python's `round()` uses round-half-to-even ("banker's rounding"). | `80.5` rounds to `80`, not `81`. |
| `test_single_op_score_equals_that_op` | Sanity check for the trivial one-op case. | `calibrated_score` equals that op's own `accuracy_score`. |
| `test_unit_id_and_scored_ops_pass_through_unchanged` | Verify `UnitResult.unit_id` and `.scored_ops` (each wrapping its original `AlignmentOp`) are passed through faithfully. | Exact match to what was passed in, including `is` identity on the wrapped op. |
| `test_raises_on_empty_ops` | Guard against merging a unit with nothing to aggregate. | Raises `ValueError`. |
| `test_raises_on_mismatched_unit_id` | NEW guard, not in the pre-D36 version: every op passed in must share the `unit_id` argument — a real integration bug otherwise. | Raises `ValueError`. |
| `test_works_uniformly_across_all_four_op_types` | Verify no op-type special-casing — match/substitution/insertion/deletion all aggregate through the same MEAN, in one unit. | Correct per-op scores and overall MEAN. |
| `test_feedback_text_matches_generate_feedback_output` | Verify `merge_to_unit_result` calls `generate_feedback` with the right arguments, not a divergent inline copy of the same logic (same reasoning as the pre-D36 version of this test). | `result.feedback_text` equals calling `generate_feedback` directly with the same score/ops. |

---

## `test_feedback_templates.py`

Tests `generate_feedback` in `stages/speech_assessment/feedback.py`
(Decision Log D41). `match` ops keep the pre-D36 bracket
grouping (Decision Log D32's idea); `substitution`/`insertion`/`deletion`
each always get their own explicit sentence instead of being bucketed by
score, since alignment already says exactly what happened.

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_all_match_good_bracket_singular` | Verify singular phrasing when exactly one match phone lands in the good bracket. | `"Overall: great job! Good pronunciation on the a sound!"` |
| `test_all_match_good_bracket_plural` | Verify plural phrasing when 2+ match phones land in the good bracket. | `"...Good pronunciation on these sounds: a, m!"` |
| `test_match_mixed_brackets_order_is_good_close_needs_work` | Verify match phones spread across all three brackets produce sentences in order (overall, good, close, needs-work). | Full 4-sentence string, exact match. |
| `test_overall_sentence_boundaries` | Verify the overall-score bracket boundaries (85, 84, 60, 59, 0) each map to the correct overview sentence. | Each score's result starts with the expected overview sentence. |
| `test_deletion_sentence_singular` | Verify singular deletion phrasing. | `"...Missing the z sound."` |
| `test_deletion_sentence_plural` | Verify plural deletion phrasing. | Contains `"Missing these sounds: z, t."` |
| `test_insertion_sentence_singular` | Verify singular insertion phrasing. | Contains `"Extra sound heard: ə."` |
| `test_insertion_sentence_plural` | Verify plural insertion phrasing. | Contains `"Extra sounds heard: ə, s."` |
| `test_substitution_sentence_singular` | Verify singular substitution phrasing (arrow notation, canonical→decoded). | Contains `"You substituted a sound: s→ʃ."` |
| `test_substitution_sentence_plural` | Verify plural substitution phrasing. | Contains `"You substituted these sounds: s→ʃ, m→n."` |
| `test_sentence_order_with_all_four_op_types` | Verify the full documented sentence order when a unit has all four op types at once: overview, deletion, insertion, substitution, then match brackets. | Full exact-match string in that order. |
| `test_overview_sentence_appears_even_with_a_single_structural_error` | Product decision (confirmed explicitly, not assumed): the overview sentence is never considered redundant with a single specific-error sentence. | Both sentences present even for a one-op, all-deletion unit. |
| `test_empty_scored_ops_raises` | Guard against generating feedback for a unit with nothing to describe. | Raises `ValueError`. |
| `test_out_of_range_calibrated_score_raises` | Defensive validation for `calibrated_score` outside 0-100. | Raises `ValueError` for both `101` and `-1`. |

---

## `test_speech_assessment.py`

Tests `score_chunk` and `_build_canonical_sequence` in the new
`stages/speech_assessment/speech_assessment.py` — the chunk-level
orchestration entry point wiring a `FreePhoneRecognizer` through
`align_phonemes` and `merge_chunk_results` (Decision Log D42). Uses a
`_StubFreePhoneRecognizer` test double (same style as the pre-D36
`_StubGOPScorer`) — no real model involved, so this stays a fast unit
test despite exercising the full chunk-level flow end to end.

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_build_canonical_sequence_flattens_units_in_order` | Verify the helper that bridges `PronunciationUnit`s to `align_phonemes`'s flat inputs. | Correct concatenated `canonical_phonemes` and parallel `unit_ids`. |
| `test_score_chunk_full_worked_example_dropped_liaison_and_substitution` | End-to-end regression test reproducing the exact worked example (a `single` "chat" unit scored perfectly, a `liaison_group` "les amis" unit with a dropped liaison, a substitution, and a trailing insertion) verified by direct execution during design discussion. | Exact `calibrated_score` and `feedback_text` for both units, matching the verified run. |
| `test_score_chunk_passes_audio_through_to_recognizer_unchanged` | Guard against a real integration bug: the audio bytes given to `score_chunk` must reach `FreePhoneRecognizer.decode()` unchanged. | Stub's `received_audio` is the exact same object passed in. |
| `test_score_chunk_raises_on_empty_units` | Guard against scoring a chunk with no units. | Raises `ValueError`. |

---

**Removed per Decision Log D36, not replaced.** This section used to
document `test_phoneme_grouping.py` — tests for `stages/speech_assessment/
phoneme_grouping.py`. Built around D20's count-based phoneme-to-unit
grouping, which breaks once insertions/deletions can change sequence
length: `align_phonemes` (see `test_alignment.py` above) now assigns
`unit_id` during alignment itself, replacing `phoneme_grouping.py`'s job
outright — there is no replacement file to write.

---

## `test_g2p.py`

Tests `LexiqueEspeakG2P`, `_load_lexicon`, and `_parse_espeak_ipa` in
`stages/chunk_analyzer/g2p/lexique_espeak.py`. Uses the fixture lexicon
`tests/fixtures/g2p_golden.tsv` (a small hand-picked dictionary, NOT the
real Lexique383 database — see that module's docstring). Tests calling the
real `espeak-ng` binary are marked and skipped if it isn't installed.

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_dict_lookup_returns_source_dict` | Verify a word present in the fixture lexicon is returned from the dictionary, not eSpeak. | `phonemes == ["b","ɔ̃","ʒ","u","ʁ"]`, `source == "dict"`. |
| `test_dict_lookup_is_case_insensitive` | Verify lookup normalizes case ("Bonjour" matches "bonjour"). | Same result as the lowercase lookup, `source == "dict"`. |
| `test_load_lexicon_raises_on_malformed_line` | Verify a lexicon file line missing the expected tab-separated format fails loudly instead of silently mis-parsing. | Raises `ValueError`. |
| `test_missing_lexicon_file_raises` | Verify a nonexistent lexicon path fails clearly at construction time. | Raises `FileNotFoundError`. |
| `test_parse_espeak_ipa_simple_word` | Verify the parser splits a clean underscore-separated eSpeak string correctly (canned string, no binary needed). | `"b_ɔ̃_ʒ_ˈu_ʁ" -> ["b","ɔ̃","ʒ","u","ʁ"]`. |
| `test_parse_espeak_ipa_strips_leading_empty_token` | Verify a leading `_` (producing an empty first token, observed on words like "onze") doesn't leak an empty string into the output. | `"_ˈɔ̃_z" -> ["ɔ̃","z"]`. |
| `test_parse_espeak_ipa_strips_trailing_hyphen` | Verify a stray trailing `-` (a liaison hint, observed on words like "les") is stripped, not treated as part of a phoneme. | `"l_ˈe-" -> ["l","e"]`. |
| `test_parse_espeak_ipa_single_phoneme_word` | Verify a word with no underscores at all (single phoneme) still parses correctly. | `"ˈœ̃" -> ["œ̃"]`. |
| `test_fallback_to_espeak_for_unknown_word` *(requires espeak-ng)* | Verify a word absent from the fixture lexicon falls back to eSpeak-ng rather than failing. | `source == "espeak"`, non-empty phoneme list. |
| `test_espeak_fallback_output_has_no_stress_marks` *(requires espeak-ng)* | Verify stress marks (ˈ, ˌ) from eSpeak's isolated-word synthesis are stripped — they'd be linguistically wrong at the chunk level (French stress is rhythmic-group-level, not lexical). | No phoneme contains `ˈ` or `ˌ`. |
| `test_espeak_fallback_never_raises_for_unknown_word` *(requires espeak-ng)* | Verify the Codebase Conventions contract: `phonemize()` must never raise for "word not found" — falling back is the designed behavior, not an error path. | `source == "espeak"`, non-empty phoneme list, no exception. |
| `test_espeak_not_found_gives_actionable_error` | Regression test for a real crash found via user testing: on a machine without `espeak-ng` on PATH (confirmed on Windows), the raw `FileNotFoundError` surfaced as a cryptic `[WinError 2]` with no indication of what was missing. Uses `monkeypatch` to simulate this without needing an actual missing binary. | Raises `RuntimeError` with a message containing "espeak-ng executable not found". |

---

## `test_tts_caching.py`

Tests `CachingTTSProvider` in `stages/tts/caching.py`, using a
`_CountingStubProvider` fixture (fake `TTSProvider` that counts calls) —
fully deterministic, no real network or credentials needed.

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_cache_miss_calls_underlying_provider` | Verify a first call reaches the wrapped provider and returns its result. | `call_count == 1`; audio/timings match the stub's output. |
| `test_cache_hit_does_not_call_underlying_provider_again` | Verify a second identical call is served from the filesystem cache, never touching the wrapped provider again. | `call_count` stays `1` after the second call. |
| `test_different_text_is_a_cache_miss` | Verify the cache key includes the text. | Two different texts -> `call_count == 2`. |
| `test_different_rate_is_a_cache_miss` | Verify the cache key includes the rate. | Same text, different `rate` -> `call_count == 2`. |
| `test_different_voice_is_a_cache_miss` | Verify the cache key includes the voice — critical, since ignoring voice would silently return audio in the wrong voice. | Two providers with different `voice`, same text/rate, same cache dir -> each called once, no collision. |
| `test_voice_property_delegates_to_wrapped_provider` | Verify `CachingTTSProvider.voice` reads through to the wrapped provider (needed for it to satisfy the `TTSProvider` Protocol itself). | `cache.voice == stub.voice`. |
| `test_cached_word_timings_round_trip_correctly` | Verify `WordTiming` objects survive JSON serialization/deserialization on a cache hit, not just raw audio bytes. | Timings read back from cache equal the originals exactly. |
| `test_cache_persists_across_provider_instances` | Verify the cache is filesystem-backed (persists across separate `CachingTTSProvider` instances pointed at the same directory), not just an in-memory dict scoped to one instance. | A fresh instance served from disk never calls its own wrapped stub. |

---

## `test_audio_slicing.py`

Tests `slice_audio` in `stages/tts/audio_slicing.py`. Requires `ffmpeg` (or
`avconv`) — skipped automatically otherwise. Uses a synthetically
generated 440Hz test tone (pydub's own sine-wave generator) as a stand-in
for real TTS audio, since no real audio was available to test against in
the environment this was built in (no network access to Azure/edge-tts's
endpoints there).

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_slice_duration_matches_expected` | Verify the output duration equals the requested clip length plus padding on both sides. | `len(result) ≈ (end_ms - start_ms) + 2 * padding_ms` (600ms for the test's values), within a small encoder-framing tolerance. |
| `test_slice_start_is_silent` | Verify the padding region is genuine silence, not just a fade toward zero. | Max amplitude in the first 5ms is exactly `0`. |
| `test_slice_middle_has_signal` | Verify the actual audio content survives the slice+pad+fade pipeline intact. | Max amplitude well past the padding/fade region is high (>10,000). |
| `test_slice_with_default_padding_and_fade` | Verify the function works with its documented defaults, not just explicit test values. | Output is longer than the raw requested clip. |
| `test_slice_produces_valid_decodable_audio` | Sanity check that the output is well-formed audio, not corrupted data. | Decoding the sliced bytes doesn't raise. |
| `test_from_lexique400_loads_known_words` *(requires `paulou/data/Lexique400.tsv`, git-ignored)* | Verify the real Lexique400 loader (Decision Log D30) returns correct phonemes for a known word. | `"bonjour" → ["b","ɔ̃","ʒ","u","ʁ"]`, `source == "dict"`. |
| `test_the_most_frequent_pronunciation_wins_whatever_the_order`, `test_entries_with_the_same_pronunciation_add_up`, `test_without_a_usable_frequency_the_last_entry_wins` | One spelling, several pronunciations (D83), on small made-up files. | "est" → `["ɛ"]` in both orders; frequencies are summed; without them the last entry wins. |
| `test_from_lexique400_reads_est_as_the_verb` *(requires Lexique400.tsv)* | The same on the real file. | `"est" → ["ɛ"]`. |
| `test_from_lexique400_nasal_vowel_is_one_phoneme` *(requires Lexique400.tsv)* | Verify the combining-mark segmentation (base char + combining tilde = one phoneme), empirically validated against Lexique400's own ASCII phonetic column across all 189,863 rows. | `"avons" → ["a","v","ɔ̃"]`; last phoneme is 2 codepoints, 1 phoneme. |
| `test_from_lexique400_has_substantial_coverage` *(requires Lexique400.tsv)* | Sanity check that the real database loaded, not an empty/truncated file. | Lexicon has over 100,000 entries. |
| `test_from_lexique400_elided_clitics_are_real_dictionary_entries` *(requires Lexique400.tsv)* | Verify Lexique400 has its own entries for elided clitics ("l'", "d'", etc.) — confirmed to match `ELIDED_CLITICS` in `elision.py` exactly — so the eSpeak fallback (which mishandles these, see elision.py) is never reached for them via this path. | `"l'" → source="dict"`, `phonemes == ["l"]`. |

---

## `test_pos_tagger.py` (`tests/model/`)

Tests `tag_sentence` in `stages/chunk_analyzer/pos/spacy_tagger.py`. Requires the real
`fr_core_news_sm` spaCy model to be installed — skipped automatically
otherwise. Marked `pytest.mark.model` (Category 3 — loads a real trained
model).

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_determiner_noun` | Verify correct tagging of the DET+NOUN liaison example used throughout the liaison rule engine tests. | `[("les","DET"), ("amis","NOUN")]`. |
| `test_pronoun_verb` | Verify correct tagging of the PRON+VERB liaison example. | `[("nous","PRON"), ("avons","VERB")]`. |
| `test_adjective_noun` | Verify correct tagging of the ADJ+NOUN liaison example. | `[("petit","ADJ"), ("ami","NOUN")]`. |
| `test_liaison_chain_sentence` | Verify correct tagging of the 3-word consecutive-liaison example ("les anciens amis"). | `[("les","DET"), ("anciens","ADJ"), ("amis","NOUN")]`. |
| `test_facultative_example_sentence` | Verify correct tagging of the facultative liaison example ("pas encore"). | `[("pas","ADV"), ("encore","ADV")]`. |
| `test_subject_noun_verb_requires_full_sentence_context` | Documents an empirically verified gotcha: the same words tagged as an isolated 2-word fragment vs. embedded in a real sentence give different results — tagging must always be done on the full sentence, never on fragments assembled elsewhere. | Fragment `"enfant arrive"` mistags "arrive" as `ADJ`; full sentence `"Mon enfant arrive demain."` correctly tags it `VERB`. |
| `test_known_limitation_content_mistagged_as_adverb` | Regression-locking test for a known model limitation: "content" (adjective) is reproducibly mistagged as `ADV` even in a full, correct sentence, which would cause the rule engine's "très/trop + ADJ" obligatoire pattern to miss real liaison on this word. If this test ever fails, that means the model improved — update the docstring/decision log note when it does. | `"Il est trop content de venir."` tags "content" as `ADV`. |

---

## `test_hyphenated_words.py`

Hyphenated words put back together after spaCy has split them (D77), on token
lists copied from spaCy's real output: "Excusez-moi", "a-t-il", "Allez-y",
"Va-t'en", a hyphen tagged as a word or as punctuation, a spaced dash that joins
nothing. `test_g2p.py` checks how eSpeak NG reads these words, and that a word
starting with a hyphen is not taken for a command-line option.

## `test_chunk_analyzer.py` (`tests/model/`)

Tests `analyze_chunk` in `stages/chunk_analyzer/chunk_analyzer.py` — the
orchestration function composing POS tagging, liaison rules, G2P, and unit
assembly (Architecture Spec, stage 2). Requires the real `fr_core_news_sm`
model (via `tag_sentence`) — skipped automatically otherwise. Uses a
deterministic `_StubG2P` (defined in the test file) instead of the real
`LexiqueEspeakG2P`, to isolate this orchestration logic from real G2P
behavior — G2P's own quirks (including the confirmed eSpeak-ng elision bug)
are already covered separately in `test_g2p.py` and `test_unit_assembler.py`.

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_les_amis_arrivent_demain` | The worked example from the original chunk-analyzer design discussion — verifies the full pipeline end-to-end matches the manually-derived expected grouping. | 3 units: `liaison_group` (`["les","amis"]`, consonant `"z"`), `single` (`["arrivent"]`), `single` (`["demain"]`). |
| `test_elision_end_to_end` | Verify elision fusion works through the full orchestration, including that `assemble_units` still overrides the stub's deliberately-wrong phonemes for "l'" (mirroring the real eSpeak-ng bug). | 2 units: `elision_group` (`["l'","ami"]`, `ipa="lami"` — not `"ɛlami"`), `single` (`["arrive"]`). |
| `test_punctuation_is_filtered_out` | Verify PUNCT tokens (e.g. a comma) never produce a bogus unit or appear in any unit's `words`. | No unit contains `","`. |
| `test_empty_chunk_returns_empty_list` | Verify the empty-input edge case doesn't crash. | `analyze_chunk("", g2p) == []`. |
| `test_single_word_chunk` | Verify the degenerate one-word-chunk case (no adjacent pairs to evaluate). | 1 `single` unit. |
| `test_lone_hyphen_token_is_not_a_word` | spaCy splits "quarante-cinq" (from number normalization, D68) and tags the lone "-" as a word; it must not reach G2P. | No unit word lacks a letter or digit. |

---

## `test_rate_limit.py` (`tests/api/`)

Tests the per-client rate limits (D71): `SlidingWindowLimiter`,
`client_key` and `retry_after_header` in `backend/api/rate_limit.py`, the
new `Settings` fields, and the wiring on the limited endpoints (stub
pipeline, `make_client(warm_up=False, ...)`). The limiter tests use a fake
clock, so nothing sleeps.

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_allows_up_to_the_limit_then_reports_the_wait`, `test_window_slides` | Sliding-window counting and the wait returned. | `None` up to the limit, then the seconds until the oldest counted hit leaves the window. |
| `test_rejected_hits_are_not_counted` | A refused request does not extend the wait. | Allowed again once the first hit is 60 s old. |
| `test_clients_are_counted_separately` | Keys are independent. | "b" allowed while "a" is limited. |
| `test_the_longest_wait_of_all_windows_is_returned` | Minute and hour windows together. | Wait comes from the full hour window. |
| `test_zero_limit_turns_a_window_off`, `test_limits_off_when_zero` | 0 disables a limit. | Every hit allowed; 25 sentences all 200. |
| `test_idle_clients_are_swept` | Memory stays bounded. | Only the active key is left after a sweep. |
| `test_client_key_*` | Peer IP by default; rightmost X-Forwarded-For only when trusted. | e.g. `"6.6.6.6, 1.2.3.4"` -> `"1.2.3.4"`. |
| `test_retry_after_is_whole_seconds_at_least_one` | Header format. | `0.2` -> `"1"`, `29.01` -> `"30"`. |
| `test_settings_defaults_and_env` | Defaults 20/200 and 30/300; env overrides. | As set. |
| `test_sentence_preparation_is_limited_with_a_retry_after` | `POST /sentences` over the limit. | 429, code `rate_limited`, `Retry-After` >= 1. |
| `test_guide_audio_shares_the_tts_bucket` | Guide audio counts with sentences. | Third TTS request -> 429. |
| `test_reference_clips_are_not_limited` | `GET /sentences/{id}/audio` is free. | Five clip requests all 200. |
| `test_attempts_have_their_own_bucket` | `POST /attempts` uses the attempt limits. | 200, 200, 429. |
| `test_forwarded_for_is_ignored_unless_trusted` | A client cannot dodge the limit with a forged header; behind a trusted proxy each client has its own count. | 429 untrusted; 200 trusted. |

---

## Background slow pass (D72)

- `tests/api/test_store.py::test_slow_pass_in_progress_does_not_block_the_normal_pass_or_clips`: per-speed locks; while the slow pass is being made, the normal pass and its clips are served at once.
- `tests/api/test_store.py::test_failed_reference_is_not_stored_and_is_retried`: a failed pass leaves nothing behind; the next call tries again.
- `tests/api/test_sentences.py::test_slow_pass_is_made_in_the_background_after_preparation`: after `POST /sentences` the slow pass appears without any request; a later slow clip and a repeated POST do not synthesize again (TTS calls = normal, slow).
- `tests/api/test_sentences.py::test_background_slow_pass_failure_is_retried_on_click`: a background failure is only logged; the first "Listen slowly" request makes the pass.
- `tests/api/test_settings_and_stats.py::test_precompute_slow_setting`: default on; `PAULOU_PRECOMPUTE_SLOW=0` turns it off.
- The other API tests run with `precompute_slow=False` (`conftest.py`), so their TTS call counts stay deterministic.

---

## `test_benchmark_http.py`

Pure helpers of `experiments/runners/benchmark_http.py` (Roadmap "MVP — next work" item 4). The HTTP flow itself was dry-run against the stub app, not tested in pytest.

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_summarize_reports_median_p90_and_max` | Same p90 convention as `benchmark_latency.summarize`. | Exact values on 10 and 1 samples. |
| `test_multipart_body_parses_back_into_fields_and_file` | The hand-written multipart encoder (no `requests` on the host) is valid. | Parsed back: both fields and the binary file intact. |
| `test_sentence_lists_are_all_distinct` | A repeated sentence would be served from the store or TTS cache and hide the cost. | No duplicates across the lists. |
| `test_format_report_has_one_row_per_series_with_data` | The markdown report. | Note shown; one row per non-empty series; per-sentence row. |

---

## Hugging Face Space deployment (D75)

`tests/api/test_space_deployment.py` — no Docker, no network. The image itself (`space/Dockerfile`) is not built by the tests.

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_static_frontend_is_served_next_to_the_api` | With `static_dir`, the backend serves the built frontend and the API still answers. | `/` and `/assets/...` served; `/api/health` is JSON; a sentence prepares. |
| `test_browsers_revalidate_the_page_so_a_deployment_shows_up` | A browser must not keep the old app after a deployment (D82). | `/` has `Cache-Control: no-cache`; an unchanged page answers 304. |
| `test_without_static_dir_the_app_serves_the_api_only` | docker compose (nginx serves the frontend) is unchanged. | `/` is 404; `/api/health` is 200. |
| `test_static_dir_setting` | `PAULOU_STATIC_DIR` read; unset by default. | None by default; path when set. |
| `test_prefetch_loads_every_model_in_the_warm_up_order` | The build-time prefetch goes through the same steps as the startup warm-up. | decode, TTS warm-up, analysis of `WARM_UP_SENTENCE`. |
| `test_prefetch_fails_the_build_when_a_model_cannot_be_fetched` | A build that could not fetch a model must fail (unlike the runtime warm-up). | The error propagates. |
| `test_plan_copies_the_app_and_the_space_files_only` | `space/sync_to_space.py` copies the app, not `node_modules`, `dist`, `e2e`, caches, tests or data. | Exact list of destinations, with `Dockerfile` and `README.md` at the root. |
| `test_sync_replaces_old_app_files_and_keeps_git_files` | Files deleted in the repo disappear from the Space; `.git` and `.gitattributes` are kept. | Old file gone; `.gitattributes` unchanged; `backend/VERSION` written (D80). |
| `test_sync_refuses_a_folder_that_is_not_a_git_clone` | A typo in the path cannot fill a random folder. | `FileNotFoundError`. |

---

## Lexique400 download at startup (D73)

`tests/api/test_lexique_download.py` — no network: the fetch is a fake that writes a small TSV.

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_existing_file_is_kept_and_nothing_is_fetched` | A file already in `data/` is used as is. | Returns False; no fetch; content unchanged. |
| `test_missing_file_is_downloaded_into_place` | First start: the file is fetched into place, parent folder created. | Returns True; file has the fetched content; no `.part` left. |
| `test_wrong_content_is_rejected_and_leaves_nothing` | An HTML error page or a moved file is not taken for the lexicon. | `ValueError` naming `3_Phono_IPA`; folder empty. |
| `test_interrupted_download_leaves_nothing` | A cut connection does not leave a half file that a later start would trust. | Error propagates; folder empty. |
| `test_settings_auto_download_off_by_default_and_read_from_env` | Off for local setups; `PAULOU_LEXIQUE_AUTO_DOWNLOAD` / `PAULOU_LEXIQUE_URL` read. | Off by default; default URL is lexique.org's `Lexique400.tsv`; env values used. |
| `test_factory_downloads_before_loading_when_enabled` | `build_pipeline` downloads, then loads the downloaded file. | File exists; `load_lexique400` called with it. |
| `test_factory_reports_a_failed_download` | A failed download stops startup with a message that says what to do. | `RuntimeError` with the URL and the cause. |
| `test_factory_does_not_download_when_disabled` | Without the setting, the old error stays, now naming the setting. | No download; `RuntimeError` mentions `PAULOU_LEXIQUE_AUTO_DOWNLOAD`. |

---

## Kokoro warm-up (D69)

- `tests/unit/test_pipeline.py::test_warm_up_tts_reaches_the_provider_behind_the_cache`: `PaulouPipeline.warm_up_tts` calls the provider's `warm_up` even behind `CachingTTSProvider` (a cache hit must not stand in for loading the model).
- `tests/unit/test_pipeline.py::test_warm_up_tts_skips_a_provider_without_warm_up`: edge-tts and stubs have no `warm_up`; nothing happens.
- `tests/api/test_settings_and_stats.py::test_tts_warm_up_runs_before_ready_and_its_failure_is_not_fatal`: the backend warm-up loads the TTS before `ready`; a TTS failure is logged, not fatal.
- `tests/api/test_settings_and_stats.py::test_analysis_warm_up_runs_before_ready_and_its_failure_is_not_fatal` (D74): the warm-up also analyses `WARM_UP_SENTENCE` (spaCy, G2P) before `ready`; a failure is logged, not fatal. The `client` fixture and `test_double_submit_in_parallel_shares_one_preparation` clear that call from `analyze_calls`.

---

## `test_kokoro_timing.py`

Tests `word_timings_from_durations` in
`stages/tts/kokoro_timing.py` (D69). Pure; the phoneme strings are real
misaki 0.9.4 `EspeakG2P("fr-fr")` output copied into the test, durations
are made up.

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_one_window_per_word_in_order_without_overlap` | Basic mapping. | One window per text word, in order, no overlap. |
| `test_window_is_the_sum_of_the_word_characters_frames_plus_half_spaces` | Frame arithmetic (start token first, 25 ms frames), space split in half. | "lez" = 100-275 ms with 2 frames per symbol. |
| `test_consecutive_words_touch`, `test_odd_space_duration_is_split_in_half_frames` | Spaces between words are split, so windows touch. | `end` of a word == `start` of the next. |
| `test_space_next_to_punctuation_is_a_pause_not_a_transition` | ", " is a pause, not split. | Gap = comma + space frames. |
| `test_characters_missing_from_vocab_are_skipped_like_the_model_does` | Mirrors `KModel` dropping unknown symbols. | Windows shift by the dropped symbol. |
| `test_trailing_punctuation_is_not_in_the_word_window` | Pause on "." excluded. | Window covers "pˈɔm" only. |
| `test_punctuation_only_tokens_get_no_window` | « » ? have no window. | Only letter words returned. |
| `test_hyphenated_and_elided_words_keep_their_text_token` | "allez-vous", "aujourd'hui". | Text tokens as written. |
| `test_offset_shifts_every_window_and_clamps_at_zero` | `offset_ms` knob. | Shifted; never negative. |
| `test_word_count_mismatch_raises`, `test_duration_count_mismatch_raises`, `test_word_with_no_known_phoneme_raises` | Strict policy, like `locate_spans`. | ValueError. |

---

## `test_kokoro_tts.py`

Wiring tests for `KokoroTTSProvider` (`stages/tts/kokoro_tts.py`, D69) with
a FAKE `kokoro` module in `sys.modules`: no torch, no model, no network.

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_synthesize_returns_mp3_and_one_timing_per_word` | Output format. | Decodable MP3 at 24 kHz; one timing per word. |
| `test_rate_is_passed_as_speed_and_voice_slot_follows_phoneme_length` | Model call arguments. | `speed == rate`; `ref_s = pack[len(phonemes) - 1]`. |
| `test_model_is_loaded_once_and_lazily` | Lazy loading. | Not loaded at construction; loaded once. |
| `test_too_long_input_raises_instead_of_truncating` | Context limit. | ValueError "too long". |
| `test_timing_offset_is_applied` | Offset knob. | Windows shifted. |
| `test_warm_up_loads_the_model_and_runs_one_synthesis` | Startup warm-up (D69). | Model loaded once; one synthesis; not reloaded after. |

---

## `test_text_normalization.py`

Tests `normalize_for_speech` in `stages/parsing/text_normalization.py`
(D68). Pure function; uses `num2words` (no model, no network).

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_normalize_for_speech` | One case per rule: apostrophe variants, integers (with "et" forms and the feminine "une"), times, ordinals, decimals, percentages, grouped thousands, abbreviations, whitespace. | Exact spoken form, e.g. `"J’ai 21 ans."` -> `"J'ai vingt et un ans."`, `"Il est 14h30."` -> `"Il est quatorze heures trente."`. |
| `test_text_without_digits_or_abbreviations_is_unchanged` | Ordinary text passes through. | Input == output. |
| `test_idempotent` | Normalizing twice changes nothing. | `f(f(x)) == f(x)`. |
| `test_out_of_range_time_is_read_as_numbers` | "25 h" is not a clock time. | `"Vingt-cinq h"`. |
| `test_no_digit_left` | A sentence mixing every rule. | No digit in the output. |

---

## `test_rule_chunker.py`

Tests `chunk_tokens` and `estimate_syllables` in
`stages/parsing/rule_chunker.py` (D67) with hand-written POS tags, so the
rules are tested without spaCy.

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_estimate_syllables` | Spelling-based syllable estimate (mute e, verb "-ent", elided clitic). | e.g. "pommes" 1, "acheté" 3, "l'" 0. |
| `test_ranges_cover_all_tokens_contiguously` | Output ranges are contiguous and cover every token. | First starts at 0, last ends at len, no gap. |
| `test_subject_then_verb_phrase_with_short_tail_merged` | Cut between subject and verb; a short last group is merged back. | `["Les enfants", "ont acheté des pommes ."]`. |
| `test_never_cuts_inside_obligatory_liaison_chain` / `..._optional_liaison` | Hard rule: no cut inside a liaison (D51). | One chunk; no chunk ends with "ont". |
| `test_rare_optional_liaison_does_not_block_a_cut` | Optional /ʁ/ liaisons ("promener‿au") do not block. | Cut before "au". |
| `test_never_cuts_after_elided_word` | Hard rule: no chunk ends with an elided clitic. | No chunk ends with "'". |
| `test_cuts_at_punctuation_...`, `test_no_liaison_across_punctuation`, `test_short_segment_is_kept_alone` | Punctuation ends a chunk and stays with the preceding word. | e.g. `["Je voudrais un café ,", "s' il vous plaît ."]`. |
| `test_never_cuts_across_a_hyphen_token` | Hyphen tokens glue their neighbours. | No chunk starts/ends with "-" or ends with "quarante". |
| `test_opening_quote_goes_with_following_word` | « attaches forward. | `["Il a dit ,", "« bonjour »"]`. |
| `test_noun_complement_stays_in_noun_phrase` | No cut before "de" after a noun. | One chunk. |
| `test_weak_boundary_needs_a_longer_group` | A determiner after a 3-syllable group does not cut. | `["Je voudrais un café"]`. |
| `test_long_group_is_cut_at_max_length` | The length cap forces a cut. | More than one chunk. |

---

## `test_rule_based_parser.py` (`tests/model/`)

Tests `RuleBasedSentenceParser` in `stages/parsing/rule_based_parser.py`
(D67). Requires `fr_core_news_sm`. The pinned chunks are hand-checked
examples tied to the spaCy model version, not a regression set (D70).

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_chunks_join_back_to_the_sentence` | Chunking contract: no text lost or added, no empty chunk. | `" ".join(chunks) == sentence`. |
| `test_no_chunk_ends_inside_an_obligatory_liaison_or_an_elision` | D67 hard rule, checked against the sentence-level liaison decisions. | No boundary pair is obligatoire; no chunk ends with "'". |
| `test_deterministic`, `test_empty_sentence` | Same input, same output; empty input. | Equal; `[]`. |
| `test_handoff_sentences` | The MVP handoff's hand-test sentences, normalized first. | e.g. `["Les enfants", "ont acheté des pommes."]`, `["J'ai vingt et un ans."]`. |

---

## `test_chunking_invariants.py` (`tests/contract/`)

Tests `GeminiSentenceParser` in `stages/parsing/gemini_parser.py` (an
alternative parser since D67; the default rule-based parser has its own
tests above). Calls
the real Gemini API — requires `GEMINI_API_KEY` (repo-root `.env`),
skipped automatically otherwise. Per Testing Conventions, chunking is
stochastic (LLM-based), so these check invariants that must always hold —
NOT exact expected chunk boundaries.

**Not run/verified by the assistant that wrote this code** — no network
access to the Gemini API from that environment. Run this yourself once
`GEMINI_API_KEY` is set; if it fails on `interaction.output_text`, see the
alternative noted in `gemini_parser.py`'s docstring.

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_chunking_preserves_all_text` (parametrized, 4 sentences) | Verify no text is lost or added when a sentence is split into chunks, and no chunk is empty — the core invariant any chunking implementation must satisfy regardless of *where* it draws the boundaries. | Chunks are non-empty; whitespace/case-normalized, concatenated chunks equal the original sentence. |
| `test_chunking_returns_a_list_of_strings` | Verify the structured-output JSON parses into the expected Python shape (`list[str]`), catching a malformed schema response early. | `isinstance(chunks, list)` and every element is a `str`. |

---

## `test_tts_provider_contract.py` (`tests/contract/`)

Tests `AzureTTSProvider` in `stages/tts/azure_tts.py`. Calls the real Azure
Speech API — requires `AZURE_SPEECH_KEY` and `AZURE_SPEECH_REGION`
(repo-root `.env`), skipped automatically otherwise. Per Testing
Conventions, TTS output can't be exact-match tested (real audio bytes,
timing jitter), so these check invariants.

**Not run/verified by the assistant that wrote this code** — no network
access to Azure's endpoints from that environment, and no real
credentials. The SSML/event-wiring shape was verified structurally against
the real installed SDK (1.51.2); only the live round-trip is unverified.
Run this yourself once credentials are set.

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_synthesize_returns_nonempty_audio` | Verify a basic call returns real audio data. | `audio` is non-empty `bytes`. |
| `test_synthesize_returns_one_timing_per_word_roughly` | Verify the number of word-boundary timings is in the same ballpark as the word count of the input (not necessarily exact — SSML/tokenization quirks). | `abs(len(timings) - word_count) <= 2`. |
| `test_word_timings_are_in_order_and_non_negative` | Verify timings are well-formed: non-negative, `end_ms >= start_ms`, and in chronological order. | All timings satisfy this; `start_ms` values are sorted. |
| `test_slower_rate_produces_longer_or_equal_audio` | Verify `rate=0.7` (the D6 slow-playback pass) actually produces slower/longer audio for the same text, as a rough correctness check on the SSML `<prosody rate>` wiring. | `len(slow_audio) >= len(normal_audio)`. |

---

## `test_edge_tts_provider_contract.py` (`tests/contract/`)

Tests `EdgeTTSProvider` in `stages/tts/edge_tts_provider.py` — a second
TTS implementation alongside Azure (Decision Log D31), using the
unofficial `edge-tts` library (no API key needed). Same invariants as the
Azure contract test, since both implement the same `TTSProvider` Protocol.

**Skip mechanism differs from other contract tests**: since no credential
exists to check for, the whole module is skipped via a fast (3s) raw-socket
reachability check against `speech.platform.bing.com:443` (edge-tts's
actual host, read from its own `constants.py`) — deliberately not relying
on catching an exception from the full synthesis call, which was confirmed
to hang for 20+ seconds rather than fail cleanly in the sandboxed
environment this was built in.

**Not run/verified by the assistant that wrote this** — worse, in that
same sandboxed environment, even the reachability pre-check gave a false
positive (raw TCP connect succeeded; the actual WebSocket protocol data
still hung) — likely specific to how that sandbox's network proxy
intercepts traffic, not necessarily representative of a normal firewall.
Run this yourself and report back, especially if anything hangs instead of
completing or skipping quickly.

| Test | Purpose | Expected outcome |
|---|---|---|
| `test_synthesize_returns_nonempty_audio` | Verify a basic call returns real audio data. | `audio` is non-empty `bytes`. |
| `test_synthesize_returns_one_timing_per_word_roughly` | Verify word-boundary timing count is in the same ballpark as the word count — also implicitly verifies `boundary="WordBoundary"` was passed correctly (the library's default, `"SentenceBoundary"`, would give far fewer entries). | `abs(len(timings) - word_count) <= 2`. |
| `test_word_timings_are_in_order_and_non_negative` | Verify timings are well-formed and chronological. | All timings satisfy `start_ms >= 0`, `end_ms >= start_ms`; `start_ms` values sorted. |
| `test_slower_rate_produces_longer_or_equal_audio` | Verify the `float` rate → percentage-string conversion (`rate=0.7` → `"-30%"`) actually produces slower/longer audio. | `len(slow_audio) >= len(normal_audio)`. |

## Sentences refused by mistake (D84)

| Test | Purpose | Expected |
|---|---|---|
| `test_words_read_as_one_get_one_shared_window`, `test_grouping_keeps_the_question_mark_apart`, `test_a_lone_dash_joins_the_word_before_it` (`test_kokoro_timing.py`) | eSpeak reads "parce que" and "qu'est-ce que" as one word and drops a lone dash. | One timing per group, windows still touch. |
| `test_matching_counts_are_left_alone_without_asking_espeak`, `test_an_unexplained_difference_still_raises` | Nothing changes for other sentences; a real mismatch is still refused. | No extra eSpeak call; `ValueError`. |
| `test_a_word_is_never_tagged_as_punctuation`, `test_interjections_stay_in_the_lesson` *(need spaCy)* | "Ah" in "Ah la la" is a word. | Tagged INTJ, present in the units. |
| `test_c_cedilla_before_a_vowel_is_an_elision` | "ç'a été". | `["s"]`. |

## Warning instead of a refusal, symbols, Vietnamese names (D85)

| Test | Purpose | Expected |
|---|---|---|
| `test_words_that_cannot_be_placed_give_audio_without_timings` (`test_kokoro_tts.py`), `test_unplaced_words_give_the_whole_audio_without_spans` (`test_pipeline.py`) | The voice reads a different number of words, or other words. | Audio, no timings, no spans, no exception. |
| `test_audio_without_timings_is_not_stored` (`test_tts_caching.py`) | A later fix must not be hidden by an old cache entry. | Nothing on disk. |
| `test_without_word_timings_the_sentence_still_works_as_a_whole` (`tests/api/test_sentences.py`) | The learner keeps the lesson and the whole-sentence audio. | 200 with `parts_audio: false`; clips answer 404 `clip_unavailable`. |
| `test_text_the_voice_cannot_read_gets_an_actionable_error` (`tests/api/test_sentences.py`) | Too long, or nothing to say. | 422 `text_not_supported`. |
| `test_spoken_symbols.py` | Dates, euros, degrees, "&", "/", "n°5", emoji. | Exact spoken form, idempotent. |
| `test_vietnamese_letters.py`, `test_vietnamese_marks_are_dropped_for_the_voice_only` (`test_kokoro_tts.py`), `test_a_vietnamese_name_is_not_spelled_out` (`test_g2p.py`, *needs espeak-ng*) | Marks are dropped for eSpeak only. | "Nguyễn" -> "Nguyen"; "Lê" and "Señor" unchanged; the lesson keeps "Nguyễn". |
