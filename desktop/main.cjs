const { app, BrowserWindow, Menu, dialog, shell, ipcMain, net: electronNet, safeStorage } = require('electron');
const fs = require('node:fs');
const path = require('node:path');
const net = require('node:net');
const { randomUUID } = require('node:crypto');
const { spawn } = require('node:child_process');
const { normalizeConfig } = require('./config.cjs');
const { backendHeaders } = require('./request-headers.cjs');
const { defaultConfig, needsCloudSetup } = require('./cloud-defaults.cjs');
const {connectWorkspace} = require('./workspace.cjs');

let mainWindow, settingsWindow, backend, backendUrl;
let workspace;
let stopping = false;
let buildingWorker = false;
const smoke = process.argv.includes('--smoke-test');
if (process.env.XRAY_DESKTOP_USER_DATA) app.setPath('userData', path.resolve(process.env.XRAY_DESKTOP_USER_DATA));
const dataDir = app.getPath('userData');
const configPath = path.join(dataDir, 'desktop-config.json');
const logPath = path.join(dataDir, 'backend.log');
const envPath = path.join(dataDir, 'backend.env');

function readConfig() {
  try { return normalizeConfig(JSON.parse(fs.readFileSync(configPath, 'utf8'))); }
  catch { return defaultConfig(); }
}

function openSettings() {
  if (settingsWindow && !settingsWindow.isDestroyed()) return settingsWindow.focus();
  settingsWindow = new BrowserWindow({ width: 620, height: 620, resizable: false,
    title: 'Backend Settings', parent: mainWindow,
    webPreferences: { preload: path.join(__dirname, 'preload.cjs'), contextIsolation: true, nodeIntegration: false, sandbox: true } });
  settingsWindow.loadFile(path.join(__dirname, 'settings.html'));
  settingsWindow.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  settingsWindow.webContents.on('will-navigate', event => event.preventDefault());
}

function stopBackend() {
  if (backend && !backend.killed) backend.kill('SIGTERM');
}

function setupTestWorker() {
  if (readConfig().mode === 'remote') {
    dialog.showMessageBox(mainWindow, { message: 'Set up the worker on the hosted backend.', detail: 'Local Docker setup applies only to the built-in backend.' });
    return;
  }
  if (buildingWorker) return;
  const docker = ['/usr/local/bin/docker', '/opt/homebrew/bin/docker', '/Applications/Docker.app/Contents/Resources/bin/docker'].find(file => fs.existsSync(file));
  if (!docker) {
    dialog.showErrorBox('Docker Desktop is required', 'Install and start Docker Desktop, then choose App → Set Up Test Worker again.');
    return;
  }
  const context = app.isPackaged ? path.join(process.resourcesPath, 'workers/python') : path.resolve(__dirname, '../workers/python');
  const log = fs.openSync(path.join(dataDir, 'worker-build.log'), 'a', 0o600);
  buildingWorker = true;
  const task = spawn(docker, ['build', '-t', 'xray-python-tests:0.1', context], { stdio: ['ignore', log, log] });
  fs.closeSync(log);
  task.on('error', () => { buildingWorker = false; });
  task.on('close', code => {
    buildingWorker = false;
    if (stopping) return;
    dialog.showMessageBox(mainWindow, { type: code === 0 ? 'info' : 'error',
      message: code === 0 ? 'Test worker is ready.' : 'Test worker setup failed.',
      detail: code === 0 ? 'Refresh the worker status in the feature-testing panel.' : 'Check that Docker Desktop is running. Details are in worker-build.log in the app data folder.' });
  });
  dialog.showMessageBox(mainWindow, { message: 'Building the Python test worker…', detail: 'The first setup downloads the Python image and pytest. You can continue using the app while setup finishes.' });
}

function freePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.once('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const port = server.address().port;
      server.close(() => resolve(port));
    });
  });
}

async function waitForBackend(origin, local) {
  const deadline = Date.now() + (local ? 60000 : 15000);
  do {
    try {
      const response = await electronNet.fetch(`${origin}/api/health`, { signal: AbortSignal.timeout(2500) });
      const body = await response.json();
      if (response.ok && body.service === 'AI Codebase X-Ray' && body.status === 'ok') return;
    } catch {}
    if (local && backend && backend.exitCode !== null) throw new Error('The bundled backend stopped during startup. Open Backend Logs for details.');
    await new Promise(resolve => setTimeout(resolve, 350));
  } while (Date.now() < deadline);
  throw new Error('Could not connect to the backend. Check Backend Settings and the backend log.');
}

async function launch() {
  const config = readConfig();
  if (needsCloudSetup(config)) {
    mainWindow.hide();
    openSettings();
    if (smoke) {
      await new Promise(resolve => settingsWindow.webContents.once('did-finish-load', resolve));
      const ready = await settingsWindow.webContents.executeJavaScript(`new Promise((resolve,reject)=>{
        const started=Date.now();const check=()=>{
          const form=document.querySelector('#settings');
          if(form.elements.mode.value==='remote' && document.querySelector('#url').value) return resolve(true);
          if(Date.now()-started>10000)return reject(new Error('Cloud setup did not initialize'));
          setTimeout(check,50);
        };check();
      })`);
      fs.writeFileSync(path.join(dataDir, 'smoke-result.json'), JSON.stringify({ cloudOnly: true, setupRequired: true, ready }));
      app.quit();
    }
    return;
  }
  if (config.mode === 'remote') {
    backendUrl = config.backendUrl;
    // Use encrypted DNS for public AWS endpoints when a router has stale records.
    // This changes only this application's resolver, not macOS network settings.
    if (/\.ecs\.[a-z0-9-]+\.on\.aws$/.test(new URL(backendUrl).hostname)) {
      app.configureHostResolver({ secureDnsMode: 'automatic',
        secureDnsServers: ['https://cloudflare-dns.com/dns-query'] });
    }
  } else {
    const port = await freePort();
    backendUrl = `http://127.0.0.1:${port}`;
    const root = path.resolve(__dirname, '..');
    const command = app.isPackaged ? path.join(process.resourcesPath, 'backend/xray-backend') : path.join(root, '.venv/bin/python');
    const args = app.isPackaged ? ['--port', String(port)] : [path.join(__dirname, 'run_backend.py'), '--port', String(port)];
    const log = fs.openSync(logPath, 'a', 0o600);
    backend = spawn(command, args, { cwd: dataDir, stdio: ['ignore', log, log],
      env: { ...process.env, PYTHONPATH: app.isPackaged ? '' : root, PYTHONUNBUFFERED: '1',
        XRAY_ENV_FILE: envPath, XRAY_ANALYSIS_DIR: path.join(dataDir, 'analyses'), XRAY_DESKTOP: '1' } });
    fs.closeSync(log);
    backend.on('error', error => {
      fs.appendFileSync(logPath, `${error.message}\n`);
    });
    backend.on('exit', () => {
      if (!stopping && mainWindow && !mainWindow.isDestroyed()) {
        dialog.showMessageBox(mainWindow, { type: 'error', message: 'The local backend stopped.', detail: 'Use App → Backend Logs to inspect the error, then restart the app.' });
      }
    });
  }
  const clientPath = path.join(dataDir, 'client-id');
  let clientId = fs.existsSync(clientPath) ? fs.readFileSync(clientPath, 'utf8').trim() : '';
  if (!/^[a-f0-9]{32}$/.test(clientId)) {
    clientId = randomUUID().replaceAll('-', '');
    fs.writeFileSync(clientPath, clientId, { mode: 0o600 });
  }
  await waitForBackend(backendUrl, config.mode === 'local');
  if (config.mode === 'remote') {
    workspace = await connectWorkspace({origin: backendUrl, dataDir, installationId: clientId,
      safeStorage, fetch: electronNet.fetch.bind(electronNet)});
    fs.writeFileSync(configPath, JSON.stringify(config, null, 2), {mode: 0o600});
  }
  mainWindow.webContents.session.webRequest.onBeforeSendHeaders((details, callback) => {
    const headers = backendHeaders(details.requestHeaders, details.url, backendUrl, clientId,
      workspace?.access_token);
    callback({ requestHeaders: headers });
  });
  await mainWindow.loadURL(backendUrl);
  if (smoke) {
    const analysis = process.env.XRAY_SMOKE_ANALYSIS_ID;
    if (analysis && /^[a-f0-9]{12}$/.test(analysis)) {
      mainWindow.showInactive();
      await mainWindow.webContents.executeJavaScript(`(async () => {
        render(await (await fetch('/api/analyses/${analysis}')).json());
        await window.FeatureTesting.open('${analysis}');
        document.querySelector('#feature-testing').scrollIntoView();
      })()`);
      await new Promise(resolve => setTimeout(resolve, 500));
      if (process.env.XRAY_SMOKE_RUN_TESTS === '1') {
        await mainWindow.webContents.executeJavaScript(`(async () => {
          const button = document.querySelector('#feature-run');
          if (button.disabled) throw new Error('AWS test run button is disabled');
          button.click();
          const deadline = Date.now() + 600000;
          let sawNewRun = false;
          while (Date.now() < deadline) {
            const text = document.querySelector('#feature-status').textContent;
            if (/^Run (queued|cloning|discovering|generating|starting|testing)\\./.test(text)) sawNewRun = true;
            if (sawNewRun && text.startsWith('Run completed.')) return;
            if (sawNewRun && ${process.env.XRAY_SMOKE_ACCEPT_REVIEW === '1'} && text.startsWith('Run review_required.')) return;
            if (sawNewRun && /^Run (failed|generation_failed|review_required|no_tests|cancelled|timed_out|interrupted)\\./.test(text)) throw new Error(text);
            await new Promise(resolve => setTimeout(resolve, 500));
          }
          throw new Error('App-to-Fargate smoke test exceeded its deadline');
        })()`);
      }
    }
    await new Promise(resolve => setTimeout(resolve, 1000));
    const result = await mainWindow.webContents.executeJavaScript(`(async () => {
      const health = await (await fetch('/api/health')).json();
      const providers = await (await fetch('/api/providers')).json();
      return {title: document.title, hasAnalyze: !!document.querySelector('#analyze-form'),
        hasSaved: !!document.querySelector('#saved-analyses'), historyStatus: (await fetch('/api/analyses')).status,
        cloud: health.cloud, providers: providers.filter(p => p.configured).map(p => p.id),
        ciDisabled: document.querySelector('#ci-button').disabled, graphModule: !!window.XRayGraph,
        featureStatus: document.querySelector('#feature-status').textContent,
        generatedSuites: document.querySelectorAll('#generated-tests details').length,
        featureRunLabel: document.querySelector('#feature-run').textContent,
        featureRunDisabled: document.querySelector('#feature-run').disabled,
        testingAvailable: (await (await fetch('/api/testing/status')).json()).available};
    })()`);
    Object.assign(result, {cloudOnly: process.platform === 'win32', setupRequired: false,
      workspaceAutoSetup: !!workspace, workspaceId: workspace?.workspace_id,
      secureCredentialStored: fs.existsSync(path.join(dataDir, 'workspace-credentials.json'))});
    fs.writeFileSync(path.join(dataDir, 'smoke-result.json'), JSON.stringify(result, null, 2));
    if (!result.hasAnalyze || !result.hasSaved || result.historyStatus !== 200) throw new Error('Desktop smoke test failed');
    if (result.cloud && !result.ciDisabled) throw new Error('Cloud UI did not disable unsupported test execution');
    const testsFinished = process.env.XRAY_SMOKE_RUN_TESTS === '1' && result.featureStatus.startsWith('Run completed.');
    const hasRunReport = result.featureStatus.startsWith('Run ');
    if (result.cloud && analysis && !testsFinished && !hasRunReport && !result.featureStatus.startsWith('AWS test execution is ')) {
      throw new Error('Cloud feature-testing panel did not explain the AWS worker status');
    }
    const activeRun = /^Run (queued|cloning|discovering|generating|starting|testing)\./.test(result.featureStatus);
    if (result.cloud && analysis && result.testingAvailable && result.featureRunDisabled && !activeRun) {
      throw new Error('Configured AWS test execution did not enable the run button');
    }
    if (process.env.XRAY_SMOKE_EXPECT_TEST_STATUS && !result.featureStatus.startsWith(`Run ${process.env.XRAY_SMOKE_EXPECT_TEST_STATUS}.`)) {
      throw new Error('The app did not display the expected saved test result');
    }
    if (process.env.XRAY_SMOKE_EXPECT_GENERATED === '1' && !result.generatedSuites) {
      throw new Error('The app did not display the saved generated test code');
    }
    const screenshot = await mainWindow.webContents.capturePage();
    fs.writeFileSync(path.join(dataDir, 'smoke.png'), screenshot.toPNG());
    app.quit();
  }
}

if (!app.requestSingleInstanceLock()) app.quit();
else {
  app.on('second-instance', () => { if (mainWindow) { mainWindow.show(); mainWindow.focus(); } });
  app.whenReady().then(async () => {
    fs.mkdirSync(dataDir, { recursive: true });
    if (!fs.existsSync(envPath)) fs.writeFileSync(envPath, '# Optional provider credentials. Restart the app after editing.\nGITHUB_TOKEN=\nOPENAI_API_KEY=\nOPENAI_MODEL=gpt-4o-mini\n', { mode: 0o600 });
    ipcMain.handle('settings:get', event => {
      if (event.sender !== settingsWindow?.webContents) throw new Error('Not allowed');
      return { ...readConfig(), cloudOnly: process.platform === 'win32' };
    });
    ipcMain.handle('settings:save', (event, value) => {
      if (event.sender !== settingsWindow?.webContents) throw new Error('Not allowed');
      const config = normalizeConfig(value);
      fs.writeFileSync(configPath, JSON.stringify(config, null, 2), { mode: 0o600 });
      return true;
    });
    mainWindow = new BrowserWindow({ width: 1320, height: 900, minWidth: 800, minHeight: 600,
      show: !smoke, title: 'AI Codebase X-Ray', backgroundColor: '#0b0e13',
      webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true } });
    mainWindow.webContents.setWindowOpenHandler(({ url }) => {
      if (/^https?:\/\//.test(url)) shell.openExternal(url);
      return { action: 'deny' };
    });
    mainWindow.webContents.on('will-navigate', (event, url) => {
      if (!backendUrl || new URL(url).origin !== new URL(backendUrl).origin) event.preventDefault();
    });
    mainWindow.webContents.session.setPermissionRequestHandler((_contents, _permission, callback) => callback(false));
    Menu.setApplicationMenu(Menu.buildFromTemplate([
      { label: 'App', submenu: [
        { role: 'about' }, { label: 'Backend Settings…', click: openSettings },
        { label: 'Set Up Test Worker', click: setupTestWorker },
        { label: 'Open Data Folder', click: () => shell.openPath(dataDir) },
        { label: 'Backend Logs', click: () => shell.openPath(logPath) },
        { type: 'separator' }, { role: 'quit' }
      ] },
      { role: 'editMenu' }, { role: 'viewMenu' }, { role: 'windowMenu' }
    ]));
    try { await launch(); }
    catch (error) {
      fs.appendFileSync(logPath, `${error.stack}\n`);
      if (smoke) { process.exitCode = 1; app.exit(1); }
      else { dialog.showErrorBox('Could not start AI Codebase X-Ray', error.message); openSettings(); }
    }
  });
  app.on('before-quit', () => { stopping = true; stopBackend(); });
  app.on('window-all-closed', () => app.quit());
}
