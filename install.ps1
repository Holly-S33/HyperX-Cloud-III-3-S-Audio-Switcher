param(
    [string]$HyperXName = 'HyperX Cloud III S Wireless',
    [string]$FallbackName = '扬声器 (Realtek(R) Audio)',
    [string]$Python = 'python.exe',
    [switch]$AutoStart
)
$ErrorActionPreference = 'Stop'
$runtime = Join-Path $PSScriptRoot '.runtime'
New-Item -ItemType Directory -Path $runtime -Force | Out-Null
$exe = (Get-Command $Python -CommandType Application | Select-Object -First 1).Source
if (!$exe -or $exe -like '*\WindowsApps\*') { throw 'Specify -Python with a Python 3 executable path' }
& $exe -c 'import sys; sys.exit(sys.version_info < (3,8))'
if ($LASTEXITCODE -ne 0) { throw 'Python 3.8+ required' }
if (!(Test-Path -LiteralPath "$runtime\pywinusb\hid\core.py")) {
    & $exe -m pip install --target $runtime pywinusb==0.4.2
    if ($LASTEXITCODE -ne 0) { throw 'pywinusb installation failed' }
}
$zip = "$runtime\audio.zip"
if (!(Test-Path -LiteralPath $zip)) {
    Invoke-WebRequest -UseBasicParsing 'https://www.powershellgallery.com/api/v2/package/AudioDeviceCmdlets/3.1.0.2' -OutFile $zip
}
if ((Get-FileHash -LiteralPath $zip).Hash -ne 'F4911B867C01FD6B391C51024131007598A81782A7B9D3AE77D6E266D5780DAC') {
    throw 'Unexpected AudioDeviceCmdlets archive. Check .runtime\audio.zip'
}
if (!(Test-Path -LiteralPath "$runtime\audio\AudioDeviceCmdlets.psd1")) {
    Expand-Archive -LiteralPath $zip -DestinationPath "$runtime\audio" -Force
}
Import-Module "$runtime\audio\AudioDeviceCmdlets.psd1"
$devices = @(Get-AudioDevice -List | Where-Object Type -eq Playback)
function Resolve-PlaybackId([string]$Name) {
    $found = @($devices | Where-Object { $_.Name.IndexOf($Name, [StringComparison]::OrdinalIgnoreCase) -ge 0 })
    if ($found.Count -ne 1) { throw "Expected one match for '$Name'. Available: $($devices.Name -join ', ')" }
    $found[0].ID
}
$config = @{
    Python = $exe
    Headset = Resolve-PlaybackId $HyperXName
    Fallback = Resolve-PlaybackId $FallbackName
}
if ($config.Headset -eq $config.Fallback) { throw 'Choose two different devices' }
$configPath = Join-Path $runtime 'config.json'
if (Test-Path -LiteralPath $configPath) {
    $saved = Get-Content -LiteralPath $configPath -Raw -Encoding UTF8 | ConvertFrom-Json
    foreach ($key in 'PollInterval','ReconnectInterval','RetryDelays') {
        if ($saved.PSObject.Properties[$key]) { $config[$key] = $saved.$key }
    }
}
$scriptPath = Join-Path $PSScriptRoot 'src\AudioSwitch.ps1'
$hostExe = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$candidate = Join-Path $runtime ([IO.Path]::GetRandomFileName())
try {
    $config | ConvertTo-Json | Set-Content -LiteralPath $candidate -Encoding UTF8
    & $hostExe -NoProfile -ExecutionPolicy RemoteSigned -File $scriptPath -Check -ConfigPath $candidate
    if ($LASTEXITCODE -ne 0) { throw 'Check failed. No task created.' }
    Move-Item -LiteralPath $candidate -Destination $configPath -Force
} finally {
    if (Test-Path -LiteralPath $candidate) { Remove-Item -LiteralPath $candidate }
}
if ($AutoStart) {
    $user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
    $pythonw = Join-Path (Split-Path $exe) 'pythonw.exe'
    if (!(Test-Path -LiteralPath $pythonw -PathType Leaf)) { throw 'Auto-start requires pythonw.exe beside python.exe' }
    $action = New-ScheduledTaskAction -Execute $pythonw -Argument ('-I -B "' + (Join-Path $PSScriptRoot 'src\monitor.py') + '"')
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    $settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1)
    $existing = Get-ScheduledTask -TaskPath '\' | Where-Object TaskName -eq 'HyperX Audio Switch'
    if ($existing) {
        $oldArgs = '-NoProfile -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "' + $scriptPath + '"'
        if ($existing.Actions.Count -ne 1 -or $existing.Actions[0].Arguments -notin $oldArgs,$action.Arguments -or $existing.Principal.RunLevel -ne 'Limited') {
            throw 'Refusing to replace a different task.'
        }
        Set-ScheduledTask -TaskName $existing.TaskName -TaskPath '\' -Action $action -Settings $settings
        return
    }
    Register-ScheduledTask -TaskName 'HyperX Audio Switch' -Action $action -Trigger $trigger -Principal $principal -Settings $settings
}
