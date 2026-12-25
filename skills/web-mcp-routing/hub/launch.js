// What the scheduled task runs, with wscript.exe, which has no window, from the Hub's own folder. It runs the keeper of
// the copy that keeper.txt there names, with window style 0, which hides it, and waits, so that the task has one instance
// at a time. When that keeper fails, the one before it, named on the second line, checks in its place. While keeper.txt
// names no copy, as before the first check, it runs the installed keeper. The arguments are the path of bun.exe and the
// installed folder.
//
// Updates do not reach this file or task.ps1: run task.ps1 again for a change to either. So the format of keeper.txt, one
// version a line with the keeper in charge first, and the keeper's exit codes are fixed.
var DONE = 10, UNTOLD = 11; // as in copies.ts
var shell = new ActiveXObject("WScript.Shell");
var files = new ActiveXObject("Scripting.FileSystemObject");
var folder = WScript.ScriptFullName.replace(/[^\\]*$/, "");

var keepers = [];
if (files.FileExists(folder + "keeper.txt")) {
	var file = files.OpenTextFile(folder + "keeper.txt");
	var versions = file.AtEndOfStream ? [] : file.ReadAll().split(/\s+/); // ReadAll fails on an empty file
	file.Close();
	for (var i = 0; i < versions.length; i++) {
		var copy = folder + "copies\\" + versions[i] + "\\keeper.ts";
		if (versions[i] && files.FileExists(copy)) keepers.push(copy);
	}
}
if (!keepers.length) keepers.push(WScript.Arguments(1) + "\\keeper.ts");

function keep(keeper) {
	return shell.Run("\"" + WScript.Arguments(0) + "\" \"" + keeper + "\" \"" + WScript.Arguments(1) + "\"", 0, true);
}

var code = keep(keepers[0]);
if (code != DONE && code != UNTOLD && keepers.length > 1) code = keep(keepers[1]);
WScript.Quit(code == DONE ? 0 : code);
