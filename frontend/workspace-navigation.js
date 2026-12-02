(() => {
  const byId = id => document.getElementById(id);
  let onOpen = () => {}, onHome = () => {}, appliedHash;

  function remember(hash, mode) {
    if (mode !== 'none' && location.hash !== hash) {
      history[mode === 'replace' ? 'replaceState' : 'pushState'](null, '', hash);
    }
    appliedHash = location.hash;
  }
  function home({ history: mode = 'push', focus = true } = {}) {
    remember('#/', mode);
    byId('home-entry-slot').append(byId('repository-entry'));
    byId('home-status-slot').append(byId('status'));
    byId('home-screen').classList.remove('hidden');
    byId('workspace').classList.add('hidden');
    document.title = 'AI Codebase X-Ray';
    onHome();
    window.scrollTo({ top: 0 });
    if (focus) byId('home-heading').focus({ preventScroll: true });
  }
  function repository(id, { history: mode = 'push' } = {}) {
    remember(`#/analysis/${id}`, mode);
    byId('workspace-entry-slot').append(byId('repository-entry'));
    byId('workspace-status-slot').append(byId('status'));
    byId('home-screen').classList.add('hidden');
    byId('workspace').classList.remove('hidden');
    document.title = `${byId('repo-name').textContent} · X-Ray`;
    window.scrollTo({ top: 0 });
    byId('repo-name').focus({ preventScroll: true });
  }
  function tab(name, focus = false) {
    const tests = name === 'tests';
    for (const [id, selected] of [['tests-tab', tests], ['pr-tab', !tests]]) {
      const button = byId(id);
      button.setAttribute('aria-selected', String(selected));
      button.classList.toggle('ghost', !selected);
      button.tabIndex = selected ? 0 : -1;
      if (selected && focus) button.focus();
    }
    byId('tests-tab-panel').classList.toggle('hidden', !tests);
    byId('ci-check').classList.toggle('hidden', tests);
  }
  function route() {
    if (appliedHash === location.hash) return;
    appliedHash = location.hash;
    const match = /^#\/analysis\/([a-f0-9]{12})$/i.exec(location.hash);
    if (match) onOpen(match[1].toLowerCase());
    else home({ history: 'replace', focus: false });
  }
  byId('back-to-repositories').addEventListener('click', () => home());
  for (const [id, name] of [['tests-tab', 'tests'], ['pr-tab', 'pr']]) {
    byId(id).addEventListener('click', () => tab(name));
    byId(id).addEventListener('keydown', event => {
      if (['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) {
        event.preventDefault();
        tab(event.key === 'Home' ? 'tests' : event.key === 'End' ? 'pr' : name === 'tests' ? 'pr' : 'tests', true);
      }
    });
  }
  document.querySelectorAll('[data-scroll]').forEach(button => button.addEventListener('click', () => {
    byId(button.dataset.scroll).scrollIntoView({ behavior: 'smooth', block: 'start' });
  }));
  window.RepositoryScreens = { home, repository, tab, start(open, leave) {
    onOpen = open; onHome = leave;
    window.addEventListener('popstate', route);
    window.addEventListener('hashchange', route);
    route();
  } };
})();
