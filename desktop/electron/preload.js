const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("relay", {
  request: (cmd, payload) => ipcRenderer.invoke("relay:request", cmd, payload),
  pickFiles: () => ipcRenderer.invoke("file:pick"),
  appAction: (action, value) => ipcRenderer.invoke("app:action", action, value),
  onEvent: (callback) => {
    const listener = (_event, message) => callback(message);
    ipcRenderer.on("relay:event", listener);
    return () => ipcRenderer.removeListener("relay:event", listener);
  },
});
