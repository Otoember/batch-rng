$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$project = Split-Path -Parent $PSScriptRoot
$build = Join-Path ([System.IO.Path]::GetTempPath()) "batch_rng_build"
python -m PyInstaller --noconfirm --clean --onefile --windowed --name "随机数生成器" --icon "$PSScriptRoot\app.ico" --distpath $project --specpath $build --workpath $build --exclude-module numpy --exclude-module PIL --exclude-module PyQt5 --exclude-module tkinter --exclude-module PyQt6 --exclude-module matplotlib app.py
if ($LASTEXITCODE -ne 0) { throw "Build failed" }
