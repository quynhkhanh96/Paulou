import json
from pathlib import Path

import pytest

from backend.api.phone_stats import PLACEHOLDER_STATS, fill_placeholder_stats, load_phone_stats
from backend.api.pipeline_factory import build_pipeline
from backend.api.settings import Settings
from core.models import PronunciationUnit
from stages.speech_assessment.calibration import PhoneStats


def _unit(phonemes):
    return PronunciationUnit(
        id="u", type="single", words=["w"], phonemes=phonemes, ipa="".join(phonemes),
        syllables=[], liaison_consonant=None, note="", scoring_focus="phoneme_accuracy",
    )


def test_settings_defaults_match_the_documented_values():
    s = Settings.from_env({})
    assert s.lexique_path == Path("data/Lexique400.tsv")
    assert s.timing_offset_ms == 50  # D49 / pipeline_cli recommended value
    assert s.phone_stats_path is None
    assert s.tts_cache_dir == Path("data/cache/tts")
    assert s.parser_cache_dir == Path("data/cache/parser")


def test_settings_read_the_environment():
    s = Settings.from_env({
        "PAULOU_LEXIQUE_PATH": "/x/lex.tsv", "PAULOU_CACHE_DIR": "/c",
        "PAULOU_PHONE_STATS_PATH": "/s.json", "PAULOU_TIMING_OFFSET_MS": "80",
        "PAULOU_CORS_ORIGINS": "http://a, http://b",
    })
    assert s.lexique_path == Path("/x/lex.tsv")
    assert s.phone_stats_path == Path("/s.json")
    assert s.timing_offset_ms == 80
    assert s.cors_origins == ("http://a", "http://b")


def test_load_phone_stats_reads_the_cli_file_format(tmp_path):
    path = tmp_path / "stats.json"
    path.write_text(json.dumps({"a": {"mean": 0.7, "std": 0.1, "sample_size": 500}}))
    assert load_phone_stats(path) == {"a": PhoneStats(mean=0.7, std=0.1, sample_size=500)}


@pytest.mark.parametrize("content", ["[]", "{}", '{"a": {"mean": 1}}'])
def test_invalid_stats_file_fails_fast(tmp_path, content):
    path = tmp_path / "stats.json"
    path.write_text(content)
    with pytest.raises((ValueError, TypeError)):
        load_phone_stats(path)


def test_placeholder_fill_only_adds_missing_phones():
    real = PhoneStats(mean=0.9, std=0.05, sample_size=9000)
    stats = {"a": real}
    filled = fill_placeholder_stats(stats, [_unit(["a", "b"]), _unit(["b", "c"])])
    assert filled == ["b", "c"]
    assert stats == {"a": real, "b": PLACEHOLDER_STATS, "c": PLACEHOLDER_STATS}


def test_pipeline_factory_names_the_missing_lexicon(tmp_path):
    settings = Settings(lexique_path=tmp_path / "missing.tsv", cache_dir=tmp_path / "cache")
    with pytest.raises(RuntimeError, match="PAULOU_LEXIQUE_PATH"):
        build_pipeline(settings, {})


def test_pipeline_factory_does_not_cache_the_rule_based_parser(tmp_path, monkeypatch):
    # D67/D55: only the LLM parser is cached; the rule-based default is
    # deterministic, and a cache would keep stale chunks after a rule change.
    import stages.chunk_analyzer.g2p.lexique_espeak as lexique_espeak

    lexicon = tmp_path / "lexique.tsv"
    lexicon.write_text("")
    monkeypatch.setattr(lexique_espeak, "load_lexique400", lambda path: {})
    settings = Settings(lexique_path=lexicon, cache_dir=tmp_path / "cache")

    pipe = build_pipeline(settings, {})

    assert pipe.config.parser == "rule_based"
    assert pipe.parser_cache_dir is None


def test_tts_warm_up_runs_before_ready_and_its_failure_is_not_fatal():
    # D69: Kokoro is loaded at startup; if that fails, the app still becomes
    # ready (sentence preparation retries and reports on the first request).
    from backend.api.dependencies import AppState

    class Decoder:
        def decode(self, audio):
            return [], [], []

    class Pipe:
        free_decoder = Decoder()
        calls = []

        def warm_up_tts(self):
            self.calls.append("tts")
            raise RuntimeError("no network")

        def analyze_sentence(self, text):
            self.calls.append("analyze")

    state = AppState(pipeline=Pipe(), settings=Settings(), store=None, calibrated=False)
    state.warm_up()
    assert Pipe.calls == ["tts", "analyze"]
    assert state.ready.is_set()
    assert state.warmup_error is None


def test_analysis_warm_up_runs_before_ready_and_its_failure_is_not_fatal():
    # spaCy/G2P load lazily on the first analysis (~6 s on 2 cores,
    # benchmark_http 2026-12-17); the warm-up pays it before `ready`.
    from backend.api.dependencies import WARM_UP_SENTENCE, AppState

    class Decoder:
        def decode(self, audio):
            return [], [], []

    class Pipe:
        free_decoder = Decoder()
        texts = []

        def analyze_sentence(self, text):
            self.texts.append(text)
            raise OSError("spaCy model missing")

    state = AppState(pipeline=Pipe(), settings=Settings(), store=None, calibrated=False)
    state.warm_up()
    assert Pipe.texts == [WARM_UP_SENTENCE]
    assert state.ready.is_set()
    assert state.warmup_error is None


def test_precompute_slow_setting():
    assert Settings().precompute_slow is True
    assert Settings.from_env({}).precompute_slow is True
    assert Settings.from_env({"PAULOU_PRECOMPUTE_SLOW": "0"}).precompute_slow is False
