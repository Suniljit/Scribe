const { contextBridge, ipcRenderer } = require("electron");

// Tells the renderer it's running in the app, where main.js answers
// getDisplayMedia() with system audio and no picker is shown.
contextBridge.exposeInMainWorld("scribeNative", {
  isElectron: true,
  // The call prompt setting and the recording both live in the renderer. The call
  // prompt (call-prompt.js) and the menu bar (recording-tray.js) need them.
  setRecordingState: (state) => ipcRenderer.send("recording:state", state),
  // "microphone" or "systemAudio", for the first launch guide.
  openPrivacySettings: (permission) => ipcRenderer.send("privacy:open", permission),
  // Confirms a mark on screen, as the user is usually in the call's window.
  momentMarked: (at) => ipcRenderer.send("recording:marked", at),
});
