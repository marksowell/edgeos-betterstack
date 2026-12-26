# edgeos-betterstack

Keep a dedicated Ubiquiti EdgeRouter / EdgeOS IPv4 firewall address group synchronized with Better Stack's **United States monitoring IPs**. Designed for EdgeOS 2.x, including EdgeRouter 4 v2.0.8-hotfix.1. Unofficial; not affiliated with Ubiquiti or Better Stack.

**Status: v0.1.0, pre-release.** The feed and local tests have been checked. Native EdgeOS transactions and scheduler behavior have not yet been tested on physical hardware. Complete the isolated, unreferenced-group trial below before enabling automation. Do not install blindly on a production router.

## What it does

- Fetches https://incidents.betterstack.com/ips-by-cluster.json via curl over IPv4 with verified HTTPS, TLS 1.2 or newer, no redirects, no proxy, and time/size limits. No downloaded executable code, tokens, pip packages or external dependencies.
- Selects only the exact lowercase `us` array; validates each entry, ignores syntactically valid IPv6, deduplicates public IPv4 host addresses, rejects malformed or special-use IPv4, and refuses results outside 2–64 unique IPv4 addresses. These conservative bounds deliberately stop updates on unexpected feed changes; investigate and review the code before changing them.
- Changes only the addresses of the existing dedicated `Better-Stack-US-IPv4` group. No automatic group creation, rule editing, interface changes, deleting whole groups, or direct iptables/ipset manipulation.
- Compares against active configuration, stages additions before removals in a single native configuration session, checks for group drift, commits once, verifies the active group, then saves once. No configuration writes when membership is unchanged.
- Locks apply runs and logs to syslog. Failed fetch/validation/staging causes no commit. An unresolved commit, verification, save or session-end error leaves a marker and blocks future unattended writes until reviewed.
- Provides `--feed-only`, `--dry-run` and explicit `--apply` modes.

This is an IP allowlist, not authentication. Spoofed sources, upstream denial of service, provider feed compromise, stale entries, and false monitoring alerts remain possible. See SECURITY.md.

## Requirements

- EdgeOS 2.x and a local admin access path independent of the monitor.
- Python 2.7 (standard library only); Python 3 also supported for offline tests.
- curl with HTTPS, TLS 1.2, `--proto`, `--max-filesize` and a working CA store/time synchronization.
- Native Vyatta operational/configuration wrappers; root scheduler and primary group `vyattacfg`.
- Better Stack ping monitor restricted to the US region and IPv4. If a subscription does not offer US-only monitoring, do not use this allowlist for that monitor.

The live feed as checked on 2026-12-25 held 8 US IPv4 and 8 US IPv6 addresses. The snapshot in tests is for test reproducibility, **not** a permanent allowlist. Better Stack recommends an hourly refresh. Documentation:

- https://betterstack.com/docs/uptime/api/ip-addresses/
- https://betterstack.com/docs/uptime/frequently-asked-questions/
- https://betterstack.com/docs/uptime/locations-and-regions/

## 1. Read-only compatibility checks

From the router operational shell:

```sh
show version
/usr/bin/python --version
/usr/bin/curl --version
command -v sg
getent group vyattacfg
ls -l /opt/vyatta/sbin/vyatta-cfg-cmd-wrapper
ls -l /opt/vyatta/bin/vyatta-op-cmd-wrapper
/opt/vyatta/bin/vyatta-op-cmd-wrapper show configuration commands | grep 'firewall group'
```

Check that the last output contains normal `set firewall group address-group NAME address IP` lines. If the wrapper errors or the command format differs, stop. Inspect the native wrapper (read-only) to confirm its `begin`, `end`, `commit`, and `save` handling:

```sh
cat /opt/vyatta/sbin/vyatta-cfg-cmd-wrapper
```

Do not post full router configurations, credentials, or unrelated output publicly. Python 2.7.13 and curl 7.52.1 were reported by the target ER-4; those versions support the intended language/CLI features, but the exact transaction behavior still needs verification.

## 2. Copy the reviewed scripts

From your workstation in this repository, substitute your router's **LAN** admin host:

```sh
scp betterstack-update.py betterstack-update.sh ubnt@192.168.0.1:/tmp/
```

On the router:

```sh
sudo install -d -m 755 -o root -g root /config/scripts/edgeos-betterstack
sudo install -m 644 -o root -g root /tmp/betterstack-update.py /config/scripts/edgeos-betterstack/
sudo install -m 755 -o root -g root /tmp/betterstack-update.sh /config/scripts/edgeos-betterstack/
rm /tmp/betterstack-update.py /tmp/betterstack-update.sh
ls -ld /config/scripts /config/scripts/edgeos-betterstack
ls -l /config/scripts/edgeos-betterstack
/usr/bin/python -Es /config/scripts/edgeos-betterstack/betterstack-update.py --feed-only
```

Verify the parent directories and installed files cannot be modified by untrusted users. The last command is network-only; it must print a nonempty set of validated US public IPv4 addresses. A TLS, CA, DNS or protocol failure is a stop condition; never use insecure curl flags. The copy under /config/scripts is expected to survive firmware upgrades; recheck after upgrades.

## 3. Trial without changing any WAN rule

Have local console/LAN access, avoid concurrent configuration sessions and ensure no unsaved unrelated configuration exists. Back up the saved router configuration:

```sh
sudo cp -p /config/config.boot /config/config.boot.pre-betterstack
```

Protect that backup; it may contain secrets. Verify the dedicated group name is unused. **Do not reference the new group from any firewall rule yet.** Seed two addresses from the successful feed-only output. The examples were current at the date above; replace them if they no longer appear.

```text
configure
set firewall group address-group Better-Stack-US-IPv4 description 'Better Stack US IPv4 - dedicated automated group'
set firewall group address-group Better-Stack-US-IPv4 address 5.161.118.194
set firewall group address-group Better-Stack-US-IPv4 address 5.161.90.230
commit
save
exit
```

Preview the change (no configuration session is opened by the dry run):

```sh
sudo /usr/bin/sg vyattacfg -c '/usr/bin/python -Es /config/scripts/edgeos-betterstack/betterstack-update.py --dry-run'
```

Expect additions of the remaining current addresses and no unrelated changes. If correct, run the launcher manually:

```sh
sudo /config/scripts/edgeos-betterstack/betterstack-update.sh
show configuration commands | match 'Better-Stack-US-IPv4'
sudo ls -la /config/scripts/edgeos-betterstack
sudo /config/scripts/edgeos-betterstack/betterstack-update.sh
```

Confirm:
- First run commits and saves just the expected group membership, and exits successfully.
- Second run reports no change.
- No `.pending-save` file exists after success.
- Active group agrees exactly with feed-only output, and saved group agrees with active group (inspect relevant lines locally).
- Native firewall group runtime membership agrees with the active configuration after commit.
- Normal manual configure/commit/save still works; permissions were not damaged.

If any test fails, **stop**; do not attach the group or schedule it. The primary group requirement comes from EdgeOS configuration-wrapper guidance. Session ownership, group permissions, command exit status and atomicity are not hardware-verified. Do not change active config directory permissions recursively as a workaround.

## 4. Attach only to the intended ICMP rule

In Better Stack, select the US monitoring region and IPv4, then confirm the monitor is a ping monitor. For the target router's originally supplied `WAN_LOCAL` rule 40 (already accepts ICMP from an old Better Stack group), inspect the rule first and replace only the source group and ICMP type. Keep the previous group for rollback. These are **manual** commands, not executed by the updater:

```text
configure
set firewall name WAN_LOCAL rule 40 source group address-group Better-Stack-US-IPv4
set firewall name WAN_LOCAL rule 40 protocol icmp
set firewall name WAN_LOCAL rule 40 icmp type 8
set firewall name WAN_LOCAL rule 40 description 'Better Stack US IPv4 ping'
set firewall name WAN_LOCAL rule 40 log disable
set firewall name WAN_LOCAL rule 40 limit rate 1/second
set firewall name WAN_LOCAL rule 40 limit burst 10
compare
commit
save
exit
```

If the router refuses to replace the existing source group with a single `set`, stop and investigate before committing. Do **not** commit a rule without a source group. The optional rate limit is aggregate, not per source, and can cause false alerts; Better Stack's exact probe burst is not documented. Monitor results before enabling scheduling. Other rules, default policy, HE.net, IPv6 and remote access are intentionally unchanged.

Check the monitor from its selected locations and verify unrelated external IPv4 addresses receive no echo response (unless already allowed by other rules). Do not indiscriminately block necessary ICMP control traffic.

## 5. Enable the hourly task

Only after the manual trial and monitoring test are successful:

```text
configure
set system task-scheduler task betterstack-update executable path /config/scripts/edgeos-betterstack/betterstack-update.sh
set system task-scheduler task betterstack-update interval 1h
compare
commit
save
exit
```

Verify the scheduler entry and the first scheduled run:

```sh
show configuration commands | match betterstack-update
sudo grep edgeos-betterstack /var/log/messages | tail -20
```

Log location may differ; check the router's syslog configuration. A successful unchanged run logs `No change`. Investigate any `FAILED` log, particularly persistent failures or stale feed. No automatic emails or separate heartbeat are configured. Never assume the scheduler is working just because its config exists.

## Recovery and rollback

Disable the task before investigating, editing the managed group or rolling back:

```text
configure
delete system task-scheduler task betterstack-update
commit
save
exit
```

If a commit, post-commit verification, save or session-end fails, the marker `/config/scripts/edgeos-betterstack/.pending-save` records the old and intended memberships. The updater refuses any further apply while this marker exists. Use local access; inspect the marker, active configuration, running firewall group and saved configuration. Native failures can leave active and saved state different; the script does **not** claim to atomically roll back a failed EdgeOS commit or repair permissions. Decide whether to restore the previous membership or finish the save, using normal CLI commands. Only after verifying correct active and saved state and closing any failed session, remove the marker manually:

```sh
sudo cat /config/scripts/edgeos-betterstack/.pending-save
# After manual reconciliation and verification only:
sudo rm /config/scripts/edgeos-betterstack/.pending-save
```

For full rollback, restore the rule exactly as recorded before installation. For the originally provided rule 40 (no ICMP type/rate limit, old group still present), this example restores its former settings:

```text
configure
set firewall name WAN_LOCAL rule 40 source group address-group Better-Stack-01-2026
set firewall name WAN_LOCAL rule 40 description Better-Stack
delete firewall name WAN_LOCAL rule 40 icmp
delete firewall name WAN_LOCAL rule 40 limit
compare
commit
save
exit
```

Adapt to the actual pre-install configuration; do not remove any controls that existed beforehand. Confirm the rule uses the **old** group before deleting the new group. After checking no rules reference the new group, optionally delete it in configuration mode, commit/save, then remove the installed scripts. Retain the protected backup until recovery is complete. Never delete the updater lock file while a process holds it.

## Development and testing

```sh
python3 -m unittest discover -s tests -v
sh -n betterstack-update.sh
# On a Python 2.7 system:
python2 -m unittest discover -s tests -v
```

GitHub Actions runs the suite on Python 3 and in an isolated legacy Python 2.7 container. Tests mock the native CLI; they do not touch a router. See RESEARCH.md for findings and limitations.

MIT license. Contributions should include offline tests. Never include real router configuration, credentials, serial numbers, or private infrastructure details in issues or pull requests.
