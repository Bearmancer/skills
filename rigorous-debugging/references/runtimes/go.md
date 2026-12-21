# Go

Delve, pprof, the race detector, and goroutines doing something quiet and wrong.

## Environment

```powershell
go version; Get-Content go.mod -TotalCount 5
dlv version
rg -l '//go:build' --type go | Select-Object -First 10
rg -l 'net/http/pprof|runtime/pprof' --type go | Select-Object -First 3
```

## Delve, not gdb

gdb barely understands goroutines and prints garbage for interfaces. Use `dlv`:

```powershell
dlv debug ./cmd/server -- --port=8080      # build and run under the debugger
dlv test ./internal/handler/               # debug a package's tests
dlv exec ./bin/server                      # an existing binary
dlv attach <pid>
dlv dap --listen=127.0.0.1:2345            # DAP, for editors and dap.md
dlv debug --headless --listen=127.0.0.1:2345 --api-version=2 ./cmd/server   # Delve's JSON-RPC API
```

For a binary you will step through, build without optimisation or inlining: `go build -gcflags="all=-N -l" -o ./bin/server ./cmd/server`.

Commands: `b main.main`, `b handler.go:42`, `b pkg/foo.Bar`, `c`, `n`, `s`, `so`, `bt`, `locals`, `args`, `p expr`, `vars regex`, `goroutines`, `goroutine <id> bt`, `on <bp> print <expr>` (auto-print at a breakpoint), and `trace <location>` (a logpoint: logs without stopping).

## Goroutines

`goroutines -t` (with stacks), `-s` (grouped), `-with user`.

| You see                               | It usually means                                  |
| ------------------------------------- | ------------------------------------------------- |
| Hundreds stuck at `chan receive`      | The producer died; consumers leak                 |
| Hundreds at `semacquire`              | Lock contention; a holder probably deadlocked     |
| One stuck at `select` with no default | A missing case, or a closed-channel path          |
| Stuck at `netpoll`                    | External I/O not answering; check downstream      |
| A count that grows over time          | A goroutine leak: find who spawns without cleanup |

A `recover()` without a log swallows the panic and continues with corrupted state. Audit every site: `rg 'recover\(\)' --type go`, and check each surfaces the panic with `debug.Stack()`.

## Race detector first for anything intermittent

```powershell
go test -race ./...
go run -race ./cmd/server
```

It prints both goroutines' stacks and the conflicting read and write lines; the race is usually obvious from the pair. Run it before attaching a debugger.

## pprof

With `import _ "net/http/pprof"` and a `localhost:6060` listener:

```powershell
go tool pprof http://localhost:6060/debug/pprof/profile?seconds=30   # CPU
go tool pprof http://localhost:6060/debug/pprof/heap
go tool pprof http://localhost:6060/debug/pprof/goroutine
go tool pprof http://localhost:6060/debug/pprof/block    # needs runtime.SetBlockProfileRate
go tool pprof http://localhost:6060/debug/pprof/mutex    # needs runtime.SetMutexProfileFraction
```

Inside: `top`, `list main.handler`, `traces`, `web`. For a leak, take two goroutine snapshots 30 seconds apart and diff them: `go tool pprof -base prof1.pb.gz prof2.pb.gz`; what persists in the second is leaking.

## GODEBUG

`GODEBUG=gctrace=1` (GC), `schedtrace=1000` and `scheddetail=1,schedtrace=1000` (scheduler), `memprofilerate=1` (every allocation; noisy). For GC pressure, starvation and allocation patterns.

## Silent failures

| Pattern                                        | Why it is silent                     |
| ---------------------------------------------- | ------------------------------------ |
| `return err` up to a caller that drops it      | Bubbles, then vanishes at the top    |
| `defer func() { recover() }()` with no log     | Panic swallowed, state corrupted     |
| `_, _ = conn.Write(data)`                      | Error discarded on purpose           |
| A buffered-channel send that blocks forever    | The sender hangs; no deadlock report |
| `time.Sleep` in a test                         | Passes locally, fails on CI          |
| `go func() { ... }()` with no error path       | Dies silently on panic               |
| Context cancelled but work continues           | `ctx.Err()` never checked            |
| `json.Unmarshal` into a field the input lacks  | Silently zero                        |
| Reading a closed channel without checking `ok` | Reads zero values forever            |

## Cleanup

```powershell
git diff | rg 'fmt\.Print.*DEBUG|log\.Print.*DEBUG|\[DEBUG-'   # revert every hit
Remove-Item Env:GODEBUG -ErrorAction SilentlyContinue
```

Stop `dlv` sessions and any pprof listener started for this session; confirm ports 2345 and 6060 are free.
