"""Launch a task without a task IAM role; exchange only run-scoped S3 capabilities."""
import json
import os
from pathlib import Path
import tarfile
import tempfile
import time

from ..github import RepositoryError
from .sandbox import parse_junit


class FargateExecutor:
    def __init__(self, store, ecs=None, cluster=None, task=None, subnet=None, security_group=None):
        import boto3
        self.store = store
        self.ecs = ecs or boto3.client('ecs')
        self.cluster = cluster or os.environ['XRAY_CLUSTER']
        self.task = task or os.environ['XRAY_TEST_TASK']
        self.subnet = subnet or os.environ['XRAY_TEST_SUBNET']
        self.security_group = security_group or os.environ['XRAY_TEST_SG']

    def stage(self, source, identifier):
        key = self.store.input_key(identifier)
        with tempfile.TemporaryFile() as stream:
            with tarfile.open(fileobj=stream, mode='w') as archive:
                for path in sorted(Path(source).rglob('*')):
                    if path.is_file():
                        archive.add(path, arcname=path.relative_to(source).as_posix(), recursive=False)
            stream.seek(0)
            self.store.s3.put_object(Bucket=self.store.bucket, Key=key, Body=stream,
                                     ContentType='application/x-tar', ServerSideEncryption='AES256')
        return key

    def collect(self, identifier):
        from botocore.exceptions import ClientError
        try:
            response = self.store.s3.get_object(Bucket=self.store.bucket, Key=self.store.object_key(f'test-runs/{identifier}/execution.json'))
        except ClientError as exc:
            if exc.response['Error']['Code'] in {'NoSuchKey', '404'}:
                return None
            raise
        if response['ContentLength'] > 2_200_000:
            raise RepositoryError('AWS worker report exceeds its size limit')
        result = json.loads(response['Body'].read(2_200_001))
        if result.get('status') not in {'completed', 'failed', 'no_tests', 'timed_out', 'cancelled'}:
            raise RepositoryError('Invalid AWS worker status')
        result['cases'] = parse_junit(result.pop('junit_xml', '').encode()) if result.get('junit_xml') else []
        for report in result.pop('junit_reports', []):
            if report.get('runtime') not in {'python', 'javascript'}:
                raise RepositoryError('Unknown runtime in test report')
            result['cases'].extend({**case, 'runtime': report['runtime']} for case in parse_junit(report['xml'].encode()))
            if '\x1b[' in report['xml']:
                result['report_warning'] = 'Terminal formatting removed from XML diagnostics; test cases, assertions and failures are preserved.'
        result['logs'] = str(result.get('logs', ''))[-30000:]
        if result['status'] == 'completed' and not result['cases']:
            result.update(status='failed', report_warning='Worker returned no test-case evidence despite exit code zero')
        return result

    def run(self, job, save, cancelled, timeout=120, deadline_seconds=600):
        timeout = max(1, min(int(timeout), 120))
        identifier = job['id']
        if not job.get('task_arn'):
            urls = {'XRAY_INPUT_URL': self.store.s3.generate_presigned_url('get_object',
                        Params={'Bucket': self.store.bucket, 'Key': self.store.input_key(identifier)}, ExpiresIn=900),
                    'XRAY_RESULT_URL': self.store.s3.generate_presigned_url('put_object',
                        Params={'Bucket': self.store.bucket, 'Key': self.store.object_key(f'test-runs/{identifier}/execution.json'),
                                'ContentType': 'application/json'}, ExpiresIn=900),
                    'XRAY_RUN_ID': identifier, 'XRAY_TEST_TIMEOUT': str(timeout)}
            result = self.ecs.run_task(cluster=self.cluster, taskDefinition=self.task, launchType='FARGATE',
                platformVersion='1.4.0', count=1, clientToken=identifier, startedBy=f'xray-{identifier}',
                networkConfiguration={'awsvpcConfiguration': {'subnets': [self.subnet],
                    'securityGroups': [self.security_group], 'assignPublicIp': 'DISABLED'}},
                overrides={'containerOverrides': [{'name': 'python-tests',
                    'environment': [{'name': k, 'value': v} for k, v in urls.items()]}]})
            if result.get('failures') or not result.get('tasks'):
                raise RepositoryError('AWS could not start the test task; inspect ECS capacity and task events')
            job['task_arn'] = result['tasks'][0]['taskArn']
            job['task_definition'] = self.task
            save('starting')
        deadline = time.monotonic() + deadline_seconds
        stopped = False
        try:
            while True:
                if cancelled():
                    return {'status': 'cancelled', 'cases': [], 'logs': '', 'task_arn': job['task_arn']}
                task = self.ecs.describe_tasks(cluster=self.cluster, tasks=[job['task_arn']])['tasks'][0]
                if task['lastStatus'] == 'RUNNING' and job['status'] != 'testing':
                    save('testing')
                if task['lastStatus'] == 'STOPPED':
                    stopped = True
                    execution = self.collect(identifier)
                    if execution is None:
                        execution = {'status': 'failed', 'cases': [], 'logs': '',
                                     'error': str(task.get('stoppedReason', 'Worker stopped without a report'))[:1000]}
                    execution.update(task_arn=job['task_arn'], image_id=next((c.get('imageDigest') for c in task['containers'] if c['name'] == 'python-tests'), None))
                    return execution
                if time.monotonic() > deadline:
                    return {'status': 'timed_out', 'cases': [], 'logs': '', 'task_arn': job['task_arn'],
                            'error': 'AWS task exceeded its startup/execution deadline'}
                time.sleep(5)
        finally:
            if not stopped:
                self.ecs.stop_task(cluster=self.cluster, task=job['task_arn'], reason='X-Ray test run ended or was cancelled')
