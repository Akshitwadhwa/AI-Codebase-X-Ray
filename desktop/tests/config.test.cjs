const { test } = require('node:test');
const assert = require('node:assert/strict');
const { normalizeConfig } = require('../config.cjs');
test('local mode has no remote URL', () => {
  assert.deepEqual(normalizeConfig({mode:'local'}), {mode:'local',backendUrl:''});
});
test('hosted mode accepts an HTTPS origin', () => {
  assert.equal(normalizeConfig({mode:'remote',backendUrl:'https://api.example.com/'}).backendUrl,'https://api.example.com');
});
test('rejects unsafe or ambiguous hosted URLs', () => {
  for (const url of ['http://example.com', 'file:///tmp/a', 'https://user:secret@example.com', 'https://example.com/path', 'https://example.com/?token=a', '']) {
    assert.throws(() => normalizeConfig({mode:'remote',backendUrl:url}));
  }
});
