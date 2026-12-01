#Requires -Version 7
# Dvd-Paths.ps1 - the one place PowerShell-side DVD roots are defaulted.
# Roots resolve from environment variables (DVD_SOURCES, DVD_WORK, MKVTOOLNIX_DIR);
# the values below are this machine's documented defaults. Another machine sets the
# variables - never edit this file to move machines.

$script:DvdDefaults = [ordered]@{
    DVD_SOURCES    = 'D:\DVDs'
    DVD_WORK       = (Join-Path $env:TEMP 'opencode/dvd-titles')
    MKVTOOLNIX_DIR = 'C:\Program Files\MKVToolNix'
}

function Get-DvdRoot {
    param([Parameter(Mandatory)][string]$Name)
    $v = [Environment]::GetEnvironmentVariable($Name)
    if ($v) { return $v }
    return $script:DvdDefaults[$Name]
}

function Resolve-DvdTool {
    param([Parameter(Mandatory)][string]$Tool)
    $dirs = @([Environment]::GetEnvironmentVariable('MKVTOOLNIX_DIR'))
    $cmd = @(Get-Command "$Tool.exe" -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1)
    if ($cmd.Count -gt 0) { $dirs += (Split-Path -Parent $cmd[0].Source) }
    $dirs += $script:DvdDefaults['MKVTOOLNIX_DIR']
    foreach ($dir in $dirs) {
        if (-not $dir) { continue }
        $p = Join-Path $dir "$Tool.exe"
        if (Test-Path -LiteralPath $p) { return $p }
    }
    return (Join-Path $script:DvdDefaults['MKVTOOLNIX_DIR'] "$Tool.exe")
}
