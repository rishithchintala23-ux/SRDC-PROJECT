# SRDC Shield Chrome extension

SRDC Shield is an unpacked Manifest V3 extension for download monitoring, local file hashing and consent-based advisory reputation lookup. The popup and dashboard offer the same controls. Dark, light and system appearance are available. No web page is injected with extension code.

## Load the production extension

1. Open `chrome://extensions` in Chrome 106 or newer. Use a separate development profile if possible.
2. Turn on **Developer mode** and choose **Load unpacked**. Select `D:\SRDC-Workspace\SRDC-PROJECT\extension` directly. Keep this source directory under your control.
3. Open **SRDC Shield** from the extensions menu. Use **Dashboard** for a tab-sized view. A disconnected companion is expected on a clean environment.
4. To use companion features, an approved installer must register `com.srdc.companion` for the exact extension ID displayed in Chrome. Keep that ID in both the manifest allowlist and the protected companion configuration. Then use **Connect companion**. Phase 4 did not register a host or modify Windows. [Chrome unpacked-extension instructions](https://developer.chrome.com/docs/extensions/get-started/tutorial/hello-world) · [Companion registration design](NATIVE_MESSAGING_PROTOCOL.md#secure-windows-host-registration-design)

| Available without the companion | Requires a registered, connected companion |
| --- | --- |
| Local browser-session count of download events, local SHA-256 for a selected file up to 32 MiB, interface theme and dashboard | Companion and AI availability, history and retention management, and consent-based SHA-256 or URL reputation lookups |
| | Online intelligence also requires approved terms, operator configuration and an available user credential. Each new native connection starts offline. |

The app shows observed download events separately from scans. It stores a bounded count and timestamp in browser-session storage, without retaining the download URL, filename, path or hash. It never pauses, modifies, opens, deletes, quarantines or releases downloads. A selected file is read and hashed in the extension page, without accessing its filesystem path or forwarding file bytes. Reputation results are displayed for the exact reviewed observable and are not automatically persisted. The history pane contains only existing companion analysis metadata, which is simulated or reports insufficient evidence.

## Permissions and boundaries

- `downloads` listens for creation events. No download-control methods are used.
- `nativeMessaging` exchanges version 1 JSON with the exact host name `com.srdc.companion`.
- `storage` keeps the appearance preference locally and download counters in browser-session storage.

There are no host permissions, content scripts, external message handlers, remotely hosted scripts or incognito access. The internal handler checks the extension ID, exact packaged page URL, top-level frame and sender document identity. It accepts only its defined operations and parameters. Native responses with malformed data, unexpected IDs, simulation markers on reputation evidence, or enabled security actions close the connection. UI rendering uses text nodes for untrusted data.

Each lookup needs explicit online opt-in and a separate confirmation dialog quoting the exact digest or URL and naming VirusTotal. The worker holds a short-lived, one-use ticket tied to the sender document and native session. Disconnecting, reconnecting or turning off online intelligence invalidates pending consent. The extension sends no automatic intelligence queries. URL identifiers reversibly encode the URL. Never confirm a confidential URL or a digest you lack permission to disclose. [Native Messaging permissions](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging) · [Download event API](https://developer.chrome.com/docs/extensions/reference/api/downloads) · [Threat intelligence and licensing](THREAT_INTELLIGENCE.md)

The provider requires the reported URL field to exactly match the requested URL. Canonicalization differences may cause unavailable evidence. Original analysis freshness remains unverified. Clean reports are historical evidence and do not guarantee safety. SRDC has no validated production AI model and sends no security actions. [Risk policy](RISK_ASSESSMENT.md)

## Directory layout

```text
extension/
  manifest.json
  worker.mjs, native.mjs, protocol.mjs, session.mjs
  monitor.mjs, hash.mjs
  popup.html, popup.css, popup.mjs, ui-state.mjs, ui-transport.mjs
tests/extension/
  shield.test.mjs
  build-preview.mjs, mock-ui.mjs
```

The [development preview](EXTENSION_TESTING.md) is a separate, explicitly built unpacked package. The production source has no mock fallback.
