const fs = require('node:fs');
const path = require('node:path');

function validate(value, origin, installationId) {
  if (value.backendUrl !== origin || value.installation_id !== installationId ||
      !/^[a-f0-9]{32}$/.test(value.workspace_id || '') ||
      !new RegExp(`^xrw_${value.workspace_id}_[A-Za-z0-9_-]{43}$`).test(value.access_token || '')) {
    throw new Error('The saved workspace credentials are invalid. Existing data has been preserved.');
  }
  return value;
}

async function connectWorkspace({origin, dataDir, installationId, safeStorage, fetch}) {
  if (!(await safeStorage.isAsyncEncryptionAvailable())) throw new Error('Secure credential storage is unavailable. Unlock your operating system credential store and reopen the app.');
  if (process.platform === 'linux' && safeStorage.getSelectedStorageBackend?.() === 'basic_text') throw new Error('An operating system secret store is required for workspace credentials.');
  const file = path.join(dataDir, 'workspace-credentials.json');
  const pending = path.join(dataDir, 'workspace-import.json');
  const saved = fs.existsSync(file) ? JSON.parse(fs.readFileSync(file, 'utf8')) : {};
  async function persist(value) {
    saved[origin] = (await safeStorage.encryptStringAsync(JSON.stringify(value))).toString('base64');
    const temp = file + '.tmp';
    fs.writeFileSync(temp, JSON.stringify(saved), {mode: 0o600});
    fs.chmodSync(temp, 0o600);
    fs.renameSync(temp, file);
  }
  let credentials;
  if (fs.existsSync(pending)) {
    credentials = validate(JSON.parse(fs.readFileSync(pending, 'utf8')), origin, installationId);
    await persist(credentials);
    fs.unlinkSync(pending);
  } else if (saved[origin]) {
    const decrypted = await safeStorage.decryptStringAsync(Buffer.from(saved[origin], 'base64'));
    credentials = validate(JSON.parse(decrypted.result), origin, installationId);
    if (decrypted.shouldReEncrypt) await persist(credentials);
  } else {
    const response = await fetch(origin + '/api/workspaces', {method: 'POST', redirect: 'error',
      headers: {'Content-Type': 'application/json'}, body: JSON.stringify({installation_id: installationId}), signal: AbortSignal.timeout(30000)});
    if (!response.ok) throw new Error(response.status === 429 ? 'Workspace setup is temporarily rate limited. Please try again later.' : `Automatic workspace setup is unavailable (HTTP ${response.status}).`);
    credentials = validate({...await response.json(), backendUrl: origin}, origin, installationId);
    await persist(credentials);
  }
  const check = await fetch(origin + '/api/workspace', {redirect: 'error',
    headers: {'Authorization': `Bearer ${credentials.access_token}`}, signal: AbortSignal.timeout(15000)});
  if (!check.ok) throw new Error('This workspace could not be opened. Your saved credentials have been preserved; please retry or contact the demo administrator.');
  return credentials;
}
module.exports = {connectWorkspace};
