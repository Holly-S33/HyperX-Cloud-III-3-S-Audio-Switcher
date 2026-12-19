$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\..\src\Playback.ps1"
$config = @{ Headset='H'; Fallback='S' }
$script:current = 'H'
$script:count = 0
function Get-AudioDevice([switch]$List, [switch]$Playback) {
    foreach ($key in 'H','S') {
        if ($List -or $key -eq $script:current) {
            [pscustomobject]@{ ID=$key; Name=$key; Type='Playback'; Default=($key -eq $script:current) }
        }
    }
}
function Set-AudioDevice($ID, [switch]$DefaultOnly) {
    if (!$DefaultOnly) { throw 'Unexpected communications change' }
    $script:count++
    $script:current = $ID
}
Invoke-PlaybackRoute $config 0 -Check
Invoke-PlaybackRoute $config 1
if ($count) { throw 'Unexpected switch' }
Invoke-PlaybackRoute $config 0
if ($current -ne 'S') { throw 'Fallback failed' }
Invoke-PlaybackRoute $config 1
if ($current -ne 'H' -or $count -ne 2) { throw 'Headset failed' }
$config.Fallback = 'missing'
try { Invoke-PlaybackRoute $config 0; throw 'Missing device ignored' }
catch { if ($_.Exception.Message -notlike 'Playback device unavailable*') { throw } }
Write-Output 'Routing passed'
