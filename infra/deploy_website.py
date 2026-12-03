"""Publish the public installer website to AWS Amplify without user login."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time

import boto3
from concurrent.futures import ThreadPoolExecutor
import urllib.request
import urllib.error

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_FILES = {'index.html': 'text/html; charset=utf-8', 'styles.css': 'text/css; charset=utf-8',
    'app.js': 'text/javascript; charset=utf-8', 'icon.svg': 'image/svg+xml', 'downloads.json': 'application/json'}


def sha256(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def release_asset(repository, tag, platform):
    release = json.loads(subprocess.check_output(['gh', 'api', f'repos/{repository}/releases/tags/{tag}']))
    if release['draft']:
        raise ValueError('Use published releases only')
    pattern = r'arm64\.dmg$' if platform == 'mac' else r'x64.*\.exe$'
    matches = [asset for asset in release['assets'] if re.search(pattern, asset['name'], re.I)]
    if len(matches) != 1:
        raise ValueError(f'Expected one {platform} installer in {tag}')
    asset = matches[0]
    if not re.fullmatch(r'[A-Za-z0-9._-]+', asset['name']) or not re.fullmatch(r'sha256:[a-f0-9]{64}', asset.get('digest') or ''):
        raise ValueError('Installer needs a safe filename and published SHA-256 digest')
    candidates = [ROOT / 'desktop/release' / asset['name'], ROOT / 'desktop/release/portal-assets' / asset['name']]
    path = next((p for p in candidates if p.is_file() and p.stat().st_size == asset['size'] and sha256(p) == asset['digest'][7:]), None)
    if path is None:
        cache = ROOT / 'desktop/release/portal-assets'
        cache.mkdir(parents=True, exist_ok=True)
        path = cache / asset['name']
        if path.exists():
            raise ValueError('Cached installer differs from its published digest; inspect it before replacing')
        subprocess.run(['gh', 'release', 'download', tag, '--repo', repository, '--pattern', asset['name'], '--dir', str(cache)], check=True)
    if path.stat().st_size != asset['size'] or sha256(path) != asset['digest'][7:]:
        raise ValueError('Installer did not match its published size and SHA-256')
    return path, {'version': tag, 'filename': asset['name'], 'size': asset['size'], 'sha256': asset['digest'][7:],
        'path': f'/downloads/{tag}/{asset["name"]}', 'source': asset['browser_download_url']}


HEADERS = {"customHeaders": [
    {"pattern": "**/*", "headers": [
        {"key": "X-Content-Type-Options", "value": "nosniff"},
        {"key": "X-Frame-Options", "value": "DENY"},
        {"key": "Referrer-Policy", "value": "strict-origin-when-cross-origin"},
        {"key": "Content-Security-Policy", "value": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"}
    ]},
    {"pattern": "downloads/**", "headers": [
        {"key": "Content-Disposition", "value": "attachment"},
        {"key": "Cache-Control", "value": "public,max-age=31536000,immutable"}
    ]}
]}


def upload_file(name, path, url):
    # Keep signed upload URLs in memory; never write them to logs or manifests.
    with path.open('rb') as source:
        request = urllib.request.Request(url, data=source, method='PUT', headers={
            'Content-Length': str(path.stat().st_size), 'Content-Type': PUBLIC_FILES.get(name, 'application/octet-stream')})
        try:
            with urllib.request.urlopen(request, timeout=240) as response:
                if response.status not in {200, 201, 204}:
                    raise RuntimeError('Unexpected upload status')
        except urllib.error.HTTPError as error:
            raise RuntimeError(f'Upload failed for {name}, HTTP {error.code}') from None
        except (urllib.error.URLError, TimeoutError):
            raise RuntimeError(f'Upload connection failed for {name}') from None
    print('Uploaded public asset:', name, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', default='default')
    parser.add_argument('--region', default='ap-south-1')
    parser.add_argument('--mac-tag', default='v0.9.0')
    parser.add_argument('--windows-tag', default='v0.9.0')
    parser.add_argument('--resume', action='store_true', help='Observe the last started deployment without re-uploading')
    args = parser.parse_args()
    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    account = session.client('sts').get_caller_identity()['Account']
    client = session.client('amplify')
    state_path = ROOT / 'infra/.website-deployment.json'
    previous = json.loads(state_path.read_text()) if state_path.exists() else None
    if previous and previous['region'] != args.region:
        raise ValueError('Use the website region recorded in the deployment manifest')
    if previous:
        if previous.get('account', account) != account:
            raise ValueError('Unexpected AWS account')
        app = client.get_app(appId=previous['app_id'])['app']
    else:
        existing = [a for page in client.get_paginator('list_apps').paginate() for a in page['apps'] if a['name'] == 'AI-Codebase-X-Ray-Downloads']
        if len(existing) > 1:
            raise ValueError('Multiple matching Amplify apps; choose the existing deployment before continuing')
        app = existing[0] if existing else client.create_app(name='AI-Codebase-X-Ray-Downloads',
            description='Public installer website, no login; separate from repository analysis',
            platform='WEB', enableBasicAuth=False, enableBranchAutoBuild=False,
            tags={'Project': 'AI-Codebase-X-Ray'})['app']
    evidence = {**(previous or {}), 'provider': 'amplify', 'region': args.region, 'account': account,
        'app_id': app['appId'], 'branch': 'production', 'WebsiteUrl': 'https://production.' + app['defaultDomain']}
    state_path.write_text(json.dumps(evidence, indent=2))
    client.update_app(appId=app['appId'], enableBasicAuth=False, enableBranchAutoBuild=False, customHeaders=json.dumps(HEADERS))
    branches = client.list_branches(appId=app['appId'])['branches']
    if not any(b['branchName'] == 'production' for b in branches):
        client.create_branch(appId=app['appId'], branchName='production', stage='PRODUCTION', enableAutoBuild=False, enableBasicAuth=False)
    else:
        client.update_branch(appId=app['appId'], branchName='production', enableBasicAuth=False, enableAutoBuild=False)
    if args.resume:
        job_id = evidence['job_id']
    else:
        assets = {platform: release_asset('Akshitwadhwa/AI-Codebase-X-Ray', tag, platform)
            for platform, tag in [('mac', args.mac_tag), ('windows', args.windows_tag)]}
        manifest = {'platforms': {platform: data for platform, (_, data) in assets.items()}}
        for platform, data in manifest['platforms'].items():
            old = (previous or {}).get('installers', {}).get(platform)
            if old and old['path'] == data['path'] and old['sha256'] != data['sha256']:
                raise ValueError('Release bytes changed at an immutable URL; publish a new version')
        (ROOT / 'website/downloads.json').write_text(json.dumps(manifest, indent=2) + '\n')
        files = {name: ROOT / 'website' / name for name in PUBLIC_FILES}
        files.update({asset['path'].lstrip('/'): path for path, asset in assets.values()})
        file_map = {}
        for name, path in files.items():
            with path.open('rb') as source:
                file_map[name] = hashlib.file_digest(source, 'md5').hexdigest()
        deployment = client.create_deployment(appId=app['appId'], branchName='production', fileMap=file_map)
        job_id = deployment['jobId']
        evidence.update(job_id=job_id, installers=manifest['platforms'])
        state_path.write_text(json.dumps(evidence, indent=2))
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(upload_file, name, files[name], url) for name, url in deployment['fileUploadUrls'].items()]
            for future in futures:
                future.result()
        client.start_deployment(appId=app['appId'], branchName='production', jobId=job_id)
    for _ in range(180):
        job = client.get_job(appId=app['appId'], branchName='production', jobId=job_id)['job']
        status = job['summary']['status']
        print('Amplify deployment:', status, flush=True)
        evidence['status'] = status
        state_path.write_text(json.dumps(evidence, indent=2))
        if status == 'SUCCEED':
            print('Public AWS website:', evidence['WebsiteUrl'], flush=True)
            break
        if status in {'FAILED', 'CANCELLED'}:
            raise RuntimeError('Amplify deployment failed; inspect job details without printing signed log URLs')
        time.sleep(10)
    else:
        raise RuntimeError('Deployment still running. Resume with --resume instead of creating another app')


if __name__ == '__main__':
    main()
