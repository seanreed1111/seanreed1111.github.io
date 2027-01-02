#!/usr/bin/env bash
# Clones the 17 repositories of the post into repos/, each at the commit it was scanned at.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p repos
while read -r name commit; do
  [ -d "repos/$name" ] || git clone --quiet "https://github.com/seanreed1111/$name" "repos/$name"
  git -C "repos/$name" checkout --quiet "$commit"
done < the-repos.txt
echo "$(wc -l < the-repos.txt) repositories in repos/"
