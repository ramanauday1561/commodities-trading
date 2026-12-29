#!/usr/bin/env bash
# Persist a directory to a branch of this repository (used for the site's latest data and the scoreboard).
# Usage: store.sh pull <branch> <dir>        copy the branch's files into <dir> (empty dir if the branch is missing)
#        store.sh push <branch> <dir> [--squash]   commit <dir> to the branch; --squash replaces its history (single commit)
# A push never replaces good data with a cut-off file (29 Dec 2026: half of today-nifty.json was published): a .json in
# <dir> that cannot be read is put back from the branch, or left out when the branch has no good copy.
set -euo pipefail
cmd=$1; branch=$2; dir=$3; flag=${4:-}
remote="${STORE_REMOTE:-https://x-access-token:${GH_TOKEN:-}@github.com/${GITHUB_REPOSITORY:-}.git}"
mkdir -p "$dir"
broken() {           # the .json files under $1 that cannot be read, one path a line
  python3 - "$1" <<'PY'
import json, pathlib, sys
root = pathlib.Path(sys.argv[1])
for p in sorted(root.rglob("*.json")):
    if ".git" in p.parts:
        continue
    try:
        json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        print(p.relative_to(root))
PY
}
mend() {
  local bad old f; bad=$(broken "$dir")
  [ -n "$bad" ] || return 0
  old=$(mktemp -d)
  if git ls-remote --exit-code --heads "$remote" "$branch" >/dev/null 2>&1; then
    git clone --quiet --depth 1 --branch "$branch" "$remote" "$old"
  fi
  while IFS= read -r f; do
    if [ -f "$old/$f" ] && python3 -m json.tool "$old/$f" >/dev/null 2>&1; then
      cp "$old/$f" "$dir/$f"; echo "::warning::$branch: $f was cut off; the last good copy is kept" >&2
    else
      rm -f "$dir/$f"; echo "::warning::$branch: $f was cut off; left out" >&2
    fi
  done <<< "$bad"
  rm -rf "$old"
}
case "$cmd" in
  pull)
    tmp=$(mktemp -d)
    if git ls-remote --exit-code --heads "$remote" "$branch" >/dev/null 2>&1; then
      git clone --quiet --depth 1 --branch "$branch" "$remote" "$tmp"
      rm -rf "$tmp/.git"; cp -a "$tmp"/. "$dir"/
      echo "pulled $branch: $(ls "$dir" | wc -l) files"
    else
      echo "branch $branch does not exist yet"
    fi ;;
  push)
    mend
    tmp=$(mktemp -d)
    git config --global user.name "github-actions[bot]"
    git config --global user.email "41898282+github-actions[bot]@users.noreply.github.com"
    if [ "$flag" = "--squash" ] || ! git ls-remote --exit-code --heads "$remote" "$branch" >/dev/null 2>&1; then
      git init --quiet "$tmp"; git -C "$tmp" checkout --quiet -b "$branch"; git -C "$tmp" remote add origin "$remote"
      cp -a "$dir"/. "$tmp"/
      git -C "$tmp" add -A; git -C "$tmp" commit --quiet -m "update $branch $(date -u +%FT%TZ)"
      git -C "$tmp" push --quiet --force origin "$branch"
    else
      for attempt in 1 2 3; do
        rm -rf "$tmp"; tmp=$(mktemp -d)
        git clone --quiet --depth 1 --branch "$branch" "$remote" "$tmp"
        find "$tmp" -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
        cp -a "$dir"/. "$tmp"/
        git -C "$tmp" add -A
        if git -C "$tmp" diff --cached --quiet; then echo "no changes"; exit 0; fi
        git -C "$tmp" commit --quiet -m "update $branch $(date -u +%FT%TZ)"
        git -C "$tmp" push --quiet origin "$branch" && break || sleep 3
      done
    fi
    echo "pushed $branch" ;;
esac
