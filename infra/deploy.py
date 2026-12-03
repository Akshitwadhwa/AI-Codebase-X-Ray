"""Deploy trusted analysis services. Never prints credentials or embeds them in images."""
import argparse
import base64
from contextlib import contextmanager
import os
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import time
import uuid
import urllib.request
import tempfile

import boto3
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def docker_environment(session, registry):
    """Use short-lived ECR auth without changing/prompting the Mac keychain."""
    token = session.client('ecr').get_authorization_token()['authorizationData'][0]['authorizationToken']
    host = os.getenv('DOCKER_HOST') or subprocess.check_output(
        ['docker', 'context', 'inspect', '--format', '{{.Endpoints.docker.Host}}'], text=True).strip()
    with tempfile.TemporaryDirectory(prefix='xray-ecr-auth-') as directory:
        path = Path(directory) / 'config.json'
        path.write_text(json.dumps({'auths': {registry: {'auth': token}}}))
        path.chmod(0o600)
        environment = os.environ.copy()
        environment.update(DOCKER_CONFIG=directory, DOCKER_HOST=host)
        yield environment


def outputs(cf, stack):
    description = cf.describe_stacks(StackName=stack)['Stacks'][0]
    return description, {entry['OutputKey']: entry['OutputValue'] for entry in description.get('Outputs', [])}


def wait(cf, stack):
    while True:
        description, found = outputs(cf, stack)
        state = description['StackStatus']
        print('Infrastructure:', state, flush=True)
        if state in {'CREATE_COMPLETE', 'UPDATE_COMPLETE'}:
            return found
        if 'FAILED' in state or 'ROLLBACK' in state:
            raise RuntimeError('Infrastructure failed. Inspect CloudFormation events; no resources are automatically deleted by this script.')
        time.sleep(15)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile', default='default')
    parser.add_argument('--region', default='ap-south-1')
    parser.add_argument('--stack', default='codebase-xray-cloud')
    parser.add_argument('--load-local-model-keys', action='store_true')
    parser.add_argument('--import-local', action='store_true')
    parser.add_argument('--reuse-image', action='store_true')
    parser.add_argument('--image', help='Use an already-pushed image in this stack ECR repository')
    parser.add_argument('--skip-endpoint-check', action='store_true', help='Wait for AWS deployment completion but verify HTTPS separately')
    args = parser.parse_args()
    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    cf = session.client('cloudformation')
    found = wait(cf, args.stack)
    account = session.client('sts').get_caller_identity()['Account']
    repository = found['ImageRepository']
    registry = repository.split('/')[0]
    if args.image:
        if not args.image.startswith(repository + ':') and not args.image.startswith(repository + '@sha256:'):
            raise ValueError('Use an image from this stack ECR repository')
        image = args.image
    elif args.reuse_image:
        description, _ = outputs(cf, args.stack)
        image = next(p['ParameterValue'] for p in description['Parameters'] if p['ParameterKey'] == 'WorkerImage')
        if not image:
            raise RuntimeError('There is no previous image to reuse')
    else:
        tag = 'cloud-' + uuid.uuid4().hex[:12]
        image = f'{repository}:{tag}'
        with docker_environment(session, registry) as environment:
            subprocess.run(['docker', 'tag', 'xray-cloud:staging', image], env=environment, check=True)
            subprocess.run(['docker', 'push', image], env=environment, check=True)
    print('Image pushed:', image, flush=True)
    secrets = session.client('secretsmanager')
    values = json.loads(secrets.get_secret_value(SecretId=found['SecretArn'])['SecretString'])
    desktop = Path.home() / 'Library/Application Support/AI Codebase X-Ray'
    if args.load_local_model_keys:
        allowed = {'OPENAI_API_KEY', 'OPENAI_MODEL', 'ANTHROPIC_API_KEY', 'ANTHROPIC_MODEL', 'GEMINI_API_KEY', 'GEMINI_MODEL', 'XAI_API_KEY', 'XAI_MODEL', 'GITHUB_TOKEN'}
        for path in (ROOT / '.env', desktop / 'backend.env'):
            if path.exists():
                for key, value in dotenv_values(path).items():
                    if key in allowed and value:
                        values[key] = value
        secrets.put_secret_value(SecretId=found['SecretArn'], SecretString=json.dumps(values))
        print('Server model configuration stored in Secrets Manager; secret values were not printed.', flush=True)
    description, _ = outputs(cf, args.stack)
    params = [{ 'ParameterKey': item['ParameterKey'], 'UsePreviousValue': True}
              for item in description['Parameters'] if item['ParameterKey'] != 'WorkerImage']
    params.append({'ParameterKey': 'WorkerImage', 'ParameterValue': image})
    try:
        cf.update_stack(StackName=args.stack, TemplateBody=(ROOT / 'infra/cloudformation.json').read_text(),
                        Parameters=params, Capabilities=['CAPABILITY_IAM'])
    except Exception as exc:
        if 'No updates are to be performed' not in str(exc):
            raise
    # Queue protocols may change with the API: finish the trusted worker rollout first.
    found = wait(cf, args.stack)
    ecs = session.client('ecs')
    environment = {'XRAY_CLOUD': '1', 'AWS_DEFAULT_REGION': args.region, 'XRAY_BUCKET': found['Bucket'],
        'XRAY_TABLE': found['Table'], 'XRAY_SCAN_QUEUE': found['Queue'], 'XRAY_SECRET_ARN': found['SecretArn']}
    from botocore.exceptions import ClientError
    try:
        _, testing = outputs(cf, 'codebase-xray-tests')
        if testing.get('TaskDefinition'):
            environment['XRAY_TEST_QUEUE'] = testing['TestQueue']
    except ClientError as exc:
        if 'does not exist' not in str(exc):
            raise
    configuration = dict(executionRoleArn=found['ExecutionRoleArn'],
        taskRoleArn=found['AppRoleArn'], healthCheckPath='/api/health', cpu='1024', memory='2048', cpuArchitecture='ARM64',
        scalingTarget={'minTaskCount': 1, 'maxTaskCount': 2, 'autoScalingMetric': 'AVERAGE_CPU', 'autoScalingTargetValue': 70},
        primaryContainer={'image': image, 'containerPort': 8001,
            'environment': [{'name': key, 'value': value} for key, value in environment.items()],
            'awsLogsConfiguration': {'logGroup': found['Logs'], 'logStreamPrefix': 'api'}})
    existing = ecs.describe_services(cluster=found['ClusterArn'], services=['codebase-xray-api'])['services']
    if existing and existing[0]['status'] != 'INACTIVE':
        service = ecs.update_express_gateway_service(serviceArn=existing[0]['serviceArn'], **configuration)['service']
    else:
        service = ecs.create_express_gateway_service(serviceName='codebase-xray-api', cluster=found['ClusterArn'],
            infrastructureRoleArn=found['InfrastructureRoleArn'], **configuration)['service']
    arn = service['serviceArn']
    manifest = {'account': account, 'region': args.region, 'stack': args.stack, 'service_arn': arn,
                'image': image, 'resources': found, 'created_at': datetime.now(timezone.utc).isoformat()}
    manifest_path = ROOT / 'infra/.deployment.json'
    manifest_path.write_text(json.dumps(manifest, indent=2))
    print('API service deployment started:', arn, flush=True)
    print('Monitoring provisioning. Deployment details are saved without credentials.', flush=True)
    for _ in range(100):
        detail = ecs.describe_express_gateway_service(serviceArn=arn)['service']
        status = detail['status']['statusCode']
        print('API:', status, flush=True)
        manifest['service'] = detail
        manifest_path.write_text(json.dumps(manifest, indent=2, default=str))
        target = next((config for config in detail.get('activeConfigurations', [])
                       if config['primaryContainer']['image'] == image), None)
        revisions = ecs.list_service_deployments(service=arn)['serviceDeployments']
        deployment = next((revision for revision in revisions
                           if target and revision['targetServiceRevisionArn'] == target['serviceRevisionArn']), None)
        if deployment and deployment['status'] not in {'PENDING', 'IN_PROGRESS', 'SUCCESSFUL'}:
            raise RuntimeError(f"API rollout did not succeed: {deployment['status']}; inspect ECS deployment events")
        if status == 'ACTIVE' and deployment and deployment['status'] == 'SUCCESSFUL' and not detail.get('currentDeployment'):
            if args.skip_endpoint_check:
                break
            endpoint = detail['activeConfigurations'][0]['ingressPaths'][0]['endpoint']
            try:
                with urllib.request.urlopen(endpoint + '/api/health', timeout=5) as response:
                    if json.load(response).get('status') == 'ok':
                        break
            except Exception:
                print('Waiting for endpoint DNS and HTTPS readiness.', flush=True)
        if 'FAIL' in status or 'ROLLBACK' in status or 'DELETED' in status:
            raise RuntimeError('API provisioning failed; inspect the ECS service events')
        time.sleep(15)
    else:
        raise RuntimeError('API is still provisioning; inspect infra/.deployment.json and ECS console')
    print('AWS deployment complete. Run infra/verify.py before using the app. Endpoint details are in infra/.deployment.json.', flush=True)
    wait(cf, args.stack)
    if args.import_local:
        import sys
        sys.path.insert(0, str(ROOT))
        from backend.cloud import CloudStore
        from backend.models import AnalysisResult, GraphDocument
        store = CloudStore(ROOT / 'data/analyses', bucket=found['Bucket'], table=found['Table'],
            s3=session.client('s3'), dynamodb=session.resource('dynamodb').Table(found['Table']),
            sqs=session.client('sqs'), queue_url=found['Queue'])
        count = 0
        for folder in (ROOT / 'data/analyses', desktop / 'analyses'):
            if not folder.exists():
                continue
            for path in folder.glob('*.json'):
                if len(path.stem) != 12:
                    continue
                result = AnalysisResult.model_validate_json(path.read_text())
                store.save_analysis(result)
                for kind in ('graph', 'knowledge'):
                    artifact = folder / f'{path.stem}.{kind}.json'
                    if artifact.exists():
                        store.put_artifact(result.analysis_id, kind, json.loads(artifact.read_text()))
                count += 1
        print('Imported existing local scans:', count, flush=True)
if __name__ == '__main__':
    main()
