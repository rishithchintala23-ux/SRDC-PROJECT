import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {webcrypto} from "node:crypto";
import test from "node:test";
import {copyDigest, hashFile, MAX_FILE_BYTES} from "../../extension/hash.mjs";
import {observeDownloads} from "../../extension/monitor.mjs";
import {NativeClient} from "../../extension/native.mjs";
import {authorizedSender, nativeReply, observable, validInternal} from "../../extension/protocol.mjs";
import {companionSession} from "../../extension/session.mjs";
import {activitySummary, downloadLabel, severityLabel, stateLabels, STATUS_LABELS} from "../../extension/ui-state.mjs";

const digest = "a".repeat(64);
const url = "https://fixture.example.org/item";
const model = {real: "unavailable_unvalidated", mock: "available_simulated"};
const prefs = online => ({online_enabled: online, cache_enabled: false, provider_configured: true, scope: "host_session"});
const actions = {block: false, delete: false, quarantine: false, release_download: false, security_alert: false};

function nativePort() {
  let message, disconnect;
  const sent = [];
  return {
    sent, onMessage: {addListener: callback => { message = callback; }},
    onDisconnect: {addListener: callback => { disconnect = callback; }},
    disconnect: () => disconnect(), postMessage: request => sent.push(request),
    reply: value => message(value),
  };
}
function evidence() {
  return {
    reputation: {provider: "virustotal", status: "clean_report", simulated: false, reason: null,
      malicious: 0, suspicious: 0, harmless: 3, undetected: 2},
    cached: false, security_actions: {...actions},
    risk: {policy: "srdc.reputation.v1", severity: "informational",
      reasons: ["report_has_harmless_votes_and_no_adverse_votes"], ai_inference: model.real,
      simulated_ai_used: false, proves_safety: false, advisory_only: true},
  };
}
function harness({withdrawFails = false} = {}) {
  let now = 1;
  let sequence = 0;
  const calls = [];
  const client = {
    connect() {},
    close(reason) { session.reset(reason); },
    async request(op, params) {
      calls.push([op, params]);
      if (withdrawFails && op === "privacy.intelligence.set" && params.online_enabled === false) {
        return {ok: false, error: {code: "internal_error"}};
      }
      return {ok: true, result: {
        health: {status: "ready"}, "model.availability": model, "privacy.intelligence.get": prefs(false),
        "privacy.intelligence.set": prefs(params?.online_enabled), "intelligence.lookup": evidence(),
      }[op]};
    },
  };
  const session = companionSession(client, {uuid: () => `ticket_${++sequence}`, now: () => now});
  return {session, calls, advance: milliseconds => { now += milliseconds; },
    submit: (op, params = {}, owner = "document_a") => session.submit({op, params}, owner)};
}
test("manifest uses only required permissions and no mock entry point", async () => {
  const manifest = JSON.parse(await readFile(new URL("../../extension/manifest.json", import.meta.url), "utf8"));
  assert.equal(manifest.manifest_version, 3);
  assert.deepEqual(manifest.permissions.sort(), ["downloads", "nativeMessaging", "storage"]);
  for (const key of ["host_permissions", "content_scripts", "externally_connectable", "web_accessible_resources"]) {
    assert.equal(manifest[key], undefined);
  }
  assert.equal(manifest.background.service_worker, "worker.mjs");
  assert.equal(manifest.content_security_policy.extension_pages,
    "script-src 'self'; object-src 'none'; connect-src 'none'; base-uri 'none'");
  const transport = await readFile(new URL("../../extension/ui-transport.mjs", import.meta.url), "utf8");
  assert.match(transport, /development = false/);
  assert.doesNotMatch(transport, /mock-ui/);
});
test("sender and message validation deny page origins and arbitrary paths", () => {
  const runtime = {id: "fixture", getURL: path => `chrome-extension://fixture/${path}`};
  assert(authorizedSender({id: "fixture", url: runtime.getURL("popup.html"), frameId: 0}, runtime));
  assert(authorizedSender({id: "fixture", url: runtime.getURL("popup.html?dashboard=1")}, runtime));
  for (const sender of [
    {id: "other", url: runtime.getURL("popup.html")},
    {id: "fixture", url: "https://fixture.example.org/"},
    {id: "fixture", url: runtime.getURL("popup.html"), frameId: 2},
    {id: "fixture", url: runtime.getURL("popup.html"), tab: {incognito: true}},
  ]) assert(!authorizedSender(sender, runtime));
  assert(!validInternal({op: "file.sha256", params: {path: "C:/secret"}}));
  assert(!validInternal({op: "confirmLookup", params: {ticket: "ticket", consent: true}}));
  assert.equal(observable("sha256", digest + "\n"), null);
  assert.equal(observable("sha256", digest.toUpperCase()), digest);
  assert.equal(observable("url", url), url);
  for (const bad of [url+"?secret", url+"#fragment", "https://localhost/", "https://user@fixture.example.org/"]) {
    assert.equal(observable("url", bad), null);
  }
});
test("native requests correlate out of order and obey version 1", async () => {
  const port = nativePort();
  let nonce = 0;
  const client = new NativeClient(() => port, () => {}, {id: () => `id_${++nonce}`});
  client.connect();
  const first = client.request("health");
  const second = client.request("model.availability");
  assert.deepEqual(port.sent[0], {version: 1, id: "id_1", op: "health", params: {}});
  port.reply({version: 1, id: "id_2", ok: true, result: model});
  port.reply({version: 1, id: "id_1", ok: true, result: {status: "ready"}});
  assert.deepEqual(await first, {ok: true, result: {status: "ready"}});
  assert.deepEqual(await second, {ok: true, result: model});
});
test("malformed native replies close the port and reject pending calls", async () => {
  const port = nativePort();
  const reasons = [];
  const client = new NativeClient(() => port, reason => reasons.push(reason), {id: () => "id_a"});
  client.connect();
  const pending = client.request("health");
  const rejected = assert.rejects(pending, /invalid_response/);
  port.reply({version: 2, id: "id_a", ok: true, result: {status: "ready"}});
  await rejected;
  assert.deepEqual(reasons, ["invalid_response"]);
});
test("timeout and port disconnect fail without retries", async () => {
  const first = nativePort();
  let client = new NativeClient(() => first, () => {}, {timeout: 5, id: () => "id_a"});
  client.connect();
  await assert.rejects(client.request("health"), /timeout/);
  assert.equal(first.sent.length, 1);
  const second = nativePort();
  client = new NativeClient(() => second, () => {}, {id: () => "id_b"});
  client.connect();
  const pending = assert.rejects(client.request("health"), /disconnected/);
  second.disconnect();
  await pending;
  assert.equal(second.sent.length, 1);
});
test("lookup requires opt-in and owner-bound single-use consent", async () => {
  const {submit, calls} = harness();
  await submit("connect");
  assert.equal((await submit("prepareLookup", {kind: "url", value: url})).error, "online_disabled");
  await submit("setOnline", {enabled: true});
  const review = (await submit("prepareLookup", {kind: "url", value: url})).value;
  assert.equal(review.value, url);
  assert(!calls.some(([op]) => op === "intelligence.lookup"));
  const params = {ticket: review.ticket};
  assert.equal((await submit("confirmLookup", params, "other_document")).error, "consent_required");
  assert((await submit("confirmLookup", params)).ok);
  assert.deepEqual(calls.at(-1), ["intelligence.lookup", {kind: "url", value: url, consent: true}]);
  assert.equal((await submit("confirmLookup", params)).error, "consent_required");
});
test("consent expires and native reconnect resets online state and pending approval", async () => {
  const {submit, calls, advance, session} = harness();
  await submit("connect");
  await submit("setOnline", {enabled: true});
  const first = (await submit("prepareLookup", {kind: "sha256", value: digest})).value;
  advance(60000);
  assert.equal((await submit("confirmLookup", {ticket: first.ticket})).error, "consent_required");
  const next = (await submit("prepareLookup", {kind: "sha256", value: digest})).value;
  session.reset("disconnected");
  await submit("connect");
  assert.equal((await submit("snapshot")).value.online, false);
  assert.equal((await submit("confirmLookup", {ticket: next.ticket})).error, "consent_required");
  assert(!calls.some(([op]) => op === "intelligence.lookup"));
});
test("cancelled consent cannot be redeemed", async () => {
  const {submit, calls} = harness();
  await submit("connect");
  await submit("setOnline", {enabled: true});
  const {ticket} = (await submit("prepareLookup", {kind: "url", value: url})).value;
  await submit("cancelLookup", {ticket});
  assert.equal((await submit("confirmLookup", {ticket})).error, "consent_required");
  assert(!calls.some(([op]) => op === "intelligence.lookup"));
});
test("failed consent withdrawal disconnects the native session", async () => {
  const {submit} = harness({withdrawFails: true});
  await submit("connect");
  await submit("setOnline", {enabled: true});
  assert.equal((await submit("setOnline", {enabled: false})).error, "withdrawal_unconfirmed");
  const state = (await submit("snapshot")).value;
  assert.equal(state.connection, "disconnected");
  assert.equal(state.online, false);
});
test("native connection failure stays offline without a fallback", async () => {
  const client = new NativeClient(() => { throw new Error("host_missing"); }, reason => session.reset(reason));
  const session = companionSession(client);
  const call = (op, params = {}) => session.submit({op, params}, "fixture");
  assert.equal((await call("connect")).error, "host_missing");
  const snapshot = (await call("snapshot")).value;
  assert.equal(snapshot.connection, "disconnected");
  assert.equal(snapshot.online, false);
  assert.equal(snapshot.model, null);
});

test("recreating the worker drops online state but keeps only observed session activity", async t => {
  const cache = {};
  const id = "fixture";
  const active = await (async () => {
    async function generation(n) {
      let route, observed, port;
      const root = `chrome-extension://${id}/`;
      globalThis.chrome = {
        runtime: {
          id, getURL: path => root + path, sendMessage: async () => {},
          onMessage: {addListener: listener => { route = listener; }},
          connectNative(name) {
            assert.equal(name, "com.srdc.companion");
            port = nativePort();
            port.postMessage = request => {
              const replies = {
                health: {status: "ready"}, "model.availability": model,
                "privacy.intelligence.get": prefs(false), "privacy.intelligence.set": prefs(true),
              };
              queueMicrotask(() => port.reply({version: 1, id: request.id, ok: true, result: replies[request.op]}));
            };
            return port;
          },
        },
        downloads: {onCreated: {addListener: listener => { observed = listener; }}},
        storage: {session: {get: async () => ({...cache}), set: async next => Object.assign(cache, next)}},
      };
      await import(`../../extension/worker.mjs?fixture=${n}`);
      return {
        call: (op, params = {}) => new Promise(resolve =>
          route({op, params}, {id, url: root + "popup.html", documentId: "fixture_doc"}, resolve)),
        observe: observed, disconnect: () => port.disconnect(),
      };
    }
    const first = await generation(1);
    await first.call("connect");
    await first.call("setOnline", {enabled: true});
    assert.equal((await first.call("snapshot")).value.online, true);
    await first.observe({filename: "harmless.txt", url});
    first.disconnect();
    return generation(2);
  })();
  t.after(() => { delete globalThis.chrome; });
  assert.equal((await active.call("snapshot")).value.online, false);
  assert.equal((await active.call("snapshot")).value.connection, "disconnected");
  await active.observe({filename: "second.txt", url});
  assert.equal(cache.downloadActivity.count, 2);
  assert.deepEqual(Object.keys(cache.downloadActivity).sort(), ["count", "lastSeen"]);
});
test("native result validation rejects simulations, security actions, and unsafe claims", () => {
  for (const update of [
    result => { result.reputation.simulated = true; },
    result => { result.security_actions.block = true; },
    result => { result.risk.proves_safety = true; },
    result => { result.reputation.malicious = -1; },
  ]) {
    const result = evidence();
    update(result);
    assert.equal(nativeReply({version: 1, id: "id", ok: true, result}, "id", "intelligence.lookup"), null);
  }
  assert(nativeReply({version: 1, id: "id", ok: true, result: evidence()}, "id", "intelligence.lookup").ok);
});
test("download monitoring stores only anonymous event counter and UTC timestamp", async () => {
  let listener;
  let data = {};
  const downloads = {onCreated: {addListener: callback => { listener = callback; }}};
  const storage = {get: async () => data, set: async next => { data = next; }};
  observeDownloads(downloads, storage);
  await Promise.all([listener({filename: "personal.txt", url, id: 7}), listener({filename: "another"})]);
  assert.equal(data.downloadActivity.count, 2);
  assert.deepEqual(Object.keys(data.downloadActivity).sort(), ["count", "lastSeen"]);
  assert.equal(downloadLabel(data.downloadActivity), "2 · observed only");
});
test("browser hashing uses only bounded file bytes", async () => {
  assert.equal(await hashFile(new Blob(["abc"]), webcrypto.subtle),
    "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
  await assert.rejects(hashFile({size: MAX_FILE_BYTES + 1, arrayBuffer: () => assert.fail()}, webcrypto.subtle), /32 MiB/);
});
test("UI labels distinguish download activity, AI state and four outcomes", () => {
  assert.equal(downloadLabel(undefined), "No events yet");
  assert.equal(stateLabels({connection: "connected", model, online: false}).model, "Unavailable · unvalidated");
  assert.deepEqual(Object.values(STATUS_LABELS), ["Reputation unavailable", "Unknown reputation", "Clean report", "Malicious report"]);
});

test("toolbar and extension icons are original package PNG assets at all required sizes", async () => {
  const root = new URL("../../extension/", import.meta.url);
  const manifest = JSON.parse(await readFile(new URL("manifest.json", root), "utf8"));
  for (const size of [16, 32, 48, 128]) {
    const path = manifest.icons[size];
    assert.equal(path, `icons/shield-${size}.png`);
    const png = await readFile(new URL(path, root));
    assert.equal(png.subarray(0, 8).toString("hex"), "89504e470d0a1a0a");
    assert.equal(png.readUInt32BE(16), size);
    assert.equal(png.readUInt32BE(20), size);
    if (size <= 32) assert.equal(manifest.action.default_icon[size], path);
  }
});

test("popup sizing is intrinsic and dashboard exposes all eight navigation sections", async () => {
  const root = new URL("../../extension/", import.meta.url);
  const css = await readFile(new URL("popup.css", root), "utf8");
  assert.match(css, /:root\[data-view="popup"\]\s*\{\s*inline-size:\s*412px;/);
  assert.doesNotMatch(css, /100vw/);
  assert.match(css, /repeat\(5, minmax\(0, 1fr\)\)/);
  const html = await readFile(new URL("popup.html", root), "utf8");
  for (const panel of ["overview", "checks", "urls", "downloads", "history", "ai", "privacy", "diagnostics"]) {
    assert(html.includes(`aria-controls="${panel}"`));
    assert(html.includes(`<section id="${panel}"`));
  }
  assert(html.includes('id="diagnostic-extension-id"'));
});

test("only a calculated digest is eligible for clipboard copy", async () => {
  const values = [];
  const clipboard = {writeText: async value => { values.push(value); }};
  await copyDigest(digest, clipboard);
  for (const invalid of ["", digest + "\n", url, "C:/secret.txt"]) {
    await assert.rejects(copyDigest(invalid, clipboard), /No local digest/);
  }
  await assert.rejects(copyDigest(digest, {}), /Clipboard unavailable/);
  await assert.rejects(copyDigest(digest, {writeText: async () => { throw new Error("denied"); }}), /denied/);
  assert.deepEqual(values, [digest]);
});

test("download summaries reflect stored observations and handle absent times", () => {
  assert.equal(activitySummary({count: 0, lastSeen: new Date().toISOString()}).last, "No events yet");
  assert.equal(activitySummary({count: 2, lastSeen: "bad time"}).last, "Time unavailable");
  const activity = activitySummary({count: 2, lastSeen: "2026-01-01T09:30:00.000Z",
    filename: "private.txt", url});
  assert.equal(activity.total, "2");
  assert.match(activity.detail, /2 observed this session/);
  assert(!activity.detail.includes("private.txt"));
  assert(!activity.detail.includes(url));
  assert.equal(activitySummary({count: 999999}).total, "999,999+");
});

test("diagnostics preserve bounded disconnect reasons without preserving consent", async () => {
  const {session, submit} = harness();
  await submit("connect");
  await submit("setOnline", {enabled: true});
  session.reset("timeout");
  let state = (await submit("snapshot")).value;
  assert.equal(state.issue, "timeout");
  assert.equal(state.online, false);
  await submit("connect");
  state = (await submit("snapshot")).value;
  assert.equal(state.issue, null);
  assert.equal(state.online, false);
  assert.equal(severityLabel("high"), "High");
  assert.equal(severityLabel("safe"), "Indeterminate");
});
