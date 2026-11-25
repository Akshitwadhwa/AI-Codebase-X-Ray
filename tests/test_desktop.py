from pathlib import Path

import pytest
from backend.services.git import GitError, GitService


def test_desktop_preview_does_not_execute_repository_tests(monkeypatch):
    monkeypatch.setenv("XRAY_DESKTOP", "1")
    monkeypatch.setattr(GitService, "_resolve", lambda *args: pytest.fail("No network or checkout should run"))
    with pytest.raises(GitError, match="desktop preview"):
        GitService().check("https://github.com/example/repo/pull/1")


def test_desktop_persistent_store_is_outside_bundle(tmp_path):
    from backend.store import NetworkXGraphStore
    store = NetworkXGraphStore(tmp_path / "analyses")
    assert store.analysis_path("abcdef123456") == tmp_path / "analyses/abcdef123456.json"
