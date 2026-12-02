[CmdletBinding()]
param(
    [ValidateSet('local', 'coppelia')][string]$Mode = 'local',
    [ValidateSet('baseline', 'suspend', 'excuse')][string]$Policy = 'baseline',
    [string]$PythonPath = 'python',
    [string]$JavaPath = 'java',
    [string]$CoppeliaPath,
    [string]$OutputRoot,
    [string]$HostName = '127.0.0.1',
    [int]$Port = 23001,
    [double]$Seconds = 60,
    [double]$HumanAt = 6,
    [double]$PlaybackSpeed = 1,
    [double]$IntroSeconds = 3,
    [switch]$UnsafeHuman,
    [switch]$NoInstall,
    [switch]$RebuildObserver,
    [switch]$OpenReport
)

$ErrorActionPreference = 'Stop'
try {
    $pythonCommand = Get-Command -Name $PythonPath -ErrorAction Stop
    $backend = if ($Mode -eq 'coppelia') { 'coppelia' } else { 'headless' }
    $launcherArgs = @((Join-Path $PSScriptRoot 'run_all.py'), '--backend', $backend,
        '--policy', $Policy, '--java', $JavaPath, '--seconds', $Seconds.ToString([Globalization.CultureInfo]::InvariantCulture),
        '--human-at', $HumanAt.ToString([Globalization.CultureInfo]::InvariantCulture),
        '--playback-speed', $PlaybackSpeed.ToString([Globalization.CultureInfo]::InvariantCulture),
        '--intro-seconds', $IntroSeconds.ToString([Globalization.CultureInfo]::InvariantCulture))
    if ($CoppeliaPath) { $launcherArgs += @('--coppelia-path', $CoppeliaPath) }
    if ($OutputRoot) { $launcherArgs += @('--output-root', $OutputRoot) }
    $launcherArgs += @('--host', $HostName, '--port', $Port.ToString())
    if ($UnsafeHuman) { $launcherArgs += '--unsafe-human' }
    if ($NoInstall) { $launcherArgs += '--no-install' }
    if ($RebuildObserver) { $launcherArgs += '--rebuild-observer' }
    if ($OpenReport) { $launcherArgs += '--open-report' }
    & $pythonCommand.Source @launcherArgs
    exit $LASTEXITCODE
} catch {
    Write-Error "Launcher failed. Python 3.10+ must be installed and on PATH. $($_.Exception.Message)" -ErrorAction Continue
    exit 2
}
