#Requires -Version 7.0
Set-StrictMode -Version Latest
# A caller's preference never reaches a module: without this, a failed write only prints and the run goes on.
$ErrorActionPreference = 'Stop'

$script:Run = $null
$script:Unattended = $false

function Assert-RunStarted {
	if (-not $script:Run) { throw 'Start-WizardRun must run first.' }
}

<#
.SYNOPSIS
    Appends a timestamped line to this run's wizard.log.
.DESCRIPTION
    Never throws, because the failure handler logs through it and a logging
    error must not replace the error being reported. Never pass a secret value.
#>
function Write-WizardLog {
	[CmdletBinding()]
	param([Parameter(Mandatory)][AllowEmptyString()][string]$Message)
	$line = "[$((Get-Date).ToString('s'))] $Message"
	Write-Verbose $line
	if (-not $script:Run) { return }
	try { Add-Content -LiteralPath $script:Run.Log -Value $line -ErrorAction Stop }
	catch { Write-Warning "Could not write wizard.log: $($_.Exception.Message)" }
}

<#
.SYNOPSIS
    Prints one short status line for a person watching, and logs it.
.PARAMETER Level
    Info (white), Step (cyan), Ok (green), Warn (yellow) or Fail (red).
#>
function Write-WizardStatus {
	[Diagnostics.CodeAnalysis.SuppressMessageAttribute('PSAvoidUsingWriteHost', '', Justification = 'Colored status lines for a person watching the run; the log carries the detail.')]
	[CmdletBinding()]
	param(
		[Parameter(Mandatory, Position = 0)][string]$Message,
		[ValidateSet('Info', 'Step', 'Ok', 'Warn', 'Fail')][string]$Level = 'Info'
	)
	$color = @{ Info = 'White'; Step = 'Cyan'; Ok = 'Green'; Warn = 'Yellow'; Fail = 'Red' }[$Level]
	Write-Host $Message -ForegroundColor $color
	Write-WizardLog "$($Level.ToUpper()): $Message"
}

function Disable-ConsoleQuickEdit {
	if ([Console]::IsInputRedirected) { return }
	if (-not ('PsWizard.Console' -as [type])) {
		Add-Type -Namespace PsWizard -Name Console -MemberDefinition @(
			'[System.Runtime.InteropServices.DllImport("kernel32.dll")] public static extern System.IntPtr GetStdHandle(int h);'
			'[System.Runtime.InteropServices.DllImport("kernel32.dll")] public static extern bool GetConsoleMode(System.IntPtr h, out uint m);'
			'[System.Runtime.InteropServices.DllImport("kernel32.dll")] public static extern bool SetConsoleMode(System.IntPtr h, uint m);'
		) -ErrorAction Stop
	}
	$handle = [PsWizard.Console]::GetStdHandle(-10)
	$mode = [uint32]0
	if (-not [PsWizard.Console]::GetConsoleMode($handle, [ref]$mode)) { return }
	if ([PsWizard.Console]::SetConsoleMode($handle, ($mode -band -bnot [uint32]0x50) -bor [uint32]0x80)) {
		$script:Run.ConsoleMode = @{ Handle = $handle; Mode = $mode }
		Write-WizardLog 'Console QuickEdit and mouse selection turned off for this run.'
	}
}

function Restore-ConsoleQuickEdit {
	if (-not $script:Run -or -not $script:Run.ConsoleMode) { return }
	[void][PsWizard.Console]::SetConsoleMode($script:Run.ConsoleMode.Handle, $script:Run.ConsoleMode.Mode)
	$script:Run.ConsoleMode = $null
}

function Clear-PendingInput {
	if ($script:Unattended) { throw 'This step needs a person, but the run was started with -Unattended.' }
	if ([Console]::IsInputRedirected) { throw 'This step needs a person at the keyboard, but input is redirected.' }
	while ([Console]::KeyAvailable) { [void][Console]::ReadKey($true) }
}

function Get-ProcessChain {
	$id = $PID
	$child = $null
	while ($id) {
		$proc = Get-CimInstance Win32_Process -Filter "ProcessId=$id"
		# Windows reuses ids: a "parent" that started after its child is another process.
		if (-not $proc -or ($child -and $proc.CreationDate -gt $child.CreationDate) -or $proc.ProcessId -eq ${child}?.ProcessId) { return }
		$proc
		$child = $proc
		$id = $proc.ParentProcessId
	}
}

function Hide-Secret([string]$Text) {
	$Text -replace '(?<=://[^/\s:@]*:)[^/\s@]+(?=@)', '***' `
		-replace '(?i)(?<=(^|\s)--?[\w-]*(key|token|secret|pass|password|credential)[=:\s]\s*)("[^"]*"|[^\s"]+)', '***' `
		-replace '(?i)(?<=\bbearer\s+)[^\s"]+', '***'
}

<#
.SYNOPSIS
    Returns the full environment record as text lines: the default for every long or unattended run.
.DESCRIPTION
    Covers PowerShell and OS versions, user and elevation, PID and parent chain,
    cwd, execution policies, cultures, console encodings, loaded modules, PATH
    one entry per line, every environment variable, and fixed-drive free space.
    Start-WizardRun logs it; any other script can write it to a log of its own.
    Masking goes by shape: a variable whose name reads like a secret, a password
    in a URL, a secret-named option on a command line. A secret in any other
    form is recorded as it is.
#>
function Get-WizardEnvironmentRecord {
	[CmdletBinding()]
	[OutputType([string[]])]
	param()
	$lines = [System.Collections.Generic.List[string]]::new()
	$lines.Add('== PSVersionTable')
	foreach ($key in $PSVersionTable.Keys) { $lines.Add("$key=$($PSVersionTable[$key])") }
	$os = Get-CimInstance Win32_OperatingSystem
	$lines.Add('== OS')
	$lines.Add("Caption=$($os.Caption) Version=$($os.Version) Build=$($os.BuildNumber) Arch=$($os.OSArchitecture)")
	$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
	$elevated = ([Security.Principal.WindowsPrincipal]$identity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
	$lines.Add('== User')
	$lines.Add("User=$($identity.Name) Elevated=$elevated")
	$lines.Add('== Process chain')
	foreach ($proc in Get-ProcessChain) {
		$lines.Add("PID=$($proc.ProcessId) Name=$($proc.Name) ParentPID=$($proc.ParentProcessId) CommandLine=$(Hide-Secret $proc.CommandLine)")
	}
	$lines.Add('== Location')
	$lines.Add("Cwd=$((Get-Location).ProviderPath)")
	$lines.Add('== Execution policy')
	foreach ($policy in Get-ExecutionPolicy -List) { $lines.Add("$($policy.Scope)=$($policy.ExecutionPolicy)") }
	$lines.Add('== Culture')
	$lines.Add("Culture=$([Globalization.CultureInfo]::CurrentCulture.Name) UICulture=$([Globalization.CultureInfo]::CurrentUICulture.Name)")
	$lines.Add('== Console encoding')
	$lines.Add("InputEncoding=$([Console]::InputEncoding.WebName) OutputEncoding=$([Console]::OutputEncoding.WebName)")
	$lines.Add('== Modules')
	foreach ($module in Get-Module) { $lines.Add("$($module.Name) $($module.Version)") }
	$lines.Add('== PATH')
	foreach ($entry in ($env:PATH -split ';')) { $lines.Add($entry) }
	$lines.Add('== Environment variables')
	foreach ($variable in Get-ChildItem Env: | Sort-Object Name) {
		$value = $variable.Name -match 'KEY|TOKEN|SECRET|PASS|CREDENTIAL|AUTH|COOKIE|_PWD$|(^|_)PAT$' ? '***' : (Hide-Secret $variable.Value)
		$lines.Add("$($variable.Name)=$value")
	}
	$lines.Add('== Fixed drives')
	foreach ($drive in [IO.DriveInfo]::GetDrives() | Where-Object { $_.DriveType -eq 'Fixed' -and $_.IsReady }) {
		$lines.Add("$($drive.Name) FreeGB=$([math]::Round($drive.AvailableFreeSpace / 1GB, 1)) TotalGB=$([math]::Round($drive.TotalSize / 1GB, 1))")
	}
	$lines.ToArray()
}

<#
.SYNOPSIS
    Starts a run: run folder, wizard.log, transcript, QuickEdit off.
.DESCRIPTION
    Each run writes only into Desktop\ps-wizard\<wizard name>\<timestamp>\
    (wizard.log, transcript.log, output\, backup\), so files from an earlier
    run can never satisfy this run's checks.
.PARAMETER ScriptPath
    The wizard's own path; defaults to the calling script.
.PARAMETER Unattended
    Skips the closing 'Press ENTER' hold in Stop-WizardRun, so a run started
    without a person at the keyboard (an elevated lane launcher) exits on its own.
#>
function Start-WizardRun {
	[Diagnostics.CodeAnalysis.SuppressMessageAttribute('PSAvoidUsingWriteHost', '', Justification = 'The environment record goes to the transcript as well as wizard.log.')]
	[CmdletBinding(SupportsShouldProcess)]
	param(
		[Parameter(Mandatory)][string]$Title,
		[Parameter(Mandatory)][ValidateRange(1, 64)][int]$Steps,
		[string]$ScriptPath = '',
		[switch]$Unattended
	)
	$script:Unattended = [bool]$Unattended
	if (-not $Unattended -and (Get-Process -Id $PID).SessionId -eq 0) {
		throw "'$Title' needs a person, but this process runs in Windows session 0 (a service or background agent host), where nobody can see its window. Open it with ps-wizard\scripts\open-wizard.ps1 <wizard>; a wizard that never asks anything uses Start-WizardRun -Unattended."
	}
	if (-not $ScriptPath) {
		$ScriptPath = @(Get-PSCallStack | Where-Object { $_.ScriptName -and $_.ScriptName -ne $PSCommandPath } | Select-Object -First 1).ScriptName
	}
	$name = if ($ScriptPath) { [IO.Path]::GetFileNameWithoutExtension($ScriptPath) } else { 'wizard' }
	$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
	$root = Join-Path ([Environment]::GetFolderPath('Desktop')) "ps-wizard\$name\$stamp"
	$script:Run = [pscustomobject]@{
		Name        = $name
		Title       = $Title
		Root        = $root
		Log         = Join-Path $root 'wizard.log'
		Transcript  = Join-Path $root 'transcript.log'
		Output      = Join-Path $root 'output'
		Backup      = ''
		Steps       = $Steps
		Step        = 0
		Values      = [ordered]@{}
		Secrets     = [System.Collections.Generic.List[string]]::new()
		Manual      = [System.Collections.Generic.List[string]]::new()
		Installed   = [System.Collections.Generic.List[object]]::new()
		Checks      = [System.Collections.Generic.List[object]]::new()
		ConsoleMode = $null
	}
	[void](New-Item -ItemType Directory -Path $script:Run.Output -Force)
	Start-Transcript -LiteralPath $script:Run.Transcript | Out-Null
	Write-WizardLog "Started '$Title' ($Steps steps) as $([Environment]::UserName) on $((Get-Process -Id $PID).Path) $($PSVersionTable.PSVersion)."
	Disable-ConsoleQuickEdit
	Write-WizardLog '== Environment record begin'
	$record = try { Get-WizardEnvironmentRecord } catch { "Environment record failed: $($_.Exception.Message)" }
	foreach ($line in $record) {
		Write-WizardLog $line
		Write-Host $line -ForegroundColor DarkGray
	}
	Write-WizardLog '== Environment record end'
	Write-WizardStatus $Title -Level Step
}

<#
.SYNOPSIS
    Ends a run: restores the console, stops the transcript, and keeps a window a
    person is watching open until ENTER. Call it in finally.
.DESCRIPTION
    The closing hold needs a console with a real keyboard. A run started with
    -Unattended, one in session 0, and one with redirected input or output, as
    when an agent launches it, end at once.
#>
function Stop-WizardRun {
	[CmdletBinding(SupportsShouldProcess)]
	param()
	Restore-ConsoleQuickEdit
	try { Stop-Transcript | Out-Null } catch { Write-Verbose "Transcript not running: $($_.Exception.Message)" }
	if ($script:Unattended -or (Get-Process -Id $PID).SessionId -eq 0) { return }
	if ([Environment]::UserInteractive -and -not [Console]::IsInputRedirected -and -not [Console]::IsOutputRedirected) {
		Clear-PendingInput
		[void](Read-Host 'Press ENTER to close this window')
	}
}

<#
.SYNOPSIS
    Announces the next step as "Step n of m: name".
#>
function Invoke-WizardStep {
	[CmdletBinding()]
	param([Parameter(Mandatory, Position = 0)][string]$Name)
	Assert-RunStarted
	$script:Run.Step++
	Write-WizardStatus "Step $($script:Run.Step) of $($script:Run.Steps): $Name" -Level Step
}

<#
.SYNOPSIS
    Stops the run before step 1 when a required path is missing, the Desktop drive is short of space, or the run was started by an app that it changes.
.PARAMETER NotUnder
    Process names, such as those of an app whose config the wizard deletes or
    rewrites. The run stops when one of them is an ancestor of this process.
#>
function Assert-WizardPrerequisite {
	[CmdletBinding()]
	param(
		[string[]]$Path = @(),
		[ValidateRange(0, 1000)][int]$MinimumFreeGB = 5,
		[string[]]$NotUnder = @()
	)
	$above = Get-ProcessChain |
		Where-Object { ($_.Name -replace '\.exe$') -in ($NotUnder -replace '\.exe$') } |
		Select-Object -First 1
	if ($above) { throw "This wizard was started by $($above.Name) ($($above.ProcessId)), which it changes. Open it with open-wizard.ps1 or from another terminal." }
	$missing = @($Path | Where-Object { -not (Test-Path -LiteralPath $_) })
	if ($missing) { throw "Missing required paths: $($missing -join ', ')" }
	$drive = Get-PSDrive -Name ([IO.Path]::GetPathRoot([Environment]::GetFolderPath('Desktop')).Substring(0, 1))
	$freeGB = [math]::Round($drive.Free / 1GB, 1)
	if ($freeGB -lt $MinimumFreeGB) { throw "Only $freeGB GB free on $($drive.Name):; need $MinimumFreeGB GB." }
	Write-WizardLog "Prerequisites met: $($Path.Count) path(s), $freeGB GB free."
}

<#
.SYNOPSIS
    Pauses for a hands-on step only a person can do, optionally opening a web page first.
.DESCRIPTION
    Use it for an action in another program, or, with a -Prompt that says so, for
    the go-ahead before a step that cannot be undone. Keys typed earlier are
    discarded, so a stray ENTER cannot skip it.
#>
function Wait-HumanAction {
	[CmdletBinding()]
	param(
		[Parameter(Mandatory, Position = 0)][string]$Instruction,
		[string]$Url = '',
		[string]$Prompt = 'Press ENTER only after you have done this'
	)
	if ($Url) {
		try { Start-Process $Url } catch { Write-WizardStatus "Open this page by hand: $Url" -Level Warn }
	}
	Write-WizardStatus $Instruction -Level Step
	Clear-PendingInput
	[void](Read-Host $Prompt)
	Write-WizardLog "Human action confirmed: $Instruction"
}

<#
.SYNOPSIS
    Asks a person to type a value that is not secret; ENTER keeps -Current.
.DESCRIPTION
    The value is returned, never printed or logged.
#>
function Read-PlainValue {
	[CmdletBinding()]
	[OutputType([string])]
	param(
		[Parameter(Mandatory, Position = 0)][string]$Prompt,
		[string]$Current = ''
	)
	Clear-PendingInput
	$value = Read-Host ($Current ? "$Prompt (ENTER keeps the current value)" : $Prompt)
	if (-not [string]::IsNullOrWhiteSpace($value)) { return $value }
	if ($Current) { return $Current }
	throw "No value entered for: $Prompt"
}

<#
.SYNOPSIS
    Asks a person to type a secret; returns a SecureString.
.DESCRIPTION
    Read-Host -AsSecureString echoes only '*', and the typed value lives only in
    the returned SecureString. It never reaches the screen, wizard.log, the
    transcript or command history; only -Name is recorded. Pass the result to
    Write-PersistedValue, which converts it to text only for the instant of the
    write. An empty entry returns $null when -AllowEmpty is set (keep the
    current secret), and throws otherwise.
#>
function Read-SecretValue {
	[CmdletBinding()]
	[OutputType([securestring])]
	param(
		[Parameter(Mandatory, Position = 0)][string]$Prompt,
		[Parameter(Mandatory)][string]$Name,
		[switch]$AllowEmpty
	)
	Assert-RunStarted
	Clear-PendingInput
	$secure = Read-Host $Prompt -AsSecureString
	if ($secure.Length -gt 0) {
		$script:Run.Secrets.Add($Name)
		Write-WizardLog "Secret entered: $Name"
		return $secure
	}
	if ($AllowEmpty) { return $null }
	throw "No secret entered for: $Name"
}

<#
.SYNOPSIS
    Reads the value currently stored for -Key, or $null when there is none.
.DESCRIPTION
    A read that fails throws, so it never passes for "no value". Environment
    reads the User value first and then Machine, the order a new process sees,
    except for PATH, where a new process joins the two.
#>
function Get-ExistingValue {
	[CmdletBinding()]
	param(
		[Parameter(Mandatory)][string]$Key,
		[Parameter(Mandatory)][ValidateSet('Environment', 'Registry', 'File')][string]$Sink,
		[string]$Path = ''
	)
	if ($Sink -eq 'Environment') { return [Environment]::GetEnvironmentVariable($Key, 'User') ?? [Environment]::GetEnvironmentVariable($Key, 'Machine') }
	if (-not (Test-Path -LiteralPath $Path)) { return $null }
	if ($Sink -eq 'Registry') {
		if (($Key -eq '(default)' ? '' : $Key) -notin (Get-Item -LiteralPath $Path).GetValueNames()) { return $null }
		return (Get-ItemProperty -LiteralPath $Path -Name $Key).$Key
	}
	$line = Get-Content -LiteralPath $Path | Where-Object { $_.StartsWith("$Key=", 'Ordinal') } | Select-Object -First 1
	if ($null -ne $line) { $line.Substring($Key.Length + 1) }
}

<#
.SYNOPSIS
    Writes one value to a User env var, a registry value, or a KEY=VALUE line in a file.
.DESCRIPTION
    A Registry write keeps the type that the value already has, except that a
    number replaces text as a number. A new value is a DWORD ([int]), a QWORD
    ([long]) or a string. -Value may be a SecureString from Read-SecretValue: it is converted to text
    only for the write, and the value is never logged. Environment writes use
    [Environment]::SetEnvironmentVariable (never setx). A File write replaces the
    KEY= line where it stands or appends one, and keeps the file's line endings
    and encoding. A file that is neither UTF-8 nor marked as UTF-16 is refused.
#>
function Write-PersistedValue {
	[CmdletBinding(SupportsShouldProcess)]
	param(
		[Parameter(Mandatory)][string]$Key,
		[Parameter(Mandatory)][object]$Value,
		[Parameter(Mandatory)][ValidateSet('Environment', 'Registry', 'File')][string]$Sink,
		[string]$Path = ''
	)
	Assert-RunStarted
	if (-not $PSCmdlet.ShouldProcess($Key, "Write $Sink value")) { return }
	$text = $Value -is [securestring] ? (ConvertFrom-SecureString $Value -AsPlainText) : [string]$Value
	try {
		switch ($Sink) {
			'Environment' { [Environment]::SetEnvironmentVariable($Key, $text, 'User') }
			'Registry' {
				$name = $Key -eq '(default)' ? '' : $Key
				$item = Get-Item -LiteralPath $Path
				$kind = $name -in $item.GetValueNames() ? $item.GetValueKind($name) : $null
				$type = $kind -in 'DWord', 'QWord' ? @{} : $Value -is [int] ? @{ Type = 'DWord' } : $Value -is [long] ? @{ Type = 'QWord' } : @{}
				Set-ItemProperty -LiteralPath $Path -Name $Key -Value ($Value -is [securestring] ? $text : $Value) @type
			}
			'File' {
				$file = $PSCmdlet.GetUnresolvedProviderPathFromPSPath($Path)
				$encoding = [Text.UTF8Encoding]::new($false, $true)
				$old = ''
				if (Test-Path -LiteralPath $file) {
					$reader = [IO.StreamReader]::new($file, $encoding, $true)
					try { $old = $reader.ReadToEnd(); $encoding = $reader.CurrentEncoding } finally { $reader.Dispose() }
				}
				$newline = $old -match '(?<!\r)\n' ? "`n" : "`r`n"
				$written = $false
				$new = foreach ($line in $old ? ($old -replace '\r?\n$' -split '\r?\n') : @()) {
					if (-not $line.StartsWith("$Key=", 'Ordinal')) { $line }
					elseif (-not $written) { "$Key=$text"; $written = $true }
				}
				if (-not $written) { $new = @($new) + "$Key=$text" }
				$bytes = [byte[]]($encoding.GetPreamble() + $encoding.GetBytes((@($new) -join $newline) + $newline))
				# FileMode.Create, which WriteAllText uses, is refused on a hidden file.
				$stream = [IO.FileStream]::new($file, 'OpenOrCreate', 'Write')
				try { $stream.SetLength(0); $stream.Write($bytes, 0, $bytes.Length) } finally { $stream.Dispose() }
			}
		}
	}
	finally { $text = $null }
	$script:Run.Values[$Key] = $Sink
	Write-WizardLog "Persisted: $Key -> $Sink"
}

<#
.SYNOPSIS
    Force-closes running apps that block the task.
.DESCRIPTION
    Closing an app can lose unsaved work, so the run's caller decides before the
    run: pass -NoUnsavedWork for processes that hold no user data (updaters,
    tray agents), or -AllowUnsavedWorkLoss once the owner has agreed. Without
    either, a running blocker stops the run. So does a blocker that this wizard
    itself runs under, since closing it would end the run halfway.
#>
function Close-BlockingProcess {
	[CmdletBinding(SupportsShouldProcess)]
	param(
		[Parameter(Mandatory)][string[]]$ProcessName,
		[switch]$NoUnsavedWork,
		[switch]$AllowUnsavedWorkLoss
	)
	$running = @(Get-Process | Where-Object { $_.ProcessName -in ($ProcessName -replace '\.exe$') })
	if (-not $running) { return }
	$hosts = @(Get-ProcessChain | Where-Object { $_.ProcessId -in $running.Id })
	if ($hosts) { throw "This wizard runs under $($hosts[0].Name) ($($hosts[0].ProcessId)), which it has to close. Open it with open-wizard.ps1 or from another terminal." }
	$names = ($running | ForEach-Object { "$($_.ProcessName) ($($_.Id))" }) -join ', '
	if (-not ($NoUnsavedWork -or $AllowUnsavedWorkLoss)) { throw "Close these apps first, or rerun with -AllowUnsavedWorkLoss: $names" }
	foreach ($proc in $running) {
		if (-not $PSCmdlet.ShouldProcess($proc.ProcessName, 'Stop-Process')) { continue }
		try { Stop-Process -InputObject $proc -Force }
		catch { if (-not $proc.HasExited) { throw } }
		if (-not $proc.WaitForExit(10000)) { throw "$($proc.ProcessName) ($($proc.Id)) did not close." }
	}
	Write-WizardLog "Closed: $names"
}

<#
.SYNOPSIS
    Copies the paths this run will change into the run's backup folder; returns that folder.
.DESCRIPTION
    Back up only what a step writes. A missing source is reported and skipped.
    Registry keys (HKCU:\..., HKLM:\...) are exported with reg.exe to a .reg file;
    file-system paths are copied. Of two sources with the same name, the later
    one goes into a numbered subfolder; wizard.log says where each went. Any copy
    or export failure throws.
#>
function Invoke-QuickBackup {
	[CmdletBinding()]
	param([Parameter(Mandatory)][string[]]$Path)
	Assert-RunStarted
	$script:Run.Backup = Join-Path $script:Run.Root 'backup'
	[void](New-Item -ItemType Directory -Path $script:Run.Backup -Force)
	foreach ($source in $Path) {
		if (-not (Test-Path -LiteralPath $source)) { Write-WizardStatus "Backup skipped, not found: $source" -Level Warn; continue }
		$item = Get-Item -LiteralPath $source -Force
		$registry = $item.PSProvider.Name -eq 'Registry'
		$name = $registry ? (($item.Name -replace '[\\/:*?"<>|]', '_') + '.reg') : $item.Name
		$folder = $script:Run.Backup
		for ($n = 2; Test-Path -LiteralPath (Join-Path $folder $name); $n++) { $folder = Join-Path $script:Run.Backup $n }
		[void](New-Item -ItemType Directory -Path $folder -Force)
		$target = Join-Path $folder $name
		if ($registry) {
			$result = Invoke-NativeProcess "$env:SystemRoot\System32\reg.exe" -ArgumentList 'export', $item.Name, $target -TimeoutSeconds 120 -CaptureOutput
			if ($result.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $target)) { throw "Backup failed for $source (reg.exe exit $($result.ExitCode))." }
		}
		else { Copy-Item -LiteralPath $source -Destination $target -Recurse -Force }
		Write-WizardLog "Backed up: $source -> $target"
	}
	$script:Run.Backup
}

<#
.SYNOPSIS
    Runs a program with a timeout; returns ExitCode and, with -CaptureOutput, Output.
.DESCRIPTION
    Use instead of Start-Process -Wait, which has no timeout and does not set an
    exit code. It throws only when the program cannot start or passes its limit:
    test ExitCode yourself. Pass absolute paths: the child starts in -WorkingDirectory, or in
    the current folder when that is on the file system. Each argument is passed
    separately, so spaces and quotes need no escaping, except for a .cmd or .bat,
    which cmd parses again. When a program ends but a child it left running still
    holds its output, Output has what arrived until then.
#>
function Invoke-NativeProcess {
	[CmdletBinding()]
	param(
		[Parameter(Mandatory)][string]$FilePath,
		[string[]]$ArgumentList = @(),
		[ValidateRange(1, 86400)][int]$TimeoutSeconds = 900,
		[switch]$CaptureOutput,
		[string]$WorkingDirectory = ''
	)
	if ($FilePath -like '*.ps1') { throw "$FilePath is a script, not a program. Pass the program it starts (Get-Command <name>.exe), or pwsh.exe with -File." }
	$psi = [Diagnostics.ProcessStartInfo]::new($FilePath)
	$ArgumentList | ForEach-Object { $psi.ArgumentList.Add($_) }
	$psi.UseShellExecute = $false
	$psi.RedirectStandardOutput = [bool]$CaptureOutput
	$location = Get-Location
	$psi.WorkingDirectory = $WorkingDirectory ? $WorkingDirectory : ($location.Provider.Name -eq 'FileSystem' ? $location.ProviderPath : '')
	Write-WizardLog "Running: $FilePath (timeout $TimeoutSeconds s, in '$($psi.WorkingDirectory)')"
	$proc = [Diagnostics.Process]::Start($psi)
	$buffer = [IO.MemoryStream]::new()
	$copy = $CaptureOutput ? $proc.StandardOutput.BaseStream.CopyToAsync($buffer) : $null
	if (-not $proc.WaitForExit($TimeoutSeconds * 1000)) {
		$proc.Kill($true)
		throw "$FilePath did not finish within $TimeoutSeconds s and was stopped."
	}
	Write-WizardLog "Finished: $FilePath (exit $($proc.ExitCode))"
	if ($copy -and -not $copy.Wait(3000)) { Write-WizardLog "A child of $FilePath still runs and holds its output; went on without it." }
	[pscustomobject]@{ ExitCode = $proc.ExitCode; Output = $CaptureOutput ? [IO.StreamReader]::new([IO.MemoryStream]::new($buffer.ToArray()), $proc.StandardOutput.CurrentEncoding, $true).ReadToEnd() : '' }
}

<#
.SYNOPSIS
    Returns a Windows optional feature's state ('Enabled', 'Disabled', ...) via dism.exe.
.DESCRIPTION
    The DISM cmdlets fail in the packaged pwsh 7 (Microsoft Store, .msixbundle);
    dism.exe works from any host.
    Throws when dism fails or prints no state, so a failed query is never read as
    "not installed".
#>
function Get-OptionalFeatureState {
	[CmdletBinding()]
	param([Parameter(Mandatory)][ValidatePattern('^[A-Za-z0-9-]+$')][string]$Name)
	$result = Invoke-NativeProcess dism.exe -ArgumentList '/Online', '/English', '/Get-FeatureInfo', "/FeatureName:$Name" -TimeoutSeconds 300 -CaptureOutput
	if ($result.ExitCode -ne 0) { throw "dism /Get-FeatureInfo failed for $Name (exit $($result.ExitCode))." }
	$match = [regex]::Match($result.Output, '(?m)^State\s*:\s*(.+?)\s*$')
	if (-not $match.Success) { throw "dism printed no state for $Name." }
	$match.Groups[1].Value
}

<#
.SYNOPSIS
    Disables a Windows optional feature via dism.exe; returns $true when a restart is needed.
#>
function Disable-OptionalFeature {
	[CmdletBinding(SupportsShouldProcess)]
	[OutputType([bool])]
	param([Parameter(Mandatory)][ValidatePattern('^[A-Za-z0-9-]+$')][string]$Name)
	if (-not $PSCmdlet.ShouldProcess($Name, 'Disable optional feature')) { return $false }
	$result = Invoke-NativeProcess dism.exe -ArgumentList '/Online', '/English', '/Disable-Feature', "/FeatureName:$Name", '/NoRestart', '/Quiet' -TimeoutSeconds 1800
	if ($result.ExitCode -notin 0, 3010) { throw "dism /Disable-Feature failed for $Name (exit $($result.ExitCode))." }
	$result.ExitCode -eq 3010
}

<#
.SYNOPSIS
    Records software this run installed, so a failed run can uninstall it.
.DESCRIPTION
    Call it right after an install that ended well, and only when the program was
    not there before the run: a rollback would remove the owner's own copy. Only an error that stops the run uninstalls,
    newest first; a failed goal check does not.
#>
function Register-InstalledSoftware {
	[CmdletBinding()]
	param(
		[Parameter(Mandatory)][string]$Name,
		[Parameter(Mandatory)][string]$UninstallCommand
	)
	Assert-RunStarted
	$script:Run.Installed.Add([pscustomobject]@{ Name = $Name; UninstallCommand = $UninstallCommand })
	Write-WizardLog "Registered install: $Name"
}

# PowerShell waits for a program without a console, such as msiexec, and reads its exit code, only when its output goes on to Out-Default.
# A command whose output another part of the command uses is left as it is.
function Add-Wait([string]$Command) {
	$ast = [System.Management.Automation.Language.Parser]::ParseInput($Command, [ref]$null, [ref]$null)
	$statements = $ast.FindAll({
			$node = $args[0]
			if ($node -isnot [System.Management.Automation.Language.PipelineAst] -or $node.Background) { return $false }
			if ($node.PipelineElements[-1] -isnot [System.Management.Automation.Language.CommandAst]) { return $false }
			if ($node.Parent.GetType().Name -notin 'NamedBlockAst', 'StatementBlockAst', 'PipelineChainAst') { return $false }
			for ($up = $node.Parent; $up.Parent; $up = $up.Parent) {
				if ($up.GetType().Name -notmatch '^(NamedBlock|StatementBlock|PipelineChain|IfStatement|TryStatement|CatchClause|(ForEach|For|While|DoWhile|DoUntil|Switch)Statement)Ast$') { return $false }
			}
			$true
		}, $true)
	foreach ($end in $statements | ForEach-Object { $_.Extent.EndOffset } | Sort-Object -Descending) { $Command = $Command.Insert($end, ' | Out-Default') }
	$Command
}

function Uninstall-RunSoftware {
	$hostPath = (Get-Process -Id $PID).Path
	$script:Run.Installed.Reverse()
	foreach ($item in $script:Run.Installed) {
		try {
			$result = Invoke-NativeProcess $hostPath -ArgumentList '-NoProfile', '-Command', "`$ErrorActionPreference = 'Stop'`n$(Add-Wait $item.UninstallCommand)`nexit `$LASTEXITCODE"
			if ($result.ExitCode -notin 0, 1641, 3010) { throw "exit $($result.ExitCode)" }
			Write-WizardLog "Uninstalled: $($item.Name)"
		}
		catch {
			$script:Run.Manual.Add("Uninstall $($item.Name) ($($_.Exception.Message))")
			Write-WizardStatus "Could not uninstall $($item.Name): $($_.Exception.Message)" -Level Warn
		}
	}
	$script:Run.Installed.Clear()
}

<#
.SYNOPSIS
    Runs one goal check and records pass or fail; never stops the other checks.
.DESCRIPTION
    Passes only when the block's last output is exactly $true, so it must prove
    the goal state ('Disabled'), not the absence of a bad one (-ne 'Enabled'),
    which a failed query also satisfies. Compute everything inside the block.
#>
function Test-WizardGoal {
	[CmdletBinding()]
	param(
		[Parameter(Mandatory, Position = 0)][string]$Name,
		[Parameter(Mandatory, Position = 1)][scriptblock]$Check
	)
	Assert-RunStarted
	$detail = ''
	try {
		$out = @(& $Check)
		$passed = $out.Count -gt 0 -and $out[-1] -is [bool] -and $out[-1]
	}
	catch {
		$passed = $false
		$detail = $_.Exception.Message
	}
	$script:Run.Checks.Add([pscustomobject]@{ Name = $Name; Passed = $passed; Detail = $detail })
	Write-WizardStatus ($passed ? "Check passed: $Name" : "Check FAILED: $Name $detail") -Level ($passed ? 'Ok' : 'Fail')
}

<#
.SYNOPSIS
    Records something a person must still do by hand; it is listed in the summary.
#>
function Add-ManualFollowUp {
	[CmdletBinding()]
	param([Parameter(Mandatory, Position = 0)][string]$Item)
	Assert-RunStarted
	$script:Run.Manual.Add($Item)
	Write-WizardLog "Manual follow-up: $Item"
}

function Write-RunSummary {
	if ($script:Run.Values.Count) { Write-WizardStatus "Values written: $($script:Run.Values.Keys -join ', ')" }
	if ($script:Run.Secrets.Count) { Write-WizardStatus "Secrets entered (names only): $($script:Run.Secrets -join ', ')" }
	foreach ($item in $script:Run.Manual) { Write-WizardStatus "Do by hand: $item" -Level Warn }
	if ($script:Run.Backup) { Write-WizardStatus "Backup: $($script:Run.Backup)" }
	Write-WizardStatus "Log: $($script:Run.Log)"
}

<#
.SYNOPSIS
    Prints the summary and returns the exit code: 0 only when at least one check ran and all passed.
#>
function Complete-WizardRun {
	[CmdletBinding()]
	[OutputType([int])]
	param()
	Assert-RunStarted
	$failed = @($script:Run.Checks | Where-Object { -not $_.Passed })
	$ok = $script:Run.Checks.Count -gt 0 -and -not $failed
	if ($ok) { Write-WizardStatus "$($script:Run.Title): done, all $($script:Run.Checks.Count) checks passed." -Level Ok }
	elseif (-not $script:Run.Checks.Count) { Write-WizardStatus "$($script:Run.Title): finished, but no goal check ran; nothing is verified." -Level Fail }
	else { Write-WizardStatus "$($script:Run.Title): $($failed.Count) of $($script:Run.Checks.Count) checks failed." -Level Fail }
	Write-RunSummary
	$ok ? 0 : 1
}

<#
.SYNOPSIS
    Handles an error that stopped the run: logs it with its stack, uninstalls what the run installed, prints the summary, returns exit code 1.
#>
function Complete-WizardFailure {
	[CmdletBinding()]
	[OutputType([int])]
	param([Parameter(Mandatory, Position = 0)][System.Management.Automation.ErrorRecord]$ErrorRecord)
	Write-WizardLog "Run failed: $($ErrorRecord.Exception.Message)`n$($ErrorRecord.ScriptStackTrace)"
	Write-WizardStatus "Failed: $($ErrorRecord.Exception.Message)" -Level Fail
	if ($script:Run) {
		Uninstall-RunSoftware
		Write-RunSummary
	}
	1
}

Export-ModuleMember -Function Get-WizardEnvironmentRecord, Write-WizardLog, Write-WizardStatus, Start-WizardRun, Stop-WizardRun, Invoke-WizardStep,
Assert-WizardPrerequisite, Wait-HumanAction, Read-PlainValue, Read-SecretValue, Get-ExistingValue, Write-PersistedValue,
Close-BlockingProcess, Invoke-QuickBackup, Invoke-NativeProcess, Get-OptionalFeatureState, Disable-OptionalFeature,
Register-InstalledSoftware, Test-WizardGoal, Add-ManualFollowUp, Complete-WizardRun, Complete-WizardFailure
