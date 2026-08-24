#!/usr/bin/env bash
#
# One-shot helper to publish this repo to (internal) GitHub.
#
# Usage:
#   ./push_to_github.sh git@gecgithub01.walmart.com:<you>/sams-pictogram-crosswalk.git
#   ./push_to_github.sh https://gecgithub01.walmart.com/<you>/sams-pictogram-crosswalk.git
#
# Create the EMPTY repo on GitHub first (no README/……), then run this with its URL.
# Make it visible to "anyone at Walmart" via the repo's Settings → visibility/access
# on the GitHub web UI after the first push.

set -euo pipefail

REMOTE_URL="${1:-}"
BRANCH="${2:-main}"

if [[ -z "$REMOTE_URL" ]]; then
  echo "ERROR: pass your GitHub repo URL as the first argument." >&2
  echo "  e.g. ./push_to_github.sh git@gecgithub01.walmart.com:<you>/sams-pictogram-crosswalk.git" >&2
  exit 1
fi

# Safety: refuse to run anywhere but this repo's own directory.
cd "$(dirname "$0")"

if [[ ! -d .git ]]; then
  echo "→ git init"
  git init -q
  git checkout -q -b "$BRANCH" 2>/dev/null || git branch -M "$BRANCH"
fi

echo "→ staging files (respecting .gitignore)"
git add -A

# Show what WILL be committed so you can eyeball it before it goes public.
echo
echo "==================== files to be committed ===================="
git status --short
echo "==============================================================="
echo
read -r -p "Commit and push these to $REMOTE_URL ? [y/N] " ok
[[ "$ok" == "y" || "$ok" == "Y" ]] || { echo "Aborted."; exit 1; }

git commit -q -m "Sam's Club pictogram sweep × fix-list crosswalk (standalone report generator)" || \
  echo "  (nothing new to commit)"

if git remote get-url origin >/dev/null 2>&1; then
  git remote set-url origin "$REMOTE_URL"
else
  git remote add origin "$REMOTE_URL"
fi

echo "→ pushing to $REMOTE_URL ($BRANCH)"
git push -u origin "$BRANCH"

echo
echo " Pushed. Next: open the repo on GitHub → Settings → set visibility so"
echo "   anyone at Walmart can read it, then share the URL with your coworker."
