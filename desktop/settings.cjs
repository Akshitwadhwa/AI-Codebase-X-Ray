const form = document.querySelector('#settings');
const status = document.querySelector('#status');
window.desktopSettings.get().then(config => {
  form.elements.mode.value = config.mode;
  document.querySelector('#url').value = config.backendUrl;
  document.querySelector('#access-key').value = config.accessKey || '';
}).catch(error => { status.textContent = error.message; });
form.addEventListener('submit', async event => {
  event.preventDefault();
  try {
    await window.desktopSettings.save({ mode: form.elements.mode.value, backendUrl: document.querySelector('#url').value, accessKey: document.querySelector('#access-key').value });
    status.textContent = 'Saved. Quit and reopen the app to apply the change.';
  } catch (error) { status.textContent = error.message; }
});
