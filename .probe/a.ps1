$t = "$env:TEMP\acl4"; [void](New-Item -ItemType Directory "$t\sub" -Force); 'x' > "$t\sub\g.txt"; icacls $t /grant 'Everyone:(OI)(CI)R' |
	Out-Null
icacls $t /inheritance:r /grant:r "$($env:USERNAME):(OI)(CI)F" '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' /remove:g Everyone; icacls "$t\*" /reset /T; icacls "$t\sub\g.txt"; "read [$(Get-Content "$t\sub\g.txt")]"
$old = (Get-Item HKCU:\Environment).GetValue('Path', '', 'DoNotExpandEnvironmentNames'); "old [$old]"
Set-ItemProperty HKCU:\Environment Path "$old;%USERPROFILE%\zz" -Type ExpandString; $i = Get-Item HKCU:\Environment; "$($i.GetValueKind('Path')) $($i.GetValue('Path', '', 'DoNotExpandEnvironmentNames')) => $([Environment]::GetEnvironmentVariable('Path', 'User'))"
