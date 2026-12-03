"""Check the public portal and installers without visitor credentials."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import urllib.request

import boto3

ROOT = Path(__file__).resolve().parents[1]


def main():
    state = json.loads((ROOT / 'infra/.website-deployment.json').read_text())
    url = state['WebsiteUrl']
    client = boto3.Session(profile_name='default', region_name=state['region']).client('amplify')
    assert not client.get_app(appId=state['app_id'])['app'].get('enableBasicAuth', False)
    assert not client.get_branch(appId=state['app_id'], branchName=state['branch'])['branch'].get('enableBasicAuth', False)
    with urllib.request.urlopen(url, timeout=60) as response:
        html = response.read().decode()
        assert response.status == 200 and 'Clarity, before' in html
        assert response.headers.get('X-Content-Type-Options') == 'nosniff'
        assert response.headers.get('Content-Security-Policy')
    assert 'Sign in' not in html and 'data-login' not in html
    with urllib.request.urlopen(url + '/downloads.json', timeout=60) as response:
        manifest = json.load(response)
    assert manifest == json.loads((ROOT / 'website/downloads.json').read_text())
    for asset in manifest['platforms'].values():
        request = urllib.request.Request(url + asset['path'], headers={'Accept-Encoding': 'identity'})
        digest, size = hashlib.sha256(), 0
        with urllib.request.urlopen(request, timeout=180) as response:
            assert response.status == 200 and 'attachment' in response.headers.get('Content-Disposition', '')
            while chunk := response.read(1024 * 1024):
                digest.update(chunk)
                size += len(chunk)
        assert size == asset['size'] and digest.hexdigest() == asset['sha256']
        print('Public installer checksum verified:', asset['filename'], flush=True)

    def download_sample(asset):
        request = urllib.request.Request(url + asset['path'], headers={'Range': 'bytes=0-1023', 'Accept-Encoding': 'identity'})
        with urllib.request.urlopen(request, timeout=60) as response:
            body = response.read(1025)
            assert response.status == 206 and len(body) == 1024
            assert response.headers['Content-Range'] == f'bytes 0-1023/{asset["size"]}'
            return asset['filename'], hashlib.sha256(body).hexdigest()
    jobs = list(manifest['platforms'].values()) * 5
    with ThreadPoolExecutor(max_workers=10) as pool:
        samples = list(pool.map(download_sample, jobs))
    for name in {name for name, _ in samples}:
        assert len({digest for filename, digest in samples if filename == name}) == 1
    report = {'url': url, 'public_without_login': True, 'full_installer_checksums': True,
        'parallel_range_requests': len(samples), 'consistent_download_bytes': True,
        'scope': 'Ten simultaneous 1 KiB download requests; not a production load test or application data-isolation test.'}
    (ROOT / 'infra/.website-verification.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2), flush=True)


if __name__ == '__main__':
    main()
