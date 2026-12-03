const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const modules = path.resolve(__dirname, '../node_modules');
function runTypedFixture(files) {
  const directory=fs.mkdtempSync(path.join(os.tmpdir(),'xray-react-fixture-'));
  try {
    fs.copyFileSync(path.resolve(__dirname,'../../../backend/test_harness/harness.cjs'),path.join(directory,'harness.cjs'));
    fs.writeFileSync(path.join(directory,'functions.json'),'{}');
    for (const [name, code] of Object.entries(files)) fs.writeFileSync(path.join(directory,name),code);
    const environment={...process.env,XRAY_RUNTIME_MODULES:modules};
    delete environment.NODE_TEST_CONTEXT; // A nested runner would otherwise silently skip every file.
    const result=spawnSync(process.execPath,['--experimental-vm-modules','--test','--test-reporter=tap','check.test.cjs'],{
      cwd:directory,encoding:'utf8',timeout:20000,env:environment});
    assert.equal(result.status,0,result.stdout+'\n'+result.stderr);
    assert.match(result.stdout,/# pass [1-9]/,result.stdout); // Prove the child actually executed checks.
  } finally { fs.rmSync(directory,{recursive:true,force:true}); }
}

test('TypeScript modules load actual source, erase types, resolve relative imports and mock API calls',()=>{
  runTypedFixture({
    'types.ts':'export interface Track { id:string; }',
    'helper.ts':'export const fallback:string="missing";',
    'api.ts':`import type {Track} from './types';import {fallback} from './helper';
      export function label(track:Track|null):string{return track?.id||fallback;}
      export async function search(q:string):Promise<string[]>{if(!q)return [];return (await fetch('/api?q='+encodeURIComponent(q))).json();}`,
    'check.test.cjs':`const test=require('node:test');const {loadModule,assert}=require('./harness.cjs');
      test('typed outputs and network boundaries',async()=>{let calls=[];
        const unit=await loadModule('api.ts',{globals:{fetch:async path=>{calls.push(path);return {json:async()=>['result']};}}});
        assert.equal(unit.label({id:'a'}),'a');assert.equal(unit.label(null),'missing');
        assert.deepEqual(await unit.search(''),[]);assert.deepEqual(calls,[]);
        assert.deepEqual(await unit.search('a b'),['result']);assert.deepEqual(calls,['/api?q=a%20b']);
      });`
  });
});

test('React TSX tests render actual components, flush hook state, rerender props and isolate DOM between cases',()=>{
  runTypedFixture({
    'Counter.tsx':`import React,{useState} from 'react';import {Icon} from 'icons';
      interface Props {label:string;onChange:(n:number)=>void;}
      export default function Counter({label,onChange}:Props){const [n,setN]=useState(0);return <button onClick={()=>{setN(n+1);onChange(n+1);}}><Icon/>{label}: {n}</button>;}`,
    'check.test.cjs':`const test=require('node:test');const {loadReact,assert}=require('./harness.cjs');
      test('click updates state and calls callback',async()=>{const seen=[];
        const unit=await loadReact('Counter.tsx',{imports:{icons:{Icon:()=>null}}});
        await unit.ui.render(unit.default,{label:'Count',onChange:n=>seen.push(n)});
        await unit.ui.click(unit.ui.getByRole('button',{name:'Count: 0'}));
        assert.equal(unit.ui.getByRole('button',{name:'Count: 1'}).textContent,'Count: 1');assert.deepEqual(seen,[1]);
        await unit.ui.render(unit.default,{label:'Changed',onChange:()=>{}});
        assert.equal(unit.ui.getByRole('button',{name:'Changed: 1'}).textContent,'Changed: 1');
      });
      test('new case starts with empty DOM and state',async()=>{
        const unit=await loadReact('Counter.tsx',{imports:{icons:{Icon:()=>null}}});
        assert.equal(unit.ui.queryByRole('button'),null);
        await unit.ui.render(unit.default,{label:'Fresh',onChange:()=>{}});
        assert.equal(unit.ui.getByRole('button',{name:'Fresh: 0'}).textContent,'Fresh: 0');
      });`
  });
});

test('JUnit reporter strips terminal controls and escapes failure text without hiding the failure',async()=>{
  const reporter=require('../node_reporter.cjs');
  async function* events(){yield {type:'test:fail',data:{name:'bad <query>',file:__filename,
    details:{error:{message:'\x1b[31m<missing> & "quoted"\x1b[0m\x01'},duration_ms:1}}};}
  let xml='';for await(const part of reporter(events()))xml+=part;
  assert.doesNotMatch(xml,/[\x00-\x08\x0B\x0C\x0E-\x1F]/);
  assert.match(xml,/<failure message="&lt;missing&gt; &amp; &quot;quoted&quot;/);
  assert.match(xml,/tests="1"/);
});
