// Public service origin only. Workspace credentials are issued at runtime.
const DEFAULT_CLOUD_URL = 'https://co-500171571f574fe8a4f7f5cc86c40acc.ecs.ap-south-1.on.aws';
function defaultConfig() {
  return { mode: 'remote', backendUrl: DEFAULT_CLOUD_URL };
}
function needsCloudSetup(config, platform = process.platform) {
  return platform === 'win32' && (config.mode !== 'remote' || !config.backendUrl);
}
module.exports = { DEFAULT_CLOUD_URL, defaultConfig, needsCloudSetup };
