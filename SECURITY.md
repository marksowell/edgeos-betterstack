# Security

This project changes a firewall allowlist and should be treated as privileged software. Review code before installing. It is an unofficial project, not a security product or a guarantee of availability.

## Trust and limits

- The only network input is the official Better Stack HTTPS JSON endpoint. The system CA trust store, DNS, device time, and provider integrity remain dependencies. TLS is not a signed-feed integrity check. No insecure options, URLs supplied by remote data, remote scripts, redirects, or shell interpolation are used.
- IPv4 addresses from the exact lowercase `as`, `au`, `eu` and `us` feed arrays are canonical and validated against a conservative embedded special-use range list (see https://www.iana.org/assignments/iana-ipv4-special-registry/iana-ipv4-special-registry.xhtml). This is not a BGP allocation or geographical verification service; the provider's cluster categorization is trusted. Valid IPv6 is ignored. Unexpected count/schema changes fail closed with respect to widening the group.
- Fail-closed means no new rule or unrestricted group is created; existing membership is deliberately retained on download/validation failures. A stale allowlist is not proof of continued authorization.
- A script-specific flock serializes apply runs, not all EdgeOS admin sessions. The updater checks group drift before commit and validates group membership after commit. There is still a race with manual edits and other automation; avoid concurrent changes, and disable the task for maintenance. Native save writes the entire active router configuration, including any unrelated committed-but-unsaved changes. Keep configuration saved before running. EdgeOS commit failure may partially affect runtime state; manual verification is required.
- The commit marker blocks unattended retries after ambiguous failures, but cannot guarantee crash consistency under power loss. Do not remove it without reconciliation.
- The launcher switches the primary group to vyattacfg and relies on root-owned, non-writable-by-untrusted-user script directories and a trusted OS. No claim that root privileges are sandboxed. Older EdgeOS releases and Python 2.7 are legacy; maintain vendor-supported firmware when feasible, and validate after upgrades.
- A firewall rule with a source allowlist does not authenticate the origin of ICMP. Spoofing, shared rate limits, flood-induced monitoring failure and provider IP reassignment remain possible.
- Do not reuse the dedicated group for SSH, management, VPN or other services unless independently justified. This updater has no mechanism to verify every reference to that group.

## Reporting

Before a public release, the repository owner should enable GitHub private vulnerability reporting if available. Report security issues privately via that mechanism. Do not submit secrets or exploitable configuration details to public issues. No guaranteed response SLA.
