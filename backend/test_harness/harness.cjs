// Test convenience loader, not a security boundary. Fargate/UID/network enforce isolation.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const strictAssert = require('node:assert/strict');
const { createRequire } = require('node:module');
const { pathToFileURL } = require('node:url');
const ROOT = process.cwd();
// Only packages prepared in the trusted worker image, never repository node_modules.
const runtimeRequire = name => require(path.join(process.env.XRAY_RUNTIME_MODULES || '/opt/xray/node_modules', name));
const domSessions = new Set();
require('node:test').afterEach(async () => {
  for (const session of domSessions) await session.cleanup();
  domSessions.clear();
});
const spans = JSON.parse(fs.readFileSync(path.join(__dirname, 'functions.json'), 'utf8'));
const moduleFunctionsPath = path.join(__dirname, 'module-functions.json');
const moduleFunctions = fs.existsSync(moduleFunctionsPath) ? JSON.parse(fs.readFileSync(moduleFunctionsPath, 'utf8')) : {};
const plain = value => JSON.parse(JSON.stringify(value));
// Normalize plain data across VM realms without erasing custom classes/Maps/Sets.
function dataValue(value) {
  if (Array.isArray(value)) return Array.from(value, dataValue);
  if (value && Object.getPrototypeOf(value)?.constructor?.name === 'Object') {
    return Object.fromEntries(Reflect.ownKeys(value).map(key => [key, dataValue(value[key])]));
  }
  return value;
}
const assert = Object.assign((...args) => strictAssert(...args), strictAssert, {
  deepEqual: (a,b,...rest) => strictAssert.deepStrictEqual(dataValue(a),dataValue(b),...rest),
  deepStrictEqual: (a,b,...rest) => strictAssert.deepStrictEqual(dataValue(a),dataValue(b),...rest)
});

function targetPath(target) {
  const resolved = path.resolve(ROOT, target);
  if (!resolved.startsWith(ROOT + path.sep)) throw new Error('Source target escapes snapshot');
  return resolved;
}
function contextFor(options = {}) {
  const module = { exports: {} };
  const context = vm.createContext({ module, exports: module.exports,
    window: {}, console, URL, URLSearchParams, AbortController, TextEncoder, TextDecoder,
    process: { env: {}, cwd: () => ROOT },
    setTimeout, clearTimeout, setInterval, clearInterval,
    fetch: async () => { throw new Error('External fetch must be mocked in generated unit tests'); },
    ...options.globals });
  return context;
}
async function synthetic(value, context) {
  const object = value && typeof value === 'object' ? value : { default: value };
  const names = Object.keys(object);
  const m = new vm.SyntheticModule(names, function () { for (const name of names) this.setExport(name, object[name]); }, { context });
  await m.link(() => {});
  await m.evaluate();
  return m;
}
function moduleValue(name, value) {
  // Node built-ins have a default export even when a mock supplies named methods.
  return name.startsWith('node:') && !Object.hasOwn(value || {}, 'default')
    ? { ...value, default: value } : value;
}
function exposed(names) {
  for (const name of names) if (!/^[A-Za-z_$][\w$]*$/.test(name)) throw new Error('Invalid exposed function name');
  return '\n;globalThis.__xrayValues = {' + names.map(n => `${n}: typeof ${n} === 'undefined' ? undefined : ${n}`).join(',') + '};';
}
function loadScript(target, options = {}) {
  const filename = targetPath(target);
  const context = contextFor(options);
  const originalRequire = createRequire(filename);
  context.__filename = filename;
  context.__dirname = path.dirname(filename);
  context.require = name => Object.hasOwn(options.requires || {}, name) ? options.requires[name] : originalRequire(name);
  const source = fs.readFileSync(filename, 'utf8');
  const script = new vm.Script(source + exposed(options.expose || []), { filename,
    importModuleDynamically: async name => {
      if (Object.hasOwn(options.imports || {}, name)) return synthetic(moduleValue(name, options.imports[name]), context);
      throw new Error(`Dynamic import ${name} must be mocked for this isolated unit test`);
    } });
  script.runInContext(context, { timeout: 3000 });
  return { exports: context.module.exports, values: context.__xrayValues, globals: context };
}
function loadFunctions(target, names, options = {}) {
  const filename = targetPath(target);
  const lines = fs.readFileSync(filename, 'utf8').split(/\r?\n/);
  const ranges = spans[target] || {};
  const code = names.map(name => {
    if (!ranges[name]) throw new Error(`Unknown source function ${target}:${name}`);
    const [start, end] = ranges[name];
    return lines.slice(start - 1, end).join('\n');
  }).join('\n\n');
  const context = contextFor(options);
  const transformed = /\.(ts|tsx|jsx)$/.test(filename)
    ? runtimeRequire('esbuild').transformSync(code, {loader: path.extname(filename).slice(1), format: 'cjs', sourcefile: filename}).code : code;
  new vm.Script(transformed + exposed(names), { filename }).runInContext(context, { timeout: 3000 });
  return context.__xrayValues;
}
async function loadModule(target, options = {}) {
  const context = contextFor(options);
  const cache = new Map();
  async function read(filename) {
    if (cache.has(filename)) return cache.get(filename);
    const names = moduleFunctions[path.relative(ROOT, filename)] || [];
    let source = fs.readFileSync(filename, 'utf8') + (names.length ? '\nexport const __xrayUnits = {' + names.join(',') + '};' : '');
    if (/\.(ts|tsx|jsx)$/.test(filename)) source = runtimeRequire('esbuild').transformSync(source, {
      loader: path.extname(filename).slice(1), format: 'esm', jsx: 'automatic', sourcefile: filename, target: 'es2022'
    }).code;
    const module = new vm.SourceTextModule(source, { context, identifier: filename,
      initializeImportMeta(meta, module) { meta.url = pathToFileURL(module.identifier).href; }
    });
    cache.set(filename, module);
    await module.link(async (name, referencing) => {
      if (Object.hasOwn(options.imports || {}, name)) return synthetic(moduleValue(name, options.imports[name]), context);
      if (['react', 'react/jsx-runtime', 'react/jsx-dev-runtime'].includes(name)) {
        const value = runtimeRequire(name);
        return synthetic({...value, default: value}, context);
      }
      if (name.startsWith('node:')) {
        // Built-ins expose both named exports and a CommonJS-compatible default.
        const value = Object.hasOwn(options.requires || {}, name) ? options.requires[name] : require(name);
        return synthetic({ ...value, default: value }, context);
      }
      if (!name.startsWith('.')) throw new Error(`Dependency ${name} must be mocked`);
      const resolved = path.resolve(path.dirname(referencing.identifier), name);
      if (!resolved.startsWith(ROOT + path.sep)) throw new Error('Dependency escapes source snapshot');
      const candidates = [resolved, ...['.ts','.tsx','.js','.jsx','.mjs','.cjs'].map(ext => resolved + ext),
        ...['index.ts','index.tsx','index.js','index.jsx'].map(base => path.join(resolved, base))];
      const found = candidates.find(candidate => fs.existsSync(candidate) && fs.statSync(candidate).isFile());
      if (!found) throw new Error(`Relative dependency ${name} was not found; mock it using options.imports`);
      if (fs.lstatSync(found).isSymbolicLink() || !fs.realpathSync(found).startsWith(ROOT + path.sep)) throw new Error('Dependency escapes source snapshot');
      return read(found);
    });
    return module;
  }
  const module = await read(targetPath(target));
  await module.evaluate({ timeout: 3000 });
  return { ...module.namespace, ...module.namespace.__xrayUnits };
}

async function loadReact(target, options = {}) {
  const {JSDOM} = runtimeRequire('jsdom');
  const React = runtimeRequire('react');
  // No resources or repository scripts are enabled by jsdom. Real I/O remains blocked by the task network.
  const dom = new JSDOM('<!doctype html><html><body></body></html>', {url:'https://xray.test/'});
  for (const key of ['window','document','navigator','HTMLElement','Node','Event','MouseEvent']) {
    Object.defineProperty(globalThis, key, {value: key === 'window' ? dom.window : dom.window[key], configurable:true, writable:true});
  }
  globalThis.IS_REACT_ACT_ENVIRONMENT = true;
  const {createRoot} = runtimeRequire('react-dom/client');
  const {getQueriesForElement, fireEvent} = runtimeRequire('@testing-library/dom');
  const container = dom.window.document.createElement('div');
  dom.window.document.body.append(container);
  let root;
  const ui = {
    ...getQueriesForElement(container), container, React,
    async render(Component, props = {}) {
      root ||= createRoot(container);
      await React.act(async () => root.render(React.createElement(Component, props)));
      return container;
    },
    async click(element) { await React.act(async () => fireEvent.click(element)); },
    async change(element, value) { await React.act(async () => fireEvent.change(element, {target:{value}})); },
    async cleanup() {
      if (root) await React.act(async () => root.unmount());
      dom.window.close();
    }
  };
  domSessions.add(ui);
  const globals = {window:dom.window, document:dom.window.document, navigator:dom.window.navigator,
    HTMLElement:dom.window.HTMLElement, localStorage:dom.window.localStorage,
    sessionStorage:dom.window.sessionStorage, ...options.globals};
  try { return {...await loadModule(target, {...options, globals}), ui}; }
  catch (error) { await ui.cleanup(); domSessions.delete(ui); throw error; }
}
module.exports = { assert, loadScript, loadModule, loadFunctions, loadReact, plain };
