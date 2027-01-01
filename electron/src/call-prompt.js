const { BrowserWindow, ipcMain, screen } = require("electron");
const path = require("node:path");
const { BACKEND_PORT } = require("./backend");

const EVENTS_URL = `ws://127.0.0.1:${BACKEND_PORT}/api/calls/events`;
const LIBRARY_URL = `http://127.0.0.1:${BACKEND_PORT}/api/library`;
// Sent by backend/app/routers/calls.py when this Mac can't detect calls.
const CLOSE_UNAVAILABLE = 4501;
const RETRY_MS = 5000;
const START_TIMEOUT_MS = 10000;
const CONFIRMATION_MS = 2000;
const STOPPED_NOTICE_MS = 5000;
// After losing the backend mid-recording, how long to wait for it to report the
// call again before treating the call as over.
const CALL_MISSING_MS = 30000;
const WIDTH = 380;
const HEIGHT = 124;
const MARGIN = 16;

// The projects a call can be recorded into. The prompt works without them.
async function sendProjects(window) {
  try {
    const { projects } = await (await fetch(LIBRARY_URL)).json();
    if (!window.isDestroyed()) window.webContents.send("call-prompt:projects", projects);
  } catch (error) {
    console.warn(`[calls] Couldn't list projects: ${error.message}`);
  }
}

/** Asks whether to record when the backend sees a call start, and stops that
 * recording when the call ends (ADR 0012). `startRecording` and `stopRecording`
 * ask the main window to do so; `showMainWindow` brings it forward so the user
 * can see why a recording didn't start. */
function createCallPrompt({ startRecording, stopRecording, showMainWindow }) {
  let enabled = false;
  let recording = false;
  let socket = null;
  let retryTimer = null;
  let prompt = null; // { window, app, timer }
  // The call the user chose to record: { app, ended, missingTimer }. Recordings
  // started from the main window have none, so they run until stopped by hand.
  let recordedCall = null;

  function closePrompt() {
    if (!prompt) return;
    const { window, timer } = prompt;
    prompt = null;
    clearTimeout(timer);
    if (!window.isDestroyed()) window.destroy();
  }

  function forgetCall() {
    clearTimeout(recordedCall?.missingTimer);
    recordedCall = null;
    if (!enabled) disconnect();
  }

  function endRecordedCall() {
    if (recording) {
      recordedCall.ended = true;
      stopRecording();
    } else if (prompt?.timer) {
      recordedCall.ended = true; // Still starting: stop as soon as it has.
    } else {
      forgetCall(); // It never started.
    }
  }

  function openWindow(appName, state) {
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
    if (state === "ask") window.webContents.once("did-finish-load", () => sendProjects(window));
    window.loadFile(path.join(__dirname, "call-prompt.html"), { query: { app: appName, state } });
  }

  function handleEvent({ type, app }) {
    if (app === recordedCall?.app) {
      if (type === "started") clearTimeout(recordedCall.missingTimer);
      else endRecordedCall();
    }
    if (type === "started" && !recording && enabled) openWindow(app, "ask");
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
      else if (enabled || recordedCall) retryTimer = setTimeout(connect, RETRY_MS);
      if (recordedCall) {
        clearTimeout(recordedCall.missingTimer);
        recordedCall.missingTimer = setTimeout(endRecordedCall, CALL_MISSING_MS);
      }
    };
  }

  function disconnect() {
    clearTimeout(retryTimer);
    const ws = socket;
    socket = null;
    ws?.close();
    closePrompt();
  }

  ipcMain.on("call-prompt:answer", (event, answer, projectId) => {
    if (event.sender !== prompt?.window.webContents || prompt.timer) return;
    if (answer !== "record") {
      closePrompt();
      return;
    }
    clearTimeout(recordedCall?.missingTimer);
    recordedCall = { app: prompt.app, ended: false, missingTimer: null };
    prompt.timer = setTimeout(() => {
      closePrompt();
      if (recordedCall?.ended) forgetCall();
      showMainWindow();
    }, START_TIMEOUT_MS);
    startRecording(projectId);
  });

  return {
    setEnabled(next) {
      if (next === enabled) return;
      enabled = next;
      if (!enabled) {
        closePrompt();
        // Keep watching for the end of a call being recorded.
        if (!recordedCall) disconnect();
      } else if (!socket) {
        connect();
      }
    },
    setRecording(next) {
      if (next === recording) return;
      recording = next;
      if (!recording) {
        const call = recordedCall;
        if (call) forgetCall();
        if (call?.ended) {
          openWindow(call.app, "stopped");
          prompt.timer = setTimeout(closePrompt, STOPPED_NOTICE_MS);
        }
        return;
      }
      if (recordedCall?.ended) stopRecording();
      if (!prompt) return;
      if (!prompt.timer || !recordedCall) {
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
