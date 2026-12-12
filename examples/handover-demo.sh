#!/bin/sh
# Reproduce the before/after handover comparison from docs/SPEC.md.
# Requires only the Python 3.11 standard library.
set -eu
cd "$(dirname "$0")/.."
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1

# Part 1: one process runs the documented comparison (correction, keep, refit,
# approved target on another roller, and a pending card across a correction).
python3 -m rollerbench handover

# Part 2: a card prepared in one process and executed twice in another. The two
# invocations share one ledger file; the retry must replay, not move again.
SHARED=$(mktemp -d)/shared.sqlite
python3 -m rollerbench prepare-only --db "$SHARED" |
  python3 -c 'import json,sys; d=json.load(sys.stdin);
print("prepared target", d["target"], "report", d["report"])'
python3 -m rollerbench execute-twice --db "$SHARED" |
  python3 -c 'import json,sys; d=json.load(sys.stdin);
print("replayed_identically", d["replayed_identically"]);
print("readback", d["readback"]);
print("movement", d["first"]["movement"])'
