function Invoke-PlaybackRoute($Config, [ValidateSet('0','1')][string]$State, [switch]$Check) {
    $target = if ($state -eq '1') { $config.Headset } else { $config.Fallback }
    $device = @(Get-AudioDevice -List | Where-Object { $_.Type -eq 'Playback' -and $_.ID -eq $target })
    if ($device.Count -ne 1) { throw "Playback device unavailable: $target" }
    if ($Check) {
        Write-Output "State=$state Target=$($device[0].Name) Default=$($device[0].Default)"
        return
    }
    if (-not $device[0].Default) {
        Set-AudioDevice -ID $target -DefaultOnly | Out-Null
        if ((Get-AudioDevice -Playback).ID -ne $target) { throw 'Switch failed' }
    }
}
