const { contextBridge, ipcRenderer } = require('electron');
contextBridge.exposeInMainWorld('desktopSettings', {
  get: () => ipcRenderer.invoke('settings:get'),
  save: value => ipcRenderer.invoke('settings:save', value)
});
