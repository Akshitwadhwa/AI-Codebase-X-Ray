(() => {
  let client;
  try {
    client = localStorage.getItem('xray-client-id');
    if (!/^[a-f0-9]{32}$/.test(client || '')) {
      client = crypto.randomUUID().replaceAll('-', '');
      localStorage.setItem('xray-client-id', client);
    }
  } catch { client = crypto.randomUUID().replaceAll('-', ''); }
  const originalFetch = window.fetch.bind(window);
  window.fetch = (resource, options = {}) => {
    const url = new URL(resource instanceof Request ? resource.url : resource, location.href);
    if (url.origin === location.origin && url.pathname.startsWith('/api/')) {
      const headers = new Headers(resource instanceof Request ? resource.headers : options.headers);
      headers.set('X-XRay-Client-ID', client);
      return originalFetch(resource, { ...options, headers });
    }
    return originalFetch(resource, options);
  };
  window.XRayCloudReady = fetch('/api/health').then(r => r.json()).then(h => !!h.cloud).catch(() => false);
})();
