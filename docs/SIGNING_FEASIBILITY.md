# Trusted signing feasibility

SignPath Foundation is the preferred potential no-cost route. Admission and Windows acceptance remain externally dependent. The existing x64 launcher builds with the installed compiler. The prior output was unsigned, and protected-device execution remains blocked. Microsoft's guidance requires trusted-provider certificates for the Smart App Control signing route. [Microsoft signing guidance](https://learn.microsoft.com/en-us/windows/apps/develop/smart-app-control/code-signing-for-smart-app-control)

| Eligibility condition | Phase 6D status |
| --- | --- |
| Maintained source, verifiable build | Partially resolved. Active repository and launcher source exist. Pin build inputs and demonstrate reproducible unsigned artifacts. |
| Eligible OSI license across included components without commercial dual licensing | Blocked pending owner approval and scope clearance. |
| Documented existing release in the form to be signed | Externally dependent. Existing developer builds establish neither an eligible release nor admission. Confirm the compliant release sequence with SignPath before publishing anything. |
| Sign only maintained artifacts | Partially resolved. Own launcher is the candidate. Preserve upstream Python signatures and notices. |
| MFA, reviewer and approver roles, per-release approval, product/version metadata | Externally dependent. Owner must establish and verify these controls. |
| Published signing and privacy policies and uninstall documentation | Partially resolved. Local privacy controls and uninstall design exist. Final policies and verified uninstall remain pending. |

[SignPath Foundation conditions](https://signpath.org/terms) · [Application page](https://signpath.org/apply)

The signed native host with read-only Chrome messaging is the closest fit for the existing local companion architecture. A managed deployment of the same audited package can use an organization's approved signing and policy controls, where available. A browser-only offline path can hash files and potentially run a separately validated model using a bundled runtime, but it still needs a trustworthy behavioral-report import and cannot collect Windows telemetry through Chrome download events. A loopback service would still need a trusted executable and would add local authentication, origin and lifecycle obligations. No alternative establishes signing eligibility or substitutes for Windows policy validation.
