# HTTP latency benchmark on 2 cores — results (2026-12-17)

Run by Khanh:
```bash
docker compose -f docker-compose.yml -f docker-compose.bench.yml up --build -d
python experiments/runners/benchmark_http.py --note "2 cores pinned, 4 GB, Ideapad Slim 3"
```
Raw report: `latency_http_20261217_012606.md` (same folder; add the `.json` next to it).
Machine: Lenovo Ideapad Slim 3 laptop, backend pinned to cores 0,1 (`cpuset`), 2 torch threads, 4 GB limit.
Components: rule-based parser (D67), Lexique400 + eSpeak G2P, Kokoro TTS (D69) with the background slow pass (D72), `wav2vec2_cnam`. Repeats: 3. Scored audio = the TTS reference.

| Series | n | median (s) | p90 (s) | max (s) |
|---|---|---|---|---|
| first sentence: prepare | 1 | 8.751 | 8.751 | 8.751 |
| first sentence: slow ready after | 1 | 1.796 | 1.796 | 1.796 |
| prepare (sequential) | 7 | 2.559 | 3.527 | 5.307 |
| slow ready after prepare | 7 | 3.489 | 4.857 | 8.224 |
| prepare while another slow pass runs | 3 | 4.982 | 5.154 | 5.154 |
| prepare, 2 clients at once | 4 | 3.172 | 4.371 | 4.371 |
| score chunk clip | 60 | 0.442 | 0.526 | 0.647 |
| score whole sentence | 21 | 0.778 | 1.384 | 2.947 |
| score whole sentence, 2 clients at once | 6 | 1.946 | 2.428 | 2.663 |
| score whole sentence, 4 clients at once | 12 | 3.363 | 5.119 | 5.545 |

Per sentence (sequential): preparation grows with length, 1.96 s (32 chars, 2 chunks) to 5.31 s (121 chars, 5 chunks); the slow pass is ready 2.68 s to 8.22 s after preparation.

## Reading

- **Preparation: 2-5.3 s on 2 cores**, down from 3.5-16 s with Gemini on 16 cores (`../latency/RESULTS.md`). Acceptable for MVP.
- **First sentence after startup: 8.75 s**, about 6 s more than the others: spaCy (and the G2P / num2words) load lazily on the first analysis; the startup warm-up only covered wav2vec2 and Kokoro. Fixed since (the warm-up now analyses one sentence before `ready`, D74): re-measured by Khanh the same night (`latency_http_20261217_014754.md`), first sentence **1.77 s**; the other series are unchanged within noise (prepare 2.57 s median, chunk scoring 0.43 s, whole sentence 0.69 s, 4 clients ≤ 5.2 s).
- **"Listen slowly" right after preparation** waits up to 8.2 s for the longest sentence (D72's accepted tradeoff). In practice the learner usually plays the normal speed first, which hides part of it.
- **A sentence prepared while another slow pass runs takes about twice as long** (~5 s instead of ~2.5 s): one synthesis at a time (D69/D72). Two clients preparing at once: 3.2 s median, 4.4 s max.
- **Scoring: 0.44 s per chunk, 0.78 s per whole sentence** (median; max 2.9 s), about 4x slower than on 16 cores, still synchronous-friendly (D52).
- **Concurrent scoring queues** (`decode_lock`): 2 clients ~1.9 s, 4 clients 3.4 s median / 5.5 s max. Waits grow linearly with the number of clients scoring at the same instant.

## Not measured

Memory use (run `docker stats` during a run), a real cloud vCPU (a laptop core may be faster or slower than a shared vCPU), real learner recordings, more than 4 concurrent clients, startup time to `ready` on 2 cores.