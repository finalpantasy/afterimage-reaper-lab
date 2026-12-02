[CmdletBinding()]
param(
  [Parameter(Mandatory = $true)]
  [ValidateSet('test', 'demo')]
  [string]$Action,
  [string]$ReaperExe,
  [string]$OutputPath,
  [switch]$UseInstallCache
)

$ErrorActionPreference = 'Stop'
$nativeDir = $PSScriptRoot

if ([string]::IsNullOrWhiteSpace($ReaperExe)) {
  $ReaperExe = $env:REAPER_EXE
}
if ([string]::IsNullOrWhiteSpace($ReaperExe)) {
  throw 'Provide -ReaperExe or set REAPER_EXE to the REAPER executable path.'
}
if (-not (Test-Path -LiteralPath $ReaperExe -PathType Leaf)) {
  throw "REAPER executable was not found: $ReaperExe"
}
$ReaperExe = (Resolve-Path -LiteralPath $ReaperExe).Path

if ($Action -eq 'demo' -and [string]::IsNullOrWhiteSpace($OutputPath)) {
  throw 'The demo action requires -OutputPath, for example media\afterimage-demo.wav.'
}
if ($Action -eq 'test' -and -not [string]::IsNullOrWhiteSpace($OutputPath)) {
  throw '-OutputPath applies only to the demo action.'
}

$pythonCommand = Get-Command python -ErrorAction SilentlyContinue
if ($null -eq $pythonCommand) {
  throw 'Python 3 must be available as python on PATH.'
}

if ($Action -eq 'test') {
  $creator = Join-Path $nativeDir 'native_fixture.py'
  $creatorArgs = @('create', 'test')
} else {
  $creator = Join-Path $nativeDir 'native_demo.py'
  $creatorArgs = @('create')
}
if ($UseInstallCache) {
  $creatorArgs += @('--install-cache-dir', (Split-Path -Parent $ReaperExe))
}
$runOutput = & $pythonCommand.Source -I $creator @creatorArgs
if ($LASTEXITCODE -ne 0) {
  throw "Could not prepare the isolated $Action profile."
}
$runRoot = [string]::Join([Environment]::NewLine, $runOutput).Trim()
if (-not (Test-Path -LiteralPath $runRoot -PathType Container)) {
  throw "Profile creator returned an invalid run directory: $runRoot"
}

$config = Join-Path $runRoot 'reaper.ini'
$project = Join-Path $runRoot 'native-harness.rpp'
$runner = Join-Path $runRoot 'runner.lua'
if (-not (Test-Path -LiteralPath $config -PathType Leaf) -or
    -not (Test-Path -LiteralPath $project -PathType Leaf) -or
    -not (Test-Path -LiteralPath $runner -PathType Leaf)) {
  throw "The isolated profile is incomplete: $runRoot"
}

$quotedConfig = '"' + $config.Replace('"', '\"') + '"'
$quotedProject = '"' + $project.Replace('"', '\"') + '"'
$quotedRunner = '"' + $runner.Replace('"', '\"') + '"'
$hostArgs = @('-newinst', '-nosplash', '-noactivate', '-cfgfile', $quotedConfig, $quotedProject, $quotedRunner)
$hostProcess = Start-Process -FilePath $ReaperExe -ArgumentList $hostArgs `
  -WorkingDirectory $runRoot -WindowStyle Hidden -PassThru
try {
  $hostProcess.PriorityClass = [System.Diagnostics.ProcessPriorityClass]::BelowNormal
  if (-not $hostProcess.WaitForExit(240000)) {
    $hostProcess.Kill()
    $hostProcess.WaitForExit(5000) | Out-Null
    throw "REAPER timed out during the $Action run. Inspect $runRoot\test.log"
  }
} finally {
  if (-not $hostProcess.HasExited) {
    $hostProcess.Kill()
    $hostProcess.WaitForExit(5000) | Out-Null
  }
}

$logPath = Join-Path $runRoot 'test.log'
if (-not (Test-Path -LiteralPath $logPath -PathType Leaf)) {
  throw "REAPER did not invoke the native script. Inspect $runRoot"
}
$log = Get-Content -LiteralPath $logPath
$log

if ($Action -eq 'test') {
  if (-not ($log -contains 'PASS all stereo host phases')) {
    throw "Native stereo audio checks did not pass. Inspect $logPath"
  }
  Write-Output "Native test passed. Profile: $runRoot"
} else {
  if (-not ($log -contains 'PASS all musical host phases')) {
    throw "Native music print did not pass. No WAV was written. Inspect $logPath"
  }
  $destination = [System.IO.Path]::GetFullPath($OutputPath)
  $packer = Join-Path $nativeDir 'pack_audition.py'
  & $pythonCommand.Source -I $packer --run-dir $runRoot --output $destination
  if ($LASTEXITCODE -ne 0) {
    throw "Audio assertions failed; no valid demo WAV was produced. Inspect $runRoot"
  }
  Write-Output "Native demo passed. Profile: $runRoot"
}
