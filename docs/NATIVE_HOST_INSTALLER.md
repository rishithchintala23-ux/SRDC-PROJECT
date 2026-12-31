# Native host installer design

This is a deployment design. Phase 5 did not build or run an installer, register a host, edit the registry, or provision a credential.

## Package and preflight

- Ship an Authenticode-signed installer and launcher with a verified package manifest covering the launcher, pinned Python runtime, dependencies and companion code. Verify publisher identity, signature and artifact hashes before writing any install state. The launcher starts the pinned runtime with a fixed working directory and absolute configuration path, without a shell or inherited Python import overrides. It forwards only Chrome's caller-origin and optional parent-window arguments. Stdout stays reserved for binary Native Messaging.
- Install under the current user without elevation by default. Use a private installation directory with restrictive permissions. Keep writable application data separate from the versioned package, and keep the Windows Credential Manager secret outside package configuration. Reject reparse points and paths outside approved roots. Start the host in offline mode with no file grants by default.
- Obtain the exact extension ID from the approved package identity or from the specific unpacked install being authorized. Validate its format and show it for confirmation before registration. Put only that ID in both the host manifest's `allowed_origins` and the operator configuration's `extension_ids`. Changing the unpacked path or extension package can change the ID. Do not widen the allowlist to recover from a mismatch.
- Inventory the exact per-user registration in Chrome's applicable registry views and detect an existing machine-level registration or conflicting path. Read and preserve the prior value type, contents and ownership for rollback. Abort on an unrecognized owner or a conflicting entry. The dry run must disclose planned paths and registry keys, with no secrets or writes. [Chrome native host registration](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging)

## Registration transaction

1. After explicit approval, stage the signed artifacts under a new versioned directory, verify hashes again, and create a manifest with the absolute launcher path and exact extension origin.
2. Validate the launcher and manifest with a local version 1 health fixture before registration. The fixture must use benign data and cannot perform an external reputation lookup.
3. Point the default string value of `HKCU\Software\Google\Chrome\NativeMessagingHosts\com.srdc.companion` at the absolute manifest path in the supported registry view. Document and detect conflicting 32- and 64-bit values. Do not write HKLM or shadow an existing unrelated host.
4. Read back the exact value and artifact hashes. In an approved Chrome profile, verify that the allowed extension can connect and a different ID is rejected. Check that a disconnected host, missing provider credential and unvalidated AI remain clearly exposed without security actions. Mark the transaction complete only after verification.

## Rollback

Keep the previous verified version in place until the new registration passes. Use a local, access-controlled receipt recording the prior value, the exact value written and the new version directory, with no credentials or report content. If installation or verification fails, restore the prior owned value, or remove only the value created by this transaction if none existed. Compare the current value with the receipt before making changes. If it differs, stop and report the conflict. Keep prior data and credentials intact. Remove only staged files verified as owned by the failed version. Test interruption before and after the registration write using disposable fixture state before approving rollout.

## Uninstall

Close native sessions and verify the registration still points to this install. Remove only the owned registration value and owned package files. Preserve history, configuration and the user-scoped credential by default. Offer separate, explicit choices to remove data or the `SRDC/VirusTotal` credential, with paths and effects displayed before approval. Do not remove Chrome, change the extension ID, delete unrelated values or modify another user's profile. Verify that the uninstalled extension reports a disconnected host while browser-local hashing and download monitoring continue to work.

Release requires built and signed packages, approved registry registration, rollback/uninstall tests and a browser-driven allowlist check. This design does not enable online intelligence or real AI inference.
