# Changelog

## 0.2.0 - 2026-12-29

- Synchronize public IPv4 addresses from all four Better Stack monitoring regions (`as`, `au`, `eu`, `us`) for monitors that check all regions.
- Target the `Better-Stack-IPv4` address group.
- Require the expected four cluster arrays and validate the combined IPv4 set against the existing safety bounds.

## 0.1.2 - 2026-12-26

- Generalize the WAN_LOCAL ICMP rule setup for user-selected rule numbers.
- Remove the router-specific rollback example.

## 0.1.1 - 2026-12-26

- IPv4 feed parser and native EdgeOS group synchronizer.
- Verified TLS, bounded fetch, dedicated-group scope, dry-run, apply locking,
  change detection, syslog, and manual-recovery marker.
- Tests, GitHub Actions, installation and rollback documentation.
- Deployed and running in the maintainer's production EdgeOS environment.
