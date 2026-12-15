"""D73: Lexique400 is downloaded once at startup when missing (Docker)."""

from pathlib import Path

import pytest

from backend.api.lexique_download import ensure_lexique400
from backend.api.pipeline_factory import build_pipeline
from backend.api.settings import Settings

URL = "https://example.test/Lexique400.tsv"
GOOD_TSV = "1_Mot\t2_Phono\t3_Phono_IPA\nami\tami\tami\n"


def _fetch_writing(content: str, calls: list | None = None):
    def fetch(url: str, dest: Path) -> None:
        if calls is not None:
            calls.append((url, dest))
        dest.write_text(content, encoding="utf-8")

    return fetch


def test_existing_file_is_kept_and_nothing_is_fetched(tmp_path):
    path = tmp_path / "Lexique400.tsv"
    path.write_text("mine")
    calls = []
    assert ensure_lexique400(path, URL, _fetch_writing(GOOD_TSV, calls)) is False
    assert calls == []
    assert path.read_text() == "mine"


def test_missing_file_is_downloaded_into_place(tmp_path):
    path = tmp_path / "data" / "Lexique400.tsv"  # parent created too
    calls = []
    assert ensure_lexique400(path, URL, _fetch_writing(GOOD_TSV, calls)) is True
    assert calls[0][0] == URL
    assert path.read_text(encoding="utf-8") == GOOD_TSV
    assert list(path.parent.iterdir()) == [path]  # no .part left


def test_wrong_content_is_rejected_and_leaves_nothing(tmp_path):
    # e.g. an HTML error page served with status 200, or a moved file.
    path = tmp_path / "Lexique400.tsv"
    with pytest.raises(ValueError, match="3_Phono_IPA"):
        ensure_lexique400(path, URL, _fetch_writing("<html>Not found</html>\n"))
    assert list(tmp_path.iterdir()) == []


def test_interrupted_download_leaves_nothing(tmp_path):
    def fetch(url, dest):
        dest.write_text("1_Mot\t3_Pho")  # half a header
        raise ConnectionResetError("cut")

    path = tmp_path / "Lexique400.tsv"
    with pytest.raises(ConnectionResetError):
        ensure_lexique400(path, URL, fetch)
    assert list(tmp_path.iterdir()) == []


def test_settings_auto_download_off_by_default_and_read_from_env():
    assert Settings().lexique_auto_download is False
    assert Settings.from_env({}).lexique_auto_download is False
    assert Settings.from_env({}).lexique_url.endswith("/Lexique400/Lexique400.tsv")
    s = Settings.from_env(
        {"PAULOU_LEXIQUE_AUTO_DOWNLOAD": "1", "PAULOU_LEXIQUE_URL": "https://mirror/x.tsv"}
    )
    assert s.lexique_auto_download is True
    assert s.lexique_url == "https://mirror/x.tsv"


def test_factory_downloads_before_loading_when_enabled(tmp_path, monkeypatch):
    import backend.api.lexique_download as lexique_download
    import stages.chunk_analyzer.g2p.lexique_espeak as lexique_espeak

    path = tmp_path / "Lexique400.tsv"
    # No network: wrap the real function with a fake fetch.
    real_ensure = lexique_download.ensure_lexique400
    monkeypatch.setattr(
        lexique_download,
        "ensure_lexique400",
        lambda p, url: real_ensure(p, url, _fetch_writing(GOOD_TSV)),
    )
    loaded = []
    monkeypatch.setattr(lexique_espeak, "load_lexique400", lambda p: loaded.append(p) or {})
    settings = Settings(
        lexique_path=path, cache_dir=tmp_path / "cache", lexique_auto_download=True, lexique_url=URL
    )

    build_pipeline(settings, {})

    assert path.exists()
    assert loaded == [path]


def test_factory_reports_a_failed_download(tmp_path, monkeypatch):
    import backend.api.lexique_download as lexique_download

    def boom(path, url):
        raise OSError("no route to host")

    monkeypatch.setattr(lexique_download, "ensure_lexique400", boom)
    settings = Settings(
        lexique_path=tmp_path / "Lexique400.tsv", cache_dir=tmp_path / "cache",
        lexique_auto_download=True, lexique_url=URL,
    )
    with pytest.raises(RuntimeError, match="Could not download Lexique400.*no route to host"):
        build_pipeline(settings, {})


def test_factory_does_not_download_when_disabled(tmp_path, monkeypatch):
    import backend.api.lexique_download as lexique_download

    monkeypatch.setattr(
        lexique_download, "ensure_lexique400", lambda *a: pytest.fail("must not download")
    )
    settings = Settings(lexique_path=tmp_path / "missing.tsv", cache_dir=tmp_path / "cache")
    with pytest.raises(RuntimeError, match="PAULOU_LEXIQUE_AUTO_DOWNLOAD"):
        build_pipeline(settings, {})
