"""Backend settings, read once from environment variables.

Holds paths and limits only -- never secrets. API keys (GEMINI_API_KEY) are
read by the stage implementations themselves (Codebase Conventions,
"Configuration and secrets"). Which implementation runs per stage is
`core.config.PipelineConfig`, not this class.

Environment variables (all optional):
- PAULOU_LEXIQUE_PATH     Lexique400 file (default data/Lexique400.tsv)
- PAULOU_LEXIQUE_AUTO_DOWNLOAD  "1" to download Lexique400 into PAULOU_LEXIQUE_PATH
                          at startup when it is missing (default off; on in
                          docker-compose.yml) (D73)
- PAULOU_LEXIQUE_URL      where to download it from (default: lexique.org's
                          Lexique400.tsv) (D73)
- PAULOU_CACHE_DIR        parent of the TTS and parser caches (default data/cache)
- PAULOU_PHONE_STATS_PATH calibration table JSON; unset = placeholder stats (D50/D53)
- PAULOU_TIMING_OFFSET_MS edge-tts word-timing shift (default 50, D49)
- PAULOU_CORS_ORIGINS     comma-separated allowed origins (default: Vite dev server)
- PAULOU_TTS_LIMIT_PER_MINUTE / PAULOU_TTS_LIMIT_PER_HOUR
                          per-client limits on sentence preparation and guide
                          audio (default 20 / 200; 0 = off) (D71)
- PAULOU_ATTEMPT_LIMIT_PER_MINUTE / PAULOU_ATTEMPT_LIMIT_PER_HOUR
                          per-client limits on scoring (default 30 / 300; 0 = off) (D71)
- PAULOU_REPORTS_DIR      folder that stores learners' reports, recordings
                          included; unset = no report buttons (D80)
- PAULOU_REPORT_LIMIT_PER_MINUTE / PAULOU_REPORT_LIMIT_PER_HOUR
                          per-client limits on reports (default 5 / 30; 0 = off) (D80)
- PAULOU_PRECOMPUTE_SLOW  "0" to make the slow reference pass only when it is
                          first requested, as before D72 (default: made in the
                          background right after a sentence is prepared)
- PAULOU_STATIC_DIR       built frontend (index.html + assets) to serve at "/"
                          from this app; unset = API only, as with docker compose,
                          where nginx serves the frontend (D75, Hugging Face Space)
- PAULOU_TRUST_FORWARDED_FOR  "1" to key rate limits on the rightmost
                          X-Forwarded-For address; only behind one trusted
                          reverse proxy (default off) (D71)
"""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    lexique_path: Path = Path("data/Lexique400.tsv")
    lexique_auto_download: bool = False  # D73
    lexique_url: str = "https://lexique.org/databases/Lexique400/Lexique400.tsv"  # D73
    cache_dir: Path = Path("data/cache")
    phone_stats_path: Path | None = None
    timing_offset_ms: int = 50
    slow_rate: float = 0.7  # D6
    precompute_slow: bool = True  # D72: slow pass made in the background after preparation
    max_text_chars: int = 300
    max_guide_text_chars: int = 40  # D62: a word or a short phrase, not free text
    max_audio_bytes: int = 15 * 1024 * 1024
    min_audio_ms: int = 300
    max_audio_ms: int = 45_000
    store_capacity: int = 32
    cors_origins: tuple[str, ...] = ("http://localhost:5173",)
    # D71: per-client rate limits (0 = off).
    tts_limit_per_minute: int = 20
    tts_limit_per_hour: int = 200
    attempt_limit_per_minute: int = 30
    attempt_limit_per_hour: int = 300
    trust_forwarded_for: bool = False
    static_dir: Path | None = None  # D75: single-container deployment
    # D80: learner reports, off unless the folder is set.
    reports_dir: Path | None = None
    max_report_bytes: int = 200_000
    max_report_audio_bytes: int = 3 * 1024 * 1024  # 45 s of browser audio is well under 1 MB
    report_limit_per_minute: int = 5
    report_limit_per_hour: int = 30

    @property
    def reports_enabled(self) -> bool:
        return self.reports_dir is not None

    @property
    def tts_cache_dir(self) -> Path:
        return self.cache_dir / "tts"

    @property
    def parser_cache_dir(self) -> Path:
        return self.cache_dir / "parser"

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "Settings":
        env = os.environ if env is None else env
        defaults = cls()
        stats = env.get("PAULOU_PHONE_STATS_PATH")
        origins = env.get("PAULOU_CORS_ORIGINS")
        return cls(
            lexique_path=Path(env.get("PAULOU_LEXIQUE_PATH", defaults.lexique_path)),
            lexique_auto_download=env.get("PAULOU_LEXIQUE_AUTO_DOWNLOAD", "").strip().lower()
            in ("1", "true", "yes"),
            lexique_url=env.get("PAULOU_LEXIQUE_URL", "").strip() or defaults.lexique_url,
            cache_dir=Path(env.get("PAULOU_CACHE_DIR", defaults.cache_dir)),
            phone_stats_path=Path(stats) if stats else None,
            timing_offset_ms=int(env.get("PAULOU_TIMING_OFFSET_MS", defaults.timing_offset_ms)),
            cors_origins=(
                tuple(o.strip() for o in origins.split(",") if o.strip())
                if origins
                else defaults.cors_origins
            ),
            tts_limit_per_minute=int(
                env.get("PAULOU_TTS_LIMIT_PER_MINUTE", defaults.tts_limit_per_minute)
            ),
            tts_limit_per_hour=int(env.get("PAULOU_TTS_LIMIT_PER_HOUR", defaults.tts_limit_per_hour)),
            attempt_limit_per_minute=int(
                env.get("PAULOU_ATTEMPT_LIMIT_PER_MINUTE", defaults.attempt_limit_per_minute)
            ),
            attempt_limit_per_hour=int(
                env.get("PAULOU_ATTEMPT_LIMIT_PER_HOUR", defaults.attempt_limit_per_hour)
            ),
            trust_forwarded_for=env.get("PAULOU_TRUST_FORWARDED_FOR", "").strip().lower()
            in ("1", "true", "yes"),
            precompute_slow=env.get("PAULOU_PRECOMPUTE_SLOW", "1").strip().lower()
            not in ("0", "false", "no"),
            static_dir=Path(env["PAULOU_STATIC_DIR"]) if env.get("PAULOU_STATIC_DIR") else None,
            reports_dir=Path(env["PAULOU_REPORTS_DIR"]) if env.get("PAULOU_REPORTS_DIR") else None,
            report_limit_per_minute=int(
                env.get("PAULOU_REPORT_LIMIT_PER_MINUTE", defaults.report_limit_per_minute)
            ),
            report_limit_per_hour=int(
                env.get("PAULOU_REPORT_LIMIT_PER_HOUR", defaults.report_limit_per_hour)
            ),
        )
