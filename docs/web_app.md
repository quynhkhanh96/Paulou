# Running the web app (backend + frontend)

The backend only calls `PaulouPipeline` (D13); the frontend only talks to the backend's `/api`. There are no accounts and no database: prepared sentences live in memory, and recordings are scored without being stored, except those a learner sends in a report (D80, below). "D" numbers refer to the project's Decision Log.

Run everything from the package directory, `paulou/` (the one containing `core/`, `stages/`, `backend/`, `frontend/`, `pipeline.py`).

## With Docker

```bash
docker compose up --build        # then open http://localhost:8080
```

No API key, and nothing to download by hand.

- **First start.** The backend downloads the Lexique lexicon (33 MB) into `./data`; the page says "Connecting to the server" meanwhile. It then downloads the phoneme recognizer and the Kokoro voice into the `hf-cache` volume, and the page says "Loading the speech model" until `/api/health` reports `ready`. Later starts only load them, in about 15-20 s.
- **Address.** Use `http://localhost:8080`: browsers only allow the microphone on `localhost` or `https`.
- **After a code change**, run the same command again.

The public version runs from a different image, with everything in one container: see [`space/DEPLOY.md`](../paulou/space/DEPLOY.md).

## Without Docker

Install first: [SETUP.md](../SETUP.md). Then, in two terminals:

```bash
# backend
uvicorn backend.api.main:create_default_app --factory --port 8000

# frontend
cd frontend
npm run dev                      # http://localhost:5173, sends /api to port 8000
```

If `data/Lexique400.tsv` is missing, the backend stops and says so. To let it download the file, set the variable before starting it:

```bash
export PAULOU_LEXIQUE_AUTO_DOWNLOAD=1          # macOS / Linux
$env:PAULOU_LEXIQUE_AUTO_DOWNLOAD = "1"        # Windows PowerShell
```

## Configuration

Environment variables, all optional.

| Variable | Default | Meaning |
|---|---|---|
| `PAULOU_LEXIQUE_PATH` | `data/Lexique400.tsv` | The lexicon file |
| `PAULOU_LEXIQUE_AUTO_DOWNLOAD` | off (on in Docker) | `1` downloads the lexicon at startup if it is missing (D73) |
| `PAULOU_LEXIQUE_URL` | the file on lexique.org | Where to download it from, e.g. a mirror (D73) |
| `PAULOU_CACHE_DIR` | `data/cache` | Parent folder of the voice cache (D7) and, with the Gemini parser only, the parser cache (D55) |
| `PAULOU_PRECOMPUTE_SLOW` | on | `0` makes the slow audio only when it is first asked for, instead of in the background after preparation (D72) |
| `PAULOU_TTS_LIMIT_PER_MINUTE`, `PAULOU_TTS_LIMIT_PER_HOUR` | `20`, `200` | Per client: sentence preparations plus guide audio. `0` = no limit (D71) |
| `PAULOU_ATTEMPT_LIMIT_PER_MINUTE`, `PAULOU_ATTEMPT_LIMIT_PER_HOUR` | `30`, `300` | Per client: scored recordings. `0` = no limit (D71) |
| `PAULOU_TRUST_FORWARDED_FOR` | off | `1` tells clients apart by the last `X-Forwarded-For` address. Set it only behind one trusted proxy, and do not expose the backend port then (D71) |
| `PAULOU_REPORTS_DIR` | unset | Folder that stores learners' reports. The report buttons appear only when it is set (D80) |
| `PAULOU_REPORT_LIMIT_PER_MINUTE`, `PAULOU_REPORT_LIMIT_PER_HOUR` | `5`, `30` | Per client: reports. `0` = no limit (D80) |
| `PAULOU_STATIC_DIR` | unset | Folder of a built frontend for the backend to serve at `/`. Used by the single-container image (D75) |
| `PAULOU_PHONE_STATS_PATH` | unset | A real calibration table (same JSON as `pipeline_cli --phone-stats`). Unset: the API reports `calibrated=false` and no numeric scores |
| `PAULOU_TIMING_OFFSET_MS` | `50` | Word-timing shift, for the edge-tts voice only (D49) |
| `PAULOU_CORS_ORIGINS` | `http://localhost:5173` | Only needed if the page is served from another origin |

With the Docker setup above, everyone goes through the same nginx and shares one rate-limit count, because `PAULOU_TRUST_FORWARDED_FOR` is off. That is fine for one user on one machine, not for a public server.

A calibration table must contain every phone the pipeline can produce (or the pipeline needs a `fallback_phone_class`). With a phone missing, `/api/attempts` answers `scoring_failed`.

Which parser, voice and recognizer run is set in `core/config.py`, not by a variable.

## API

All under `/api`. Errors are `{"detail": {"code": "...", "message": "..."}}`.

| Endpoint | Purpose |
|---|---|
| `GET /health` | `{status: warming_up\|ready\|error, calibrated, detail, reports_enabled}` |
| `POST /sentences` `{text}` | Prepares a sentence, at most 300 characters: normalizes the text (numbers, abbreviations, D68), splits it, makes the normal-speed audio. Synchronous. Returns `sentence_id`, `text` (normalized), `chunks[].units[]` and `parts_audio`: `false` when only the whole sentence can be played, because the words of the audio could not be matched with the lesson (D85). The same text gives the same id and is prepared once |
| `GET /sentences/{id}/audio?speed=normal\|slow&chunk=N` or `&unit=ID` | MP3 of the whole sentence, a chunk or a unit. The slow version (rate 0.7, D6) is made in the background after preparation; a request that comes earlier waits for it (D72) |
| `POST /attempts` multipart: `sentence_id`, exactly one of `chunk_index` / `unit_id` / `whole_sentence=true` (D59), `audio` | Scores one recording, synchronously (D52). Returns per-unit `ops` (in the order of the expected sounds, each with `kind` M / S_near / S / D / I and `near_reasons` codes, D64), `feedback_text`, and `score` fields that are `null` until `calibrated` |
| `POST /reports` multipart: `report` (JSON), `audio` | Stores one report (D80) and returns `{report_id}`. `kind="result"`: the recording, the attempt shown and the unit disagreed with. `kind="lesson"`: `issues`, any of `split`, `pronunciation`, `audio` or none (D81), and no recording. Both carry the sentence as typed and as shown |
| `GET /guide/audio?text=…` | A short word or phrase read aloud (MP3), for the guide's example buttons (D62). Letters, spaces, apostrophes and hyphens only, at most 40 characters |

| Status | Error codes |
|---|---|
| 404 | `sentence_not_found` (sentences live in memory: prepare it again), `chunk_not_found`, `unit_not_found`, `clip_unavailable` (`parts_audio` is `false`), `reports_disabled` |
| 413 | `audio_too_large`, `report_too_large` |
| 422 | `empty_text`, `text_too_long`, `no_content`, `text_not_supported`, `invalid_target`, `invalid_guide_text`, `bad_audio`, `audio_too_short`, `audio_too_long`, `invalid_report` |
| 429 | `rate_limited`, with a `Retry-After` header |
| 500 | `scoring_failed`, `report_failed` |
| 502 | `preparation_failed`, `audio_unavailable` |
| 503 | `model_not_ready` |

**Speed**, measured on 2 laptop cores (D74): 2-5.3 s to prepare a sentence, 0.44 s to score a chunk and 0.78 s a whole sentence (medians). The slow audio is ready about 3-8 s after preparation. Details in [`latency_http/RESULTS.md`](../paulou/experiments/results/latency_http/RESULTS.md).

## Learners' reports

Off unless `PAULOU_REPORTS_DIR` is set (D80). Each report is one folder, `<date>_<number>/`, with `report.json` and, for a result, the recording as the browser sent it. On the public Space the folder is a private Storage Bucket; the setup is in [`space/DEPLOY.md`](../paulou/space/DEPLOY.md).

To read them, from the package directory:

```bash
hf buckets sync hf://buckets/<user>/<bucket> data/reports --delete
python -m experiments.runners.review_reports          # writes data/reports.html
```

The page shows what the learner saw next to what the current code answers, with the recording. Run it again after a fix to see which reports changed. `--no-rerun` needs no model.

**To delete one report**, delete its folder from the bucket, then sync again so that it leaves your computer too:

```bash
hf buckets rm hf://buckets/<user>/<bucket>/<date>_<number> --recursive
```

Reports older than 180 days are deleted when the backend starts, after each new report, and from the local copy by `review_reports`.

## Tests

```bash
pytest tests/unit tests/api            # backend: no network, no speech model
cd frontend && npm test                # frontend
```

Browser smoke test: a real Chromium with a fake microphone, and the real backend with a stub pipeline. In three terminals:

```bash
uvicorn tests.api.e2e_app:app --port 8000
cd frontend && npm run build && npx vite preview --port 4173
cd frontend && PAULOU_CHROMIUM=/path/to/chromium node e2e/smoke.mjs
```

## What the interface shows

- **Practice** has one tab per chunk plus **Whole sentence** (D59). In a chunk tab, the learner drills the whole chunk or one unit. A red tie marks the words joined by a liaison (D76). When the parts have no audio of their own, every tab plays the whole sentence and a note says so (D85).
- **Results** start with counts: "x/y words correct · a/b sounds correct · n close". There is no numeric score while `calibrated=false` (D57).
- **Needs fixing** comes first, then **You did well**, with at most 2 items each and the largest errors first.
- **One chip per word or linked pair.** A chip opens its sound-by-sound view (correct, close, replaced, missing, extra), with **Hear the model** and **Hear yourself**. The first unit with a problem opens by itself.
- **Reports** (D80), when they are on: "I don't agree" in a word's card, and "Report a mistake" under the sentence. Nothing is sent before the learner presses the send button, under a text that says what is sent.
- **Pronunciation guide** (D60): each French sound with how to make it, spellings and examples to listen to, plus linking, elision and rhythm. Its content is in `frontend/src/guideData.ts`. Switching tabs keeps the current practice.

Where things are decided: close or replaced, in the backend (`stages/speech_assessment/phone_similarity.py`, a short hand-written table, D64); all wording, in the frontend (`learnerText.tsx`, D66). `feedback_text` stays in the API but is not displayed.

## Known limits

- **Browsers:** tested in Chrome on a laptop and a phone. Safari and Firefox are untested.
- **"Hear yourself"** cuts the recording at the recognizer's timestamps, plus 80 ms on each side (D65). How closely the cut matches the word has not been measured.
- **Text the voice reads in its own way** ("Louis XIV", "PhD", an e-mail address): the parts have no audio of their own (D85), and the lesson can expect other sounds than the voice says.
- **Expected mistakes** are explained next to the result when they appear: an extra sound that may link to the next chunk (D51), a dropped optional *e*, an extra consonant after a nasal vowel (D47).
- **Not built:** a view of the recording along time (D37), progress tracking, accounts.