#!/bin/bash
# Update the website from the deal scanner. Run after each scan:
#
#     bash tools/publish.sh SCANNER_FOLDER
#
# 1. Prices of items already on the site are updated on main, which publishes them.
# 2. Once a day, new finds go to the branch new-finds with a pull request. The owner merges it.
set -euo pipefail
[ $# -eq 1 ] || { echo "Usage: bash tools/publish.sh SCANNER_FOLDER" >&2; exit 1; }
scanner=$(cd "$1" && pwd)
cd "$(dirname "$0")/.."
if [ -n "$(git status --porcelain)" ]; then echo "STOPPED: this copy of the website has unsaved changes" >&2; exit 1; fi
repo=dalaverAI/price-compare-info
save() { git add finds.json ./*.html de/*.html; git -c user.name=Falcodeal -c user.email=contact@falcodeal.com commit -qm "$1"; }

git fetch -q --prune origin '+refs/heads/*:refs/remotes/origin/*'
git checkout -q -B main origin/main
python3 tools/update_from_scanner.py "$scanner"
python3 tools/build_finds.py
if [ -n "$(git status --porcelain)" ]; then
  save "Update prices"
  git push -q origin main
  echo "PUBLISHED: prices updated"
else
  echo "No price changes"
fi

if [ "$(git log -1 --format=%cs origin/new-finds 2>/dev/null || true)" = "$(date +%F)" ]; then echo "New finds: already sent today"; exit 0; fi
waiting=$(mktemp)
trap 'rm -f "$waiting"; git checkout -q main' EXIT
git show origin/new-finds:finds.json > "$waiting" 2>/dev/null || echo '[]' > "$waiting"
git checkout -q -B new-finds main
WAITING_FINDS="$waiting" python3 tools/update_from_scanner.py "$scanner" --new
python3 tools/build_finds.py
if [ -z "$(git status --porcelain)" ]; then echo "New finds: none today"; exit 0; fi
save "Add new finds"
git push -q --force origin new-finds
if [ "$(gh api "repos/$repo/pulls?state=open&head=dalaverAI:new-finds" --jq length)" = 0 ]; then
  gh api "repos/$repo/pulls" -f title="Add new finds" -f head=new-finds -f base=main \
    -f body="New finds from the scanner: sold by Amazon, on offer, and close to their lowest price in a year. Merging publishes them. To leave one out for good, add its Amazon product number to tools/skip.txt." --jq '"NEW FINDS WAITING: " + .html_url'
else
  echo "NEW FINDS WAITING: the open pull request was updated"
fi
