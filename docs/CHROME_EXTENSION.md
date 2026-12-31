# SRDC Shield Chrome extension

SRDC Shield is an unpacked Manifest V3 extension for download monitoring, local file hashing and consent-based advisory reputation lookup. The compact popup has a 412 CSS-pixel intrinsic width and single-row navigation. The responsive dashboard organizes system overview, file checks, URL reputation, observed download activity, analysis history, AI availability, privacy and companion diagnostics into separate sections. Dark, light and system appearance are available. No web page is injected with extension code.

## Load the production extension

1. Open `chrome://extensions` in Chrome 106 or newer. Use a separate development profile if possible.
2. Turn on **Developer mode** and choose **Load unpacked**. Select `D:\SRDC-Workspace\SRDC-PROJECT\extension` directly. Keep this source directory under your control.
3. Open **SRDC Shield** from the extensions menu. Use **Dashboard** for a tab-sized view. A disconnected companion is expected on a clean environment.
4. To use companion features, an approved installer must register `com.srdc.companion` for the exact extension ID displayed in Chrome and in **Companion diagnostics**. Keep that ID in both the manifest allowlist and the protected companion configuration. Phase 6A can generate a manifest proposal and run read-only preflight. Registration still requires approval. [Chrome unpacked-extension instructions](https://developer.chrome.com/docs/extensions/get-started/tutorial/hello-world) · [Installer preflight and approval checklist](NATIVE_HOST_INSTALLER.md)

| Available without the companion | Requires a registered, connected companion |
| --- | --- |
| Local browser-session count of download events, local SHA-256 for a selected file up to 32 MiB, interface theme and dashboard | Companion and AI availability, history and retention management, and consent-based SHA-256 or URL reputation lookups |
| | Online intelligence also requires approved terms, operator configuration and an available user credential. Each new native connection starts offline. |

The app shows the actual browser-session download count and the last observed time, separately from analysis history. It retains no download URL, filename, path or hash. It never pauses, modifies, opens, deletes, quarantines or releases downloads. A selected file is read and hashed in the extension page, without accessing its filesystem path or forwarding file bytes. **Copy SHA-256** writes only the calculated digest after a click. If Chrome denies clipboard access, the digest is selected for manual copying. No clipboard permission was added. Reputation results display the reviewed observable, advisory severity, supporting votes and reasons without automatically persisting results. The history pane contains companion analysis metadata, which is simulated or reports insufficient evidence.

## Permissions and boundaries

- `downloads` listens for creation events. No download-control methods are used.
- `nativeMessaging` exchanges version 1 JSON with the exact host name `com.srdc.companion`.
- `storage` keeps the appearance preference locally and download counters in browser-session storage.

There are no host permissions, content scripts, external message handlers, remotely hosted scripts or incognito access. The internal handler checks the extension ID, exact packaged page URL, top-level frame and sender document identity. It accepts only its defined operations and parameters. Native responses with malformed data, unexpected IDs, simulation markers on reputation evidence, or enabled security actions close the connection. UI rendering uses text nodes for untrusted data.

Each lookup needs explicit online opt-in and a separate confirmation dialog quoting the exact digest or URL and naming VirusTotal. The worker holds a short-lived, one-use ticket tied to the sender document and native session. Disconnecting, reconnecting or turning off online intelligence invalidates pending consent. The extension sends no automatic intelligence queries. URL identifiers reversibly encode the URL. Never confirm a confidential URL or a digest you lack permission to disclose. [Native Messaging permissions](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging) · [Download event API](https://developer.chrome.com/docs/extensions/reference/api/downloads) · [Threat intelligence and licensing](THREAT_INTELLIGENCE.md)

The download listener is registered when the service worker loads. Counters persist through worker suspension in `chrome.storage.session`, not across browser sessions, and Chrome history is never queried to fill missed events. Online state and consent tickets exist only in worker memory. Worker or host disconnects clear consent, and the interface does not retry lookups or reconnect automatically. [Chrome service worker lifecycle](https://developer.chrome.com/docs/extensions/develop/concepts/service-workers/lifecycle)

The provider requires the reported URL field to exactly match the requested URL. Canonicalization differences may cause unavailable evidence. Reports with a supplied analysis timestamp older than 30 days are unavailable. Missing dates leave age unknown. Clean reports are historical evidence and do not guarantee safety. SRDC has no validated production AI model and sends no security actions. [Risk policy](RISK_ASSESSMENT.md)

## Directory layout

```text
extension/
  manifest.json
  icons/shield-{16,32,48,128}.png
  worker.mjs, native.mjs, protocol.mjs, session.mjs
  monitor.mjs, hash.mjs
  popup.html, popup.css, popup.mjs, ui-state.mjs, ui-transport.mjs
tests/extension/
  shield.test.mjs
  build-preview.mjs, mock-ui.mjs
```

The [development preview](EXTENSION_TESTING.md) is a separate, explicitly built unpacked package. The production source has no mock fallback.
