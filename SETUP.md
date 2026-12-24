# Setup without Docker

For working on the code. **To just run Paulou, use Docker instead** (see the [README](README.md#run-it-locally)): it needs none of the steps below.

These steps cover installing. Running and configuring the app is in [docs/web_app.md](docs/web_app.md); the command line is in [docs/pipeline_cli.md](docs/pipeline_cli.md).

## What you need first

| | Version | Notes |
|---|---|---|
| Python | **3.11 or 3.12** | 3.11 is what the Docker images use. The pinned torch has no build for 3.10, and the default voice (Kokoro) does not support 3.13. |
| Node.js | 20 or later | Only for the frontend. The Docker images use 22. |
| ffmpeg | any recent | Reads browser recordings and cuts the reference audio. |
| espeak-ng | any recent | Gives the phonemes of words missing from the lexicon. |

ffmpeg and espeak-ng are system packages, not pip packages:

```bash
sudo apt install ffmpeg espeak-ng      # Debian / Ubuntu
brew install ffmpeg espeak-ng          # macOS
```

On Windows, install both and add the folders holding `ffmpeg.exe` and `espeak-ng.exe` to your PATH. The espeak-ng installer is on its [releases page](https://github.com/espeak-ng/espeak-ng/releases).

## Install

From the repository root (the folder holding this file):

1. **Create a virtual environment.**
   ```bash
   python3.11 -m venv .venv
   source .venv/bin/activate           # macOS / Linux
   .venv\Scripts\activate              # Windows
   ```

2. **Install torch (CPU build) first.** Otherwise a later step may pull the much larger default build.
   ```bash
   pip install --extra-index-url https://download.pytorch.org/whl/cpu torch -c paulou/backend/constraints.txt
   ```

3. **Install the app, the test tools and the default voice.** Keep the `-c` option: it pins the few packages whose newer versions broke a build.
   ```bash
   pip install -r requirements-dev.txt -r paulou/backend/requirements-kokoro.txt -c paulou/backend/constraints.txt
   ```

4. **Download the French spaCy model.**
   ```bash
   python -m spacy download fr_core_news_sm
   ```

5. **Get the French lexicon** (Lexique, 33 MB, not in the repository). Either download [Lexique400.tsv](https://lexique.org/databases/Lexique400/Lexique400.tsv) into `paulou/data/`, or let the backend fetch it on its first start by setting `PAULOU_LEXIQUE_AUTO_DOWNLOAD=1`.

6. **Install the frontend.**
   ```bash
   cd paulou/frontend
   npm ci
   ```

The speech models (the phoneme recognizer and the voice) download by themselves the first time the app runs.

## Check that it works

From the `paulou/` folder; every Python command runs from there:

```bash
pytest tests/unit tests/api            # fast: no network, no speech model
pytest tests/model                     # loads the real spaCy model
cd frontend && npm test
```

Tests that need ffmpeg, espeak-ng or the lexicon are skipped, not failed, when it is missing.

Then start the app: [docs/web_app.md](docs/web_app.md#without-docker).

## Optional: other parsers and voices

Paulou needs no API key. Two alternatives do, and are only used if you select them in `paulou/core/config.py`:

| Alternative | Needs |
|---|---|
| Gemini sentence parser (`parser = "gemini"`) | `GEMINI_API_KEY` |
| Azure voice (`tts = "azure_neural"`) | `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION` |

Copy `.env.example` to `.env` at the repository root and fill in what you need. `.env` must never be committed.

A third voice, `tts = "edge_tts"`, needs no key but calls an unofficial online service. It is also the way to run on Python 3.13, without Kokoro.

The tests in `tests/contract` call these services for real. They are skipped without credentials, except the edge-tts one, which can hang on a restricted network, so run it on its own:

```bash
pytest tests/contract --ignore=tests/contract/test_edge_tts_provider_contract.py
pytest tests/contract/test_edge_tts_provider_contract.py
```