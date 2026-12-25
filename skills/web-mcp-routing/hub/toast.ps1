# Shows one Windows notification with the text in HUB_TOAST. A program that is not packaged sends one under a name it
# has put in the registry:
# https://learn.microsoft.com/windows/apps/develop/notifications/app-notifications/send-local-toast-other-apps
$ErrorActionPreference = 'Stop'
$app = 'WebDataHub'
$key = Join-Path 'HKCU:\Software\Classes\AppUserModelId' $app
if (-not (Test-Path $key)) {
	New-Item $key -Force | Out-Null
	New-ItemProperty $key -Name DisplayName -Value 'Hub' | Out-Null
}
# The full name loads the Windows type; the short name in brackets then finds it.
$null = [Type]::GetType('Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime', $true)
$null = [Type]::GetType('Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime', $true)
$document = [Windows.Data.Xml.Dom.XmlDocument]::new()
$document.LoadXml('<toast><visual><binding template="ToastGeneric"><text>Web-data Hub</text><text/></binding></visual></toast>')
# A text node, so that nothing in the text is read as XML.
$null = $document.GetElementsByTagName('text').Item(1).AppendChild($document.CreateTextNode($env:HUB_TOAST))
$toast = [Windows.UI.Notifications.ToastNotification]::new($document)
$notifier = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app)
$notifier.Show($toast)
# Show raises nothing when notifications are switched off, so say what Windows has set for them.
[string]$notifier.Setting
