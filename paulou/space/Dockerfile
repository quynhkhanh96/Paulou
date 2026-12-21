# Hugging Face Space image (D75): frontend + backend in ONE container, one
# process. Copied to the Space repo as `Dockerfile` by space/sync_to_space.py;
# the build context is then the Space repo root, which holds core/, stages/,
# backend/, pipeline.py and frontend/. Local development keeps using
# docker-compose.yml (two containers, nginx in front).

# --- 1. frontend build ---------------------------------------------------------
FROM node:22-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# --- 2. backend + models -------------------------------------------------------
FROM python:3.11-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg espeak-ng libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

# Spaces run the container as UID 1000 (Hugging Face docs, "Docker Spaces").
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/home/user/.cache/huggingface
WORKDIR /home/user/app

COPY --chown=user backend/requirements.txt backend/requirements-kokoro.txt backend/constraints.txt backend/
RUN pip install --user --extra-index-url https://download.pytorch.org/whl/cpu torch -c backend/constraints.txt \
    && pip install --user -r backend/requirements.txt -r backend/requirements-kokoro.txt -c backend/constraints.txt \
    && python -m spacy download fr_core_news_sm

COPY --chown=user core core
COPY --chown=user stages stages
COPY --chown=user backend backend
COPY --chown=user pipeline.py pipeline.py
COPY --chown=user --from=frontend /frontend/dist static

# Runtime settings (backend/api/settings.py). Any of them can be overridden
# with a Space "variable" (Settings > Variables), applied on restart.
ENV PAULOU_LEXIQUE_PATH=/home/user/app/data/Lexique400.tsv \
    PAULOU_LEXIQUE_AUTO_DOWNLOAD=1 \
    PAULOU_CACHE_DIR=/tmp/paulou-cache \
    PAULOU_STATIC_DIR=/home/user/app/static \
    PAULOU_TRUST_FORWARDED_FOR=1 \
    OMP_NUM_THREADS=2 \
    MKL_NUM_THREADS=2
# OMP/MKL: CPU Basic has 2 vCPU, but torch may count the host's cores and
# start too many threads (see docker-compose.bench.yml). Raise both with
# Space variables if the hardware is upgraded.
# PAULOU_TRUST_FORWARDED_FOR: the Space proxy is the only client this app
# sees; per-learner rate limits (D71) need the forwarded address. To be
# checked on the live Space (D75).

# Lexique400 (D73), the wav2vec2 recognizer and Kokoro (D69) are fetched and
# loaded once here, so a restart or a wake-up downloads nothing.
RUN python -m backend.api.prefetch

EXPOSE 7860
CMD ["uvicorn", "backend.api.main:create_default_app", "--factory", "--host", "0.0.0.0", "--port", "7860"]
