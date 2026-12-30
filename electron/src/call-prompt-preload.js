const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("callPrompt", {
  answer: (value) => ipcRenderer.send("call-prompt:answer", value),
  onRecording: (callback) => ipcRenderer.on("call-prompt:recording", () => callback()),
});
