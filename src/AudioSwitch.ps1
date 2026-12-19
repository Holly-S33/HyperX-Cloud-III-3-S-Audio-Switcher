param(
    [switch]$Check,
    [string]$ConfigPath,
    [ValidateRange(1, 1000)][int]$Samples = 1,
    [ValidateSet('0','1')][string]$State
)
$ErrorActionPreference = 'Stop'
$runtime = Join-Path (Split-Path $PSScriptRoot) '.runtime'
if (!$ConfigPath) { $ConfigPath = "$runtime\config.json" }
$config = Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
if (!$Check -and !$PSBoundParameters.ContainsKey('State')) {
    & $config.Python -I -B "$PSScriptRoot\monitor.py"
    if ($LASTEXITCODE -ne 0) { throw 'Monitor failed. See .runtime\AudioSwitch.log' }
    return
}
. "$PSScriptRoot\Playback.ps1"
Import-Module "$runtime\audio\AudioDeviceCmdlets.psd1"
if ($PSBoundParameters.ContainsKey('State')) {
    Invoke-PlaybackRoute $config $State -Check:$Check
    return
}
$previousPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = $runtime
    & $config.Python -B -s "$PSScriptRoot\hyperx_status.py" --count $Samples | ForEach-Object {
        if ($_ -notin '0','1') { throw 'Headset status unavailable' }
        Invoke-PlaybackRoute $config $_ -Check
    }
    if ($LASTEXITCODE -ne 0) { throw "Detector exited ($LASTEXITCODE)" }
} finally { $env:PYTHONPATH = $previousPath }
