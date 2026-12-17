"""End-to-end latency benchmark through the HTTP API (Roadmap "MVP — next work" item 4).

`benchmark_latency.py` times the pipeline in-process (and predates Kokoro,
D69). This runner times what a learner actually waits for, against a
running backend, usually the Docker one limited to the target CPU with
`docker-compose.bench.yml`:

1. first sentence after startup (includes any one-off Kokoro / spaCy cost);
2. sequential preparation: `POST /sentences`, then the wait for the
   background slow pass (D72) measured as `GET .../audio?speed=slow`
   right after; the next sentence starts only once that pass is done;
3. back-to-back preparation: a second sentence posted right after a first
   one, while the first one's slow pass runs (the D72 tradeoff);
4. scoring: `POST /attempts` with the reference audio itself (whole
   sentence and each chunk clip) -- decode time depends on audio length,
   not on who speaks (same reasoning as benchmark_latency.py);
5. concurrency: K clients scoring at once, and two clients preparing new
   sentences at once (one decode and one synthesis at a time on the
   server, `decode_lock` / Kokoro lock, so requests queue).

Standard library only, so it runs from the host with any Python >= 3.10:

    docker compose -f docker-compose.yml -f docker-compose.bench.yml up --build -d
    python experiments/runners/benchmark_http.py --base-url http://localhost:8000/api

Every sentence must be NEW to the server (in-memory store and TTS disk
cache): `docker-compose.bench.yml` puts the cache in the container's /tmp,
so restart the backend before each run (`docker compose ... restart
backend`). The rate limits (D71) must be off (the override file does it).

Not part of CI (D16).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

# Short to long; all distinct from each other and from the lists below.
SEQUENTIAL_SENTENCES = [
    "Bonjour.",
    "Les enfants ont acheté des pommes.",
    "Je voudrais un café, s'il vous plaît.",
    "Mes amis sont arrivés hier soir.",
    "Nous sommes allés au marché avec nos amis hier matin.",
    "Nous avons beaucoup travaillé cette semaine pour finir le projet.",
    "Quand il fait beau, nous allons souvent nous promener au bord de la mer avec nos enfants.",
    "Quand les étudiants sont arrivés à l'université, ils ont découvert "
    "que les cours avaient été annulés à cause de la grève.",
]
BACK_TO_BACK_PAIRS = [
    ("Il pleut depuis ce matin.", "Elle a oublié son parapluie à la maison."),
    ("On se retrouve devant la gare.", "Les anciens amis se sont revus après dix ans."),
    ("Tu as vu le dernier film ?", "Ils habitent dans un petit appartement près du parc."),
]
CONCURRENT_PREPARE_PAIRS = [
    ("Le boulanger ouvre très tôt.", "Mon voisin promène son chien tous les soirs."),
    ("Nous partons en vacances demain.", "Les oiseaux chantent dans les arbres du jardin."),
]
CONCURRENCY_LEVELS = (2, 4)


# --- pure helpers (unit-tested) ---------------------------------------------


def summarize(times: list[float]) -> dict:
    ordered = sorted(times)
    p90_index = min(len(ordered) - 1, max(0, round(0.9 * len(ordered)) - 1))
    return {
        "n": len(ordered),
        "median_s": round(statistics.median(ordered), 3),
        "p90_s": round(ordered[p90_index], 3),
        "max_s": round(ordered[-1], 3),
    }


def encode_multipart(fields: dict[str, str], file_field: str, filename: str, data: bytes,
                     boundary: str | None = None) -> tuple[bytes, str]:
    """Return (body, content_type) for a multipart/form-data request."""
    boundary = boundary or uuid.uuid4().hex
    parts: list[bytes] = []
    for name, value in fields.items():
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        )
    parts.append(
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; '
            f'filename="{filename}"\r\nContent-Type: application/octet-stream\r\n\r\n'
        ).encode()
        + data
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def format_report(report: dict) -> str:
    """Markdown tables from the report dict (one row per measured series)."""
    lines = [f"# HTTP latency benchmark — {report['started_at']}", ""]
    if report.get("note"):
        lines += [f"Note: {report['note']}", ""]
    lines += [f"Base URL: {report['base_url']}; repeats: {report['repeats']}", ""]
    lines += ["| Series | n | median (s) | p90 (s) | max (s) |", "|---|---|---|---|---|"]
    for name, series in report["series"].items():
        s = summarize(series) if series else None
        if s:
            lines.append(f"| {name} | {s['n']} | {s['median_s']} | {s['p90_s']} | {s['max_s']} |")
    lines += ["", "## Per sentence (sequential)", ""]
    lines += ["| Sentence | chars | chunks | prepare (s) | slow ready after (s) |", "|---|---|---|---|---|"]
    for row in report["sentences"]:
        lines.append(
            f"| {row['text'][:40]} | {row['chars']} | {row['chunks']} | "
            f"{row['prepare_s']:.2f} | {row['slow_wait_s']:.2f} |"
        )
    return "\n".join(lines) + "\n"


# --- HTTP ---------------------------------------------------------------------


class Client:
    def __init__(self, base_url: str, timeout_s: float = 300.0):
        self.base = base_url.rstrip("/")
        self.timeout_s = timeout_s

    def _request(self, method: str, path: str, body: bytes | None = None,
                 content_type: str | None = None) -> bytes:
        req = urllib.request.Request(self.base + path, data=body, method=method)
        if content_type:
            req.add_header("Content-Type", content_type)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            raise RuntimeError(f"{method} {path} -> HTTP {exc.code}: {detail}") from None

    def health(self) -> dict:
        return json.loads(self._request("GET", "/health"))

    def prepare(self, text: str) -> dict:
        body = json.dumps({"text": text}).encode()
        return json.loads(self._request("POST", "/sentences", body, "application/json"))

    def audio(self, sentence_id: str, speed: str = "normal", chunk: int | None = None) -> bytes:
        query = {"speed": speed}
        if chunk is not None:
            query["chunk"] = str(chunk)
        return self._request("GET", f"/sentences/{sentence_id}/audio?{urllib.parse.urlencode(query)}")

    def attempt(self, sentence_id: str, audio: bytes, chunk: int | None = None) -> dict:
        fields = {"sentence_id": sentence_id}
        if chunk is None:
            fields["whole_sentence"] = "true"
        else:
            fields["chunk_index"] = str(chunk)
        body, ctype = encode_multipart(fields, "audio", "attempt.mp3", audio)
        return json.loads(self._request("POST", "/attempts", body, ctype))


def timed(fn, *args, **kwargs):
    start = time.perf_counter()
    result = fn(*args, **kwargs)
    return result, time.perf_counter() - start


def wait_ready(client: Client, max_wait_s: float) -> float:
    start = time.perf_counter()
    while True:
        try:
            status = client.health()["status"]
        except OSError:  # server not accepting connections yet (URLError is an OSError)
            status = None
        if status == "ready":
            return time.perf_counter() - start
        if status == "error":
            raise RuntimeError("backend health reports error; see the backend log")
        if time.perf_counter() - start > max_wait_s:
            raise RuntimeError(f"backend not ready after {max_wait_s:.0f} s")
        time.sleep(1.0)


def run_in_parallel(fns) -> list[float]:
    """Start all callables at once; return each one's duration (s)."""
    durations: list[float | None] = [None] * len(fns)
    errors: list[BaseException] = []
    barrier = threading.Barrier(len(fns))

    def worker(i, fn):
        barrier.wait()
        start = time.perf_counter()
        try:
            fn()
        except BaseException as exc:  # noqa: BLE001 -- reported after join
            errors.append(exc)
        durations[i] = time.perf_counter() - start

    threads = [threading.Thread(target=worker, args=(i, fn)) for i, fn in enumerate(fns)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    if errors:
        raise errors[0]
    return [d for d in durations if d is not None]


def run(client: Client, repeats: int, log=print) -> dict:
    series: dict[str, list[float]] = {
        "first sentence: prepare": [],
        "first sentence: slow ready after": [],
        "prepare (sequential)": [],
        "slow ready after prepare": [],
        "prepare while another slow pass runs": [],
        "prepare, 2 clients at once": [],
        "score chunk clip": [],
        "score whole sentence": [],
    }
    for k in CONCURRENCY_LEVELS:
        series[f"score whole sentence, {k} clients at once"] = []
    sentence_rows = []

    log("1. first sentence")
    first, t = timed(client.prepare, SEQUENTIAL_SENTENCES[0])
    series["first sentence: prepare"].append(t)
    _, t = timed(client.audio, first["sentence_id"], "slow")
    series["first sentence: slow ready after"].append(t)

    log("2. sequential preparation")
    prepared = []
    for text in SEQUENTIAL_SENTENCES[1:]:
        resp, t_prep = timed(client.prepare, text)
        _, t_slow = timed(client.audio, resp["sentence_id"], "slow")
        series["prepare (sequential)"].append(t_prep)
        series["slow ready after prepare"].append(t_slow)
        sentence_rows.append({
            "text": text, "chars": len(text), "chunks": len(resp["chunks"]),
            "prepare_s": t_prep, "slow_wait_s": t_slow,
        })
        prepared.append(resp)
        log(f"   {t_prep:5.2f} s + slow {t_slow:5.2f} s  {text[:50]}")

    log("3. back-to-back preparation")
    for a, b in BACK_TO_BACK_PAIRS:
        client.prepare(a)  # its slow pass starts in the background
        resp_b, t = timed(client.prepare, b)
        series["prepare while another slow pass runs"].append(t)
        client.audio(resp_b["sentence_id"], "slow")  # drain the queue
        log(f"   {t:5.2f} s  {b[:50]}")

    log("4. concurrent preparation (2 clients)")
    for a, b in CONCURRENT_PREPARE_PAIRS:
        durations = run_in_parallel([lambda a=a: client.prepare(a), lambda b=b: client.prepare(b)])
        series["prepare, 2 clients at once"].extend(durations)
        for text in (a, b):  # drain both slow passes (both texts are cached now)
            client.audio(client.prepare(text)["sentence_id"], "slow")
        log(f"   {', '.join(f'{d:.2f}' for d in durations)} s")

    log("5. scoring")
    audio_cache = {}
    for resp in prepared:
        sid = resp["sentence_id"]
        audio_cache[sid] = client.audio(sid, "normal")
        clips = [client.audio(sid, "normal", chunk=i) for i in range(len(resp["chunks"]))]
        for _ in range(repeats):
            _, t = timed(client.attempt, sid, audio_cache[sid])
            series["score whole sentence"].append(t)
            for i, clip in enumerate(clips):
                _, t = timed(client.attempt, sid, clip, chunk=i)
                series["score chunk clip"].append(t)

    log("6. concurrent scoring")
    longest = prepared[-1]["sentence_id"]
    for k in CONCURRENCY_LEVELS:
        for _ in range(repeats):
            fns = [lambda: client.attempt(longest, audio_cache[longest]) for _ in range(k)]
            series[f"score whole sentence, {k} clients at once"].extend(run_in_parallel(fns))
        log(f"   {k} clients done")

    return {"series": series, "sentences": sentence_rows}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--base-url", default="http://localhost:8000/api")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--max-wait-ready-s", type=float, default=600)
    parser.add_argument("--note", default="", help="free text saved in the report (machine, CPU limit...)")
    parser.add_argument("--out-dir", type=Path, default=Path("experiments/results/latency_http"))
    args = parser.parse_args(argv)

    client = Client(args.base_url)
    started = datetime.now().strftime("%Y%m%d_%H%M%S")
    print("waiting for /health = ready ...")
    ready_after = wait_ready(client, args.max_wait_ready_s)
    print(f"ready (waited {ready_after:.1f} s)")

    result = run(client, args.repeats)
    report = {
        "started_at": started, "base_url": args.base_url, "repeats": args.repeats,
        "note": args.note, **result,
    }
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / f"latency_http_{started}.json").write_text(json.dumps(report, indent=2))
    text = format_report(report)
    (args.out_dir / f"latency_http_{started}.md").write_text(text, encoding="utf-8")
    print()
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
