import {nativeReply} from "./protocol.mjs";

export class NativeClient {
  constructor(openPort, changed, {timeout = 11500, id = () => crypto.randomUUID()} = {}) {
    this.openPort = openPort;
    this.changed = changed;
    this.timeout = timeout;
    this.id = id;
    this.port = null;
    this.pending = new Map();
  }
  connect() {
    if (this.port) return;
    const port = this.openPort();
    this.port = port;
    port.onMessage.addListener(message => {
      if (port !== this.port) return;
      const request = this.pending.get(message?.id);
      if (!request) {
        this.close("invalid_response");
        return;
      }
      const reply = nativeReply(message, message.id, request.operation);
      if (!reply) {
        this.close("invalid_response");
        return;
      }
      this.pending.delete(message.id);
      clearTimeout(request.timer);
      request.resolve(reply);
    });
    port.onDisconnect.addListener(() => {
      if (port === this.port) this.close("disconnected");
    });
  }
  request(operation, params = {}) {
    if (!this.port) return Promise.reject(new Error("disconnected"));
    if (this.pending.size >= 12) return Promise.reject(new Error("busy"));
    const id = this.id();
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => this.close("timeout"), this.timeout);
      this.pending.set(id, {operation, timer, resolve, reject});
      try {
        this.port.postMessage({version: 1, id, op: operation, params});
      } catch {
        this.close("disconnected");
      }
    });
  }
  close(reason) {
    const port = this.port;
    this.port = null;
    for (const entry of this.pending.values()) {
      clearTimeout(entry.timer);
      entry.reject(new Error(reason));
    }
    this.pending.clear();
    port?.disconnect();
    this.changed(reason);
  }
}
