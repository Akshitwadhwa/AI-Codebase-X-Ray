"""Keep ordinary test runs deterministic and free of external embedding calls."""
import pytest


@pytest.fixture(autouse=True)
def offline_retrieval_by_default(monkeypatch):
    monkeypatch.setenv('XRAY_EMBEDDING_PROVIDER', 'hash')
    monkeypatch.delenv('XRAY_RETRIEVAL_STRATEGY', raising=False)
    monkeypatch.delenv('XRAY_RETRIEVAL_MIN_SCORE', raising=False)
