# pwndbg: gdb with the useful views on

pwndbg (github.com/pwndbg/pwndbg) is a gdb plugin and a strict superset of gdb: every gdb command still works. If you would reach for plain gdb on a native binary, reach for pwndbg. Linux and WSL; on macOS use lldb, on Windows WinDbg (see [../runtimes/native-binary.md](../runtimes/native-binary.md)).

## Install

Use the distribution package or the project's `setup.sh`; it then loads with every `gdb`. Installing changes the machine, so it is an option in the fix offer under [probe safety](../../SKILL.md#6-research-loop-hypothesise-probe-derive-repeat).

## The context view

`context` (shown automatically at every stop) prints registers, disassembly, stack and backtrace together, so you always know where you are and how you got there. `context regs stack` limits the sections.

## Launch

```bash
gdb ./target
gdb --args ./target arg1 arg2
gdb -p <pid>
gdb ./target ./core
gdbserver :2345 ./target        # then, in gdb: target remote <host>:2345
gdb -batch -ex 'source script.gdb' -ex run ./target    # scripted, non-interactive
```

## Commands that matter

| Command                                                  | Use                                                                                      |
| -------------------------------------------------------- | ---------------------------------------------------------------------------------------- |
| `tel $rsp 20`, `tel $rdi 10`                             | Telescope: follow pointers recursively; answers most "what is at this address" questions |
| `stack 20`, `vmmap`                                      | Stack slots; memory map                                                                  |
| `heap`, `bins`, `malloc_chunk <addr>`, `vis_heap_chunks` | Heap state for use-after-free, double free, overflow                                     |
| `checksec`                                               | NX, PIE, RELRO, canary                                                                   |
| `search -t string "admin"`, `search -p <addr>`           | Find bytes, strings, or pointers to an address                                           |
| `ni`, `si`                                               | Step one instruction over or into                                                        |
| `piebase`                                                | PIE base, to map Ghidra's unslid addresses to runtime ones                               |

Plain gdb still applies: `b *0x401234`, `b file.c:42`, `c`, `n`, `s`, `finish`, `watch var`, `rwatch`, `awatch`, `p/x expr`, `x/20xw addr`, `bt 10`, `frame N`, `disassemble func`. Keep output bounded (`bt 10`, explicit counts).

## By bug type

- **Crash**: `run`, then `context`, `bt 10`, `tel $rsp 20`.
- **Wrong return value**: break on the function, `finish`, read RAX in the context.
- **Unexpected value at a point**: break there, `p var`, then `watch var` and `c` to stop at the write that changed it.
- **Heap corruption**: run to the crash in `free`, then `heap`, `bins`, `vis_heap_chunks`.

The Python API (`python ... end`, `gdb.selected_frame()`) automates observations across many stops.

## Gotchas

- Stripped binaries show offsets in `bt`; map them with Ghidra's labels.
- PIE addresses differ between Ghidra (unslid) and the process (slid); use `piebase` or `vmmap`.
- Optimised builds inline functions, so a function breakpoint may never hit; break on callers or rebuild without optimisation.
- `__stack_chk_fail` in a backtrace means a stack smash; look one frame up.

## Cleanup

Stop gdb and gdbserver sessions you started, delete core dumps and scratch `.gdb` scripts from this session.
