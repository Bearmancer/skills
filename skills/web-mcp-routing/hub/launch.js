// What the scheduled task runs, with wscript.exe, which has no window, from the Hub's own folder. It runs the keeper of
// the copy that keeper.txt there names, with window style 0, which hides it, and waits, so that the task has one instance
// at a time. When that keeper fails, the one before it, named on the second line, checks in its place, and when that
// fails too, the installed one, which is all there is before the first check: so a fix that is installed always gets to
// run. The arguments are the path of bun.exe and the installed folder.
//
// Updates do not reach this file or task.ps1: run task.ps1 again for a change to either. So the format of keeper.txt, one
// version a line with the keeper in charge first, the keeper's exit codes and its argument below are fixed.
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
keepers.push(WScript.Arguments(1) + "\\keeper.ts");

function keep(keeper, more) {
	var command = "\"" + WScript.Arguments(0) + "\" \"" + keeper + "\" \"" + WScript.Arguments(1) + "\"";
	return shell.Run(command + more, 0, true);
}

var code;
for (var j = 0; j < keepers.length; j++) {
	// The installed keeper, run after copies, is told that every one of them has failed.
	code = keep(keepers[j], j && j == keepers.length - 1 ? " every-copy-failed" : "");
	if (code == DONE || code == UNTOLD) break;
}
WScript.Quit(code == DONE ? 0 : code);
