"""Append frontend assets to the deployed image without a local Docker daemon.

Default to frontend-only changes. --include-backend permits pure source updates
only after the frozen requirements match. Runtime, dependency, resource or file
deletion changes require the normal full-image build.
"""
import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import io
import json
from pathlib import Path
import tarfile
import urllib.request
import uuid

import boto3

ROOT = Path(__file__).resolve().parents[1]


def digest(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def upload(ecr, repository, payload):
    identifier = ecr.initiate_layer_upload(repositoryName=repository)['uploadId']
    ecr.upload_layer_part(repositoryName=repository, uploadId=identifier,
        partFirstByte=0, partLastByte=len(payload)-1, layerPartBlob=payload)
    checksum = digest(payload)
    ecr.complete_layer_upload(repositoryName=repository, uploadId=identifier, layerDigests=[checksum])
    return checksum


def verify_runtime_requirements(ecr, repository, manifest):
    """Read the small requirements COPY layer, without extracting files."""
    wanted = {'app/requirements.txt', 'app/requirements-cloud.txt'}
    found = {}
    for layer in reversed(manifest['layers']):
        if layer['size'] > 1_000_000:
            continue
        url = ecr.get_download_url_for_layer(repositoryName=repository, layerDigest=layer['digest'])['downloadUrl']
        with urllib.request.urlopen(url, timeout=30) as response:
            data = response.read(1_000_001)
        assert len(data) <= 1_000_000 and digest(data) == layer['digest'], 'Invalid base layer'
        with tarfile.open(fileobj=io.BytesIO(data), mode='r:*') as archive:
            for member in archive:
                name = member.name.removeprefix('./').lstrip('/')
                if name in wanted and name not in found and member.isfile() and member.size <= 65536:
                    found[name] = archive.extractfile(member).read()
        if set(found) == wanted:
            break
    if set(found) != wanted or any(found[name] != (ROOT / name.removeprefix('app/')).read_bytes() for name in wanted):
        raise RuntimeError('Cannot prove unchanged runtime requirements; use a full image build')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', default='default')
    parser.add_argument('--include-backend', action='store_true', help='Include pure Python/code changes, requiring unchanged dependencies')
    parser.add_argument('--output', type=Path, required=True, help='Write non-secret image evidence outside the source tree')
    args = parser.parse_args()
    deployment = json.loads((ROOT / 'infra/.deployment.json').read_text())
    session = boto3.Session(profile_name=args.profile, region_name=deployment['region'])
    assert session.client('sts').get_caller_identity()['Account'] == deployment['account'], 'Unexpected AWS account'
    ecr = session.client('ecr')
    repository_uri = deployment['resources']['ImageRepository']
    repository = repository_uri.split('/', 1)[1]
    base = deployment['image']
    assert base.startswith(repository_uri + ':') or base.startswith(repository_uri + '@sha256:')
    image_id = {'imageDigest': base.split('@', 1)[1]} if '@' in base else {'imageTag': base.rsplit(':', 1)[1]}
    result = ecr.batch_get_image(repositoryName=repository, imageIds=[image_id])
    if not result.get('images'):
        raise RuntimeError('The deployed base image could not be retrieved')
    manifest = json.loads(result['images'][0]['imageManifest'])
    config_url = ecr.get_download_url_for_layer(repositoryName=repository, layerDigest=manifest['config']['digest'])['downloadUrl']
    with urllib.request.urlopen(config_url, timeout=30) as response:
        config_bytes = response.read(1_000_001)
    assert len(config_bytes) <= 1_000_000 and digest(config_bytes) == manifest['config']['digest'], 'Invalid base config'
    config = json.loads(config_bytes)
    assert config['architecture'] == 'arm64' and config['os'] == 'linux'
    if args.include_backend:
        verify_runtime_requirements(ecr, repository, manifest)
    files = {}
    layer = io.BytesIO()
    with tarfile.open(fileobj=layer, mode='w') as archive:
        paths = list((ROOT / 'frontend').rglob('*'))
        if args.include_backend:
            paths.extend((ROOT / 'backend').rglob('*'))
            paths.extend(ROOT / 'workers/fargate' / name for name in ['package.json', 'package-lock.json'])
        for path in sorted(paths):
            runtime_manifest = path.parent == ROOT / 'workers/fargate' and path.name in {'package.json', 'package-lock.json'}
            if not path.is_file() or path.is_symlink() or not runtime_manifest and path.suffix not in {'.html', '.css', '.js', '.py', '.cjs'}:
                continue
            content = path.read_bytes()
            name = path.relative_to(ROOT).as_posix()
            if runtime_manifest:
                name = 'backend/test_harness/runtime/' + path.name
            files[name] = digest(content)
            entry = tarfile.TarInfo('app/' + name)
            entry.size, entry.mode, entry.mtime = len(content), 0o644, 0
            archive.addfile(entry, io.BytesIO(content))
    assert files and layer.tell() < 25_000_000, 'Unexpected frontend layer size'
    raw_layer = layer.getvalue()
    compressed = gzip.compress(raw_layer, mtime=0)
    layer_digest = upload(ecr, repository, compressed)
    config['rootfs']['diff_ids'].append(digest(raw_layer))
    now = datetime.now(timezone.utc).isoformat()
    config['created'] = now
    config.setdefault('history', []).append({'created': now, 'created_by': 'X-Ray application source update' if args.include_backend else 'X-Ray frontend-only workspace update'})
    new_config = json.dumps(config, separators=(',', ':')).encode()
    config_digest = upload(ecr, repository, new_config)
    manifest['config'].update(digest=config_digest, size=len(new_config))
    media = 'application/vnd.oci.image.layer.v1.tar+gzip' if manifest.get('mediaType', '').startswith('application/vnd.oci.') else 'application/vnd.docker.image.rootfs.diff.tar.gzip'
    manifest['layers'].append({'mediaType': media, 'digest': layer_digest, 'size': len(compressed)})
    tag = ('source-' if args.include_backend else 'ui-workspace-') + uuid.uuid4().hex[:12]
    created = ecr.put_image(repositoryName=repository, imageTag=tag,
        imageManifest=json.dumps(manifest, separators=(',', ':')), imageManifestMediaType=manifest['mediaType'])
    output = {'image': repository_uri + ':' + tag, 'base': base,
        'digest': created['image']['imageId']['imageDigest'], 'frontend_files': files,
        'runtime_preserved': True}
    output['backend_code_included'] = args.include_backend
    args.output.write_text(json.dumps(output, indent=2))
    print('Frontend image ready:', output['image'], flush=True)


if __name__ == '__main__':
    main()
