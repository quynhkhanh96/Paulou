"""Unit tests for the pure helpers of experiments/runners/benchmark_http.py."""

import email.parser
import email.policy

from experiments.runners import benchmark_http as bench


def test_summarize_reports_median_p90_and_max():
    s = bench.summarize([0.5, 0.1, 0.3, 0.2, 0.4, 0.6, 0.7, 0.8, 0.9, 1.0])
    assert s == {"n": 10, "median_s": 0.55, "p90_s": 0.9, "max_s": 1.0}
    assert bench.summarize([2.0]) == {"n": 1, "median_s": 2.0, "p90_s": 2.0, "max_s": 2.0}


def test_multipart_body_parses_back_into_fields_and_file():
    body, ctype = bench.encode_multipart(
        {"sentence_id": "abc", "chunk_index": "2"}, "audio", "a.mp3", b"\x00\xffMP3", boundary="BOUND"
    )
    assert ctype == "multipart/form-data; boundary=BOUND"
    msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
        b"Content-Type: " + ctype.encode() + b"\r\n\r\n" + body
    )
    parts = {p.get_param("name", header="content-disposition"): p for p in msg.iter_parts()}
    assert parts["sentence_id"].get_content() == "abc"
    assert parts["chunk_index"].get_content() == "2"
    assert parts["audio"].get_filename() == "a.mp3"
    assert parts["audio"].get_payload(decode=True) == b"\x00\xffMP3"


def test_sentence_lists_are_all_distinct():
    # Each sentence must be new to the server, or the store/TTS cache hides the cost.
    texts = list(bench.SEQUENTIAL_SENTENCES)
    for a, b in bench.BACK_TO_BACK_PAIRS + bench.CONCURRENT_PREPARE_PAIRS:
        texts += [a, b]
    assert len(texts) == len(set(texts))


def test_format_report_has_one_row_per_series_with_data():
    report = {
        "started_at": "20261216_000000", "base_url": "http://x/api", "repeats": 1, "note": "2 vCPU",
        "series": {"prepare (sequential)": [1.0, 2.0], "empty": []},
        "sentences": [{"text": "Bonjour.", "chars": 8, "chunks": 1, "prepare_s": 1.0, "slow_wait_s": 0.5}],
    }
    text = bench.format_report(report)
    assert "Note: 2 vCPU" in text
    assert "| prepare (sequential) | 2 | 1.5 | 2.0 | 2.0 |" in text
    assert "| empty |" not in text
    assert "| Bonjour. | 8 | 1 | 1.00 | 0.50 |" in text
