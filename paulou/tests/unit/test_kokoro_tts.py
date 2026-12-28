"""Wiring tests for KokoroTTSProvider (Decision Log D69) with a FAKE `kokoro`
module: no torch, no model, no network. They check what the provider does
around the model (G2P -> model call -> MP3 + word timings, length limit,
lazy loading), not the model. The real model is checked by ear
(`pipeline_cli reference "..." --out-dir out/ref`, D69).
"""

import io
import sys
import types

import numpy as np
import pytest
from pydub import AudioSegment

from stages.tts.kokoro_tts import REVISION, SAMPLE_RATE, KokoroTTSProvider

PS = "lez ɑ̃fˈɑ̃z"
TEXT = "les enfants"


class FakeTensor:
    def __init__(self, values):
        self._values = np.asarray(values)

    def numpy(self):
        return self._values

    def reshape(self, *shape):
        return FakeTensor(self._values.reshape(*shape))

    def tolist(self):
        return self._values.tolist()


class FakeModel:
    context_length = 512
    vocab = {ch: i for i, ch in enumerate(sorted(set(PS)))}
    calls: list = []

    def __init__(self, repo_id=None, config=None, model=None):
        self.repo_id = repo_id
        assert (config, model) == ("/hub/config.json", "/hub/kokoro-v1_0.pth")

    def to(self, device):
        return self

    def eval(self):
        return self

    def __call__(self, phonemes, ref_s, speed, return_output=False):
        FakeModel.calls.append((phonemes, ref_s, speed))
        kept = [ch for ch in phonemes if ch in self.vocab]
        durations = [4] + [2] * len(kept) + [3]
        n_samples = sum(durations) * 600
        return types.SimpleNamespace(
            audio=FakeTensor(np.zeros(n_samples, dtype=np.float32)), pred_dur=FakeTensor(durations)
        )


class FakePipeline:
    loads = 0

    def __init__(self, lang_code, repo_id=None, model=None, device=None):
        assert lang_code == "f"
        FakePipeline.loads += 1
        self.model = model

    def g2p(self, text):
        if text == "Bonjour.":
            return "lez", None  # one word; only the vocab matters here
        if text == "something long":
            return ("x " * 300).strip(), None
        return PS, None

    def load_voice(self, voice):
        assert voice == "/hub/voices/ff_siwis.pt"
        return [f"ref{i}" for i in range(510)]


@pytest.fixture
def fake_kokoro(monkeypatch):
    module = types.ModuleType("kokoro")
    module.KModel = FakeModel
    module.KPipeline = FakePipeline
    monkeypatch.setitem(sys.modules, "kokoro", module)

    def fake_download(repo_id, filename, revision):
        assert (repo_id, revision) == ("hexgrad/Kokoro-82M", REVISION)
        return f"/hub/{filename}"

    hub = types.ModuleType("huggingface_hub")
    hub.hf_hub_download = fake_download
    monkeypatch.setitem(sys.modules, "huggingface_hub", hub)
    FakeModel.calls = []
    FakePipeline.loads = 0
    return module


def test_synthesize_returns_mp3_and_one_timing_per_word(fake_kokoro):
    audio, timings = KokoroTTSProvider().synthesize(TEXT)
    segment = AudioSegment.from_file(io.BytesIO(audio), format="mp3")
    assert segment.frame_rate == SAMPLE_RATE
    assert [t.word for t in timings] == ["les", "enfants"]
    assert timings[0].start_ms == 100  # after the 4-frame start token
    assert timings[0].end_ms == timings[1].start_ms  # the space is split between them


def test_rate_is_passed_as_speed_and_voice_slot_follows_phoneme_length(fake_kokoro):
    KokoroTTSProvider().synthesize(TEXT, rate=0.7)
    phonemes, ref_s, speed = FakeModel.calls[0]
    assert (phonemes, speed) == (PS, 0.7)
    assert ref_s == f"ref{len(PS) - 1}"


def test_model_is_loaded_once_and_lazily(fake_kokoro):
    provider = KokoroTTSProvider()
    assert FakePipeline.loads == 0
    provider.synthesize(TEXT)
    provider.synthesize(TEXT)
    assert FakePipeline.loads == 1


def test_too_long_input_raises_instead_of_truncating(fake_kokoro, monkeypatch):
    monkeypatch.setattr(FakeModel, "vocab", {"x": 0, " ": 1})
    with pytest.raises(ValueError, match="too long"):
        KokoroTTSProvider().synthesize("something long")


def test_timing_offset_is_applied(fake_kokoro):
    _, timings = KokoroTTSProvider(timing_offset_ms=-40).synthesize(TEXT)
    assert timings[0].start_ms == 60


def test_warm_up_loads_the_model_and_runs_one_synthesis(fake_kokoro):
    provider = KokoroTTSProvider()
    provider.warm_up()
    assert FakePipeline.loads == 1
    assert len(FakeModel.calls) == 1
    provider.synthesize(TEXT)
    assert FakePipeline.loads == 1  # not loaded again


def test_words_that_cannot_be_placed_give_audio_without_timings(fake_kokoro):
    # D85: "Louis XIV" is read as three words. The audio is still good.
    audio, timings = KokoroTTSProvider().synthesize("les enfants XIV")
    assert timings == []
    assert len(AudioSegment.from_file(io.BytesIO(audio), format="mp3")) > 0


def test_vietnamese_marks_are_dropped_for_the_voice_only(fake_kokoro, monkeypatch):
    heard = []
    monkeypatch.setattr(FakePipeline, "g2p", lambda self, text: heard.append(text) or (PS, None))
    _, timings = KokoroTTSProvider().synthesize("Bonjour Nguyễn")
    assert set(heard) == {"Bonjour Nguyen"}
    assert [t.word for t in timings] == ["Bonjour", "Nguyễn"]  # as in the lesson
