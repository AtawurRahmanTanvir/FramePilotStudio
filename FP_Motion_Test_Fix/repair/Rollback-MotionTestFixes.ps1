$ErrorActionPreference = 'Stop'
$Phase5Relative = 'product-assets\motion-producer\tests\test_phase5_security_and_containment.py'
$WorkerRelative = 'product-assets\motion-producer\tests\test_worker_isolation.py'
$ProjectRoot = $null
$SearchCursor = Get-Item -LiteralPath $PSScriptRoot
$SearchTrace = @()
for ($depth = 0; $depth -lt 8 -and $null -ne $SearchCursor; $depth++) {
  $candidate = $SearchCursor.FullName
  $SearchTrace += $candidate
  if ((Test-Path -LiteralPath (Join-Path $candidate $Phase5Relative) -PathType Leaf) -and
      (Test-Path -LiteralPath (Join-Path $candidate $WorkerRelative) -PathType Leaf)) {
    $ProjectRoot = $candidate
    break
  }
  $SearchCursor = $SearchCursor.Parent
}
if (-not $ProjectRoot) {
  throw "Could not locate the FramePilot Studio project root. Looked in: $($SearchTrace -join '; ')."
}
Write-Host "Detected FramePilot project root: $ProjectRoot" -ForegroundColor Cyan
$BackupPointer = Join-Path $PSScriptRoot 'last-backup.txt'
if (-not (Test-Path -LiteralPath $BackupPointer -PathType Leaf)) {
  throw 'No Motion Test Fix backup pointer found. Nothing was changed.'
}
$BackupRoot = [System.IO.File]::ReadAllText($BackupPointer).Trim()
if (-not (Test-Path -LiteralPath $BackupRoot -PathType Container)) {
  throw "Backup folder is missing: $BackupRoot"
}
foreach ($relative in @($Phase5Relative, $WorkerRelative)) {
  $saved = Join-Path $BackupRoot $relative
  $target = Join-Path $ProjectRoot $relative
  if (-not (Test-Path -LiteralPath $saved -PathType Leaf)) {
    throw "Rollback source missing: $saved"
  }
  Copy-Item -LiteralPath $saved -Destination $target -Force
}
Write-Host "PASS: Original test files restored from $BackupRoot" -ForegroundColor Green
Write-Host 'Production runtime files were never changed by this patch.' -ForegroundColor Green
