#!/usr/bin/env bash
# Adapted from obra/superpowers skills/systematic-debugging/find-polluter.sh (MIT; see ../LICENSES.md).
set -uo pipefail

if [ $# -lt 4 ]; then
  echo "usage: find-polluter.sh <path-that-appears> <search-dir> <file-glob> <test-command...>" >&2
  echo "example: find-polluter.sh .git src '*.test.ts' npm test --" >&2
  exit 2
fi

pollution="$1"
search_dir="$2"
file_glob="$3"
shift 3

if ! command -v fd >/dev/null 2>&1; then
  echo "fd is not installed" >&2
  exit 2
fi

mapfile -t files < <(fd --type f --glob "$file_glob" "$search_dir" | sort)
total=${#files[@]}
echo "searching for the test that creates: $pollution"
echo "found $total test files matching '$file_glob' under $search_dir"
if [ "$total" -eq 0 ]; then
  echo "0 files to run"
  exit 0
fi

count=0
for file in "${files[@]}"; do
  count=$((count + 1))
  if [ -e "$pollution" ]; then
    echo "$pollution already exists before test $count/$total ($file): an earlier test created it; remove it and rerun" >&2
    exit 2
  fi
  echo "[$count/$total] $file"
  "$@" "$file" >/dev/null 2>&1
  status=$?
  if [ -e "$pollution" ]; then
    echo "FOUND POLLUTER: $file (test exit $status) created $pollution"
    ls -la "$pollution"
    exit 1
  fi
done

echo "no polluter found: $total files ran clean"
exit 0
