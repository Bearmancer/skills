# How uv behaves on the host

Look a value up before you act on it, because versions and paths move. Paths are for Windows.

| Question                       | Command                                              |
| ------------------------------ | ---------------------------------------------------- |
| Which interpreter does uv pick | `uv python find`                                     |
| Which one did a script get     | `uv run` a probe that prints `sys.executable`        |
| What is installed              | `uv python list --only-installed`, `uv pip list`, `uv tool list --show-paths` |
| Where is the cache             | `uv cache dir`                                       |

The host guard allows `uv tool install`, `list`, `upgrade` and `uninstall`, and blocks the rest of `uv tool`.

## The setup

- `%APPDATA%\uv\.python-version` holds `3.13`: the version for every script without a pin of its own.
- `%APPDATA%\uv\uv.toml` holds `[pip]`, with `python` set to the full path of the 3.13 interpreter and `break-system-packages = true`. Both are needed: without `python`, `uv pip install` asks for a virtual environment, and without the other it refuses an interpreter that uv manages (`externally managed`).
- A bare `python` can be the Microsoft Store's, from `WindowsApps`. That is one reason for `uv run`.

## Wrong version, or a `.venv` appears

`uv run <path>` looks for a project and then for a version pin in the script's folder and the ones above it, not in the working directory. The user-level pin comes last. `uv python find` does go by the working directory.

- A `pyproject.toml` there makes uv create a `.venv` and a `uv.lock` beside it, and run the script in that, without your packages. Look for one before you run a script from someone else's folder. A `.venv` that git ignores does not show in `git status`.
- A stray `.python-version` there changes the interpreter.
- A path with `..` is climbed as written, so `uv run ../tool/x.py` also picks up what the working directory holds. Give the full path.

## A package does not import

- **After an upgrade:** packages live in the folder of the exact patch version, and `uv python upgrade` moves 3.13 to a new one. Run the `uv pip install` lines again.
- **No wheel:** a package with native code may have none for a newer Python. Before you choose an interpreter for one, check that its wheels exist for that version on Windows.

## The cache is large

`uv cache prune` removes what nothing uses. Leave the folder itself alone. Each script with a PEP 723 header adds an environment of its own to it, which is one reason those headers are out.
