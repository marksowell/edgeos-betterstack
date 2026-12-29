# Repository guidance

## Project scope

- Synchronize only validated individual public IPv4 addresses from Better Stack's exact lowercase `as`, `au`, `eu` and `us` cluster arrays into the existing `Better-Stack-IPv4` address group. Its description is `Better Stack IPv4 - Automatically maintained`.
- IPv6 is intentionally ignored. Reject malformed feed entries, duplicate JSON keys, unexpected schema or counts, and scoped IPv6 literals.
- Never create, delete, or recreate the dedicated group. Never modify unrelated groups, firewall rules, or router settings.
- Never execute downloaded content or interpolate feed data into a shell command.

## Security and compatibility

- Preserve HTTPS certificate verification, a TLS 1.2 minimum, redirect rejection, proxy/environment isolation, bounded downloads, and timeouts.
- Keep the updater compatible with the target EdgeOS Python 2.7 and curl versions. Do not add runtime dependencies without a strong need.
- Feed or validation failures must leave firewall configuration untouched. Keep apply locking, membership change detection, transaction verification, and manual recovery safeguards.
- Do not weaken security controls just to simplify implementation. Prefer straightforward, auditable code.
- Keep documentation clear about the limits of transaction recovery, power-loss durability, and concurrency with manual EdgeOS configuration sessions.

## Validation and router access

- Tests must be offline and must not touch a router. Run the Python 3 suite and shell syntax check for code changes; report Python 2.7 test results separately.
- Never execute commands against a live router without explicit user approval.
- Treat production compatibility as specific to the deployment and evidence reported; do not claim failure-path atomicity without testing it.
- Keep README, SECURITY, RESEARCH, and CHANGELOG claims consistent with verified behavior.
- Preserve existing user changes in the worktree when editing files.
