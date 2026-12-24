const { contextBridge } = require("electron");

// Tells the renderer it's running in the app, where main.js answers
// getDisplayMedia() with system audio and no picker is shown.
contextBridge.exposeInMainWorld("scribeNative", { isElectron: true });
