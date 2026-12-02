"""Exercise the deployed service without printing any secret values."""
import json
from pathlib import Path
import time
import urllib.request
import urllib.error
from urllib.parse import urlparse
import uuid
import argparse
import socket
import subprocess
import boto3

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--public-dns', action='store_true', help='Diagnose a stale local resolver using public DNS for this endpoint only; TLS verification remains enabled')
args = parser.parse_args()
manifest = json.loads((ROOT / 'infra/.deployment.json').read_text())
url = manifest['service']['activeConfigurations'][0]['ingressPaths'][0]['endpoint']
if args.public_dns:
    hostname = urlparse(url).hostname
    addresses = subprocess.check_output(['dig', '@1.1.1.1', '+short', hostname], text=True).splitlines()
    address = next(value for value in addresses if all(part.isdigit() for part in value.split('.')) and len(value.split('.')) == 4)
    original_getaddrinfo = socket.getaddrinfo
    def resolve(host, port, *arguments, **keywords):
        return original_getaddrinfo(address if host == hostname else host, port, *arguments, **keywords)
    socket.getaddrinfo = resolve
session = boto3.Session(profile_name='default', region_name=manifest['region'])
values = json.loads(session.client('secretsmanager').get_secret_value(SecretId=manifest['resources']['SecretArn'])['SecretString'])
client = uuid.uuid4().hex


def request(path, data=None, authorised=True, client_id=client):
    headers = {'Content-Type': 'application/json', 'X-XRay-Client-ID': client_id}
    if authorised:
        headers['X-XRay-Access-Key'] = values['XRAY_TEAM_KEY']
    req = urllib.request.Request(url + path, data=json.dumps(data).encode() if data is not None else None, headers=headers)
    with urllib.request.urlopen(req, timeout=120) as response:
        return json.load(response)


report = {'endpoint': url, 'public_dns_override': args.public_dns, 'health': request('/api/health', authorised=False)}
previous = ROOT / 'infra/.verification.json'
old_identifier = json.loads(previous.read_text()).get('analysis_id') if previous.exists() else None
if old_identifier:
    assert request(f'/api/analyses/{old_identifier}')['analysis_id'] == old_identifier
    report['previous_scan_available_after_rollout'] = True
try:
    request('/api/providers', authorised=False)
    raise AssertionError('API accepted an unauthorised request')
except urllib.error.HTTPError as exc:
    assert exc.code == 401
report['access_control'] = 'unauthorised request rejected'
providers = request('/api/providers')
report['providers'] = [p['label'] for p in providers if p['configured']]
job = request('/api/scan-jobs', {'repository_url': 'https://github.com/psf/requests'})
print('Queued real AWS scan:', job['id'], flush=True)
started = time.monotonic()
for _ in range(180):
    progress = request(f'/api/scan-jobs/{job["id"]}')
    if progress['status'] in {'completed', 'failed'}:
        break
    time.sleep(2)
assert progress['status'] == 'completed', progress
report['scan_seconds'] = round(time.monotonic() - started, 2)
identifier = progress['analysis_id']
analysis = request(f'/api/analyses/{identifier}')
report['analysis_id'] = identifier
report['summary'] = analysis['summary']
report['graph_nodes'] = len(request(f'/api/analyses/{identifier}/graph')['nodes'])
retrieval = request(f'/api/analyses/{identifier}/retrieve', {'question': 'How does the request function send HTTP requests?', 'k': 4})
assert retrieval['chunks']
report['retrieval'] = 'passed'
symbols = request(f'/api/analyses/{identifier}/symbols?q=request')
assert symbols
from urllib.parse import quote
impact = request(f'/api/analyses/{identifier}/impact/{quote(symbols[0]["symbol_id"], safe="/")}?depth=2')
assert impact['symbol']['symbol_id'] == symbols[0]['symbol_id']
report['impact'] = 'passed'
question = 'What primary programming language does this repository use?'
answer = request(f'/api/analyses/{identifier}/ask', {'question': question, 'provider': 'offline'})
assert answer['answers'][0]['answer'] and answer['answers'][0]['citations']
report['offline_answer'] = 'passed'
if any(p['id'] == 'openai' and p['configured'] for p in providers):
    try:
        answer = request(f'/api/analyses/{identifier}/ask', {'question': question, 'provider': 'openai'})
        report['gpt_answer'] = 'passed' if answer['answers'][0]['answer'] else 'empty'
    except urllib.error.HTTPError as exc:
        report['gpt_answer'] = f'provider call failed, API status {exc.code}; inspect provider account/configuration'
history = request(f'/api/analyses/{identifier}/history')
assert any(event['kind'] == 'question' for event in history)
assert not request(f'/api/analyses/{identifier}/history', client_id=uuid.uuid4().hex)
if old_identifier:
    assert any(event['analysis_id'] == identifier for event in request(f'/api/analyses/{old_identifier}/history'))
    report['repository_history_across_scans'] = 'passed'
report['history'] = 'persisted and isolated by device pseudonym'
report['cloud_test_worker'] = request('/api/testing/status')['available']
(ROOT / 'infra/.verification.json').write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))
