function normalizeConfig(input) {
  if (input.mode !== 'remote') return { mode: 'local', backendUrl: '' };
  const url = new URL(String(input.backendUrl || '').trim());
  if (url.protocol !== 'https:' || url.username || url.password || url.search || url.hash || url.pathname !== '/') {
    throw new Error('Enter an HTTPS backend origin, for example https://api.example.com (no path or credentials).');
  }
  const accessKey = String(input.accessKey || '').trim();
  if (accessKey && !/^[A-Za-z0-9_-]{20,200}$/.test(accessKey)) throw new Error('Enter a valid team access key.');
  return { mode: 'remote', backendUrl: url.origin, accessKey };
}
module.exports = { normalizeConfig };
