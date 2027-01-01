// Opens Scribe when the user logs in, so that it notices calls without being
// opened by hand. A LaunchAgent, because macOS's own login items can silently
// fail for an app that isn't signed by a registered developer.
const fs = require("node:fs");
const path = require("node:path");

const LABEL = "com.sunil.transcribe.login";
// Passed to Scribe when it is opened at login, so that no window appears.
const AT_LOGIN = "--opened-at-login";

const escape = (text) => text.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");

const plist = (appPath) => `<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/open</string>
    <string>-g</string>
    <string>${escape(appPath)}</string>
    <string>--args</string>
    <string>${AT_LOGIN}</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
</dict>
</plist>
`;

/** `exePath` is the program inside Scribe.app. `chosenPath` is a file that
 * exists once the default has been applied, so that turning it off sticks. */
function createLoginItem({ platform, packaged, exePath, agentsDir, chosenPath }) {
  const appPath = path.resolve(exePath, "../../..");
  // Run from the disk image, or from the copy macOS makes of a downloaded app
  // that wasn't moved: neither path is there at the next login.
  const movable = appPath.startsWith("/Volumes/") || appPath.includes("/AppTranslocation/");
  const available = platform === "darwin" && packaged && !movable;
  const file = path.join(agentsDir, `${LABEL}.plist`);

  const enabled = () => fs.existsSync(file);

  function set(on) {
    if (!available) return false;
    if (on) {
      fs.mkdirSync(agentsDir, { recursive: true });
      fs.writeFileSync(file, plist(appPath));
    } else {
      fs.rmSync(file, { force: true });
    }
    fs.mkdirSync(path.dirname(chosenPath), { recursive: true });
    fs.writeFileSync(chosenPath, "");
    return enabled();
  }

  /** On by default. Also follows the app if it was moved. */
  function apply() {
    if (available && (enabled() || !fs.existsSync(chosenPath))) set(true);
  }

  return { apply, set, state: () => ({ available, enabled: enabled() }) };
}

module.exports = { createLoginItem, AT_LOGIN };
