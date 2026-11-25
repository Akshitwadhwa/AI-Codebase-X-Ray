const { app, BrowserWindow, Menu, dialog, shell, ipcMain } = require('electron');
const fs = require('node:fs');
const path = require('node:path');
const net = require('node:net');
const { spawn } = require('node:child_process');
const { normalizeConfig } = require('./config.cjs');

let mainWindow, settingsWindow, backend, backendUrl;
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
  catch { return { mode: 'local', backendUrl: '' }; }
}

function openSettings() {
  if (settingsWindow && !settingsWindow.isDestroyed()) return settingsWindow.focus();
  settingsWindow = new BrowserWindow({ width: 620, height: 470, resizable: false,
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
      const response = await fetch(`${origin}/api/health`, { signal: AbortSignal.timeout(2500) });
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
  if (config.mode === 'remote') {
    backendUrl = config.backendUrl;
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
  await waitForBackend(backendUrl, config.mode === 'local');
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
    }
    const result = await mainWindow.webContents.executeJavaScript(`(async () => ({title: document.title, hasAnalyze: !!document.querySelector('#analyze-form'), hasSaved: !!document.querySelector('#saved-analyses'), historyStatus: (await fetch('/api/analyses')).status}))()`);
    fs.writeFileSync(path.join(dataDir, 'smoke-result.json'), JSON.stringify(result, null, 2));
    if (!result.hasAnalyze || !result.hasSaved || result.historyStatus !== 200) throw new Error('Desktop smoke test failed');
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
      return readConfig();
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
