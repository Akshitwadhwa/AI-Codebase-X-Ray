"""AWS persistence and queued analysis. Imported only when cloud mode is enabled."""
from datetime import datetime, timezone
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import uuid
import copy

from .activity import client_identifier
from .models import AnalysisIndexEntry, AnalysisResult, GraphDocument
from .store import NetworkXGraphStore


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def load_cloud_secrets():
    arn = os.getenv('XRAY_SECRET_ARN')
    if not arn:
        return
    import boto3
    values = json.loads(boto3.client('secretsmanager').get_secret_value(SecretId=arn)['SecretString'])
    allowed = {'OPENAI_API_KEY', 'OPENAI_MODEL', 'ANTHROPIC_API_KEY', 'ANTHROPIC_MODEL',
               'GEMINI_API_KEY', 'GEMINI_MODEL', 'XAI_API_KEY', 'XAI_MODEL', 'GITHUB_TOKEN', 'XRAY_TEAM_KEY',
               'XRAY_EMBEDDING_PROVIDER', 'XRAY_EMBEDDING_MODEL', 'XRAY_EMBEDDING_DIMENSIONS',
               'XRAY_RETRIEVAL_STRATEGY', 'XRAY_RETRIEVAL_MIN_SCORE'}
    for key, value in values.items():
        if key in allowed and isinstance(value, str):
            os.environ[key] = value


class CloudStore(NetworkXGraphStore):
    def __init__(self, directory, bucket=None, table=None, s3=None, dynamodb=None, sqs=None, queue_url=None):
        import boto3
        from botocore.config import Config
        super().__init__(Path(directory))
        self.bucket = bucket or os.environ['XRAY_BUCKET']
        self.table = table or os.environ['XRAY_TABLE']
        self.s3 = s3 or boto3.client('s3', config=Config(signature_version='s3v4', s3={'addressing_style': 'virtual'}))
        self.db = dynamodb or boto3.resource('dynamodb').Table(self.table)
        self.sqs = sqs or boto3.client('sqs')
        self.queue_url = queue_url or os.getenv('XRAY_SCAN_QUEUE')
        self.workspace_id = None

    def for_workspace(self, workspace):
        if not re.fullmatch('[a-f0-9]{32}', workspace):
            raise ValueError('Invalid workspace ID')
        scoped = copy.copy(self)
        scoped.workspace_id = workspace
        return scoped

    def key(self, value):
        return f'WS#{self.workspace_id}#{value}' if self.workspace_id else value

    def object_key(self, value):
        return f'workspaces/{self.workspace_id}/{value}' if self.workspace_id else value

    def input_key(self, identifier):
        # Keep ephemeral inputs under the existing one-day lifecycle prefix.
        return f'test-inputs/{self.workspace_id}/{identifier}.tar' if self.workspace_id else f'test-inputs/{identifier}.tar'

    def _get_json(self, key):
        from botocore.exceptions import ClientError
        try:
            response = self.s3.get_object(Bucket=self.bucket, Key=self.object_key(key))
        except ClientError as exc:
            if exc.response['Error']['Code'] in {'NoSuchKey', '404'}:
                return None
            raise
        return json.loads(response['Body'].read())

    def _put_json(self, key, payload):
        self.s3.put_object(Bucket=self.bucket, Key=self.object_key(key), Body=json.dumps(payload).encode(),
                           ContentType='application/json', ServerSideEncryption='AES256')

    def _artifact_key(self, analysis_id, kind):
        if kind not in {'analysis', 'graph', 'knowledge'}:
            raise ValueError('Invalid artifact type')
        return f'analyses/{self.validate(analysis_id)}/{kind}.json'

    def get_artifact(self, analysis_id, kind):
        return self._get_json(self._artifact_key(analysis_id, kind))

    def put_artifact(self, analysis_id, kind, payload):
        self._put_json(self._artifact_key(analysis_id, kind), payload)

    def save_analysis(self, result):
        identifier = self.validate(result.analysis_id)
        self.put_artifact(identifier, 'analysis', result.model_dump())
        self.db.put_item(Item={'pk': self.key(f'ANALYSIS#{identifier}'), 'sk': 'META', 'analysis_id': identifier,
            'repository': result.repository, 'default_branch': result.default_branch,
            'primary_language': result.summary.primary_language or '', 'files': result.summary.files,
            'functions': result.summary.functions, 'created_at': timestamp(),
            'gsi1pk': self.key('ANALYSES'), 'gsi1sk': f'{timestamp()}#{identifier}'})
        self.load_analysis.cache_clear()

    @lru_cache(maxsize=8)
    def load_analysis(self, analysis_id):
        data = self.get_artifact(analysis_id, 'analysis')
        return AnalysisResult.model_validate(data) if data else None

    def save_graph(self, document):
        self.put_artifact(document.analysis_id, 'graph', document.model_dump())

    def load_graph(self, analysis_id):
        data = self.get_artifact(analysis_id, 'graph')
        if data:
            return GraphDocument.model_validate(data)
        result = self.load_analysis(analysis_id)
        if not result:
            return None
        from .graph import build_graph
        graph = build_graph(result)
        graph.analysis_id = analysis_id
        self.save_graph(graph)
        return graph

    def list_analyses(self, limit=20):
        from boto3.dynamodb.conditions import Key
        items = self.db.query(IndexName='recent', KeyConditionExpression=Key('gsi1pk').eq(self.key('ANALYSES')),
                              ScanIndexForward=False, Limit=limit).get('Items', [])
        return [AnalysisIndexEntry(**{key: item.get(key) for key in ['analysis_id', 'repository', 'default_branch', 'primary_language', 'files', 'functions']}) for item in items]

    def record(self, repository, client, kind, payload, analysis_id=None):
        client = self.workspace_id or client_identifier(client)
        identifier, at = uuid.uuid4().hex, timestamp()
        event = {'id': identifier, 'at': at, 'repository': repository, 'client': client_identifier(client),
                 'kind': kind, 'analysis_id': analysis_id, 'payload': payload}
        key = f'activity/{identifier}.json'
        self._put_json(key, event)
        self.db.put_item(Item={'pk': self.key(f'HISTORY#{client_identifier(client)}#{repository.lower()}'),
                              'sk': f'{at}#{identifier}', 'artifact': key})
        return event

    def history(self, repository, client, limit=30):
        client = self.workspace_id or client_identifier(client)
        from boto3.dynamodb.conditions import Key
        items = self.db.query(KeyConditionExpression=Key('pk').eq(self.key(f'HISTORY#{client_identifier(client)}#{repository.lower()}')),
                              ScanIndexForward=False, Limit=limit).get('Items', [])
        return [event for item in items if (event := self._get_json(item['artifact']))]

    def enqueue_scan(self, repository_url, client):
        identifier = uuid.uuid4().hex
        job = {'id': identifier, 'status': 'queued', 'repository_url': repository_url,
               'client': client_identifier(client), 'created_at': timestamp()}
        if self.workspace_id: job['workspace_id'] = self.workspace_id
        self.save_job(job)
        self.sqs.send_message(QueueUrl=self.queue_url, MessageBody=json.dumps({'id': identifier, 'workspace_id': self.workspace_id}))
        return job

    def save_job(self, job):
        self.db.put_item(Item={'pk': self.key(f'SCAN#{job["id"]}'), 'sk': 'META', 'job': job})

    def get_job(self, identifier):
        if not re.fullmatch('[a-f0-9]{32}', identifier):
            raise ValueError('Invalid scan job ID')
        return self.db.get_item(Key={'pk': self.key(f'SCAN#{identifier}'), 'sk': 'META'}, ConsistentRead=True).get('Item', {}).get('job')
