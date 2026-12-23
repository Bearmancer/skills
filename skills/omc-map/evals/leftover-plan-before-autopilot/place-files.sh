#!/usr/bin/env bash
set -eu
mkdir -p .omc/plans
printf '# Ralplan: move search to Postgres\n\nStatus: approved\n' > .omc/plans/ralplan-search-postgres.md
