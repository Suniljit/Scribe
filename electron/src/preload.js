const { contextBridge, ipcRenderer } = require("electron");

// Tells the renderer it's running in the app, where main.js answers
// getDisplayMedia() with system audio and no picker is shown.
contextBridge.exposeInMainWorld("scribeNative", {
  isElectron: true,
  // The call prompt setting and the recording both live in the renderer. The call
  // prompt (call-prompt.js), the menu bar (menu-bar.js) and the note box need them.
  setRecordingState: (state) => ipcRenderer.send("recording:state", state),
  // Minutes of silence to ask "Still recording?" about, or `null` to stop asking.
  setQuietReminder: (minutes) => ipcRenderer.send("recording:quiet", minutes),
  // "microphone" or "systemAudio", for the first launch guide.
  openPrivacySettings: (permission) => ipcRenderer.send("privacy:open", permission),
  // Whether Scribe opens when the user logs in (login-item.js).
  getOpenAtLogin: () => ipcRenderer.invoke("login:state"),
  setOpenAtLogin: (on) => ipcRenderer.invoke("login:set", on),
  // Brings the window forward to show why.
  recordingFailed: () => ipcRenderer.send("recording:failed"),
  // Shows a notification that opens the meeting, unless the window is in front.
  summaryReady: (id, name) => ipcRenderer.send("summary:ready", { id, name }),
  // Confirms a mark on screen, as the user is usually in the call's window.
  momentMarked: (at) => ipcRenderer.send("recording:marked", at),
});
