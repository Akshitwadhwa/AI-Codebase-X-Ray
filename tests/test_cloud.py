import json
from pathlib import Path
import pytest

boto3 = pytest.importorskip('boto3')
moto = pytest.importorskip('moto')
from backend.cloud import CloudStore, load_cloud_secrets
from backend.activity import LocalActivity
from backend.analyzer import analyze_source
from backend.graph import build_graph
from backend.services.orchestrator import Orchestrator


@pytest.fixture
def cloud(tmp_path):
    with moto.mock_aws():
        session = boto3.Session(region_name='us-east-1')
        s3 = session.client('s3')
        s3.create_bucket(Bucket='xray-test-artifacts')
        db = session.resource('dynamodb')
        table = db.create_table(TableName='xray', BillingMode='PAY_PER_REQUEST',
            AttributeDefinitions=[{'AttributeName': key, 'AttributeType': 'S'} for key in ['pk', 'sk', 'gsi1pk', 'gsi1sk']],
            KeySchema=[{'AttributeName': 'pk', 'KeyType': 'HASH'}, {'AttributeName': 'sk', 'KeyType': 'RANGE'}],
            GlobalSecondaryIndexes=[{'IndexName': 'recent', 'KeySchema': [{'AttributeName': 'gsi1pk', 'KeyType': 'HASH'}, {'AttributeName': 'gsi1sk', 'KeyType': 'RANGE'}], 'Projection': {'ProjectionType': 'ALL'}}])
        sqs = session.client('sqs')
        queue = sqs.create_queue(QueueName='scans')['QueueUrl']
        yield CloudStore(tmp_path, bucket='xray-test-artifacts', table='xray', s3=s3, dynamodb=table, sqs=sqs, queue_url=queue)


def result(tmp_path):
    (tmp_path / 'README.md').write_text('A Python billing application with a refund service.')
    (tmp_path / 'billing.py').write_text('def refund():\n    return 0\n')
    scanned = analyze_source(tmp_path, 'team/billing', 'main')
    scanned.analysis_id = 'abcdef123456'
    return scanned


def test_cloud_artifacts_survive_a_new_store_instance(cloud, tmp_path):
    scanned = result(tmp_path)
    cloud.save_analysis(scanned)
    graph = build_graph(scanned)
    graph.analysis_id = scanned.analysis_id
    cloud.save_graph(graph)
    Orchestrator(artifacts=cloud).index(scanned)
    fresh = CloudStore(tmp_path / 'another-cache', bucket=cloud.bucket, table=cloud.table, s3=cloud.s3, dynamodb=cloud.db, sqs=cloud.sqs)
    assert fresh.load_analysis(scanned.analysis_id).repository == 'team/billing'
    assert fresh.load_graph(scanned.analysis_id).nodes
    assert fresh.get_artifact(scanned.analysis_id, 'knowledge')['chunks']
    assert fresh.list_analyses()[0].analysis_id == scanned.analysis_id


def test_repository_history_is_device_scoped_and_cross_scan(cloud):
    client = 'a' * 32
    cloud.record('Team/Billing', client, 'question', {'question': 'How do refunds work?', 'answers': []}, 'abcdef123456')
    assert cloud.history('team/billing', client)[0]['payload']['question'] == 'How do refunds work?'
    assert not cloud.history('team/billing', 'b' * 32)


def test_cloud_queue_has_durable_job_record(cloud):
    job = cloud.enqueue_scan('https://github.com/team/billing', 'a' * 32)
    assert cloud.get_job(job['id'])['status'] == 'queued'
    message = cloud.sqs.receive_message(QueueUrl=cloud.queue_url)['Messages'][0]
    assert json.loads(message['Body'])['id'] == job['id']
    with pytest.raises(ValueError):
        cloud.get_job('../bad')


def test_secret_loading_does_not_allow_arbitrary_environment_changes(monkeypatch):
    with moto.mock_aws():
        monkeypatch.setenv('AWS_DEFAULT_REGION', 'us-east-1')
        sm = boto3.client('secretsmanager', region_name='us-east-1')
        secret = sm.create_secret(Name='xray', SecretString=json.dumps({'OPENAI_API_KEY': 'test-only', 'XRAY_TEAM_KEY': 'a' * 48, 'PATH': 'do-not-overwrite'}))
        monkeypatch.setenv('XRAY_SECRET_ARN', secret['ARN'])
        monkeypatch.setenv('OPENAI_API_KEY', '')
        original_path = __import__('os').environ['PATH']
        load_cloud_secrets()
        assert __import__('os').environ['OPENAI_API_KEY'] == 'test-only'
        assert __import__('os').environ['PATH'] == original_path


def test_local_history_uses_safe_paths(tmp_path):
    activity = LocalActivity(tmp_path)
    activity.record('team/repo', 'bad/../client', 'search', {'query': 'refund'})
    assert activity.history('TEAM/REPO', None)[0]['payload']['query'] == 'refund'


def test_queued_scan_worker_persists_complete_results(cloud, monkeypatch):
    from backend.cloud_worker import process_job
    def download(self, owner, repo, destination):
        source = destination / 'source/billing'
        source.mkdir(parents=True)
        result(source)
        return 'main'
    monkeypatch.setattr('backend.cloud_worker.GitService.download', download)
    client = 'd' * 32
    job = cloud.enqueue_scan('https://github.com/team/billing', client)
    process_job(cloud, job['id'])
    saved = cloud.get_job(job['id'])
    assert saved['status'] == 'completed'
    assert cloud.load_analysis(saved['analysis_id']).repository == 'team/billing'
    assert cloud.get_artifact(saved['analysis_id'], 'knowledge')['chunks']
    assert cloud.history('team/billing', client)[0]['kind'] == 'analysis'


def test_cloud_test_queue_limits_concurrency_and_preserves_cancellation(cloud, tmp_path):
    from backend.cloud_tests import CloudTestJobs
    from backend.services.test_jobs import JobBusy
    jobs = CloudTestJobs(cloud, cloud.queue_url)
    job = jobs.start(result(tmp_path))
    with pytest.raises(JobBusy):
        jobs.start(result(tmp_path))
    assert jobs.cancel(job['id'])['status'] == 'cancellation_requested'
    job['status'] = 'testing'
    jobs.save(job)
    assert jobs.cancelled(job['id'])
    assert CloudTestJobs(cloud).get(job['id'])['status'] == 'testing'
    assert jobs.list(job['analysis_id'])[0]['id'] == job['id']
    jobs.release(job['id'])
    assert jobs.start(result(tmp_path))['id'] != job['id']


def test_fargate_executor_uses_private_task_and_collects_test_evidence(cloud, monkeypatch):
    from unittest.mock import Mock
    from backend.services.fargate import FargateExecutor
    ecs = Mock()
    ecs.run_task.return_value = {'tasks': [{'taskArn': 'arn:task/one'}]}
    ecs.describe_tasks.return_value = {'tasks': [{'lastStatus': 'STOPPED', 'containers': [{'name': 'python-tests', 'imageDigest': 'sha256:worker'}]}]}
    identifier = 'e' * 32
    cloud._put_json(f'test-runs/{identifier}/execution.json', {'status': 'completed', 'exit_code': 0,
        'logs': 'one test passed', 'junit_xml': '<testsuite><testcase file="test_a.py" name="a"/></testsuite>'})
    runner = FargateExecutor(cloud, ecs=ecs, cluster='cluster', task='definition', subnet='private', security_group='restricted')
    job = {'id': identifier, 'status': 'queued'}
    result = runner.run(job, lambda state: job.update(status=state), lambda: False)
    request = ecs.run_task.call_args.kwargs
    assert request['networkConfiguration']['awsvpcConfiguration']['assignPublicIp'] == 'DISABLED'
    env = request['overrides']['containerOverrides'][0]['environment']
    assert {entry['name'] for entry in env} == {'XRAY_INPUT_URL', 'XRAY_RESULT_URL', 'XRAY_RUN_ID', 'XRAY_TEST_TIMEOUT'}
    assert result['cases'][0]['outcome'] == 'passed'
    assert result['image_id'] == 'sha256:worker'
    ecs.stop_task.assert_not_called()


def test_fargate_cancellation_stops_the_owned_task(cloud):
    from unittest.mock import Mock
    from backend.services.fargate import FargateExecutor
    ecs = Mock()
    runner = FargateExecutor(cloud, ecs=ecs, cluster='cluster', task='definition', subnet='private', security_group='restricted')
    job = {'id': 'f' * 32, 'task_arn': 'arn:task/owned', 'status': 'testing'}
    assert runner.run(job, lambda _: None, lambda: True)['status'] == 'cancelled'
    assert ecs.stop_task.call_args.kwargs['task'] == 'arn:task/owned'


def test_cloud_test_controller_maps_results_and_pins_checkout(cloud, tmp_path, monkeypatch):
    from subprocess import CompletedProcess
    from backend.cloud_tests import CloudTestJobs
    from backend.cloud_test_worker import process_job
    from unittest.mock import Mock
    scanned = result(tmp_path)
    jobs = CloudTestJobs(cloud, cloud.queue_url)
    job = jobs.start(scanned)
    def clone(self, owner, repo, ref, target):
        target.mkdir()
        (target / 'billing.py').write_text('def refund():\n    return 0\n')
        (target / 'test_billing.py').write_text('from billing import refund\ndef test_refund():\n    assert refund() == 0\n')
    monkeypatch.setattr('backend.cloud_test_worker.GitService._clone_ref', clone)
    monkeypatch.setattr('backend.cloud_test_worker.GitService._run_git', lambda *args: CompletedProcess([], 0, 'a' * 40))
    executor = Mock()
    executor.run.return_value = {'status': 'completed', 'exit_code': 0, 'cases': [{'file': 'test_billing.py', 'name': 'test_refund', 'outcome': 'passed'}]}
    process_job(jobs, job['id'], executor=executor)
    saved = jobs.get(job['id'])
    assert saved['status'] == 'completed'
    assert saved['commit_sha'] == 'a' * 40
    assert next(f for f in saved['features'] if f['path'] == 'billing.py')['status'] == 'passed'
    assert saved['finished_at']


def test_cloud_feature_api_queues_and_exposes_reports(cloud, tmp_path, monkeypatch):
    from backend import main
    from fastapi.testclient import TestClient
    monkeypatch.setenv('XRAY_CLOUD', '1')
    monkeypatch.setenv('XRAY_TEST_QUEUE', cloud.queue_url)
    monkeypatch.setattr(main, 'store', cloud)
    scanned = result(tmp_path)
    cloud.save_analysis(scanned)
    client = TestClient(main.app)
    assert client.get('/api/testing/status').json()['available']
    response = client.post(f'/api/analyses/{scanned.analysis_id}/test-runs')
    assert response.status_code == 202
    identifier = response.json()['id']
    assert client.get(f'/api/test-runs/{identifier}').json()['status'] == 'queued'
    assert client.get(f'/api/analyses/{scanned.analysis_id}/test-runs').json()[0]['id'] == identifier
    assert client.post(f'/api/test-runs/{identifier}/cancel').status_code == 200


def private_clients(cloud, monkeypatch):
    from backend import main
    from fastapi.testclient import TestClient
    monkeypatch.setattr(main, 'CLOUD', True)
    monkeypatch.setattr(main, 'store', cloud)
    monkeypatch.setenv('XRAY_CLOUD', '1')
    monkeypatch.setenv('XRAY_TEST_QUEUE', cloud.queue_url)
    clients, credentials = [], []
    for _ in range(2):
        client = TestClient(main.app)
        # Even a duplicated/spoofed installation ID cannot claim an existing workspace.
        response = client.post('/api/workspaces', json={'installation_id': 'a' * 32})
        assert response.status_code == 201
        value = response.json()
        client.headers.update({'Authorization': 'Bearer ' + value['access_token']})
        clients.append(client); credentials.append(value)
    assert credentials[0]['workspace_id'] != credentials[1]['workspace_id']
    return clients, credentials


def test_workspace_auth_never_accepts_ids_shared_keys_or_tampered_tokens(cloud, monkeypatch):
    from backend import main
    from fastapi.testclient import TestClient
    clients, credentials = private_clients(cloud, monkeypatch)
    raw = TestClient(main.app)
    for headers in [{}, {'X-XRay-Client-ID': 'a' * 32}, {'X-XRay-Access-Key': 'old-team-key'},
                    {'Authorization': 'Bearer ' + credentials[0]['access_token'] + 'x'}]:
        assert raw.get('/api/analyses', headers=headers).status_code == 401
    assert clients[0].get('/api/workspace', headers={'X-XRay-Workspace-ID': credentials[1]['workspace_id']}).json()['workspace_id'] == credentials[0]['workspace_id']
    stored = cloud.db.get_item(Key={'pk': 'WORKSPACE#' + credentials[0]['workspace_id'], 'sk': 'META'})['Item']
    assert 'access_token' not in stored and credentials[0]['access_token'] not in json.dumps(stored, default=str)
    assert len(stored['token_hash']) == 64
    assert raw.post('/api/workspaces', json={'installation_id': 'invalid'}).status_code == 400


def test_workspace_ownership_blocks_every_analysis_endpoint_and_test_report(cloud, tmp_path, monkeypatch):
    from backend.cloud_tests import CloudTestJobs
    clients, credentials = private_clients(cloud, monkeypatch)
    owner, other = clients
    a = cloud.for_workspace(credentials[0]['workspace_id'])
    scanned = result(tmp_path); a.save_analysis(scanned)
    graph = build_graph(scanned); graph.analysis_id = scanned.analysis_id; a.save_graph(graph)
    jobs = CloudTestJobs(a, cloud.queue_url)
    job = jobs.start(scanned)
    base = '/api/analyses/' + scanned.analysis_id
    assert owner.get('/api/analyses').json()[0]['analysis_id'] == scanned.analysis_id
    assert other.get('/api/analyses').json() == []
    for suffix in ['', '/knowledge', '/features', '/symbols', '/graph', '/file?path=billing.py', '/history', '/test-runs', '/impact/unknown']:
        assert other.get(base + suffix).status_code == 404, suffix
    for suffix, payload in [('/ask', {'question': 'refund', 'provider': 'offline'}), ('/retrieve', {'question': 'refund'}),
                            ('/explain', {'symbol_id': 'unknown', 'provider': 'offline'}), ('/test-runs', None)]:
        assert other.post(base + suffix, json=payload).status_code == 404, suffix
    assert other.get('/api/test-runs/' + job['id']).status_code == 404
    assert other.get('/api/test-runs/' + job['id'] + '/generated-tests.zip').status_code == 404
    assert other.post('/api/test-runs/' + job['id'] + '/cancel').status_code == 404
    assert not jobs.cancelled(job['id'])
    assert owner.get('/api/test-runs/' + job['id']).status_code == 200
    a.record(scanned.repository, 'a' * 32, 'question', {'answer': 'owner only'}, scanned.analysis_id)
    assert owner.get(base + '/history').json()[0]['payload']['answer'] == 'owner only'
    keys = [x['Key'] for x in cloud.s3.list_objects_v2(Bucket=cloud.bucket)['Contents']]
    assert all(key.startswith('workspaces/' + a.workspace_id + '/') for key in keys)
    message = cloud.sqs.receive_message(QueueUrl=cloud.queue_url)['Messages'][0]
    assert json.loads(message['Body'])['workspace_id'] == a.workspace_id


def test_workspace_scan_jobs_and_concurrent_requests_keep_their_owner(cloud, tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    clients, credentials = private_clients(cloud, monkeypatch)
    for i, value in enumerate(credentials):
        scoped = cloud.for_workspace(value['workspace_id'])
        scanned = result(tmp_path) if i == 0 else scanned.model_copy(update={'analysis_id': '111111111111'})
        scoped.save_analysis(scanned)
    job = clients[0].post('/api/scan-jobs', json={'repository_url': 'https://github.com/team/billing'}).json()
    assert clients[0].get('/api/scan-jobs/' + job['id']).status_code == 200
    assert clients[1].get('/api/scan-jobs/' + job['id'], headers={'X-XRay-Client-ID': 'a' * 32}).status_code == 404
    def read(i):
        expected = 'abcdef123456' if i % 2 == 0 else '111111111111'
        found = clients[i % 2].get('/api/analyses').json()
        return [x['analysis_id'] for x in found] == [expected]
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert all(pool.map(read, range(24)))


def test_scoped_scan_worker_writes_knowledge_graph_and_history_in_workspace(cloud, tmp_path, monkeypatch):
    from backend.cloud_worker import process_job
    scoped = cloud.for_workspace('a' * 32)
    def download(self, owner, repo, destination):
        source = destination / 'source/billing'; source.mkdir(parents=True); result(source); return 'main'
    monkeypatch.setattr('backend.cloud_worker.GitService.download', download)
    job = scoped.enqueue_scan('https://github.com/team/billing', 'b' * 32)
    process_job(scoped, job['id'])
    saved = scoped.get_job(job['id']); assert saved['status'] == 'completed'
    assert scoped.load_graph(saved['analysis_id']).nodes
    assert scoped.get_artifact(saved['analysis_id'], 'knowledge')['chunks']
    assert scoped.history('team/billing', 'anything')[0]['kind'] == 'analysis'
    assert cloud.for_workspace('c' * 32).get_job(job['id']) is None
    assert cloud.load_analysis(saved['analysis_id']) is None


def test_workspace_rate_limit_is_atomic_and_independent(cloud):
    from backend.workspaces import WorkspaceService
    from fastapi import HTTPException
    service = WorkspaceService(cloud.db)
    service.consume('first', 'tests', 1, 3600)
    with pytest.raises(HTTPException) as caught: service.consume('first', 'tests', 1, 3600)
    assert caught.value.status_code == 429
    service.consume('second', 'tests', 1, 3600)


def test_owner_migration_preserves_originals_and_private_reports_without_duplicates(cloud, tmp_path):
    from backend.cloud_tests import CloudTestJobs
    from infra.migrate_workspace import migrate
    scanned = result(tmp_path); cloud.save_analysis(scanned)
    cloud.record(scanned.repository, 'd' * 32, 'question', {'answer': 'retained evidence'}, scanned.analysis_id)
    legacy = {'id': 'a' * 32, 'analysis_id': scanned.analysis_id, 'repository': scanned.repository,
        'created_at': '2026-12-01T00:00:00+00:00', 'status': 'completed', 'execution': {'cases': [{'outcome': 'passed'}]}}
    old = CloudTestJobs(cloud); old.save(legacy)
    assert migrate(cloud, 'b' * 32) == {'analyses': 1, 'test_runs': 1, 'history_events': 1}
    assert migrate(cloud, 'b' * 32) == {'analyses': 1, 'test_runs': 1, 'history_events': 1}
    target = cloud.for_workspace('b' * 32)
    assert target.load_analysis(scanned.analysis_id).repository == scanned.repository
    assert target.history(scanned.repository, 'different-device')[0]['payload']['answer'] == 'retained evidence'
    assert len(CloudTestJobs(target).list(scanned.analysis_id)) == 1
    assert CloudTestJobs(target).get(legacy['id'])['execution'] == legacy['execution']
    assert old.get(legacy['id']) == legacy
    assert cloud.for_workspace('c' * 32).load_analysis(scanned.analysis_id) is None
    assert CloudTestJobs(cloud.for_workspace('c' * 32)).get(legacy['id']) is None


def test_fargate_capabilities_use_workspace_paths_and_expiring_input_prefix(cloud, tmp_path):
    from backend.services.fargate import FargateExecutor
    from unittest.mock import Mock
    scoped = cloud.for_workspace('a' * 32)
    source = tmp_path / 'input'; source.mkdir(); (source / 'sample.py').write_text('assert True')
    executor = FargateExecutor(scoped, ecs=Mock(), cluster='c', task='t', subnet='s', security_group='g')
    identifier = 'b' * 32
    assert executor.stage(source, identifier) == f'test-inputs/{scoped.workspace_id}/{identifier}.tar'
    scoped._put_json(f'test-runs/{identifier}/execution.json', {'status': 'completed', 'junit_xml': '<testsuite><testcase name="sample"/></testsuite>'})
    assert executor.collect(identifier)['cases'][0]['name'] == 'sample'
    assert FargateExecutor(cloud.for_workspace('c' * 32), ecs=Mock(), cluster='c', task='t', subnet='s', security_group='g').collect(identifier) is None


def test_repository_test_history_backfills_legacy_runs_without_changing_reports(cloud, tmp_path, monkeypatch):
    from backend.cloud_tests import CloudTestJobs
    from infra.migrate_test_history import migrate
    scanned = result(tmp_path); cloud.save_analysis(scanned)
    newer = scanned.model_copy(update={'analysis_id': '111111111111', 'repository': 'TEAM/BILLING'})
    cloud.save_analysis(newer)
    other = scanned.model_copy(update={'analysis_id': '222222222222', 'repository': 'team/other'})
    cloud.save_analysis(other)
    jobs = CloudTestJobs(cloud)
    job = {'id': 'a' * 32, 'analysis_id': scanned.analysis_id, 'repository': scanned.repository,
        'created_at': '2026-12-01T00:00:00+00:00', 'status': 'review_required', 'commit_sha': 'b' * 40}
    jobs.save(job)
    # Simulate a run saved before repository pointers existed.
    pointer = {'pk': 'REPO_TESTS#team/billing', 'sk': job['created_at'] + '#' + job['id']}
    cloud.db.delete_item(Key=pointer)
    before = cloud.s3.head_object(Bucket=cloud.bucket, Key=f'test-runs/{job["id"]}/report.json')['ETag']
    assert jobs.list(newer.analysis_id) == []
    query = cloud.db.query
    monkeypatch.setattr(cloud.db, 'query', lambda **kwargs: query(**{**kwargs, 'Limit': 1}))
    assert migrate(cloud) == 1 and jobs.list(newer.analysis_id) == []
    assert migrate(cloud, apply=True) == 1
    assert migrate(cloud, apply=True) == 1  # Repeat safely, including paginated analysis listing.
    assert jobs.list(newer.analysis_id)[0]['id'] == job['id']
    assert not jobs.list(other.analysis_id)
    assert cloud.s3.head_object(Bucket=cloud.bucket, Key=f'test-runs/{job["id"]}/report.json')['ETag'] == before


def test_repository_history_reads_current_metadata_from_older_workers(cloud, tmp_path):
    from backend.cloud_tests import CloudTestJobs
    scanned = result(tmp_path); cloud.save_analysis(scanned)
    newer = scanned.model_copy(update={'analysis_id': '111111111111'})
    cloud.save_analysis(newer)
    jobs = CloudTestJobs(cloud)
    job = {'id': 'a' * 32, 'analysis_id': scanned.analysis_id, 'repository': scanned.repository,
        'created_at': '2026-12-01T00:00:00+00:00', 'status': 'queued'}
    jobs.save(job)
    cloud.db.update_item(Key={'pk': 'TESTS#' + scanned.analysis_id, 'sk': job['created_at'] + '#' + job['id']},
        UpdateExpression='SET #s=:s, commit_sha=:c', ExpressionAttributeNames={'#s': 'status'},
        ExpressionAttributeValues={':s': 'review_required', ':c': 'b' * 40})
    found = jobs.list(newer.analysis_id)
    assert found[0]['status'] == 'review_required' and found[0]['commit_sha'] == 'b' * 40


def test_repository_history_deduplicates_and_limits_newest_runs_across_scans(cloud, tmp_path):
    from backend.cloud_tests import CloudTestJobs
    scanned = result(tmp_path); cloud.save_analysis(scanned)
    newer = scanned.model_copy(update={'analysis_id': '111111111111'})
    cloud.save_analysis(newer)
    jobs = CloudTestJobs(cloud)
    for i in range(1, 25):
        jobs.save({'id': f'{i:032x}', 'analysis_id': scanned.analysis_id if i % 2 else newer.analysis_id,
            'repository': scanned.repository, 'status': 'completed', 'created_at': f'2026-11-{i:02}T00:00:00+00:00'})
    found = jobs.list(newer.analysis_id)
    assert [r['id'] for r in found] == [f'{i:032x}' for i in range(24, 4, -1)]


@pytest.mark.parametrize('execution_status,expected_status', [('completed', 'completed'), ('failed', 'review_required')])
def test_missing_tests_are_generated_without_copying_large_datasets(cloud, tmp_path, monkeypatch, execution_status, expected_status):
    from subprocess import CompletedProcess
    from unittest.mock import Mock
    from backend.cloud_tests import CloudTestJobs
    from backend.cloud_test_worker import process_job
    jobs = CloudTestJobs(cloud, cloud.queue_url)
    job = jobs.start(result(tmp_path))
    def clone(self, owner, repo, ref, target):
        target.mkdir()
        (target / 'main.py').write_text('def analyze():\n    return 1\n')
        (target / 'dataset.csv').write_bytes(b'x' * 1_000_001)
        (target / '.git').mkdir()
        (target / '.git/test_ignored.py').write_text('def test_ignored(): pass')
        (target / 'test_link.py').symlink_to(target / 'main.py')
    monkeypatch.setattr('backend.cloud_test_worker.GitService._clone_ref', clone)
    monkeypatch.setattr('backend.cloud_test_worker.GitService._run_git', lambda *args: CompletedProcess([], 0, 'a' * 40))
    def forbidden_copy(*args):
        raise AssertionError('No-test repositories must not stage datasets')
    monkeypatch.setattr('backend.cloud_test_worker.sanitized_copy', forbidden_copy)
    def generate(result, source, runtimes, cancelled):
        folder = source / '__xray_generated__'
        folder.mkdir()
        (folder / 'test_auto.py').write_text('from harness import load_functions\ndef test_auto():\n    assert load_functions("main.py", ["analyze"])["analyze"]() == 1\n')
        return {'provider': 'test-double', 'model': 'fixture', 'notice': 'Generated fixture',
            'files': [{'target': 'main.py', 'runtime': 'python', 'scope': 'functions', 'functions': ['analyze'],
                       'path': '__xray_generated__/test_auto.py', 'code': 'fixture'}], 'uncovered': []}
    monkeypatch.setattr('backend.cloud_test_worker.generate_suite', generate)
    executor = Mock()
    outcome = 'passed' if execution_status == 'completed' else 'failed'
    executor.run.return_value = {'status': execution_status, 'exit_code': 0 if outcome == 'passed' else 1,
        'cases': [{'file': '__xray_generated__/test_auto.py', 'name': 'test_auto', 'outcome': outcome}]}
    process_job(jobs, job['id'], executor=executor)
    saved = jobs.get(job['id'])
    assert saved['status'] == expected_status
    assert saved['generation']['files']
    assert saved['execution']['cases'][0]['outcome'] == outcome
    if expected_status == 'review_required':
        assert saved['execution']['exit_code'] == 1
        assert 'not rewritten' in saved['message']
    assert not saved.get('error')
    executor.stage.assert_called_once()
    executor.run.assert_called_once()


def test_ui_assets_require_a_fresh_response():
    from backend.main import app
    from fastapi.testclient import TestClient
    client = TestClient(app)
    for path in ['/', '/feature-testing.js']:
        response = client.get(path)
        assert response.status_code == 200
        assert response.headers['cache-control'] == 'no-store'


def test_fargate_template_has_no_task_role_or_internet_gateway():
    import importlib.util
    path = Path(__file__).parents[1] / 'infra/test_stack.py'
    spec = importlib.util.spec_from_file_location('xray_test_stack', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    resources = module.template()['Resources']
    task = resources['PythonTask']['Properties']
    assert 'TaskRoleArn' not in task
    assert task['ContainerDefinitions'][0]['ReadonlyRootFilesystem']
    assert not any(r['Type'] in {'AWS::EC2::InternetGateway', 'AWS::EC2::NatGateway', 'AWS::EC2::Route'} for r in resources.values())
    # The trusted generator can retrieve the selected model secret; the test task cannot.
    assert 'secretsmanager:GetSecretValue' in json.dumps(resources['ControllerRole'])
    assert 'GenerationSecretArn' in json.dumps(resources['ControllerTask'])
    assert 'GenerationSecretArn' not in json.dumps(task)


def test_unsupported_repository_is_not_submitted_and_names_its_language(cloud, tmp_path, monkeypatch):
    from subprocess import CompletedProcess
    from unittest.mock import Mock
    from backend.cloud_tests import CloudTestJobs
    from backend.cloud_test_worker import process_job
    jobs = CloudTestJobs(cloud, cloud.queue_url)
    job = jobs.start(result(tmp_path))
    def clone(self, owner, repo, ref, target):
        target.mkdir()
        (target / 'main.go').write_text('package main\nfunc main() {}')
    monkeypatch.setattr('backend.cloud_test_worker.GitService._clone_ref', clone)
    monkeypatch.setattr('backend.cloud_test_worker.GitService._run_git', lambda *args: CompletedProcess([], 0, 'a' * 40))
    generate = Mock(side_effect=AssertionError('Unsupported repositories must not call a model'))
    monkeypatch.setattr('backend.cloud_test_worker.generate_suite', generate)
    executor = Mock()
    process_job(jobs, job['id'], executor=executor)
    saved = jobs.get(job['id'])
    assert saved['status'] == 'unsupported'
    assert saved['support']['languages'] == ['Go']
    assert 'Tests not submitted: Go' in saved['message']
    assert 'No tests were executed' in saved['message']
    assert 'execution' not in saved
    executor.run.assert_not_called()
    executor.stage.assert_not_called()
    assert saved['finished_at']


def test_setup_only_python_repo_is_not_mislabelled_as_an_unsupported_language(cloud, tmp_path, monkeypatch):
    from subprocess import CompletedProcess
    from unittest.mock import Mock
    from backend.cloud_tests import CloudTestJobs
    from backend.cloud_test_worker import process_job
    jobs=CloudTestJobs(cloud,cloud.queue_url)
    job=jobs.start(result(tmp_path))
    def clone(self,owner,repo,ref,target):
        target.mkdir();(target/'setup.py').write_text('from setuptools import setup\nsetup(name="empty")')
    monkeypatch.setattr('backend.cloud_test_worker.GitService._clone_ref',clone)
    monkeypatch.setattr('backend.cloud_test_worker.GitService._run_git',lambda *args:CompletedProcess([],0,'a'*40))
    executor=Mock();process_job(jobs,job['id'],executor=executor)
    saved=jobs.get(job['id']);assert saved['status']=='no_tests'
    assert 'No tests were submitted or executed' in saved['message']
    executor.run.assert_not_called()
