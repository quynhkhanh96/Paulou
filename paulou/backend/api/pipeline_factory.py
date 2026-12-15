"""Builds the real PaulouPipeline for the backend (and nothing else).

Imports are inside the function so that `backend.api.main` can be imported
(and tested with a stub pipeline) without spaCy, torch or any API key.
"""

from backend.api.settings import Settings
from stages.speech_assessment.calibration import PhoneStats


def build_pipeline(settings: Settings, phone_stats: dict[str, PhoneStats]):
    from core.config import PipelineConfig
    from pipeline import PaulouPipeline

    config = PipelineConfig()
    stage_kwargs: dict[str, dict] = {}

    if config.g2p == "lexique_espeak":
        from stages.chunk_analyzer.g2p.lexique_espeak import load_lexique400

        if settings.lexique_auto_download:  # D73 (on in docker-compose.yml)
            from backend.api.lexique_download import ensure_lexique400

            try:
                ensure_lexique400(settings.lexique_path, settings.lexique_url)
            except Exception as exc:
                raise RuntimeError(
                    f"Could not download Lexique400 from {settings.lexique_url} to "
                    f"{settings.lexique_path}: {exc}. Put the file there by hand, or set "
                    "PAULOU_LEXIQUE_URL."
                ) from exc
        if not settings.lexique_path.exists():
            raise RuntimeError(
                f"Lexique400 not found at {settings.lexique_path} (git-ignored, download it "
                "separately -- see SETUP.md -- or set PAULOU_LEXIQUE_AUTO_DOWNLOAD=1; "
                "override the location with PAULOU_LEXIQUE_PATH)."
            )
        stage_kwargs["g2p"] = {"lexicon": load_lexique400(settings.lexique_path)}

    if config.tts == "edge_tts":
        stage_kwargs["tts"] = {"timing_offset_ms": settings.timing_offset_ms}  # D49
    # kokoro (default, D69): no offset passed -- its windows come from the
    # model's own durations, offset 0 (kokoro_timing.py).

    # D52/D55: only the stochastic, slow LLM parser is cached. The rule-based
    # parser (D67) is deterministic and fast; caching it would only keep
    # stale chunks after a rule change.
    parser_cache_dir = str(settings.parser_cache_dir) if config.parser == "gemini" else None

    return PaulouPipeline(
        config,
        phone_stats,
        tts_cache_dir=str(settings.tts_cache_dir),  # D7
        parser_cache_dir=parser_cache_dir,
        stage_kwargs=stage_kwargs,
    )
