const ACTIONS = ["block", "delete", "quarantine", "release_download", "security_alert"];
export const isRecord = v => !!v && typeof v === "object" && !Array.isArray(v);
export const keys = (v, names) => isRecord(v) && Object.keys(v).length === names.length &&
  names.every(name => Object.hasOwn(v, name));
const int = (v, min, max) => Number.isInteger(v) && v >= min && v <= max;
const token = (v, size = 64) => typeof v === "string" && v.length <= size &&
  v === v.trim() && /^[a-z0-9_-]+$/i.test(v);
const oneOf = (v, list) => list.includes(v);
const bool = v => typeof v === "boolean";
const utc = v => typeof v === "string" && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/.test(v) && Number.isFinite(Date.parse(v));
const noActions = v => keys(v, ACTIONS) && ACTIONS.every(k => v[k] === false);
const privacy = v => keys(v, ["history_enabled", "retention_days"]) &&
  bool(v.history_enabled) && int(v.retention_days, 1, 90);
const intelligence = v => keys(v, ["online_enabled", "cache_enabled", "provider_configured", "scope"]) &&
  bool(v.online_enabled) && bool(v.cache_enabled) && bool(v.provider_configured) &&
  v.scope === "host_session" && (!v.cache_enabled || v.online_enabled);
const row = v => keys(v, ["scan_id", "timestamp", "status", "task", "evidence_source", "simulated"]) &&
  token(v.scan_id) && utc(v.timestamp) && oneOf(v.status, ["simulated", "insufficient_evidence"]) &&
  oneOf(v.task, ["binary", "family"]) && v.simulated === true &&
  oneOf(v.evidence_source, ["synthetic_fixture", "imported_behavior_report"]);
const reputation = v => keys(v, ["provider", "status", "simulated", "reason", "malicious", "suspicious", "harmless", "undetected"]) &&
  oneOf(v.provider, ["virustotal", "none"]) && v.simulated === false &&
  oneOf(v.status, ["unavailable", "unknown", "clean_report", "malicious_report"]) &&
  (v.provider !== "none" || v.status === "unavailable") && (v.reason === null || token(v.reason)) &&
  ["malicious", "suspicious", "harmless", "undetected"].every(k => int(v[k], 0, 10000));
const risk = v => keys(v, ["policy", "severity", "reasons", "ai_inference", "simulated_ai_used", "proves_safety", "advisory_only"]) &&
  v.policy === "srdc.reputation.v1" && oneOf(v.severity, ["high", "elevated", "informational", "indeterminate"]) &&
  Array.isArray(v.reasons) && v.reasons.length <= 5 && v.reasons.every(reason => token(reason, 100)) &&
  v.ai_inference === "unavailable_unvalidated" && v.simulated_ai_used === false &&
  v.proves_safety === false && v.advisory_only === true;
export const responses = {
  health: v => keys(v, ["status"]) && v.status === "ready",
  "model.availability": v => keys(v, ["real", "mock"]) &&
    v.real === "unavailable_unvalidated" && v.mock === "available_simulated",
  "history.list": v => keys(v, ["scans"]) && Array.isArray(v.scans) &&
    v.scans.length <= 100 && v.scans.every(row),
  "history.clear": v => keys(v, ["cleared"]) && v.cleared === true,
  "privacy.get": privacy,
  "privacy.set": privacy,
  "privacy.intelligence.get": intelligence,
  "privacy.intelligence.set": intelligence,
  "intelligence.lookup": v => keys(v, ["reputation", "cached", "risk", "security_actions"]) &&
    reputation(v.reputation) && bool(v.cached) && risk(v.risk) && noActions(v.security_actions) &&
    (v.reputation.status !== "unavailable" || v.risk.severity === "indeterminate"),
};
export function nativeReply(message, id, operation) {
  if (keys(message, ["version", "id", "ok", "result"]) && message.version === 1 &&
      message.id === id && message.ok === true && responses[operation]?.(message.result)) {
    return {ok: true, result: message.result};
  }
  if (keys(message, ["version", "id", "ok", "error"]) && message.version === 1 &&
      message.id === id && message.ok === false && keys(message.error, ["code"]) && token(message.error.code)) {
    return {ok: false, error: {code: message.error.code}};
  }
  return null;
}
export function observable(kind, input) {
  if (typeof input !== "string" || input !== input.trim()) return null;
  if (kind === "sha256" && typeof input === "string" && /^[a-f0-9]{64}$/i.test(input)) {
    return input.toLowerCase();
  }
  if (kind !== "url" || typeof input !== "string" || !/^[A-Za-z0-9:/._~!$&'()*+,;=@%+-]{1,2048}$/.test(input) ||
      /%(?![a-f0-9]{2})|%(?:[01][a-f0-9]|7f|5c)/i.test(input)) return null;
  const match = /^https?:\/\/([^/]+)(?:\/.*)?$/.exec(input);
  if (!match) return null;
  const host = match[1].toLowerCase();
  const labels = host.split(".");
  const suffix = labels.at(-1);
  if (host.length > 253 || labels.length < 2 ||
      !labels.every(label => /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(label)) ||
      !/^(?:[a-z]{2,63}|xn--[a-z0-9-]{2,59})$/.test(suffix) ||
      ["local", "localhost", "internal", "lan", "home", "onion", "test", "invalid", "example", "arpa"].includes(suffix)) return null;
  return input;
}
export function authorizedSender(sender, runtime) {
  const page = runtime.getURL("popup.html");
  return sender?.id === runtime.id && [page, page + "?dashboard=1"].includes(sender.url) &&
    (sender.frameId === undefined || sender.frameId === 0) && sender.tab?.incognito !== true;
}
export const internal = {
  snapshot: v => keys(v, []),
  connect: v => keys(v, []),
  history: v => keys(v, []),
  clearHistory: v => keys(v, []),
  savePrivacy: privacy,
  setOnline: v => keys(v, ["enabled"]) && bool(v.enabled),
  prepareLookup: v => keys(v, ["kind", "value"]) && observable(v.kind, v.value) !== null,
  cancelLookup: v => keys(v, ["ticket"]) && token(v.ticket),
  confirmLookup: v => keys(v, ["ticket"]) && token(v.ticket),
};
export function validInternal(v) {
  return keys(v, ["op", "params"]) && typeof v.op === "string" &&
    Object.hasOwn(internal, v.op) && internal[v.op](v.params);
}
