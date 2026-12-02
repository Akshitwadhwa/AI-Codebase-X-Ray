"""Configure this Mac privately. Team/model credentials are never printed."""
import argparse
import json
import os
from pathlib import Path
from urllib.parse import urlparse

import boto3

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--profile', default='default')
parser.add_argument('--data-dir', type=Path, default=Path.home() / 'Library/Application Support/AI Codebase X-Ray')
args = parser.parse_args()
manifest = json.loads((ROOT / 'infra/.deployment.json').read_text())
endpoint = manifest['service']['activeConfigurations'][0]['ingressPaths'][0]['endpoint']
parsed = urlparse(endpoint)
if parsed.scheme != 'https' or not parsed.hostname or parsed.path not in {'', '/'}:
    raise ValueError('Expected an HTTPS backend origin')
session = boto3.Session(profile_name=args.profile, region_name=manifest['region'])
values = json.loads(session.client('secretsmanager').get_secret_value(SecretId=manifest['resources']['SecretArn'])['SecretString'])
args.data_dir.mkdir(parents=True, exist_ok=True)
config = args.data_dir / 'desktop-config.json'
temporary = config.with_suffix('.tmp')
descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
os.fchmod(descriptor, 0o600)
with os.fdopen(descriptor, 'w') as stream:
    json.dump({'mode': 'remote', 'backendUrl': endpoint.rstrip('/'), 'accessKey': values['XRAY_TEAM_KEY']}, stream, indent=2)
temporary.replace(config)
print('Cloud connection saved privately to', config)
print('Use desktop version 0.8.0 or later. Quit and reopen the app to apply.')
