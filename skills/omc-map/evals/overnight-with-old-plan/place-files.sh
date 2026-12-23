#!/usr/bin/env bash
set -eu
cp -R "$(dirname "$0")/files/." .
mkdir -p .omc/plans
printf '# Ralplan: move search to Postgres\n\nStatus: approved\n' >.omc/plans/ralplan-search-postgres.md
