function normalizeConfig(input) {
  if (input.mode !== 'remote') return { mode: 'local', backendUrl: '' };
  const url = new URL(String(input.backendUrl || '').trim());
  if (url.protocol !== 'https:' || url.username || url.password || url.search || url.hash || url.pathname !== '/') {
    throw new Error('Enter an HTTPS backend origin, for example https://api.example.com (no path or credentials).');
  }
  return { mode: 'remote', backendUrl: url.origin };
}
module.exports = { normalizeConfig };
