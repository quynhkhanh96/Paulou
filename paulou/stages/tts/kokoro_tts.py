"""TTS with Kokoro-82M, run locally on CPU (Decision Log D69).

Registered as `register("tts", "kokoro")`. The DEFAULT TTS for MVP since
2026-12-04 (D69); `edge_tts` (D31) and `azure_neural` stay registered as
alternatives. The word windows were not verified against a reliable
reference (see kokoro_timing.py, KNOWN LIMITS): accepted for MVP.

Model: hexgrad/Kokoro-82M (Apache-2.0), one French voice, "ff_siwis".
Weights (~330 MB) and the voice file are downloaded from Hugging Face on
first use, into the usual Hugging Face cache (HF_HOME).

API -- verified by READING kokoro 0.9.4 and misaki 0.9.4 (the sandbox this
was written in cannot reach Hugging Face, so the model itself was never
run here):
- `KPipeline(lang_code="f", repo_id=..., model=KModel(...))` is used only
  for two things: its G2P (`pipeline.g2p(text) -> (phonemes, None)`,
  misaki's `EspeakG2P("fr-fr")`, the same phonemization the model was
  trained with) and `pipeline.load_voice(voice)`. Its `__call__` is NOT
  used: for non-English text it does not return timings and may split the
  text into several pieces.
- `KModel.__call__(phonemes, ref_s, speed, return_output=True)` returns
  `Output(audio: FloatTensor @ 24 kHz, pred_dur: LongTensor)`; `ref_s` is
  `voice_pack[len(phonemes) - 1]`, as in `KPipeline.infer`.
- `speed` divides the predicted durations, so the Protocol's `rate`
  (1.0 normal, 0.7 slow, D6) is passed as is.
- Input is limited to the model's context (`KModel.context_length`, 512
  symbols with the start and end tokens). A longer phoneme string raises
  ValueError here instead of being truncated, which would cut the sentence.

Word timings come from `pred_dur` (`kokoro_timing.word_timings_from_durations`):
see that module for how and for the limits.

Output is MP3 (`pipeline.AUDIO_FORMAT`), encoded with pydub/ffmpeg from the
float waveform. ffmpeg's LAME encoder writes the encoder-delay header, so
decoding with ffmpeg (as `slice_audio` does) keeps the timeline aligned.

Thread safety: one lock around G2P + inference. FastAPI runs the sentence
endpoint in a thread pool; running two syntheses at once on the same CPU
would only make both slower (same reasoning as `decode_lock`, D52).

VERSION NOTE: written for kokoro==0.9.4 / misaki[en]==0.9.4, which require
Python < 3.13 (the backend image uses 3.11). See backend/requirements-kokoro.txt.
"""

import io
import logging
import threading

import numpy as np
from pydub import AudioSegment

from core.models import WordTiming
from core.registry import register
from stages.tts.kokoro_timing import group_text_words, word_timings_from_durations
from stages.vietnamese_letters import drop_vietnamese_marks

logger = logging.getLogger("paulou.tts")

SAMPLE_RATE = 24_000
REPO_ID = "hexgrad/Kokoro-82M"
# Hugging Face commit: a rebuild must not pick up a changed model by itself (D79).
REVISION = "f3ff3571791e39611d31c381e3a41a3af07b4987"
WEIGHTS_FILE = "kokoro-v1_0.pth"


def _to_mp3(samples: np.ndarray) -> bytes:
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype(np.int16)
    segment = AudioSegment(pcm.tobytes(), frame_rate=SAMPLE_RATE, sample_width=2, channels=1)
    buf = io.BytesIO()
    segment.export(buf, format="mp3", bitrate="64k")
    return buf.getvalue()


@register("tts", "kokoro")
class KokoroTTSProvider:
    """TTSProvider implementation running Kokoro-82M locally."""

    def __init__(self, voice: str = "ff_siwis", timing_offset_ms: int = 0):
        """`timing_offset_ms` shifts every word window later (negative =
        earlier), like EdgeTTSProvider's knob. 0 until the local check says
        otherwise."""
        self.voice = voice
        self.timing_offset_ms = timing_offset_ms
        self._lock = threading.Lock()
        self._model = None
        self._g2p = None
        self._pack = None

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        # Imported here so that registering this provider (pipeline.py's
        # lazy import) does not need torch or kokoro installed.
        from huggingface_hub import hf_hub_download
        from kokoro import KModel, KPipeline

        # kokoro has no `revision` argument: fetch the three files here and
        # pass their paths, which it accepts in place of its own downloads.
        def fetch(filename: str) -> str:
            return hf_hub_download(repo_id=REPO_ID, filename=filename, revision=REVISION)

        model = (
            KModel(repo_id=REPO_ID, config=fetch("config.json"), model=fetch(WEIGHTS_FILE))
            .to("cpu")
            .eval()
        )
        pipeline = KPipeline(lang_code="f", repo_id=REPO_ID, model=model, device="cpu")
        self._pack = pipeline.load_voice(fetch(f"voices/{self.voice}.pt"))
        self._g2p = pipeline.g2p
        self._model = model

    def warm_up(self) -> None:
        """Load the model (downloading it on the very first run) and run one
        short synthesis, so the first learner does not wait for it. Called
        by the backend's startup warm-up (`PaulouPipeline.warm_up_tts`)."""
        self.synthesize("Bonjour.")

    def _phonemize(self, text: str) -> str:
        return self._g2p(drop_vietnamese_marks(text))[0]

    def synthesize(self, text: str, rate: float = 1.0) -> tuple[bytes, list[WordTiming]]:
        with self._lock:
            self._ensure_loaded()
            phonemes = self._phonemize(text)
            words = group_text_words(text, phonemes, self._phonemize)
            kept = sum(1 for ch in phonemes if ch in self._model.vocab)
            if not kept:
                raise ValueError(f"Nothing to synthesize in {text!r}")
            if kept + 2 > self._model.context_length or len(phonemes) > len(self._pack):
                raise ValueError(
                    f"Sentence too long for Kokoro ({kept} phoneme symbols, "
                    f"limit {self._model.context_length - 2})"
                )
            output = self._model(
                phonemes, self._pack[len(phonemes) - 1], rate, return_output=True
            )

        durations = [int(d) for d in output.pred_dur.reshape(-1).tolist()]
        try:
            timings = word_timings_from_durations(
                text,
                phonemes,
                durations,
                self._model.vocab,
                offset_ms=self.timing_offset_ms,
                words=words,
            )
        except ValueError as exc:
            # The audio is fine, only the place of each word is unknown (D85).
            logger.warning("no word timings: %s", exc)
            timings = []
        return _to_mp3(output.audio.numpy()), timings
