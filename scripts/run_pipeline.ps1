$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

python "$PSScriptRoot\01_extract_ena_2023.py" --project-root "$root"
python "$PSScriptRoot\02_load_csvs_to_sqlite.py" --project-root "$root"
python "$PSScriptRoot\03_build_summaries.py" --project-root "$root"

Write-Host "ENA pipeline completed"
