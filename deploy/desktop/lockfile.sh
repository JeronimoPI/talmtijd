#!/usr/bin/env bash
# Ensures frontend/yarn.lock exists and matches the committed copy deploy/locks/frontend-yarn-lock.txt
# (the copy is what reaches GitHub). Fails instead of letting yarn resolve new versions.
set -euo pipefail
LOCK=frontend/yarn.lock
COPY=deploy/locks/frontend-yarn-lock.txt
if [[ ! -f "$LOCK" && -f "$COPY" ]]; then cp "$COPY" "$LOCK"; echo "lockfile:          restored $LOCK from $COPY"; fi
[[ -f "$LOCK" ]] || { echo "ERROR: no frontend/yarn.lock and no $COPY - refusing an unpinned build" >&2; exit 1; }
if [[ -f "$COPY" ]] && ! cmp -s "$LOCK" "$COPY"; then
  echo "ERROR: $LOCK differs from $COPY. After changing dependencies run: cp $LOCK $COPY" >&2; exit 1
fi
echo "lockfile:          $LOCK ok (sha256 $(shasum -a 256 "$LOCK" 2>/dev/null | cut -c1-16 || sha256sum "$LOCK" | cut -c1-16))"
