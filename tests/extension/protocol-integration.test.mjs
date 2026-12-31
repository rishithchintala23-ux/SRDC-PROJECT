import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {createHash} from "node:crypto";
import {once} from "node:events";
import {mkdtemp, readFile, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import test from "node:test";
import {setTimeout as delay} from "node:timers/promises";
import {fileURLToPath} from "node:url";
import {hashFile} from "../../extension/hash.mjs";
import {NativeClient} from "../../extension/native.mjs";
import {companionSession} from "../../extension/session.mjs";

const source = fileURLToPath(new URL("./companion_fixture.py", import.meta.url));
const python = process.env.SRDC_PYTHON || fileURLToPath(new URL("../../../.venv/Scripts/python.exe", import.meta.url));
const harmless = "SRDC harmless integration fixture\n";
const expected = createHash("sha256").update(harmless).digest("hex");

const event = () => {
  const handlers = new Set();
  return {
    addListener: handler => handlers.add(handler),
    emit: value => { for (const handler of handlers) handler(value); },
  };
};
function header(size) {
  const result = Buffer.alloc(4);
  result.writeUInt32LE(size);
  return result;
}
async function launch(t, mode = "normal") {
  const dir = await mkdtemp(join(tmpdir(), "srdc-protocol-"));
  const path = join(dir, "harmless.txt");
  await writeFile(path, harmless);
  const child = spawn(python, ["-ISB", source, dir, mode], {windowsHide: true});
  child.stdin.on("error", () => {});
  const exited = once(child, "close");
  // Attach a rejection handler even if startup fails before a test awaits it.
  exited.catch(() => {});
  t.after(async () => {
    child.stdin.end();
    if (!await Promise.race([exited.then(() => true, () => true), delay(1000, false, {ref: false})])) child.kill();
    await exited.catch(() => {});
  });
  const port = {onMessage: event(), onDisconnect: event(), disconnect: () => child.stdin.end()};
  let buffered = Buffer.alloc(0);
  child.stdout.on("data", chunk => {
    buffered = Buffer.concat([buffered, chunk]);
    while (buffered.length >= 4) {
      const size = buffered.readUInt32LE();
      assert(size > 0 && size <= 65536, "Invalid fixture frame size");
      if (buffered.length < 4 + size) break;
      const message = JSON.parse(buffered.subarray(4, size + 4).toString("utf8"));
      buffered = buffered.subarray(4 + size);
      port.onMessage.emit(message);
    }
  });
  child.on("close", () => port.onDisconnect.emit());
  port.postMessage = message => {
    const body = Buffer.from(JSON.stringify(message));
    child.stdin.write(Buffer.concat([header(body.length), body]));
  };
  let id = 0;
  async function raw(op, params = {}) {
    const identifier = String(++id);
    return new Promise((onReply, reject) => {
      const timer = setTimeout(() => reject(new Error("fixture_timeout")), 5000);
      port.onMessage.addListener(message => {
        if (message.id === identifier) {
          clearTimeout(timer);
          onReply(message);
        }
      });
      port.postMessage({version: 1, id: identifier, op, params});
    });
  }
  return {child, exited, path, port, raw};
}

test("isolated Python companion, browser hash and independent digest agree", {timeout: 10000}, async t => {
  const {raw, path} = await launch(t);
  const bytes = await readFile(path);
  const local = await hashFile(new Blob([bytes]));
  const reply = await raw("file.sha256", {grant_id: "fixture"});
  assert.equal(reply.result.sha256, expected);
  assert.equal(reply.result.sha256, local);
  assert.equal(reply.result.bytes, bytes.length);
  assert.equal((await raw("file.sha256", {path})).error.code, "invalid_params");
  assert.equal((await raw("file.sha256", {grant_id: "other"})).error.code, "file_not_authorized");
});

test("JavaScript session and real Python frames enforce consent and advisory evidence", {timeout: 12000}, async t => {
  const {port} = await launch(t);
  const client = new NativeClient(() => port, reason => session.reset(reason), {timeout: 5000});
  const session = companionSession(client);
  const call = (op, params = {}) => session.submit({op, params}, "document");
  assert.equal((await call("connect")).value.model.real, "unavailable_unvalidated");
  assert.equal((await call("prepareLookup", {kind: "sha256", value: expected})).error, "online_disabled");
  await call("setOnline", {enabled: true});
  const old = (await call("prepareLookup", {kind: "sha256", value: expected})).value;
  assert((await call("setOnline", {enabled: false})).ok);
  await call("setOnline", {enabled: true});
  assert.equal((await call("confirmLookup", {ticket: old.ticket})).error, "consent_required");
  async function lookup(kind, value) {
    const review = (await call("prepareLookup", {kind, value})).value;
    const response = await call("confirmLookup", {ticket: review.ticket});
    assert(response.ok, JSON.stringify(response));
    assert(Object.values(response.value.security_actions).every(flag => flag === false));
    assert.equal(response.value.risk.proves_safety, false);
    assert.equal(response.value.risk.ai_inference, "unavailable_unvalidated");
    return response.value;
  }
  assert.equal((await lookup("sha256", expected)).reputation.status, "clean_report");
  const url = "https://fixture.example.org";
  const adverse = await lookup("url", url + "/report");
  assert.equal(adverse.risk.severity, "high");
  assert.deepEqual(adverse.risk.reasons, ["three_or_more_malicious_engine_votes"]);
  assert.equal((await lookup("url", url + "/stale")).reputation.reason, "stale_report");
  assert.equal((await lookup("url", url + "/wrong")).reputation.reason, "invalid_provider_response");
  assert.equal((await lookup("sha256", expected)).reputation.reason, "local_rate_limit");
  client.close("disconnected");
  assert.equal((await call("snapshot")).value.online, false);
});

test("real framing handles disabled history, retention, clearing and offline provider", {timeout: 10000}, async t => {
  const live = await launch(t, "offline");
  const analyze = () => live.raw("behavior.analyze", {
    mode: "mock", task: "binary", evidence_source: "synthetic_fixture",
    report: {schema: "srdc.behavior.v1", streams: {api: ""}},
  });
  assert.equal((await analyze()).result.history_recorded, false);
  assert.equal((await live.raw("history.list", {limit: 5})).result.scans.length, 0);
  await live.raw("privacy.set", {history_enabled: true, retention_days: 7});
  const scan = (await analyze()).result;
  assert.equal(scan.simulated, true);
  assert.equal((await live.raw("history.list", {limit: 5})).result.scans[0].scan_id, scan.scan_id);
  await live.raw("history.clear");
  assert.equal((await live.raw("history.list", {limit: 5})).result.scans.length, 0);
  await live.raw("privacy.intelligence.set", {online_enabled: true, cache_enabled: false});
  const reputation = await live.raw("intelligence.lookup", {kind: "sha256", value: expected, consent: true});
  assert.equal(reputation.result.reputation.reason, "provider_not_configured");
  const old = await launch(t, "retention");
  assert.equal((await old.raw("history.list", {limit: 5})).result.scans.length, 0);
});

test("real protocol fails closed on oversized frames", {timeout: 10000}, async t => {
  const {child, exited, port} = await launch(t);
  const response = new Promise(resolve => port.onMessage.addListener(resolve));
  child.stdin.write(header(96 * 1024 + 1));
  assert.equal((await response).error.code, "invalid_frame_size");
  assert.equal((await exited)[0], 1);
});
