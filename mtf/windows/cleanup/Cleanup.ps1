#Requires -Version 5.1
[CmdletBinding()]
param([switch]$Restore)
$ErrorActionPreference = 'Stop'
$admin = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if (!$admin.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    $arguments = '-NoProfile -File "' + $PSCommandPath + '"'
    if ($Restore) { $arguments += ' -Restore' }
    $child = Start-Process -FilePath "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -Verb RunAs -ArgumentList $arguments -PassThru -Wait
    exit $child.ExitCode
}

$targets = [ordered]@{
    StartupAppTask = '\Microsoft\Windows\Application Experience\'
    QueueReporting = '\Microsoft\Windows\Windows Error Reporting\'
    UsbCeip = '\Microsoft\Windows\Customer Experience Improvement Program\'
    DmClient = '\Microsoft\Windows\Feedback\Siuf\'
    DmClientOnScenarioDownload = '\Microsoft\Windows\Feedback\Siuf\'
}
# Record only tasks enabled before this script disabled them, per machine.
$state = 'HKLM:\SOFTWARE\LocalTaskCleanup\FeedbackTasksV1'
$inventory = @(Get-ScheduledTask)
$failed = 0
foreach ($name in $targets.Keys) {
    try {
        $path = $targets[$name]
        $task = $inventory | Where-Object { $_.TaskPath -eq $path -and $_.TaskName -eq $name }
        if (!$task) { Write-Output "$name missing, skipped"; continue }
        $saved = (Test-Path -LiteralPath $state) -and ((Get-Item -LiteralPath $state).GetValue($name) -eq 1)
        if ($Restore) {
            if (!$saved) { Write-Output "$name no saved change, skipped"; continue }
            if (!$task.Settings.Enabled) {
                Enable-ScheduledTask -TaskPath $path -TaskName $name | Out-Null
            }
        } else {
            if (!$task.Settings.Enabled) { Write-Output "$name already disabled"; continue }
            if (!(Test-Path -LiteralPath $state)) { New-Item -Path $state -Force | Out-Null }
            New-ItemProperty -LiteralPath $state -Name $name -Value 1 -PropertyType DWord -Force | Out-Null
            Disable-ScheduledTask -TaskPath $path -TaskName $name | Out-Null
        }
        $after = Get-ScheduledTask -TaskPath $path -TaskName $name
        if ($after.Settings.Enabled -ne $Restore.IsPresent) { throw 'Enabled flag did not match requested state' }
        if ($Restore) { Remove-ItemProperty -LiteralPath $state -Name $name }
        Write-Output "$name verified Enabled=$($after.Settings.Enabled)"
    } catch {
        $failed++
        Write-Warning "$name - $_"
    }
}
if ($failed) { exit 1 }
exit 0
