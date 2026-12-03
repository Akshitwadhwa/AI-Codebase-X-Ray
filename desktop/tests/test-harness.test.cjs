const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

test('ESM source loader preserves builtin defaults and supports mocked builtin I/O', () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'xray-loader-fixture-'));
  try {
    fs.copyFileSync(path.resolve(__dirname, '../../backend/test_harness/harness.cjs'), path.join(directory, 'harness.cjs'));
    fs.writeFileSync(path.join(directory, 'functions.json'), '{}');
    fs.writeFileSync(path.join(directory, 'fixture.mjs'),
      "import path from 'node:path';import fs from 'node:fs/promises';import {fileURLToPath} from 'node:url';export const filename=fileURLToPath(import.meta.url);export async function read(){return fs.readFile(path.join('data','demo.txt'),'utf8');}");
    const result = spawnSync(process.execPath, ['--experimental-vm-modules', '-e', `
      const {loadModule,assert}=require('./harness.cjs');
      (async()=>{
        let seen;
        const unit=await loadModule('fixture.mjs',{requires:{'node:fs/promises':{readFile:async p=>{seen=p;return 'fixture-content';}}}});
        assert.equal(await unit.read(),'fixture-content');
        assert.equal(seen,require('node:path').join('data','demo.txt'));
        assert.equal(unit.filename,require('node:path').join(process.cwd(),'fixture.mjs'));
        const imported=await loadModule('fixture.mjs',{imports:{'node:fs/promises':{readFile:async()=> 'import-mock-content'}}});
        assert.equal(await imported.read(),'import-mock-content');
      })().catch(e=>{console.error(e);process.exitCode=1;});
    `], {cwd:directory, encoding:'utf8', timeout:10000});
    assert.equal(result.status, 0, result.stderr);
  } finally { fs.rmSync(directory, {recursive:true, force:true}); }
});
