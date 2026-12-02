const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),crypto=require('node:crypto');
const {connectWorkspace}=require('../workspace.cjs');
const installationId='a'.repeat(32), workspaceId='b'.repeat(32);
const token=`xrw_${workspaceId}_${'c'.repeat(43)}`;
const origin='https://api.example.com';
function fixture(t){
 const dataDir=fs.mkdtempSync(path.join(os.tmpdir(),'xray-credential-test-'));
 t.after(()=>fs.rmSync(dataDir,{recursive:true,force:true}));
 const key=crypto.randomBytes(32), requests=[];
 const safeStorage={isAsyncEncryptionAvailable:async()=>true,
  async encryptStringAsync(text){const iv=crypto.randomBytes(12),cipher=crypto.createCipheriv('aes-256-gcm',key,iv);const body=Buffer.concat([cipher.update(text),cipher.final()]);return Buffer.concat([iv,cipher.getAuthTag(),body]);},
  async decryptStringAsync(bytes){const decipher=crypto.createDecipheriv('aes-256-gcm',key,bytes.subarray(0,12));decipher.setAuthTag(bytes.subarray(12,28));return {result:Buffer.concat([decipher.update(bytes.subarray(28)),decipher.final()]).toString(),shouldReEncrypt:false};}};
 const input={origin,dataDir,installationId,safeStorage,async fetch(url,options){requests.push({url,options});return {ok:true,status:200,json:async()=>({installation_id:installationId,workspace_id:workspaceId,access_token:token})};}};
 return {input,requests,file:path.join(dataDir,'workspace-credentials.json')};
}
test('first run enrolls automatically, encrypts the token and reuses it on restart',async t=>{
 const {input,requests,file}=fixture(t);
 await connectWorkspace(input);await connectWorkspace(input);
 assert.equal(requests.filter(r=>r.options.method==='POST').length,1);
 assert.equal(requests[0].options.redirect,'error');
 assert.equal(JSON.parse(requests[0].options.body).installation_id,installationId);
 assert.equal(requests[1].options.headers.Authorization,`Bearer ${token}`);
 assert.ok(!fs.readFileSync(file,'utf8').includes(token));
});
test('unavailable OS encryption fails without sending a registration request',async t=>{
 const {input,requests,file}=fixture(t);input.safeStorage.isAsyncEncryptionAvailable=async()=>false;
 await assert.rejects(connectWorkspace(input),/Secure credential storage is unavailable/);
 assert.equal(requests.length,0);assert.ok(!fs.existsSync(file));
});
test('credentials are separately registered and stored for each backend origin',async t=>{
 const {input,requests,file}=fixture(t);await connectWorkspace(input);
 await connectWorkspace({...input,origin:'https://other.example.com'});
 assert.equal(requests.filter(r=>r.options.method==='POST').length,2);
 assert.equal(Object.keys(JSON.parse(fs.readFileSync(file,'utf8'))).length,2);
});
test('an owner migration is encrypted, consumed once and never re-registers',async t=>{
 const {input,requests}=fixture(t);const pending=path.join(input.dataDir,'workspace-import.json');
 fs.writeFileSync(pending,JSON.stringify({backendUrl:origin,installation_id:installationId,workspace_id:workspaceId,access_token:token}));
 await connectWorkspace(input);
 assert.ok(!fs.existsSync(pending));assert.equal(requests.length,1);assert.ok(requests[0].url.endsWith('/api/workspace'));
});
test('a rejected saved token stays preserved instead of silently creating a new empty workspace',async t=>{
 const {input,requests,file}=fixture(t);await connectWorkspace(input);const before=fs.readFileSync(file,'utf8');
 input.fetch=async()=>({ok:false,status:401});await assert.rejects(connectWorkspace(input),/credentials have been preserved/);
 assert.equal(fs.readFileSync(file,'utf8'),before);assert.equal(requests.filter(r=>r.options.method==='POST').length,1);
});
