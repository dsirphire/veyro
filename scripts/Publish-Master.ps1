param([Parameter(Mandatory=$true)][string]$Csv,[Parameter(Mandatory=$true)][string]$DriveFolder)
$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $Csv -PathType Leaf)) { throw 'CSV not found' }
if (-not (Test-Path -LiteralPath $DriveFolder -PathType Container)) { throw 'Drive folder not found' }
$root = Split-Path -Parent $PSScriptRoot
& python (Join-Path $root 'publisher.py') $Csv (Join-Path $DriveFolder 'master.enc')
if ($LASTEXITCODE -ne 0) { throw 'Publishing failed' }
