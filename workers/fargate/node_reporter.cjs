const path = require('node:path');
const escape = s => String(s ?? '')
  .replace(/\x1b\[[0-?]*[ -/]*[@-~]/g, '')
  .replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\uFFFE\uFFFF]/g, '\uFFFD')
  .replace(/[&<>"']/g, c => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&apos;' }[c]));
module.exports = async function* (events) {
  const cases = [];
  for await (const { type, data } of events) {
    if (!['test:pass','test:fail'].includes(type) || data.details?.type === 'suite') continue;
    const file = data.file ? path.relative(process.cwd(), data.file) : '';
    const failure = type === 'test:fail' ? `<failure message="${escape(data.details?.error?.message || 'Test failed')}"/>` : '';
    const skipped = data.skip || data.todo ? '<skipped/>' : '';
    cases.push(`<testcase file="${escape(file)}" name="${escape(data.name)}" time="${(data.details?.duration_ms || 0)/1000}">${skipped}${failure}</testcase>`);
  }
  yield `<?xml version="1.0"?><testsuite tests="${cases.length}">${cases.join('')}</testsuite>`;
};
