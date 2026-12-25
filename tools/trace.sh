#!/bin/sh
# Development only. Run in a Linux fixture with strace installed and --network none.
set -eu
tmp=$(mktemp -d)
strace -qq -f -o "$tmp/install" -e trace=network python -I -m pip -q --isolated install \
    --no-index --find-links ./wheelhouse --require-hashes -r ./release/requirements.lock
strace -qq -f -o "$tmp/read" -e trace=network python -B -m unittest \
    tests.test_verify tests.test_store tests.test_boundaries
# Some pip versions probe IPv6 support by binding ::1. Check outgoing attempts separately.
for log in "$tmp/install" "$tmp/read"; do
    if grep -E 'connect\(|sendto\(|sendmsg\(|sendmmsg\(' "$log"; then
        exit 1
    fi
    grep -E 'AF_INET' "$log" || true
done
echo "No outgoing network calls observed"
