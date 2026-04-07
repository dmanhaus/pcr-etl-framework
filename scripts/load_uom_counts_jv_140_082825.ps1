param(
    [string]$RepoRoot = "C:\PCR\repos\pcr-etl-framework",
    [string]$PythonExe,
    [string]$DatabaseName = "UofM_Sparrow"
)

$ErrorActionPreference = "Stop"

& (Join-Path $RepoRoot "scripts\run_single_raw_file_pipeline.ps1") `
    -RepoRoot $RepoRoot `
    -PythonExe $PythonExe `
    -DatabaseName $DatabaseName `
    -PipelineName "UOM_2025_COUNTS_JV_140_082825" `
    -ConfigPath "config\ad_hoc_raw_load_uom_counts_jv_140_082825.json"
