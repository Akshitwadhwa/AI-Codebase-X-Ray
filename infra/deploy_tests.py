"""Provision private test infrastructure, then deploy prepared trusted images."""
import argparse
import base64
import json
from pathlib import Path
import subprocess
import sys
import uuid

import boto3
from botocore.exceptions import ClientError
from deploy import docker_environment, outputs, wait
from test_stack import template

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile', default='default')
    parser.add_argument('--region', default='ap-south-1')
    parser.add_argument('--stack', default='codebase-xray-tests')
    parser.add_argument('--bootstrap-only', action='store_true')
    parser.add_argument('--skip-app', action='store_true', help='Validate actual Fargate execution before enabling the application')
    parser.add_argument('--controller-image', help='Use an application source image already published to this stack ECR')
    parser.add_argument('--test-image', help='Use a complete prepared worker image pinned by sha256 digest')
    args = parser.parse_args()
    if bool(args.controller_image) != bool(args.test_image):
        parser.error('Provide both --controller-image and --test-image')
    s = boto3.Session(profile_name=args.profile, region_name=args.region)
    cf = s.client('cloudformation')
    foundation, base = outputs(cf, 'codebase-xray-cloud')
    original = {p['ParameterKey']: p['ParameterValue'] for p in foundation['Parameters']}
    prefix = s.client('ec2').describe_prefix_lists(Filters=[{'Name': 'prefix-list-name',
        'Values': [f'com.amazonaws.{args.region}.s3']}])['PrefixLists'][0]['PrefixListId']
    values = {'ArtifactBucket': base['Bucket'], 'TableName': base['Table'],
        'TableArn': s.client('dynamodb').describe_table(TableName=base['Table'])['Table']['TableArn'],
        'ClusterArn': base['ClusterArn'], 'ApiRoleName': base['AppRoleArn'].split('/')[-1], 'GenerationSecretArn': base['SecretArn'],
        'ControllerVpc': original['VpcId'], 'ControllerSubnets': original['SubnetIds'], 'S3PrefixList': prefix}
    body = json.dumps(template())
    cf.validate_template(TemplateBody=body)
    try:
        description, _ = outputs(cf, args.stack)
    except ClientError as exc:
        if 'does not exist' not in str(exc):
            raise
        cf.create_stack(StackName=args.stack, TemplateBody=body, Capabilities=['CAPABILITY_IAM'],
            Parameters=[{'ParameterKey': k, 'ParameterValue': v} for k, v in values.items()])
    else:
        # Preserve deployed images while reconciling networking/IAM changes.
        for item in description['Parameters']:
            if item['ParameterKey'] in {'ControllerImage', 'TestImage'}:
                values[item['ParameterKey']] = item['ParameterValue']
        try:
            cf.update_stack(StackName=args.stack, TemplateBody=body, Capabilities=['CAPABILITY_IAM'],
                Parameters=[{'ParameterKey': k, 'ParameterValue': v} for k, v in values.items()])
        except ClientError as exc:
            if 'No updates are to be performed' not in str(exc):
                raise
    found = wait(cf, args.stack)
    if args.bootstrap_only:
        print('Private test network ready. Build the two images before deploying tests.', flush=True)
        return
    if args.controller_image:
        controller = args.controller_image
        if not controller.startswith(base['ImageRepository'] + ':') and not controller.startswith(base['ImageRepository'] + '@sha256:'):
            raise ValueError('Use a controller image from the application ECR repository')
        import re
        if not re.fullmatch(re.escape(found['ImageRepository']) + r'@sha256:[a-f0-9]{64}', args.test_image):
            raise ValueError('Use an immutable worker digest from the test ECR repository')
        worker = args.test_image
    else:
        registry = base['ImageRepository'].split('/')[0]
        suffix = uuid.uuid4().hex[:12]
        controller = base['ImageRepository'] + ':tests-' + suffix
        worker = found['ImageRepository'] + ':python-' + suffix
        with docker_environment(s, registry) as environment:
            for local, remote in [('xray-cloud:staging', controller), ('xray-fargate-tests:staging', worker)]:
                subprocess.run(['docker', 'tag', local, remote], env=environment, check=True)
                subprocess.run(['docker', 'push', remote], env=environment, check=True)
        # Pin task execution to image digests, not mutable references.
        name = found['ImageRepository'].split('/', 1)[1]
        digest = s.client('ecr').describe_images(repositoryName=name, imageIds=[{'imageTag': 'python-' + suffix}])['imageDetails'][0]['imageDigest']
        worker = found['ImageRepository'] + '@' + digest
    values.update(ControllerImage=controller, TestImage=worker)
    cf.update_stack(StackName=args.stack, TemplateBody=body, Capabilities=['CAPABILITY_IAM'],
        Parameters=[{'ParameterKey': k, 'ParameterValue': v} for k, v in values.items()])
    found = wait(cf, args.stack)
    (ROOT / 'infra/.test-deployment.json').write_text(json.dumps({'region': args.region, 'stack': args.stack,
        'controller_image': controller, 'test_image': values['TestImage'], 'resources': found}, indent=2))
    print('Test coordinator ready; updating the application API.', flush=True)
    if args.skip_app:
        print('Application update skipped. Validate the worker, then deploy the recorded controller image.', flush=True)
        return
    subprocess.run([sys.executable, str(ROOT / 'infra/deploy.py'), '--profile', args.profile,
                    '--region', args.region, '--image', controller, '--skip-endpoint-check'], check=True)


if __name__ == '__main__':
    main()
