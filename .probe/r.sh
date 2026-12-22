cd "$RUNNER_TEMP/r7"; for s in 'a&b' 'a&b c' '/x' '"a&b"'; do echo "<$s>"; ./argv.cmd "$s"; uv run argv.py "$s"; done
echo '--- tr'; x=$(printf '{"a":["x","y"]}' | jq -r '.a[]' | tr -d '\r'); printf '%s' "$x" | od -An -c
echo '--- timeout'; timeout 1 python -c 'import time;time.sleep(20)'; echo "rc $?"
echo '--- stdin'; python -c 'import sys;print(repr(sys.stdin.read()))' < /dev/null
echo '--- bash $_'; type -P timeout; cmd /c < /dev/null | head -2
