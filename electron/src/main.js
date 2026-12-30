const { app, BrowserWindow, dialog, ipcMain, session, shell } = require("electron");
const path = require("node:path");
const { startBackend, waitForBackend } = require("./backend");
const { createCallPrompt } = require("./call-prompt");
const { PAGE_URL, registerPageScheme, servePage } = require("./page");
const { createRecordingTray } = require("./recording-tray");
const { setUpBackend } = require("./setup");

registerPageScheme();

let backendProcess = null;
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

function setRecordingStartedAt(startedAt) {
  recording = startedAt !== null;
  callPrompt.setRecording(recording);
  recordingTray.setStartedAt(startedAt);
}

function resetPageState() {
  rendererReady = false;
  setRecordingStartedAt(null);
}

function hideMainWindow() {
  if (!mainWindow.isFullScreen()) {
    mainWindow.hide();
    return;
  }
  // Hiding a full-screen window on macOS leaves its empty space on screen.
  mainWindow.once("leave-full-screen", () => mainWindow?.hide());
  mainWindow.setFullScreen(false);
}

function showMainWindow() {
  if (mainWindow) mainWindow.show();
  else createWindow();
}

function stopRecording() {
  mainWindow?.webContents.executeJavaScript('window.dispatchEvent(new Event("scribe:stop-recording"));');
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

  // The page captures the audio, so closing the window mid-recording only hides it.
  mainWindow.on("close", (event) => {
    if (!recording || quitting) return;
    event.preventDefault();
    hideMainWindow();
  });
  mainWindow.on("closed", () => {
    mainWindow = null;
    resetPageState();
  });
  mainWindow.webContents.on("render-process-gone", resetPageState);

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
  stopRecording,
  showMainWindow,
});
const recordingTray = createRecordingTray({ stopRecording, showMainWindow });

ipcMain.on("recording:state", (event, { callPrompt: enabled, recordingStartedAt }) => {
  if (event.sender !== mainWindow?.webContents) return;
  rendererReady = true;
  setRecordingStartedAt(recordingStartedAt);
  callPrompt.setEnabled(enabled);
  if (recordWhenReady) {
    recordWhenReady = false;
    sendStartRecording();
  }
});

app.whenReady().then(async () => {
  servePage();
  const setup = app.isPackaged ? await setUpBackend() : null;
  if (setup && !setup.installed) return;
  backendProcess = startBackend(app.isPackaged, app.getPath("userData"));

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

  app.on("activate", showMainWindow);
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});

app.on("before-quit", () => {
  quitting = true;
  if (backendProcess) backendProcess.kill();
});
