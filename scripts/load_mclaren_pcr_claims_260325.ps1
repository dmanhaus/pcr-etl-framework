param(
    [string]$RepoRoot = "C:\PCR\repos\pcr-etl-framework",
    [string]$PythonExe,
    [string]$DatabaseName = "McLaren"
)

$ErrorActionPreference = "Stop"

& (Join-Path $RepoRoot "scripts\run_single_raw_file_pipeline.ps1") `
    -RepoRoot $RepoRoot `
    -PythonExe $PythonExe `
    -DatabaseName $DatabaseName `
    -PipelineName "PCR_CLAIMS_260325" `
    -ConfigPath "config\ad_hoc_raw_load_mclaren_pcr_claims_260325.json"
