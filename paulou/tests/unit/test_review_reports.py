"""experiments/runners/review_reports.py with the stub pipeline (D80)."""

from backend.api.mappers import to_attempt_response, to_sentence_response
from backend.api.reports import save_report
from experiments.runners.review_reports import find_same_words, load_reports, main
from tests.api.conftest import LETTER_STATS, StubPipeline, wav_bytes


def _pipe():
    return StubPipeline(phone_stats=dict(LETTER_STATS))


def _report(text="Bonjour les petits amis", **changes):
    pipe = _pipe()
    sentence = pipe.analyze_sentence(text)
    units = sentence.chunks[1].units
    results = pipe.score_attempt(units, wav_bytes(500))
    return {
        "kind": "result", "typed_text": text, "tab": "1", "unit_id": units[0].id, "issues": [],
        "sentence": to_sentence_response("x", sentence).model_dump(),
        "attempt": to_attempt_response("x", 1, None, results, False).model_dump(), **changes,
    }


def _run(tmp_path, *args):
    out = tmp_path / "reports.html"
    assert main(["--reports-dir", str(tmp_path / "reports"), "--out", str(out), *args], make_pipeline=_pipe) == 0
    return out.read_text(encoding="utf-8")


def test_an_unchanged_answer_is_marked_same_and_a_fixed_one_changed(tmp_path):
    fixed = _report()
    fixed["attempt"]["results"][0]["ops"][0]["kind"] = "D"  # what the learner saw before a fix
    save_report(tmp_path / "reports", _report(), wav_bytes(500), "audio/wav")
    save_report(tmp_path / "reports", fixed, wav_bytes(500), "audio/wav")
    page = _run(tmp_path)
    assert page.count("<article class='same'>") == 1 and page.count("<article class='changed'>") == 1
    assert "Result: petits" in page and 'src="reports/' in page


def test_text_from_a_report_is_escaped(tmp_path):
    text = "<script>alert(1)</script> les petits amis"
    save_report(tmp_path / "reports", _report(typed_text=text, kind="lesson", issues=["audio"]))
    page = _run(tmp_path, "--no-rerun")
    assert "<script>" not in page and "&lt;script&gt;" in page


def test_one_broken_report_does_not_hide_the_others(tmp_path):
    save_report(tmp_path / "reports", _report(), b"not audio", "audio/webm")
    save_report(tmp_path / "reports", _report(kind="lesson", issues=[]))
    (tmp_path / "reports" / "2026-12-26_INTERRUPTED").mkdir()
    assert len(load_reports(tmp_path / "reports")) == 2
    page = _run(tmp_path)
    assert "2 reports" in page and "failed: AudioDecodeError" in page


def test_find_same_words_uses_the_occurrence_closest_to_the_reported_one():
    units = [u for c in _pipe().analyze_sentence("les amis et les amis").chunks for u in c.units]
    assert find_same_words(units, ["les", "amis"], near=0) == units[0:2]
    assert find_same_words(units, ["les", "amis"], near=3) == units[3:5]
    assert find_same_words(units, ["amis", "les"]) is None
