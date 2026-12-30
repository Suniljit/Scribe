const { contextBridge, ipcRenderer } = require("electron");

// Tells the renderer it's running in the app, where main.js answers
// getDisplayMedia() with system audio and no picker is shown.
contextBridge.exposeInMainWorld("scribeNative", {
  isElectron: true,
  // The setting and the recording both live in the renderer, and the call
  // prompt needs them (call-prompt.js).
  setCallPromptState: (state) => ipcRenderer.send("call-prompt:state", state),
});
