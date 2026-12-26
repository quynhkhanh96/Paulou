# Deploying Paulou as a Hugging Face Space (D75)

One container: `space/Dockerfile` builds the frontend, installs the backend,
and downloads every model at build time (`python -m backend.api.prefetch`);
the backend also serves the built frontend (`PAULOU_STATIC_DIR`). Local
development keeps using `docker-compose.yml`.

## First deployment

1. On huggingface.co: New Space → SDK **Docker** (blank template), hardware
   **CPU Basic**, visibility **Private** until the app is ready to share.
2. Clone it OUTSIDE the GitHub repository (here: next to the repository root,
   two levels up from the package directory), then copy the app in, running
   from the package directory:
   ```bash
   git clone https://huggingface.co/spaces/<user>/<space> ../../paulou-space
   python space/sync_to_space.py ../../paulou-space
   cd ../../paulou-space
   git add -A && git commit -m "Deploy Paulou" && git push
   ```
   Pushing asks for a Hugging Face access token with write access as the password.
3. The Space builds (torch, models: expect 10-20 minutes the first time),
   then starts. Logs: the Space page → "Logs" (Build / Container).

Later updates: run step 2 again (`sync_to_space.py` replaces the app files, so
files deleted here disappear there too).

While the Space rebuilds, the old version stays online. Wait until the Space
page shows "Running" on the new commit, then reload the app and prepare the
sentence again: a page left open keeps its old result.

## Learners' reports (D80)

Do this once. Without it the app runs as before, with no report buttons.

1. Create a **private** bucket: `hf buckets create paulou-reports --private`
   (or huggingface.co → New → Bucket). Check that it is private: it will hold
   people's voices.
2. Space → Settings → **Storage Buckets**: attach it, mount path `/reports`,
   read and write.
3. Space → Settings → **Variables**: `PAULOU_REPORTS_DIR=/reports`.
4. Once the Space is running again, send one report of each kind from the
   app. "The report could not be saved" means that the container (user 1000)
   cannot write to the mount: the container log has the reason.
5. Delete the test reports (all of them, then check that the list is empty):
   `hf buckets rm <user>/<bucket> --recursive`
6. Read later ones on your computer: see "Learners' reports" in `docs/web_app.md`.

## Checks on the live Space

- The page loads, "Loading the speech model" disappears, a sentence
  prepares and a recording is scored (microphone needs the `*.hf.space`
  HTTPS address, not the embedded page if the browser blocks it).
- **Per-client rate limits (D71) behind the Space proxy.** Set the Space
  variable `PAULOU_TTS_LIMIT_PER_MINUTE=2` (Settings → Variables; the Space
  restarts). Prepare 3 sentences from the laptop: the third shows "Paulou is
  a little busy". Then prepare one from a phone on mobile data: it must
  work. If the phone is also refused, every learner shares one count:
  report it (the forwarded-address setting needs changing). Remove the
  variable afterwards.
- Memory: the Space page shows CPU / RAM use; note the peak while scoring.
- Speed: run `experiments/runners/benchmark_http.py --base-url
  https://<user>-<space>.hf.space/api` once, with the rate limits turned
  off by Space variables (`PAULOU_TTS_LIMIT_PER_MINUTE=0`,
  `PAULOU_TTS_LIMIT_PER_HOUR=0`, `PAULOU_ATTEMPT_LIMIT_PER_MINUTE=0`,
  `PAULOU_ATTEMPT_LIMIT_PER_HOUR=0`), then remove them.

## Settings

Every `PAULOU_*` variable of `backend/api/settings.py` can be set as a Space
variable. If the hardware is upgraded (e.g. CPU Upgrade, 8 vCPU), also set
`OMP_NUM_THREADS` and `MKL_NUM_THREADS` to the new vCPU count.