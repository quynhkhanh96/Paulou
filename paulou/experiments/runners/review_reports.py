"""Read learners' reports (Decision Log D80), run them through the CURRENT code,
and write one page to go through them.

    hf buckets sync hf://buckets/<user>/<bucket> data/reports --delete
    python -m experiments.runners.review_reports

writes data/reports.html: per report, what the learner saw next to what the
code in this folder answers now, with the recording to listen to. After a fix,
run it again to see which reports changed. `--no-rerun` only shows what was
stored (no model needed).

Needs the same models as pipeline_cli. `--delete` in the sync matters: a
report deleted from the bucket must also leave this computer. Reports past
their retention are deleted from the folder on every run.
"""

import argparse
import html
import json
import os
import sys
from pathlib import Path

from backend.api.reports import delete_expired

def load_reports(reports_dir: Path) -> list[tuple[Path, dict]]:
    """(folder, report) newest first. Interrupted or unreadable ones are
    named on stderr and skipped."""
    found = []
    for folder in reports_dir.iterdir():
        if not folder.is_dir():
            continue
        try:
            report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"skipped {folder.name}: {exc}", file=sys.stderr)
            continue
        found.append((folder, report))
    return sorted(found, key=lambda item: item[1]["created_at"], reverse=True)


def attempted_units(report: dict) -> list[dict]:
    """The units (as shown to the learner) that the recording was scored on."""
    wanted = {r["unit_id"] for r in report["attempt"]["results"]}
    return [u for c in report["sentence"]["chunks"] for u in c["units"] if u["id"] in wanted]


def find_same_words(units: list, words: list[str], near: int = 0) -> list | None:
    """The run of consecutive `units` that spells exactly `words`, or None when
    the current code groups the words so that no run does. When the words occur
    several times, the run starting closest to word number `near`."""
    starts = []
    position = 0
    for i, unit in enumerate(units):
        spelled: list[str] = []
        for j in range(i, len(units)):
            spelled += units[j].words
            if spelled == words:
                starts.append((abs(position - near), i, j + 1))
            if len(spelled) >= len(words):
                break
        position += len(unit.words)
    if not starts:
        return None
    _, i, j = min(starts)
    return units[i:j]


def rerun(pipe, folder: Path, report: dict) -> dict:
    """What the current code answers: {"sentence", "results" | None, "note"}."""
    from backend.api.audio_convert import convert_to_wav
    from backend.api.mappers import normalize_text, to_sentence_response, to_unit_result_dto
    from backend.api.phone_stats import fill_placeholder_stats

    sentence = pipe.analyze_sentence(normalize_text(report["typed_text"]))
    answer = {
        "sentence": to_sentence_response("", sentence).model_dump(), "results": None, "note": "",
    }
    if report["kind"] != "result":
        return answer
    old_units = attempted_units(report)
    all_old = [u for c in report["sentence"]["chunks"] for u in c["units"]]
    near = sum(len(u["words"]) for u in all_old[: all_old.index(old_units[0])])
    units = find_same_words(
        [u for c in sentence.chunks for u in c.units], [w for u in old_units for w in u["words"]], near
    )
    if units is None:
        answer["note"] = "not scored again: the current code groups these words differently"
        return answer
    wav = convert_to_wav((folder / report["audio_file"]).read_bytes()).wav
    fill_placeholder_stats(pipe.phone_stats, units)
    answer["results"] = [
        to_unit_result_dto(r, calibrated=False).model_dump() for r in pipe.score_attempt(units, wav)
    ]
    return answer


def format_op(op: dict) -> str:
    canonical, decoded = op["canonical_phoneme"], op["decoded_phoneme"]
    return {
        "M": canonical, "S_near": f"{canonical}≈{decoded}", "S": f"{canonical}→{decoded}",
        "D": f"−{canonical}", "I": f"+{decoded}",
    }[op["kind"]]


def lesson_lines(sentence: dict) -> list[str]:
    """One line per chunk: words and sounds of each unit."""
    return [
        "  ".join(f"{'‿'.join(u['words'])} /{u['ipa']}/" for u in chunk["units"])
        for chunk in sentence["chunks"]
    ]


def result_lines(sentence: dict, results: list[dict]) -> list[tuple[str, str]]:
    """(words, sounds) per scored unit."""
    words = {u["id"]: " ".join(u["words"]) for c in sentence["chunks"] for u in c["units"]}
    return [
        (words.get(r["unit_id"], r["unit_id"]), " ".join(format_op(op) for op in r["ops"]))
        for r in results
    ]


def render(items: list[tuple[Path, dict, dict | None]], page_dir: Path) -> str:
    """The whole page. Everything read from a report is escaped: it was sent
    by anyone on the internet."""
    esc = html.escape

    def lesson(sentence):
        return "<br>".join(esc(line) for line in lesson_lines(sentence))

    def results(sentence, res, flagged=None):
        return "".join(
            f"<p{' class=flag' if words == flagged else ''}><b>{esc(words)}</b> <span>{esc(ops)}</span></p>"
            for words, ops in result_lines(sentence, res)
        )

    cards = []
    for folder, report, now in items:
        shown = report["sentence"]
        is_result = report["kind"] == "result"
        if is_result:
            unit = next((u for u in attempted_units(report) if u["id"] == report["unit_id"]), None)
            flagged = " ".join(unit["words"]) if unit else "?"
            title = f"Result: {flagged}"
            before = results(shown, report["attempt"]["results"], flagged)
        else:
            flagged = None
            title = "Lesson: " + (", ".join(report["issues"]) or "nothing chosen")
            before = lesson(shown)
        after, state = "<p>not run</p>", ""
        if now is not None:
            if "error" in now:
                after, state = f"<p>failed: {esc(now['error'])}</p>", "failed"
            elif is_result and now["results"] is None:
                after, state = f"<p>{esc(now['note'])}</p>{lesson(now['sentence'])}", "changed"
            else:
                after = results(now["sentence"], now["results"], flagged) if is_result else lesson(now["sentence"])
                state = "same" if after == before else "changed"
        audio = ""
        if report.get("audio_file"):
            path = os.path.relpath(folder / Path(report["audio_file"]).name, page_dir)
            audio = f'<audio controls preload="none" src="{esc(Path(path).as_posix())}"></audio>'
        cards.append(
            f"<article class='{state}'><h2>{esc(title)} <small>{state}</small></h2>"
            f"<p class=typed>{esc(report['typed_text'])}</p>{audio}"
            f"<div class=two><section><h3>The learner saw</h3>{before}</section>"
            f"<section><h3>This code now</h3>{after}</section></div>"
            f"<footer>{esc(report['id'])} · {esc(report['created_at'])} · code {esc(report['code_version'])}"
            f" · on screen: tab {esc(str(report.get('tab')))}, unit {esc(str(report.get('unit_id')))}</footer></article>"
        )
    return (
        "<!DOCTYPE html><html lang=en><meta charset=utf-8><title>Paulou reports</title><style>"
        "body{font:16px/1.5 system-ui,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem;background:#fdf6e6;color:#23262f}"
        "article{background:#fffdf8;border:1px solid #e6cfb4;border-radius:12px;padding:1rem 1.2rem;margin:1rem 0}"
        "h2{font-size:1.1rem;margin:0}h3{font-size:.85rem;margin:.6rem 0 .2rem;color:#5a5f6e}small{color:#bb4530}"
        ".typed{font-size:1.25rem;margin:.3rem 0}.two{display:grid;grid-template-columns:1fr 1fr;gap:1rem}"
        "p{margin:.15rem 0}.flag{background:#fbe8b4}footer{font-size:.8rem;color:#5a5f6e;margin-top:.6rem}"
        "@media(max-width:600px){.two{grid-template-columns:1fr}}</style>"
        f"<h1>{len(items)} reports</h1><p>k = right, k≈g = close, k→t = replaced, −k = missing, +k = extra</p>"
        + "".join(cards)
    )


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reports-dir", type=Path, default=Path("data/reports"))
    parser.add_argument("--out", type=Path, default=Path("data/reports.html"))
    parser.add_argument("--no-rerun", action="store_true", help="only show what was stored")
    return parser


def build_current_pipeline():
    from backend.api.pipeline_factory import build_pipeline
    from backend.api.settings import Settings

    return build_pipeline(Settings.from_env(), {})


def main(argv: list[str] | None = None, make_pipeline=build_current_pipeline) -> int:
    args = make_parser().parse_args(argv)
    if not args.reports_dir.is_dir():
        raise SystemExit(f"{args.reports_dir} not found: download the reports first (see --help).")
    for name in delete_expired(args.reports_dir):
        print(f"deleted {name} (past its retention)")
    reports = load_reports(args.reports_dir)
    pipe = None if args.no_rerun or not reports else make_pipeline()
    items = []
    for folder, report in reports:
        now = None
        if pipe is not None:
            try:
                now = rerun(pipe, folder, report)
            except Exception as exc:  # one bad report must not hide the others
                now = {"error": f"{type(exc).__name__}: {exc}"}
        items.append((folder, report, now))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render(items, args.out.parent), encoding="utf-8")
    print(f"{len(items)} report(s) -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
