"""ASGI app with the stub pipeline, for the browser smoke test
(frontend/e2e/smoke.mjs). NOT used by pytest. Run from the package directory:

    uvicorn tests.api.e2e_app:app --port 8000
"""

import tempfile
from pathlib import Path

from backend.api.main import create_app
from backend.api.settings import Settings
from tests.api.conftest import LETTER_STATS, StubPipeline

# Reports (D80) go to a new temporary folder on every start.
settings = Settings(reports_dir=Path(tempfile.mkdtemp(prefix="paulou-reports-")))
app = create_app(StubPipeline(phone_stats=dict(LETTER_STATS)), settings, calibrated=False, warm_up=True)
