# Work on another box over SSH

`~/.ssh/config` says what an alias is; read it before you guess from the name. Use the alias that carries an `identityfile`, not a bare host name.

**`paramiko-run <alias>`** covers most of it: a command, a local script run there, a file put or fetched. `paramiko-run --help` has its options. From Python, use `paramiko` and let `SSHConfig().lookup(alias)` resolve the alias; `connect` in `scripts/qbt_remote_add.py` does it whole.

Why not `ssh`, `scp`, `sftp` and `tar`: the owner's `python-rules` guard refuses them where it is installed. If one is refused, that is the reason, and `paramiko` is the way.

- **Host keys are strict.** An unknown or changed key ends the connection. Trusting a new one is the user's step, after checking its fingerprint: `paramiko-run <alias> --trust`, in a real terminal.
- **Ship a job of several steps as one script,** not as a quoted line, and all files over one connection. One connection per file timed out after a hundred.
- **A remote command has a bare `PATH`,** since no login shell ran. `uv` is in `~/.local/bin`, and `npm` needs `. ~/.nvm/nvm.sh` first.
- **`pkill -f "<words>"` also matches the shell that runs it,** and ends your session with exit 255. Use `pkill -x <name>` or the PID.
- **Compare counts before you delete** what you staged.

## A Windows box

- Its shell can be Windows PowerShell 5.1, which reads `curl.exe -o NUL` inside a command as its own parameter. Put a `.ps1` there, run it with `powershell -NoProfile -ExecutionPolicy Bypass -File <path>`, and delete it.
- `paramiko-run` splits `local:remote` pairs at the colon, so give a remote path without a drive letter, relative to the user's home: `AppData/Local/Temp/x.ps1`.
- `paramiko-run` exits 1 on output that is not UTF-8. Start remote Python with `PYTHONUTF8=1` set, and remote PowerShell 7 with `[Console]::OutputEncoding = [Text.Encoding]::UTF8`.
- Python on Windows cannot open a Git Bash path such as `/c/...`.
