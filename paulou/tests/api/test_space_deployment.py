"""D75: single-container Hugging Face Space (static frontend, prefetch, sync)."""

from pathlib import Path

import pytest

from backend.api.dependencies import WARM_UP_SENTENCE
from backend.api.prefetch import prefetch
from backend.api.settings import Settings
from space import sync_to_space as sync
from tests.api.conftest import make_client


def _static(tmp_path):
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<html>Paulou</html>")
    (static / "assets" / "app.js").write_text("console.log(1)")
    return static


def test_static_frontend_is_served_next_to_the_api(tmp_path):
    client, _ = make_client(static_dir=_static(tmp_path))
    with client:
        assert client.get("/").text == "<html>Paulou</html>"
        assert client.get("/assets/app.js").text == "console.log(1)"
        health = client.get("/api/health")
        assert health.headers["content-type"].startswith("application/json")
        assert client.post("/api/sentences", json={"text": "Bonjour les amis"}).status_code == 200


def test_browsers_revalidate_the_page_so_a_deployment_shows_up(tmp_path):
    client, _ = make_client(static_dir=_static(tmp_path))
    with client:
        page = client.get("/")
        assert page.headers["cache-control"] == "no-cache"
        again = client.get("/", headers={"If-None-Match": page.headers["etag"]})
        assert (again.status_code, again.headers["cache-control"]) == (304, "no-cache")
        assert "cache-control" not in client.get("/assets/app.js").headers


def test_without_static_dir_the_app_serves_the_api_only():
    client, _ = make_client()
    with client:
        assert client.get("/").status_code == 404
        assert client.get("/api/health").status_code == 200


def test_static_dir_setting():
    assert Settings.from_env({}).static_dir is None
    assert Settings.from_env({"PAULOU_STATIC_DIR": "/app/static"}).static_dir == Path("/app/static")


class _Pipe:
    def __init__(self, fail_tts=False):
        self.calls = []
        self.fail_tts = fail_tts
        pipe = self

        class Decoder:
            def decode(self, audio):
                pipe.calls.append("decode")
                return [], [], []

        self.free_decoder = Decoder()

    def warm_up_tts(self):
        self.calls.append("tts")
        if self.fail_tts:
            raise OSError("no network at build time")

    def analyze_sentence(self, text):
        self.calls.append(("analyze", text))


def test_prefetch_loads_every_model_in_the_warm_up_order():
    pipe = _Pipe()
    prefetch(pipe)
    assert pipe.calls == ["decode", "tts", ("analyze", WARM_UP_SENTENCE)]


def test_prefetch_fails_the_build_when_a_model_cannot_be_fetched():
    # Unlike the runtime warm-up: an image without its models must not be produced.
    with pytest.raises(OSError):
        prefetch(_Pipe(fail_tts=True))


def _package(tmp_path):
    root = tmp_path / "pkg"
    for rel in [
        "core/models.py", "stages/tts/kokoro_tts.py", "backend/api/main.py", "pipeline.py",
        "frontend/package.json", "frontend/src/App.tsx",
        "frontend/node_modules/react/index.js", "frontend/dist/index.html", "frontend/e2e/smoke.mjs",
        "backend/__pycache__/x.cpython-311.pyc", "tests/unit/test_x.py", "data/Lexique400.tsv",
        "space/Dockerfile", "space/README.md",
    ]:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(rel)
    return root


def test_plan_copies_the_app_and_the_space_files_only(tmp_path):
    root = _package(tmp_path)
    dests = [rel.as_posix() for _, rel in sync.plan_copy(root)]
    assert dests == [
        "Dockerfile", "README.md", "backend/api/main.py", "core/models.py",
        "frontend/package.json", "frontend/src/App.tsx", "pipeline.py", "stages/tts/kokoro_tts.py",
    ]


def test_sync_replaces_old_app_files_and_keeps_git_files(tmp_path):
    root = _package(tmp_path)
    space = tmp_path / "space-repo"
    (space / ".git").mkdir(parents=True)
    (space / ".gitattributes").write_text("*.pth filter=lfs")
    (space / "stages" / "old_stage.py").parent.mkdir(parents=True)
    (space / "stages" / "old_stage.py").write_text("deleted upstream")

    sync.sync(root, space)

    assert (space / "Dockerfile").read_text() == "space/Dockerfile"
    assert (space / "core" / "models.py").exists()
    assert (space / "backend" / "VERSION").read_text().strip()  # stored with learner reports (D80)
    assert not (space / "stages" / "old_stage.py").exists()
    assert (space / ".gitattributes").read_text() == "*.pth filter=lfs"
    assert not (space / "data").exists() and not (space / "tests").exists()


def test_sync_refuses_a_folder_that_is_not_a_git_clone(tmp_path):
    with pytest.raises(FileNotFoundError, match="not a git clone"):
        sync.sync(_package(tmp_path), tmp_path / "empty")
