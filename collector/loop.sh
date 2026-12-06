#!/usr/bin/env bash
# One "shift": check Craigslist alert emails every 10 minutes for about 5.5 hours.
# The workflow starts the next shift itself, so this does not depend on GitHub's
# unreliable timer. A failed check sends one Telegram error per shift, then keeps going.
set -u
ROUNDS=${ROUNDS:-33}
WAIT=${WAIT:-600}
warned=0
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
for i in $(seq 1 "$ROUNDS"); do
  echo "=== Check $i of $ROUNDS at $(date -u +%H:%MZ) ==="
  ok=1
  python collector/craigslist_email.py || ok=0
  python collector/telegram_notify.py || ok=0
  git add deals.json telegram_state.json collector_status.json
  if ! git diff --cached --quiet; then
    git commit -q -m "Update Craigslist candidate feed"
    for try in 1 2 3; do
      git pull -q --rebase -X theirs origin main && git push -q && break
      sleep 5
    done || ok=0
  fi
  if [ "$ok" = 0 ] && [ "$warned" = 0 ]; then
    python collector/health_alert.py || true
    warned=1
  fi
  [ "$i" -lt "$ROUNDS" ] && sleep "$WAIT"
done
exit 0
