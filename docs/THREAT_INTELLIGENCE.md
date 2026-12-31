# SRDC threat intelligence

Phase 3B implements a read-only VirusTotal API v3 client. The backend retrieves existing reports via `GET /api/v3/files/{sha256}` and `GET /api/v3/urls/{id}` on `https://www.virustotal.com:443`. URL IDs are unpadded URL-safe Base64, so VirusTotal can recover the original URL. The companion never opens that URL, submits it for scanning, uploads a file, or requests a scan or rescan. Certificates and hostnames use the Python TLS defaults. The transport uses no environment proxy and refuses every redirect. [File reports](https://docs.virustotal.com/reference/file-info) · [URL reports](https://docs.virustotal.com/reference/url-info) · [URL identifiers](https://docs.virustotal.com/reference/url)

## Consent and credentials

1. The licensed local operator provisions a Generic Credential for the current Windows user in Windows Credential Manager with target `SRDC/VirusTotal` and the API key in the password field. Use an approved interactive or managed secret provisioning flow. Do not place the key in the repository, host config, launcher arguments, extension messages, environment or logs. The host reads the credential on demand after consent gates pass. This is OS-user-scoped storage, so the intended security boundary excludes other processes acting as the same Windows user. Credential provisioning was not performed in Phase 3B. [Windows CredReadW](https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-credreadw)
2. The protected operator configuration may contain a `virustotal` object. Omit it for deployment without a provider. Only set `terms_confirmed` to true after an authorized review of permitted use. This local flag is an attestation and cannot verify a license. No credential is stored in this object.
3. Every new host starts offline with an empty cache and cache use disabled. In the extension, use the approved service worker as the sole caller. Ask the user to enable online intelligence for the connected host, then require a separate affirmative decision for the exact digest or URL before sending `consent: true`. Present the recipient and explain that a hash can identify a file and that Base64 is reversible. Never prefetch, automatically chain hashing into lookup, or forward a consent flag from a webpage. The backend enforces both gates, including cache reads, but the trusted extension must establish the actual user gesture. A native port disconnect discards that session's consent and cache.

```json
{
  "virustotal": {
    "terms_confirmed": true,
    "requests_per_minute": 4,
    "requests_per_day": 500,
    "timeout_seconds": 4,
    "cache_seconds": 300,
    "cache_entries": 64
  }
}
```

## Validation, limits and persistence

- File observables must be exactly 64 hex characters. File authorization remains separate. The hashing endpoint accepts only a local operator's grant-backed regular-file handle, with Phase 3A's fixed-drive, reparse-point and size checks. An explicit digest lookup can use a digest from another trusted source. It grants no filesystem access.
- URLs accept at most 2,048 ASCII characters, an explicit HTTP or HTTPS scheme, and a DNS-style host. Reject IP literals, local-style host suffixes, single-label names, user info, explicit ports, query strings, fragments, backslashes, and malformed percent escapes. This avoids common credential-bearing URL forms. Private names or credentials can still appear in accepted hostnames or paths. Never approve confidential URLs. The host performs no DNS lookup for the submitted hostname.
- The local quota defaults to 4 attempted requests per rolling minute and 500 per rolling day. Operator limits may be set from 1 to 60 per minute and up to 5,000 per day, subject to the applicable license. Server limits still apply across installations and other clients. SQLite shares counters and cooldown across local host processes using the same protected database. It stores attempt timestamps and the next allowed time only. Old timestamps are pruned on new attempts. HTTP 429 honors a bounded `Retry-After` or uses a 60-second cooldown. No automatic retry is made. [VirusTotal error codes](https://docs.virustotal.com/reference/errors)
- Requests default to a 4-second socket timeout with deadline checks at report-read boundaries. The standalone host watchdog caps request execution at 10 seconds if DNS, socket or other calls stall. Successful report bodies must be uncompressed JSON and are capped at 1 MiB. The client keeps only the four bounded engine counts used by the policy. Raw responses, exception content, paths, API keys and observable values are not logged or persisted.
- The optional cache is in memory only. It holds up to 64 entries for five minutes by default, with bounded operator overrides. Cache keys are one-way digests, not raw observable strings. Cached results include only normalized reputation fields. The cache never stores transient provider failures and clears when either online intelligence or cache use is disabled. Session exit clears the cache. It does not prove report freshness and does not apply to scans/history storage.

A successful cache hit can supply a prior normalized report without network traffic while online consent is still active. When no usable cache or provider response is available, return `unavailable` with a stable reason. A nonexistent report returns `unknown`. A URL report must identify the exact requested URL in its `attributes.url` field. Missing or differing values fail closed, including canonicalized aliases or redirects that may otherwise be benign. The provider's canonical URL ID is validated for shape. SRDC does not reproduce VirusTotal's canonicalization. At retrieval, a valid supplied analysis timestamp older than 30 days produces `stale_report` without votes. Malformed timestamps and timestamps more than five minutes in the future fail closed. Missing timestamps leave analysis age unknown. Cache expiration measures time since retrieval and may add up to the configured TTL to the age of an accepted report. Version 1 does not forward the provider timestamp. [URL object fields](https://docs.virustotal.com/reference/url-object) · [Risk rules](RISK_ASSESSMENT.md) · [Native Messaging protocol](NATIVE_MESSAGING_PROTOCOL.md)

## Licensing and release gate

VirusTotal states that the public API is limited to four requests per minute and 500 per day, excludes commercial products and services, and excludes business workflows that do not contribute new files. A public API key does not authorize redistribution of data or production integration. Premium or Google Threat Intelligence access is governed by the applicable agreement. Obtain written confirmation that the intended requests, cache, UI display of counts and derived severity, and distribution model are permitted. Keep the provider unconfigured for release until those rights and the consent flow are approved. Phase 3B tests use mocked HTTP only. [Public versus Premium API](https://docs.virustotal.com/reference/public-vs-premium-api) · [VirusTotal API terms guidance](https://docs.virustotal.com/reference/intro/getting-started)
