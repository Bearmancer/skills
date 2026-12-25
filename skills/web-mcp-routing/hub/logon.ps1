# Prints when the owner logged on to this session, in milliseconds since 1970, or nothing where there is no logon, as in
# session 0. When Explorer started would not do: it can be started again while the owner stays logged on.
# https://learn.microsoft.com/windows/win32/api/wtsapi32/ns-wtsapi32-wtsinfow
$ErrorActionPreference = 'Stop'
Add-Type -Namespace Hub -Name Session -MemberDefinition @'
[DllImport("wtsapi32.dll")]
public static extern bool WTSQuerySessionInformationW(IntPtr server, int session, int what, out IntPtr data, out int size);
[DllImport("wtsapi32.dll")]
public static extern void WTSFreeMemory(IntPtr data);
'@
$data = [IntPtr]::Zero
$size = 0
# -1 is this session, and 24 asks for its WTSINFOW, which ends with the logon time and the time now.
$read = [Hub.Session]::WTSQuerySessionInformationW([IntPtr]::Zero, -1, 24, [ref]$data, [ref]$size)
if (-not $read) { throw 'the session cannot be read' }
$logon = [Runtime.InteropServices.Marshal]::ReadInt64($data, $size - 16)
[Hub.Session]::WTSFreeMemory($data)
if ($logon) { [DateTimeOffset]::FromFileTime($logon).ToUnixTimeMilliseconds() }
