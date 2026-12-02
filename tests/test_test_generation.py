import io
import json
from pathlib import Path
import zipfile

import pytest

from backend.analyzer import analyze_source
from backend.services import test_generation as generation


def model_response(monkeypatch, cases):
    body = {'choices': [{'message': {'content': json.dumps({'cases': cases, 'assumptions': ['Source-inferred behavior'], 'reason': ''})}}],
            'usage': {'total_tokens': 20}}
    def response(request, timeout):
        payload = json.loads(request.data)
        assert payload['store'] is False
        assert payload['response_format']['json_schema']['strict'] is True
        return io.BytesIO(json.dumps(body).encode())
    monkeypatch.setattr(generation.urllib.request, 'urlopen', response)


def test_source_snapshot_omits_datasets_credentials_and_symlinks(tmp_path):
    source = tmp_path / 'repo'
    source.mkdir()
    (source / 'app.mjs').write_text('export function double(x){return x*2;}')
    (source / '.env').write_text('NEVER_SEND=secret')
    (source / 'big.csv').write_bytes(b'x' * 1_000_001)
    (source / 'link.py').symlink_to('/etc/passwd')
    output = tmp_path / 'snapshot'
    generation.source_snapshot(source, output)
    assert sorted(p.name for p in output.iterdir()) == ['app.mjs']


def test_model_bodies_become_registered_source_linked_javascript_tests(tmp_path, monkeypatch):
    model_response(monkeypatch, [
        {'name': 'positive doubles', 'body': 'const unit=await load();assert.equal(unit.double(3),6);'},
        {'name': 'zero stays zero', 'body': 'const unit=await load();assert.equal(unit.double(0),0);'}])
    target = {'target': 'math.mjs', 'runtime': 'javascript', 'scope': 'module',
              'functions': {'double': [1, 1]}, 'source': 'export function double(x){return x*2;}'}
    result = generation.generate_one(target, 'fixture-key', 'fixture-model')
    assert result['code'].count('test(') == 2
    assert 'loadModule("math.mjs"' in result['code']
    assert len(result['cases']) == 2


def test_invalid_mock_protocol_is_rejected_before_execution(monkeypatch):
    model_response(monkeypatch, [
        {'name': 'wrong mock', 'body': 'const unit=await load();global.window={};assert.equal(1,1);'},
        {'name': 'another', 'body': 'const unit=await load();assert.equal(unit.double(0),0);'}])
    target = {'target': 'math.js', 'runtime': 'javascript', 'scope': 'module', 'functions': {'double': [1, 1]}, 'source': 'function double(x){return x*2;}'}
    with pytest.raises(generation.GenerationError, match='before source evaluation'):
        generation.generate_one(target, 'fixture-key', 'fixture-model')


def test_python_generator_calls_real_function_loader(monkeypatch):
    model_response(monkeypatch, [
        {'name': 'positive adds', 'body': "unit=load()\nassert unit['add'](2,3)==5"},
        {'name': 'negative adds', 'body': "unit=load()\nassert unit['add'](-2,2)==0"}])
    target = {'target': 'math.py', 'runtime': 'python', 'scope': 'functions', 'functions': {'add': [1, 2]}, 'source': 'def add(a,b):\n    return a+b\n'}
    result = generation.generate_one(target, 'fixture-key', 'fixture-model')
    assert 'load_functions("math.py", ["add"]' in result['code']
    assert 'def test_generated_1' in result['code']


def test_python_loader_does_not_run_module_startup(tmp_path, monkeypatch):
    from backend.test_harness.harness import load_functions
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'math.py').write_text("raise RuntimeError('startup must not execute')\ndef add(a,b):\n    return a+b\n")
    assert load_functions('math.py', ['add'])['add'](2, 4) == 6
    with pytest.raises(ValueError):
        load_functions('../outside.py', ['add'])


def test_missing_generation_key_is_actionable_without_asking_for_test_files(monkeypatch):
    monkeypatch.delenv('XRAY_TEST_GENERATION_SECRET_ARN', raising=False)
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    with pytest.raises(generation.GenerationError, match='No test file needs to be added'):
        generation.generation_credentials()


def test_mjs_files_are_analyzed_and_supported_by_cloud_feature_discovery(tmp_path):
    from backend.services.features import discover_features
    (tmp_path / 'math.mjs').write_text('export function double(x){return x*2;}')
    result = analyze_source(tmp_path, 'team/math', 'main')
    assert result.summary.languages['JavaScript'] == 1
    assert discover_features(result, javascript=True)['features'][0]['supported']
    assert not discover_features(result)['features'][0]['supported']


def test_generated_bundle_includes_loaders_and_commit_evidence(monkeypatch):
    from backend import gateway
    from fastapi.testclient import TestClient
    from backend.main import app
    job = {'id': 'a'*32, 'repository': 'team/math', 'commit_sha': 'b'*40, 'generation': {
        'provider': 'fixture', 'model': 'fixture', 'notice': 'Inferred tests', 'function_spans': {}, 'module_functions': {},
        'files': [{'path': '__xray_generated__/math.test.cjs', 'code': 'fixture-code', 'target': 'math.mjs'}]}}
    monkeypatch.setattr(gateway, 'feature_test_result', lambda _: job)
    response = TestClient(app).get('/api/test-runs/'+'a'*32+'/generated-tests.zip')
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert '__xray_generated__/harness.cjs' in archive.namelist()
        assert '__xray_generated__/functions.json' in archive.namelist()
        assert json.loads(archive.read('generation-evidence.json'))['commit_sha'] == 'b'*40
