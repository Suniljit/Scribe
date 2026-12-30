const { BrowserWindow, globalShortcut, screen } = require("electron");
const path = require("node:path");

const WIDTH = 240;
const HEIGHT = 64;
const MARGIN = 16;
const NOTICE_MS = 1800;

function formatTime(seconds) {
  const whole = Math.floor(seconds);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

/** The keyboard shortcut that flags a moment from any app, and the small notice
 * that says it worked. The shortcut is taken from other apps only while
 * recording. `requestMark` asks the page to save the mark. `onShortcut` is told
 * which keys are in effect, or `null`. */
function createMarkMoment({ requestMark, onShortcut }) {
  let shortcut = "";
  let recording = false;
  let registered = null;
  let notice = null; // { window, timer }

  function closeNotice() {
    if (!notice) return;
    const { window, timer } = notice;
    notice = null;
    clearTimeout(timer);
    if (!window.isDestroyed()) window.destroy();
  }

  function update() {
    const wanted = recording && shortcut ? shortcut : null;
    if (wanted === registered) return;
    if (registered) globalShortcut.unregister(registered);
    registered = null;
    if (wanted) {
      if (globalShortcut.register(wanted, requestMark)) registered = wanted;
      else console.warn(`[marks] could not register ${wanted}`);
    }
    onShortcut(registered);
  }

  /** Says the moment at `at` seconds was marked, or that it wasn't if `null`. */
  function confirm(at) {
    closeNotice();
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
      focusable: false,
      skipTaskbar: true,
      show: false,
      title: "Scribe",
    });
    notice = { window, timer: setTimeout(closeNotice, NOTICE_MS) };
    window.setAlwaysOnTop(true, "screen-saver");
    window.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true, skipTransformProcessType: true });
    // It shouldn't get in the way of the call, or show in a shared screen.
    window.setIgnoreMouseEvents(true);
    window.setContentProtection(true);
    window.once("ready-to-show", () => window.showInactive());
    const message = at === null ? "Couldn't mark that moment" : `Marked at ${formatTime(at)}`;
    window.loadFile(path.join(__dirname, "mark-notice.html"), { query: { message } });
  }

  return {
    setShortcut(next) {
      shortcut = next;
      update();
    },
    setRecording(next) {
      recording = next;
      update();
    },
    confirm,
  };
}

module.exports = { createMarkMoment };
