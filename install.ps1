# Intendora installer for Windows (PowerShell, no administrator rights).
#
#   powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/alexandrefed/intendora/main/install.ps1 | iex"
#
# Installs uv (Astral's own installer, pinned to one version) when it is missing, installs
# Intendora with `uv tool install`, and starts it.
# Variables: INTENDORA_VERSION pins a release; INTENDORA_SOURCE installs from a git address or
# a local folder instead (it wins over the version).

$ErrorActionPreference = 'Stop'

$IntendoraRelease = "0.1.2"

$arch = $env:PROCESSOR_ARCHITECTURE
if ($env:PROCESSOR_ARCHITEW6432) { $arch = $env:PROCESSOR_ARCHITEW6432 }
if ($arch -eq 'ARM64') {
    throw "Intendora does not support Windows on ARM64 yet. Install uv (https://docs.astral.sh/uv/) and run: uv tool install `"intendora @ https://github.com/alexandrefed/intendora/archive/refs/tags/v$IntendoraRelease.tar.gz`""
}

# renovate: datasource=github-releases depName=astral-sh/uv
$uvVersion = '0.12.23'
$uvInstaller = 'https://astral.sh/uv/0.12.23/install.ps1'

if ($env:INTENDORA_SOURCE) { $package = $env:INTENDORA_SOURCE }
elseif ($env:INTENDORA_VERSION) { $package = "intendora @ https://github.com/alexandrefed/intendora/archive/refs/tags/v$($env:INTENDORA_VERSION).tar.gz" }
else { $package = "intendora @ https://github.com/alexandrefed/intendora/archive/refs/tags/v$IntendoraRelease.tar.gz" }

$uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
if (-not $uv) {
    Write-Host "Installing uv $uvVersion (the tool that runs Intendora) ..."
    $env:UV_NO_MODIFY_PATH = '1'
    Invoke-RestMethod $uvInstaller | Invoke-Expression
    $uv = Join-Path $env:USERPROFILE '.local\bin\uv.exe'
    if (-not (Test-Path $uv)) { throw "uv did not install where expected ($uv)." }
}

Write-Host "Installing Intendora ($package) ..."
& $uv tool install --upgrade $package
if ($LASTEXITCODE -ne 0) { throw "uv tool install failed." }
& $uv tool update-shell

Write-Host 'Starting Intendora. To start it later, run: intendora start'
$exe = Join-Path $env:USERPROFILE '.local\bin\intendora.exe'
if (Test-Path $exe) { & $exe start } else { & $uv tool run intendora start }
