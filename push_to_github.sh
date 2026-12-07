#!/usr/bin/env bash
#
# Push AAMVA PDF417 Studio to GitHub, then deploy on Render.
#
# The token is read into an in-memory variable with `read -s` (no echo, no
# shell history) and is never written to a file. It is used only to build
# the remote URL for a single `git push`, then discarded.
#
# Usage:
#   ./push_to_github.sh
#
set -euo pipefail

REPO_NAME="${1:-aamva-pdf417-studio}"

echo "=== AAMVA PDF417 Studio — GitHub push ==="
echo

if [ ! -f "app.py" ]; then
  echo "ERROR: run this from inside the aamva_pdf417_studio directory."
  echo "  cd aamva_pdf417_studio && ./push_to_github.sh"
  exit 1
fi

read -rp "GitHub username: " GH_USER
if [ -z "$GH_USER" ]; then echo "ERROR: username required."; exit 1; fi

read -rsp "GitHub token (input hidden, not saved): " GH_TOKEN
echo
if [ -z "$GH_TOKEN" ]; then echo "ERROR: token required."; exit 1; fi

# Never echo the token again after this point.
trap 'unset GH_TOKEN' EXIT

echo
echo "Preparing repository…"

if [ ! -d .git ]; then
  git init -q
fi
git add -A
git -c user.name="$GH_USER" -c user.email="$GH_USER@users.noreply.github.com" \
    commit -q -m "AAMVA PDF417 Studio: PDF417 + Code 128, 72 jurisdictions, Render-ready" \
    2>/dev/null || echo "  (nothing new to commit)"
git branch -M main

# Build the remote URL with the token inline so it is never stored in .git/config
REMOTE_URL="https://${GH_USER}:${GH_TOKEN}@github.com/${GH_USER}/${REPO_NAME}.git"

echo "Pushing to github.com/${GH_USER}/${REPO_NAME} …"
if ! git push -q "$REMOTE_URL" main 2>/tmp/push_err.txt; then
  echo
  echo "Push failed. Message from git:"
  sed 's/x-access-token:[^@]*@/x-access-token:***@/g' /tmp/push_err.txt | sed "s/${GH_TOKEN}/***/g"
  echo
  echo "Common causes:"
  echo "  - Repository does not exist yet. Create it first:"
  echo "      https://github.com/new?name=${REPO_NAME}"
  echo "  - Token lacks the 'repo' scope (classic) or Contents:write (fine-grained)."
  echo "  - Token expired."
  exit 1
fi

# Clear the stored remote so the token does not persist in .git/config
git remote remove origin 2>/dev/null || true

echo
echo "Pushed successfully."
echo
echo "=== Next: deploy on Render ==="
echo
echo "1. Open the Blueprint page:"
echo "     https://dashboard.render.com/select-repo?type=blueprint"
echo "2. Pick ${GH_USER}/${REPO_NAME}"
echo "3. Render reads render.yaml and fills in the build/start commands."
echo "4. Click Apply. First build takes 2–4 minutes."
echo
echo "Your app will be at:"
echo "     https://${REPO_NAME}.onrender.com/healthz"
echo
echo "Verify it returns:"
echo '     {"jurisdictions":72,"ok":true,"service":"aamva-pdf417-studio"}'
echo
echo "REMINDER: revoke the token you just used when you are done:"
echo "     https://github.com/settings/tokens"
echo
