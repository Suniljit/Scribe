const { Menu, Tray } = require("electron");
const path = require("node:path");

// macOS picks up the @2x files and recolors them to suit the menu bar.
const IDLE_ICON = path.join(__dirname, "idleTemplate.png");
const RECORDING_ICON = path.join(__dirname, "recordingTemplate.png");

function formatTime(ms) {
  const seconds = Math.floor(ms / 1000);
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

/** Scribe's item in the macOS menu bar. It offers to start a recording, and
 * while one runs shows its time, Pause and Stop. Nothing runs in between. */
function createMenuBar({ startRecording, stopRecording, showMainWindow, markMoment, togglePause, openNote, quit }) {
  let tray = null;
  let timer = null;
  let startedAt = null;
  let pausedAt = null;
  // The keys for each, if they could be set up.
  let markShortcut = null;
  let noteShortcut = null;
  let isStopping = false;

  function setTitle(text) {
    // Fixed-width digits keep the icons beside it from shifting every second.
    tray.setTitle(text && ` ${text}`, { fontType: "monospacedDigit" });
  }

  function tick() {
    const elapsed = Math.max(0, (pausedAt ?? Date.now()) - startedAt);
    if (pausedAt !== null) {
      setTitle(`Paused ${formatTime(elapsed)}`);
      return;
    }
    setTitle(formatTime(elapsed));
    timer = setTimeout(tick, 1000 - (elapsed % 1000));
  }

  // A shortcut shown beside an item is registered elsewhere.
  function shown(shortcut) {
    return { accelerator: shortcut ?? undefined, registerAccelerator: false };
  }

  function recordingItems() {
    const enabled = !isStopping;
    return [
      { label: "Mark Moment", enabled, click: markMoment, ...shown(markShortcut) },
      { label: "Write a Note", click: openNote, ...shown(noteShortcut) },
      { label: pausedAt === null ? "Pause Recording" : "Resume Recording", enabled, click: togglePause },
      { label: isStopping ? "Stopping…" : "Stop Recording", enabled, click: stop },
    ];
  }

  function setMenu() {
    if (!tray) return;
    const idle = startedAt === null;
    tray.setContextMenu(
      Menu.buildFromTemplate([
        ...(idle ? [{ label: "Start Recording", click: startRecording }] : recordingItems()),
        { type: "separator" },
        { label: "Open Scribe", click: showMainWindow },
        ...(idle ? [{ label: "Quit Scribe", click: quit }] : []),
      ]),
    );
  }

  // Saving a long recording takes a while, so show that the click worked.
  function stop() {
    clearTimeout(timer);
    setTitle("Stopping…");
    isStopping = true;
    setMenu();
    stopRecording();
  }

  function render() {
    clearTimeout(timer);
    isStopping = false;
    const idle = startedAt === null;
    tray.setImage(idle ? IDLE_ICON : RECORDING_ICON);
    tray.setToolTip(idle ? "Scribe" : "Scribe is recording");
    setMenu();
    if (idle) setTitle("");
    else tick();
  }

  return {
    show() {
      if (tray) return;
      tray = new Tray(IDLE_ICON);
      render();
    },
    setMarkShortcut(next) {
      markShortcut = next;
      setMenu();
    },
    setNoteShortcut(next) {
      noteShortcut = next;
      setMenu();
    },
    /** When the current recording started, moved later by any pauses, or `null`
     * when there is none. `nextPausedAt` is `null` unless it is paused. */
    setTime(next, nextPausedAt) {
      if (next === startedAt && nextPausedAt === pausedAt) return;
      startedAt = next;
      pausedAt = nextPausedAt;
      if (tray) render();
    },
  };
}

module.exports = { createMenuBar };
