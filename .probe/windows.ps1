# Does a task that runs uv show a console window, and one that runs uvw not?
$ErrorActionPreference = 'Continue'
Set-Content $env:TEMP\nap.py 'import sys, time; open(sys.argv[1], "w").write(f"stdout={sys.stdout} stderr={sys.stderr}"); time.sleep(12)'
Set-Content $env:TEMP\look.ps1 @'
param($Out)
Add-Type @"
using System; using System.Text; using System.Collections.Generic; using System.Runtime.InteropServices;
public class W { delegate bool P(IntPtr h, IntPtr l);
 [DllImport("user32.dll")] static extern bool EnumWindows(P p, IntPtr l);
 [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
 public static List<string> All() { var r = new List<string>(); EnumWindows((h,l)=>{ if (IsWindowVisible(h)) { var t=new StringBuilder(300); var c=new StringBuilder(300); GetWindowText(h,t,300); GetClassName(h,c,300); r.Add(c+" | "+t); } return true; }, IntPtr.Zero); return r; } }
"@
"session $((Get-Process -Id $PID).SessionId)", [W]::All() | Set-Content $Out
'@
foreach ($n in 'uv', 'uvw') {
	$x = (Get-Command $n -CommandType Application)[0].Source
	Register-ScheduledTask -TaskName "p-$n" -Action (New-ScheduledTaskAction -Execute $x -Argument "run `"$env:TEMP\nap.py`" `"$env:TEMP\nap-$n.txt`"") | Out-Null
	Start-ScheduledTask "p-$n"; Start-Sleep 4
	Register-ScheduledTask -TaskName "l-$n" -Action (New-ScheduledTaskAction -Execute 'pwsh.exe' -Argument "-NoProfile -WindowStyle Hidden -File `"$env:TEMP\look.ps1`" `"$env:TEMP\look-$n.txt`"") | Out-Null
	Start-ScheduledTask "l-$n"; Start-Sleep 5
	"== $n ($x)"; Get-Content "$env:TEMP\nap-$n.txt"; Get-Content "$env:TEMP\look-$n.txt"
	Start-Sleep 5
}
