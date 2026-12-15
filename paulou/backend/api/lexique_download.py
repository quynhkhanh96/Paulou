"""Downloads Lexique400 on the first start when it is missing (D73).

Lexique400 (D30) is a 33 MB TSV that is not committed (git-ignored) and not
baked into the Docker image. With `PAULOU_LEXIQUE_AUTO_DOWNLOAD=1` (set in
docker-compose.yml), the backend fetches it once into the mounted `data/`
volume before loading it; later starts find the file and skip this.

Not a pipeline stage: a plain function with the fetch injected, so tests run
without the network. The file is written to `<name>.part` next to the target
and renamed only after its header has been checked, so an interrupted or
wrong download (an HTML error page, a moved file) never leaves a
half-written `Lexique400.tsv` that a later start would trust.
"""

import logging
import os
import shutil
import urllib.request
from collections.abc import Callable
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_LEXIQUE_URL = "https://lexique.org/databases/Lexique400/Lexique400.tsv"
# The two columns load_lexique400 reads (stages/chunk_analyzer/g2p/lexique_espeak.py).
REQUIRED_COLUMNS = ("1_Mot", "3_Phono_IPA")
_DOWNLOAD_TIMEOUT_S = 60  # per socket operation, not for the whole file

Fetch = Callable[[str, Path], None]


def fetch_url_to_file(url: str, dest: Path) -> None:
    """Stream `url` into `dest` (stdlib only; raises on HTTP errors)."""
    with urllib.request.urlopen(url, timeout=_DOWNLOAD_TIMEOUT_S) as response, open(
        dest, "wb"
    ) as out:
        shutil.copyfileobj(response, out, length=1024 * 1024)


def check_lexique_header(path: Path) -> None:
    """Raise ValueError unless the first line is a TSV header with the needed columns."""
    with open(path, encoding="utf-8", errors="replace") as f:
        header = f.readline().rstrip("\r\n").split("\t")
    missing = [c for c in REQUIRED_COLUMNS if c not in header]
    if missing:
        raise ValueError(
            f"downloaded file is not Lexique400: header lacks {', '.join(missing)} "
            f"(first columns: {header[:3]})"
        )


def ensure_lexique400(path: Path, url: str, fetch: Fetch = fetch_url_to_file) -> bool:
    """Make sure `path` holds Lexique400; download it from `url` if missing.

    Returns True if it was downloaded, False if it was already there. On any
    failure the partial file is removed and the error propagates (the
    backend does not start without its lexicon).
    """
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    logger.info("Lexique400 not found at %s: downloading %s (~33 MB, once)", path, url)
    try:
        fetch(url, partial)
        check_lexique_header(partial)
        os.replace(partial, path)
    finally:
        partial.unlink(missing_ok=True)
    logger.info("Lexique400 saved to %s", path)
    return True
