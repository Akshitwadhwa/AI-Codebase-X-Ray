"""Execute trusted TypeScript/React/isolation fixtures in the actual private worker."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile
import uuid

import boto3
from botocore.config import Config

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.cloud import CloudStore
from backend.services.fargate import FargateExecutor


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    base = json.loads((ROOT / 'infra/.deployment.json').read_text())
    test = json.loads((ROOT / 'infra/.test-deployment.json').read_text())
    session = boto3.Session(profile_name='default', region_name=base['region'])
    store = CloudStore(Path('/tmp/xray-typed-checks'), bucket=base['resources']['Bucket'], table=base['resources']['Table'],
        s3=session.client('s3', config=Config(signature_version='s3v4', s3={'addressing_style': 'virtual'})),
        dynamodb=session.resource('dynamodb').Table(base['resources']['Table']), sqs=session.client('sqs')).for_workspace(uuid.uuid4().hex)
    executor = FargateExecutor(store, ecs=session.client('ecs'), cluster=base['resources']['ClusterArn'],
        task=test['resources']['TaskDefinition'], subnet=test['resources']['Subnet'], security_group=test['resources']['SecurityGroup'])
    with tempfile.TemporaryDirectory(prefix='xray-typed-fixtures-') as directory:
        source = Path(directory)
        (source / 'functions.json').write_text('{}')
        shutil.copyfile(ROOT / 'backend/test_harness/harness.cjs', source / 'harness.cjs')
        (source / 'math.ts').write_text('export function double(x:number):number{return x*2;}')
        (source / 'Counter.tsx').write_text('''import React,{useState} from 'react';
export default function Counter({onChange}:{onChange:(n:number)=>void}) {
 const [n,setN]=useState(0);
 return <button onClick={()=>{setN(n+1);onChange(n+1);}}>Count: {n}</button>;
}''')
        (source / 'typed.test.cjs').write_text('''const test=require('node:test');
const {assert,loadModule,loadReact}=require('./harness.cjs');
test('TypeScript actual source normal and edge cases',async()=>{
 const unit=await loadModule('math.ts');assert.equal(unit.double(3),6);assert.equal(unit.double(0),0);assert.equal(unit.double(-2),-4);
});
test('React TSX click changes real hook state and calls callback',async()=>{
 const seen=[];const unit=await loadReact('Counter.tsx');await unit.ui.render(unit.default,{onChange:n=>seen.push(n)});
 await unit.ui.click(unit.ui.getByRole('button',{name:'Count: 0'}));
 assert.equal(unit.ui.getByRole('button',{name:'Count: 1'}).textContent,'Count: 1');assert.deepEqual(seen,[1]);
});
test('Node process retains UID, capability, credential and write restrictions',()=>{
 const fs=require('node:fs');assert.equal(process.getuid(),10001);
 assert.match(fs.readFileSync('/proc/self/status','utf8'),/CapEff:\\s+0000000000000000/);
 assert.match(fs.readFileSync('/proc/self/status','utf8'),/NoNewPrivs:\\s+1/);
 for(const key of ['XRAY_INPUT_URL','XRAY_RESULT_URL','AWS_CONTAINER_CREDENTIALS_RELATIVE_URI','OPENAI_API_KEY']) assert.equal(process.env[key],undefined);
 assert.throws(()=>fs.readFileSync('/proc/1/environ'));
 assert.throws(()=>fs.writeFileSync('/opt/xray/no-write','blocked'));
 assert.throws(()=>fs.writeFileSync('math.ts','overwritten'));
});
test('expected coloured diagnostic remains a failed case',()=>{
 assert.fail(String.fromCharCode(27)+'[31m<missing> & "quoted"'+String.fromCharCode(27)+'[0m'+String.fromCharCode(1));
});''')
        (source / '__xray_run_plan.json').write_text(json.dumps({'javascript': ['typed.test.cjs']}))
        job = {'id': uuid.uuid4().hex, 'status': 'queued'}
        executor.stage(source, job['id'])
        def step(state):
            job['status'] = state
            print('Typed worker verification:', state, flush=True)
        result = executor.run(job, step, lambda: False, deadline_seconds=420)
        args.output.write_text(json.dumps(result, indent=2))
        assert result['status'] == 'failed' and result['exit_code'] != 0, f'Expected one controlled failure; inspect {args.output}'
        assert len(result['cases']) == 4 and sum(c['outcome'] == 'passed' for c in result['cases']) == 3
        assert [c['name'] for c in result['cases'] if c['outcome'] == 'failed'] == ['expected coloured diagnostic remains a failed case']
        print(json.dumps({'verification': 'passed', 'expected_failure_preserved': True,
            'cases': len(result['cases']), 'image_id': result['image_id']}), flush=True)


if __name__ == '__main__':
    main()
