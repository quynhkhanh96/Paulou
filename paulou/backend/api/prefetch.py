"""Download and load every model once, at image build time (D75).

A Hugging Face Space has no persistent disk by default: anything downloaded
at runtime is downloaded again after every restart or wake-up. Running this
during `docker build` stores Lexique400 (D73), the wav2vec2 recognizer and
the Kokoro model and voice (D69) in the image, by going through the exact
code paths the backend uses at startup (`build_pipeline`, then the same
three warm-up steps as `AppState.warm_up`), so nothing is missed.

    python -m backend.api.prefetch     # reads the same PAULOU_* variables as the app
"""

import logging

from backend.api.dependencies import WARM_UP_SENTENCE, silence_wav

logger = logging.getLogger("paulou.prefetch")


def prefetch(pipeline) -> None:
    """Load the recognizer, the TTS and the analysis stages; raise on any failure.

    Unlike the startup warm-up, failures are fatal here: a build that could
    not fetch a model must fail, not produce an image that downloads it later.
    """
    pipeline.free_decoder.decode(silence_wav())
    logger.info("recognizer ready")
    warm_up_tts = getattr(pipeline, "warm_up_tts", None)
    if warm_up_tts is not None:
        warm_up_tts()
        logger.info("TTS ready")
    pipeline.analyze_sentence(WARM_UP_SENTENCE)
    logger.info("analysis ready")


def main() -> None:
    from backend.api.pipeline_factory import build_pipeline
    from backend.api.settings import Settings

    logging.basicConfig(level=logging.INFO)
    prefetch(build_pipeline(Settings.from_env(), {}))


if __name__ == "__main__":
    main()
