const { Menu, Tray } = require("electron");
const path = require("node:path");

// macOS picks up the @2x file and recolors both to suit the menu bar.
const ICON = path.join(__dirname, "recordingTemplate.png");

function formatTime(ms) {
  const seconds = Math.floor(ms / 1000);
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

/** Shows the recording time and a Stop button in the macOS menu bar. It exists
 * only while recording, so it costs nothing the rest of the time. */
function createRecordingTray({ stopRecording, showMainWindow }) {
  let tray = null;
  let timer = null;
  let startedAt = null;

  function setTitle(text) {
    // Fixed-width digits keep the icons beside it from shifting every second.
    tray.setTitle(` ${text}`, { fontType: "monospacedDigit" });
  }

  function tick() {
    const elapsed = Math.max(0, Date.now() - startedAt);
    setTitle(formatTime(elapsed));
    timer = setTimeout(tick, 1000 - (elapsed % 1000));
  }

  function setMenu(stopping) {
    tray.setContextMenu(
      Menu.buildFromTemplate([
        { label: stopping ? "Stopping…" : "Stop Recording", enabled: !stopping, click: stop },
        { type: "separator" },
        { label: "Open Scribe", click: showMainWindow },
      ]),
    );
  }

  // Saving a long recording takes a while, so show that the click worked.
  function stop() {
    clearTimeout(timer);
    setTitle("Stopping…");
    setMenu(true);
    stopRecording();
  }

  return {
    /** When the current recording started, or `null` when there is none. */
    setStartedAt(next) {
      if (next === startedAt) return;
      startedAt = next;
      clearTimeout(timer);
      if (startedAt === null) {
        tray.destroy();
        tray = null;
        return;
      }
      if (!tray) {
        tray = new Tray(ICON);
        tray.setToolTip("Scribe is recording");
      }
      setMenu(false);
      tick();
    },
  };
}

module.exports = { createRecordingTray };
