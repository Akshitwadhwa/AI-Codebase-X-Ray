// Windows preview is a cloud client. It does not bundle the macOS Python runtime.
module.exports = {
  appId: 'com.codebasexray.desktop',
  productName: 'AI Codebase X-Ray',
  directories: { output: 'desktop/release' },
  files: ['desktop/*.cjs', 'desktop/settings.html', 'package.json'],
  extraResources: [],
  artifactName: 'AI-Codebase-X-Ray-${version}-${arch}-Setup.${ext}',
  win: { target: [{ target: 'nsis', arch: ['x64'] }], signAndEditExecutable: false },
  nsis: { oneClick: false, perMachine: false, allowToChangeInstallationDirectory: true, deleteAppDataOnUninstall: false }
};
