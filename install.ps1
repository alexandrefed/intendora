# Intendora installer for Windows (PowerShell, no administrator rights).
#
#   powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/alexandrefed/intendora/main/install.ps1 | iex"
#
# Installs uv (Astral's own installer, pinned to one version) when it is missing, installs
# Intendora with `uv tool install`, and starts it.
# Variables: INTENDORA_VERSION pins a release; INTENDORA_SOURCE installs from a git address or
# a local folder instead (it wins over the version).

$ErrorActionPreference = 'Stop'

$IntendoraRelease = "0.3.10"

$arch = $env:PROCESSOR_ARCHITECTURE
if ($env:PROCESSOR_ARCHITEW6432) { $arch = $env:PROCESSOR_ARCHITEW6432 }
if ($arch -eq 'ARM64') {
    throw "Intendora does not support Windows on ARM64 yet. Install uv (https://docs.astral.sh/uv/) and run: uv tool install `"intendora @ https://github.com/alexandrefed/intendora/archive/refs/tags/v$IntendoraRelease.tar.gz`""
}

# renovate: datasource=github-releases depName=astral-sh/uv
$uvVersion = '0.12.23'
$uvInstaller = 'https://astral.sh/uv/0.12.23/install.ps1'
# The SHA-256 of that exact script. The hash changes with the version: update both together.
$uvInstallerSha256 = '536e6ebe00d41efc96b0ab1121bf6f969b0e9cbd88d1e19cfd09e63722e96160'

if ($env:INTENDORA_SOURCE) { $package = $env:INTENDORA_SOURCE }
elseif ($env:INTENDORA_VERSION) { $package = "intendora @ https://github.com/alexandrefed/intendora/archive/refs/tags/v$($env:INTENDORA_VERSION).tar.gz" }
else { $package = "intendora @ https://github.com/alexandrefed/intendora/archive/refs/tags/v$IntendoraRelease.tar.gz" }

$uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
if (-not $uv) {
    Write-Host "Installing uv $uvVersion (the tool that runs Intendora) ..."
    $env:UV_NO_MODIFY_PATH = '1'
    $uvInstallerFile = Join-Path ([System.IO.Path]::GetTempPath()) ([System.IO.Path]::GetRandomFileName() + '.ps1')
    try {
        Invoke-WebRequest -UseBasicParsing -Uri $uvInstaller -OutFile $uvInstallerFile
        $got = (Get-FileHash -Path $uvInstallerFile -Algorithm SHA256).Hash
        if ($got -ne $uvInstallerSha256) {
            throw "The uv installer that was downloaded did not match the one this script expects, so it was not run and nothing was installed. You can still install it by hand: install uv (https://docs.astral.sh/uv/), then run: uv tool install `"intendora @ https://github.com/alexandrefed/intendora/archive/refs/tags/v$IntendoraRelease.tar.gz`""
        }
        & powershell -NoProfile -ExecutionPolicy ByPass -File $uvInstallerFile
        if ($LASTEXITCODE -ne 0) { throw "The uv installer failed." }
    } finally {
        Remove-Item -Force -ErrorAction SilentlyContinue $uvInstallerFile
    }
    $uv = Join-Path $env:USERPROFILE '.local\bin\uv.exe'
    if (-not (Test-Path $uv)) { throw "uv did not install where expected ($uv)." }
}

Write-Host "Installing Intendora ($package) ..."
& $uv tool install --upgrade $package
if ($LASTEXITCODE -ne 0) { throw "uv tool install failed." }
& $uv tool update-shell

Write-Host 'Starting Intendora. Next time, run: intendora'
$exe = Join-Path $env:USERPROFILE '.local\bin\intendora.exe'
if (Test-Path $exe) { & $exe } else { & $uv tool run intendora }
