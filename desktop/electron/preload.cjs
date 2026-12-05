/**
 * desktop/electron/preload.cjs
 *
 * Puente mínimo entre el renderer y el proceso principal. El renderer no
 * tiene acceso a Node ni a la red directa: todo pasa por estos canales.
 */
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('miami', {
  info: () => ipcRenderer.invoke('app:info'),
  request: (opciones) => ipcRenderer.invoke('api:request', opciones),
  login: (credenciales) => ipcRenderer.invoke('auth:login', credenciales),
  logout: () => ipcRenderer.invoke('auth:logout'),
  cargarDb: () => ipcRenderer.invoke('db:load'),
  guardarDb: (bytes) => ipcRenderer.invoke('db:save', bytes),
  borrarDb: () => ipcRenderer.invoke('db:reset'),
  abrirExterno: (url) => ipcRenderer.invoke('app:abrirExterno', url),
});
