"""POST /reports: a learner disagrees with a result or a lesson (D80).

The request carries what the learner SAW (sentence, units, result), not only
ids: the prepared sentence may already have left the in-memory store, and a
report is about the answer that was on screen. Nothing here is trusted
further than being stored for a person to read.
"""

import logging

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import ValidationError

from backend.api.audio_convert import AudioDecodeError, convert_to_wav
from backend.api.dependencies import AppState, api_error, get_state, rate_limit
from backend.api.reports import delete_expired, save_report
from backend.api.schemas import ReportRequest, ReportResponse

logger = logging.getLogger("paulou.api")
router = APIRouter()


@router.post(
    "/reports", response_model=ReportResponse, dependencies=[Depends(rate_limit("report"))]
)
def create_report(
    report: str = Form(...),
    audio: UploadFile | None = File(default=None),
    state: AppState = Depends(get_state),
) -> ReportResponse:
    settings = state.settings
    if not settings.reports_enabled:
        raise api_error(404, "reports_disabled", "Reports are not available on this server.")
    if len(report.encode("utf-8")) > settings.max_report_bytes:
        raise api_error(413, "report_too_large", "The report is too large.")
    try:
        parsed = ReportRequest.model_validate_json(report)
    except ValidationError:
        raise api_error(422, "invalid_report", "The report was not valid.")
    if (parsed.kind == "result") != (audio is not None):
        raise api_error(
            422, "invalid_report", "A report about a result needs the recording; one about a lesson has none."
        )

    data = None
    if audio is not None:
        data = audio.file.read(settings.max_report_audio_bytes + 1)
        if len(data) > settings.max_report_audio_bytes:
            raise api_error(413, "audio_too_large", "The recording is too large.")
        try:  # only real, short recordings are stored
            duration_ms = convert_to_wav(data).duration_ms
        except AudioDecodeError:
            raise api_error(422, "bad_audio", "The recording could not be read as audio.")
        if duration_ms > settings.max_audio_ms:
            raise api_error(422, "audio_too_long", "The recording is too long.")

    try:
        report_id = save_report(
            settings.reports_dir,
            parsed.model_dump(),
            data,
            audio.content_type if audio is not None else None,
        )
    except OSError:
        logger.exception("could not store a report")
        raise api_error(500, "report_failed", "The report could not be saved. Please try again later.")
    logger.info("report %s stored (%s)", report_id, parsed.kind)
    state.background.submit(delete_expired, settings.reports_dir)
    return ReportResponse(report_id=report_id)
