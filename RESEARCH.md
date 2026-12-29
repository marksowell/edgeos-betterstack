# Research and validation

Checked 2026-12-25.

## Official feed

- https://betterstack.com/docs/uptime/api/ip-addresses/ documents a JSON object mapping cluster names to arrays of IPv4 and IPv6 strings. It warns that clusters and IPs can change.
- https://betterstack.com/docs/uptime/frequently-asked-questions/ recommends refreshing an IP allowlist hourly.
- https://betterstack.com/docs/uptime/locations-and-regions/ describes region selection and the tradeoff of removing regions.
- https://incidents.betterstack.com/ips-by-cluster.json was fetched successfully over HTTPS in the development environment and independently on the user's router. Observed keys: as, au, eu, us. The checked-in snapshot records all four arrays as a fixture, not trusted runtime input. The updater requires precisely these four arrays and combines only validated IPv4 entries from them.

A curl request with the same protocol/TLS/time/size flags succeeded in the development environment via its required network proxy. The production fetch deliberately strips proxy and CA environment overrides; the sandbox cannot resolve the host with that clean environment. The user's router successfully fetched the endpoint directly with regular curl; test the exact hardened mode there before installation.

## Prior art and licenses

| Project | Findings | License check |
| --- | --- | --- |
| https://github.com/Geodan/geodan-edgeos | Existing group synchronization from an input file; README recommends insecure curl for installation. | GitHub API reports no license; do not copy. |
| https://github.com/diaznet/edgerouter-fqdns | FQDN resolution with EdgeOS operational/configuration wrappers. Wrapper source confirms native begin/commit/end pattern. | GitHub API reports MIT. |
| https://github.com/WaterByWind/edgeos-bl-mgmt | Related block/allowlist automation, not Better Stack regional synchronization. | GitHub API reports MIT. |
| https://gist.github.com/cnicodeme/2c4b59f646835e84edda0849a1cab351 | Better Uptime generic Linux ipset updater; not an EdgeOS configuration transaction, not US-only. | No explicit license observed; do not copy. |

These are references, not dependencies. Implementation is independently written; no third-party source was incorporated. The MIT license applies to this project's source. GitHub API license metadata was checked, but not all upstream source files were accessible for detailed review.

Native wrapper permission caveat: https://community.ui.com/questions/a4917ef1-c4f0-47a3-9582-39a095b4b0a3 explains that the configuration wrapper must run with primary group vyattacfg. This informed the fixed launcher. Neither that discussion nor upstream scripts establish compatibility on every EdgeOS release.

## Validation scope

- Python 3 local unit tests and shell syntax checks.
- Live feed schema and selected IPv4 values across all four regions confirmed.
- Python 2.7-compatible syntax/library choices, with a Python 2.7 CI test planned. No Python 2.7 interpreter available in the local development environment.
- Router provides Python 2.7.13, curl 7.52.1, and the native configuration wrapper.
- The maintainer reports that this version is running in the target production EdgeOS environment, covering the deployed transaction and scheduled-task path in that environment. This review did not access or modify a router. Failure recovery, power-loss behavior, and concurrent manual configuration changes remain unverified.
- Remaining compatibility checks: failure-path candidate cleanup, partial commit/save recovery, power-loss behavior, and manual configuration concurrency. Successful production runs reported by the maintainer verify the normal transaction and scheduled path for that deployment; they do not establish atomicity or every failure path. See the unreferenced-group trial in README for the documented validation procedure.

Local test result after scoped-IPv6 validation fix: 20 tests discovered; 19 passed and 1 root-only lock contention test skipped because the development shell has no root privileges. Shell syntax check passed. The Python 2.7 container run was unavailable in this environment because the Docker daemon was not running; CI is configured to exercise the lock test as root in that container.
