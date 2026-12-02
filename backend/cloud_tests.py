"""Durable cloud test queue. Repository code never runs in this process."""
import json
import os
import re
import time
import uuid

from .cloud import timestamp
from .github import RepositoryError
from .services.test_jobs import JobBusy

ACTIVE = {'queued', 'cloning', 'discovering', 'generating', 'starting', 'testing'}


class CloudTestJobs:
    def __init__(self, store, queue_url=None):
        self.store = store
        self.queue_url = queue_url or os.getenv('XRAY_TEST_QUEUE')

    def status(self):
        return {'mode': 'cloud', 'available': bool(self.queue_url), 'message':
                'AWS generates missing Python/JavaScript unit tests and runs them in a restricted Fargate task.' if self.queue_url
                else 'AWS test execution is not configured yet.',
                'automatic_generation': True, 'runtimes': ['python', 'javascript']}

    @staticmethod
    def validate(identifier):
        if not re.fullmatch('[a-f0-9]{32}', identifier):
            raise RepositoryError('Invalid test-run ID')
        return identifier

    def metadata(self, identifier):
        return self.store.db.get_item(Key={'pk': f'TEST#{self.validate(identifier)}', 'sk': 'META'},
                                      ConsistentRead=True).get('Item')

    def get(self, identifier):
        meta = self.metadata(identifier)
        return self.store._get_json(meta['artifact']) if meta else None

    def save(self, job):
        identifier = self.validate(job['id'])
        key = f'test-runs/{identifier}/report.json'
        self.store._put_json(key, job)
        # Do not overwrite a cancellation flag written concurrently by the API.
        self.store.db.update_item(Key={'pk': f'TEST#{identifier}', 'sk': 'META'},
            UpdateExpression='SET artifact=:a, #s=:s, updated_at=:u',
            ExpressionAttributeNames={'#s': 'status'},
            ExpressionAttributeValues={':a': key, ':s': job['status'], ':u': timestamp()})
        self.store.db.put_item(Item={'pk': f'TESTS#{job["analysis_id"]}', 'sk': f'{job["created_at"]}#{identifier}',
            **{k: job.get(k) or '' for k in ('id', 'analysis_id', 'repository', 'status', 'created_at', 'commit_sha')}})

    def list(self, analysis_id):
        from boto3.dynamodb.conditions import Key
        self.store.validate(analysis_id)
        items = self.store.db.query(KeyConditionExpression=Key('pk').eq(f'TESTS#{analysis_id}'),
                                   ScanIndexForward=False, Limit=20, ConsistentRead=True).get('Items', [])
        return [{k: item.get(k) for k in ('id', 'analysis_id', 'repository', 'status', 'created_at', 'commit_sha')} for item in items]

    def start(self, analysis):
        if not self.queue_url:
            raise RepositoryError('AWS test execution is not configured yet')
        from botocore.exceptions import ClientError
        identifier = uuid.uuid4().hex
        try:
            self.store.db.put_item(Item={'pk': 'TESTSLOT', 'sk': 'GLOBAL', 'owner': identifier, 'expires': int(time.time()) + 900},
                ConditionExpression='attribute_not_exists(pk) OR expires < :now', ExpressionAttributeValues={':now': int(time.time())})
        except ClientError as exc:
            if exc.response['Error']['Code'] == 'ConditionalCheckFailedException':
                raise JobBusy('An AWS test run is already active. Wait for it or cancel it before starting another.') from exc
            raise
        job = {'id': identifier, 'analysis_id': analysis.analysis_id, 'repository': analysis.repository,
               'branch': analysis.default_branch, 'status': 'queued', 'created_at': timestamp(),
               'events': [], 'features': [], 'warnings': [], 'commit_sha': None, 'platform': 'aws-fargate'}
        try:
            self.save(job)
            self.store.sqs.send_message(QueueUrl=self.queue_url, MessageBody=json.dumps({'id': identifier}))
        except Exception:
            self.release(identifier)
            job.update(status='failed', error='Could not queue the AWS test run.', finished_at=timestamp())
            self.save(job)
            raise RepositoryError(job['error'])
        return job

    def cancelled(self, identifier):
        return bool((self.metadata(identifier) or {}).get('cancel_requested'))

    def cancel(self, identifier):
        job = self.get(identifier)
        if not job:
            return None
        if job['status'] not in ACTIVE:
            return {'id': identifier, 'status': job['status']}
        self.store.db.update_item(Key={'pk': f'TEST#{identifier}', 'sk': 'META'},
            UpdateExpression='SET cancel_requested=:yes', ExpressionAttributeValues={':yes': True})
        return {'id': identifier, 'status': 'cancellation_requested'}

    def release(self, identifier):
        from botocore.exceptions import ClientError
        try:
            self.store.db.update_item(Key={'pk': 'TESTSLOT', 'sk': 'GLOBAL'},
                UpdateExpression='SET expires=:zero', ConditionExpression='#o=:owner',
                ExpressionAttributeNames={'#o': 'owner'}, ExpressionAttributeValues={':zero': 0, ':owner': identifier})
        except ClientError as exc:
            if exc.response['Error']['Code'] != 'ConditionalCheckFailedException':
                raise
