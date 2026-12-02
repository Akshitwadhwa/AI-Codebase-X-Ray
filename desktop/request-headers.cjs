function backendHeaders(original, url, backendOrigin, clientId, workspaceToken) {
  const headers = { ...original };
  // A redirect must not forward these private headers to another origin.
  for (const key of Object.keys(headers)) {
    if (['authorization', 'x-xray-client-id', 'x-xray-access-key', 'x-xray-workspace-id'].includes(key.toLowerCase())) delete headers[key];
  }
  if (new URL(url).origin === backendOrigin && new URL(url).pathname.startsWith('/api/')) {
    headers['X-XRay-Client-ID'] = clientId;
    if (workspaceToken) headers.Authorization = `Bearer ${workspaceToken}`;
  }
  return headers;
}
module.exports = { backendHeaders };
