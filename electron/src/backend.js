const { spawn } = require("node:child_process");
const path = require("node:path");
const http = require("node:http");
const os = require("node:os");

const BACKEND_PORT = 8001;
const MIN_RUN_MS = 30000;
const HEALTH_URL = `http://127.0.0.1:${BACKEND_PORT}/api/health`;

function backendDir(isPackaged) {
  return isPackaged ? path.join(process.resourcesPath, "backend") : path.join(__dirname, "..", "..", "backend");
}

function checkHealth() {
  return new Promise((resolve) => {
    const req = http.get(HEALTH_URL, (res) => {
      resolve(res.statusCode === 200);
      res.resume();
    });
    req.on("error", () => resolve(false));
    req.setTimeout(1000, () => {
      req.destroy();
      resolve(false);
    });
  });
}

async function waitForBackend(timeoutMs = 120000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    if (await checkHealth()) return true;
    await new Promise((r) => setTimeout(r, 500));
  }
  return false;
}

// Apps opened from Finder don't get the shell's PATH, so add where uv, ffmpeg and
// Ollama are usually installed.
const TOOL_DIRS = [
  path.join(os.homedir(), ".local", "bin"),
  path.join(os.homedir(), ".cargo", "bin"),
  "/opt/homebrew/bin",
  "/usr/local/bin",
];

// The packaged app must not write inside its own bundle: that breaks its signature,
// and an update would delete the user's recordings. Everything goes in `userData`.
function packagedEnv(userData) {
  return {
    ...process.env,
    PATH: [process.env.PATH, ...TOOL_DIRS].join(path.delimiter),
    PYTHONPYCACHEPREFIX: path.join(userData, "pycache"),
    SCRIBE_ENV_FILE: path.join(userData, ".env"),
    TRANSCRIBE_DATA_DIR: path.join(userData, "data"),
    UV_PROJECT_ENVIRONMENT: path.join(userData, "venv"),
  };
}

// uv manages the Python venv and dependencies; must be installed on the host machine.
function spawnUv(args, isPackaged, userData) {
  const child = spawn("uv", args, {
    cwd: backendDir(isPackaged),
    env: isPackaged ? packagedEnv(userData) : process.env,
    stdio: "pipe",
  });

  child.stdout.on("data", (d) => process.stdout.write(`[backend] ${d}`));
  child.stderr.on("data", (d) => process.stderr.write(`[backend] ${d}`));
  // Without a listener, a missing uv crashes the app.
  child.on("error", (err) => console.error(`[backend] ${err.message}`));

  return child;
}

// Installs the packaged app's Python dependencies, which it doesn't ship with.
// Takes minutes the first time and is almost instant once they're in place.
function installBackend(userData) {
  const child = spawnUv(["sync", "--frozen", "--no-dev"], true, userData);
  const done = new Promise((resolve) => {
    child.on("error", () => resolve(false));
    child.on("close", (code) => resolve(code === 0));
  });
  return { child, done };
}

function startBackend(isPackaged, userData) {
  const flags = isPackaged ? ["--frozen", "--no-dev"] : [];
  return spawnUv(["run", ...flags, "uvicorn", "app.main:app", "--port", String(BACKEND_PORT)], isPackaged, userData);
}

/** Starts the backend, and starts it again if it dies. The new one restores any
 * recording that was cut off. */
function keepBackendRunning(isPackaged, userData) {
  let stopped = false;
  let child = null;
  function start() {
    const startedAt = Date.now();
    child = startBackend(isPackaged, userData);
    child.on("exit", async (code, signal) => {
      // Healthy without this one: another backend already has the port.
      if (stopped || (await checkHealth()) || stopped) return;
      console.error(`[backend] stopped unexpectedly (${signal ?? code})`);
      // One that dies this soon would only do so again.
      if (Date.now() - startedAt > MIN_RUN_MS) start();
    });
  }
  start();
  return {
    stop() {
      stopped = true;
      child.kill();
    },
  };
}

module.exports = { installBackend, keepBackendRunning, waitForBackend, BACKEND_PORT };
