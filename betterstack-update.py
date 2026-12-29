#!/usr/bin/python
"""Synchronize one dedicated EdgeOS address group from Better Stack's IPv4 feed."""
from __future__ import print_function
import argparse
import errno
import fcntl
import grp
import json
import os
import re
import shlex
import socket
import stat
import struct
import subprocess
import sys
import syslog

URL = 'https://incidents.betterstack.com/ips-by-cluster.json'
GROUP = 'Better-Stack-IPv4'
CLUSTERS = ('as', 'au', 'eu', 'us')
PREFIX = ['firewall', 'group', 'address-group', GROUP, 'address']
CFG = '/opt/vyatta/sbin/vyatta-cfg-cmd-wrapper'
OP = '/opt/vyatta/bin/vyatta-op-cmd-wrapper'
CURL = '/usr/bin/curl'
LOCK = '/var/run/edgeos-betterstack.lock'
PENDING = '/config/scripts/edgeos-betterstack/.pending-save'
MAX_BYTES = 65536
MIN_IPS = 2
MAX_IPS = 64
try:
    STRING_TYPES = (basestring,)
except NameError:
    STRING_TYPES = (str,)

# Conservative special-use exclusions, independent of Python's ipaddress version.
# Blocks entire special-purpose ranges even where IANA lists individual exceptions.
BLOCKED = (
    ('0.0.0.0', 8), ('10.0.0.0', 8), ('100.64.0.0', 10),
    ('127.0.0.0', 8), ('169.254.0.0', 16), ('172.16.0.0', 12),
    ('192.0.0.0', 24), ('192.0.2.0', 24), ('192.88.99.0', 24),
    ('192.168.0.0', 16), ('198.18.0.0', 15), ('198.51.100.0', 24),
    ('203.0.113.0', 24), ('224.0.0.0', 4), ('240.0.0.0', 4),
)


class UpdateError(Exception):
    pass


def public_ipv4(value):
    if not isinstance(value, STRING_TYPES) or not re.match(
            r'\A(?:0|[1-9][0-9]{0,2})(?:\.(?:0|[1-9][0-9]{0,2})){3}\Z', value):
        raise UpdateError('Invalid IPv4 literal (no networks, ranges or hostnames allowed)')
    try:
        packed = socket.inet_pton(socket.AF_INET, str(value))
    except (socket.error, ValueError, UnicodeError):
        raise UpdateError('Invalid IPv4 octet')
    num = struct.unpack('!I', packed)[0]
    for base, bits in BLOCKED:
        start = struct.unpack('!I', socket.inet_aton(base))[0]
        if num >> (32 - bits) == start >> (32 - bits):
            raise UpdateError('Non-public or special-purpose IPv4 rejected')
    return str(value)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise UpdateError('Duplicate JSON key')
        result[key] = value
    return result


def parse_feed(raw):
    if not raw or len(raw) > MAX_BYTES:
        raise UpdateError('Empty or oversized feed')
    try:
        payload = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object)
    except (ValueError, UnicodeError, RuntimeError):
        raise UpdateError('Invalid JSON feed')
    if (not isinstance(payload, dict) or
            set(payload.keys()) != set(CLUSTERS) or
            any(not isinstance(payload.get(cluster), list) for cluster in CLUSTERS)):
        raise UpdateError('Expected the as, au, eu and us cluster arrays')
    entries = sum(len(payload[cluster]) for cluster in CLUSTERS)
    if entries > MAX_IPS * 2:
        raise UpdateError('Unexpectedly large regional feed')
    result = set()
    for cluster in CLUSTERS:
        for value in payload[cluster]:
            if not isinstance(value, STRING_TYPES):
                raise UpdateError('%s cluster contains a non-string entry' % cluster)
            if ':' in value:
                # Zone identifiers are interface-local socket notation, not feed IP literals.
                if '%' in value:
                    raise UpdateError('Scoped IPv6 entry is not a feed IP literal')
                try:
                    socket.inet_pton(socket.AF_INET6, str(value))
                except (socket.error, ValueError, UnicodeError):
                    raise UpdateError('Malformed IPv6 entry')
                continue
            result.add(public_ipv4(value))
    if not MIN_IPS <= len(result) <= MAX_IPS:
        raise UpdateError('All-region IPv4 count outside safety bounds (%d-%d)' % (MIN_IPS, MAX_IPS))
    return result


def download():
    # -q must be first: ignore curlrc. No redirect following, no proxy or
    # inherited CA override. Use system trust store and enforce TLS >= 1.2.
    args = [CURL, '-q', '--ipv4', '--fail', '--silent', '--show-error',
            '--proto', '=https', '--tlsv1.2', '--connect-timeout', '10',
            '--max-time', '30', '--max-filesize', str(MAX_BYTES),
            '--write-out', '\n%{http_code}', URL]
    proc = subprocess.Popen(args, stdout=subprocess.PIPE,
                            env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'})
    try:
        raw = proc.stdout.read(MAX_BYTES + 5)
        if len(raw) > MAX_BYTES + 4:
            proc.kill()
            raise UpdateError('Feed exceeds size limit')
        if proc.wait() != 0:
            raise UpdateError('HTTPS fetch failed')
        if not raw.endswith(b'\n200'):
            raise UpdateError('Expected HTTP 200; redirects are not followed')
        return raw[:-4]
    finally:
        proc.stdout.close()
        if proc.poll() is None:
            proc.kill()
        proc.wait()


def parse_current(raw):
    # Parse only exact group address commands from active configuration.
    # Do not eval or pass shell text from the configuration to the wrapper.
    found = set()
    expected = ['set'] + PREFIX
    for line in raw.splitlines():
        head = 'set firewall group address-group '
        if not line.startswith(head):
            continue
        remainder = line[len(head):]
        if not any(remainder.startswith(name + ' ') for name in
                   (GROUP, "'" + GROUP + "'", '"' + GROUP + '"')):
            continue
        try:
            parts = shlex.split(line.encode('utf-8') if sys.version_info[0] == 2 else line)
        except ValueError:
            raise UpdateError('Unable to parse existing address-group command')
        if parts[:len(expected)] != expected:
            continue
        if len(parts) != len(expected) + 1:
            raise UpdateError('Unexpected existing address command')
        found.add(public_ipv4(parts[-1]))
    if not found or len(found) > MAX_IPS:
        raise UpdateError('Dedicated group missing, empty or oversized; seed it manually')
    return found


class EdgeOS(object):
    def current(self):
        raw = subprocess.check_output([OP, 'show', 'configuration', 'commands'])
        return parse_current(raw.decode('utf-8'))

    def run(self, *args):
        subprocess.check_call([CFG] + list(args))


def report(message, error=False):
    print(message, file=sys.stderr if error else sys.stdout)
    syslog.syslog(syslog.LOG_ERR if error else syslog.LOG_INFO, message)


def secure_lock(path):
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or
                info.st_nlink != 1 or info.st_mode & 0o077):
            raise UpdateError('Unsafe lock file')
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except IOError as exc:
            if exc.errno in (errno.EACCES, errno.EAGAIN):
                raise UpdateError('Another updater holds the lock')
            raise
        # Ensure the lock is never inherited by native CLI subprocesses.
        fcntl.fcntl(fd, fcntl.F_SETFD, fcntl.FD_CLOEXEC)
        return fd
    except BaseException:
        os.close(fd)
        raise


def create_pending(path, old, new):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'w') as marker:
        json.dump({'previous': sorted(old), 'desired': sorted(new)}, marker)
        marker.write('\n')
        marker.flush()
        os.fsync(marker.fileno())


def sync(edge, desired, pending, dry_run=False):
    if os.path.lexists(pending):
        raise UpdateError('Unresolved previous commit/save; inspect pending marker and router')
    old = edge.current()
    # Validate even when the backend is substituted in tests.
    desired = set(public_ipv4(ip) for ip in desired)
    if not MIN_IPS <= len(desired) <= MAX_IPS:
        raise UpdateError('Unsafe desired address count')
    add = sorted(desired - old)
    remove = sorted(old - desired)
    if not add and not remove:
        report('No change: %d Better Stack regional IPv4 addresses' % len(old))
        return
    report('%sadd [%s]; remove [%s]' %
           ('Dry run: ' if dry_run else '', ', '.join(add), ', '.join(remove)))
    if dry_run:
        return
    edge.run('begin')
    try:
        # Add first, remove individually; never delete the group or its address node.
        for address in add:
            edge.run('set', *(PREFIX + [address]))
        for address in remove:
            edge.run('delete', *(PREFIX + [address]))
        if edge.current() != old:
            raise UpdateError('Active group changed during staging; aborting before commit')
        # A persistent marker blocks unattended retries after any ambiguous commit/save.
        create_pending(pending, old, desired)
        edge.run('commit')
        if edge.current() != desired:
            raise UpdateError('Post-commit verification failed; not saving')
        edge.run('save')
    finally:
        # If staging failed, end should discard the uncommitted session.
        # If commit/save failed, marker is retained for operator review.
        edge.run('end')
    os.unlink(pending)
    report('Updated and saved %d Better Stack regional IPv4 addresses' % len(desired))


def main():
    syslog.openlog('edgeos-betterstack', syslog.LOG_PID, syslog.LOG_DAEMON)
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--feed-only', action='store_true', help='Fetch and print addresses; no router access')
    modes.add_argument('--dry-run', action='store_true', help='Read active group and show changes only')
    modes.add_argument('--apply', action='store_true', help='Update and save the dedicated group')
    args = parser.parse_args()
    fd = None
    try:
        if args.apply:
            if os.geteuid() != 0 or os.getegid() != grp.getgrnam('vyattacfg').gr_gid:
                raise UpdateError('Apply requires root with primary group vyattacfg; use launcher')
            fd = secure_lock(LOCK)
            if os.path.lexists(PENDING):
                raise UpdateError('Unresolved previous commit/save; inspect pending marker and router')
        desired = parse_feed(download())
        if args.feed_only:
            for address in sorted(desired):
                print(address)
        else:
            sync(EdgeOS(), desired, PENDING, dry_run=args.dry_run)
        return 0
    except (UpdateError, OSError, IOError, KeyError, subprocess.CalledProcessError) as exc:
        report('FAILED: %s' % exc, error=True)
        return 1
    finally:
        if fd is not None:
            os.close(fd)


if __name__ == '__main__':
    sys.exit(main())
