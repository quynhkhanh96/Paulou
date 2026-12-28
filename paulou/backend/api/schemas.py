"""API request/response schemas (Decision Log D14).

Separate from `core/models.py` on purpose: the API contract with the
frontend must not change when core models evolve, and responses must not
leak internal detail. What is NOT exposed: decoder confidence values and
the unit-level / op-level scores while the calibration table is a
placeholder (D24, D50, D53) -- `score` fields exist but are None until a
real `phone_stats` file is loaded, so the frontend needs no change then.
"""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

UnitType = Literal["single", "liaison_group", "elision_group"]
OpType = Literal["match", "substitution", "insertion", "deletion"]


class SentenceRequest(BaseModel):
    text: str = Field(min_length=1)


class UnitDTO(BaseModel):
    id: str
    type: UnitType
    words: list[str]
    phonemes: list[str]
    ipa: str
    liaison_consonant: str | None
    scoring_focus: str


class ChunkDTO(BaseModel):
    index: int
    text: str
    units: list[UnitDTO]


class SentenceResponse(BaseModel):
    sentence_id: str
    text: str
    chunks: list[ChunkDTO]
    # False: only the whole sentence can be played, not its chunks and units (D85).
    parts_audio: bool = True


OpKind = Literal["M", "S_near", "S", "D", "I"]


class OpDTO(BaseModel):
    op_type: OpType
    # M match, S_near close substitution, S far substitution, D deletion, I insertion (D64)
    kind: OpKind
    near_reasons: list[str] = []  # reason codes; only for S_near (may be empty)
    canonical_phoneme: str | None
    decoded_phoneme: str | None
    start_ms: int | None
    end_ms: int | None
    score: int | None  # None until calibration stats are real


class UnitResultDTO(BaseModel):
    unit_id: str
    score: int | None  # None until calibration stats are real
    feedback_text: str
    ops: list[OpDTO]  # canonical order; insertions sit between the ops they follow


class AttemptResponse(BaseModel):
    sentence_id: str
    chunk_index: int | None
    unit_id: str | None
    whole_sentence: bool = False
    calibrated: bool
    results: list[UnitResultDTO]


class HealthResponse(BaseModel):
    status: Literal["warming_up", "ready", "error"]
    calibrated: bool
    detail: str | None = None
    reports_enabled: bool = False  # the frontend shows the report buttons (D80)


# What looks or sounds wrong in a lesson, in the learner's terms. Optional and
# without a position: a report is voluntary, so it asks for little (D80, D81).
LessonIssue = Literal["split", "pronunciation", "audio"]


class ReportRequest(BaseModel):
    kind: Literal["result", "lesson"]
    typed_text: str = Field(min_length=1, max_length=1000)  # before normalization (D68)
    sentence: SentenceResponse  # as shown
    # What was selected when the report was sent: a free hint of where to look.
    tab: str | None = Field(default=None, max_length=20)
    unit_id: str | None = Field(default=None, max_length=40)
    # kind="result": the whole attempt on screen; `unit_id` is the unit disagreed with.
    attempt: AttemptResponse | None = None
    # kind="lesson"
    issues: list[LessonIssue] = Field(default=[], max_length=3)

    @model_validator(mode="after")
    def _matches_its_kind(self) -> "ReportRequest":
        if self.kind == "result":
            if self.attempt is None or self.issues:
                raise ValueError("a result report has an attempt and no issues")
            if self.unit_id not in {r.unit_id for r in self.attempt.results}:
                raise ValueError("unit_id must be one of the attempt's units")
        elif self.attempt is not None:
            raise ValueError("a lesson report has no attempt")
        return self


class ReportResponse(BaseModel):
    report_id: str


class ApiErrorBody(BaseModel):
    code: str
    message: str
