const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("callPrompt", {
  answer: (value, projectId) => ipcRenderer.send("call-prompt:answer", value, projectId),
  onProjects: (callback) => ipcRenderer.on("call-prompt:projects", (_event, projects) => callback(projects)),
  onRecording: (callback) => ipcRenderer.on("call-prompt:recording", () => callback()),
});
