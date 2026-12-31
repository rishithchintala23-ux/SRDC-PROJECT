# SRDC explainable risk assessment

Policy `srdc.reputation.v1` is an advisory rule set for existing third-party report evidence. It is uncalibrated. Engine votes can disagree, be correlated, or reflect an old or incomplete analysis. The rules do not estimate a probability, establish a ransomware family, or prove that a file or URL is safe.

| External evidence | Report state | Advisory severity |
| --- | --- | --- |
| At least three malicious votes | `malicious_report` | `high` |
| One or two malicious votes | `malicious_report` | `elevated` |
| Zero malicious votes and at least one suspicious vote | `unknown` | `elevated` |
| At least one harmless vote and no malicious or suspicious votes | `clean_report` | `informational` |
| Report absent, all engines undetected, or no decisive votes | `unknown` | `indeterminate` |
| Consent withheld, provider unavailable, rate limited, timeout, stale report, or invalid response | `unavailable` | `indeterminate` |
| Simulated evidence | Excluded from severity | `indeterminate` |

Every assessment includes its policy version, severity, machine-readable reasons, and the external report state alongside the evidence's source and counts. `clean_report` describes the report's votes. It is not a safe-to-open indication and never releases a withheld download. Cache age is measured from retrieval. Original analysis freshness is unverified. `high` is a review priority, not an automatic security alert.

The external reputation and AI states remain distinct. The host reports AI as `unavailable_unvalidated`, excludes simulated AI from risk assessment, and exposes `advisory_only: true` and `proves_safety: false`. All security-action flags remain false. No blocking, deletion, quarantine, download release, or genuine alert is implemented in this phase.

An extension may render the severity, source and explanation together after licensing and UI approval. It must preserve the difference between unavailable, unknown, clean-report evidence, and malicious-report evidence. It must never interpret unavailable or unknown as a clean result. See [threat intelligence](THREAT_INTELLIGENCE.md).
