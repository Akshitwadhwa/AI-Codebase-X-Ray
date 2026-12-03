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


def test_typescript_and_react_sources_survive_snapshot_and_are_selected(tmp_path):
    checkout, output = tmp_path / 'checkout', tmp_path / 'output'
    checkout.mkdir()
    (checkout / 'math.ts').write_text('export function double(x:number):number {return x*2;}')
    (checkout / 'Toggle.tsx').write_text("import React from 'react';export default function Toggle({onToggle}:{onToggle:()=>void}) {return <button onClick={onToggle}>Toggle</button>;}")
    (checkout / 'types.d.ts').write_text('export interface Nothing {x:string;}')
    (checkout / 'vite.config.ts').write_text('export default {};')
    generation.source_snapshot(checkout, output)
    targets, _ = generation.generation_targets(analyze_source(output, 'team/typed', 'main'), output, {'javascript'})
    assert {t['target']: t['scope'] for t in targets} == {'math.ts': 'module', 'Toggle.tsx': 'react'}
    assert all(t['loader'] == 'esm' for t in targets)
    assert (output / 'Toggle.tsx').is_file()


def test_generated_react_cases_use_actual_component_loader(monkeypatch):
    model_response(monkeypatch, [
        {'name': 'label', 'body': "const unit=await load();await unit.ui.render(unit.default,{label:'Start'});assert.equal(unit.ui.getByRole('button',{name:'Start'}).textContent,'Start');"},
        {'name': 'callback', 'body': "let calls=0;const unit=await load();await unit.ui.render(unit.default,{label:'Go',onClick:()=>calls++});await unit.ui.click(unit.ui.getByRole('button'));assert.equal(calls,1);"}])
    target = {'target': 'Button.tsx', 'runtime': 'javascript', 'scope': 'react', 'loader': 'esm',
              'functions': {'Button': [1, 1]}, 'source': 'export default function Button(p:any){return <button onClick={p.onClick}>{p.label}</button>}'}
    result = generation.generate_one(target, 'fixture-key', 'fixture-model')
    assert 'loadReact("Button.tsx"' in result['code']
    assert 'loadScript(' not in result['code']
    assert len(result['cases']) == 2


def test_runtime_inventory_names_unsupported_languages_and_component_frameworks(tmp_path):
    from backend.services.test_support import inspect_support, unsupported_message
    (tmp_path / 'main.go').write_text('package main')
    (tmp_path / 'App.vue').write_text('<template>hello</template>')
    (tmp_path / 'package.json').write_text('{"dependencies":{"vue":"3"}}')
    support = inspect_support(tmp_path)
    assert set(support['languages']) == {'Go', 'Vue'}
    assert 'Vue component tests' in support['unsupported']
    assert 'Go' in unsupported_message(support)
    assert 'No tests were executed' in unsupported_message(support)


def test_automatic_jsx_runtime_is_selected_from_react_package_metadata(tmp_path):
    (tmp_path/'package.json').write_text('{"dependencies":{"react":"19"}}')
    (tmp_path/'Greeting.jsx').write_text('export default function Greeting(){return <p>Hello</p>;}')
    targets,_=generation.generation_targets(analyze_source(tmp_path,'team/react','main'),tmp_path,{'javascript'})
    assert len(targets)==1 and targets[0]['scope']=='react'


def test_component_generation_rejects_calls_to_private_helpers(monkeypatch):
    model_response(monkeypatch,[
        {'name':'private helper','body':'const unit=await load();assert.equal(unit.getStatusText(),"paused");'},
        {'name':'other','body':'const unit=await load();assert.equal(unit.getStatusText(),"active");'}])
    target={'target':'Timer.tsx','runtime':'javascript','scope':'react',
            'functions':{'Timer':[1,6],'getStatusText':[2,3]},'source':'fixture'}
    with pytest.raises(generation.GenerationError,match='unavailable units: getStatusText'):
        generation.generate_one(target,'fixture-key','fixture-model')
