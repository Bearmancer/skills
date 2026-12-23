# Bun

- **`Bun.$` runs in the process's folder**, which for an agent's code tool is often the home folder: a stray `bun install` lands there. Name it: ``$`...`.cwd(dir)`` or `git -C`.
- **A bare backslash in the template is dropped**, so `git clone <url> C:\Users\me\x` clones into a folder called `Usersmex`. Interpolate the path (`${path}`), quote it, or use forward slashes.
- **`&` outside quotes** fails with `Background commands "&" are not supported yet`. Quote the whole URL. An unquoted `*` that matches nothing is an error too.
- **`${value}` is one argument, and `${array}` one for each item.** A string of several arguments therefore arrives as one: make it an array.
- **`bun -e` in double quotes** loses backslashes to Bash and then to JavaScript. Put the code in a file.
- **`text.replace(from, to)` expands `$` patterns in `to`**: a dollar sign and a backtick insert all the text before the match. Pass a function: `text.replace(from, () => to)`.
- **`Bun.spawn` children get the environment Bun started with.** Pass anything set since then in `env`.
