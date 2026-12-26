#!/bin/bash
# Update the website from the deal scanner. Run after each scan:
#
#     bash tools/publish.sh SCANNER_FOLDER
#
# New deals are added, the prices of items on the site are updated, and items whose offer ended a
# week ago are removed. This is saved on main, which publishes it. To keep a product off the site
# for good, add its Amazon product number to tools/skip.txt.
set -euo pipefail
[ $# -eq 1 ] || { echo "Usage: bash tools/publish.sh SCANNER_FOLDER" >&2; exit 1; }
scanner=$(cd "$1" && pwd)
cd "$(dirname "$0")/.."
if [ -n "$(git status --porcelain)" ]; then echo "STOPPED: this copy of the website has unsaved changes" >&2; exit 1; fi

git fetch -q --prune origin '+refs/heads/*:refs/remotes/origin/*'
git checkout -q -B main origin/main
python3 tools/update_from_scanner.py "$scanner"
python3 tools/build_finds.py
if [ -z "$(git status --porcelain)" ]; then echo "No changes"; exit 0; fi
git add finds.json ./*.html de/*.html
git -c user.name=Falcodeal -c user.email=contact@falcodeal.com commit -qm "Update deals and prices"
git push -q origin main
echo "PUBLISHED"
