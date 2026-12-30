const { net, protocol } = require("electron");
const path = require("node:path");
const { pathToFileURL } = require("node:url");

// The built page is served from its own origin. From a file:// path it can't find
// its assets, which are at /assets, and the backend refuses its requests.
const PAGE_URL = "scribe://app/";
// In the packaged app this is Contents/Resources/frontend/dist.
const PAGE_DIR = path.join(__dirname, "..", "..", "frontend", "dist");

// Must run before the app is ready.
function registerPageScheme() {
  protocol.registerSchemesAsPrivileged([
    { scheme: "scribe", privileges: { standard: true, secure: true, supportFetchAPI: true, stream: true } },
  ]);
}

function servePage() {
  protocol.handle("scribe", (request) => {
    const file = path.join(PAGE_DIR, decodeURIComponent(new URL(request.url).pathname));
    if (!file.startsWith(PAGE_DIR + path.sep)) return new Response("Not found", { status: 404 });
    const target = file.endsWith(path.sep) ? path.join(file, "index.html") : file;
    return net.fetch(pathToFileURL(target).href);
  });
}

module.exports = { PAGE_URL, registerPageScheme, servePage };
