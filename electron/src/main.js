const { app, BrowserWindow, dialog, ipcMain, session, shell } = require("electron");
const path = require("node:path");
const { keepBackendRunning, waitForBackend } = require("./backend");
const { createCallPrompt } = require("./call-prompt");
const { PAGE_URL, registerPageScheme, servePage } = require("./page");
const { setUpBackend } = require("./setup");

registerPageScheme();

let backend = null;
let mainWindow = null;
// Whether the main window's page has loaded far enough to be told to record.
let rendererReady = false;
let recordWhenReady = false;
let recording = false;
let quitting = false;

// Answers the renderer's getDisplayMedia() with system audio, replacing the
// BlackHole requirement (docs/adr/0007-native-audio-capture.md). The video
// source has to be something, so hand back the app's own frame: listing screens
// with desktopCapturer would need the macOS Screen Recording permission, and
// the renderer drops the video track anyway.
function enableSystemAudioCapture() {
  session.defaultSession.setDisplayMediaRequestHandler((request, callback) => {
    callback({ video: request.frame, audio: "loopback" });
  });
}

async function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1200,
    height: 800,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  mainWindow.on("closed", () => {
    mainWindow = null;
    rendererReady = false;
    recording = false;
    callPrompt.setRecording(false);
  });

  // The page refuses to unload while it records, which stops a reload but must
  // not stop the app from quitting.
  mainWindow.webContents.on("will-prevent-unload", (event) => {
    if (quitting) event.preventDefault();
  });

  // The backend finishes the recording that a crashed page was making.
  mainWindow.webContents.on("render-process-gone", (_event, { reason }) => {
    if (quitting || !rendererReady || reason === "clean-exit") return;
    rendererReady = false;
    recording = false;
    callPrompt.setRecording(false);
    mainWindow.webContents.reload();
  });

  // Links leave the app instead of opening a bare window inside it.
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith("https://")) shell.openExternal(url);
    return { action: "deny" };
  });

  const startUrl = process.env.ELECTRON_START_URL || PAGE_URL;
  await mainWindow.loadURL(startUrl);
}

// The page can only capture system audio in response to a user gesture. The click
// on the prompt happened in another window, so pass it on with `true`.
function sendStartRecording() {
  mainWindow.webContents.executeJavaScript('window.dispatchEvent(new Event("scribe:start-recording"));', true);
}

const callPrompt = createCallPrompt({
  startRecording() {
    if (rendererReady) {
      sendStartRecording();
      return;
    }
    recordWhenReady = true;
    if (!mainWindow) createWindow();
  },
  stopRecording() {
    mainWindow?.webContents.executeJavaScript('window.dispatchEvent(new Event("scribe:stop-recording"));');
  },
  showMainWindow() {
    if (mainWindow) mainWindow.show();
    else createWindow();
  },
});

ipcMain.on("call-prompt:state", (event, { enabled, recording: nowRecording }) => {
  if (event.sender !== mainWindow?.webContents) return;
  rendererReady = true;
  recording = nowRecording;
  callPrompt.setRecording(recording);
  callPrompt.setEnabled(enabled);
  if (recordWhenReady) {
    recordWhenReady = false;
    sendStartRecording();
  }
});

let askingToQuit = false;

async function askToQuit() {
  if (askingToQuit) return;
  askingToQuit = true;
  const { response } = await dialog.showMessageBox({
    type: "warning",
    message: "Stop recording and quit?",
    detail: "The audio so far is kept. Scribe restores the recording the next time you open it.",
    buttons: ["Keep Recording", "Quit"],
    defaultId: 0,
    cancelId: 0,
  });
  askingToQuit = false;
  if (response !== 1) return;
  quitting = true;
  app.quit();
}

app.whenReady().then(async () => {
  servePage();
  const setup = app.isPackaged ? await setUpBackend() : null;
  if (setup && !setup.installed) return;
  backend = keepBackendRunning(app.isPackaged, app.getPath("userData"));

  const ready = await waitForBackend();
  if (!ready) {
    dialog.showErrorBox(
      "Backend failed to start",
      "The local transcription backend did not respond. Make sure 'uv' is installed and on your PATH, then restart the app.",
    );
  }

  enableSystemAudioCapture();
  await createWindow();
  setup?.closeWindow();

  app.on("activate", () => {
    if (!mainWindow) createWindow();
  });
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});

app.on("before-quit", (event) => {
  if (recording && !quitting) {
    event.preventDefault();
    askToQuit();
    return;
  }
  quitting = true;
});

app.on("will-quit", () => backend?.stop());
