// This file is copied only by the explicit development build script.
export const development = true;
let state = {connection: "disconnected", online: false, configured: false, model: null};
let privacy = {history_enabled: false, retention_days: 7};
let review = null;
export function onState() {}
const ok = value => ({ok: true, value});
export async function send(op, params) {
  switch (op) {
    case "snapshot": return ok(state);
    case "connect":
      state = {connection: "connected", online: false, configured: true, model: {real: "unavailable_unvalidated"}};
      return ok(state);
    case "setOnline":
      review = null;
      state = {...state, online: params.enabled};
      return ok(state);
    case "history": return ok({privacy, scans: []});
    case "clearHistory": return ok({cleared: true});
    case "savePrivacy":
      privacy = {...params};
      return ok(privacy);
    case "prepareLookup":
      if (!state.online) return {ok: false, error: "online_disabled"};
      review = {...params, ticket: crypto.randomUUID()};
      return ok(review);
    case "cancelLookup":
      if (review?.ticket === params.ticket) review = null;
      return ok({});
    case "confirmLookup":
      if (!review || review.ticket !== params.ticket) return {ok: false, error: "consent_required"};
      review = null;
      return ok({
        reputation: {provider: "none", status: "unavailable", reason: null, simulated: true},
        risk: {severity: "indeterminate", reasons: ["simulation_not_security_evidence"]}, cached: false,
      });
    default: return {ok: false, error: "invalid_request"};
  }
}
