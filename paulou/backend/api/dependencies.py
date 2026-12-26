"""Shared application state and FastAPI dependencies."""

import io
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
import wave
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from fastapi import Depends, HTTPException, Request

from backend.api.rate_limit import SlidingWindowLimiter, client_key, retry_after_header
from backend.api.settings import Settings
from backend.api.store import SentenceStore

if TYPE_CHECKING:  # typing only: importing pipeline pulls spaCy in at import time
    from pipeline import PaulouPipeline

logger = logging.getLogger("paulou.api")

WARM_UP_SENTENCE = "Les enfants ont acheté des pommes."  # short; touches POS, liaison, G2P


def api_error(
    status: int, code: str, message: str, headers: dict[str, str] | None = None
) -> HTTPException:
    """Error with a machine-readable `code` (the frontend switches on it) and
    a message safe to show. Internal detail goes to the log, not the body."""
    return HTTPException(
        status_code=status, detail={"code": code, "message": message}, headers=headers
    )


def silence_wav(duration_s: float = 1.0, sample_rate: int = 16_000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(b"\x00\x00" * int(duration_s * sample_rate))
    return buf.getvalue()


@dataclass
class AppState:
    pipeline: "PaulouPipeline"
    settings: Settings
    store: SentenceStore
    calibrated: bool
    # Decode is CPU-bound (torch, all threads): one at a time, otherwise
    # concurrent attempts only oversubscribe the cores (D52).
    decode_lock: threading.Lock = field(default_factory=threading.Lock)
    ready: threading.Event = field(default_factory=threading.Event)
    warmup_error: str | None = None
    # D71: "tts", "attempt" and "report" (D80) buckets, built from settings by `build_rate_limiters`.
    rate_limiters: dict[str, SlidingWindowLimiter] = field(default_factory=dict)
    # D72: background jobs (the slow reference pass). ONE worker: jobs queue
    # up instead of running several TTS passes at once on the same CPU.
    background: ThreadPoolExecutor = field(
        default_factory=lambda: ThreadPoolExecutor(max_workers=1, thread_name_prefix="background")
    )

    def warm_up(self) -> None:
        """Build the free decoder and run one decode (D52), load the TTS
        model (Kokoro, D69), then analyse one sentence (spaCy and G2P):
        stages are built lazily (D48), so without this the first attempt pays
        ~12 s and the first sentence ~40 s on a fresh install (model
        download), or ~6 s more than later ones once the models are cached.

        A failure to BUILD the decoder is fatal (`status: error`). A failure
        of the warm-up decode, or of the TTS warm-up, is logged only: sentence
        preparation will try (and report) again on the first real request.
        """
        try:
            with self.decode_lock:
                decoder = self.pipeline.free_decoder
                try:
                    decoder.decode(silence_wav())
                except Exception:
                    logger.exception("warm-up decode failed (model is loaded; continuing)")
        except Exception as exc:
            logger.exception("free decoder could not be built")
            self.warmup_error = f"{type(exc).__name__}: {exc}"
            return
        warm_up_tts = getattr(self.pipeline, "warm_up_tts", None)
        if warm_up_tts is not None:
            try:
                warm_up_tts()
                logger.info("TTS ready")
            except Exception:
                logger.exception("TTS warm-up failed (continuing; sentences will retry)")
        # spaCy (POS tagging, D26/D67), num2words and the G2P load lazily on
        # the first analysis: measured ~6 s extra on the first sentence on 2
        # cores (benchmark_http, 2026-12-17). Analyse one short sentence here
        # so the first learner does not pay it. Not fatal.
        try:
            self.pipeline.analyze_sentence(WARM_UP_SENTENCE)
            logger.info("sentence analysis ready")
        except Exception:
            logger.exception("analysis warm-up failed (continuing; sentences will retry)")
        self.ready.set()
        logger.info("free decoder ready")


def get_state(request: Request) -> AppState:
    return request.app.state.paulou


def build_rate_limiters(settings: Settings) -> dict[str, SlidingWindowLimiter]:
    """The D71 buckets, plus "report" (D80); a limit of 0 turns that window off."""
    return {
        "tts": SlidingWindowLimiter(
            [(settings.tts_limit_per_minute, 60.0), (settings.tts_limit_per_hour, 3600.0)]
        ),
        "attempt": SlidingWindowLimiter(
            [(settings.attempt_limit_per_minute, 60.0), (settings.attempt_limit_per_hour, 3600.0)]
        ),
        "report": SlidingWindowLimiter(
            [(settings.report_limit_per_minute, 60.0), (settings.report_limit_per_hour, 3600.0)]
        ),
    }


def rate_limit(bucket: str):
    """FastAPI dependency: count this request in `bucket` for its client, or
    answer 429 with Retry-After (D71). The message does not say which limit
    was hit: the frontend shows one friendly "server is busy" text anyway."""

    def check(request: Request, state: AppState = Depends(get_state)) -> None:
        limiter = state.rate_limiters.get(bucket)
        if limiter is None or not limiter.enabled:
            return
        key = client_key(
            request.client.host if request.client else None,
            request.headers.get("x-forwarded-for"),
            state.settings.trust_forwarded_for,
        )
        wait = limiter.hit(key)
        if wait is not None:
            logger.warning("rate limit (%s) hit by %s; retry in %.0f s", bucket, key, wait)
            raise api_error(
                429,
                "rate_limited",
                "The server is busy right now. Please try again in a moment.",
                headers={"Retry-After": retry_after_header(wait)},
            )

    return check
