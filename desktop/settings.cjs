const form = document.querySelector('#settings');
const status = document.querySelector('#status');
window.desktopSettings.get().then(config => {
  form.elements.mode.value = config.mode;
  if (config.cloudOnly) {
    form.elements.mode.value = 'remote';
    form.querySelector('input[value="local"]').disabled = true;
    document.querySelector('#backend-description').textContent = 'This app connects to AWS automatically and creates a private workspace. No login, access key, Python or Docker is required.';
  }
  document.querySelector('#url').value = config.backendUrl;
}).catch(error => { status.textContent = error.message; });
form.addEventListener('submit', async event => {
  event.preventDefault();
  try {
    await window.desktopSettings.save({ mode: form.elements.mode.value, backendUrl: document.querySelector('#url').value });
    status.textContent = 'Saved. Quit and reopen the app to apply the change.';
  } catch (error) { status.textContent = error.message; }
});
