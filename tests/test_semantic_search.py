import io
import json
import math
import urllib.error
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.analyzer import analyze_source
from backend.services.embedding import EmbeddingError, EmbeddingService
from backend.services.knowledge import KnowledgeService, build_chunks
from backend.services.orchestrator import Orchestrator
from backend.services.retrieval import RetrievalService, cosine


def test_openai_embeddings_reorder_validate_and_normalize(monkeypatch):
    def response(request, timeout):
        payload = json.loads(request.data)
        assert request.full_url == 'https://api.openai.com/v1/embeddings'
        assert payload['dimensions'] == 2 and payload['encoding_format'] == 'float'
        return io.BytesIO(json.dumps({'data': [
            {'index': 1, 'embedding': [0, 5]}, {'index': 0, 'embedding': [3, 4]}]}).encode())
    monkeypatch.setattr('backend.services.embedding.urllib.request.urlopen', response)
    service = EmbeddingService(provider='openai', dimension=2, api_key='test-only')
    vectors = service.embed_texts(['first', 'second'])
    assert vectors == [[.6, .8], [0, 1]]
    assert service.semantic and service.name == 'openai:text-embedding-3-small:2:v1'
    assert cosine([3, 4], [6, 8]) == pytest.approx(1)


@pytest.mark.parametrize('data', [
    [{'index': 0, 'embedding': [0, 0]}],
    [{'index': 0, 'embedding': [1]}],
    [{'index': 0, 'embedding': [math.nan, 1]}],
    [{'index': 0, 'embedding': [True, 1]}],
    [{'index': 1, 'embedding': [1, 0]}],
    [],
])
def test_malformed_provider_vectors_fail_without_falling_back(monkeypatch, data):
    monkeypatch.setattr('backend.services.embedding.urllib.request.urlopen',
        lambda *a, **k: io.BytesIO(json.dumps({'data': data}).encode()))
    with pytest.raises(EmbeddingError, match='invalid vector response'):
        EmbeddingService(provider='openai', dimension=2, api_key='test-only').embed_texts(['source'])


def test_provider_error_never_echoes_a_key_or_uses_hash_vectors(monkeypatch):
    def failure(*args, **kwargs):
        raise urllib.error.HTTPError('https://api.openai.com/v1/embeddings', 401, 'secret-in-error', {}, io.BytesIO(b'secret-in-error'))
    monkeypatch.setattr('backend.services.embedding.urllib.request.urlopen', failure)
    with pytest.raises(EmbeddingError, match='HTTP 401') as caught:
        EmbeddingService(provider='openai', dimension=2, api_key='secret-in-error').embed_texts(['source'])
    assert 'secret-in-error' not in str(caught.value)


class ControlledEmbedder(EmbeddingService):
    """A controlled vector space for plumbing tests, not semantic-quality evidence."""
    def __init__(self, dimension=2):
        super().__init__(provider='openai', dimension=dimension, api_key='test-only')
        self.calls = []

    def embed_texts(self, texts):
        self.calls.append(texts)
        return [[1., 0.] + [0.] * (self.dimension-2) for _ in texts]


def scanned(tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'identity.py').write_text('def validate_credentials(pair):\n    return pair is not None\n')
    result = analyze_source(source, 'team/example', 'main')
    result.analysis_id = 'aa1122334455'
    return result


def test_semantic_evidence_reaches_qa_cache_is_reused_and_baseline_has_no_code(tmp_path, monkeypatch):
    from backend.models import ModelAnswer
    prompts = []
    def complete(provider, prompt, mode):
        prompts.append((mode, prompt))
        return ModelAnswer(answer='A source-backed response.', provider=provider, mode=mode)
    monkeypatch.setattr('backend.ask.complete', complete)
    result = scanned(tmp_path)
    model = ControlledEmbedder()
    service = Orchestrator(tmp_path / 'indexes', embedding=model)
    service.ask(result, 'Where is access decided?', 'openai', 'without-rag')
    assert len(model.calls) == 2  # One document batch, one query; baseline makes neither call.
    assert '[identity.py:1] def validate_credentials(pair):' in prompts[0][1]
    assert '[identity.py:2] return pair is not None' in prompts[0][1]
    assert 'identity.py' not in prompts[1][1] and 'No source files' in prompts[1][1]
    service.ask(result, 'Where is access decided?', 'openai')
    assert len(model.calls) == 3  # Persisted index reused; only the query is embedded again.


def test_semantic_excerpts_do_not_discard_paraphrases_with_no_matching_words(tmp_path):
    result = scanned(tmp_path)
    response = Orchestrator(embedding=ControlledEmbedder()).ask(result, 'Where is access decided?', 'offline')
    assert not response.answers[0].refused
    assert any(c.path == 'identity.py' and c.line == 1 for c in response.answers[0].citations)


def test_old_wrong_model_wrong_dimension_and_corrupt_indexes_rebuild(tmp_path):
    result = scanned(tmp_path)
    root = tmp_path / 'indexes'
    first = ControlledEmbedder()
    service = KnowledgeService(root, first)
    service.index(result)
    path = root / (result.analysis_id + '.knowledge.json')
    original = json.loads(path.read_text())
    for mutate in [lambda p: p.update(index_version=1), lambda p: p.update(embedding='old-model'),
                   lambda p: p.update(dimension=999), lambda p: p['chunks'][0].update(vector=[0, 0])]:
        payload = json.loads(json.dumps(original)); mutate(payload); path.write_text(json.dumps(payload))
        before = len(first.calls); service.index(result)
        assert len(first.calls) == before + 1
    changed = ControlledEmbedder(dimension=3)
    fresh = KnowledgeService(root, changed).index(result)
    assert fresh.dimension == 3 and len(changed.calls) == 1


def test_documents_keep_real_line_numbers_and_code_is_not_starved(tmp_path):
    (tmp_path / 'README.md').write_text('\n\nImportant evidence\n' * 2000)
    (tmp_path / 'module.py').write_text('def useful():\n    return 42\n')
    result = analyze_source(tmp_path, 'team/large-doc', 'main')
    chunks = build_chunks(result)
    assert len(chunks) <= 400
    symbol = next(c for c in chunks if c.path == 'module.py')
    assert symbol.text.startswith('def useful') and symbol.start_line == 1
    document = next(c for c in chunks if c.path == 'README.md')
    assert document.start_line == 3 and document.text.startswith('Important evidence')


def test_index_space_mismatch_is_rejected(tmp_path):
    result = scanned(tmp_path)
    hashed = KnowledgeService(embedding=EmbeddingService(provider='hash')).index(result)
    with pytest.raises(EmbeddingError, match='different embedding models'):
        RetrievalService(embedding=ControlledEmbedder()).retrieve(hashed, 'access')


def test_search_api_exposes_semantic_metadata_and_citations(tmp_path, monkeypatch):
    from backend import gateway, main
    from backend.store import NetworkXGraphStore
    result = scanned(tmp_path)
    store = NetworkXGraphStore(tmp_path / 'analyses'); store.save_analysis(result)
    service = Orchestrator(tmp_path / 'indexes', embedding=ControlledEmbedder())
    monkeypatch.setattr(main, 'store', store)
    monkeypatch.setattr(gateway, '_orchestrator', lambda: service)
    client = TestClient(main.app)
    response = client.post(f'/api/analyses/{result.analysis_id}/retrieve', json={'question': 'Where is access decided?'})
    assert response.status_code == 200
    body = response.json()
    assert body['search_mode'] == 'semantic' and body['strategy'] == 'semantic'
    assert body['chunks'][0]['path'] == 'identity.py' and body['chunks'][0]['start_line'] == 1
    assert client.post(f'/api/analyses/{result.analysis_id}/retrieve', json={'question':'   '}).status_code == 400
