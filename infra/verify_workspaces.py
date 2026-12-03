"""Exercise anonymous setup, ownership and queued execution against the live API."""
import argparse
import json
from pathlib import Path
import socket
import subprocess
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse
import uuid

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-tests', action='store_true', help='Generate/run one real bounded AWS test job')
    parser.add_argument('--public-dns', action='store_true')
    args = parser.parse_args()
    state = json.loads((ROOT / 'infra/.deployment.json').read_text())
    origin = state['service']['activeConfigurations'][0]['ingressPaths'][0]['endpoint'].rstrip('/')
    if args.public_dns:
        host = urlparse(origin).hostname
        addresses = subprocess.check_output(['dig', '@1.1.1.1', '+short', host], text=True).splitlines()
        address = next(x for x in addresses if len(x.split('.')) == 4 and all(p.isdigit() for p in x.split('.')))
        resolve = socket.getaddrinfo
        socket.getaddrinfo = lambda h, p, *a, **kw: resolve(address if h == host else h, p, *a, **kw)
    installation = uuid.uuid4().hex
    def request(path, body=None, token=None, expected=200):
        headers = {'Content-Type': 'application/json', 'X-XRay-Client-ID': installation}
        if token: headers['Authorization'] = 'Bearer ' + token
        req = urllib.request.Request(origin + path, data=None if body is None else json.dumps(body).encode(), headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=120) as response:
                assert response.status == expected, response.status
                return json.load(response)
        except urllib.error.HTTPError as error:
            assert error.code == expected, f'{path}: HTTP {error.code}, expected {expected}'
            return None
    first = request('/api/workspaces', {'installation_id': installation}, expected=201)
    second = request('/api/workspaces', {'installation_id': installation}, expected=201)
    a, b = first['access_token'], second['access_token']
    assert first['workspace_id'] != second['workspace_id']
    request('/api/analyses', expected=401)
    assert request('/api/analyses', token=a) == request('/api/analyses', token=b) == []
    job = request('/api/scan-jobs', {'repository_url': 'https://github.com/Akshitwadhwa/budgetgurugram'}, a, 202)
    request('/api/scan-jobs/' + job['id'], token=b, expected=404)
    for _ in range(150):
        progress = request('/api/scan-jobs/' + job['id'], token=a)
        if progress['status'] in {'completed', 'failed'}: break
        time.sleep(2)
    assert progress['status'] == 'completed', progress.get('error')
    identifier = progress['analysis_id']; base = '/api/analyses/' + identifier
    assert request(base, token=a)['repository'] == 'Akshitwadhwa/budgetgurugram'
    assert request(base + '/graph', token=a)['nodes']
    for suffix in ['', '/graph', '/knowledge', '/history', '/test-runs']:
        request(base + suffix, token=b, expected=404)
    assert request('/api/analyses', token=b) == []
    answer = request(base + '/ask', {'question': 'Which routine stops the map motion?', 'provider': 'offline'}, a)
    assert answer['search_mode'] == 'semantic' and answer['answers'][0]['citations']
    assert any(e['kind'] == 'question' for e in request(base + '/history', token=a))
    report = {'anonymous_setup': True, 'workspace_separation': True, 'scan_id': identifier,
        'workspace_a': first['workspace_id'], 'workspace_b': second['workspace_id'],
        'scoped_scan_graph_qa_history': True, 'semantic_retrieval': True}
    if args.run_tests:
        run = request(base + '/test-runs', {}, a, 202)
        run_path = '/api/test-runs/' + run['id']
        request(run_path, token=b, expected=404)
        request(run_path + '/cancel', {}, b, 404)
        request(run_path + '/generated-tests.zip', token=b, expected=404)
        for _ in range(180):
            result = request(run_path, token=a)
            print('Scoped AWS test:', result['status'], flush=True)
            if result['status'] not in {'queued', 'cloning', 'discovering', 'generating', 'starting', 'testing'}: break
            time.sleep(5)
        assert result['status'] in {'completed', 'review_required'}, result.get('error')
        assert result['workspace_id'] == first['workspace_id'] and result['execution']['cases']
        assert len(request(base + '/test-runs', token=a)) == 1
        report.update(test_run_id=run['id'], test_status=result['status'], test_cases=len(result['execution']['cases']),
            other_workspace_cannot_read_cancel_or_download=True)
    (ROOT / 'infra/.workspace-verification.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == '__main__': main()
