// What the scheduled task runs, with wscript.exe, which has no window: it runs the keeper with window style 0, which
// hides it, and waits, so that the task has one instance at a time. The one argument is the path of bun.exe.
var shell = new ActiveXObject("WScript.Shell");
var keeper = WScript.ScriptFullName.replace(/[^\\]*$/, "keeper.ts");
WScript.Quit(shell.Run("\"" + WScript.Arguments(0) + "\" \"" + keeper + "\"", 0, true));
