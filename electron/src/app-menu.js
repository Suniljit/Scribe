const { Menu } = require("electron");

/** The menu at the top of the screen, which gives Scribe's own window its
 * shortcuts. The other menus are the ones macOS apps normally have. */
function setAppMenu({ newRecording, search, toggleNotes }) {
  Menu.setApplicationMenu(
    Menu.buildFromTemplate([
      ...(process.platform === "darwin" ? [{ role: "appMenu" }] : []),
      {
        label: "File",
        submenu: [
          { label: "New Recording", accelerator: "CommandOrControl+N", click: newRecording },
          { label: "Search All Meetings", accelerator: "CommandOrControl+K", click: search },
          { label: "Show or Hide My Notes", accelerator: "CommandOrControl+Shift+N", click: toggleNotes },
          { type: "separator" },
          { role: "close" },
        ],
      },
      { role: "editMenu" },
      { role: "viewMenu" },
      { role: "windowMenu" },
    ]),
  );
}

module.exports = { setAppMenu };
