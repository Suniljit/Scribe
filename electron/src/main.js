const { app, BrowserWindow, dialog, session, shell } = require("electron");
const path = require("node:path");
const { startBackend, waitForBackend } = require("./backend");
const { PAGE_URL, registerPageScheme, servePage } = require("./page");
const { setUpBackend } = require("./setup");

registerPageScheme();

let backendProcess = null;
let mainWindow = null;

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

  // Links leave the app instead of opening a bare window inside it.
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith("https://")) shell.openExternal(url);
    return { action: "deny" };
  });

  const startUrl = process.env.ELECTRON_START_URL || PAGE_URL;
  await mainWindow.loadURL(startUrl);
}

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

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});

app.on("before-quit", () => {
  if (backendProcess) backendProcess.kill();
});
