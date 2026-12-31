import {hashFile} from "./hash.mjs";
import {observable} from "./protocol.mjs";
import {development, onState, send} from "./ui-transport.mjs";
import {downloadLabel, ERRORS, REASONS, stateLabels, STATUS_LABELS} from "./ui-state.mjs";

const byId = id => document.getElementById(id);
const text = (id, value) => { byId(id).textContent = value; };
const show = (id, value) => { byId(id).hidden = !value; };
let session = {connection: "disconnected", online: false, configured: false};
let prepared = null;
let historyReady = false;
let busy = false;
let fileRevision = 0;
let panel = "overview";
const dialog = byId("consent");
const historyConfirm = byId("history-confirm");
let historyChange = null;

if (new URLSearchParams(location.search).get("dashboard") === "1") {
  document.body.classList.add("wide");
  document.querySelector(".dashboard").hidden = true;
}
if (development) document.body.classList.add("development");

function notify(value) {
  text("notice", value);
  show("notice", Boolean(value));
}
function applyState(state) {
  const labels = stateLabels(state);
  session = state;
  for (const [key, value] of Object.entries(labels)) text(key, value);
  if (development) text("advisory", "Development preview · no security results");
  const connected = state.connection === "connected";
  byId("connect").disabled = state.connection === "connecting" || connected;
  byId("online").checked = !!state.online;
  byId("online").disabled = busy || !connected || !state.configured;
  byId("review").disabled = busy || !state.online;
  byId("refresh").disabled = busy || !connected;
  for (const id of ["save", "clear", "days", "record"]) byId(id).disabled = busy || !historyReady || !connected;
  if (!state.online && dialog.open) {
    prepared = null;
    dialog.close("cancel");
  }
  if (!connected) {
    historyReady = false;
    historyChange = null;
    if (historyConfirm.open) historyConfirm.close("cancel");
    document.getElementById("history-list").replaceChildren();
    text("history-status", "Connect to load history.");
    show("risk", false);
  }
}
async function call(op, params = {}) {
  let reply;
  try {
    reply = await send(op, params);
  } catch {
    throw new Error("disconnected");
  }
  if (!reply?.ok) throw new Error(reply?.error || "companion_error");
  return reply.value;
}
async function run(task) {
  if (busy) return;
  busy = true;
  applyState(session);
  notify("Working…");
  try {
    await task();
    notify(development ? "Development preview · no live lookup or security verdict." : "");
  } catch (error) {
    notify(Object.hasOwn(ERRORS, error.message) ? ERRORS[error.message] : "The request could not be completed.");
  } finally {
    busy = false;
    applyState(session);
  }
}
async function loadHistory() {
  text("history-status", "Loading history…");
  try {
    const {privacy, scans} = await call("history");
    if (session.connection !== "connected") return;
    historyReady = true;
    byId("record").checked = privacy.history_enabled;
    byId("days").value = privacy.retention_days;
    const items = scans.map(scan => {
      const item = document.createElement("li");
      const label = scan.status === "simulated" ? "Simulated analysis" : "Insufficient evidence";
      item.textContent = `${label} · ${scan.task} · ${new Date(scan.timestamp).toLocaleString()}`;
      return item;
    });
    byId("history-list").replaceChildren(...items);
    text("history-status", scans.length ? "" : privacy.history_enabled ? "No companion analysis records yet." : "History recording is off.");
  } catch (error) {
    text("history-status", "History could not be loaded.");
    throw error;
  }
}
for (const button of document.querySelectorAll("[data-panel]")) {
  button.addEventListener("click", () => {
    panel = button.dataset.panel;
    for (const item of document.querySelectorAll("[data-panel]")) {
      show(item.dataset.panel, item === button);
      if (item === button) item.setAttribute("aria-current", "page");
      else item.removeAttribute("aria-current");
    }
    if (["privacy", "history"].includes(panel) && session.connection === "connected") run(loadHistory);
  });
}
byId("connect").addEventListener("click", () => run(async () => {
  applyState(await call("connect"));
  if (["privacy", "history"].includes(panel)) await loadHistory();
}));
byId("refresh").addEventListener("click", () => run(loadHistory));
byId("online").addEventListener("change", event => {
  const enabled = event.target.checked;
  run(async () => applyState(await call("setOnline", {enabled})));
});
byId("privacy-form").addEventListener("submit", event => {
  event.preventDefault();
  const history_enabled = byId("record").checked;
  const retention_days = Number(byId("days").value);
  if (!history_enabled) {
    historyChange = {op: "savePrivacy", params: {history_enabled, retention_days}};
    text("history-confirm-detail", "This turns off recording and clears existing records.");
    historyConfirm.returnValue = "cancel";
    historyConfirm.showModal();
    return;
  }
  run(async () => {
    await call("savePrivacy", {history_enabled, retention_days});
    await loadHistory();
  });
});
byId("clear").addEventListener("click", () => {
  historyChange = {op: "clearHistory", params: {}};
  text("history-confirm-detail", "This removes stored companion analysis metadata.");
  historyConfirm.returnValue = "cancel";
  historyConfirm.showModal();
});
historyConfirm.addEventListener("close", () => {
  const change = historyChange;
  historyChange = null;
  if (historyConfirm.returnValue === "delete" && change) run(async () => {
    await call(change.op, change.params);
    await loadHistory();
  });
});
byId("file").addEventListener("change", async event => {
  const revision = ++fileRevision;
  const [file] = event.target.files;
  if (!file) return;
  text("hash-status", "Calculating SHA-256 locally…");
  try {
    const digest = await hashFile(file);
    if (revision !== fileRevision) return;
    byId("kind").value = "sha256";
    byId("observable").value = digest;
    show("risk", false);
    text("hash-status", "SHA-256 ready. File contents stayed in Chrome.");
  } catch {
    if (revision === fileRevision) text("hash-status", "Could not hash this file. Choose a readable file up to 32 MiB.");
  } finally {
    if (revision === fileRevision) event.target.value = "";
  }
});
byId("lookup").addEventListener("submit", event => {
  event.preventDefault();
  const kind = byId("kind").value;
  const value = observable(kind, byId("observable").value);
  if (!value) {
    notify(ERRORS.invalid_request);
    return;
  }
  run(async () => {
    prepared = await call("prepareLookup", {kind, value});
    if (!session.online || prepared.kind !== kind || prepared.value !== value) {
      prepared = null;
      throw new Error("invalid_response");
    }
    text("consent-value", prepared.value);
    text("consent-detail", kind === "url"
      ? "VirusTotal receives an identifier that reversibly encodes this exact URL. The site is not visited or submitted for scanning."
      : "VirusTotal receives this digest, which can identify the file. The file is not uploaded.");
    if (development) text("consent-detail", "Development preview only. This confirmation sends nothing to VirusTotal.");
    dialog.returnValue = "cancel";
    dialog.showModal();
  });
});
dialog.addEventListener("close", () => {
  const approval = prepared;
  prepared = null;
  if (!approval) return;
  if (dialog.returnValue !== "send") {
    call("cancelLookup", {ticket: approval.ticket}).catch(() => {});
    return;
  }
  run(async () => {
    show("risk", false);
    const result = await call("confirmLookup", {ticket: approval.ticket});
    if (!session.online) return;
    const {reputation, risk, cached} = result;
    text("risk-title", development ? "Simulated UI preview" : STATUS_LABELS[reputation.status]);
    text("risk-state", `${risk.severity} · ${reputation.provider === "virustotal" ? "VirusTotal report" : "No external report"}${cached ? " · cached" : ""}`);
    text("risk-votes", reputation.status === "unavailable"
      ? (Object.hasOwn(ERRORS, reputation.reason) ? ERRORS[reputation.reason] : "No report evidence was returned.")
      : `${reputation.malicious} malicious · ${reputation.suspicious} suspicious · ${reputation.harmless} harmless · ${reputation.undetected} undetected`);
    const reasons = risk.reasons.map(code => {
      const item = document.createElement("li");
      item.textContent = Object.hasOwn(REASONS, code) ? REASONS[code] : "No additional explanation available.";
      return item;
    });
    byId("risk-reasons").replaceChildren(...reasons);
    text("lookup-status", `Reviewed value: ${approval.value}`);
    show("risk", true);
  });
});
const theme = byId("theme");
function setTheme(value) {
  if (!["system", "dark", "light"].includes(value)) return;
  theme.value = value;
  document.documentElement.dataset.theme = value;
}
theme.addEventListener("change", () => {
  setTheme(theme.value);
  chrome.storage.local.set({theme: theme.value}).catch(() => {});
});
chrome.storage.local.get("theme").then(({theme: value}) => setTheme(value)).catch(() => {});
chrome.storage.session.get("downloadActivity").then(({downloadActivity}) => {
  text("download-count", downloadLabel(downloadActivity));
}).catch(() => {});
chrome.storage.onChanged.addListener((changes, area) => {
  if (area === "session" && changes.downloadActivity) text("download-count", downloadLabel(changes.downloadActivity.newValue));
  if (area === "local" && changes.theme) setTheme(changes.theme.newValue);
});
onState(state => {
  if (session.connection === "connected" && state.connection === "disconnected") {
    notify("Companion disconnected. Online consent was reset.");
  }
  applyState(state);
});
call("snapshot").then(applyState).catch(() => applyState({connection: "disconnected"}));
if (development) notify("Development preview · no live lookup or security verdict.");
