"""PipelineConfig -- selects the active implementation per stage.

Per Codebase Conventions: "PipelineConfig (in core/config.py) holds *which
implementation* is active per stage -- not secrets, not environment-
specific paths... should be safe to log or commit as a default file."

Differs from the Architecture Spec's original illustrative example in two
ways, both discussed in chat:
- No `gop_scorer` field. `GOPScorer` has been dormant/obsolete since D36
  (the single free-decode pipeline replaced the two-branch GOP design) --
  including it here would wrongly imply it's still wired into anything.
- `free_decoder` defaults to "wav2vec2_cnam", not a placeholder -- chosen
  from real data (D47's canonicalizer-bias comparison against
  "wav2vec2_bofenghuang"), not arbitrarily.

`parser` defaults to "rule_based" (D67), not the LLM parser the
Architecture Spec describes ("gemini", D27): same sentence, same chunks, no
network call and no API key.

`tts` defaults to "edge_tts" (D31), not "azure_neural" as the Architecture
Spec's original example showed -- no Azure Speech API key is currently
provisioned (same reasoning as D43's TTS-for-diagnostics decision), and
edge_tts needs no API key to run.
"""

from dataclasses import dataclass


@dataclass
class PipelineConfig:
    parser: str = "rule_based"  # D67 (reverses D27) -- deterministic, no API key;
    # "gemini" stays registered as an alternative (needs GEMINI_API_KEY)
    g2p: str = "lexique_espeak"  # D30 -- only implementation
    tts: str = "kokoro"  # D69 (MVP default since 2026-12-04; was "edge_tts", D31) --
    # 3 registered: "kokoro" runs locally (backend/requirements-kokoro.txt,
    # Python < 3.13), "edge_tts" needs network but no key, "azure_neural"
    # needs AZURE_SPEECH_KEY/REGION
    free_decoder: str = "wav2vec2_cnam"  # D47 -- chosen over "wav2vec2_bofenghuang"
    # via the real canonicalizer-bias comparison, not a placeholder