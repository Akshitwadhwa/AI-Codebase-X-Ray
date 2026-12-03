const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.resolve(__dirname, '../../frontend/feature-testing.js'), 'utf8');

async function openPanel(cloud, available = false, savedJob = null, historyError = '') {
  const elements = new Map();
  const requests = [];
  const node = () => ({ disabled: false, textContent: '', handlers: {}, children: [],
    addEventListener(event, callback) { this.handlers[event] = callback; },
    replaceChildren(...items) { this.children = items; }, append(...items) { this.children.push(...items); } });
  const document = { createElement: node, getElementById(id) {
    if (!elements.has(id)) elements.set(id, node());
    return elements.get(id);
  } };
  const window = { XRayCloudReady: Promise.resolve(cloud) };
  vm.runInNewContext(source, { document, window, clearTimeout() {}, setTimeout() {},
    async fetch(url) {
      requests.push(url);
      if (historyError && url.endsWith('/test-runs')) return {ok: false, json: async () => ({detail: historyError})};
      const data = savedJob && url === `/api/test-runs/${savedJob.id}` ? savedJob
        : url.endsWith('/features') ? { features: [] }
        : url === '/api/testing/status' ? { available }
        : savedJob && url.endsWith('/test-runs') ? [savedJob]
        : [];
      // Cloud history is deliberately unavailable; it must not overwrite status.
      return { ok: !(cloud && !available && url.endsWith('/test-runs')), json: async () => data };
    } });
  await window.FeatureTesting.open('abcdef123456');
  return { elements, requests };
}

test('cloud panel explains unavailable AWS tests and skips unsupported history', async () => {
  const { elements, requests } = await openPanel(true);
  assert.match(elements.get('feature-status').textContent, /^AWS test execution is not configured yet/);
  assert.doesNotMatch(elements.get('feature-status').textContent, /Start Docker/);
  assert.equal(elements.get('feature-run').disabled, true);
  assert.equal(requests.some(url => url.endsWith('/test-runs')), false);
});

test('opening history shows the latest failure and worker refresh preserves it', async () => {
  const job = { id: 'latest', status: 'failed', features: [], error: 'File exceeds the worker limit: data.csv', commit_sha: 'abc' };
  const { elements, requests } = await openPanel(true, true, job);
  const before = elements.get('feature-status').textContent;
  assert.match(before, /Tests did not start/);
  assert.match(before, /data.csv/);
  assert.equal(requests.filter(url => url === '/api/test-runs/latest').length, 1);
  await elements.get('feature-refresh').handlers.click();
  assert.equal(elements.get('feature-status').textContent, before);
});

test('older no-test runs direct users to automatic generation without claiming success', async () => {
  const job = { id: 'empty', status: 'no_tests', features: [], message: 'No Python tests found. Add tests, then run again.' };
  const { elements } = await openPanel(true, true, job);
  assert.match(elements.get('feature-status').textContent, /Generate & run tests/);
  assert.doesNotMatch(elements.get('feature-status').textContent, /passed/);
});

test('configured cloud tests enable the run button and load durable history', async () => {
  const { elements, requests } = await openPanel(true, true);
  assert.match(elements.get('feature-status').textContent, /^AWS test execution is ready/);
  assert.equal(elements.get('feature-run').disabled, false);
  assert.equal(requests.some(url => url.endsWith('/test-runs')), true);
  assert.match(elements.get('feature-history').textContent, /No saved test runs for this repository yet/);
});

test('reports from another scan name their origin and retain the tested revision', async () => {
  const job = {id: 'older', analysis_id: '111111111111', status: 'review_required', features: [],
    commit_sha: 'a'.repeat(40), created_at: '2026-12-01T00:00:00Z', execution: {cases: [{outcome: 'failed'}]}};
  const {elements} = await openPanel(true, true, job);
  assert.match(elements.get('feature-status').textContent, /Report from another scan 111111111111/);
  assert.match(elements.get('feature-status').textContent, /results apply to its tested revision/);
  assert.match(elements.get('feature-status').textContent, /1 failed/);
  assert.match(elements.get('feature-history').children[0].textContent, /111111111111 \(another scan\)/);
});

test('history loading errors appear in the history area instead of an empty list', async () => {
  const {elements} = await openPanel(true, true, null, 'History temporarily unavailable');
  assert.match(elements.get('feature-history').textContent, /Could not load previous test runs: History temporarily unavailable/);
});

test('generated failed checks retain review status, assumptions and literal code', async () => {
  const code = '<script>untrusted test source</script>';
  const job = { id: 'generated', status: 'review_required', features: [], message: 'Review inferred assumptions',
    execution: { exit_code: 1, cases: [{outcome:'passed'}, {outcome:'failed'}] },
    generation: {provider:'openai', model:'fixture', notice:'Inferred unit checks',
      files:[{path:'__xray_generated__/unit.test.cjs', target:'api/handler.js', scope:'module',
        code, assumptions:['Source-inferred response']}]} };
  const { elements } = await openPanel(true, true, job);
  assert.match(elements.get('feature-status').textContent, /^Run review_required/);
  assert.match(elements.get('feature-status').textContent, /1 passed, 1 failed/);
  assert.match(elements.get('feature-status').textContent, /1 generated test files/);
  assert.equal(elements.get('feature-run').textContent, 'Generate & run tests');
  assert.equal(elements.get('feature-run').disabled, false);
  const details = elements.get('generated-tests').children[2];
  assert.match(details.children[1].textContent, /Source-inferred response/);
  assert.equal(details.children[3].textContent, code);
});

test('local panel retains Docker setup guidance and local run history', async () => {
  const { elements, requests } = await openPanel(false);
  assert.match(elements.get('feature-status').textContent, /Start Docker Desktop/);
  assert.equal(elements.get('feature-run').disabled, true);
  assert.equal(requests.some(url => url.endsWith('/test-runs')), true);
});

test('unsupported language reports that no tests were submitted without showing a repository failure', async () => {
  const job={id:'unsupported',status:'unsupported',features:[],support:{languages:['Go']},
    message:'Tests not submitted: Go is not supported. No tests were executed.'};
  const {elements}=await openPanel(true,true,job);
  assert.match(elements.get('feature-status').textContent,/Tests not submitted — unsupported language\/framework/);
  assert.match(elements.get('feature-status').textContent,/Go/);
  assert.match(elements.get('feature-status').textContent,/No tests were executed/);
  assert.doesNotMatch(elements.get('feature-status').textContent,/Run failed/);
  assert.equal(elements.get('feature-run').disabled,false);
});
