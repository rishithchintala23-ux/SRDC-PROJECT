# SRDC Shield extension testing

Run from the development repository root. The tests use the current Node and Python environments. They do not need a registered native host or a live VirusTotal credential.

```powershell
$env:SRDC_PYTHON = (Resolve-Path ../.venv/Scripts/python.exe).Path
node --test tests/extension/shield.test.mjs tests/extension/protocol-integration.test.mjs
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:HF_HUB_DISABLE_TELEMETRY = '1'
& ../.venv/Scripts/python.exe -B -m unittest discover -s tests -v
```

The JavaScript suite covers manifest boundaries, icon dimensions, popup width rules, dashboard sections, clipboard handling, real-event summaries, exact sender and request validation, response correlation, malformed responses, timeouts, disconnects, one-use consent, expiry, reset on reconnect, simulation safeguards, download-event minimization, local SHA-256 and presentation states. Python tests use local fixtures and mocked provider HTTP. The URL-identity regression test ensures a malicious report for a different URL cannot be attributed to the requested URL.

The Phase 6C protocol harness starts the trusted Python interpreter with isolated flags and exchanges real Native Messaging frames over process pipes. Its backend is the production `Companion` with temporary SQLite, harmless file grants and an injected HTTP fixture. A Python audit hook denies socket use. The worker lifecycle regression recreates the actual worker module with new Chrome API doubles and retained session storage. It does not force Chrome's extension worker into an idle state.

## Chrome functional fixture

```powershell
node tests/extension/browser-integration.mjs 'C:/Program Files/Google/Chrome/Application/chrome.exe'
```

The script starts Headless Chrome with a fresh profile and loopback-only DevTools. It loads a local document with the production popup modules and test-only substitutes for the Chrome APIs and native transport. No Chrome extension, native host or unsigned launcher is installed or executed. Phase 6C verified navigation in all eight sections, Tab and Enter activation, focus and Escape on the consent dialog, simulation labeling, real file-picker input using generated text, SHA-256 parity, a synthetic download event summary, deferred history loading, light/dark/system appearance, and responsive layouts. The Chrome fixture and the Python pipe harness do not connect to each other. They cover separate boundaries. See the [verification matrix](FEATURE_VERIFICATION.md).

## Chrome layout regression

```powershell
node tests/extension/layout-check.mjs 'C:/Program Files/Google/Chrome/Application/chrome.exe'
```

The script uses a fresh temporary profile and measures production HTML and CSS in local frames, without loading the extension or running its scripts. Phase 5 measured a 412 CSS-pixel popup with one navigation row and a 432-pixel default layout height in a 250-pixel fixture frame. At 1,160 pixels the dashboard used a sidebar with an 884-pixel main area. At 390 pixels it stacked with a 366-pixel main area. The toolbar-hosted popup, clipboard with Chrome permissions, and registered-host behavior still require the interactive checks below.

## Explicit UI-only preview

Run `node tests/extension/build-preview.mjs` and load the printed temporary directory using Chrome's **Load unpacked**. The extension is named **SRDC Shield — Development Preview**. Its manifest has only the storage permission and no service worker. The preview cannot connect to the native host, observe real downloads or send a VirusTotal request. **Connect companion** opens preview state only, and lookup confirmation renders simulated unavailable evidence with no security result. Use synthetic inputs only. Remove the preview from Chrome when finished. The production manifest and transport are never overwritten.

## Browser verification checklist

- Verify both popup and dashboard navigation at narrow widths and with keyboard-only controls. Tab through the inputs, check focus visibility, and use Escape to dismiss either confirmation dialog. Verify light and dark modes.
- Load the production extension without a registered host and verify the disconnected state and disabled online controls. Pick a benign local text fixture and compare its SHA-256 with a trusted local utility. Check that selecting a file does not contact the companion.
- Download a benign fixture in the development profile. Verify the count increments and that no history record, remote lookup, or file action results. Check storage for only the counter and last-event timestamp.
- With separate approval for host registration, connect a fixture companion and verify the version 1 handshake, history settings, and transport errors. Open a lookup review, disconnect the native port before confirming, and verify the dialog closes and online intelligence switches off. Reconnect and review again. Use a fixture provider for these browser tests, never a live endpoint.
- Verify invalid native action flags or simulation markers fail closed. Verify empty, unavailable, unknown, clean-report and malicious-report UI states through fixtures and ensure no result initiates a browser action. Confirm the packet sent after consent contains exactly the displayed observable.

Automated tests exercise the JavaScript transport, UI state helpers and companion fixtures. Chrome-driven popup rendering and registered-host end-to-end checks are separate verification steps.
