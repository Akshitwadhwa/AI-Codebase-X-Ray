"""CloudFormation for a private test network and a credential-free task per run."""
def ref(name):
    return {'Ref': name}


def get(name, attribute):
    return {'Fn::GetAtt': [name, attribute]}


def sub(value):
    return {'Fn::Sub': value}


def template():
    resources = {}
    def resource(name, kind, properties):
        resources[name] = {'Type': 'AWS::' + kind, 'Properties': properties}
    resource('Vpc', 'EC2::VPC', {'CidrBlock': '10.87.0.0/16', 'EnableDnsSupport': True, 'EnableDnsHostnames': True})
    resource('Subnet', 'EC2::Subnet', {'VpcId': ref('Vpc'), 'CidrBlock': '10.87.1.0/24',
        'AvailabilityZone': {'Fn::Select': [0, {'Fn::GetAZs': ''}]}, 'MapPublicIpOnLaunch': False})
    resource('Routes', 'EC2::RouteTable', {'VpcId': ref('Vpc')})
    resource('RouteAssociation', 'EC2::SubnetRouteTableAssociation', {'SubnetId': ref('Subnet'), 'RouteTableId': ref('Routes')})
    # No IGW, NAT, peering, public IP, or default route exists in this VPC.
    resource('TestGroup', 'EC2::SecurityGroup', {'VpcId': ref('Vpc'), 'GroupDescription': 'Tests: HTTPS only to S3 and private AWS endpoints',
        'SecurityGroupEgress': [{'IpProtocol': 'tcp', 'FromPort': 443, 'ToPort': 443, 'DestinationPrefixListId': ref('S3PrefixList')}]})
    resource('EndpointGroup', 'EC2::SecurityGroup', {'VpcId': ref('Vpc'), 'GroupDescription': 'Private endpoints reachable only by tests',
        'SecurityGroupIngress': [{'IpProtocol': 'tcp', 'FromPort': 443, 'ToPort': 443, 'SourceSecurityGroupId': ref('TestGroup')}],
        'SecurityGroupEgress': [{'IpProtocol': 'tcp', 'FromPort': 443, 'ToPort': 443, 'CidrIp': '127.0.0.1/32'}]})
    resource('EndpointEgress', 'EC2::SecurityGroupEgress', {'GroupId': ref('TestGroup'), 'IpProtocol': 'tcp', 'FromPort': 443, 'ToPort': 443,
        'DestinationSecurityGroupId': ref('EndpointGroup')})
    resource('S3Endpoint', 'EC2::VPCEndpoint', {'VpcId': ref('Vpc'), 'VpcEndpointType': 'Gateway',
        'ServiceName': sub('com.amazonaws.${AWS::Region}.s3'), 'RouteTableIds': [ref('Routes')],
        'PolicyDocument': {'Version': '2012-10-17', 'Statement': [{'Effect': 'Allow', 'Principal': '*',
            'Action': ['s3:GetObject', 's3:PutObject'], 'Resource': [sub('arn:aws:s3:::${ArtifactBucket}/test-inputs/*'),
            sub('arn:aws:s3:::${ArtifactBucket}/test-runs/*'), sub('arn:aws:s3:::${ArtifactBucket}/workspaces/*/test-inputs/*'), sub('arn:aws:s3:::${ArtifactBucket}/workspaces/*/test-runs/*'), sub('arn:aws:s3:::prod-${AWS::Region}-starport-layer-bucket/*')]}]}})
    for logical, service in [('EcrApi', 'ecr.api'), ('EcrDocker', 'ecr.dkr'), ('LogsEndpoint', 'logs')]:
        resource(logical, 'EC2::VPCEndpoint', {'VpcId': ref('Vpc'), 'VpcEndpointType': 'Interface',
            'ServiceName': sub('com.amazonaws.${AWS::Region}.' + service), 'PrivateDnsEnabled': True,
            'SubnetIds': [ref('Subnet')], 'SecurityGroupIds': [ref('EndpointGroup')]})
    resource('Images', 'ECR::Repository', {'ImageTagMutability': 'IMMUTABLE', 'ImageScanningConfiguration': {'ScanOnPush': True}})
    resource('Logs', 'Logs::LogGroup', {'RetentionInDays': 14})
    resource('DeadLetters', 'SQS::Queue', {'SqsManagedSseEnabled': True, 'MessageRetentionPeriod': 1209600})
    resource('Queue', 'SQS::Queue', {'SqsManagedSseEnabled': True, 'VisibilityTimeout': 900, 'ReceiveMessageWaitTimeSeconds': 20,
        'RedrivePolicy': {'deadLetterTargetArn': get('DeadLetters', 'Arn'), 'maxReceiveCount': 3}})
    trust = {'Version': '2012-10-17', 'Statement': [{'Effect': 'Allow', 'Principal': {'Service': 'ecs-tasks.amazonaws.com'}, 'Action': 'sts:AssumeRole'}]}
    resource('ExecutionRole', 'IAM::Role', {'AssumeRolePolicyDocument': trust,
        'ManagedPolicyArns': ['arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy']})
    resource('PythonTask', 'ECS::TaskDefinition', {'RequiresCompatibilities': ['FARGATE'], 'NetworkMode': 'awsvpc',
        'Cpu': '512', 'Memory': '1024', 'ExecutionRoleArn': get('ExecutionRole', 'Arn'),
        # Intentionally no TaskRoleArn. The execution-role credentials are not exposed to the container.
        'RuntimePlatform': {'CpuArchitecture': 'ARM64', 'OperatingSystemFamily': 'LINUX'}, 'Volumes': [{'Name': 'scratch'}],
        'ContainerDefinitions': [{'Name': 'python-tests', 'Image': ref('TestImage'), 'Essential': True, 'User': '0:0',
            'ReadonlyRootFilesystem': True, 'StopTimeout': 30, 'WorkingDirectory': '/work',
            'LinuxParameters': {'Capabilities': {'Drop': ['AUDIT_WRITE', 'DAC_OVERRIDE', 'FOWNER', 'FSETID', 'MKNOD',
                'NET_BIND_SERVICE', 'NET_RAW', 'SETFCAP', 'SETPCAP', 'SYS_CHROOT']}},
            'MountPoints': [{'SourceVolume': 'scratch', 'ContainerPath': '/work', 'ReadOnly': False}],
            'LogConfiguration': {'LogDriver': 'awslogs', 'Options': {'awslogs-group': ref('Logs'),
                'awslogs-region': ref('AWS::Region'), 'awslogs-stream-prefix': 'execution', 'mode': 'non-blocking', 'max-buffer-size': '1m'}}}]})
    resources['PythonTask']['Condition'] = 'Enabled'
    statement = [
        {'Effect': 'Allow', 'Action': ['s3:GetObject', 's3:PutObject'], 'Resource': [sub('arn:aws:s3:::${ArtifactBucket}/test-inputs/*'), sub('arn:aws:s3:::${ArtifactBucket}/test-runs/*'), sub('arn:aws:s3:::${ArtifactBucket}/workspaces/*/test-inputs/*'), sub('arn:aws:s3:::${ArtifactBucket}/workspaces/*/test-runs/*')]},
        {'Effect': 'Allow', 'Action': ['s3:ListBucket'], 'Resource': sub('arn:aws:s3:::${ArtifactBucket}')},
        {'Effect': 'Allow', 'Action': ['dynamodb:GetItem', 'dynamodb:PutItem', 'dynamodb:UpdateItem', 'dynamodb:Query'], 'Resource': ref('TableArn')},
        {'Effect': 'Allow', 'Action': ['sqs:ReceiveMessage', 'sqs:DeleteMessage', 'sqs:ChangeMessageVisibility', 'sqs:GetQueueAttributes'], 'Resource': get('Queue', 'Arn')},
        {'Effect': 'Allow', 'Action': ['ecs:RunTask'], 'Resource': ref('PythonTask')},
        {'Effect': 'Allow', 'Action': ['ecs:DescribeTasks', 'ecs:StopTask'], 'Resource': sub('arn:aws:ecs:${AWS::Region}:${AWS::AccountId}:task/*'), 'Condition': {'ArnEquals': {'ecs:cluster': ref('ClusterArn')}}},
        {'Effect': 'Allow', 'Action': ['iam:PassRole'], 'Resource': get('ExecutionRole', 'Arn'), 'Condition': {'StringEquals': {'iam:PassedToService': 'ecs-tasks.amazonaws.com'}}}
    ]
    statement.append({'Fn::If': ['GenerationEnabled', {'Effect': 'Allow', 'Action': ['secretsmanager:GetSecretValue'],
        'Resource': ref('GenerationSecretArn')}, ref('AWS::NoValue')]})
    resource('ControllerRole', 'IAM::Role', {'AssumeRolePolicyDocument': trust,
        'Policies': [{'PolicyName': 'CoordinateTests', 'PolicyDocument': {'Version': '2012-10-17', 'Statement': statement}}]})
    resources['ControllerRole']['Condition'] = 'Enabled'
    resource('ApiQueuePolicy', 'IAM::Policy', {'PolicyName': 'XRayTestQueue', 'Roles': [ref('ApiRoleName')],
        'PolicyDocument': {'Version': '2012-10-17', 'Statement': [{'Effect': 'Allow', 'Action': ['sqs:SendMessage'], 'Resource': get('Queue', 'Arn')}]}})
    resource('ControllerGroup', 'EC2::SecurityGroup', {'VpcId': ref('ControllerVpc'), 'GroupDescription': 'Trusted test coordinator: no inbound traffic'})
    env = {'XRAY_CLOUD': '1', 'AWS_DEFAULT_REGION': ref('AWS::Region'), 'XRAY_BUCKET': ref('ArtifactBucket'),
        'XRAY_TABLE': ref('TableName'), 'XRAY_TEST_QUEUE': ref('Queue'), 'XRAY_CLUSTER': ref('ClusterArn'),
        'XRAY_TEST_TASK': ref('PythonTask'), 'XRAY_TEST_SUBNET': ref('Subnet'), 'XRAY_TEST_SG': ref('TestGroup')}
    env['XRAY_TEST_GENERATION_SECRET_ARN'] = ref('GenerationSecretArn')
    resource('ControllerTask', 'ECS::TaskDefinition', {'RequiresCompatibilities': ['FARGATE'], 'NetworkMode': 'awsvpc',
        'Cpu': '256', 'Memory': '1024', 'ExecutionRoleArn': get('ExecutionRole', 'Arn'), 'TaskRoleArn': get('ControllerRole', 'Arn'),
        'RuntimePlatform': {'CpuArchitecture': 'ARM64', 'OperatingSystemFamily': 'LINUX'},
        'ContainerDefinitions': [{'Name': 'test-coordinator', 'Image': ref('ControllerImage'), 'Essential': True, 'User': '10001:10001',
            'Command': ['python', '-m', 'backend.cloud_test_worker'], 'StopTimeout': 30,
            'Environment': [{'Name': k, 'Value': v} for k, v in env.items()],
            'LogConfiguration': {'LogDriver': 'awslogs', 'Options': {'awslogs-group': ref('Logs'),
                'awslogs-region': ref('AWS::Region'), 'awslogs-stream-prefix': 'coordinator'}}}]})
    resources['ControllerTask']['Condition'] = 'Enabled'
    resource('ControllerService', 'ECS::Service', {'Cluster': ref('ClusterArn'), 'TaskDefinition': ref('ControllerTask'),
        'DesiredCount': 1, 'LaunchType': 'FARGATE', 'DeploymentConfiguration': {'MinimumHealthyPercent': 0, 'MaximumPercent': 100},
        'NetworkConfiguration': {'AwsvpcConfiguration': {'AssignPublicIp': 'ENABLED', 'Subnets': ref('ControllerSubnets'),
            'SecurityGroups': [ref('ControllerGroup')]}}})
    resources['ControllerService']['Condition'] = 'Enabled'
    resource('QueueAlarm', 'CloudWatch::Alarm', {'AlarmDescription': 'AWS tests queued for over ten minutes', 'Namespace': 'AWS/SQS',
        'MetricName': 'ApproximateAgeOfOldestMessage', 'Dimensions': [{'Name': 'QueueName', 'Value': get('Queue', 'QueueName')}],
        'Statistic': 'Maximum', 'Period': 60, 'EvaluationPeriods': 2, 'Threshold': 600,
        'ComparisonOperator': 'GreaterThanThreshold', 'TreatMissingData': 'notBreaching'})
    outputs = {'TestQueue': ref('Queue'), 'ImageRepository': get('Images', 'RepositoryUri'), 'Subnet': ref('Subnet'),
        'SecurityGroup': ref('TestGroup'), 'Logs': ref('Logs'), 'Vpc': ref('Vpc')}
    return {'AWSTemplateFormatVersion': '2010-09-09', 'Description': 'Private Fargate Python test execution for Codebase X-Ray',
        'Parameters': {k: {'Type': kind, **({'Default': ''} if k in {'ControllerImage', 'TestImage', 'GenerationSecretArn'} else {})} for k, kind in {
            'ArtifactBucket': 'String', 'TableName': 'String', 'TableArn': 'String', 'ClusterArn': 'String', 'ApiRoleName': 'String',
            'ControllerVpc': 'AWS::EC2::VPC::Id', 'ControllerSubnets': 'List<AWS::EC2::Subnet::Id>',
            'S3PrefixList': 'String', 'ControllerImage': 'String', 'TestImage': 'String', 'GenerationSecretArn': 'String'}.items()},
        'Conditions': {'Enabled': {'Fn::And': [{'Fn::Not': [{'Fn::Equals': [ref('ControllerImage'), '']}]},
                                                {'Fn::Not': [{'Fn::Equals': [ref('TestImage'), '']}]}]},
                       'GenerationEnabled': {'Fn::Not': [{'Fn::Equals': [ref('GenerationSecretArn'), '']}]}},
        'Resources': resources, 'Outputs': {**{k: {'Value': v} for k, v in outputs.items()},
            'TaskDefinition': {'Condition': 'Enabled', 'Value': ref('PythonTask')}}}
