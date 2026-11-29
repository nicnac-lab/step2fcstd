# Install step2fcstd on Windows with Miniforge (conda-forge FreeCAD 1.1.3).
# Usage (PowerShell, from the repository root):
#   powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1 [-EnvName fc] [-Miniforge "$env:USERPROFILE\miniforge3"]
# Not tested on Windows by the author of this script (written on Linux); the code it installs is OS-neutral.
param(
    [string]$EnvName = "fc",
    [string]$Miniforge = "$env:USERPROFILE\miniforge3",
    [string]$FreeCADVersion = "1.1.3"
)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot

$Conda = Join-Path $Miniforge "Scripts\conda.exe"
if (-not (Test-Path $Conda)) {
    Write-Host "Miniforge not found at $Miniforge - downloading the installer..."
    $Installer = Join-Path $env:TEMP "Miniforge3-Windows-x86_64.exe"
    Invoke-WebRequest -Uri "https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Windows-x86_64.exe" -OutFile $Installer
    Start-Process -FilePath $Installer -ArgumentList "/InstallationType=JustMe", "/RegisterPython=0", "/S", "/D=$Miniforge" -Wait
    if (-not (Test-Path $Conda)) { throw "Miniforge installation failed (no $Conda)" }
}

$EnvDir = Join-Path $Miniforge "envs\$EnvName"
if (-not (Test-Path $EnvDir)) {
    Write-Host "Creating conda env '$EnvName' with freecad=$FreeCADVersion (this takes a while)..."
    & $Conda create -y -n $EnvName -c conda-forge "freecad=$FreeCADVersion" pip pytest
    if ($LASTEXITCODE -ne 0) { throw "conda create failed" }
} else {
    Write-Host "Using existing env $EnvDir"
}

$Py = Join-Path $EnvDir "python.exe"
Write-Host "Installing step2fcstd (editable) into $EnvDir ..."
& $Py -m pip install -e $Repo
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

# FreeCAD.pyd lives in <env>\Library\bin on conda-forge Windows; step2fcstd finds it there itself,
# FREECAD_LIB can override.
& $Py -c "import step2fcstd.fc as f; print('FreeCAD', f.version_string(), 'found')"
if ($LASTEXITCODE -ne 0) { throw "FreeCAD could not be imported from $EnvDir - set FREECAD_LIB to the folder containing FreeCAD.pyd" }
& (Join-Path $EnvDir "Scripts\step2fcstd.exe") --version
Write-Host ""
Write-Host "Done. Use:  $EnvDir\Scripts\step2fcstd.exe part.stp -o part.FCStd"
Write-Host "      or:   conda activate $EnvName ; step2fcstd part.stp -o part.FCStd"
