const { globalShortcut } = require("electron");

/** A keyboard shortcut that works from any app, taken from other apps only while
 * recording. `onChange` is told which keys are in effect, or `null`. */
function createRecordingShortcut(press, onChange) {
  let shortcut = "";
  let recording = false;
  let registered = null;

  function update() {
    const wanted = recording && shortcut ? shortcut : null;
    if (wanted === registered) return;
    if (registered) globalShortcut.unregister(registered);
    registered = null;
    if (wanted) {
      if (globalShortcut.register(wanted, press)) registered = wanted;
      else console.warn(`[shortcuts] could not register ${wanted}`);
    }
    onChange(registered);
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
  };
}

module.exports = { createRecordingShortcut };
