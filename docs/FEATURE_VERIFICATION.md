# SRDC Phase 6C feature verification

**Tested** means exercised against production logic. **Simulated** means a test double stood in for Chrome APIs or an external provider. **Blocked** means a prerequisite is absent. Browser UI tests run the production UI modules in an ordinary local Chrome document with the explicit preview transport. The JavaScript-to-Python protocol tests run the actual companion through process stdio. These are separate harnesses.

| Feature or boundary | Status | Evidence and limit |
| --- | --- | --- |
| System overview, file checks, URL reputation, download activity, analysis history, AI availability, privacy, diagnostics | Implemented, tested, simulated | Chrome fixture visits all eight dashboard sections with mock Chrome APIs and preview transport. |
| Compact popup sizing and responsive dashboard | Implemented, tested | Chrome measures the shared popup and dashboard layouts at desktop and narrow viewports. No toolbar-hosted action popup is launched by the fixture. |
| Dark, light and system appearance | Implemented, tested | Chrome fixture checks computed color scheme for explicit themes and simulated system preferences. |
| Keyboard navigation and consent dialog | Implemented, tested | Chrome fixture drives Tab, Enter and Escape using DevTools. It checks navigation focus, dialog autofocus and cancellation without lookup. Full assistive-technology certification remains pending. |
| Manual file SHA-256 | Implemented, tested | Chrome assigns a generated harmless text file to the production file input. Independent Node SHA-256 agrees with browser Web Crypto and the companion's authorized file hashing path in the protocol harness. |
| Download count and last seen time | Implemented, tested, simulated | The real monitor processes synthetic creation events. Only the count and timestamp survive. Download activity remains separate from scans. No real browser download event is claimed. |
| Worker restart and consent reset | Implemented, tested, simulated | Node reloads the worker module with a fresh Chrome API fixture and preserved session storage. The counter survives and online state does not. Chrome-managed idle termination is pending a real-extension lifecycle test. |
| Native request correlation, disconnect, timeout and malformed replies | Implemented, tested | JavaScript port tests drive faults. Separate Node-to-Python tests exchange real framed JSON, including an oversized frame. |
| History recording, retention and clear | Implemented, tested | Real companion and disposable SQLite fixtures confirm off by default, opt-in, expiration and deletion. Chrome preview exercises the history and privacy views. |
| Digest and URL reputation, quota, unavailable and stale responses, severity | Implemented, tested, simulated | Actual provider parsing and companion assessment use mocked HTTPS with a network-denying Python audit hook. URL identity and analysis age checks fail closed. No live data is queried. |
| Mock isolation, consent and advisory restrictions | Implemented, tested | Production source has no preview fallback. Exact-value consent, reset and fail-closed withdrawal are tested. Advisory responses cannot request a security action. |
| Registration preflight, view aliasing, ACL review | Implemented or reviewed, simulated | Registration receipts and occupied-view conflicts use in-memory fixtures. Identical HKCU views block ownership assumptions. Live writes and deployment ACL validation remain blocked. |
| Signed native launcher, real Chrome-to-host pairing, end-user integration | Blocked | Signature, trusted package inventory, runtime isolation checks, approval and lifecycle rehearsal are required. |
| Real AI inference and performance measurements | Blocked | Checkpoint provenance and approved isolated validation are outstanding. Simulated analysis is excluded from security assessment. |
| Automatic intervention and live provider provisioning | Unimplemented or disabled | No automatic blocking, quarantine or deletion is provided. No credentials were provisioned for Phase 6C. |
| Distribution and signing application | Blocked | License, redistribution rights, signing eligibility and release approval remain open. No publication or application was submitted. |
