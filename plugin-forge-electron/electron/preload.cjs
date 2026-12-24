const { contextBridge, ipcRenderer, webUtils } = require('electron')
const { pathToFileURL } = require('node:url')

contextBridge.exposeInMainWorld('pf', {
  backend: () => ipcRenderer.invoke('pf:backend'),
  openFile: (options) => ipcRenderer.invoke('pf:open-file', options || {}),
  openDirectory: (options) => ipcRenderer.invoke('pf:open-directory', options || {}),
  openPath: (target) => ipcRenderer.invoke('pf:open-path', target),
  revealPath: (target) => ipcRenderer.invoke('pf:reveal-path', target),
  openExternal: (url) => ipcRenderer.invoke('pf:open-external', url),
  openVerify: (url) => ipcRenderer.invoke('pf:open-verify', url),
  closeVerify: () => ipcRenderer.invoke('pf:close-verify'),
  appInfo: () => ipcRenderer.invoke('pf:app-info'),
  pluginSource: (dir, file) => ipcRenderer.invoke('pf:plugin-source', dir, file),
  petState: () => ipcRenderer.invoke('pf:pet-state'),
  petCommand: (cmd) => ipcRenderer.invoke('pf:pet-command', cmd),
  petLaunch: () => ipcRenderer.invoke('pf:pet-launch'),
  petPickModel: () => ipcRenderer.invoke('pf:pet-pick-model'),
  petPickDsh: () => ipcRenderer.invoke('pf:pet-pick-dsh'),
  petSetDsh: (dir) => ipcRenderer.invoke('pf:pet-set-dsh', dir),
  fileUrl: (target) => (target ? pathToFileURL(target).href : ''),
  getPathForFile: (file) => {
    try {
      return webUtils.getPathForFile(file) || ''
    } catch (_) {
      return ''
    }
  },
})
