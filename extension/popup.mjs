import {copyDigest, hashFile} from "./hash.mjs";
import {observable} from "./protocol.mjs";
import {development, onState, send} from "./ui-transport.mjs";
import {activitySummary, downloadLabel, ERRORS, REASONS, severityLabel, stateLabels, STATUS_LABELS} from "./ui-state.mjs";

const byId = id => document.getElementById(id);
const text = (id, value) => { byId(id).textContent = value; };
const show = (id, value) => { byId(id).hidden = !value; };
let session = {connection: "disconnected", online: false, configured: false};
let prepared = null;
let historyReady = false;
let historyPending = false;
let busy = false;
let fileRevision = 0;
let panel = "overview";
const dialog = byId("consent");
const historyConfirm = byId("history-confirm");
let historyChange = null;

if (new URLSearchParams(location.search).get("dashboard") === "1") {
  document.documentElement.dataset.view = "dashboard";
  document.title = "SRDC Shield Dashboard";
}
if (development) document.body.classList.add("development");
if (/^[a-p]{32}$/.test(chrome.runtime.id)) text("diagnostic-extension-id", chrome.runtime.id);

function notify(value) {
  text("notice", value);
  show("notice", Boolean(value));
}
function applyState(state) {
  const labels = stateLabels(state);
  session = state;
  for (const [key, value] of Object.entries(labels)) text(key, value);
  byId("connection").dataset.state = state.connection;
  text("header-status", `Companion · ${labels.connection}`);
  text("ai-model-status", labels.model);
  const diagnostic = state.connection === "connected" ? "The registered host answered the protocol version 1 handshake."
    : state.connection === "connecting" ? "Checking the local host…"
      : Object.hasOwn(ERRORS, state.issue) ? ERRORS[state.issue] : "The companion is disconnected.";
  text("diagnostic-status", diagnostic);
  text("overview-diagnostics", diagnostic);
  if (development) text("advisory", "Development preview · no security results");
  const connected = state.connection === "connected";
  for (const id of ["connect", "diagnostic-connect"]) {
    byId(id).disabled = busy || state.connection === "connecting" || connected;
    text(id, connected ? "Connected" : state.connection === "connecting" ? "Connecting…" : "Connect");
  }
  byId("online").checked = !!state.online;
  byId("online").disabled = busy || !connected || !state.configured;
  for (const control of document.querySelectorAll("[data-review]")) control.disabled = busy || !state.online;
  for (const hint of document.querySelectorAll("[data-lookup-hint]")) {
    hint.textContent = state.online ? "Review the exact value before sending."
      : connected ? "Enable online intelligence in Privacy." : "Connect the companion to check reputation.";
  }
  byId("refresh").disabled = busy || !connected;
  for (const id of ["save", "clear", "days", "record"]) byId(id).disabled = busy || !historyReady || !connected;
  if (!state.online && dialog.open) {
    prepared = null;
    dialog.close("cancel");
  }
  if (!state.online) {
    show("risk", false);
    text("risk-observable", "");
  }
  if (!connected) {
    historyReady = false;
    historyPending = false;
    historyChange = null;
    if (historyConfirm.open) historyConfirm.close("cancel");
    document.getElementById("history-list").replaceChildren();
    text("history-status", "Connect to load history.");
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
    if (historyPending) refreshHistoryForPanel();
  }
}
async function loadHistory() {
  historyPending = false;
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
function refreshHistoryForPanel() {
  historyPending = ["privacy", "history"].includes(panel) && session.connection === "connected";
  if (historyPending && !busy) run(loadHistory);
}
function selectPanel(name, focusHeading) {
  panel = name;
  for (const item of document.querySelectorAll("[data-panel]")) {
    const active = item.dataset.panel === panel;
    show(item.dataset.panel, active);
    if (active) item.setAttribute("aria-current", "page");
    else item.removeAttribute("aria-current");
  }
  byId("workspace").scrollTop = 0;
  if (focusHeading) byId(`${panel}-title`).focus();
  refreshHistoryForPanel();
}
for (const button of document.querySelectorAll("[data-panel], [data-open]")) {
  button.addEventListener("click", () => selectPanel(button.dataset.panel || button.dataset.open, Boolean(button.dataset.open)));
}
const connect = () => run(async () => {
  applyState(await call("connect"));
  if (["privacy", "history"].includes(panel)) await loadHistory();
});
byId("connect").addEventListener("click", connect);
byId("diagnostic-connect").addEventListener("click", connect);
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
  const previous = byId("hash-value").value;
  if (byId("hash-observable").value === previous) byId("hash-observable").value = "";
  byId("hash-value").value = "";
  show("hash-result", false);
  text("hash-status", "Calculating SHA-256 locally…");
  try {
    const digest = await hashFile(file);
    if (revision !== fileRevision) return;
    byId("hash-value").value = digest;
    byId("hash-observable").value = digest;
    show("hash-result", true);
    if (byId("risk").parentElement.dataset.resultSlot === "sha256") show("risk", false);
    text("hash-status", `SHA-256 ready · ${file.size.toLocaleString()} bytes read locally.`);
  } catch {
    if (revision === fileRevision) text("hash-status", "Could not hash this file. Choose a readable file up to 32 MiB.");
  } finally {
    if (revision === fileRevision) event.target.value = "";
  }
});
byId("copy-hash").addEventListener("click", async () => {
  const field = byId("hash-value");
  const value = field.value;
  try {
    await copyDigest(value);
    if (field.value === value) text("hash-status", "SHA-256 copied.");
  } catch {
    if (field.value !== value) return;
    field.focus();
    field.select();
    text("hash-status", "Clipboard access unavailable. Copy the selected digest manually.");
  }
});
function reviewLookup(event) {
  event.preventDefault();
  if (prepared || dialog.open) return;
  const kind = event.currentTarget.dataset.lookup;
  const input = byId(kind === "sha256" ? "hash-observable" : "url-observable");
  const value = observable(kind, input.value);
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
}
for (const form of document.querySelectorAll("[data-lookup]")) {
  form.addEventListener("submit", reviewLookup);
  form.querySelector('input[type="text"]').addEventListener("input", () => {
    if (byId("risk").parentElement.dataset.resultSlot === form.dataset.lookup) show("risk", false);
  });
}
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
    text("risk-severity", severityLabel(risk.severity));
    byId("risk-severity").dataset.state = risk.severity;
    text("risk-state", `${reputation.provider === "virustotal" ? "VirusTotal report" : "No external report"}${cached ? " · cached" : ""}`);
    text("risk-observable", approval.value);
    const hasVotes = reputation.status !== "unavailable" && reputation.reason !== "report_not_found";
    show("risk-votes", hasVotes);
    show("risk-message", !hasVotes);
    text("risk-message", Object.hasOwn(ERRORS, reputation.reason)
      ? ERRORS[reputation.reason] : "No report evidence was returned.");
    const votes = hasVotes ? ["malicious", "suspicious", "harmless", "undetected"].map(kind => {
      const group = document.createElement("div");
      const label = document.createElement("dt");
      const value = document.createElement("dd");
      label.textContent = kind;
      value.textContent = String(reputation[kind]);
      group.append(label, value);
      return group;
    }) : [];
    byId("risk-votes").replaceChildren(...votes);
    const reasons = risk.reasons.map(code => {
      const item = document.createElement("li");
      item.textContent = Object.hasOwn(REASONS, code) ? REASONS[code] : "No additional explanation available.";
      return item;
    });
    byId("risk-reasons").replaceChildren(...reasons);
    document.querySelector(`[data-result-slot="${approval.kind}"]`).append(byId("risk"));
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
function renderActivity(activity) {
  const summary = activitySummary(activity);
  text("download-count", downloadLabel(activity));
  text("activity-total", summary.total);
  text("activity-last", summary.last);
  text("overview-download-detail", summary.detail);
}
chrome.storage.session.get("downloadActivity").then(({downloadActivity}) => renderActivity(downloadActivity))
  .catch(() => {
    text("download-count", "Activity unavailable");
    text("overview-download-detail", "Chrome session storage is unavailable.");
  });
chrome.storage.onChanged.addListener((changes, area) => {
  if (area === "session" && changes.downloadActivity) renderActivity(changes.downloadActivity.newValue);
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
