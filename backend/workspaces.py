"""Anonymous installation credentials. IDs locate records; secret tokens authorise them."""
from contextvars import ContextVar
import hashlib
import re
import secrets
import time
import uuid

from botocore.exceptions import ClientError
from fastapi import HTTPException

current_workspace = ContextVar('xray_workspace', default=None)
TOKEN = re.compile(r'xrw_([a-f0-9]{32})_[A-Za-z0-9_-]{43}')


class WorkspaceService:
    def __init__(self, table):
        self.table = table

    def consume(self, owner, action, limit, seconds):
        now = int(time.time())
        key = f'LIMIT#{owner}#{action}#{now // seconds}'
        try:
            self.table.update_item(Key={'pk': key, 'sk': 'META'},
                UpdateExpression='SET #n=if_not_exists(#n,:zero)+:one, expires=:expires',
                ConditionExpression='attribute_not_exists(#n) OR #n < :limit',
                ExpressionAttributeNames={'#n': 'count'}, ExpressionAttributeValues={
                    ':zero': 0, ':one': 1, ':limit': limit, ':expires': now + seconds * 2})
        except ClientError as error:
            if error.response['Error']['Code'] != 'ConditionalCheckFailedException':
                raise
            raise HTTPException(429, 'This demo usage limit has been reached. Try again later.', headers={'Retry-After': str(seconds)}) from None

    def create(self, installation_id):
        if not re.fullmatch('[a-f0-9]{32}', installation_id):
            raise ValueError('Invalid installation ID')
        workspace = uuid.uuid4().hex
        token = f'xrw_{workspace}_{secrets.token_urlsafe(32)}'
        self.table.put_item(Item={'pk': f'WORKSPACE#{workspace}', 'sk': 'META',
            'installation_id': installation_id, 'token_hash': hashlib.sha256(token.encode()).hexdigest(),
            'created_at': int(time.time()), 'active': True}, ConditionExpression='attribute_not_exists(pk)')
        return {'installation_id': installation_id, 'workspace_id': workspace, 'access_token': token}

    def authenticate(self, authorization):
        token = authorization[7:] if authorization.startswith('Bearer ') else ''
        match = TOKEN.fullmatch(token)
        if match:
            workspace = match[1]
            record = self.table.get_item(Key={'pk': f'WORKSPACE#{workspace}', 'sk': 'META'}, ConsistentRead=True).get('Item')
            if record and record.get('active') and secrets.compare_digest(record.get('token_hash', ''), hashlib.sha256(token.encode()).hexdigest()):
                return workspace
        raise HTTPException(401, 'Workspace access is unavailable. Reopen the updated desktop app to connect automatically.')
