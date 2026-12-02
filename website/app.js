(() => {
  'use strict';
  const $ = selector => document.querySelector(selector);
  const $$ = selector => [...document.querySelectorAll(selector)];
  const chapters = ['connect', 'map', 'ask', 'tests', 'impact'];
  const captions = {
    connect: ['A GitHub link in. A whole codebase in view.', 'A link is all it takes.', 'Open a public repository. Browse its code, symbols and relationships in one workspace.'],
    map: ['Follow the connections. Find your bearings.', 'The architecture, made visible.', 'Trace imports, calls and containment relationships. Static analysis gives you a useful starting map.'],
    ask: ['Ask a question. Follow the evidence.', 'Context makes the difference.', 'RAG retrieves repository chunks and gives the model relevant source context. Inspect the file citations.'],
    tests: ['Start with a draft. Keep the evidence.', 'Checks you can inspect.', 'The app generates missing unit checks, executes them on AWS and saves the code, assumptions and results.'],
    impact: ['See the ripples before you make the change.', 'A clearer review checklist.', 'Look at callers, related files and missing test evidence. Review the relationships before editing.']
  };
  const tour = $('#tour');
  const sticky = $('.tour-sticky');
  const intro = $('.tour-intro');
  // Let the title scroll away while the product screen stays in view.
  tour.insertBefore(intro, sticky);
  let active = 'connect', edited = false, typingTimer, typed = false, scrollQueued = false;
  const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
  function setChapter(name) {
    if (!chapters.includes(name)) return;
    const changed = active !== name;
    active = name;
    $$('.demo-panel').forEach(panel => panel.classList.toggle('active', panel.dataset.panel === name));
    $$('[data-chapter]').forEach(button => { const selected = button.dataset.chapter === name; button.setAttribute('aria-selected', String(selected)); button.tabIndex = selected ? 0 : -1; });
    $$('[data-demo-tab]').forEach(button => button.classList.toggle('selected', button.dataset.demoTab === name));
    $('#chapter-caption').textContent = captions[name][0];
    $('#inspector-title').textContent = captions[name][1];
    $('#inspector-copy').textContent = captions[name][2];
    if (name === 'connect' && !typed && !edited) typeUrl();
    if (changed && name === 'ask') animateQuestion();
  }
  function metrics() {
    const start = tour.getBoundingClientRect().top + scrollY + intro.offsetHeight - 80;
    return { start, range: Math.max(1, tour.offsetHeight - innerHeight - intro.offsetHeight + 80) };
  }
  function selectChapter(name, fromUser = false) {
    setChapter(name);
    if (!fromUser || reduceMotion) return;
    const { start, range } = metrics();
    const index = chapters.indexOf(name);
    const position = index === 0 ? 0 : (index + .12) / chapters.length;
    window.scrollTo({ top: start + range * position, behavior: 'smooth' });
  }
  $$('[data-chapter]').forEach(button => {
    button.addEventListener('click', () => selectChapter(button.dataset.chapter, true));
    button.addEventListener('keydown', event => {
      if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
      event.preventDefault();
      const i = chapters.indexOf(active);
      const next = event.key === 'Home' ? 0 : event.key === 'End' ? 4 : (i + (event.key === 'ArrowRight' ? 1 : -1) + 5) % 5;
      selectChapter(chapters[next], true);
      $(`[data-chapter="${chapters[next]}"]`).focus({ preventScroll: true });
    });
  });
  $$('[data-demo-tab]').forEach(button => button.addEventListener('click', () => selectChapter(button.dataset.demoTab, true)));
  function onScroll() {
    if (scrollQueued) return;
    scrollQueued = true;
    requestAnimationFrame(() => {
      $('#navigation').classList.toggle('elevated', scrollY > 32);
      if (!reduceMotion) {
        const { start, range } = metrics();
        const progress = Math.max(0, Math.min(.99999, (scrollY - start) / range));
        if (scrollY >= start - 100 && scrollY <= start + range + innerHeight / 2) setChapter(chapters[Math.min(4, Math.floor(progress * 5))]);
        $('.laptop-screen').style.setProperty('--tilt', `${Math.max(0, Math.min(5, (start - scrollY) / 100))}deg`);
      }
      scrollQueued = false;
    });
  }
  addEventListener('scroll', onScroll, { passive: true });
  addEventListener('resize', onScroll);
  const urlInput = $('#preview-url');
  function typeUrl() {
    typed = true;
    const text = 'https://github.com/psf/requests';
    if (reduceMotion) { urlInput.value = text; return; }
    let position = 0;
    const type = () => {
      if (edited || document.activeElement === urlInput) return;
      urlInput.value = text.slice(0, position++);
      if (position <= text.length) typingTimer = setTimeout(type, 35 + (position % 4) * 9);
    };
    typingTimer = setTimeout(type, 350);
  }
  urlInput.addEventListener('focus', () => { edited = true; clearTimeout(typingTimer); });
  $('#preview-form').addEventListener('submit', event => {
    event.preventDefault();
    edited = true; clearTimeout(typingTimer);
    try {
      const url = new URL(urlInput.value);
      const parts = url.pathname.replace(/\.git\/?$/, '').split('/').filter(Boolean);
      if (url.protocol !== 'https:' || !['github.com', 'www.github.com'].includes(url.hostname) || parts.length !== 2 || url.username || url.password || url.search || url.hash) throw new Error('Use a public GitHub repository URL: https://github.com/owner/repository');
      $('#tree-repository').textContent = parts[1];
      $('#preview-feedback').textContent = 'Preview ready. Download the app for a real scan.';
      selectChapter('map', true);
    } catch (error) { $('#preview-feedback').textContent = error.message; urlInput.focus(); }
  });
  let questionTimer;
  function animateQuestion() {
    clearTimeout(questionTimer);
    const text = 'Where is an HTTP request actually sent?';
    if (reduceMotion) return;
    let index = 0;
    const tick = () => { $('#demo-question').textContent = text.slice(0, index++); if (index <= text.length) questionTimer = setTimeout(tick, 24); };
    tick();
  }
  const revealObserver = new IntersectionObserver(entries => entries.forEach(entry => { if (entry.isIntersecting) { entry.target.classList.add('visible'); revealObserver.unobserve(entry.target); } }), { threshold: .1 });
  $$('.reveal').forEach(element => revealObserver.observe(element));
  new IntersectionObserver(entries => { if (entries.some(entry => entry.isIntersecting) && !typed) typeUrl(); }, { threshold: .2 }).observe(tour);
  try { if (localStorage.getItem('xray-theme') === 'dark') document.documentElement.dataset.theme = 'dark'; } catch {}
  function updateThemeLabel() { $('#theme-toggle').setAttribute('aria-label', document.documentElement.dataset.theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'); }
  $('#theme-toggle').addEventListener('click', () => { const dark = document.documentElement.dataset.theme !== 'dark'; document.documentElement.dataset.theme = dark ? 'dark' : 'light'; try { localStorage.setItem('xray-theme', dark ? 'dark' : 'light'); } catch {} updateThemeLabel(); });
  updateThemeLabel();
  const repo = 'Akshitwadhwa/AI-Codebase-X-Ray';
  async function resolveDownloads() {
    try {
      const response = await fetch(`https://api.github.com/repos/${repo}/releases`, { headers: { 'Accept': 'application/vnd.github+json' } });
      if (!response.ok) throw new Error('Release lookup unavailable');
      const releases = (await response.json()).filter(release => !release.draft);
      for (const platform of ['mac', 'windows']) {
        let found;
        for (const release of releases) {
          const asset = release.assets.find(asset => platform === 'mac' ? /arm64\.dmg$/i.test(asset.name) : /(?:x64|setup).*\.exe$/i.test(asset.name));
          if (asset) { found = { release, asset }; break; }
        }
        const link = $(`[data-download="${platform}"]`);
        if (found) { link.href = found.asset.browser_download_url; link.textContent = platform === 'mac' ? 'Download .dmg' : 'Download .exe'; link.dataset.assetId = found.asset.id; $(`#${platform}-version`).textContent = `${found.release.tag_name} · ${Math.round(found.asset.size / 1024 / 1024)} MB · ${platform === 'mac' ? 'Apple Silicon' : 'Windows x64'}`; }
        else { link.textContent = platform === 'mac' ? 'View Mac releases' : 'Check Windows availability'; $(`#${platform}-version`).textContent = platform === 'mac' ? 'Installer not yet published' : 'No Windows installer published yet'; }
      }
    } catch { $('#mac-version').textContent = 'Find the latest installer on GitHub'; $('#windows-version').textContent = 'Check GitHub for available Windows builds'; }
  }
  resolveDownloads();
  setChapter('connect'); onScroll();
})();
