const { app, BrowserWindow, dialog } = require("electron");
const { installBackend } = require("./backend");

const SETUP_PAGE = `<body style="font: 15px system-ui; padding: 24px; text-align: center">
<h3>Setting up Scribe</h3><p>Downloading what Scribe needs to run. This can take several minutes, and only
happens the first time or after an update.</p></body>`;

// Installs the packaged app's Python packages, showing a window if it takes a while.
// If that fails, says so and quits. The caller closes the window once its own is open.
async function setUpBackend() {
  let window = null;
  const timer = setTimeout(() => {
    window = new BrowserWindow({ width: 440, height: 200, resizable: false, title: "Scribe" });
    window.loadURL(`data:text/html,${encodeURIComponent(SETUP_PAGE)}`);
  }, 2000);

  let quitting = false;
  const { child, done } = installBackend(app.getPath("userData"));
  const stop = () => {
    quitting = true;
    child.kill();
  };
  app.on("before-quit", stop);
  const installed = await done;
  app.removeListener("before-quit", stop);
  clearTimeout(timer);

  if (!installed && !quitting) {
    dialog.showErrorBox(
      "Scribe could not be set up",
      "Installing its Python packages failed. Make sure 'uv' is installed and you are online, then open Scribe again.",
    );
    app.quit();
  }
  return {
    installed: installed && !quitting,
    closeWindow() {
      if (window && !window.isDestroyed()) window.close();
    },
  };
}

module.exports = { setUpBackend };
