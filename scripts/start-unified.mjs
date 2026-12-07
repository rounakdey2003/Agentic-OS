import { spawn } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";

const ROOT_DIR = process.cwd();
const BACKEND_DIR = path.join(ROOT_DIR, "backend");

const args = process.argv.slice(2);
const mode = args[0] === "start" ? "start" : "dev";

function getArgPort(argv) {
  for (let i = 0; i < argv.length; i += 1) {
    if ((argv[i] === "--port" || argv[i] === "-p") && argv[i + 1]) {
      return argv[i + 1];
    }
  }
  return process.env.PORT || "3000";
}

const publicPort = getArgPort(args.slice(1));
const internalBackendPort = process.env.BACKEND_INTERNAL_PORT || "18000";
const backendInternalUrl = `http://127.0.0.1:${internalBackendPort}`;

function resolveSitePackages() {
  const libDir = path.join(BACKEND_DIR, ".venv", "lib");
  if (fs.existsSync(libDir)) {
    const pyDirs = fs
      .readdirSync(libDir)
      .filter((entry) => entry.startsWith("python"))
      .sort()
      .reverse();
    for (const pyDir of pyDirs) {
      const sp = path.join(libDir, pyDir, "site-packages");
      if (fs.existsSync(sp)) return sp;
    }
  }
  const winSp = path.join(BACKEND_DIR, ".venv", "Lib", "site-packages");
  if (fs.existsSync(winSp)) return winSp;
  return "";
}

function waitForBackend(url, timeoutMs = 15000) {
  const startedAt = Date.now();
  return new Promise((resolve) => {
    const check = () => {
      const req = http.get(url, (res) => {
        res.resume();
        resolve(true);
      });
      req.on("error", () => {
        if (Date.now() - startedAt >= timeoutMs) {
          resolve(false);
        } else {
          setTimeout(check, 250);
        }
      });
      req.setTimeout(1000, () => {
        req.destroy();
      });
    };
    check();
  });
}

const sitePackages = resolveSitePackages();
const pythonPathParts = [BACKEND_DIR, sitePackages, process.env.PYTHONPATH].filter(Boolean);
const pythonEnv = {
  ...process.env,
  PYTHONPATH: pythonPathParts.join(path.delimiter),
};

const pythonBin = process.platform === "win32" ? "python" : "python3";

console.log(`[Agentic OS] Starting unified backend + frontend on http://localhost:${publicPort}`);

const backendProc = spawn(
  pythonBin,
  ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", internalBackendPort],
  {
    cwd: BACKEND_DIR,
    env: pythonEnv,
    stdio: ["ignore", "pipe", "pipe"],
  }
);

backendProc.stdout.on("data", (chunk) => {
  process.stdout.write(`[backend] ${chunk}`);
});
backendProc.stderr.on("data", (chunk) => {
  process.stderr.write(`[backend] ${chunk}`);
});

let frontendProc = null;
let shuttingDown = false;

function shutdown(code = 0) {
  if (shuttingDown) return;
  shuttingDown = true;
  if (frontendProc && !frontendProc.killed) {
    frontendProc.kill("SIGTERM");
  }
  if (!backendProc.killed) {
    backendProc.kill("SIGTERM");
  }
  setTimeout(() => process.exit(code), 300);
}

process.on("SIGINT", () => shutdown(0));
process.on("SIGTERM", () => shutdown(0));

backendProc.on("exit", (code) => {
  if (!shuttingDown) {
    console.error(`[Agentic OS] Backend exited unexpectedly (code ${code ?? 1}).`);
    shutdown(code ?? 1);
  }
});

const ready = await waitForBackend(`${backendInternalUrl}/api/health`);
if (!ready && !shuttingDown) {
  console.warn("[Agentic OS] Backend health check timed out; starting Next.js anyway.");
}

const nextBin = path.join(
  ROOT_DIR,
  "node_modules",
  ".bin",
  process.platform === "win32" ? "next.cmd" : "next"
);

frontendProc = spawn(nextBin, [mode, "--port", publicPort], {
  cwd: ROOT_DIR,
  env: {
    ...process.env,
    BACKEND_INTERNAL_URL: backendInternalUrl,
  },
  stdio: "inherit",
});

frontendProc.on("exit", (code) => {
  if (!shuttingDown) {
    shutdown(code ?? 0);
  }
});

