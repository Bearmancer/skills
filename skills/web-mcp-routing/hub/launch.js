// What the scheduled task runs, with wscript.exe, which has no window, from the Hub's own folder. It runs the keeper of
// the copy that keeper.txt there names, with window style 0, which hides it, and waits, so that the task has one instance
// at a time. When that keeper fails, the one before it, named on the second line, checks in its place. The arguments are
// the path of bun.exe and the installed folder.
var shell = new ActiveXObject("WScript.Shell");
var folder = WScript.ScriptFullName.replace(/[^\\]*$/, "");
var file = new ActiveXObject("Scripting.FileSystemObject").OpenTextFile(folder + "keeper.txt");
var versions = file.ReadAll().split(/\s+/);
file.Close();

function keep(version) {
	var keeper = folder + "copies\\" + version + "\\keeper.ts";
	return shell.Run("\"" + WScript.Arguments(0) + "\" \"" + keeper + "\" \"" + WScript.Arguments(1) + "\"", 0, true);
}

var code = keep(versions[0]);
if (code != 0 && versions[1]) code = keep(versions[1]);
WScript.Quit(code);
