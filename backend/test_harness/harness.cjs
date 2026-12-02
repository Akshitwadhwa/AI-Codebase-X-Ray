// Test convenience loader, not a security boundary. Fargate/UID/network enforce isolation.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const strictAssert = require('node:assert/strict');
const { createRequire } = require('node:module');
const { pathToFileURL } = require('node:url');
const ROOT = process.cwd();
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
    setTimeout, clearTimeout,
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
  new vm.Script(code + exposed(names), { filename }).runInContext(context, { timeout: 3000 });
  return context.__xrayValues;
}
async function loadModule(target, options = {}) {
  const context = contextFor(options);
  const cache = new Map();
  async function read(filename) {
    if (cache.has(filename)) return cache.get(filename);
    const names = moduleFunctions[path.relative(ROOT, filename)] || [];
    const source = fs.readFileSync(filename, 'utf8') + (names.length ? '\nexport const __xrayUnits = {' + names.join(',') + '};' : '');
    const module = new vm.SourceTextModule(source, { context, identifier: filename,
      initializeImportMeta(meta, module) { meta.url = pathToFileURL(module.identifier).href; }
    });
    cache.set(filename, module);
    await module.link(async (name, referencing) => {
      if (Object.hasOwn(options.imports || {}, name)) return synthetic(moduleValue(name, options.imports[name]), context);
      if (name.startsWith('node:')) {
        // Built-ins expose both named exports and a CommonJS-compatible default.
        const value = Object.hasOwn(options.requires || {}, name) ? options.requires[name] : require(name);
        return synthetic({ ...value, default: value }, context);
      }
      if (!name.startsWith('.')) throw new Error(`Dependency ${name} must be mocked`);
      const resolved = path.resolve(path.dirname(referencing.identifier), name);
      if (!resolved.startsWith(ROOT + path.sep)) throw new Error('Dependency escapes source snapshot');
      return read(resolved);
    });
    return module;
  }
  const module = await read(targetPath(target));
  await module.evaluate({ timeout: 3000 });
  return { ...module.namespace, ...module.namespace.__xrayUnits };
}
module.exports = { assert, loadScript, loadModule, loadFunctions, plain };
