$ErrorActionPreference = 'Stop'
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Pointer = Join-Path $PSScriptRoot 'last-backup.txt'
if (-not (Test-Path -LiteralPath $Pointer -PathType Leaf)) {
  throw 'No repair backup pointer exists. Nothing was restored.'
}
$BackupRoot = (Get-Content -LiteralPath $Pointer -Raw).Trim()
if (-not (Test-Path -LiteralPath $BackupRoot -PathType Container)) {
  throw "Repair backup folder not found: $BackupRoot"
}
$RelativeFiles = @(
  'src\main\main.js',
  'src\renderer\motion-studio\motion-studio.js',
  'src\renderer\motion-studio\motion-studio.css',
  'backend\motion\sandbox_launcher.py'
)
foreach ($relative in $RelativeFiles) {
  $saved = Join-Path $BackupRoot $relative
  $target = Join-Path $ProjectRoot $relative
  if (Test-Path -LiteralPath $saved -PathType Leaf) {
    New-Item -ItemType Directory -Path (Split-Path -Parent $target) -Force | Out-Null
    Copy-Item -LiteralPath $saved -Destination $target -Force
    Write-Host "Restored: $relative" -ForegroundColor Green
  }
}
Write-Host "Rollback complete. Original backup retained at: $BackupRoot" -ForegroundColor Green
