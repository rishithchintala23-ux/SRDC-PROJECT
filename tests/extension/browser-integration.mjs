// Runs production UI modules with a test-only transport in local Chrome documents.
import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {createHash} from "node:crypto";
import {mkdtemp, readFile, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {setTimeout as delay} from "node:timers/promises";
import {fileURLToPath, pathToFileURL} from "node:url";

const chromeExecutable = process.argv[2];
if (!chromeExecutable) throw new Error("Supply an absolute Chrome executable path.");
const root = new URL("../../extension/", import.meta.url);
const directory = await mkdtemp(join(tmpdir(), "srdc-chrome-ui-"));
const base = pathToFileURL(join(directory, "fixture.html"));
const profile = join(directory, "profile");
const harmless = "SRDC visual integration fixture: harmless text\n";
const digest = createHash("sha256").update(harmless).digest("hex");
const textFile = join(directory, "harmless.txt");
const uri = code => "data:text/javascript;base64," + Buffer.from(code).toString("base64");

async function compile(name) {
  if (name === "ui-transport.mjs") {
    const mock = await readFile(new URL("./mock-ui.mjs", import.meta.url), "utf8");
    return uri(mock.replace("export async function send", "async function mockSend") + `
export async function send(op, params) {
  fixture.calls.push(op);
  if (fixture.hold === op) await new Promise(done => { fixture.release = done; });
  return mockSend(op, params);
}`);
  }
  let source = await readFile(new URL(name, root), "utf8");
  for (const match of [...source.matchAll(/from "(\.\/[^"]+\.mjs)"/g)]) {
    source = source.replace(match[0], `from "${await compile(match[1].slice(2))}"`);
  }
  return uri(source);
}

const raw = await readFile(new URL("popup.html", root), "utf8");
const css = await readFile(new URL("popup.css", root), "utf8");
const shim = `
const fixture = globalThis.fixture = {calls: [], local: {}, session: {}, listeners: []};
const storage = area => ({
  get: async () => ({...fixture[area]}),
  set: async values => {
    Object.assign(fixture[area], values);
    for (const listener of fixture.listeners) listener(
      Object.fromEntries(Object.entries(values).map(([key, newValue]) => [key, {newValue}])), area);
  },
});
Object.assign(window.chrome, {
  runtime: {id: "abcdefghijklmnopabcdefghijklmnop"},
  downloads: {onCreated: {addListener: listener => { fixture.observe = listener; }}},
  storage: {local: storage("local"), session: storage("session"),
    onChanged: {addListener: listener => fixture.listeners.push(listener)}},
});
`;
const fixtureHtml = raw.replace('<link rel="stylesheet" href="popup.css">', `<style>${css}</style>`)
  .replace('<link rel="icon" href="icons/shield-32.png">', "")
  .replace('<script type="module" src="popup.mjs"></script>',
    `<script>${shim}</script><script type="module">
      import "${await compile("popup.mjs")}";
      import {observeDownloads} from "${await compile("monitor.mjs")}";
      observeDownloads(chrome.downloads, chrome.storage.session);
      fixture.ready = true;
    </script>`);
await writeFile(textFile, harmless);
await writeFile(fileURLToPath(base), fixtureHtml);

async function until(probe, description) {
  for (let count = 0; count < 80; count++) {
    const result = await probe();
    if (result) return result;
    await delay(100);
  }
  throw new Error("Timed out: " + description);
}
const child = spawn(chromeExecutable, [
  "--headless", "--no-first-run", "--no-default-browser-check", "--disable-background-networking",
  "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost",
  "--remote-debugging-address=127.0.0.1", "--remote-debugging-port=0",
  `--user-data-dir=${profile}`, "about:blank",
], {windowsHide: true, stdio: "ignore"});
let spawnError;
child.on("error", error => { spawnError = error; });
let ws;
try {
  const discovery = await until(async () => {
    if (spawnError) throw spawnError;
    if (child.exitCode !== null) throw new Error("Chrome exited before opening the local fixture.");
    return readFile(join(profile, "DevToolsActivePort"), "utf8").catch(() => "");
  }, "loopback Chrome DevTools endpoint");
  const [port, path] = discovery.trim().split(/\r?\n/);
  assert.match(port, /^\d+$/);
  assert.match(path, /^\/devtools\/browser\/[\w-]+$/);
  ws = new WebSocket(`ws://127.0.0.1:${port}${path}`);
  await new Promise((done, reject) => {
    const timer = setTimeout(() => reject(new Error("DevTools connection timeout")), 5000);
    ws.addEventListener("open", () => { clearTimeout(timer); done(); }, {once: true});
    ws.addEventListener("error", () => { clearTimeout(timer); reject(new Error("DevTools connection failed")); }, {once: true});
  });
  let sequence = 0;
  const pending = new Map();
  ws.addEventListener("message", ({data}) => {
    const reply = JSON.parse(data);
    const complete = pending.get(reply.id);
    if (complete) complete(reply);
  });
  function command(method, params = {}, sessionId) {
    const id = ++sequence;
    return new Promise((done, reject) => {
      const timer = setTimeout(() => {
        pending.delete(id);
        reject(new Error(`DevTools timeout for ${method}`));
      }, 5000);
      pending.set(id, reply => {
        clearTimeout(timer);
        pending.delete(id);
        if (reply.error) reject(new Error(`${method}: ${reply.error.message}`));
        else done(reply.result);
      });
      ws.send(JSON.stringify({id, method, params, sessionId}));
    });
  }
  const {targetInfos} = await command("Target.getTargets");
  const {targetId} = targetInfos.find(target => target.type === "page");
  const {sessionId} = await command("Target.attachToTarget", {targetId, flatten: true});
  const page = (method, params) => command(method, params, sessionId);
  const js = async expression => {
    const reply = await page("Runtime.evaluate", {expression, returnByValue: true, awaitPromise: true});
    if (reply.exceptionDetails) throw new Error(reply.exceptionDetails.exception?.description || "Fixture script failed");
    return reply.result.value;
  };
  const ready = () => until(() => js("globalThis.fixture?.ready === true").catch(() => false), "UI modules");
  const viewport = (width, height) => page("Emulation.setDeviceMetricsOverride", {
    width, height, deviceScaleFactor: 1, mobile: false,
  });
  const click = selector => js(`document.querySelector(${JSON.stringify(selector)}).click()`);
  const key = async (name, windowsVirtualKeyCode) => {
    const text = name === "Enter" ? "\r" : undefined;
    await page("Input.dispatchKeyEvent", {
      type: text ? "keyDown" : "rawKeyDown", key: name, code: name, windowsVirtualKeyCode, text,
    });
    await page("Input.dispatchKeyEvent", {type: "keyUp", key: name, code: name, windowsVirtualKeyCode});
  };

  await viewport(1160, 780);
  await page("Page.navigate", {url: base.href + "?dashboard=1"});
  await ready();
  assert.equal(await js("document.documentElement.dataset.view"), "dashboard");
  assert.equal(await js('getComputedStyle(document.querySelector(".shell")).display'), "grid");
  for (const name of ["overview", "checks", "urls", "downloads", "history", "ai", "privacy", "diagnostics"]) {
    await click(`[data-panel="${name}"]`);
    assert.equal(await js('document.querySelector("main section:not([hidden])").id'), name);
    assert.equal(await js('document.querySelector("nav [aria-current=page]").dataset.panel'), name);
  }
  await js('document.querySelector("[data-panel=overview]").focus()');
  await key("Tab", 9);
  assert.equal(await js("document.activeElement.dataset.panel"), "checks");
  await key("Enter", 13);
  await until(() => js('document.querySelector("main section:not([hidden])").id === "checks"'),
    "keyboard activation of File checks");
  const {root: dom} = await page("DOM.getDocument");
  const {nodeId} = await page("DOM.querySelector", {nodeId: dom.nodeId, selector: "#file"});
  await page("DOM.setFileInputFiles", {nodeId, files: [textFile]});
  await until(() => js(`document.querySelector("#hash-value").value === "${digest}"`), "file-picker digest");
  await js('fixture.observe({id: 7, filename: "harmless.txt"})');
  await click("[data-panel=downloads]");
  assert.equal(await js('document.querySelector("#activity-total").textContent'), "1");
  assert.match(await js('document.querySelector("#downloads").textContent'), /not a scan/);
  assert.deepEqual(await js("Object.keys(fixture.session.downloadActivity).sort()"), ["count", "lastSeen"]);

  await click("[data-panel=diagnostics]");
  await click("#diagnostic-connect");
  await until(() => js('document.querySelector("#connection").dataset.state === "connected"'), "mock handshake");
  await click("[data-panel=privacy]");
  await until(() => js('!document.querySelector("#record").disabled'), "privacy state");
  const theme = value => js(`{
    const select = document.querySelector("#theme"); select.value = "${value}";
    select.dispatchEvent(new Event("change", {bubbles: true}));
  }`);
  const media = value => page("Emulation.setEmulatedMedia", {features: [{name: "prefers-color-scheme", value}]});
  const scheme = () => js("getComputedStyle(document.documentElement).colorScheme");
  await theme("light");
  assert.equal(await scheme(), "light");
  await theme("dark");
  assert.equal(await scheme(), "dark");
  await theme("system");
  await media("light");
  assert.equal(await scheme(), "light");
  await media("dark");
  assert.equal(await scheme(), "dark");

  const previousHistory = await js('fixture.calls.filter(op => op === "history").length');
  await js('fixture.hold = "setOnline"');
  await click("#online");
  await until(() => js('typeof fixture.release === "function"'), "pending preference write");
  await click("[data-panel=history]");
  await js("fixture.release()");
  await until(() => js(`fixture.calls.filter(op => op === "history").length > ${previousHistory}`),
    "deferred history after navigating during a pending request");
  await until(() => js('!document.querySelector("#refresh").disabled'), "settled history view");
  await click("[data-panel=urls]");
  await js('document.querySelector("#url-observable").value = "https://fixture.example.org/advisory"');
  await click('[data-lookup="url"] [data-review]');
  await until(() => js('document.querySelector("#consent").open'), "consent dialog");
  assert.equal(await js("document.activeElement.value"), "cancel");
  assert.equal(await js('document.querySelector("#consent-value").textContent'), "https://fixture.example.org/advisory");
  await key("Escape", 27);
  await until(() => js('!document.querySelector("#consent").open && fixture.calls.includes("cancelLookup")'),
    "keyboard dismissal and consent cancellation");
  assert.equal(await js('fixture.calls.includes("confirmLookup")'), false);
  await click('[data-lookup="url"] [data-review]');
  await until(() => js('document.querySelector("#consent").open'), "second consent dialog");
  await key("Tab", 9);
  assert.equal(await js("document.activeElement.value"), "send");
  await key("Enter", 13);
  try {
    await until(() => js('!document.querySelector("#risk").hidden'), "simulated result");
  } catch (error) {
    const state = await js('({calls: fixture.calls, dialog: document.querySelector("#consent").open, ' +
      'returnValue: document.querySelector("#consent").returnValue, notice: document.querySelector("#notice").textContent})');
    throw new Error(`Browser fixture did not show a result: ${JSON.stringify(state)}`, {cause: error});
  }
  assert.equal(await js('document.querySelector("#risk-title").textContent'), "Simulated UI preview");
  assert.match(await js('document.querySelector("#risk-reasons").textContent'), /excluded/);

  await viewport(390, 700);
  assert.equal(await js('getComputedStyle(document.querySelector(".shell")).display'), "block");
  await viewport(250, 650);
  await page("Page.navigate", {url: base.href});
  await ready();
  assert.equal(await js("document.documentElement.getBoundingClientRect().width"), 412);
  console.log("Chrome fixture passed: eight sections, file picker, activity summary, deferred history, themes, keyboard consent, simulation label, responsive layouts.");
  ws.close();
} finally {
  ws?.close();
  child.kill();
}
