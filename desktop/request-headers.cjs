function backendHeaders(original, url, backendOrigin, clientId, accessKey) {
  const headers = { ...original };
  // A redirect must not forward these private headers to another origin.
  for (const key of Object.keys(headers)) {
    if (['x-xray-client-id', 'x-xray-access-key'].includes(key.toLowerCase())) delete headers[key];
  }
  if (new URL(url).origin === backendOrigin) {
    headers['X-XRay-Client-ID'] = clientId;
    if (accessKey) headers['X-XRay-Access-Key'] = accessKey;
  }
  return headers;
}
module.exports = { backendHeaders };
