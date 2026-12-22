# pwntools: scripted interaction with binaries and services

pwntools (docs.pwntools.com) is a Python framework for repeatable interaction with a binary or network service. Use it whenever `echo ... | ./binary` is not enough: a byte-precise crafted input, a red test for a bug that needs specific input, a fuzz harness, a proof of concept. It is the binary's feedback loop and regression test. Linux first; parts work on macOS.

## Install

Installing writes user-level state, so it is an option in the fix offer under [probe safety](../../SKILL.md#probe-safety).

```powershell
uv pip install pwntools
uv run pwn version
```

## Five idioms

```python
from pwn import *

p = process("./target")  # local; remote("host", 1337) and ssh(...).process(...) share the same API

p.sendlineafter(b"> ", b"payload")  # send, sendline, recv(n), recvuntil(b"> "), recvline()
data = p.recvuntil(b"done", timeout=5)

context.binary = elf = ELF("./target")  # sets arch, OS, endianness for asm, disasm, cyclic, ROP

elf.symbols["main"]
elf.plt["printf"]
elf.got["printf"]
next(elf.search(b"/bin/sh"))
elf.address = 0x555555554000  # set the base for a PIE binary

p.sendline(cyclic(256))  # De Bruijn pattern; after the crash:
offset = cyclic_find(0x6161616C)  # which input byte landed in the register
```

`p.interactive()` hands the terminal to you for manual exploration; it blocks, so keep it out of automated scripts. `context.log_level = "debug"` shows every byte sent and received; use `"warning"` inside loops.

## A red test for a crash

```python
from pwn import *

context.binary = "./target"
p = process("./target")
p.sendlineafter(b"> ", b"<input that triggers the bug>")
p.wait()
assert p.poll() == 0, f"bug reproduced: exit {p.poll()}"
```

Before the fix this fails (the crash); after it, it passes. Invert the assertion for a negative test. Run it with `uv run repro.py`.

## Fuzz a suspected input class

Loop random payloads, spawn the target each time with `context.log_level = "warning"`, and collect payloads whose exit status is a negative signal number; write them to a file and report the count. Keep the loop bounded.

## With gdb

```python
p = gdb.debug("./target", gdbscript="break main\ncontinue")
# or attach to a running pwntools process
p = process("./target")
gdb.attach(p, gdbscript="break *0x401234")
p.sendline(b"trigger")
```

pwntools drives the input while pwndbg watches the state: the most repeatable way to debug a specific crash.

## Gotchas

- ASLR makes local runs differ; pin it for the target process only, with `setarch -R <cmd>` (or the debugger's default of disabling randomisation). `/proc/sys/kernel/randomize_va_space` is machine-wide state: [probe safety](../../SKILL.md#probe-safety) makes changing it a fix-offer option or the unblocker.
- Cross-architecture `gdb.debug` needs `gdb-multiarch`.
- A crashed script can leave orphan target processes; stop them at cleanup.

## Cleanup

Delete session scripts and crash-payload files, stop orphan target processes this session started, and revert any binary patches.
