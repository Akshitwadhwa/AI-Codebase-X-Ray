(() => {
  const el = id => document.getElementById(id);
  const run = el('feature-run');
  const cancel = el('feature-cancel');
  const status = el('feature-status');
  const list = el('feature-list');
  let analysisId = '', runId = '', timer, available = false, starting = false, shownRun = false, cloudHistory = false;
  const active = new Set(['queued', 'cloning', 'discovering', 'generating', 'starting', 'testing']);
  const labels = { passed: 'Matching tests passed', partial: 'Some matching tests skipped', failed: 'Matching tests failed', no_matching_tests: 'Not covered by this run', unsupported: 'Runtime not supported yet', not_run: 'Not run', skipped: 'Matching tests skipped' };
  async function request(url, method = 'GET') {
    const response = await fetch(url, { method, cache: 'no-store' });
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
      const generated = feature.test_origin === 'generated';
      const label = generated && feature.status === 'passed' ? 'Generated checks passed' : generated && feature.status === 'failed' ? 'Generated checks failed — review assumptions' : labels[feature.status] || feature.status;
      heading.textContent = `${feature.name} — ${label}`;
      const evidence = document.createElement('p');
      evidence.className = 'reason';
      evidence.textContent = `${feature.kind}: ${feature.path}:${feature.line}. ` +
        (feature.tests.length ? feature.tests.map(test => `${test.path} (${test.reasons.join('; ')})`).join(', ') : feature.supported ? 'Automatic generation selects a bounded set of testable modules; this candidate has not been covered yet.' : 'This runtime is not supported yet.');
      if (generated) evidence.textContent += ` Scope: ${feature.test_scope}${feature.tested_functions?.length ? ' (' + feature.tested_functions.join(', ') + ')' : ''}.`;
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
      const cloud = worker.mode === 'cloud' || !!(await window.XRayCloudReady);
      if (selected !== analysisId) return;
      cloudHistory = cloud;
      run.textContent = cloud ? 'Generate & run tests' : 'Run Python tests';
      el('feature-info').textContent = cloud
        ? 'Python, JavaScript and TypeScript unit tests and React component checks are generated automatically, run in a restricted AWS task and saved for review. Component checks render and interact in jsdom with mocked dependencies; they are not browser end-to-end coverage.'
        : 'Run existing Python tests in the local Docker worker. Automatic generation is available in hosted AWS mode.';
      if (!runId && !shownRun) status.textContent = cloud
        ? worker.available ? 'AWS test execution is ready. Python, JavaScript, TypeScript and React component unit tests can be generated and run in a restricted task.'
          : 'AWS test execution is not configured yet. Repository analysis and AI answers are available; Docker Desktop on your Mac is not required.'
        : worker.available ? 'Worker ready. Tests run without network access in a disposable container.'
        : 'Local test worker unavailable. Start Docker Desktop and choose App → Set Up Test Worker, then refresh.';
      return { ...worker, cloud };
    } catch (error) { status.textContent = error.message; run.disabled = true; }
  }
  async function history(selectLatest = false) {
    const selected = analysisId;
    let jobs;
    try { jobs = await request(`/api/analyses/${selected}/test-runs`); }
    catch (error) {
      if (selected === analysisId) el('feature-history').textContent = `Could not load previous test runs: ${error.message}`;
      throw error;
    }
    if (selected !== analysisId) return;
    el('feature-history').replaceChildren();
    if (!jobs.length) el('feature-history').textContent = cloudHistory
      ? 'No saved test runs for this repository yet. Generate & run tests to create the first report.'
      : 'No saved test runs for this scan yet.';
    for (const job of jobs) {
      const button = document.createElement('button');
      button.type = 'button'; button.className = 'hit';
      const scan = job.analysis_id ? ` — scan ${job.analysis_id}${job.analysis_id !== selected ? ' (another scan)' : ''}` : '';
      button.textContent = `${new Date(job.created_at).toLocaleString()} — ${job.status} — ${job.commit_sha?.slice(0, 12) || 'awaiting checkout'}${scan}`;
      button.addEventListener('click', () => { clearTimeout(timer); runId = job.id; poll(job.id, selected); });
      el('feature-history').append(button);
    }
    if (selectLatest && jobs.length && !runId) {
      runId = jobs[0].id;
      await poll(runId, selected);
    }
  }
  async function poll(id, selected) {
    try {
      const job = await request(`/api/test-runs/${id}`);
      if (selected !== analysisId || id !== runId) return;
      shownRun = true;
      const cases = job.execution?.cases || [];
      const counts = cases.length ? `${cases.filter(c => c.outcome === 'passed').length} passed, ${cases.filter(c => c.outcome === 'failed').length} failed, ${cases.filter(c => c.outcome === 'skipped').length} skipped. ` : '';
      const detail = job.status === 'no_tests' ? job.support && job.message || 'This earlier run found no executable tests. Use Generate & run tests to create missing tests automatically.' : job.message || job.error || job.execution?.error || '';
      const preflight = job.status === 'failed' && !job.execution ? 'Tests did not start. ' : '';
      const progress = job.status === 'generating' ? 'Creating source-grounded unit tests with the configured model. ' : '';
      const generated = job.generation?.files?.length ? `${job.generation.files.length} generated test files. ` : '';
      const origin = job.analysis_id && job.analysis_id !== selected ? ` Report from another scan ${job.analysis_id}; results apply to its tested revision.` : '';
      const heading = job.status === 'unsupported' ? 'Tests not submitted — unsupported language/framework.' : `Run ${job.status}.`;
      status.textContent = `${heading}${origin} ${progress}${preflight}${counts}${generated}${detail} ${job.commit_sha ? `Revision: ${job.commit_sha}.` : ''}`;
      if (job.features.length) features(job.features);
      const generatedPanel = el('generated-tests');
      generatedPanel.replaceChildren();
      if (job.generation) {
        const note = document.createElement('p');
        note.textContent = `${job.generation.provider} / ${job.generation.model}: ${job.generation.notice}`;
        generatedPanel.append(note);
        const bundle = document.createElement('button'); bundle.type = 'button'; bundle.textContent = 'Download complete generated suite';
        bundle.addEventListener('click', async () => {
          const response = await fetch(`/api/test-runs/${id}/generated-tests.zip`, {cache:'no-store'});
          if (!response.ok) { status.textContent = 'Could not download the generated suite.'; return; }
          const url = URL.createObjectURL(await response.blob());
          const anchor = document.createElement('a'); anchor.href = url; anchor.download = `xray-tests-${id}.zip`; anchor.click();
          setTimeout(() => URL.revokeObjectURL(url), 1000);
        });
        generatedPanel.append(bundle);
        for (const file of job.generation.files || []) {
          const details = document.createElement('details');
          const summary = document.createElement('summary'); summary.textContent = `${file.path} → ${file.target} (${file.scope})`;
          const assumptions = document.createElement('p'); assumptions.textContent = 'Assumptions: ' + (file.assumptions || []).join('; ');
          const code = document.createElement('pre'); code.className = 'ci-log'; code.textContent = file.code;
          const save = document.createElement('button'); save.type = 'button'; save.textContent = 'Download test file';
          save.addEventListener('click', () => {
            const url = URL.createObjectURL(new Blob([file.code], {type: 'text/plain'}));
            const anchor = document.createElement('a'); anchor.href = url; anchor.download = file.path.split('/').pop(); anchor.click();
            setTimeout(() => URL.revokeObjectURL(url), 1000);
          });
          details.append(summary, assumptions, save, code); generatedPanel.append(details);
        }
        for (const file of job.generation.uncovered || []) {
          const reason = document.createElement('p'); reason.textContent = `Not generated: ${file.target} — ${file.reason}`; generatedPanel.append(reason);
        }
      }
      el('feature-evidence').textContent = JSON.stringify({ repository: job.repository, commit: job.commit_sha,
        events: job.events, warnings: job.warnings, support: job.support, worker: job.execution?.image_id,
        platform: job.platform, task: job.execution?.task_arn, isolation: job.execution?.isolation,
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
    try { await request(`/api/test-runs/${runId}/cancel`, 'POST'); status.textContent = 'Cancellation requested. An in-flight model request or checkout may finish before cancellation takes effect.'; }
    catch (error) { status.textContent = error.message; }
  });
  el('feature-refresh').addEventListener('click', async () => {
    const selected = analysisId;
    const worker = await refreshWorker();
    if (selected !== analysisId || !worker || runId || worker.cloud && !worker.available) return;
    try { await history(!shownRun); }
    catch (error) { if (selected === analysisId) status.textContent = error.message; }
  });
  window.FeatureTesting = { async open(id) {
    clearTimeout(timer); analysisId = id; runId = ''; shownRun = false; cloudHistory = false; cancel.disabled = true; run.disabled = true;
    list.replaceChildren(); el('feature-evidence').textContent = ''; el('feature-history').replaceChildren(); el('generated-tests').replaceChildren();
    status.textContent = 'Discovering feature candidates…';
    if (!id) return;
    try {
      const plan = await request(`/api/analyses/${id}/features`);
      if (id !== analysisId) return;
      features(plan.features);
      const worker = await refreshWorker();
      if (id !== analysisId) return;
      if (worker?.cloud && !worker.available) {
        el('feature-history').textContent = 'Cloud test run history will appear here when AWS test execution is configured.';
      } else if (worker) await history(true);
    } catch (error) { if (id === analysisId) status.textContent = error.message; }
  } };
})();
