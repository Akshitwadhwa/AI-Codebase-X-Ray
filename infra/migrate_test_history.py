"""Index existing test-run pointers by repository without changing reports."""
import argparse
import json
from pathlib import Path

import boto3
from boto3.dynamodb.conditions import Key


def pages(table, **query):
    while True:
        response = table.query(**query)
        yield from response.get('Items', [])
        if not response.get('LastEvaluatedKey'):
            break
        query['ExclusiveStartKey'] = response['LastEvaluatedKey']


def migrate(store, apply=False):
    from backend.cloud_tests import CloudTestJobs
    jobs = CloudTestJobs(store)
    count = 0
    for analysis in pages(store.db, IndexName='recent', KeyConditionExpression=Key('gsi1pk').eq('ANALYSES')):
        for job in pages(store.db, KeyConditionExpression=Key('pk').eq(f'TESTS#{analysis["analysis_id"]}'), ConsistentRead=True):
            if job.get('repository', '').lower() != analysis['repository'].lower():
                raise ValueError('Test history repository does not match its saved analysis')
            if apply:
                jobs.index_history(job)
            count += 1
    return count


if __name__ == '__main__':
    import sys
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from backend.cloud import CloudStore
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', default='default')
    parser.add_argument('--apply', action='store_true', help='Write repository pointers; default is read-only')
    args = parser.parse_args()
    manifest = json.loads((root / 'infra/.deployment.json').read_text())
    session = boto3.Session(profile_name=args.profile, region_name=manifest['region'])
    assert session.client('sts').get_caller_identity()['Account'] == manifest['account'], 'Unexpected AWS account'
    resources = manifest['resources']
    store = CloudStore(root / 'data/analyses', bucket=resources['Bucket'], table=resources['Table'],
        s3=session.client('s3'), dynamodb=session.resource('dynamodb').Table(resources['Table']), sqs=session.client('sqs'))
    print(json.dumps({'runs_indexed' if args.apply else 'runs_found': migrate(store, apply=args.apply),
        'reports_modified': False}))
