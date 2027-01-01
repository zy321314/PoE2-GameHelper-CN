param(
    [string]$ManifestPath = (Join-Path $PSScriptRoot '..\upstream-sources.json'),
    [switch]$AsJson,
    [switch]$ForceRelease,
    [switch]$Stage
)
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
$parameters = @((Join-Path $PSScriptRoot 'sync.py'), '--manifest', $ManifestPath)
if ($AsJson) { $parameters += '--json' }
if ($ForceRelease) { $parameters += '--force' }
if ($Stage) { $parameters += '--write' }
& python @parameters
if ($LASTEXITCODE -ne 0) { throw 'GitHub upstream check failed' }
