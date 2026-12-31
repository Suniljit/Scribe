const { BrowserWindow, screen } = require("electron");
const { createRecordingShortcut } = require("./recording-shortcut");

const WIDTH = 340;
const HEIGHT = 260;
const MARGIN = 16;

/** The small box for typing notes on the meeting being recorded, without
 * leaving the call's window. It shows the page at `pageUrl`, which saves the
 * notes. `onShortcut` is told which keys open it, or `null`. */
function createNoteWindow({ pageUrl, onShortcut }) {
  let recordingId = null;
  let note = null; // { window, recordingId }
  let bounds = null; // Where the user last left it.

  function close() {
    // Not destroy(), so that the page can save what it has not yet.
    note?.window.close();
  }

  function open() {
    const { workArea } = screen.getDisplayNearestPoint(screen.getCursorScreenPoint());
    const window = new BrowserWindow({
      width: WIDTH,
      height: HEIGHT,
      x: workArea.x + workArea.width - WIDTH - MARGIN,
      y: workArea.y + MARGIN,
      ...bounds,
      minWidth: 240,
      minHeight: 160,
      // A panel takes the keyboard without bringing Scribe in front of the call.
      type: process.platform === "darwin" ? "panel" : undefined,
      frame: false,
      minimizable: false,
      maximizable: false,
      fullscreenable: false,
      skipTaskbar: true,
      show: false,
      title: "Scribe notes",
    });
    note = { window, recordingId };
    // Keeps the title above, not the page's.
    window.on("page-title-updated", (event) => event.preventDefault());
    window.setAlwaysOnTop(true, "floating");
    window.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true, skipTransformProcessType: true });
    // Asks to be left out of screen sharing. Not every screen recorder obeys.
    window.setContentProtection(true);
    window.once("ready-to-show", () => window.show());
    window.on("close", () => {
      bounds = window.getBounds();
    });
    window.on("closed", () => {
      if (note?.window === window) note = null;
    });
    const url = new URL(pageUrl);
    url.searchParams.set("note", recordingId);
    window.loadURL(url.href);
  }

  /** Opens the box, brings the keyboard to it, or closes it if it has it. */
  function toggle() {
    if (note?.window.isFocused()) close();
    else if (note && (!recordingId || note.recordingId === recordingId)) note.window.show();
    else if (recordingId) {
      close();
      note = null;
      open();
    }
  }

  const shortcut = createRecordingShortcut(toggle, onShortcut);

  return {
    toggle,
    setShortcut: shortcut.setShortcut,
    /** The meeting being recorded, or `null`. The box stays open after its
     * recording ends, as the user may be mid-sentence. */
    setRecording(next) {
      recordingId = next;
      if (next && note && note.recordingId !== next) close();
      shortcut.setRecording(next !== null);
    },
  };
}

module.exports = { createNoteWindow };
