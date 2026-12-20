#!/usr/bin/env bash
# Runs inside GitHub Actions for ~5h40m: every minute, post whatever is due
# and save the log. GitHub's own cron is often hours late, so this loop keeps
# the posting times precise. At the end it starts the next loop itself.
set -u
END=$(( $(date +%s) + 340*60 ))
git config user.name "autopost"
git config user.email "autopost@users.noreply.github.com"
while [ "$(date +%s)" -lt "$END" ]; do
  python3 post.py due || echo "(kørsel fejlede, prøver igen om lidt)"
  git add state/ 2>/dev/null
  if ! git diff --cached --quiet; then
    git commit -q -m "autopost $(date -u '+%F %H:%M')"
    git pull -q --rebase origin main || true
    git push -q || echo "(push fejlede)"
  fi
  sleep 60
done
