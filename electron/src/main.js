const { app, BrowserWindow, dialog, ipcMain, Notification, session, shell } = require("electron");
const path = require("node:path");
const { setAppMenu } = require("./app-menu");
const { keepBackendRunning, waitForBackend } = require("./backend");
const { createCallPrompt } = require("./call-prompt");
const { createLoginItem, AT_LOGIN } = require("./login-item");
const { createMarkMoment } = require("./mark-moment");
const { createMenuBar } = require("./menu-bar");
const { createNoteWindow } = require("./note-window");
const { createQuietReminder } = require("./quiet-reminder");
const { PAGE_URL, registerPageScheme, servePage } = require("./page");
const { setUpBackend } = require("./setup");

registerPageScheme();

const START_URL = process.env.ELECTRON_START_URL || PAGE_URL;

let backend = null;
let mainWindow = null;
// Whether the main window's page has loaded far enough to be told to record.
let rendererReady = false;
// A recording asked for before the page was ready: { projectId }.
let recordWhenReady = null;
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

// Earlier versions let the page's cache keep copies of meeting audio, which
// would outlast cutting or deleting it.
function clearCachedAudio() {
  session.defaultSession.clearCache().catch(() => {});
}

function setRecordingState(recordingId, startedAt, pausedAt = null) {
  recording = startedAt !== null;
  callPrompt.setRecording(recording);
  markMoment.setRecording(recording);
  noteWindow.setRecording(recording ? recordingId : null);
  menuBar.setTime(startedAt, pausedAt);
  if (!recording) quietReminder.update(null);
}

function resetPageState() {
  rendererReady = false;
  setRecordingState(null, null);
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

/** Tells the page to do something. See the `scribe:` listeners in App.tsx. */
function sendToPage(event, detail, userGesture = false) {
  const options = JSON.stringify({ detail });
  mainWindow?.webContents.executeJavaScript(
    `window.dispatchEvent(new CustomEvent("scribe:${event}", ${options}));`,
    userGesture,
  );
}

function stopRecording() {
  sendToPage("stop-recording");
}

async function createWindow({ show = true } = {}) {
  mainWindow = new BrowserWindow({
    show,
    width: 1200,
    height: 800,
    minWidth: 760,
    minHeight: 520,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  // The page captures the audio and hears when a summary is ready, so closing
  // the window only hides it. On a Mac the app stays open either way.
  mainWindow.on("close", (event) => {
    if (quitting || (!recording && process.platform !== "darwin")) return;
    event.preventDefault();
    hideMainWindow();
  });
  mainWindow.on("closed", () => {
    mainWindow = null;
    resetPageState();
  });

  // The page refuses to unload while it records, which stops a reload but must
  // not stop the app from quitting.
  mainWindow.webContents.on("will-prevent-unload", (event) => {
    if (quitting) event.preventDefault();
  });

  // The backend finishes the recording that a crashed page was making.
  mainWindow.webContents.on("render-process-gone", (_event, { reason }) => {
    // One that crashes while loading would only do so again.
    const reload = rendererReady && !quitting && reason !== "clean-exit";
    resetPageState();
    if (reload) mainWindow.webContents.reload();
  });

  // Links leave the app instead of opening a bare window inside it.
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith("https://")) shell.openExternal(url);
    return { action: "deny" };
  });

  await mainWindow.loadURL(START_URL);
}

// The page can only capture system audio in response to a user gesture. The click
// that asked for a recording happened outside it, so pass it on with `true`.
function sendStartRecording(projectId) {
  sendToPage("start-recording", projectId, true);
}

// Without showing the window, as the user is usually in the call's window.
// Only the call prompt names a project. A menu's click passes something else.
function startRecording(project) {
  const projectId = typeof project === "string" ? project : null;
  if (rendererReady) {
    sendStartRecording(projectId);
    return;
  }
  recordWhenReady = { projectId };
  if (!mainWindow) createWindow();
}

const callPrompt = createCallPrompt({ startRecording, stopRecording, showMainWindow });
const menuBar = createMenuBar({
  startRecording,
  stopRecording,
  showMainWindow,
  markMoment: () => sendToPage("mark-moment"),
  togglePause: () => sendToPage("toggle-pause"),
  openNote: () => noteWindow.toggle(),
  quit: () => app.quit(),
});
const markMoment = createMarkMoment({
  requestMark: () => sendToPage("mark-moment"),
  onShortcut: (shortcut) => menuBar.setMarkShortcut(shortcut),
});
const noteWindow = createNoteWindow({
  pageUrl: START_URL,
  onShortcut: (shortcut) => menuBar.setNoteShortcut(shortcut),
});

const quietReminder = createQuietReminder({
  keepRecording: () => sendToPage("keep-recording"),
  stopRecording,
});

function addAppMenu() {
  setAppMenu({
    newRecording() {
      showMainWindow();
      if (!recording) startRecording();
    },
    search() {
      showMainWindow();
      sendToPage("search");
    },
    toggleNotes() {
      showMainWindow();
      sendToPage("toggle-notes");
    },
  });
}

let loginItem = null;
const isMainPage = (event) => event.sender === mainWindow?.webContents;

ipcMain.handle("login:state", (event) => (isMainPage(event) ? loginItem.state() : null));
ipcMain.handle("login:set", (event, on) => {
  if (isMainPage(event)) loginItem.set(on === true);
  return loginItem.state();
});

// Kept here, as a notification that is garbage collected stops answering clicks.
const notifications = new Set();

ipcMain.on("summary:ready", (event, { id, name }) => {
  if (event.sender !== mainWindow?.webContents || mainWindow.isFocused()) return;
  const notification = new Notification({ title: "Summary ready", body: name });
  notifications.add(notification);
  notification.on("click", () => {
    notifications.delete(notification);
    showMainWindow();
    sendToPage("open-meeting", id);
  });
  notification.on("close", () => notifications.delete(notification));
  notification.show();
});

// Shows why a recording asked for from outside the window didn't start.
ipcMain.on("recording:failed", (event) => {
  if (event.sender === mainWindow?.webContents) showMainWindow();
});

ipcMain.on("recording:state", (event, state) => {
  if (event.sender !== mainWindow?.webContents) return;
  rendererReady = true;
  markMoment.setShortcut(state.markShortcut);
  noteWindow.setShortcut(state.noteShortcut);
  setRecordingState(state.recordingId, state.recordingStartedAt, state.recordingPausedAt);
  callPrompt.setEnabled(state.callPrompt);
  if (recordWhenReady) {
    sendStartRecording(recordWhenReady.projectId);
    recordWhenReady = null;
  }
});

// System audio is listed under Screen & System Audio Recording.
const PRIVACY_PANES = { microphone: "Privacy_Microphone", systemAudio: "Privacy_ScreenCapture" };

ipcMain.on("privacy:open", (event, permission) => {
  if (event.sender !== mainWindow?.webContents || !Object.hasOwn(PRIVACY_PANES, permission)) return;
  shell.openExternal(`x-apple.systempreferences:com.apple.preference.security?${PRIVACY_PANES[permission]}`);
});

ipcMain.on("recording:quiet", (event, minutes) => {
  if (event.sender !== mainWindow?.webContents) return;
  quietReminder.update(recording ? minutes : null);
});

ipcMain.on("recording:marked", (event, at) => {
  if (event.sender === mainWindow?.webContents) markMoment.confirm(at);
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

  const { ready, problem } = await waitForBackend();
  if (problem) {
    dialog.showErrorBox("Scribe can't open your data", problem);
    app.quit();
    return;
  }
  if (!ready) {
    dialog.showErrorBox(
      "Scribe could not start",
      app.isPackaged
        ? "The part of Scribe that records and transcribes did not start. Quit Scribe and open it again."
        : "The local transcription backend did not respond. Make sure 'uv' is installed and on your PATH, then restart the app.",
    );
  }

  loginItem = createLoginItem({
    platform: process.platform,
    packaged: app.isPackaged,
    exePath: app.getPath("exe"),
    agentsDir: path.join(app.getPath("home"), "Library", "LaunchAgents"),
    chosenPath: path.join(app.getPath("userData"), "open-at-login-chosen"),
  });
  try {
    loginItem.apply();
  } catch (error) {
    console.error("Couldn't set Scribe to open at login", error);
  }

  enableSystemAudioCapture();
  clearCachedAudio();
  addAppMenu();
  // The packaged app has the icon in its bundle. From the repo it is Electron's own.
  if (!app.isPackaged) app.dock?.setIcon(path.join(__dirname, "..", "build", "icon.png"));
  menuBar.show();
  // At login only the menu bar item appears. The hidden page still hears calls.
  await createWindow({ show: !process.argv.includes(AT_LOGIN) });
  setup?.closeWindow();

  app.on("activate", showMainWindow);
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
