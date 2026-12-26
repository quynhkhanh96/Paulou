"""D80: learners' reports."""

import json
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from backend.api.reports import RETENTION_DAYS, audio_file_name, code_version, delete_expired, save_report
from backend.api.settings import Settings
from tests.api.conftest import FIXTURES, make_client, wav_bytes

WEBM = (FIXTURES / "browser_recording.webm").read_bytes()


@pytest.fixture
def reports_dir(tmp_path):
    return tmp_path / "reports"


@pytest.fixture
def reporting(reports_dir):
    client, _ = make_client(reports_dir=reports_dir)
    with client:
        client.app.state.paulou.ready.wait(timeout=5)
        yield client


def _lesson(client, **changes):
    sentence = client.post("/api/sentences", json={"text": "Bonjour les petits amis"}).json()
    report = {"kind": "lesson", "typed_text": "Bonjour les petits amis", "sentence": sentence,
              "tab": "1", "unit_id": None, "issues": ["split", "audio"]}
    return {**report, **changes}


def _result(client, **changes):
    report = _lesson(client)
    del report["issues"]
    attempt = client.post(
        "/api/attempts", data={"sentence_id": report["sentence"]["sentence_id"], "chunk_index": "1"},
        files={"audio": ("a", WEBM, "audio/webm")},
    ).json()
    return {**report, "kind": "result", "attempt": attempt, "unit_id": "c1_unit_0", **changes}


def _send(client, report, audio=None, audio_type="audio/webm;codecs=opus"):
    files = {"audio": ("recording", audio, audio_type)} if audio is not None else None
    return client.post("/api/reports", data={"report": json.dumps(report)}, files=files)


def _stored(reports_dir):
    return sorted(p for p in reports_dir.iterdir()) if reports_dir.exists() else []


def test_result_report_stores_the_recording_and_what_the_learner_saw(reporting, reports_dir):
    report = _result(reporting)
    response = _send(reporting, report, WEBM)

    assert response.status_code == 200
    [folder] = _stored(reports_dir)
    assert folder.name.endswith("_" + response.json()["report_id"])
    assert (folder / "recording.webm").read_bytes() == WEBM  # untouched, so it can be scored again
    saved = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    assert saved["audio_file"] == "recording.webm"
    assert (saved["unit_id"], saved["attempt"], saved["sentence"]) == (
        "c1_unit_0", report["attempt"], report["sentence"],
    )


def test_lesson_report_keeps_the_typed_text_and_the_issues_without_audio(reporting, reports_dir):
    # The typed text matters: "15/03/2026" is already spelled out in `sentence`.
    response = _send(reporting, _lesson(reporting, typed_text="Le 15/03/2026"))

    assert response.status_code == 200
    [folder] = _stored(reports_dir)
    assert [p.name for p in folder.iterdir()] == ["report.json"]
    saved = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    assert (saved["typed_text"], saved["issues"], saved["audio_file"]) == (
        "Le 15/03/2026", ["split", "audio"], None,
    )


def test_reports_work_after_the_sentence_left_the_store(reporting, reports_dir):
    report = _lesson(reporting)
    reporting.app.state.paulou.store._items.clear()
    assert _send(reporting, report).status_code == 200


@pytest.mark.parametrize(
    "changes, audio",
    [
        ({"issues": ["nonsense"]}, None),
        ({"typed_text": ""}, None),
        ({}, WEBM),  # a lesson report must never carry a recording
    ],
)
def test_invalid_lesson_reports_are_refused_and_not_stored(reporting, reports_dir, changes, audio):
    assert _send(reporting, _lesson(reporting, **changes), audio).status_code == 422
    assert _stored(reports_dir) == []


def test_invalid_result_reports_are_refused_and_not_stored(reporting, reports_dir):
    assert _send(reporting, _result(reporting)).status_code == 422  # no recording
    assert _send(reporting, _result(reporting, unit_id="c0_unit_0"), WEBM).status_code == 422  # not scored
    assert _send(reporting, _result(reporting), b"not audio").json()["detail"]["code"] == "bad_audio"
    assert _stored(reports_dir) == []


def test_size_limits(reports_dir):
    client, _ = make_client(
        reports_dir=reports_dir, max_report_audio_bytes=1000, max_audio_ms=500
    )
    with client:
        client.app.state.paulou.ready.wait(timeout=5)
        report = _lesson(client)
        big = {**report, "typed_text": "a" * 250_000}
        assert _send(client, big).status_code == 413
    client, _ = make_client(reports_dir=reports_dir, max_report_audio_bytes=1000)
    with client:
        client.app.state.paulou.ready.wait(timeout=5)
        assert _send(client, _result(client), wav_bytes(1000)).status_code == 413
    assert _stored(reports_dir) == []


def test_reports_have_their_own_rate_limit(reports_dir):
    client, _ = make_client(reports_dir=reports_dir, report_limit_per_minute=1)
    with client:
        report = _lesson(client)
        assert _send(client, report).status_code == 200
        refused = _send(client, report)
        assert (refused.status_code, refused.json()["detail"]["code"]) == (429, "rate_limited")


def test_a_failed_write_is_reported_to_the_learner(reporting, reports_dir):
    report = _lesson(reporting)
    reports_dir.parent.mkdir(exist_ok=True)
    reports_dir.write_text("a file where the folder should be")
    response = _send(reporting, report)
    assert (response.status_code, response.json()["detail"]["code"]) == (500, "report_failed")


def test_an_interrupted_write_leaves_nothing_behind(reports_dir, monkeypatch):
    def fail(self, *args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(Path, "write_text", fail)
    with pytest.raises(OSError):
        save_report(reports_dir, {}, WEBM, "audio/webm")
    assert _stored(reports_dir) == []


def test_reports_are_off_without_a_folder():
    client, _ = make_client()
    with client:
        assert client.get("/api/health").json()["reports_enabled"] is False
        assert _send(client, _lesson(client)).json()["detail"]["code"] == "reports_disabled"


def test_health_says_when_reports_are_on(reporting):
    assert reporting.get("/api/health").json()["reports_enabled"] is True


def test_a_lesson_report_needs_no_issue(reporting, reports_dir):
    assert _send(reporting, _lesson(reporting, issues=[])).status_code == 200
    assert len(_stored(reports_dir)) == 1


def test_expired_reports_are_deleted_and_nothing_else(reports_dir):
    old = save_report(reports_dir, {}, WEBM, "audio/webm", now=datetime(2026, 1, 1, tzinfo=timezone.utc))
    save_report(reports_dir, {}, now=datetime(2026, 6, 1, tzinfo=timezone.utc))
    (reports_dir / "2020-notes").mkdir()

    assert delete_expired(reports_dir, today=date(2026, 6, 30)) == []  # day 180: kept
    assert delete_expired(reports_dir, today=date(2026, 7, 1)) == [f"2026-01-01_{old}"]
    assert len(_stored(reports_dir)) == 2
    assert RETENTION_DAYS <= 181  # "6 months at most" in frontend/src/Report.tsx


def test_expired_reports_are_deleted_at_startup(reports_dir):
    save_report(reports_dir, {}, now=datetime(2020, 1, 1, tzinfo=timezone.utc))
    client, _ = make_client(reports_dir=reports_dir)
    with client:
        client.app.state.paulou.background.submit(lambda: None).result(timeout=5)  # one worker: runs after
        assert _stored(reports_dir) == []


def test_file_names_and_version(tmp_path):
    assert audio_file_name("audio/mp4") == "recording.mp4"
    assert audio_file_name("../../etc/passwd") == audio_file_name(None) == "recording.bin"
    assert code_version(tmp_path / "missing") == "unknown"
    (tmp_path / "VERSION").write_text("abc123\n")
    assert code_version(tmp_path / "VERSION") == "abc123"


def test_settings_from_env():
    env = {"PAULOU_REPORTS_DIR": "/reports", "PAULOU_REPORT_LIMIT_PER_HOUR": "7"}
    settings = Settings.from_env(env)
    assert settings.reports_enabled and settings.reports_dir == Path("/reports")
    assert (settings.report_limit_per_minute, settings.report_limit_per_hour) == (5, 7)
    assert not Settings.from_env({}).reports_enabled
