"""Verify an ARM64 OCI artifact from the trusted worker workflow and publish to ECR.

The build receives no AWS credentials. This operator-side importer verifies every
content digest, platform and entrypoint, then uploads layers with the AWS profile.
"""
import argparse
import hashlib
import json
from pathlib import Path
import tarfile
import uuid

import boto3

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('artifact', type=Path)
    parser.add_argument('--profile', default='default')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    base = json.loads((ROOT / 'infra/.deployment.json').read_text())
    test = json.loads((ROOT / 'infra/.test-deployment.json').read_text())
    session = boto3.Session(profile_name=args.profile, region_name=base['region'])
    assert session.client('sts').get_caller_identity()['Account'] == base['account']
    ecr = session.client('ecr')
    repository = test['resources']['ImageRepository']
    repo_name = repository.split('/', 1)[1]
    with tarfile.open(args.artifact, 'r:*') as archive:
        def read(name, limit):
            member = archive.getmember(name)
            if not member.isfile() or member.size > limit:
                raise ValueError('Invalid or oversized OCI artifact member')
            return archive.extractfile(member).read()
        def blob(checksum, limit=250_000_000):
            kind, value = checksum.split(':', 1)
            assert kind == 'sha256' and len(value) == 64
            payload = read('blobs/sha256/' + value, limit)
            assert hashlib.sha256(payload).hexdigest() == value, 'Artifact digest mismatch'
            return payload
        index = json.loads(read('index.json', 65536))
        assert len(index['manifests']) == 1, 'Expected a single trusted ARM64 build without attestations'
        manifest_bytes = blob(index['manifests'][0]['digest'], 1_000_000)
        manifest = json.loads(manifest_bytes)
        config = json.loads(blob(manifest['config']['digest'], 1_000_000))
        assert config['architecture'] == 'arm64' and config['os'] == 'linux'
        assert config['config']['Entrypoint'] == ['python', '-I', '/opt/xray/runner.py']
        for entry in [*manifest['layers'], manifest['config']]:
            checksum = entry['digest']
            payload = blob(checksum)
            available = ecr.batch_check_layer_availability(repositoryName=repo_name,
                layerDigests=[checksum]).get('layers', [])
            if available and available[0].get('layerAvailability') == 'AVAILABLE':
                continue
            upload = ecr.initiate_layer_upload(repositoryName=repo_name)['uploadId']
            for start in range(0, len(payload), 10_485_760):
                part = payload[start:start + 10_485_760]
                ecr.upload_layer_part(repositoryName=repo_name, uploadId=upload,
                    partFirstByte=start, partLastByte=start + len(part) - 1, layerPartBlob=part)
            ecr.complete_layer_upload(repositoryName=repo_name, uploadId=upload, layerDigests=[checksum])
            print('Published verified blob:', checksum, len(payload), flush=True)
    tag = 'react-ts-' + uuid.uuid4().hex[:12]
    result = ecr.put_image(repositoryName=repo_name, imageTag=tag,
        imageManifest=manifest_bytes.decode(), imageManifestMediaType=manifest['mediaType'])
    evidence = {'image': repository + '@' + result['image']['imageId']['imageDigest'],
                'tag': tag, 'architecture': 'arm64', 'artifact_sha256': hashlib.sha256(args.artifact.read_bytes()).hexdigest()}
    args.output.write_text(json.dumps(evidence, indent=2))
    print(json.dumps(evidence), flush=True)


if __name__ == '__main__':
    main()
