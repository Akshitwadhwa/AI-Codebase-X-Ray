(() => {
  const el = id => document.getElementById(id);
  const run = el('feature-run');
  const cancel = el('feature-cancel');
  const status = el('feature-status');
  const list = el('feature-list');
  let analysisId = '', runId = '', timer, available = false, starting = false;
  const active = new Set(['queued', 'cloning', 'discovering', 'testing']);
  const labels = { passed: 'Matching tests passed', partial: 'Some matching tests skipped', failed: 'Matching tests failed', no_matching_tests: 'No matching tests', unsupported: 'Framework unsupported', not_run: 'Not run', skipped: 'Matching tests skipped' };
  async function request(url, method = 'GET') {
    const response = await fetch(url, { method });
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Request failed');
    return data;
  }
  function features(items) {
    list.replaceChildren();
    if (!items.length) list.textContent = 'No feature candidates found in supported source files.';
    for (const feature of items) {
      const item = document.createElement('article');
      item.className = 'evidence';
      const heading = document.createElement('strong');
      heading.textContent = `${feature.name} — ${labels[feature.status] || feature.status}`;
      const evidence = document.createElement('p');
      evidence.className = 'reason';
      evidence.textContent = `${feature.kind}: ${feature.path}:${feature.line}. ` +
        (feature.tests.length ? feature.tests.map(test => `${test.path} (${test.reasons.join('; ')})`).join(', ') : 'Add tests for this candidate.');
      item.append(heading, evidence);
      list.append(item);
    }
  }
  async function refreshWorker() {
    const selected = analysisId;
    try {
      const worker = await request('/api/testing/status');
      if (selected !== analysisId) return;
      available = worker.available;
      run.disabled = !available || !!runId || starting;
      if (!runId) status.textContent = worker.available ? 'Worker ready. Tests run without network access in a disposable container.' : 'Worker unavailable. Start Docker Desktop and build the X-Ray worker image, then refresh.';
    } catch (error) { status.textContent = error.message; run.disabled = true; }
  }
  async function history() {
    const selected = analysisId;
    const jobs = await request(`/api/analyses/${selected}/test-runs`);
    if (selected !== analysisId) return;
    el('feature-history').replaceChildren();
    for (const job of jobs) {
      const button = document.createElement('button');
      button.type = 'button'; button.className = 'hit';
      button.textContent = `${new Date(job.created_at).toLocaleString()} — ${job.status} — ${job.commit_sha?.slice(0, 12) || 'awaiting checkout'}`;
      button.addEventListener('click', () => { clearTimeout(timer); runId = job.id; poll(job.id, selected); });
      el('feature-history').append(button);
    }
  }
  async function poll(id, selected) {
    try {
      const job = await request(`/api/test-runs/${id}`);
      if (selected !== analysisId || id !== runId) return;
      status.textContent = `Run ${job.status}. ${job.commit_sha ? `Tested revision: ${job.commit_sha}.` : 'Resolving repository revision.'} ${job.error || ''}`;
      if (job.features.length) features(job.features);
      el('feature-evidence').textContent = JSON.stringify({ repository: job.repository, commit: job.commit_sha,
        events: job.events, warnings: job.warnings, worker: job.execution?.image_id,
        exit_code: job.execution?.exit_code, report_warning: job.execution?.report_warning }, null, 2) + '\n\n' + (job.execution?.logs || '');
      const running = active.has(job.status);
      cancel.disabled = !running;
      run.disabled = running || !available;
      if (running) timer = setTimeout(() => poll(id, selected), 1500);
      else { runId = ''; await history(); }
    } catch (error) { status.textContent = error.message; runId = ''; cancel.disabled = true; run.disabled = !available; }
  }
  run.addEventListener('click', async () => {
    if (starting || runId) return;
    const selected = analysisId;
    starting = true; run.disabled = true;
    try {
      const job = await request(`/api/analyses/${selected}/test-runs`, 'POST');
      if (selected !== analysisId) return;
      runId = job.id;
      await poll(job.id, selected);
    } catch (error) { status.textContent = error.message; run.disabled = !available; }
    finally { starting = false; }
  });
  cancel.addEventListener('click', async () => {
    try { await request(`/api/test-runs/${runId}/cancel`, 'POST'); status.textContent = 'Cancellation requested. Checkout operations may finish before cancellation takes effect.'; }
    catch (error) { status.textContent = error.message; }
  });
  el('feature-refresh').addEventListener('click', refreshWorker);
  window.FeatureTesting = { async open(id) {
    clearTimeout(timer); analysisId = id; runId = ''; cancel.disabled = true; run.disabled = true;
    list.replaceChildren(); el('feature-evidence').textContent = ''; el('feature-history').replaceChildren();
    status.textContent = 'Discovering feature candidates…';
    if (!id) return;
    try {
      const plan = await request(`/api/analyses/${id}/features`);
      if (id !== analysisId) return;
      features(plan.features);
      await Promise.all([refreshWorker(), history()]);
    } catch (error) { if (id === analysisId) status.textContent = error.message; }
  } };
})();
