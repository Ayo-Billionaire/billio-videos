#!/bin/bash
# record.sh <job> <make outcome>: built or failed, committed to the data repo main branch.
set -euo pipefail
[[ "$1" =~ ^[a-z0-9-]+$ ]] || exit 1
# save.sh leaves the folder on an orphan result branch with every file untracked: force back to main.
# 29 Nov: the reset below used to throw away the reviewer fixes this build used (art.json, picks, colours), so every fix
# round started from the original pictures and no video could pass. Keep the files the build used and put them back.
K="$RUNNER_TEMP/keep-$1"; rm -rf "$K"; mkdir -p "$K"; S="$GITHUB_WORKSPACE/data/jobs/$1"
for f in art.json plan.final.json colours.json; do if [ -f "$S/$f" ]; then cp "$S/$f" "$K/$f"; fi; done
if [ -f "$S/picks.chosen.json" ]; then cp "$S/picks.chosen.json" "$K/picks.json"; fi
cd "$GITHUB_WORKSPACE/data"; git fetch -q origin main; git checkout -q -f -B main origin/main; git reset -q --hard origin/main
# 29 Nov: files this runner checked out before someone changed main (a removed review.json) stayed as untracked leftovers
# and commit.sh added them back, which re-dropped 140. Remove every untracked file under jobs, then restore only this build's fixes.
git clean -qfdx jobs/
J="jobs/$1"; if [ -d "$J" ] && ls "$K"/* >/dev/null 2>&1; then cp "$K"/* "$J/"; fi; R=""; [ -f "$RUNNER_TEMP/fail.txt" ] && R=$(cat "$RUNNER_TEMP/fail.txt")
if [ "$2" = "success" ]; then python "$GITHUB_WORKSPACE/cloud/state.py" . "$1" built; else python "$GITHUB_WORKSPACE/cloud/state.py" . "$1" failed "${R:-build failed, see the run}"; fi
cd "$GITHUB_WORKSPACE" && bash cloud/commit.sh "stage $1"
