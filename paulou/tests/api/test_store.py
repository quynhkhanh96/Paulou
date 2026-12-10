import threading
import time

import pytest

from backend.api.store import PreparedSentence, SentenceStore
from core.models import Sentence


def _prepared(text="x"):
    return PreparedSentence(sentence=Sentence(text=text, chunks=[]))


def test_get_returns_none_when_missing():
    assert SentenceStore().get("nope") is None


def test_lru_evicts_least_recently_used():
    store = SentenceStore(capacity=2)
    store.get_or_create("a", _prepared)
    store.get_or_create("b", _prepared)
    store.get("a")  # touch a: b is now the oldest
    store.get_or_create("c", _prepared)

    assert store.get("a") is not None
    assert store.get("b") is None
    assert store.get("c") is not None
    assert len(store) == 2


def test_factory_failure_stores_nothing_and_allows_retry():
    store = SentenceStore()

    def boom():
        raise RuntimeError("tts down")

    with pytest.raises(RuntimeError):
        store.get_or_create("a", boom)
    assert store.get("a") is None
    assert store.get_or_create("a", _prepared) is not None


def test_concurrent_requests_share_one_preparation():
    store = SentenceStore()
    calls = []

    def slow_factory():
        calls.append(1)
        time.sleep(0.2)
        return _prepared()

    results = []
    threads = [
        threading.Thread(target=lambda: results.append(store.get_or_create("a", slow_factory)))
        for _ in range(5)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(calls) == 1
    assert len({id(r) for r in results}) == 1


def test_reference_and_clip_are_made_once():
    item = _prepared()
    made = []
    for _ in range(3):
        item.reference("slow", lambda: made.append("ref") or "R")
        item.clip(("slow", "chunk", 0), lambda: made.append("clip") or b"c")
    assert made == ["ref", "clip"]


def test_capacity_must_be_positive():
    with pytest.raises(ValueError):
        SentenceStore(capacity=0)


def test_slow_pass_in_progress_does_not_block_the_normal_pass_or_clips():
    # D72: the slow pass runs in the background for seconds (Kokoro); clips of
    # the normal pass must still be served meanwhile.
    item = _prepared()
    item.reference("normal", lambda: "N")
    started, release = threading.Event(), threading.Event()

    def slow_make():
        started.set()
        release.wait(timeout=5)
        return "S"

    worker = threading.Thread(target=lambda: item.reference("slow", slow_make))
    worker.start()
    assert started.wait(timeout=5)
    assert item.reference("normal", lambda: "unused") == "N"
    assert item.clip(("normal", "chunk", 0), lambda: b"c") == b"c"
    assert not item.has_reference("slow")
    release.set()
    worker.join(timeout=5)
    assert item.has_reference("slow")


def test_failed_reference_is_not_stored_and_is_retried():
    item = _prepared()

    def fail():
        raise RuntimeError("tts down")

    with pytest.raises(RuntimeError):
        item.reference("slow", fail)
    assert not item.has_reference("slow")
    assert item.reference("slow", lambda: "S") == "S"
