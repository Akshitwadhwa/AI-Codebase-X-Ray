(() => {
  const el = id => document.getElementById(id);
  let analysisId = '', revision = 0, pending;
  el('code-search-form').addEventListener('submit', async event => {
    event.preventDefault();
    const query = el('code-search-query').value.trim();
    if (!analysisId || !query) return;
    pending?.abort();
    const controller = pending = new AbortController();
    const selected = analysisId, request = ++revision;
    const button = el('code-search-button'), status = el('code-search-status');
    button.disabled = true;
    status.classList.remove('error');
    status.textContent = 'Searching the saved source. The first search may need to rebuild its embedding index…';
    el('code-search-results').replaceChildren();
    try {
      const response = await fetch(`/api/analyses/${selected}/retrieve`, {
        method: 'POST', signal: controller.signal,
        headers: {'Content-Type': 'application/json'}, body: JSON.stringify({question: query, k: 8})
      });
      const data = await response.json();
      if (selected !== analysisId || request !== revision) return;
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Search could not complete');
      const mode = data.search_mode === 'semantic' ? 'Semantic' : 'Keyword/hash baseline';
      status.textContent = `${mode} · ${data.embedding} · ${data.strategy || 'lexical'} · ${data.chunks.length} results. Similarity scores are not confidence probabilities.`;
      if (!data.chunks.length) {
        el('code-search-results').textContent = 'No matching evidence met the retrieval threshold. Try another description.';
      }
      for (const chunk of data.chunks) {
        const result = document.createElement('article'); result.className = 'evidence';
        const title = document.createElement('strong'); title.textContent = `${chunk.path}:${chunk.start_line}–${chunk.end_line}`;
        const meta = document.createElement('p'); meta.className = 'reason';
        meta.textContent = `${chunk.kind} · vector similarity ${chunk.score.toFixed(3)} · matched via ${(chunk.match_source || []).join(' + ') || mode}`;
        const code = document.createElement('pre'); code.className = 'snippet'; code.textContent = chunk.text;
        result.append(title, meta, code); el('code-search-results').append(result);
      }
    } catch (error) {
      if (selected !== analysisId || request !== revision) return;
      status.textContent = error.message; status.classList.add('error');
    } finally {
      if (selected === analysisId && request === revision) { button.disabled = false; pending = null; }
    }
  });
  window.CodeSearch = { open(id) {
    pending?.abort(); pending = null; revision++; analysisId = id || '';
    el('code-search-query').value = '';
    el('code-search-results').replaceChildren();
    el('code-search-status').textContent = '';
    el('code-search-status').classList.remove('error');
    el('code-search-button').disabled = !analysisId;
  } };
})();
