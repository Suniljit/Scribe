const { BrowserWindow, ipcMain, screen } = require("electron");
const path = require("node:path");

const WIDTH = 380;
const HEIGHT = 124;
const MARGIN = 16;

/** The "Still recording?" panel, shown over other apps when a recording has been
 * silent for a long time. The page decides when (lib/quietReminder.ts).
 * `keepRecording` and `stopRecording` pass the answer back to it. */
function createQuietReminder({ keepRecording, stopRecording }) {
  let window = null;

  function close() {
    const open = window;
    window = null;
    if (open && !open.isDestroyed()) open.destroy();
  }

  /** `minutes` of silence so far, or `null` to close the panel. An open panel
   * keeps the figure it opened with. */
  function update(minutes) {
    if (minutes === null) {
      close();
      return;
    }
    if (window) return;
    const { workArea } = screen.getDisplayNearestPoint(screen.getCursorScreenPoint());
    const opened = new BrowserWindow({
      width: WIDTH,
      height: HEIGHT,
      x: workArea.x + workArea.width - WIDTH - MARGIN,
      y: workArea.y + MARGIN,
      // A panel can sit over a full-screen app without taking focus from it.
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
    window = opened;
    opened.setAlwaysOnTop(true, "screen-saver");
    opened.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true, skipTransformProcessType: true });
    // Not for others to see in a shared screen.
    opened.setContentProtection(true);
    opened.once("ready-to-show", () => opened.showInactive());
    opened.on("closed", () => {
      if (window === opened) window = null;
    });
    opened.loadFile(path.join(__dirname, "call-prompt.html"), {
      query: { state: "quiet", minutes: String(minutes) },
    });
  }

  // The call prompt listens on the same channel, for its own window.
  ipcMain.on("call-prompt:answer", (event, answer) => {
    if (event.sender !== window?.webContents) return;
    close();
    if (answer === "stop") stopRecording();
    else keepRecording();
  });

  return { update };
}

module.exports = { createQuietReminder };
