# How uv behaves on the host

Look a value up before you act on it, because versions and paths move, and run the command that shows a fact before you change it here. Paths are for Windows.

| Question                       | Command                                                                       |
| ------------------------------ | ----------------------------------------------------------------------------- |
| Which interpreter does uv pick | `uv python find`                                                              |
| Which one did a script get     | `uv run` a probe that prints `sys.executable`                                 |
| What is installed              | `uv python list --only-installed`, `uv pip list`, `uv tool list --show-paths` |
| Where is the cache             | `uv cache dir`                                                                |

## The setup

- `%APPDATA%\uv\.python-version` holds `3.13`: the version for every script without a pin of its own.
- `%APPDATA%\uv\uv.toml` holds `[pip]`, with `python` set to the full path that `uv python find 3.13` prints and `break-system-packages = true`. Both are needed: without `python`, `uv pip install` asks for a virtual environment, and without the other it refuses an interpreter that uv manages (`externally managed`).
- A bare `python` can be the Microsoft Store's, from `WindowsApps`. That is one reason for `uv run`.

## Wrong version, or a `.venv` appears

From uv 0.12, `uv run <path>` looks for a project and then for a version pin in the script's folder and the ones above it. Before that (`uv --version`), it looks in the working directory. The user-level pin comes last. `uv python find` always goes by the working directory, so only a probe beside the script shows what the script gets.

- A `pyproject.toml` there makes uv create a `.venv` and a `uv.lock` beside it, and run the script in that, without your packages. Look for one before you run a script from someone else's folder. A `.venv` that git ignores does not show in `git status`.
- A stray `.python-version` there changes the interpreter.
- From uv 0.12, a path with `..` is climbed as written, so `uv run ../tool/x.py` also picks up what the working directory holds. Give the full path.

## A package does not import

- **After an upgrade:** the folder in that path carries no patch version. It is a link that `uv python upgrade` points at the new patch, and packages stay behind in the old patch's folder. Run the `uv pip install` lines again.
- **No wheel:** a package with native code may have none for a newer Python. Check that it has a 3.13 wheel for Windows; if it has none, tell the user.

## The cache is large

`uv cache prune` removes what nothing uses. Leave the folder itself alone. A script with a PEP 723 header adds an environment of its own to it.
