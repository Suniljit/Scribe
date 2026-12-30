const { BrowserWindow, ipcMain, screen } = require("electron");
const path = require("node:path");
const { BACKEND_PORT } = require("./backend");

const EVENTS_URL = `ws://127.0.0.1:${BACKEND_PORT}/api/calls/events`;
// Sent by backend/app/routers/calls.py when this Mac can't detect calls.
const CLOSE_UNAVAILABLE = 4501;
const RETRY_MS = 5000;
const START_TIMEOUT_MS = 10000;
const CONFIRMATION_MS = 2000;
const WIDTH = 380;
const HEIGHT = 124;
const MARGIN = 16;

/** Asks whether to record when the backend sees a call start (ADR 0010).
 * `startRecording` asks the main window to record; `showMainWindow` brings it
 * forward so the user can see why a recording didn't start. */
function createCallPrompt({ startRecording, showMainWindow }) {
  let enabled = false;
  let recording = false;
  let socket = null;
  let retryTimer = null;
  let prompt = null; // { window, app, timer }

  function closePrompt() {
    if (!prompt) return;
    const { window, timer } = prompt;
    prompt = null;
    clearTimeout(timer);
    if (!window.isDestroyed()) window.destroy();
  }

  function openPrompt(appName) {
    closePrompt();
    const { workArea } = screen.getDisplayNearestPoint(screen.getCursorScreenPoint());
    const window = new BrowserWindow({
      width: WIDTH,
      height: HEIGHT,
      x: workArea.x + workArea.width - WIDTH - MARGIN,
      y: workArea.y + MARGIN,
      // A panel can sit over a full-screen call without taking focus from it.
      type: process.platform === "darwin" ? "panel" : undefined,
      frame: false,
      resizable: false,
      minimizable: false,
      maximizable: false,
      fullscreenable: false,
      skipTaskbar: true,
      show: false,
      title: "Scribe",
      webPreferences: {
        preload: path.join(__dirname, "call-prompt-preload.js"),
        contextIsolation: true,
        nodeIntegration: false,
      },
    });
    prompt = { window, app: appName, timer: null };
    window.setAlwaysOnTop(true, "screen-saver");
    window.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true, skipTransformProcessType: true });
    window.once("ready-to-show", () => window.showInactive());
    window.on("closed", () => {
      if (prompt?.window === window) closePrompt();
    });
    window.loadFile(path.join(__dirname, "call-prompt.html"), { query: { app: appName } });
  }

  function handleEvent({ type, app }) {
    if (type === "started" && !recording) openPrompt(app);
    // Once Record is pressed, the prompt closes by itself.
    if (type === "ended" && prompt?.app === app && !prompt.timer) closePrompt();
  }

  function connect() {
    clearTimeout(retryTimer);
    const ws = new WebSocket(EVENTS_URL);
    socket = ws;
    ws.onmessage = (event) => {
      if (socket === ws) handleEvent(JSON.parse(event.data));
    };
    ws.onclose = (event) => {
      if (socket !== ws) return;
      socket = null;
      if (event.code === CLOSE_UNAVAILABLE) console.warn(`[calls] ${event.reason}`);
      else if (enabled) retryTimer = setTimeout(connect, RETRY_MS);
    };
  }

  function disconnect() {
    clearTimeout(retryTimer);
    const ws = socket;
    socket = null;
    ws?.close();
    closePrompt();
  }

  ipcMain.on("call-prompt:answer", (event, answer) => {
    if (event.sender !== prompt?.window.webContents || prompt.timer) return;
    if (answer !== "record") {
      closePrompt();
      return;
    }
    prompt.timer = setTimeout(() => {
      closePrompt();
      showMainWindow();
    }, START_TIMEOUT_MS);
    startRecording();
  });

  return {
    setEnabled(next) {
      if (next === enabled) return;
      enabled = next;
      if (enabled) connect();
      else disconnect();
    },
    setRecording(next) {
      if (next === recording) return;
      recording = next;
      if (!recording || !prompt) return;
      if (!prompt.timer) {
        closePrompt(); // Recording was started from the main window instead.
        return;
      }
      clearTimeout(prompt.timer);
      prompt.window.webContents.send("call-prompt:recording");
      prompt.timer = setTimeout(closePrompt, CONFIRMATION_MS);
    },
  };
}

module.exports = { createCallPrompt };
