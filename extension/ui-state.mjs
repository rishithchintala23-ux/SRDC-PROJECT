export const STATUS_LABELS = {
  unavailable: "Reputation unavailable",
  unknown: "Unknown reputation",
  clean_report: "Clean report",
  malicious_report: "Malicious report",
};
export const REASONS = {
  reputation_unavailable: "A reputation report could not be retrieved.",
  simulation_not_security_evidence: "Simulated values are excluded from assessment.",
  three_or_more_malicious_engine_votes: "Three or more engines marked this item malicious.",
  one_or_two_malicious_engine_votes: "One or two engines marked this item malicious.",
  suspicious_engine_votes: "One or more engines flagged suspicious activity.",
  report_has_harmless_votes_and_no_adverse_votes: "The report contains harmless votes and no adverse votes.",
  no_decisive_reputation_evidence: "The report has no decisive reputation evidence.",
};
export const ERRORS = {
  disconnected: "The companion is disconnected. Check registration and reconnect.",
  timeout: "The companion timed out. Reconnect before trying again.",
  invalid_response: "The companion returned an invalid response.",
  invalid_request: "Enter a valid SHA-256 or an eligible HTTP(S) URL without a query or fragment.",
  invalid_params: "The companion rejected these settings or this value.",
  provider_not_configured: "Online intelligence is not configured in the companion.",
  online_disabled: "Enable online intelligence in Privacy first.",
  consent_required: "Confirmation expired. Review the exact value again.",
  withdrawal_unconfirmed: "The companion could not confirm withdrawal. Its session was closed.",
  stale_report: "The provider report is older than the advisory freshness limit.",
  storage_busy: "Companion history is busy. Refresh before retrying.",
  storage_error: "Companion history is unavailable.",
  busy: "The companion is busy. Try again shortly.",
  credential_unavailable: "The VirusTotal credential is unavailable.",
  provider_quota: "VirusTotal quota is temporarily exhausted.",
  local_daily_quota: "The local daily lookup quota is exhausted.",
  local_rate_limit: "The local lookup rate limit was reached.",
  report_not_found: "No existing report was found.",
  invalid_provider_response: "The provider report could not be verified.",
  network_unavailable: "The provider could not be reached.",
};
export function stateLabels(state) {
  return {
    connection: {connected: "Connected", connecting: "Connecting…"}[state.connection] || "Disconnected",
    model: state.model?.real === "unavailable_unvalidated" ? "Unavailable · unvalidated" : "Availability unverified",
    advisory: state.online ? "Opt-in reputation lookups" : "Local monitoring only",
  };
}
export function downloadLabel(activity) {
  return Number.isSafeInteger(activity?.count) && activity.count > 0
    ? `${Math.min(activity.count, 999999).toLocaleString()} · observed only` : "No events yet";
}

export function activitySummary(activity) {
  if (!Number.isSafeInteger(activity?.count) || activity.count < 1) {
    return {total: "No events yet", last: "No events yet", detail: "No downloads observed in this browser session."};
  }
  const count = Math.min(activity.count, 999999);
  const total = count === 999999 ? "999,999+" : count.toLocaleString();
  const time = typeof activity.lastSeen === "string" && /^\d{4}-\d\d-\d\dT/.test(activity.lastSeen)
    ? Date.parse(activity.lastSeen) : NaN;
  const last = Number.isFinite(time) ? new Date(time).toLocaleString() : "Time unavailable";
  return {total, last, detail: `${total} observed this session. Last event: ${last}.`};
}

export function severityLabel(severity) {
  return {high: "High", elevated: "Elevated", informational: "Informational",
    indeterminate: "Indeterminate"}[severity] || "Indeterminate";
}
