const {test}=require('node:test');
const assert=require('node:assert/strict');
const {defaultConfig,needsCloudSetup}=require('../cloud-defaults.cjs');
test('Windows starts with the public AWS origin and no bundled access key',()=>{
 const config=defaultConfig('win32');assert.equal(config.mode,'remote');assert.match(config.backendUrl,/^https:\/\//);assert.equal(config.accessKey,'');assert.equal(needsCloudSetup(config,'win32'),true);
});
test('configured Windows cloud clients can launch while local mode requires setup',()=>{
 assert.equal(needsCloudSetup({mode:'remote',backendUrl:'https://example.com',accessKey:'private-runtime-key'},'win32'),false);
 assert.equal(needsCloudSetup({mode:'local'},'win32'),true);
 assert.equal(needsCloudSetup(defaultConfig('darwin'),'darwin'),false);
});
