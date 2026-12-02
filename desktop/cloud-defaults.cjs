// Public service origin only. Access keys are supplied privately and never bundled.
const DEFAULT_CLOUD_URL = 'https://co-500171571f574fe8a4f7f5cc86c40acc.ecs.ap-south-1.on.aws';
function defaultConfig(platform = process.platform) {
  return platform === 'win32'
    ? { mode: 'remote', backendUrl: DEFAULT_CLOUD_URL, accessKey: '' }
    : { mode: 'local', backendUrl: '' };
}
function needsCloudSetup(config, platform = process.platform) {
  return platform === 'win32' && (config.mode !== 'remote' || !config.backendUrl || !config.accessKey);
}
module.exports = { DEFAULT_CLOUD_URL, defaultConfig, needsCloudSetup };
