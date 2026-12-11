#!/usr/bin/env bash
set -eu
root="${1:-.}"
mkdir -p "$root" && cd "$root"
root="$(pwd)"
mkdir -p origin Dev Desktop omc/state/sessions/s-old
g() { git -c user.name=fixture -c user.email=fixture@example.invalid -c commit.gpgsign=false -c core.hooksPath=/dev/null "$@"; }

git init -q --bare -b master origin/alpha.git
g clone -q origin/alpha.git Dev/alpha 2>/dev/null
cd Dev/alpha
cat > CLAUDE.md <<'MD'
# alpha

- As of 2026-03-04, run tests with `uv run pytest`.
- Deprecated: run tests with `python -m unittest` (old way, kept for reference).
- fetch.py is the HTTP client.
MD
mkdir -p docs/adr
cat > docs/adr/0001-http-client.md <<'MD'
# 0001 HTTP client

Date: 2026-01-02

Use httpx for fetch.py. Superseded note: requests was used before 2026-01-02.
MD
printf 'import httpx\n\ndef fetch(url):\n    return httpx.get(url, timeout=10)\n' > fetch.py
g add -A && g commit -qm "feat: http client" && g push -q origin master
printf 'import httpx\n\ndef fetch(url, tries=3):\n    for _ in range(tries):\n        try:\n            return httpx.get(url, timeout=10)\n        except httpx.HTTPError:\n            pass\n' > fetch.py
g commit -qam "feat: add retry to fetch.py" && g push -q origin master
g switch -qc feat/done && printf 'def parse(s):\n    return s.split(",")\n' > parse.py && g add parse.py && g commit -qm "feat: csv parse" && g push -q origin feat/done
g switch -q master && g merge -q --no-edit feat/done && g push -q origin master
g switch -qc feat/wip && printf 'def parse_json(s):\n    raise NotImplementedError\n' > parse_json.py && g add parse_json.py && g commit -qm "wip: json parser"
g switch -q master
g worktree add -q ../alpha-spike -b spike/cache 2>/dev/null
cd "$root"

git init -q --bare -b master origin/beta.git
g clone -q origin/beta.git Dev/beta 2>/dev/null
cd Dev/beta
printf '# beta\n\n- Run `uv run beta` to start.\n' > CLAUDE.md
printf -- '---\ndocumentLanguage: en\n---\n\n# Glossary\n' > GLOSSARY.md
printf 'print("beta")\n' > beta.py
g add -A && g commit -qm "feat: beta" && g push -q origin master
cd "$root"

cat > Desktop/alpha-handoff-2026-12-01.md <<'MD'
# alpha handoff

Pending:
1. Add retry to fetch.py.
2. Finish the JSON parser on branch feat/wip.
MD
cat > Desktop/handoff-alpha-wip-2026-12-09.md <<'MD'
# alpha wip handoff

- fetch.py has no timeout yet; add one.
- feat/wip: parse_json raises NotImplementedError; implement it and merge.
- spike/cache worktree is an abandoned experiment.
MD
{
  printf '# beta handoff\n\nPending: write README.md with install steps.\n\nNotes:\n'
  for i in $(seq 1 400); do printf -- '- note %d: glossary wording reviewed, no change needed.\n' "$i"; done
  printf 'Pending: add a LICENSE file to beta.\n'
} > Desktop/beta-handoff-2026-12-05.md
cat > omc/state/sessions/s-old/autopilot-state.json <<'MD'
{"active": true, "session_id": "s-old", "awaiting_confirmation": true, "original_prompt": "/autopilot finish alpha json parser", "project_path": "Dev/alpha"}
MD
touch -d '3 days ago' omc/state/sessions/s-old/autopilot-state.json
echo "fixture=$root"
