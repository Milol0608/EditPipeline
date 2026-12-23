# Sets up EditPipeline on Windows. Safe to run again.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

function Update-SessionPath {
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + $env:Path
}

function Install-Tool($Command, $Package) {
    if (Get-Command $Command -ErrorAction SilentlyContinue) { Write-Output "$Command is already installed"; return }
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw "$Command is missing and winget isn't available. Install $Command by hand, then run this again." }
    Write-Output "Installing $Command"
    winget install --id $Package --exact --source winget --accept-source-agreements --accept-package-agreements
    Update-SessionPath
    if (-not (Get-Command $Command -ErrorAction SilentlyContinue)) { throw "$Command was installed but isn't visible yet. Restart the app and run this again." }
}

Install-Tool 'uv' 'astral-sh.uv'
Install-Tool 'ffmpeg' 'Gyan.FFmpeg'
uv sync --all-extras
if ($LASTEXITCODE -ne 0) { throw 'Installing the Python packages failed.' }
uv run vp doctor
exit $LASTEXITCODE
