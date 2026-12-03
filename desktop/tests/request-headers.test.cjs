const { test } = require('node:test');
const assert = require('node:assert/strict');
const { backendHeaders } = require('../request-headers.cjs');

test('backend requests use trusted device and access values', () => {
  const headers = backendHeaders({ 'x-xray-access-key': 'old', Accept: 'application/json' },
    'https://api.example.com/api/analyses', 'https://api.example.com', 'device', 'team-key');
  assert.equal(headers.Authorization, 'Bearer team-key');
  assert.equal(headers['X-XRay-Access-Key'], undefined);
  assert.equal(headers['X-XRay-Client-ID'], 'device');
  assert.equal(headers.Accept, 'application/json');
  assert.equal(headers['x-xray-access-key'], undefined);
});

test('redirects and external assets never receive backend credentials', () => {
  for (const url of ['https://cdn.example.com/script.js', 'https://api.example.com.evil.test/', 'https://api.example.com:8443/']) {
    const headers = backendHeaders({ 'Authorization': 'Bearer stolen', 'X-XRAY-ACCESS-KEY': 'team-key', 'x-xray-client-id': 'device' },
      url, 'https://api.example.com', 'device', 'team-key');
    assert.deepEqual(headers, {});
  }
});
