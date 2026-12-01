#Requires -Version 7
# Dvd-Paths.ps1 - the one place PowerShell-side DVD roots are defaulted.
# Roots resolve from environment variables (DVD_SOURCES, DVD_WORK);
# the values below are this machine's documented defaults. Another machine sets the
# variables - never edit this file to move machines.

$script:DvdDefaults = [ordered]@{
    DVD_SOURCES    = 'D:\DVDs'
    DVD_WORK       = (Join-Path $env:TEMP 'opencode/dvd-titles')
}

function Get-DvdRoot {
    param([Parameter(Mandatory)][string]$Name)
    $v = [Environment]::GetEnvironmentVariable($Name)
    if ($v) { return $v }
    return $script:DvdDefaults[$Name]
}
