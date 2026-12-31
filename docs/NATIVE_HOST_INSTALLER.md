# Secure Windows native host preparation

Phase 6A provides a read-only manifest/preflight tool, source for a fixed-purpose Windows launcher, and simulated registration transactions. It contains no writable Windows registry adapter. No installer or unsigned launcher was executed, no host was registered, and no credentials were provisioned.

## Runtime, launcher and signing

The Windows 11 x64 workspace uses Python 3.12.10 and SQLite 3.49.1. The existing validation environment reports PyTorch 2.16.0+cpu, Transformers 5.27.1, Safetensors 0.8.0, Regex 2025.11.3 and pip 26.3.1. The dependency consistency check passed. The companion itself uses the Python standard library. An isolated bootstrap was exercised with the installed Python and a temporary package of companion sources, without importing the model stack.

The [launcher source](../tools/native_host/launcher/Program.cs) accepts only Chrome's origin form and optional numeric parent-window argument. It starts an absolute, package-local `runtime\python.exe` with fixed executable arguments, a fixed working directory, and no shell. The [bootstrap](../tools/native_host/launcher/bootstrap.py) requires Python's isolated, no-site and no-bytecode flags and adds only the package root as an application import location. The host checks its exact allowlist before opening SQLite or any file grants. The origin string is a Chrome routing check and does not authenticate direct launches by another process running as the same Windows user. The installed trust boundary must protect that user's package and configuration paths.

The Microsoft-signed .NET Framework compiler already available on this machine compiled the x64 launcher in a temporary directory. The output was `NotSigned` and was not run. A [project file](../tools/native_host/launcher/Srdc.NativeHost.csproj) targets .NET Framework 4.8, supported on Windows 11. For a future free, open-source compiler path, use a pinned .NET SDK with the MIT-licensed Roslyn compiler and the appropriate targeting pack on an approved build runner. The legacy compiler proves compile feasibility. Reproducible release packaging and stdio behavior of a signed launcher still need verification. [Roslyn license](https://github.com/dotnet/roslyn/blob/main/License.txt) · [Windows .NET Framework compatibility](https://learn.microsoft.com/en-us/dotnet/framework/install/on-windows-and-server)

Smart App Control recognizes certificates from trusted providers. A hash match is not equivalent to trusted Authenticode, and a self-signed test certificate is not the release signing plan. Keep Smart App Control and Defender enabled and verify the final signed launcher, Python and dependencies on the intended Windows policy. A locally valid signature and matching signer pin are preflight requirements, not proof that a future launch will pass every device policy. Build tooling can be no-cost. Free trusted signing may be available to eligible open-source projects through SignPath Foundation, subject to admission and license review. SRDC has no confirmed signing grant, certificate, or signed distributable. A paid or organization-managed signing route may be needed. [Microsoft Smart App Control signing](https://learn.microsoft.com/en-us/windows/apps/develop/smart-app-control/code-signing-for-smart-app-control) · [SignPath Foundation](https://signpath.org/)

## Package layout and preflight

Stage an independently verified Windows x64 package, including its matching CPython interpreter, verified standard library/DLLs, and the companion source. Do not use a copied virtual environment for deployment. Keep active SQLite data outside the protected, versioned package.

```text
<protected-version-directory>/
  SRDC.NativeHost.exe
  bootstrap.py
  host.json
  runtime/python.exe
  runtime/...
  src/srdc/*.py
```

The protected config must contain exactly the operator-selected Chrome extension ID, no file grants and no VirusTotal configuration for first integration. Its absolute SQLite destination must be outside the package. The manifest is a separate JSON path and has exactly one `chrome-extension://<id>/` allowlist entry. Dry-run checks reject relative/UNC/device and alternate-stream paths, DOS device names, reparse points, unexpected file types, linked package files and files outside the inventory. The manifest target must be absent for a new installation. File names and exact SHA-256 values come from a detached version 1 JSON inventory with a `files` map. Obtain the inventory SHA-256 and the launcher's and Python executable's signer-certificate DER SHA-256 pins through an independently authenticated release channel. Do not compute new pins from a package of unknown provenance. The preflight bounds file and inventory sizes, verifies the entire staged tree, and requires successful Windows trust verification and pinned signer certificates before marking a plan reviewable. OS trust checks may consult system certificate infrastructure.

Run from the development repository. Supply the actual extension ID displayed in `chrome://extensions`.

```powershell
$python = 'D:/SRDC-Workspace/.venv/Scripts/python.exe'
& $python -B -m tools.native_host.prepare --extension-id $extensionId --print-manifest "$package\SRDC.NativeHost.exe"
& $python -B -m tools.native_host.prepare --dry-run --extension-id $extensionId --package $package --manifest $manifestPath `
  --inventory $inventoryPath --inventory-sha256 $approvedInventorySha256 `
  --launcher-signer $approvedLauncherCertificateSha256 --python-signer $approvedPythonCertificateSha256
```

The manifest-only command prints a proposal and does not verify package authenticity. Dry-run displays the intended manifest, protected configuration path and HKCU default-value registration without creating them. It reads Chrome's host key in both HKCU and HKLM registry views. An occupied alternate view, machine-level entry, or unrecognized target registration blocks the plan. Equal occupied HKCU views produce `registry_user_views_may_alias` and still block the plan. Equal values cannot prove physical key identity or ownership. An inaccessible registry view is a blocker. Existing files and registrations require a separate ownership review. The Phase 6A rehearsal used a fixture extension ID and found the host absent in all four queried views. It correctly stopped because no signed launcher or independent package and signer pins had been supplied. The fixture ID must not be installed. [ACL and registry-view requirements](RELEASE_READINESS.md#acl-and-registry-view-gate) · [Chrome host registration](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging)

## Transaction, rollback and uninstall

The in-memory registry fixtures model registering a clean target, upgrading with a previously verified ownership receipt, health-gated rollback, uninstall, and refusal to overwrite a changed registration. The real adapter is read-only. Windows registry reads and writes are not an atomic compare-and-swap. A future installer must serialize its operations, re-read ownership immediately before each write, and stop on external changes.

1. Verify package identity, file permissions, hashes, signatures, exact extension ID and all registry views again immediately before registration. Use an approved per-user install root and separate data directory. Directory ACLs and future immutability require a separate check. Stage the launcher and config off to the side before changing any registration.
2. Record the previous key/value and ownership in a protected receipt. After explicit approval, write only the default `REG_SZ` value under `HKCU\Software\Google\Chrome\NativeMessagingHosts\com.srdc.companion` in the reviewed registry view. Never write HKLM or shadow an unrelated registration. Read back the authored value.
3. Exercise harmless health and privacy requests from the allowed extension and check that an unauthorized extension is rejected. Keep both online intelligence and model loading disabled. On failure, restore the previous owned value, or remove only the new value if none existed. Compare against the receipt before touching it. If ownership changed, report the conflict with no cleanup.
4. On uninstall, close native sessions, remove only owned registrations and files, and verify that SRDC Shield returns to disconnected state. Preserve history, operator configuration and credentials by default. Offer separate, explicit data or credential removal decisions. Rehearse an interrupted installation before any rollout.

## Phase 6B approval checklist

- [ ] Supply and approve the exact SRDC Shield Chrome extension ID and intended Chrome profile.
- [ ] Approve a trusted signing route and verify signed launcher/runtime artifacts and independent release pins. Confirm licensing and review package provenance.
- [ ] Approve the versioned package root, protected config and data paths, ACLs, and a clean or verifiably owned per-user registry target. Keep registry, Defender and Smart App Control policies intact.
- [ ] Review the dry-run output, approved registration view, installer transaction, ownership receipt and rollback/uninstall procedure before allowing a write-capable installer.
- [ ] Rehearse the signed launcher with real Chrome stdio and refusal of unapproved origins. Verify health, history/privacy, timeouts, disconnect and offline/unvalidated states with harmless fixtures.
- [ ] Keep VirusTotal provisioning and model validation outside this registration approval. They need separate authorization, licensing or provenance as applicable.
