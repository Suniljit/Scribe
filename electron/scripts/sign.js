const { execFileSync } = require("node:child_process");
const path = require("node:path");

// Signs the app without an Apple certificate, so it runs on the Mac that built it.
// Packaging changes Electron's bundle, which breaks the signature it came with, and
// macOS ties the microphone and system-audio permissions to a valid one.
exports.default = function sign(context) {
  if (context.electronPlatformName !== "darwin") return;
  const app = path.join(context.appOutDir, `${context.packager.appInfo.productFilename}.app`);
  execFileSync("codesign", ["--force", "--deep", "--sign", "-", app], { stdio: "inherit" });
};
