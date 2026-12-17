#!/usr/bin/env node
// ============================================================================
// Web-Vector launcher: one command to set everything up and start the whole project.
//
//   node scripts/launch.mjs            start everything (same as `npm start`)
//   node scripts/launch.mjs setup      only prepare: .env, Python venv, npm packages
//   node scripts/launch.mjs doctor     check the machine, change nothing
//   node scripts/launch.mjs stop       stop the Docker databases (docker compose stop)
//
// Flags:
//   --no-docker      do not touch Docker (use this when Postgres/Redis/Kafka/Mongo already run elsewhere)
//   --no-open        do not open the browser
//   --skip-install   do not run pip / npm install
//   --only=a,b       start only some of: api, worker, node, web
//   --dry-run        print what would happen, run nothing
//
// No dependencies: plain Node 20+. It never edits an existing Backend/.env and never prints secrets.
// ============================================================================

import { spawn, spawnSync } from "node:child_process";
import { createHash, randomBytes } from "node:crypto";
import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import http from "node:http";
import net from "node:net";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const BACKEND = join(ROOT, "Backend");
const WEB = join(ROOT, "Frontend", "web_app");
const ENV_FILE = join(BACKEND, ".env");
const ENV_EXAMPLE = join(BACKEND, ".env.example");
const VENV = join(BACKEND, ".venv");
const IS_WIN = process.platform === "win32";
const VENV_PY = IS_WIN ? join(VENV, "Scripts", "python.exe") : join(VENV, "bin", "python");
const STAMP = join(VENV, ".requirements.sha");

const argv = process.argv.slice(2);
const command = argv.find((a) => !a.startsWith("--")) ?? "start";
const flag = (name) => argv.includes(`--${name}`);
const option = (name) => argv.find((a) => a.startsWith(`--${name}=`))?.slice(name.length + 3);
const DRY = flag("dry-run");
const ONLY = option("only")?.split(",").map((s) => s.trim()).filter(Boolean);
const wants = (name) => !ONLY || ONLY.includes(name);

// ------------------------------------------------------------------ output
const COLOR = process.stdout.isTTY && !process.env.NO_COLOR;
const paint = (code) => (s) => (COLOR ? `\x1b[${code}m${s}\x1b[0m` : String(s));
const dim = paint("2");
const bold = paint("1");
const red = paint("31");
const green = paint("32");
const yellow = paint("33");
const cyan = paint("36");
const PREFIX_COLORS = { api: paint("36"), worker: paint("35"), node: paint("33"), web: paint("32"), docker: paint("34") };

const say = (s = "") => console.log(s);
const ok = (s) => say(`${green("✓")} ${s}`);
const warn = (s) => say(`${yellow("!")} ${s}`);
const bad = (s) => say(`${red("✗")} ${s}`);
const step = (s) => say(`\n${bold(s)}`);
const die = (s, hint) => {
  bad(s);
  if (hint) say(hint.split("\n").map((l) => `  ${l}`).join("\n"));
  process.exit(1);
};

// ------------------------------------------------------------------ helpers
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function run(cmd, args, opts = {}) {
  return spawnSync(cmd, args, { encoding: "utf8", windowsHide: true, ...opts });
}

// npm is npm.cmd on Windows, which Node only runs through a shell. The arguments here are fixed strings, never user input.
function npm(args, cwd) {
  if (DRY) return say(dim(`  would run: npm ${args.join(" ")}   (in ${cwd})`));
  const r = spawnSync("npm", args, { cwd, stdio: "inherit", shell: IS_WIN });
  if (r.status !== 0) die(`npm ${args.join(" ")} failed in ${cwd}`, "Check your internet connection, then run it again.");
}

function portOpen(port, ms = 700) {
  const attempt = (host) =>
    new Promise((resolveAttempt) => {
      const socket = net.connect({ port, host });
      const finish = (value) => {
        socket.destroy();
        resolveAttempt(value);
      };
      socket.setTimeout(ms, () => finish(false));
      socket.once("connect", () => finish(true));
      socket.once("error", () => finish(false));
    });
  return Promise.all([attempt("127.0.0.1"), attempt("::1")]).then(([a, b]) => a || b);
}

function httpGet(url, ms = 2000) {
  return new Promise((resolveGet) => {
    const req = http.get(url, { timeout: ms }, (res) => {
      let body = "";
      res.setEncoding("utf8");
      res.on("data", (c) => (body += c));
      res.on("end", () => resolveGet({ status: res.statusCode ?? 0, body }));
    });
    req.on("timeout", () => req.destroy());
    req.on("error", () => resolveGet(null));
  });
}

async function waitFor(label, check, timeoutMs) {
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    if (await check()) return true;
    await sleep(1000);
  }
  return false;
}

// ------------------------------------------------------------------ checks (each returns facts, prints nothing)
function nodeOk() {
  return Number(process.versions.node.split(".")[0]) >= 20;
}

function findPython() {
  const candidates = [];
  if (process.env.PYTHON) candidates.push([process.env.PYTHON, []]);
  if (IS_WIN) candidates.push(["py", ["-3"]]);
  candidates.push(["python3", []], ["python", []]);
  for (const [cmd, pre] of candidates) {
    const r = run(cmd, [...pre, "-c", "import sys;print('%d.%d' % sys.version_info[:2])"]);
    if (r.status !== 0 || r.error) continue;
    const [major, minor] = r.stdout.trim().split(".").map(Number);
    if (major === 3 && minor >= 11) return { cmd, pre, version: r.stdout.trim() };
  }
  return null;
}

function dockerState() {
  const version = run("docker", ["--version"]);
  if (version.error || version.status !== 0) return "missing";
  const info = run("docker", ["info"], { timeout: 20000 });
  return info.status === 0 ? "ready" : "stopped";
}

const DOCKER_HELP = IS_WIN
  ? "Install it with:  winget install -e --id Docker.DockerDesktop\nthen start Docker Desktop and run this again."
  : process.platform === "darwin"
    ? "Install it with:  brew install --cask docker\nthen open Docker and run this again."
    : "Install Docker Engine: https://docs.docker.com/engine/install/\nthen run this again.";

const INFRA = [
  { name: "Postgres (pgvector)", port: 5432 },
  { name: "Redis", port: 6379 },
  { name: "Kafka", port: 9092 },
  { name: "MongoDB", port: 27017 },
];

async function infraStatus() {
  const result = [];
  for (const svc of INFRA) result.push({ ...svc, up: await portOpen(svc.port) });
  return result;
}

/** Reads ONLY whether an LLM key is set (line by line, quotes and comments ignored). The value is never printed. */
function llmKeyPresent() {
  if (!existsSync(ENV_FILE)) return false;
  for (const line of readFileSync(ENV_FILE, "utf8").split(/\r?\n/)) {
    const m = line.match(/^\s*(?:export\s+)?(LLM_API_KEY|OPENROUTER_API_KEY|OPENAI_API_KEY)\s*=(.*)$/);
    if (!m) continue;
    const value = m[2].replace(/\s+#.*$/, "").trim().replace(/^["']|["']$/g, "").trim();
    if (value) return true;
  }
  return false;
}

const hashOf = (...files) => {
  const h = createHash("sha256");
  for (const f of files) h.update(existsSync(f) ? readFileSync(f) : "");
  return h.digest("hex");
};

// ------------------------------------------------------------------ setup steps
function ensureEnvFile() {
  if (existsSync(ENV_FILE)) {
    ok(`Backend/.env found ${dim("(left untouched)")}`);
  } else if (DRY) {
    say(dim("  would create Backend/.env from Backend/.env.example with a random JWT_SECRET"));
  } else {
    const example = readFileSync(ENV_EXAMPLE, "utf8").replace("__GENERATED__", randomBytes(32).toString("hex"));
    writeFileSync(ENV_FILE, example, { mode: 0o600 });
    ok("Created Backend/.env with a random JWT_SECRET");
  }
  if (!llmKeyPresent()) {
    warn(`No reply-model key yet. The dashboard works, but no replies are sent until you set ${bold("LLM_API_KEY")} in Backend/.env.`);
  } else {
    ok("Reply-model key is set");
  }
}

function ensurePython() {
  const python = findPython();
  if (!python) {
    die(
      "Python 3.11 or newer was not found.",
      IS_WIN ? "Install it with:  winget install -e --id Python.Python.3.12" : "Install Python 3.11+ from https://www.python.org/downloads/",
    );
  }
  if (!existsSync(VENV_PY)) {
    if (DRY) say(dim(`  would create the Python environment in Backend/.venv (using Python ${python.version})`));
    else {
      say(dim(`  creating Backend/.venv with Python ${python.version} ...`));
      const r = spawnSync(python.cmd, [...python.pre, "-m", "venv", VENV], { stdio: "inherit" });
      if (r.status !== 0) die("Could not create the Python environment.", "On Debian/Ubuntu: sudo apt install python3-venv");
    }
  }
  const want = hashOf(join(BACKEND, "requirements.txt"));
  const have = existsSync(STAMP) ? readFileSync(STAMP, "utf8").trim() : "";
  if (want === have && existsSync(VENV_PY)) {
    ok("Python packages are up to date");
    return;
  }
  if (flag("skip-install")) return warn("Python packages may be out of date (--skip-install)");
  if (DRY) return say(dim("  would run: pip install -r Backend/requirements.txt"));
  step("Installing Python packages (first run takes a minute)");
  const r = spawnSync(VENV_PY, ["-m", "pip", "install", "--disable-pip-version-check", "-r", join(BACKEND, "requirements.txt")], { stdio: "inherit" });
  if (r.status !== 0) die("pip install failed.", "Check your internet connection, then run this again.");
  mkdirSync(VENV, { recursive: true });
  writeFileSync(STAMP, want);
  ok("Python packages installed");
}

function ensureNodePackages() {
  const needs = [
    { label: "Node service", dir: ROOT, marker: join(ROOT, "node_modules", "tsx") },
    { label: "Dashboard", dir: WEB, marker: join(WEB, "node_modules", "next") },
  ];
  for (const n of needs) {
    if (existsSync(n.marker)) ok(`${n.label} packages installed`);
    else if (flag("skip-install")) warn(`${n.label} packages missing (--skip-install)`);
    else {
      step(`Installing ${n.label} packages`);
      npm(["install", "--no-audit", "--no-fund"], n.dir);
    }
  }
}

async function ensureInfra() {
  step("Databases and queue");
  let status = await infraStatus();
  if (status.every((s) => s.up)) return ok("Postgres, Redis, Kafka and MongoDB are already running");

  if (flag("no-docker")) {
    for (const s of status.filter((x) => !x.up)) warn(`${s.name} is not reachable on port ${s.port}`);
    return warn("Continuing without Docker (--no-docker). Parts of the app will not work until these are running.");
  }

  const docker = dockerState();
  if (DRY && docker !== "ready") return warn(`Docker is ${docker}: a real run would stop here and tell you how to fix it.`);
  if (docker === "missing") {
    die("Postgres, Redis, Kafka and MongoDB are needed, and Docker is not installed.", `${DOCKER_HELP}\nAlready run them yourself? Use:  npm start -- --no-docker`);
  }
  if (docker === "stopped") die("Docker is installed but not running.", "Start Docker Desktop, wait until it says running, then run this again.");

  if (DRY) return say(dim("  would run: docker compose up -d"));
  say(dim("  starting containers (the first run downloads images, which can take a few minutes) ..."));
  let r = spawnSync("docker", ["compose", "up", "-d"], { cwd: ROOT, stdio: "inherit" });
  if (r.status !== 0) r = spawnSync("docker-compose", ["up", "-d"], { cwd: ROOT, stdio: "inherit" });
  if (r.status !== 0) die("docker compose up failed.", "Scroll up for the reason. A common one: another program already uses port 5432, 6379, 9092 or 27017.");

  for (const svc of INFRA) {
    process.stdout.write(`  waiting for ${svc.name} ... `);
    const up = await waitFor(svc.name, () => portOpen(svc.port), svc.port === 9092 ? 120_000 : 60_000);
    say(up ? green("ready") : red("not reachable"));
  }
  status = await infraStatus();
  if (status.some((s) => !s.up)) warn("Some services did not come up. Check `docker compose ps` and `docker compose logs`.");
}

// ------------------------------------------------------------------ running processes
const children = [];
let shuttingDown = false;

function killTree(child) {
  if (!child.pid || child.exitCode !== null) return;
  try {
    if (IS_WIN) spawnSync("taskkill", ["/pid", String(child.pid), "/T", "/F"], { windowsHide: true });
    else process.kill(-child.pid, "SIGTERM");
  } catch {
    /* already gone */
  }
}

function shutdown(code = 0) {
  if (shuttingDown) process.exit(code);
  shuttingDown = true;
  say(`\n${bold("Stopping Web-Vector ...")}`);
  children.forEach((c) => killTree(c.child));
  say(dim("The databases keep running in Docker. Stop them with:  npm run stop"));
  setTimeout(() => process.exit(code), 400);
}

function launch(name, cmd, args, { cwd, env = {} }) {
  const paintName = PREFIX_COLORS[name] ?? ((s) => s);
  const label = paintName(name.padEnd(6));
  if (DRY) {
    say(dim(`  would start ${name}: ${cmd} ${args.join(" ")}   (in ${cwd})`));
    return null;
  }
  const child = spawn(cmd, args, {
    cwd,
    env: { ...process.env, PYTHONUNBUFFERED: "1", PYTHONIOENCODING: "utf-8", FORCE_COLOR: "0", ...env },
    stdio: ["ignore", "pipe", "pipe"],
    windowsHide: true,
    detached: !IS_WIN,
  });
  const forward = (stream) => {
    let buffer = "";
    stream.setEncoding("utf8");
    stream.on("data", (chunk) => {
      buffer += chunk;
      const lines = buffer.split(/\r?\n/);
      buffer = lines.pop() ?? "";
      for (const line of lines) if (line.trim()) console.log(`${label} ${line}`);
    });
  };
  forward(child.stdout);
  forward(child.stderr);
  child.on("error", (e) => console.log(`${label} ${red(`could not start: ${e.message}`)}`));
  child.on("exit", (code, signal) => {
    if (shuttingDown) return;
    console.log(`${label} ${red(`stopped (${signal ?? `exit code ${code}`})`)} ${dim("- the others keep running; fix the cause above and run npm start again")}`);
  });
  children.push({ name, child });
  return child;
}

const URLS = { web: "http://localhost:3000", api: "http://localhost:8000", node: "http://localhost:3001" };

async function assertPortsFree() {
  const wanted = [
    ["web", 3000],
    ["api", 8000],
    ["node", 3001],
  ].filter(([name]) => wants(name));
  for (const [name, port] of wanted) {
    if (await portOpen(port)) {
      if (DRY) {
        warn(`Port ${port} is in use right now, so a real run would stop here (${name}).`);
        continue;
      }
      die(`Port ${port} is already in use, so the ${name} service cannot start.`, `Something else (maybe an earlier Web-Vector run) is using it.\nClose that window, or on Windows find it with:  netstat -ano | findstr :${port}`);
    }
  }
}

async function start() {
  await assertPortsFree();
  step("Starting");
  const pythonEnv = { PYTHONPATH: BACKEND };

  if (wants("api")) {
    launch("api", VENV_PY, ["-m", "uvicorn", "FastAPI_WebAuth.Main:app", "--host", "127.0.0.1", "--port", "8000", "--reload", "--reload-dir", "FastAPI_WebAuth"], { cwd: BACKEND, env: pythonEnv });
  }
  if (wants("node")) {
    launch("node", process.execPath, [join(ROOT, "node_modules", "tsx", "dist", "cli.mjs"), "watch", "Backend/Node/Fastify/server.ts"], { cwd: ROOT });
  }
  if (wants("web")) {
    launch("web", process.execPath, [join(WEB, "node_modules", "next", "dist", "bin", "next"), "dev", "--port", "3000"], { cwd: WEB });
  }

  if (DRY) {
    if (wants("worker")) say(dim(`  would start worker: ${VENV_PY} -m FastAPI_WebAuth.Kafka.whatsapp_kafka   (after the API is ready)`));
    return say(dim("\nDry run only: nothing was started."));
  }

  process.on("SIGINT", () => shutdown(0));
  process.on("SIGTERM", () => shutdown(0));
  if (IS_WIN) process.on("SIGBREAK", () => shutdown(0));

  // The reply worker starts once the API is up, because the API creates the database tables on its first start.
  let health = null;
  if (wants("api")) {
    const apiUp = await waitFor("api", async () => {
      const r = await httpGet(`${URLS.api}/health`);
      if (r?.status === 200) {
        try {
          health = JSON.parse(r.body);
        } catch {
          health = { ok: true };
        }
      }
      return Boolean(health);
    }, 90_000);
    if (!apiUp) warn("The API did not answer within 90 seconds. Read the [api] lines above for the reason.");
  }
  if (wants("worker")) {
    launch("worker", VENV_PY, ["-m", "FastAPI_WebAuth.Kafka.whatsapp_kafka"], { cwd: BACKEND, env: pythonEnv });
  }

  const nodeUp = wants("node") ? await waitFor("node", async () => (await httpGet(`${URLS.node}/health`))?.status === 200, 60_000) : null;
  const webUp = wants("web") ? await waitFor("web", async () => (await httpGet(URLS.web, 4000)) !== null, 120_000) : null;

  step("Web-Vector is running");
  if (wants("web")) say(`  Dashboard   ${cyan(URLS.web)} ${webUp ? "" : red("(not answering yet, still compiling?)")}`);
  if (wants("api")) say(`  API         ${URLS.api}/docs ${health ? "" : red("(not answering)")}`);
  if (wants("node")) say(`  WhatsApp    ${URLS.node} ${nodeUp ? "" : red("(not answering)")}`);
  if (health) {
    say("");
    say(`  ${health.database ? green("✓") : red("✗")} database    ${health.llm ? green("✓") : yellow("!")} reply model${health.llm ? "" : " (set LLM_API_KEY in Backend/.env, then restart)"}    ${green("✓")} memory engine: ${health.embeddings?.source ?? "?"}`);
  }
  say(`\n  First time? Create an account in the dashboard, open ${bold("WhatsApp Automation")}, press ${bold("Show QR code")} and scan it with your phone.`);
  say(dim("  Press Ctrl+C to stop everything.\n"));

  if (wants("web") && webUp && !flag("no-open")) openBrowser(URLS.web);
}

function openBrowser(url) {
  try {
    if (IS_WIN) spawn("cmd", ["/c", "start", "", url], { stdio: "ignore", detached: true, windowsHide: true }).unref();
    else spawn(process.platform === "darwin" ? "open" : "xdg-open", [url], { stdio: "ignore", detached: true }).unref();
  } catch {
    /* the URL is printed above anyway */
  }
}

// ------------------------------------------------------------------ doctor
async function doctor() {
  let problems = 0;
  const line = (good, text, fix) => {
    if (good) ok(text);
    else {
      problems++;
      bad(text);
      if (fix) say(dim(`    ${fix.replace(/\n/g, "\n    ")}`));
    }
  };

  step("Tools");
  line(nodeOk(), `Node ${process.versions.node}`, "Node 20 or newer is required: https://nodejs.org");
  const py = findPython();
  line(Boolean(py), py ? `Python ${py.version}` : "Python 3.11+ not found", IS_WIN ? "winget install -e --id Python.Python.3.12" : "https://www.python.org/downloads/");
  const docker = dockerState();
  const infra = await infraStatus();
  const everythingRuns = infra.every((x) => x.up);
  if (docker === "ready") ok("Docker is running");
  else if (everythingRuns) ok(`Docker is ${docker}, but the databases are already running another way`);
  else line(false, docker === "stopped" ? "Docker is installed but not running" : "Docker is not installed", docker === "missing" ? `${DOCKER_HELP}\n(Not needed if you run Postgres, Redis, Kafka and MongoDB yourself.)` : "Start Docker Desktop.");

  step("Project");
  line(existsSync(ENV_FILE), existsSync(ENV_FILE) ? "Backend/.env exists" : "Backend/.env is missing", "`npm start` creates it for you.");
  line(llmKeyPresent(), llmKeyPresent() ? "Reply-model key is set" : "No LLM_API_KEY yet (the dashboard works, replies do not)", "Add LLM_API_KEY to Backend/.env.");
  const venvOk = existsSync(VENV_PY) && existsSync(STAMP) && readFileSync(STAMP, "utf8").trim() === hashOf(join(BACKEND, "requirements.txt"));
  line(venvOk, venvOk ? "Python packages installed" : "Python packages not installed or out of date", "`npm run setup` installs them.");
  line(existsSync(join(ROOT, "node_modules", "tsx")), "Node service packages", "`npm run setup`");
  line(existsSync(join(WEB, "node_modules", "next")), "Dashboard packages", "`npm run setup`");

  step("Services");
  for (const s of infra) line(s.up, `${s.name} on :${s.port}`, "`npm start` starts these with Docker.");
  for (const [name, port] of [["Dashboard", 3000], ["API", 8000], ["WhatsApp service", 3001]]) {
    const up = await portOpen(port);
    say(`${up ? green("•") : dim("•")} ${name} :${port} ${up ? "is running" : dim("is free")}`);
  }
  say(problems ? `\n${problems} thing${problems === 1 ? "" : "s"} to fix.` : `\n${green("All good.")} Run ${bold("npm start")}.`);
  process.exit(problems ? 1 : 0);
}

// ------------------------------------------------------------------ main
async function main() {
  if (!existsSync(ENV_EXAMPLE)) die("Run this from the Web-Vector project: Backend/.env.example is missing.");
  say(bold("Web-Vector") + dim(`  (${command}${DRY ? ", dry run" : ""})`));

  if (command === "doctor") return doctor();
  if (command === "stop") {
    if (dockerState() !== "ready") die("Docker is not running, so there is nothing to stop.");
    return process.exit(spawnSync("docker", ["compose", "stop"], { cwd: ROOT, stdio: "inherit" }).status ?? 1);
  }
  if (!["start", "setup"].includes(command)) die(`Unknown command "${command}".`, "Use: start, setup, doctor or stop");
  if (!nodeOk()) die(`Node ${process.versions.node} is too old.`, "Install Node 20 or newer: https://nodejs.org");

  step("Preparing");
  ensureEnvFile();
  if (wants("api") || wants("worker")) ensurePython();
  ensureNodePackages();

  if (command === "setup") {
    say(`\n${green("Setup done.")} Start everything with ${bold("npm start")}.`);
    return;
  }

  if (wants("worker") || wants("api") || wants("node")) await ensureInfra();
  await start();
}

main().catch((e) => die(`Unexpected error: ${e?.stack ?? e}`));
