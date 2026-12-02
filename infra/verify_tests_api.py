"""Verify AWS ingestion -> test queue -> coordinator -> private task -> saved report."""
import argparse
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request
from urllib.parse import urlparse
import uuid

import boto3
from botocore.config import Config

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.cloud import CloudStore
from backend.cloud_tests import ACTIVE, CloudTestJobs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--queue-direct', action='store_true', help='Validate the coordinator before the API rollout enables tests')
    parser.add_argument('--public-dns', action='store_true')
    parser.add_argument('--cancel', action='store_true', help='Verify cancellation after a task has been launched')
    parser.add_argument('--analysis-id', help='Use an existing saved analysis instead of the small existing-suite demo')
    parser.add_argument('--accept-review', action='store_true', help='Accept preserved failures of AI-inferred checks; require actual generated-case evidence')
    args = parser.parse_args()
    m = json.loads((ROOT / 'infra/.deployment.json').read_text())
    t = json.loads((ROOT / 'infra/.test-deployment.json').read_text())
    session = boto3.Session(profile_name='default', region_name=m['region'])
    url = m['service']['activeConfigurations'][0]['ingressPaths'][0]['endpoint']
    if args.public_dns:
        host = urlparse(url).hostname
        addresses = subprocess.check_output(['dig', '@1.1.1.1', '+short', host], text=True).splitlines()
        address = next(a for a in addresses if len(a.split('.')) == 4 and all(p.isdigit() for p in a.split('.')))
        original = socket.getaddrinfo
        socket.getaddrinfo = lambda h, p, *a, **k: original(address if h == host else h, p, *a, **k)
    secret = json.loads(session.client('secretsmanager').get_secret_value(SecretId=m['resources']['SecretArn'])['SecretString'])
    client = uuid.uuid4().hex
    def request(path, body=None):
        req = urllib.request.Request(url + path, data=json.dumps(body).encode() if body is not None else None,
            headers={'Content-Type': 'application/json', 'X-XRay-Access-Key': secret['XRAY_TEAM_KEY'], 'X-XRay-Client-ID': client})
        with urllib.request.urlopen(req, timeout=30) as response:
            return json.load(response)
    report_path = ROOT / 'infra/.test-api-verification.json'
    previous = json.loads(report_path.read_text()) if report_path.exists() else {}
    identifier = args.analysis_id or previous.get('analysis_id')
    if not identifier:
        scan = request('/api/scan-jobs', {'repository_url': 'https://github.com/navdeep-G/samplemod'})
        for _ in range(180):
            progress = request('/api/scan-jobs/' + scan['id'])
            if progress['status'] in {'completed', 'failed'}:
                break
            time.sleep(2)
        assert progress['status'] == 'completed', progress
        identifier = progress['analysis_id']
    analysis = request(f'/api/analyses/{identifier}')
    print('AWS repository analysis:', analysis['repository'], identifier, flush=True)
    if args.queue_direct:
        store = CloudStore(ROOT / 'data/analyses', bucket=m['resources']['Bucket'], table=m['resources']['Table'],
            s3=session.client('s3', config=Config(signature_version='s3v4')),
            dynamodb=session.resource('dynamodb').Table(m['resources']['Table']), sqs=session.client('sqs'))
        jobs = CloudTestJobs(store, t['resources']['TestQueue'])
        job = jobs.start(store.load_analysis(identifier))
        get = lambda: jobs.get(job['id'])
    else:
        assert request('/api/testing/status')['available']
        job = request(f'/api/analyses/{identifier}/test-runs', {})
        get = lambda: request(f'/api/test-runs/{job["id"]}')
    last = None
    cancellation_sent = False
    for _ in range(300):
        progress = get()
        if progress['status'] != last:
            print('AWS test:', progress['status'], flush=True)
            last = progress['status']
        if args.cancel and not cancellation_sent and progress['status'] in {'starting', 'testing'}:
            if args.queue_direct:
                jobs.cancel(job['id'])
            else:
                request(f'/api/test-runs/{job["id"]}/cancel', {})
            cancellation_sent = True
        if progress['status'] not in ACTIVE:
            break
        time.sleep(2)
    execution = progress.get('execution', {})
    if args.cancel:
        assert cancellation_sent and progress['status'] == 'cancelled', progress
        assert execution.get('task_arn')
        ecs = session.client('ecs')
        for _ in range(40):
            task = ecs.describe_tasks(cluster=m['resources']['ClusterArn'], tasks=[execution['task_arn']])['tasks'][0]
            if task['lastStatus'] == 'STOPPED':
                break
            time.sleep(3)
        assert task['lastStatus'] == 'STOPPED'
        previous.update(coordinator_cancellation_verified=True, cancelled_task=execution['task_arn'])
        report_path.write_text(json.dumps(previous, indent=2))
        print('Coordinator cancellation and task cleanup verified.', flush=True)
        return
    expected = {'completed', 'review_required'} if args.accept_review else {'completed'}
    if progress['status'] not in expected:
        print('ERROR:', progress.get('error'), execution.get('error'), execution.get('logs', '')[-4000:], flush=True)
    assert progress['status'] in expected, progress['status']
    assert execution['cases']
    if args.accept_review:
        generated = progress.get('generation', {}).get('files', [])
        assert generated and any(case['file'].startswith('__xray_generated__/') for case in execution['cases'])
        if progress['status'] == 'review_required':
            assert execution['exit_code'] != 0 and any(case['outcome'] == 'failed' for case in execution['cases'])
    else:
        assert all(case['outcome'] == 'passed' for case in execution['cases'])
    assert len(progress['commit_sha']) == 40 and execution['task_arn'] and execution['image_id']
    if not args.queue_direct:
        assert any(j['id'] == job['id'] for j in request(f'/api/analyses/{identifier}/test-runs'))
    report = {'repository': analysis['repository'], 'analysis_id': identifier, 'run_id': job['id'],
        'status': progress['status'], 'cases': len(execution['cases']),
        'passed': sum(c['outcome'] == 'passed' for c in execution['cases']),
        'failed': sum(c['outcome'] == 'failed' for c in execution['cases']),
        'generated_files': len(progress.get('generation', {}).get('files', [])), 'commit_sha': progress['commit_sha'],
        'task_arn': execution['task_arn'], 'image_digest': execution['image_id'], 'api_verified': not args.queue_direct}
    report_path.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
