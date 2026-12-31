#!/usr/bin/env bash
# Runs archive_sources.py until every source has been tried, or 5 batches (up to 60 minutes each) are done.
# The list is committed and the site rebuilt after each batch, so a run that is cut short loses at most one batch.
set -uo pipefail
git config user.name "Source archiver"
git config user.email "348624350+good-luck-with-that-ops@users.noreply.github.com"
OWN=""; if [ "${1:-}" != "push" ] && [ "$(date +%u)" = "1" ]; then OWN="--own"; fi
for i in 1 2 3 4 5; do
  echo "== batch $i"
  python3 -u .github/scripts/archive_sources.py --max 60 $OWN 2>&1 | tee /tmp/batch.log; CODE=${PIPESTATUS[0]}
  OWN=""
  git add assets/data/archive.json || true
  if ! git diff --cached --quiet; then
    git commit -qm "Archived copies: $(date +%F)"
    git pull -q --rebase --autostash && git push -q && { [ -n "${NO_REBUILD:-}" ] || gh workflow run pages.yml --ref main || true; }
  fi
  [ "$CODE" = 0 ] || exit "$CODE"
  grep -q "sending 0$" /tmp/batch.log && { echo "Nothing left to send."; break; }
  grep -q "^done: 0 saved" /tmp/batch.log && { echo "Nothing saved in this batch; stopping."; break; }
  grep -q "refused the keys\|slow down\|nothing sent" /tmp/batch.log && break
  [ "$i" = 5 ] || sleep "${REST:-120}"
done
