import json
import os
from pathlib import Path
import threading
import time

import pytest
from fastapi.testclient import TestClient

from backend.analyzer import analyze_source
from backend.services.features import discover_features
from backend.services.sandbox import (
    WorkerUnavailable, attach_feature_outcomes, container_arguments, parse_junit,
    run_restricted, sanitized_copy, worker_status,
)
from backend.services.test_jobs import TestJobs


def fixture_repo(root):
    root.mkdir(exist_ok=True)
    (root / 'billing.py').write_text('def total(a, b):\n    return a + b\n')
    (root / 'test_billing.py').write_text('from billing import total\ndef test_total():\n    assert total(2, 3) == 5\n')
    (root / 'untested.py').write_text('def refund():\n    return 0\n')
    return analyze_source(root, 'example/billing', 'main')


def test_feature_discovery_has_evidence_and_does_not_invent_tests(tmp_path):
    plan = discover_features(fixture_repo(tmp_path), tmp_path)
    billing = next(f for f in plan['features'] if f['path'] == 'billing.py')
    assert billing['tests'][0]['path'] == 'test_billing.py'
    assert billing['tests'][0]['reasons']
    untested = next(f for f in plan['features'] if f['path'] == 'untested.py')
    assert untested['status'] == 'no_matching_tests'
    assert not untested['tests']


def test_routes_are_static_candidates(tmp_path):
    (tmp_path / 'api.py').write_text('@app.post("/refund")\ndef refund():\n    return {}\n')
    result = analyze_source(tmp_path, 'example/app', 'main')
    feature = discover_features(result, tmp_path)['features'][0]
    assert feature['name'] == 'POST /refund'
    assert feature['kind'] == 'route'


def test_staging_excludes_credentials_and_symlinks(tmp_path):
    source, target = tmp_path / 'source', tmp_path / 'target'
    source.mkdir()
    (source / 'main.py').write_text('print("hello")')
    (source / '.env').write_text('SECRET=hidden')
    (source / 'private.key').write_text('not a real key')
    (source / 'link.py').symlink_to('/etc/passwd')
    (source / '.git').mkdir()
    (source / '.git/config').write_text('private metadata')
    sanitized_copy(source, target)
    assert list(p.name for p in target.iterdir()) == ['main.py']
    assert (target / 'main.py').stat().st_mode & 0o777 == 0o644


def test_container_policy_has_no_mounts_or_host_privileges():
    args = container_arguments('xray-test-owned', 'sha256:' + 'a' * 64)
    for flag, value in [('--network', 'none'), ('--user', '10001:10001'), ('--cap-drop', 'ALL'), ('--memory', '512m'), ('--pids-limit', '64')]:
        assert args[args.index(flag) + 1] == value
    assert '--read-only' in args
    assert 'no-new-privileges=true' in args
    assert not any(flag in args for flag in ['--privileged', '--volume', '-v', '--mount', '--env-file'])
    assert not any('docker.sock' in arg for arg in args)


def test_junit_outcomes_and_entity_rejection():
    cases = parse_junit(b'<testsuite><testcase file="test_a.py" name="a"/><testcase file="test_b.py" name="b"><failure/></testcase></testsuite>')
    assert [c['outcome'] for c in cases] == ['passed', 'failed']
    with pytest.raises(WorkerUnavailable):
        parse_junit(b'<!DOCTYPE x [<!ENTITY y "z">]><x/>')


def test_no_tests_never_means_feature_passed(tmp_path):
    features = discover_features(fixture_repo(tmp_path))['features']
    attached = attach_feature_outcomes(features, {'status': 'completed', 'cases': []})
    assert all(f['status'] != 'passed' for f in attached)


def test_failed_and_skipped_cases_are_not_all_passed(tmp_path):
    features = discover_features(fixture_repo(tmp_path))['features']
    result = attach_feature_outcomes(features, {'status': 'failed', 'cases': [{'file': 'test_billing.py', 'name': 'test_total', 'outcome': 'failed'}]})
    assert next(f for f in result if f['path'] == 'billing.py')['status'] == 'failed'


def test_restart_marks_incomplete_runs_interrupted(tmp_path):
    jobs = TestJobs(tmp_path)
    identifier = 'b' * 32
    jobs.save({'id': identifier, 'analysis_id': 'abcdef123456', 'status': 'cloning'})
    restarted = TestJobs(tmp_path)
    assert restarted.get(identifier)['status'] == 'interrupted'


def test_background_job_pins_revision_and_persists_report(monkeypatch, tmp_path):
    result = fixture_repo(tmp_path / 'original')
    result.analysis_id = 'abcdef123456'
    monkeypatch.setattr('backend.services.test_jobs.worker_status', lambda: {'available': True})
    monkeypatch.setattr('backend.services.test_jobs.GitService._clone_ref', lambda self, owner, repo, ref, dest: fixture_repo(dest))
    from subprocess import CompletedProcess
    monkeypatch.setattr('backend.services.test_jobs.GitService._run_git', lambda self, args: CompletedProcess(args, 0, 'a' * 40, ''))
    monkeypatch.setattr('backend.services.test_jobs.run_restricted', lambda *args, **kwargs: {'status': 'completed', 'cases': [{'file': 'test_billing.py', 'name': 'test_total', 'outcome': 'passed'}]})
    jobs = TestJobs(tmp_path / 'jobs')
    job = jobs.start(result)
    for _ in range(100):
        saved = jobs.get(job['id'])
        if saved.get('finished_at'):
            break
        time.sleep(.02)
    assert saved['status'] == 'completed'
    assert saved['commit_sha'] == 'a' * 40
    assert next(f for f in saved['features'] if f['path'] == 'billing.py')['status'] == 'passed'
    assert next(f for f in saved['features'] if f['path'] == 'untested.py')['status'] == 'no_matching_tests'
    assert jobs.list(result.analysis_id)[0]['id'] == job['id']


def test_feature_api_and_unavailable_worker_fail_closed(tmp_path, monkeypatch):
    from backend.main import app
    from backend.store import NetworkXGraphStore
    result = fixture_repo(tmp_path / 'source')
    result.analysis_id = 'abcdef123456'
    store = NetworkXGraphStore(tmp_path / 'analyses')
    store.save_analysis(result)
    monkeypatch.setattr('backend.main.store', store)
    monkeypatch.setattr('backend.services.test_jobs.worker_status', lambda: {'available': False, 'message': 'Docker unavailable'})
    client = TestClient(app)
    assert client.get('/api/analyses/abcdef123456/features').status_code == 200
    assert client.post('/api/analyses/abcdef123456/test-runs').status_code == 503
    assert not (tmp_path / 'test-runs').exists()


@pytest.mark.skipif(os.getenv('XRAY_TEST_INTEGRATION') != '1', reason='Requires an explicitly enabled local Docker integration run')
def test_real_worker_restrictions_cleanup_and_timeout(tmp_path, monkeypatch):
    assert worker_status()['available'], 'Build the worker image before integration testing'
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'test_isolation.py').write_text('''import os, socket
from pathlib import Path
import pytest
def test_restrictions():
    assert os.getuid() == 10001
    assert "XRAY_HOST_SENTINEL" not in os.environ
    assert not Path("/var/run/docker.sock").exists()
    with pytest.raises(OSError):
        Path("/opt/xray/forbidden").write_text("blocked")
    with pytest.raises(OSError):
        socket.create_connection(("1.1.1.1", 443), timeout=1)
''')
    monkeypatch.setenv('XRAY_HOST_SENTINEL', 'must-not-enter-worker')
    result = run_restricted(source, timeout=30)
    assert result['status'] == 'completed', result
    assert result['cases'][0]['outcome'] == 'passed'
    assert result['cases'][0]['file'] == 'test_isolation.py'
    (source / 'test_isolation.py').write_text('def test_failure():\n    assert False\n')
    failure = run_restricted(source, timeout=30)
    assert failure['status'] == 'failed'
    assert failure['cases'][0]['outcome'] == 'failed'
    cancelled = threading.Event()
    cancelled.set()
    assert run_restricted(source, cancel=cancelled)['status'] == 'cancelled'
    (source / 'test_isolation.py').write_text('import time\ndef test_slow():\n    time.sleep(20)\n')
    assert run_restricted(source, timeout=1)['status'] == 'timed_out'
    from backend.services.sandbox import command
    assert not command(['ps', '-aq', '--filter', 'label=com.codebasexray.job=true']).strip()


@pytest.mark.skipif(os.getenv('XRAY_TEST_INTEGRATION') != '1', reason='Requires Docker integration mode')
def test_api_to_real_worker_feature_results(tmp_path, monkeypatch):
    from backend.main import app
    from backend.store import NetworkXGraphStore
    from subprocess import CompletedProcess
    result = fixture_repo(tmp_path / 'original')
    result.analysis_id = 'fedcba123456'
    store = NetworkXGraphStore(tmp_path / 'analyses')
    store.save_analysis(result)
    monkeypatch.setattr('backend.main.store', store)
    monkeypatch.setattr('backend.services.test_jobs.GitService._clone_ref', lambda self, owner, repo, ref, dest: fixture_repo(dest))
    monkeypatch.setattr('backend.services.test_jobs.GitService._run_git', lambda self, args: CompletedProcess(args, 0, 'c' * 40, ''))
    client = TestClient(app)
    response = client.post('/api/analyses/fedcba123456/test-runs')
    assert response.status_code == 202
    identifier = response.json()['id']
    for _ in range(100):
        report = client.get(f'/api/test-runs/{identifier}').json()
        if report.get('finished_at'):
            break
        time.sleep(.1)
    assert report['status'] == 'completed', report
    billing = next(f for f in report['features'] if f['path'] == 'billing.py')
    assert billing['status'] == 'passed'
    assert report['execution']['cases'][0]['file'] == 'test_billing.py'
    assert client.get('/api/analyses/fedcba123456/test-runs').json()[0]['id'] == identifier


def test_colored_failure_report_keeps_every_case_and_failure():
    xml=b'<testsuite><testcase name="ok"/><testcase name="bad"><failure message="\x1b[31mMissing &lt;button&gt;\x1b[0m"/></testcase></testsuite>'
    cases=parse_junit(xml)
    assert [(c['name'],c['outcome']) for c in cases] == [('ok','passed'),('bad','failed')]
    with pytest.raises(WorkerUnavailable):
        parse_junit(b'<!DOC\x1b[31mTYPE x><testsuite/>')
