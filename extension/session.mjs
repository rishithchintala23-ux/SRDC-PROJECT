import {observable, validInternal} from "./protocol.mjs";

export function companionSession(client, {announce = () => {}, now = Date.now,
  uuid = () => crypto.randomUUID()} = {}) {
  let current = {connection: "disconnected", online: false, configured: false, model: null, issue: null};
  let epoch = 0;
  let queue = Promise.resolve();
  let queued = 0;
  const tickets = new Map();
  const snapshot = () => ({...current});
  const update = values => {
    current = {...current, ...values};
    announce(snapshot());
  };
  const reset = reason => {
    epoch++;
    tickets.clear();
    update({connection: reason === "connecting" ? "connecting" : "disconnected",
      online: false, configured: false, model: null,
      issue: ["timeout", "invalid_response", "disconnected"].includes(reason) ? reason : null});
  };
  async function call(operation, params) {
    const reply = await client.request(operation, params);
    if (!reply.ok) throw new Error(reply.error.code);
    return reply.result;
  }
  async function run(op, params, owner) {
    if (op === "snapshot") return snapshot();
    if (op === "cancelLookup") {
      if (tickets.get(params.ticket)?.owner === owner) tickets.delete(params.ticket);
      return {};
    }
    if (op === "connect") {
      if (current.connection === "connected") return snapshot();
      reset("connecting");
      const generation = epoch;
      try {
        client.connect();
        await call("health");
        const model = await call("model.availability");
        const prefs = await call("privacy.intelligence.get");
        if (generation !== epoch || prefs.online_enabled || prefs.cache_enabled) throw new Error("disconnected");
        update({connection: "connected", configured: prefs.provider_configured, model});
      } catch (error) {
        if (generation === epoch) client.close("disconnected");
        throw error;
      }
      return snapshot();
    }
    if (current.connection !== "connected") throw new Error("disconnected");
    const generation = epoch;
    if (op === "setOnline") {
      tickets.clear();
      update({online: false});
      if (params.enabled && !current.configured) throw new Error("provider_not_configured");
      let prefs;
      try {
        prefs = await call("privacy.intelligence.set", {online_enabled: params.enabled, cache_enabled: false});
      } catch (error) {
        if (!params.enabled && generation === epoch) {
          client.close("disconnected");
          throw new Error("withdrawal_unconfirmed");
        }
        throw error;
      }
      if (generation !== epoch) throw new Error("disconnected");
      if (prefs.online_enabled !== params.enabled || prefs.cache_enabled) {
        client.close("invalid_response");
        throw new Error("invalid_response");
      }
      update({online: prefs.online_enabled, configured: prefs.provider_configured});
      return snapshot();
    }
    if (op === "prepareLookup") {
      if (!current.online) throw new Error("online_disabled");
      for (const [key, ticket] of tickets) {
        if (ticket.until <= now() || ticket.owner === owner) tickets.delete(key);
      }
      if (tickets.size >= 8) throw new Error("busy");
      const ticket = uuid();
      const value = observable(params.kind, params.value);
      tickets.set(ticket, {kind: params.kind, value, owner, epoch, until: now() + 60000});
      return {ticket, kind: params.kind, value};
    }
    if (op === "confirmLookup") {
      const ticket = tickets.get(params.ticket);
      if (!ticket || ticket.owner !== owner) throw new Error("consent_required");
      tickets.delete(params.ticket);
      if (!current.online || ticket.epoch !== epoch || ticket.until <= now()) throw new Error("consent_required");
      return call("intelligence.lookup", {kind: ticket.kind, value: ticket.value, consent: true});
    }
    if (op === "history") {
      const privacy = await call("privacy.get");
      const history = await call("history.list", {limit: 30});
      return {privacy, scans: history.scans};
    }
    if (op === "savePrivacy") return call("privacy.set", params);
    if (op === "clearHistory") return call("history.clear");
    throw new Error("invalid_request");
  }
  return {
    reset,
    submit(message, owner) {
      if (!validInternal(message) || typeof owner !== "string" || !owner) {
        return Promise.resolve({ok: false, error: "invalid_request"});
      }
      if (queued >= 12) return Promise.resolve({ok: false, error: "busy"});
      queued++;
      const result = queue.then(() => run(message.op, message.params, owner)).finally(() => queued--);
      queue = result.catch(() => {});
      return result.then(value => ({ok: true, value}), error => ({
        ok: false, error: typeof error?.message === "string" && /^[a-z_]{1,64}$/.test(error.message)
          ? error.message : "companion_error",
      }));
    },
  };
}
