# Rust

cargo, tokio and panics. Most Rust sessions need no live debugger: the type system, `dbg!` and logs settle them faster.

## Environment

```powershell
cargo --version; rustc --version
Get-Content rust-toolchain.toml, rust-toolchain -ErrorAction SilentlyContinue
rg -n '^(tokio|async-std|smol)\s*=' Cargo.toml
rg -n '^\[profile' Cargo.toml
```

`cargo run` builds the `dev` profile, with debug symbols; `--release` drops them. Stay in dev unless the bug appears only under optimisation.

## Use the lightest tool that answers the hypothesis

1. **`dbg!(expr)`**: prints file, line and value to stderr and returns the value, so it fits inside expressions: `items.iter().map(|i| dbg!(i.cost)).sum::<u64>()`, `dbg!(&user, &request)`. Tag the surrounding context and record each one.
2. **`RUST_LOG`** with `tracing` or `env_logger`: `RUST_LOG=debug`, `RUST_LOG=my_crate=trace,hyper=info`, `RUST_LOG=debug,tokio=off`. `#[tracing::instrument]` on a function logs entry, exit, arguments and timing.
3. **`RUST_BACKTRACE=1`** (or `full`): for panics; the message gives file:line and the backtrace gives the path.
4. **`rust-gdb` / `rust-lldb`**: pause and inspect memory, for unsafe code and FFI.
5. **`tokio-console`**: stuck tasks, async deadlocks, hot loops.
6. **`cargo expand`**: when a macro (`#[derive]`, `#[tokio::main]`, `#[async_trait]`) may generate something unexpected.

## rust-gdb / rust-lldb

Linux and macOS (the scripts are not shipped for the Windows MSVC toolchain; there, use `lldb-dap` or `codelldb` through [dap.md](../tools/dap.md)):

```bash
cargo build
rust-gdb --args ./target/debug/my_binary arg1      # or rust-lldb; both add Rust pretty-printers
rust-gdb -p <pid>
```

Symbols are mangled: break with `b my_crate::module::function`, `b src/handler.rs:42`, or find names with `info functions my_function`. Inspect with `p x`, `p *ptr`, `info locals`, `info args`, `bt 10`, `frame N`, `watch var`, `rbreak regex`. pwndbg works on top of rust-gdb ([pwndbg.md](../tools/pwndbg.md)). For machine-driven sessions, `lldb-dap` or `codelldb` through [dap.md](../tools/dap.md).

## Sanitizers (nightly)

```powershell
cargo +nightly run  -Z sanitizer=address   # out-of-bounds, use-after-free
cargo +nightly test -Z sanitizer=thread    # data races
cargo +nightly run  -Z sanitizer=leak      # leaks at exit
```

On Windows MSVC only the address sanitizer is available.

They report at the invalid operation itself, which beats reasoning backward from a timing-dependent crash.

## rr: record once, replay backwards

On supported Linux x86-64: `rr record ./target/debug/my_binary`, then `rr replay` and `reverse-continue` / `reverse-step` from the failure. Not available on macOS arm64 or Windows; use a sanitizer or `rust-lldb` there.

## tokio-console

Add `console-subscriber` as a dependency and call `console_subscriber::init()` in `main`, build with `RUSTFLAGS="--cfg tokio_unstable"`, then run `tokio-console` (default port 6669). It shows live tasks, states, wake counts and poll times: the fastest answer to "why is my async thing stuck". Record the dependency and code change and revert them unless they are wanted permanently.

## Release-only bugs

Add `debug = true` under `[profile.release]` to keep symbols with optimisations, then debug `./target/release/...`. Needed when inlining or LLVM folding is suspected. Record and revert the profile change.

## Silent failures

| Pattern                                        | Why it is silent                        |
| ---------------------------------------------- | --------------------------------------- |
| `.unwrap_or_default()`, `.unwrap_or(fallback)` | The error becomes a plausible value     |
| `let _ = fallible()`                           | Discards the `Result` with no warning   |
| `if let Ok(x) = ... { }` with no `else`        | Silent on `Err`                         |
| `.ok()` chains                                 | `Result` to `Option`, error thrown away |
| A panic inside an un-awaited tokio task        | The task dies quietly when logs are off |
| `eprintln!` to a stderr redirected to null     | Looks like nothing happened             |
| A `Drop` that panics during unwinding          | Double panic aborts with no log         |

## Cleanup

```powershell
git diff | rg 'dbg!\(|\[DEBUG-'      # revert every hit
Remove-Item Env:RUST_LOG, Env:RUST_BACKTRACE, Env:RUSTFLAGS -ErrorAction SilentlyContinue
```

Stop debugger sessions you started and free tokio-console's port 6669.
