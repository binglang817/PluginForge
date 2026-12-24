const { contextBridge, ipcRenderer } = require('electron')

contextBridge.exposeInMainWorld('petAPI', {
  getConfig: () => ipcRenderer.invoke('pet:get-config'),
  readStatus: () => ipcRenderer.invoke('pet:read-status'),
  pointerDown: (x, y, button) => ipcRenderer.send('pet:pointer-down', { x, y, button }),
  pointerUp: () => ipcRenderer.send('pet:pointer-up'),
  contextMenu: () => ipcRenderer.send('pet:context-menu'),
  onClick: (cb) => ipcRenderer.on('pet:click', (_e, d) => cb(d)),
  onBounce: (cb) => ipcRenderer.on('pet:bounce', (_e, d) => cb(d)),
  onBalance: (cb) => ipcRenderer.on('pet:balance', (_e, text) => cb(text)),
  onSay: (cb) => ipcRenderer.on('pet:say', (_e, text) => cb(text)),
  onExpression: (cb) => ipcRenderer.on('pet:expression', (_e, name) => cb(name)),
  onPose: (cb) => ipcRenderer.on('pet:pose', (_e, name) => cb(name)),
  onHitOverlay: (cb) => ipcRenderer.on('pet:hit-overlay', (_e, on) => cb(!!on)),
  onCursor: (cb) => ipcRenderer.on('pet:cursor', (_e, p) => cb(p)),
})
