const form = document.querySelector('#analyze-form');
const input = document.querySelector('#repository-url');
const button = document.querySelector('#analyze-button');
const status = document.querySelector('#status');
const results = document.querySelector('#results');
let navigationRequest = 0;
let pendingNavigation;
let questionRequest = 0;
let ciRequest = 0;
let ciAvailabilityMessage = '';

function leaveWorkspace() {
  navigationRequest++;
  pendingNavigation?.abort();
  pendingNavigation = null;
  currentAnalysisId = '';
  selectedSymbolId = '';
  questionRequest++;
  ciRequest++;
  button.disabled = false;
  status.classList.remove('error');
  status.textContent = 'Choose a saved scan or enter a repository URL.';
  window.FeatureTesting?.open('');
  window.CodeSearch?.open('');
}

const escapeHtml = (value) => String(value).replace(/[&<>"']/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#039;' }[char]));

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  const repositoryUrl = input.value.trim();
  window.RepositoryScreens.home({ focus: false });
  const request = ++navigationRequest;
  button.disabled = true;
  status.classList.remove('error');
  status.textContent = 'Downloading and scanning the repository on the server…';
  const controller = new AbortController();
  pendingNavigation = controller;
  const timeout = setTimeout(() => controller.abort(), 45000);
  try {
    let payload;
    const cloud = await window.XRayCloudReady;
    if (request !== navigationRequest) return;
    if (cloud) {
      const response = await fetch('/api/scan-jobs', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ repository_url: repositoryUrl }), signal: controller.signal });
      const job = await response.json();
      if (request !== navigationRequest) return;
      if (!response.ok) throw new Error(job.detail || 'Could not queue the analysis');
      clearTimeout(timeout);
      const deadline = Date.now() + 600000;
      while (true) {
        if (request !== navigationRequest) return;
        if (Date.now() > deadline) throw new Error('The scan is still running. Reopen saved analyses later to find the result.');
        const check = await fetch(`/api/scan-jobs/${job.id}`, { signal: controller.signal });
        const progress = await check.json();
        if (request !== navigationRequest) return;
        if (!check.ok) throw new Error(progress.detail || 'Could not check scan progress');
        status.textContent = `AWS analysis: ${progress.status}…`;
        if (progress.status === 'failed') throw new Error(progress.error);
        if (progress.status === 'completed') {
          const saved = await fetch(`/api/analyses/${progress.analysis_id}`, { signal: controller.signal });
          payload = await saved.json();
          if (!saved.ok) throw new Error(payload.detail || 'Could not open the completed scan');
          break;
        }
        await new Promise(resolve => setTimeout(resolve, 1500));
      }
    } else {
      const response = await fetch('/api/analyze', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ repository_url: repositoryUrl }), signal: controller.signal });
      payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || 'Analysis failed');
    }
    if (request !== navigationRequest) return;
    render(payload);
    if (!savedAnalyses.classList.contains('hidden')) loadSavedAnalyses();
    status.textContent = 'Analysis complete. Temporary repository files have been removed from the server.';
  } catch (error) {
    if (request !== navigationRequest) return;
    status.textContent = error.name === 'AbortError' ? 'Analysis exceeded 45 seconds. Try a smaller public repository.' : error.message;
    status.classList.add('error');
  } finally {
    clearTimeout(timeout);
    if (request === navigationRequest) { button.disabled = false; pendingNavigation = null; }
  }
});

function render(data, { navigation = 'push' } = {}) {
  currentAnalysisId = data.analysis_id || '';
  selectedSymbolId = '';
  questionRequest++;
  ciRequest++;
  document.querySelector('#ci-result').replaceChildren();
  document.querySelector('#ci-result').classList.add('hidden');
  document.querySelector('#ci-status').textContent = ciAvailabilityMessage;
  document.querySelector('#ci-status').classList.remove('error');
  document.querySelector('#ci-button').disabled = !ciAllowed;
  document.querySelector('#ask-answers').replaceChildren();
  document.querySelector('#ask-question').value = '';
  document.querySelector('#impact-body').classList.add('hidden');
  document.querySelector('#file-view').classList.add('hidden');
  input.value = `https://github.com/${data.repository}`;
  document.querySelector('#ci-target').value = input.value;
  document.querySelector('#ci-branch').value = data.default_branch || '';
  const summary = data.summary;
  document.querySelector('#repo-name').textContent = data.repository;
  document.querySelector('#analysis-id').textContent = data.analysis_id ? `Saved analysis · ${data.analysis_id}.json` : '';
  document.querySelector('#primary-language').textContent = summary.primary_language ? `primary: ${summary.primary_language}` : 'primary: n/a';
  document.querySelector('#branch').textContent = `branch: ${data.default_branch}`;
  const metrics = [['files', summary.files], ['folders', summary.folders], ['source files', summary.source_files], ['classes', summary.classes], ['functions', summary.functions], ['imports', summary.imports], ['tests', summary.tests]];
  document.querySelector('#metrics').innerHTML = metrics.map(([label, value]) => `<div class="metric"><div class="metric-value">${value}</div><div class="metric-label">${label}</div></div>`).join('');
  document.querySelector('#file-count').textContent = `${data.files.length} files`;
  document.querySelector('#files').innerHTML = data.files.map((file) => `<div class="file">${escapeHtml(file)}</div>`).join('') || '<p>No supported text files found.</p>';
  document.querySelector('#symbol-count').textContent = `${data.symbols.length} symbols`;
  document.querySelector('#symbols').innerHTML = data.symbols.map((symbol) => `<div class="symbol"><span class="symbol-kind">${escapeHtml(symbol.kind)}</span><span class="symbol-name">${escapeHtml(symbol.name)}</span><span class="symbol-file">${escapeHtml(symbol.file_path)}:${symbol.start_line}</span></div>`).join('') || '<p>No symbols detected.</p>';
  document.querySelector('#relationship-count').textContent = `${data.relationships.length} edges`;
  document.querySelector('#relationship-list').innerHTML = data.relationships.map((item) => `<div class="relationship"><span class="relationship-kind">${escapeHtml(item.kind)}</span><span>${escapeHtml(item.source)}</span><span>→</span><span class="relationship-target">${escapeHtml(item.target)}</span></div>`).join('') || '<p>No relationships detected.</p>';
  document.querySelector('#warnings').textContent = data.warnings.length ? `Warnings: ${data.warnings.join(' ')}` : '';
  results.classList.remove('hidden');
  window.RepositoryScreens.tab('tests');
  window.RepositoryScreens.repository(data.analysis_id, { history: navigation });
  window.FeatureTesting?.open(data.analysis_id);
  window.CodeSearch?.open(data.analysis_id);
  loadActivity(data.analysis_id);
  if (data.analysis_id) prepareImpact(data.analysis_id);
}

const impact = document.querySelector('#impact');
const symbolForm = document.querySelector('#symbol-form');
const symbolQuery = document.querySelector('#symbol-query');
const symbolHits = document.querySelector('#symbol-hits');
const impactBody = document.querySelector('#impact-body');
const openForm = document.querySelector('#open-form');
const openId = document.querySelector('#open-id');
let currentAnalysisId = '';
let selectedSymbolId = '';
const savedAnalyses = document.querySelector('#saved-analyses');
const savedList = document.querySelector('#saved-list');
const savedStatus = document.querySelector('#saved-status');

async function loadSavedAnalyses() {
  savedStatus.textContent = 'Loading saved repositories…';
  savedList.replaceChildren();
  try {
    const response = await fetch('/api/analyses', { cache: 'no-store' });
    const entries = await response.json();
    if (!response.ok) throw new Error(errorDetail(entries, 'Could not load saved repositories'));
    savedStatus.textContent = entries.length ? 'Choose a repository to continue working with its saved scan.' : 'No saved analyses yet. Analyze a repository above to save your first scan.';
    for (const entry of entries) {
      const item = document.createElement('button');
      item.type = 'button';
      item.className = 'saved-repository';
      item.dataset.analysisId = entry.analysis_id;
      item.innerHTML = `<strong>${escapeHtml(entry.repository)}</strong><small>${escapeHtml(entry.default_branch)} · ${escapeHtml(entry.primary_language || 'Unknown language')} · ${escapeHtml(entry.files)} files · ${escapeHtml(entry.analysis_id)}</small>`;
      item.addEventListener('click', async () => {
        item.disabled = true;
        openId.value = entry.analysis_id;
        try { await openSavedAnalysis(entry.analysis_id); }
        finally { item.disabled = false; }
      });
      savedList.append(item);
    }
  } catch (error) {
    savedStatus.textContent = `${error.message}. Use Refresh to try again.`;
  }
}

document.querySelector('#refresh-saved').addEventListener('click', loadSavedAnalyses);

openForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const id = openId.value.trim().toLowerCase();
  if (!id) {
    savedAnalyses.classList.remove('hidden');
    savedAnalyses.scrollIntoView({ behavior: 'smooth', block: 'start' });
    await loadSavedAnalyses();
    return;
  }
  await openSavedAnalysis(id);
});

async function openSavedAnalysis(id, { navigation = 'push' } = {}) {
  window.RepositoryScreens.home({ history: 'none', focus: false });
  const request = ++navigationRequest;
  const controller = new AbortController();
  pendingNavigation = controller;
  status.classList.remove('error');
  status.textContent = 'Loading saved analysis…';
  try {
    const response = await fetch(`/api/analyses/${encodeURIComponent(id)}`, { signal: controller.signal });
    const payload = await response.json();
    if (request !== navigationRequest) return;
    if (!response.ok) throw new Error(payload.detail || 'Analysis was not found');
    render(payload, { navigation });
    input.value = `https://github.com/${payload.repository}`;
    status.textContent = `Opened ${payload.repository} from saved analysis ${id}.`;
  } catch (error) {
    if (request !== navigationRequest) return;
    window.RepositoryScreens.home({ history: 'replace', focus: false });
    status.textContent = error.message;
    status.classList.add('error');
  } finally {
    if (request === navigationRequest) pendingNavigation = null;
  }
}

function prepareImpact(analysisId) {
  currentAnalysisId = analysisId;
  impact.classList.remove('hidden');
  document.querySelector('#ask').classList.remove('hidden');
  loadProviders();
  symbolQuery.value = '';
  symbolHits.innerHTML = '<p class="reason">Search for a function, class or method to review its impact.</p>';
}

async function loadProviders() {
  const id = currentAnalysisId;
  const response = await fetch('/api/providers');
  const providers = await response.json();
  if (id !== currentAnalysisId) return;
  const primary = document.querySelector('#ask-provider');
  const compare = document.querySelector('#ask-compare');
  const configured = providers.filter((item) => item.configured);
  primary.innerHTML = configured.map((item) => `<option value="${escapeHtml(item.id)}">${escapeHtml(item.label)}</option>`).join('');
  compare.innerHTML = `<option value="">No comparison</option><option value="without-rag">Without RAG</option>` + configured.map((item) => `<option value="${escapeHtml(item.id)}">${escapeHtml(item.label)}</option>`).join('');
}

document.querySelector('#ask-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const question = document.querySelector('#ask-question').value.trim();
  if (!currentAnalysisId || !question) return;
  const id = currentAnalysisId;
  const request = ++questionRequest;
  const answers = document.querySelector('#ask-answers');
  answers.innerHTML = '<p class="reason">Reading the saved scan…</p>';
  status.classList.remove('error');
  try {
    const compare = document.querySelector('#ask-compare').value;
    const response = await fetch(`/api/analyses/${id}/ask`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, provider: document.querySelector('#ask-provider').value, compare_with: compare || null }),
    });
    const payload = await response.json();
    if (id !== currentAnalysisId || request !== questionRequest) return;
    if (!response.ok) throw new Error(payload.detail || 'The question failed');
    answers.innerHTML = payload.answers.map(renderAnswer).join('');
    if (payload.search_mode) {
      const evidence = document.createElement('p'); evidence.className = 'reason';
      evidence.textContent = `Grounded retrieval: ${payload.search_mode === 'semantic' ? 'semantic' : 'keyword/hash baseline'} · ${payload.embedding} · ${payload.retrieved_chunks} chunks. The Without RAG answer receives no retrieved context.`;
      answers.prepend(evidence);
    }
    loadActivity(id);
  } catch (error) {
    if (id !== currentAnalysisId || request !== questionRequest) return;
    answers.innerHTML = '';
    status.textContent = error.message;
    status.classList.add('error');
  }
});

function renderAnswer(answer) {
  const citations = answer.citations.length
    ? answer.citations.map((item) => `<div class="evidence">${escapeHtml(item.path)}${item.line ? `:${item.line}` : ''}</div>`).join('')
    : '<p class="reason">No file citation.</p>';
  const mode = answer.mode === 'baseline' ? 'without RAG' : 'with RAG';
  return `<article class="panel answer"><div class="panel-title"><h3>${escapeHtml(answer.provider)}</h3><span>${escapeHtml(mode)}${answer.refused ? ' · not in this scan' : ''}</span></div><p>${escapeHtml(answer.answer)}</p><div class="stack"><h4>Citations</h4>${citations}</div></article>`;
}

let activityPanel;
async function loadActivity(id) {
  if (!id) return;
  if (!activityPanel) {
    activityPanel = document.createElement('section');
    activityPanel.className = 'panel relationships';
    activityPanel.innerHTML = '<h3>Repository activity on this device</h3><p class="reason">Saved questions, answers, and searches across this repository’s scans. This device identifier is not an authenticated user account.</p><div class="activity-list"></div>';
    document.querySelector('#repository-activity').append(activityPanel);
  }
  const list = activityPanel.querySelector('.activity-list');
  try {
    const response = await fetch(`/api/analyses/${id}/history`);
    const events = await response.json();
    if (!response.ok) throw new Error(events.detail || 'Could not load history');
    if (id !== currentAnalysisId) return;
    list.replaceChildren();
    if (!events.length) list.textContent = 'No saved questions or searches for this repository yet.';
    for (const event of events) {
      const details = document.createElement('details');
      details.className = 'evidence';
      const summary = document.createElement('summary');
      summary.textContent = `${new Date(event.at).toLocaleString()} — ${event.kind}: ${event.payload.question || event.payload.query || event.payload.symbol_id || 'Repository analysis'}`;
      const content = document.createElement('div');
      if (event.kind === 'question') {
        content.innerHTML = event.payload.answers.map(renderAnswer).join('');
        const reuse = document.createElement('button');
        reuse.type = 'button'; reuse.className = 'hit'; reuse.textContent = 'Use this question again';
        reuse.onclick = () => { document.querySelector('#ask-question').value = event.payload.question; document.querySelector('#ask').scrollIntoView({ behavior: 'smooth' }); };
        content.append(reuse);
      } else content.textContent = JSON.stringify(event.payload);
      details.append(summary, content); list.append(details);
    }
  } catch (error) { if (id === currentAnalysisId) list.textContent = error.message; }
}

symbolForm.addEventListener('submit', (event) => {
  event.preventDefault();
  searchSymbols(symbolQuery.value.trim(), true);
});

document.querySelector('#depth-2').addEventListener('change', () => {
  if (selectedSymbolId) selectSymbol(selectedSymbolId);
});

document.querySelector('#architecture-button').addEventListener('click', async () => {
  if (!currentAnalysisId) return;
  const id = currentAnalysisId;
  const response = await fetch(`/api/analyses/${id}/graph?view=architecture`);
  const graph = await response.json();
  if (id !== currentAnalysisId) return;
  if (!response.ok) return;
  document.querySelector('#graph-note').textContent = graph.truncated ? `${graph.nodes.length} nodes · truncated` : `${graph.nodes.length} nodes`;
  const container = document.querySelector('#flow');
  const draw = () => { if (id === currentAnalysisId) window.XRayGraph.mountGraph(container, graph, selectSymbol, loadFile); };
  if (window.XRayGraph) draw();
  else document.addEventListener('xray-graph', draw, { once: true });
});

async function searchSymbols(query, selectFirst) {
  symbolHits.innerHTML = '';
  if (!currentAnalysisId || !query) return;
  const id = currentAnalysisId;
  const response = await fetch(`/api/analyses/${id}/symbols?q=${encodeURIComponent(query)}`);
  const matches = await response.json();
  if (id !== currentAnalysisId || query !== symbolQuery.value.trim()) return;
  if (!response.ok) {
    symbolHits.innerHTML = `<p>${escapeHtml(matches.detail || 'Symbol search failed')}</p>`;
    return;
  }
  if (!matches.length) {
    symbolHits.innerHTML = '<p>No symbol matches that name.</p>';
    return;
  }
  symbolHits.innerHTML = matches.map((symbol) => `<button type="button" class="hit" data-symbol="${escapeHtml(symbol.symbol_id)}">${escapeHtml(symbol.kind)} ${escapeHtml(symbol.parent ? `${symbol.parent}.` : '')}${escapeHtml(symbol.name)} · ${escapeHtml(symbol.file_path)}:${symbol.start_line}</button>`).join('');
  symbolHits.querySelectorAll('.hit').forEach((button) => button.addEventListener('click', () => selectSymbol(button.dataset.symbol)));
  if (selectFirst) selectSymbol(matches.find((symbol) => symbol.parent)?.symbol_id || matches[0].symbol_id);
}

function selectSymbol(symbolId) {
  const id = currentAnalysisId;
  loadImpact(symbolId).catch((error) => {
    if (id !== currentAnalysisId || symbolId !== selectedSymbolId) return;
    status.textContent = error.message;
    status.classList.add('error');
  });
}

function evidenceList(items, empty) {
  if (!items.length) return `<p class="reason">${empty}</p>`;
  return items.map((item) => `<div class="evidence"><b>${escapeHtml(item.name)}</b> ${escapeHtml(item.file_path || '')}${item.line ? `:${item.line}` : ''} · ${escapeHtml(item.reason)}${item.confidence && item.confidence !== 'file' ? ` · ${escapeHtml(item.confidence)}` : ''}${item.depth > 1 ? ' · depth 2' : ''}${item.raw && item.raw !== item.name ? `<div class="reason">${escapeHtml(item.raw)}</div>` : ''}</div>`).join('');
}

async function loadImpact(symbolId) {
  const id = currentAnalysisId;
  selectedSymbolId = symbolId;
  status.classList.remove('error');
  document.querySelector('#file-view').classList.add('hidden');
  symbolHits.querySelectorAll('.hit').forEach((button) => button.classList.toggle('active', button.dataset.symbol === symbolId));
  const depth = document.querySelector('#depth-2').checked ? 2 : 1;
  const encoded = symbolId.split('/').map(encodeURIComponent).join('/');
  const response = await fetch(`/api/analyses/${id}/impact/${encoded}?depth=${depth}`);
  const report = await response.json();
  if (id !== currentAnalysisId || selectedSymbolId !== symbolId) return;
  if (!response.ok) throw new Error(report.detail || 'Impact failed');
  const symbol = report.symbol;
  document.querySelector('#impact-summary').innerHTML = `<div class="panel-title"><h3>${escapeHtml(symbol.parent ? `${symbol.parent}.` : '')}${escapeHtml(symbol.name)}</h3><span>${escapeHtml(symbol.kind)}</span></div><p class="impact-meta">${escapeHtml(symbol.file_path)}:${symbol.start_line}-${symbol.end_line}</p><div id="symbol-rag"><p class="reason">Reading this function with RAG…</p></div><pre class="snippet">${escapeHtml(symbol.snippet || 'No snippet stored for this symbol.')}</pre><div class="stack"><h4>Callers</h4>${evidenceList(report.callers, 'No resolved callers.')}<h4>Callees</h4>${evidenceList(report.callees, 'No resolved callees.')}<h4>Bases</h4>${evidenceList(report.bases, 'No resolved base class.')}</div>`;
  explainSymbol(symbolId);
  const flags = report.risk.length ? report.risk.map((flag) => `<div class="flag"><code>${escapeHtml(flag.code)}</code> ${escapeHtml(flag.message)}</div>`).join('') : '<p class="reason">No risk flags for this symbol.</p>';
  const reviews = report.review_files.map((file) => `<button type="button" class="hit" data-path="${escapeHtml(file.path)}">${escapeHtml(file.path)}<div class="reason">${escapeHtml(file.reasons.join(' · '))}</div></button>`).join('');
  document.querySelector('#impact-side').innerHTML = `<div class="panel-title"><h3>Review</h3><span>${report.review_files.length} files</span></div><div class="stack"><h4>Risk</h4>${flags}<h4>Imports</h4>${evidenceList(report.imports, 'No resolved imports.')}<h4>Tests</h4>${evidenceList(report.tests, 'No test evidence.')}<h4>Files to review</h4>${reviews || '<p class="reason">None.</p>'}<h4>Unresolved</h4>${evidenceList(report.unresolved, 'No unbound project calls.')}</div>`;
  document.querySelector('#impact-side').querySelectorAll('[data-path]').forEach((button) => button.addEventListener('click', () => loadFile(button.dataset.path)));
  impactBody.classList.remove('hidden');
  const graphResponse = await fetch(`/api/analyses/${id}/graph?view=neighborhood&symbol_id=${encodeURIComponent(symbolId)}&depth=${depth}`);
  const graph = await graphResponse.json();
  if (id !== currentAnalysisId || selectedSymbolId !== symbolId) return;
  document.querySelector('#graph-note').textContent = graphResponse.ok ? `${graph.nodes.length} nodes` : 'Map unavailable';
  const container = document.querySelector('#flow');
  const draw = () => { if (id === currentAnalysisId && selectedSymbolId === symbolId) window.XRayGraph.mountGraph(container, graph, selectSymbol, loadFile); };
  if (window.XRayGraph) draw();
  else document.addEventListener('xray-graph', draw, { once: true });
}

async function explainSymbol(symbolId) {
  const id = currentAnalysisId;
  const panel = document.querySelector('#symbol-rag');
  const provider = document.querySelector('#ask-provider').value || 'offline';
  try {
    const response = await fetch(`/api/analyses/${id}/explain`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ symbol_id: symbolId, provider }),
    });
    const answer = await response.json();
    if (!response.ok) throw new Error(answer.detail || 'RAG explanation failed');
    if (id !== currentAnalysisId || selectedSymbolId !== symbolId) return;
    const citations = answer.citations.length
      ? answer.citations.map((item) => `<div class="evidence">${escapeHtml(item.path)}${item.line ? `:${item.line}` : ''}</div>`).join('')
      : '<p class="reason">No file citation.</p>';
    panel.innerHTML = `<div class="stack"><h4>RAG · ${escapeHtml(answer.provider)}</h4><p class="symbol-reply">${escapeHtml(answer.answer)}</p><h4>Citations</h4>${citations}</div>`;
  } catch (error) {
    if (id === currentAnalysisId && selectedSymbolId === symbolId) panel.innerHTML = `<p class="reason">${escapeHtml(error.message)}</p>`;
  }
}

async function loadFile(path) {
  const id = currentAnalysisId;
  const response = await fetch(`/api/analyses/${id}/file?path=${encodeURIComponent(path)}`);
  const payload = await response.json();
  if (id !== currentAnalysisId) return;
  const panel = document.querySelector('#file-view');
  if (!response.ok) {
    panel.innerHTML = `<p>${escapeHtml(payload.detail || 'File was not found')}</p>`;
    return;
  }
  const symbols = payload.symbols.map((symbol) => `<button type="button" class="hit" data-symbol="${escapeHtml(symbol.symbol_id)}">${escapeHtml(symbol.kind)} ${escapeHtml(symbol.name)} · line ${symbol.start_line}</button>`).join('');
  panel.innerHTML = `<div class="panel-title"><h3>${escapeHtml(payload.path)}</h3><span>${payload.is_test ? 'test file' : `${payload.symbols.length} symbols`}</span></div><div class="stack"><h4>Symbols</h4>${symbols || '<p class="reason">No symbols in this file.</p>'}<h4>Imports</h4>${evidenceList(payload.imports, 'None.')}<h4>Imported by</h4>${evidenceList(payload.imported_by, 'None.')}<h4>Tests</h4>${evidenceList(payload.tests, 'None.')}</div>`;
  panel.classList.remove('hidden');
  panel.querySelectorAll('[data-symbol]').forEach((button) => button.addEventListener('click', () => selectSymbol(button.dataset.symbol)));
}

const ciForm = document.querySelector('#ci-form');
const ciButton = document.querySelector('#ci-button');
const ciStatus = document.querySelector('#ci-status');
const ciResult = document.querySelector('#ci-result');
let ciAllowed = false;

fetch('/api/health').then(response => response.json()).then(health => {
  ciAllowed = !health.desktop && !health.cloud;
  document.querySelector('#ci-fields').disabled = !ciAllowed;
  if (ciAllowed) return;
  ciButton.disabled = true;
  ciAvailabilityMessage = health.cloud
    ? 'Use the feature-testing panel for AWS test runs and worker status. This combined pull-request check is not available in hosted mode.'
    : 'Use the feature-testing panel for restricted Docker tests on this Mac.';
  ciStatus.textContent = ciAvailabilityMessage;
}).catch(() => {});

ciForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (!ciAllowed || ciButton.disabled) return;
  const id = currentAnalysisId;
  const request = ++ciRequest;
  ciButton.disabled = true;
  ciResult.classList.add('hidden');
  ciStatus.classList.remove('error');
  ciStatus.textContent = 'Cloning that ref and running pytest on the server…';
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 180000);
  try {
    const response = await fetch('/api/git/check', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        target: document.querySelector('#ci-target').value.trim(),
        branch: document.querySelector('#ci-branch').value.trim() || null,
        base: document.querySelector('#ci-base').value.trim() || null,
      }),
      signal: controller.signal,
    });
    const payload = await response.json();
    if (id !== currentAnalysisId || request !== ciRequest) return;
    if (!response.ok) throw new Error(errorDetail(payload, 'The check failed'));
    ciResult.innerHTML = renderCheck(payload);
    ciResult.classList.remove('hidden');
    ciStatus.textContent = `pytest finished with exit code ${payload.pytest.exit_code}. The checkout was removed.`;
  } catch (error) {
    if (id !== currentAnalysisId || request !== ciRequest) return;
    ciStatus.textContent = error.name === 'AbortError' ? 'The check exceeded 3 minutes.' : error.message;
    ciStatus.classList.add('error');
  } finally {
    clearTimeout(timeout);
    if (request === ciRequest) ciButton.disabled = !ciAllowed;
  }
});

function errorDetail(payload, fallback) {
  return payload && typeof payload.detail === 'string' ? payload.detail : fallback;
}

function renderCheck(payload) {
  const pytest = payload.pytest;
  const outcomeClass = pytest.exit_code === 0 ? 'ci-pass' : 'ci-fail';
  const pull = payload.pull_request;
  const heading = pull
    ? `<p class="impact-meta"><a href="${escapeHtml(pull.html_url)}" target="_blank" rel="noreferrer">PR #${pull.number}</a> · ${escapeHtml(pull.title)} · ${escapeHtml(pull.head_ref)} → ${escapeHtml(pull.base_ref)} · ${escapeHtml(pull.state)} · ${escapeHtml(pull.author)}</p>`
    : `<p class="impact-meta">${escapeHtml(payload.ref)} → ${escapeHtml(payload.base)}</p>`;
  const diffMeta = `${payload.diff.total_commits} commits · ${escapeHtml(payload.diff.status)} · ahead ${payload.diff.ahead_by} · behind ${payload.diff.behind_by}`;
  const files = payload.diff.files.length
    ? payload.diff.files.map((file) => `<div class="evidence">${escapeHtml(file.status)} ${escapeHtml(file.path)} <span class="reason">+${file.additions} −${file.deletions}</span></div>`).join('')
    : '<p class="reason">No file changes.</p>';
  const ci = !payload.ci.available
    ? '<p class="reason">GitHub did not provide CI runs for this ref.</p>'
    : (payload.ci.runs.length
      ? payload.ci.runs.map((run) => {
          const link = run.html_url ? ` · <a href="${escapeHtml(run.html_url)}" target="_blank" rel="noreferrer">run</a>` : '';
          return `<div class="evidence">${escapeHtml(run.name)} · ${escapeHtml(run.status || 'unknown')}${run.conclusion ? ` · ${escapeHtml(run.conclusion)}` : ''} · ${escapeHtml(run.source)}${link}</div>`;
        }).join('')
      : '<p class="reason">GitHub reported no CI runs for this ref.</p>');
  const contents = payload.files.map((file) => `<h4>${escapeHtml(file.path)} @ ${escapeHtml(file.ref.slice(0, 12))}</h4><pre class="snippet">${escapeHtml(file.content)}</pre>`).join('');
  const warnings = payload.warnings.length ? `<p class="warnings">${escapeHtml(payload.warnings.join(' '))}</p>` : '';
  return `<article class="panel"><div class="panel-title"><h3>${escapeHtml(payload.repository)}</h3><span class="${outcomeClass}">pytest exit ${pytest.exit_code}</span></div>${heading}<p class="reason">${diffMeta} · ${escapeHtml(payload.head_sha.slice(0, 12))}</p><div class="stack"><h4>Diff</h4>${files}<h4>GitHub CI</h4>${ci}<h4>pytest · ${escapeHtml(pytest.repository)} @ ${escapeHtml(pytest.ref)}</h4><p class="reason">${escapeHtml(pytest.command)}</p><p class="reason">stdout</p><pre class="ci-log">${escapeHtml(pytest.stdout || '(no stdout)')}</pre><p class="reason">stderr</p><pre class="ci-log">${escapeHtml(pytest.stderr || '(no stderr)')}</pre>${contents}</div>${warnings}</article>`;
}

window.RepositoryScreens.start(id => openSavedAnalysis(id, { navigation: 'none' }), leaveWorkspace);
loadSavedAnalyses();
