"$($PSVersionTable.PSVersion) at $PSHOME; $([Environment]::OSVersion.VersionString)"
"user $([Security.Principal.WindowsIdentity]::GetCurrent().Name) session $((Get-Process -Id $PID).SessionId) interactive $([Environment]::UserInteractive) in-redir $([Console]::IsInputRedirected) out-redir $([Console]::IsOutputRedirected)"
Get-Process explorer -IncludeUserName -ErrorAction SilentlyContinue |
	Select-Object Id, SessionId, UserName |
	Format-Table |
	Out-String
query session 2>&1 | Out-String
"analyzer: $((Get-Module -ListAvailable PSScriptAnalyzer).Version)"
"desktop: $([Environment]::GetFolderPath('Desktop'))"
"PATH empty entries: $(@($env:PATH -split ';' | Where-Object { $_ -eq '' }).Count)"
(Get-ItemProperty 'HKLM:\SOFTWARE\Classes\Microsoft.PowerShellScript.1\Shell\0\Command' -ErrorAction SilentlyContinue).'(default)'
Get-ChildItem 'HKLM:\SOFTWARE\Classes\Microsoft.PowerShellScript.1\Shell' -ErrorAction SilentlyContinue |
	ForEach-Object { $_.Name; (Get-ItemProperty "$($_.PSPath)\Command" -ErrorAction SilentlyContinue).'(default)' }
