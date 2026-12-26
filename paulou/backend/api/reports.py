"""Learner reports on disk (Decision Log D80).

One folder per report, `<reports dir>/<UTC date>_<report id>/`, holding
`report.json` and, for a report about a result, the recording exactly as the
browser sent it. On the Hugging Face Space the reports dir is a private
Storage Bucket mounted as a folder; this module only sees a folder.

The recording is a person's voice: it is stored only when the learner pressed
the send button under the text that says so, and `delete_expired` enforces
the "6 months at most" of that text.

Files are written once, front to back, with no rename and no rewrite: that is
what a mounted bucket supports. `report.json` is written LAST, so a folder
without it is an interrupted report.
"""

import json
import logging
import re
import secrets
import shutil
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

logger = logging.getLogger("paulou.api")

RETENTION_DAYS = 180  # the interface promises "6 months at most" (frontend/src/Report.tsx)

_VERSION_FILE = Path(__file__).resolve().parent.parent / "VERSION"
_ID_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no I/O/0/1: read aloud or copied by hand
_FOLDER_RE = re.compile(r"(\d{4}-\d{2}-\d{2})_[A-Z0-9]+")
_EXTENSIONS = {"audio/webm": "webm", "audio/mp4": "mp4", "audio/ogg": "ogg", "audio/wav": "wav"}


def code_version(path: Path = _VERSION_FILE) -> str:
    """The git commit the Space was built from (written by
    space/sync_to_space.py), or "unknown" when the file is missing."""
    try:
        return path.read_text(encoding="utf-8").strip() or "unknown"
    except OSError:
        return "unknown"


def audio_file_name(content_type: str | None) -> str:
    base = (content_type or "").split(";")[0].strip().lower()
    return f"recording.{_EXTENSIONS.get(base, 'bin')}"


def save_report(
    reports_dir: Path,
    record: dict,
    audio: bytes | None = None,
    audio_type: str | None = None,
    now: datetime | None = None,
) -> str:
    """Write one report and return its id. Raises OSError when it could not
    be written completely; what was written is then removed."""
    now = now or datetime.now(timezone.utc)
    report_id = "".join(secrets.choice(_ID_ALPHABET) for _ in range(8))
    folder = reports_dir / f"{now.date().isoformat()}_{report_id}"
    audio_file = audio_file_name(audio_type) if audio is not None else None
    full = {
        "id": report_id,
        "created_at": now.isoformat(timespec="seconds"),
        "code_version": code_version(),
        "audio_file": audio_file,
        **record,
    }
    try:
        folder.mkdir(parents=True)
        if audio_file is not None:
            (folder / audio_file).write_bytes(audio)
        (folder / "report.json").write_text(
            json.dumps(full, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except OSError:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return report_id


def delete_expired(reports_dir: Path, today: date | None = None) -> list[str]:
    """Delete reports older than `RETENTION_DAYS`; returns the folder names.
    Anything not named like a report is left alone. A folder that cannot be
    deleted is logged and tried again next time."""
    if not reports_dir.is_dir():
        return []
    oldest = (today or datetime.now(timezone.utc).date()) - timedelta(days=RETENTION_DAYS)
    deleted = []
    for folder in sorted(reports_dir.iterdir()):
        match = _FOLDER_RE.fullmatch(folder.name)
        if not match or not folder.is_dir():
            continue
        try:
            if date.fromisoformat(match.group(1)) >= oldest:
                continue
            shutil.rmtree(folder)
            deleted.append(folder.name)
        except (OSError, ValueError):
            logger.exception("could not delete the expired report %s", folder.name)
    return deleted
