param([switch]$Check, [string]$ConfigPath)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\Playback.ps1"
$runtime = Join-Path (Split-Path $PSScriptRoot) '.runtime'
if (!$ConfigPath) { $ConfigPath = "$runtime\config.json" }
$config = Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
Import-Module "$runtime\audio\AudioDeviceCmdlets.psd1"
$previousPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = $runtime
    $lastState = $null
    $lastErrorText = ''
    do {
        try {
            $state = & $config.Python -B -s "$PSScriptRoot\hyperx_status.py"
            if ($LASTEXITCODE -ne 0 -or $state -notin '0','1') { throw 'Headset status unavailable' }
            if ($state -ne $lastState) {
                Invoke-PlaybackRoute $config $state -Check:$Check
                if ($Check) { return }
                $lastState = $state
            }
            $lastErrorText = ''
        } catch {
            if ($Check) { throw }
            if ($lastErrorText -ne $_.Exception.Message) {
                $lastErrorText = $_.Exception.Message
                Add-Content -LiteralPath "$runtime\AudioSwitch.log" -Value "$(Get-Date -Format s) $lastErrorText"
            }
        }
        Start-Sleep -Seconds 3
    } while ($true)
} finally { $env:PYTHONPATH = $previousPath }
