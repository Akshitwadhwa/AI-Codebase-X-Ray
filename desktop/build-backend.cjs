const { spawnSync } = require('node:child_process');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const python = process.env.XRAY_BUILD_PYTHON || path.join(root, '.venv/bin/python');
const args = ['-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir', '--name', 'xray-backend',
  '--distpath', 'desktop/backend-dist', '--workpath', 'desktop/build', '--specpath', 'desktop',
  '--paths', root, '--add-data', `${path.join(root, 'frontend')}:frontend`, '--collect-submodules', 'backend',
  '--collect-all', 'tree_sitter', '--collect-all', 'tree_sitter_python',
  '--collect-all', 'tree_sitter_javascript', '--collect-all', 'tree_sitter_typescript',
  '--collect-submodules', 'uvicorn', 'desktop/run_backend.py'];
const result = spawnSync(python, args, { cwd: root, stdio: 'inherit' });
if (result.error) console.error(result.error.message);
process.exit(result.status ?? 1);
