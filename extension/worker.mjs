import {observeDownloads} from "./monitor.mjs";
import {NativeClient} from "./native.mjs";
import {authorizedSender} from "./protocol.mjs";
import {companionSession} from "./session.mjs";

const client = new NativeClient(() => {
  const port = chrome.runtime.connectNative("com.srdc.companion");
  // Reading lastError suppresses Chrome's default log without exposing host details.
  port.onDisconnect.addListener(() => { void chrome.runtime.lastError; });
  return port;
}, reason => session.reset(reason));
const session = companionSession(client, {
  announce: state => { chrome.runtime.sendMessage({type: "srdc.session", state}).catch(() => {}); },
});
chrome.runtime.onMessage.addListener((message, sender, respond) => {
  if (!authorizedSender(sender, chrome.runtime)) return false;
  session.submit(message, sender.documentId).then(respond);
  return true;
});
observeDownloads(chrome.downloads, chrome.storage.session);
