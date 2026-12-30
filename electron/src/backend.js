const { app } = require("electron");
const { spawn } = require("node:child_process");
const path = require("node:path");

const BACKEND_PORT = 8001;
const MIN_RUN_MS = 30000;
const HEALTH_URL = `http://127.0.0.1:${BACKEND_PORT}/api/health`;

function backendDir(isPackaged) {
  return isPackaged ? path.join(process.resourcesPath, "backend") : path.join(__dirname, "..", "..", "backend");
}

// Null while the backend isn't answering yet.
async function checkHealth() {
  try {
    const res = await fetch(HEALTH_URL, { signal: AbortSignal.timeout(1000) });
    if (res.ok) return { ready: true };
    // It runs, but refuses to use the data folder, and says why.
    if (res.status === 503) return { ready: false, problem: (await res.json()).detail };
  } catch {
    // Not started yet.
  }
  return null;
}

async function waitForBackend(timeoutMs = 120000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    const health = await checkHealth();
    if (health) return health;
    await new Promise((r) => setTimeout(r, 500));
  }
  return { ready: false };
}

// The packaged app must not write inside its own bundle: that breaks its signature,
// and an update would delete the user's recordings. Everything goes in `userData`.
function packagedEnv(userData) {
  return {
    ...process.env,
    PYTHONPYCACHEPREFIX: path.join(userData, "pycache"),
    SCRIBE_ENV_FILE: path.join(userData, ".env"),
    SCRIBE_VERSION: app.getVersion(),
    TRANSCRIBE_DATA_DIR: path.join(userData, "data"),
    UV_PROJECT_ENVIRONMENT: path.join(userData, "venv"),
    SCRIBE_SUMMARIZER_ENV: path.join(userData, "summarizer-venv"),
    // Not the Mac's own Python, so that every Mac runs the same one.
    UV_PYTHON_INSTALL_DIR: path.join(userData, "python"),
    UV_PYTHON_PREFERENCE: "only-managed",
  };
}

// uv manages Python and its packages. The packaged app ships its own copy, while
// running from the repo needs it installed.
function spawnUv(args, isPackaged, userData) {
  const uv = isPackaged ? path.join(process.resourcesPath, "uv", "uv") : "uv";
  const child = spawn(uv, args, {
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

// Installs Python and the packaged app's dependencies, which it doesn't ship with.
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
