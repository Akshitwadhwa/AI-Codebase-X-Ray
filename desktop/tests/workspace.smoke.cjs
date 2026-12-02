// Exercise the actual frontend in Electron against the isolated FastAPI fixture.
// Start the fixture with: .venv/bin/python desktop/tests/workspace_fixture.py
const {app,BrowserWindow}=require('electron');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const origin=process.env.XRAY_UI_ORIGIN || 'http://127.0.0.1:18761';
const data=fs.mkdtempSync(path.join(os.tmpdir(),'xray-workspace-ui-'));
app.setPath('userData',data);
let win;
const js=code=>win.webContents.executeJavaScript(code);
async function wait(code,label){
 const deadline=Date.now()+20000;
 while(Date.now()<deadline){if(await js(`Boolean(${code})`))return;await new Promise(r=>setTimeout(r,75));}
 throw new Error('Timed out: '+label);
}
async function reload(){const loaded=new Promise(r=>win.webContents.once('did-finish-load',r));win.webContents.reload();await loaded;}
const visible=id=>`!!document.getElementById(${JSON.stringify(id)}).getClientRects().length`;
app.whenReady().then(async()=>{
 try{
  win=new BrowserWindow({width:1320,height:1000,show:false,webPreferences:{sandbox:true,nodeIntegration:false,contextIsolation:true}});
  await win.loadURL(origin);
  await wait("document.querySelector('[data-analysis-id=aaaaaaaaaaaa]')",'saved scans load on the home screen');
  assert.equal(await js(visible('home-screen')),true);
  for(const id of ['workspace','feature-testing','ask','ci-check','impact'])assert.equal(await js(visible(id)),false,id+' hidden on home');
  fs.writeFileSync('/private/tmp/xray-workspace-home.png',(await win.webContents.capturePage()).toPNG());
  await js("document.querySelector('[data-analysis-id=aaaaaaaaaaaa]').click()");
  await wait("location.hash==='#/analysis/aaaaaaaaaaaa' && document.querySelector('#repo-name').textContent==='demo/billing-api'",'opening saved scan changes screen and URL');
  assert.equal(await js(visible('home-screen')),false);
  for(const id of ['feature-testing','ask','repository-entry'])assert.equal(await js(visible(id)),true,id+' visible in workspace');
  assert.equal(await js("document.querySelector('#workspace-entry-slot #analyze-form')!==null"),true);
  const layout=await js("({test:document.querySelector('#feature-testing').getBoundingClientRect().top,rag:document.querySelector('#ask').getBoundingClientRect().top,overview:document.querySelector('#overview').getBoundingClientRect().top})");
  assert.ok(Math.abs(layout.test-layout.rag)<80 && layout.overview>layout.test && layout.overview>layout.rag);
  await js("document.querySelector('#pr-tab').click()");
  assert.equal(await js(visible('ci-check')),true);
  assert.equal(await js("document.querySelector('#ci-button').disabled && document.querySelector('#ci-fields').disabled"),true);
  assert.equal(await js("document.querySelector('#ci-target').value"),'https://github.com/demo/billing-api');
  await js("document.querySelector('#tests-tab').click()");
  await wait("document.querySelector('#ask-provider option[value=offline]')",'Q&A provider loaded');
  await js("document.querySelector('#ask-provider').value='offline';document.querySelector('#ask-question').value='What functions are in this repository?';document.querySelector('#ask-form').requestSubmit()");
  await wait("document.querySelector('#ask-answers .answer')",'offline RAG still works in the workspace');
  await js("document.querySelector('#code-search').open=true;document.querySelector('#code-search-query').value='health';document.querySelector('#code-search-form').requestSubmit()");
  await wait("document.querySelector('#code-search-results .evidence')",'code search returns cited results');
  assert.match(await js("document.querySelector('#code-search-status').textContent"), /baseline|Semantic/);
  assert.match(await js("document.querySelector('#code-search-results').textContent"), /backend\/main.py/);
  await js("document.querySelector('#symbol-query').value='health';document.querySelector('#symbol-form').requestSubmit()");
  await wait("!document.querySelector('#impact-body').classList.contains('hidden') && document.querySelector('#impact-summary').textContent.includes('health')",'impact analysis still works below the workspace tools');
  await js("document.querySelector('[data-scroll=impact]').click()");
  assert.equal(await js('location.hash'),'#/analysis/aaaaaaaaaaaa','section navigation keeps the repository route');
  await js("document.querySelector('#back-to-repositories').click()");
  assert.equal(await js(visible('home-screen')),true);
  await js('history.back()');
  await wait("location.hash==='#/analysis/aaaaaaaaaaaa' && !document.querySelector('#workspace').classList.contains('hidden')",'browser Back restores repository workspace');
  await js('history.forward()');
  await wait("location.hash==='#/' && !document.querySelector('#home-screen').classList.contains('hidden')",'browser Forward restores home');
  await js("document.querySelector('[data-analysis-id=bbbbbbbbbbbb]').click()");
  await wait("document.querySelector('#repo-name').textContent==='demo/node-store' && !document.querySelector('#workspace').classList.contains('hidden')",'second repository opens');
  assert.equal(await js("document.querySelector('#ask-answers').textContent"),'');
  assert.equal(await js("document.querySelector('#code-search-results').textContent"),'');
  assert.equal(await js(visible('impact-body')),false);
  await reload();
  await wait("document.querySelector('#repo-name').textContent==='demo/node-store' && !document.querySelector('#workspace').classList.contains('hidden')",'reloading deep workspace link restores saved scan');
  // A delayed previous response must never replace the newly selected repository.
  await js(`window.originalUIFetch=window.fetch;window.fetch=async(resource,options)=>{
    const response=await window.originalUIFetch(resource,options);
    if(resource==='/api/analyses/aaaaaaaaaaaa'){
      const data=await response.json();await new Promise(r=>setTimeout(r,450));
      return new Response(JSON.stringify(data),{status:response.status,headers:{'Content-Type':'application/json'}});
    }return response;
  };void openSavedAnalysis('aaaaaaaaaaaa');`);
  await new Promise(r=>setTimeout(r,75));
  await js("openSavedAnalysis('bbbbbbbbbbbb')");
  await new Promise(r=>setTimeout(r,550));
  assert.equal(await js("document.querySelector('#repo-name').textContent"),'demo/node-store');
  await js('window.fetch=window.originalUIFetch;void 0');
  await js("openSavedAnalysis('dddddddddddd')");
  await wait("document.querySelector('#status').classList.contains('error')",'missing scan reports an error');
  assert.equal(await js(visible('home-screen')),true);
  assert.equal(await js(visible('workspace')),false);
  await js("document.querySelector('#repository-url').value='https://github.com/demo/fresh-scan';document.querySelector('#analyze-form').requestSubmit()");
  await wait("location.hash==='#/analysis/cccccccccccc' && document.querySelector('#repo-name').textContent==='demo/fresh-scan'",'new analysis opens its own workspace');
  await wait("document.querySelector('#feature-status').textContent!=='Discovering feature candidates…'",'test panel finishes loading');
  await js('window.scrollTo(0,0);new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())))');
  fs.writeFileSync('/private/tmp/xray-workspace-desktop.png',(await win.webContents.capturePage()).toPNG());
  win.setSize(430,932);await new Promise(r=>setTimeout(r,200));
  assert.equal(await js('document.documentElement.scrollWidth<=window.innerWidth+1'),true,'mobile layout fits viewport');
  assert.equal(await js("document.querySelector('#ask').getBoundingClientRect().top>document.querySelector('#feature-testing').getBoundingClientRect().top"),true,'mobile tools stack in reading order');
  fs.writeFileSync('/private/tmp/xray-workspace-mobile.png',(await win.webContents.capturePage()).toPNG());
  console.log('PASS: home isolation, saved scan navigation, tests/RAG layout, PR availability, offline Q&A, impact analysis, section navigation, Back/Forward, deep-link reload, stale-response protection, missing-scan errors, new scan flow, mobile layout.');
  app.quit();
 }catch(error){console.error(error.stack);if(win)fs.writeFileSync('/private/tmp/xray-workspace-failure.png',(await win.webContents.capturePage()).toPNG());app.exit(1);}
});
app.on('window-all-closed',()=>app.quit());
