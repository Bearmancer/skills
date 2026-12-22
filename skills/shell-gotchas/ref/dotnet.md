## .NET CLI

- A file-based .NET app defaults to AOT-style settings, so `System.Text.Json` reflection fails with `JsonSerializerIsReflectionDisabled`. Set `JsonSerializerIsReflectionEnabledByDefault=true` in the harness.
- A fresh worktree or clone restore fails NU1102 naming `TUnit.Engine >= X` with nearest one below, although the nupkg exists on nuget.org: the local NuGet HTTP cache holds a stale flat index. Run `dotnet restore --no-cache` once in that worktree; never pin the floating `*` versions in Directory.Packages.props.
