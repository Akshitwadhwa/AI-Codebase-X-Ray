"""Administrator-only copy of legacy shared data into the owner's private workspace."""
import argparse
import json
import os
from pathlib import Path
import sys
import time

import boto3
from boto3.dynamodb.conditions import Key

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.cloud import CloudStore
from backend.cloud_tests import CloudTestJobs, ACTIVE
from backend.workspaces import WorkspaceService
from backend.models import AnalysisResult


def pages(table, **query):
    while True:
        response = table.query(**query)
        yield from response.get('Items', [])
        if not response.get('LastEvaluatedKey'): break
        query['ExclusiveStartKey'] = response['LastEvaluatedKey']


def private_write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(descriptor, 0o600)
    with os.fdopen(descriptor, 'w') as stream: json.dump(value, stream)


def migrate(source, workspace):
    target = source.for_workspace(workspace)
    jobs, target_jobs = CloudTestJobs(source), CloudTestJobs(target)
    count = {'analyses': 0, 'test_runs': 0, 'history_events': 0}
    for metadata in pages(source.db, IndexName='recent', KeyConditionExpression=Key('gsi1pk').eq('ANALYSES')):
        identifier = metadata['analysis_id']
        for kind in ['analysis', 'graph', 'knowledge']:
            payload = source.get_artifact(identifier, kind)
            if payload is not None: target.put_artifact(identifier, kind, payload)
        target.db.put_item(Item={**metadata, 'pk': target.key(metadata['pk']), 'gsi1pk': target.key('ANALYSES')})
        for row in pages(source.db, KeyConditionExpression=Key('pk').eq('TESTS#' + identifier), ConsistentRead=True):
            report = jobs.get(row['id'])
            if not report: raise RuntimeError('An original test report could not be loaded')
            if report['status'] in ACTIVE: raise RuntimeError('Wait for active legacy tests to finish before migration')
            target_jobs.save({**report, 'workspace_id': workspace})
            execution = source._get_json(f'test-runs/{row["id"]}/execution.json')
            if execution: target._put_json(f'test-runs/{row["id"]}/execution.json', execution)
            count['test_runs'] += 1
        count['analyses'] += 1
    # History metadata has no repository GSI. The administrator paginates it once.
    query = {'ProjectionExpression': 'pk, sk, artifact', 'FilterExpression': 'begins_with(pk,:prefix)',
        'ExpressionAttributeValues': {':prefix': 'HISTORY#'}}
    while True:
        page = source.db.scan(**query)
        for row in page.get('Items', []):
            event = source._get_json(row['artifact'])
            if event:
                target._put_json(row['artifact'], {**event, 'workspace_id': workspace})
                target.db.put_item(Item={'pk': target.key(f'HISTORY#{workspace}#{event["repository"].lower()}'),
                    'sk': row['sk'], 'artifact': row['artifact']})
                count['history_events'] += 1
        if not page.get('LastEvaluatedKey'): break
        query['ExclusiveStartKey'] = page['LastEvaluatedKey']
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=Path.home() / 'Library/Application Support/AI Codebase X-Ray')
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    manifest = json.loads((ROOT / 'infra/.deployment.json').read_text())
    session = boto3.Session(profile_name='default', region_name=manifest['region'])
    assert session.client('sts').get_caller_identity()['Account'] == manifest['account']
    r = manifest['resources']
    store = CloudStore(ROOT / 'data/analyses', bucket=r['Bucket'], table=r['Table'],
        s3=session.client('s3'), dynamodb=session.resource('dynamodb').Table(r['Table']), sqs=session.client('sqs'))
    if not args.apply:
        print('Legacy saved analyses:', sum(1 for _ in pages(store.db, IndexName='recent', KeyConditionExpression=Key('gsi1pk').eq('ANALYSES'))))
        return
    installation = (args.data_dir / 'client-id').read_text().strip()
    checkpoint = ROOT / 'infra/.workspace-migration.json'
    if not checkpoint.exists() and (args.data_dir / 'workspace-credentials.json').exists():
        raise RuntimeError('This installation already has private credentials. Do not replace its workspace; use an explicit administrator migration to the existing workspace.')
    if checkpoint.exists():
        credentials = json.loads(checkpoint.read_text())
        if credentials['installation_id'] != installation: raise RuntimeError('Migration belongs to another installation')
    else:
        credentials = WorkspaceService(store.db).create(installation)
        credentials['backendUrl'] = manifest['service']['activeConfigurations'][0]['ingressPaths'][0]['endpoint'].rstrip('/')
        private_write(checkpoint, credentials)
    counts = migrate(store, credentials['workspace_id'])
    private_write(args.data_dir / 'workspace-import.json', credentials)
    private_write(args.data_dir / 'desktop-config.json', {'mode': 'remote', 'backendUrl': credentials['backendUrl']})
    print(json.dumps({'copied': counts, 'originals_preserved': True, 'private_import_ready': True}))


if __name__ == '__main__': main()
