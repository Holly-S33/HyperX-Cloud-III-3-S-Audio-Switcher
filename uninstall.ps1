$ErrorActionPreference = 'Stop'
$name = 'HyperX Audio Switch'
$task = Get-ScheduledTask -TaskPath '\' | Where-Object TaskName -eq $name
if ($task) {
    $path = Join-Path $PSScriptRoot 'src\AudioSwitch.ps1'
    $monitorArgs = '-I -B "' + (Join-Path $PSScriptRoot 'src\monitor.py') + '"'
    if ($task.Actions.Count -ne 1 -or ($task.Actions[0].Arguments -ne $monitorArgs -and !$task.Actions[0].Arguments.EndsWith(' -File "' + $path + '"', [StringComparison]::OrdinalIgnoreCase))) {
        throw 'Task belongs to another installation. Review it in Task Scheduler.'
    }
    Stop-ScheduledTask -InputObject $task
    Unregister-ScheduledTask -InputObject $task -Confirm:$false
}
Write-Host 'Auto-start disabled. Local files retained in .runtime.'
