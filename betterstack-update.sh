#!/bin/sh
# Root-owned scheduler entry point. No arguments or environment overrides.
set -eu
[ "$#" -eq 0 ] || { echo 'Use betterstack-update.py --dry-run for preview' >&2; exit 2; }
[ "$(id -u)" -eq 0 ] || { echo 'Run as root' >&2; exit 1; }
exec /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin:/opt/vyatta/bin:/opt/vyatta/sbin LC_ALL=C HOME=/root \
    /usr/bin/sg vyattacfg -c 'exec /usr/bin/python -Es /config/scripts/edgeos-betterstack/betterstack-update.py --apply'
