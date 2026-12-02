"""Actual Fargate isolation/failure/timeout/cancellation checks; no host execution."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import time
import uuid

import boto3
from botocore.config import Config

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.cloud import CloudStore
from backend.services.fargate import FargateExecutor


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile', default='default')
    args = parser.parse_args()
    base = json.loads((ROOT / 'infra/.deployment.json').read_text())
    test = json.loads((ROOT / 'infra/.test-deployment.json').read_text())
    session = boto3.Session(profile_name=args.profile, region_name=base['region'])
    s3 = session.client('s3', config=Config(signature_version='s3v4', s3={'addressing_style': 'virtual'}))
    store = CloudStore(ROOT / 'data/analyses', bucket=base['resources']['Bucket'], table=base['resources']['Table'],
        s3=s3, dynamodb=session.resource('dynamodb').Table(base['resources']['Table']), sqs=session.client('sqs'))
    ecs = session.client('ecs')
    executor = FargateExecutor(store, ecs=ecs, cluster=base['resources']['ClusterArn'],
        task=test['resources']['TaskDefinition'], subnet=test['resources']['Subnet'], security_group=test['resources']['SecurityGroup'])
    definitions = {
        'isolation': '''import os, socket, pathlib, pytest
def test_unprivileged_process():
    assert os.getuid() == 10001
    state = pathlib.Path('/proc/self/status').read_text()
    assert 'CapEff:\\t0000000000000000' in state
    assert 'NoNewPrivs:\\t1' in state
def test_credentials_are_absent():
    for key in ['XRAY_INPUT_URL', 'XRAY_RESULT_URL', 'AWS_CONTAINER_CREDENTIALS_RELATIVE_URI', 'OPENAI_API_KEY']:
        assert key not in os.environ
    with pytest.raises(PermissionError):
        pathlib.Path('/proc/1/environ').read_bytes()
def test_general_egress_is_blocked():
    with pytest.raises(OSError):
        socket.create_connection(('1.1.1.1', 443), timeout=2)
def test_root_is_read_only(tmp_path):
    assert os.statvfs('/').f_flag & os.ST_RDONLY
    with pytest.raises(OSError):
        pathlib.Path('/opt/xray/untrusted-write').write_text('blocked')
    (tmp_path / 'allowed').write_text('ok')
''',
        'failure': 'def test_expected_failure():\n    assert 1 == 2\n',
        'timeout': 'import time\ndef test_timeout():\n    time.sleep(60)\n',
        'cancellation': 'import time\ndef test_cancel():\n    time.sleep(60)\n',
    }
    report = {}
    with tempfile.TemporaryDirectory(prefix='xray-fargate-checks-') as directory:
        for name, code in definitions.items():
            identifier = uuid.uuid4().hex
            source = Path(directory) / name
            source.mkdir()
            (source / 'test_worker.py').write_text(code)
            executor.stage(source, identifier)
            job = {'id': identifier, 'status': 'queued'}
            def step(state):
                job['status'] = state
                print(name, state, flush=True)
            execution = executor.run(job, step, lambda: name == 'cancellation' and job['status'] == 'testing',
                                     timeout=2 if name == 'timeout' else 120)
            expected = {'isolation': 'completed', 'failure': 'failed', 'timeout': 'timed_out', 'cancellation': 'cancelled'}[name]
            if execution['status'] != expected:
                print(json.dumps(execution, indent=2), flush=True)
                raise AssertionError(f'{name}: expected {expected}, got {execution["status"]}')
            if name == 'isolation':
                assert len(execution['cases']) == 4 and all(c['outcome'] == 'passed' for c in execution['cases'])
            # Cancellation returns after requesting stop; verify eventual cleanup.
            for _ in range(40):
                task = ecs.describe_tasks(cluster=executor.cluster, tasks=[job['task_arn']])['tasks'][0]
                if task['lastStatus'] == 'STOPPED':
                    break
                time.sleep(3)
            assert task['lastStatus'] == 'STOPPED', 'Test task did not stop'
            report[name] = {'status': execution['status'], 'case_count': len(execution['cases']),
                            'task': job['task_arn'], 'task_stopped': True, 'image_digest': execution.get('image_id')}
            print(name, 'verified', flush=True)
    (ROOT / 'infra/.test-verification.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
