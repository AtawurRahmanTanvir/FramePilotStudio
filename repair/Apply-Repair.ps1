$ErrorActionPreference = 'Stop'
$BackupRoot = $null
trap {
  Write-Host ("Repair failed: " + $_.Exception.Message) -ForegroundColor Red
  if ($BackupRoot -and (Test-Path -LiteralPath $BackupRoot -PathType Container)) {
    foreach ($relative in @(
      'src\main\main.js',
      'src\renderer\motion-studio\motion-studio.js',
      'src\renderer\motion-studio\motion-studio.css',
      'backend\motion\sandbox_launcher.py'
    )) {
      $saved = Join-Path $BackupRoot $relative
      $target = Join-Path $ProjectRoot $relative
      if (Test-Path -LiteralPath $saved -PathType Leaf) {
        New-Item -ItemType Directory -Path (Split-Path -Parent $target) -Force | Out-Null
        Copy-Item -LiteralPath $saved -Destination $target -Force
      }
    }
    Write-Host "The source files were restored from the automatic safety backup." -ForegroundColor Yellow
  }
  exit 1
}
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Required = @(
  'package.json',
  'src\main\main.js',
  'src\renderer\motion-studio\motion-studio.js',
  'src\renderer\motion-studio\motion-studio.css',
  'backend\framepilot\bridge.py',
  'backend\motion\sandbox_launcher.py'
)
foreach ($relative in $Required) {
  if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot $relative) -PathType Leaf)) {
    throw "Project root validation failed. Missing: $relative. Extract this ZIP directly into the FramePilot Studio root."
  }
}

Write-Host "[1/7] Checking whether FramePilot is still running..." -ForegroundColor Cyan
try {
  $running = Get-CimInstance Win32_Process -ErrorAction Stop |
    Where-Object {
      $_.Name -in @('FramePilot Studio.exe', 'electron.exe', 'node.exe') -and
      $_.CommandLine -and
      $_.CommandLine.IndexOf($ProjectRoot, [StringComparison]::OrdinalIgnoreCase) -ge 0
    }
  if ($running) {
    Write-Host "Close FramePilot Studio completely, then double-click this BAT again." -ForegroundColor Yellow
    $running | ForEach-Object { Write-Host ("Running: {0} (PID {1})" -f $_.Name, $_.ProcessId) }
    exit 2
  }
} catch {
  Write-Host "Process pre-check unavailable; continuing without terminating any process." -ForegroundColor Yellow
}

$Stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$BackupRoot = Join-Path $ProjectRoot ("backups\FP_OneClickRepair_" + $Stamp)
New-Item -ItemType Directory -Path $BackupRoot -Force | Out-Null
$Touched = @(
  'src\main\main.js',
  'src\renderer\motion-studio\motion-studio.js',
  'src\renderer\motion-studio\motion-studio.css',
  'backend\motion\sandbox_launcher.py'
)

Write-Host "[2/7] Creating a full backup of every file this repair may change..." -ForegroundColor Cyan
foreach ($relative in $Touched) {
  $source = Join-Path $ProjectRoot $relative
  if (Test-Path -LiteralPath $source -PathType Leaf) {
    $destination = Join-Path $BackupRoot $relative
    New-Item -ItemType Directory -Path (Split-Path -Parent $destination) -Force | Out-Null
    Copy-Item -LiteralPath $source -Destination $destination -Force
  }
}
$BackupRoot | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'last-backup.txt') -Encoding UTF8

function Replace-RegexBlock {
  param(
    [string]$Text,
    [string]$Pattern,
    [string]$Replacement,
    [string]$Label,
    [switch]$AllowAlreadyApplied
  )
  $matches = [regex]::Matches($Text, $Pattern)
  if ($matches.Count -eq 0) {
    if ($AllowAlreadyApplied) { return $Text }
    throw "Patch anchor not found for: $Label. No files were intentionally deleted."
  }
  if ($matches.Count -ne 1) {
    throw "Patch anchor is ambiguous for: $Label ($($matches.Count) matches)."
  }
  $m = $matches[0]
  return $Text.Substring(0, $m.Index) + $Replacement + $Text.Substring($m.Index + $m.Length)
}

function Write-Utf8NoBom {
  param([string]$Path, [string]$Text)
  [System.IO.File]::WriteAllText($Path, $Text, [System.Text.UTF8Encoding]::new($false))
}


function Invoke-NativeCaptured {
  param(
    [string]$FilePath,
    [string[]]$Arguments,
    [string]$WorkingDirectory,
    [string]$Label
  )
  $safe = ($Label -replace '[^A-Za-z0-9_-]', '_')
  $stdoutPath = Join-Path $BackupRoot ($safe + '.stdout.log')
  $stderrPath = Join-Path $BackupRoot ($safe + '.stderr.log')

  # All current arguments are paths or simple CLI tokens. Windows filenames
  # cannot contain a double quote, so quoting each token preserves spaces.
  $argumentLine = (@($Arguments | ForEach-Object {
    '"' + ([string]$_).Replace('"', '\"') + '"'
  }) -join ' ')

  $startInfo = New-Object System.Diagnostics.ProcessStartInfo
  $startInfo.FileName = $FilePath
  $startInfo.Arguments = $argumentLine
  $startInfo.WorkingDirectory = $WorkingDirectory
  $startInfo.UseShellExecute = $false
  $startInfo.CreateNoWindow = $true
  $startInfo.RedirectStandardOutput = $true
  $startInfo.RedirectStandardError = $true

  $process = New-Object System.Diagnostics.Process
  $process.StartInfo = $startInfo
  if (-not $process.Start()) {
    throw "Could not start native command: $FilePath ($Label)"
  }

  # Drain both pipes asynchronously to avoid a full stderr buffer deadlocking
  # a verbose Python warning or test process.
  $stdoutTask = $process.StandardOutput.ReadToEndAsync()
  $stderrTask = $process.StandardError.ReadToEndAsync()
  $process.WaitForExit()
  $stdout = $stdoutTask.GetAwaiter().GetResult()
  $stderr = $stderrTask.GetAwaiter().GetResult()
  $exitCode = $process.ExitCode
  $process.Dispose()

  [System.IO.File]::WriteAllText($stdoutPath, $stdout, [System.Text.UTF8Encoding]::new($false))
  [System.IO.File]::WriteAllText($stderrPath, $stderr, [System.Text.UTF8Encoding]::new($false))
  return [pscustomobject]@{
    ExitCode = $exitCode
    Stdout = $stdout
    Stderr = $stderr
    StdoutPath = $stdoutPath
    StderrPath = $stderrPath
  }
}

$MainPath = Join-Path $ProjectRoot 'src\main\main.js'
$MainText = [System.IO.File]::ReadAllText($MainPath)
$oldPython = "const projectPython = path.join(appRoot, '.venv', 'Scripts', 'python.exe');"
$newPython = "const projectPython = path.join(appRoot, '.build-runtime-venv', 'Scripts', 'python.exe');"
if ($MainText.Contains($oldPython)) {
  $MainText = $MainText.Replace($oldPython, $newPython)
  Write-Utf8NoBom $MainPath $MainText
  Write-Host "  Updated development Python selection to .build-runtime-venv." -ForegroundColor Green
} elseif ($MainText.Contains($newPython)) {
  Write-Host "  Audio Python path already uses .build-runtime-venv." -ForegroundColor Green
} else {
  throw "Could not safely identify the development Python selection in src\main\main.js."
}

Write-Host "[3/7] Repairing Motion Runtime Manager interaction and truthful status..." -ForegroundColor Cyan
$MotionPath = Join-Path $ProjectRoot 'src\renderer\motion-studio\motion-studio.js'
$MotionText = [System.IO.File]::ReadAllText($MotionPath)

$managePattern = '(?ms)^  async function manageRuntime\(operation\) \{\r?\n.*?^  \}\r?\n'
$newManage = @'
  let runtimeOperationInFlight = false;

  async function manageRuntime(operation) {
    if (runtimeOperationInFlight) {
      toast('A Motion runtime operation is already in progress. Wait for it to finish.', true);
      return;
    }

    runtimeOperationInFlight = true;
    const runtimeButtons = ['motion-rm-install', 'motion-rm-verify', 'motion-rm-repair', 'motion-rm-refresh']
      .map(id => $(id))
      .filter(Boolean);
    runtimeButtons.forEach(button => {
      button.disabled = true;
      button.setAttribute('aria-busy', 'true');
    });

    setRmProgress(5, `Starting runtime ${operation}…`);
    try {
      await window.framepilot.motionManageRuntime(operation);
      setRmProgress(100, `Runtime ${operation} completed. Refreshing status…`);
      await refreshDiagnostics();
      toast(`Motion runtime ${operation} completed successfully.`);
    } catch (error) {
      setRmProgress(0, error.message || `Runtime ${operation} failed.`, true);
      toast(error.message || `Runtime ${operation} failed.`, true);
      await refreshDiagnostics().catch(() => {});
    } finally {
      runtimeOperationInFlight = false;
      runtimeButtons.forEach(button => {
        button.disabled = false;
        button.removeAttribute('aria-busy');
      });
    }
  }
'@
if (-not $MotionText.Contains('let runtimeOperationInFlight = false;')) {
  $MotionText = Replace-RegexBlock $MotionText $managePattern $newManage 'runtime operation single-flight guard'
  Write-Host "  Added single-operation guard and disabled Runtime Manager buttons while busy." -ForegroundColor Green
} else {
  Write-Host "  Runtime Manager single-operation guard already exists." -ForegroundColor Green
}

$statusPattern = '(?m)^\s{6}el\.className = `motion-rm-status-badge \$\{ready \? ''ready'' : ''pending''\}`;\r?\n\s{6}el\.textContent = ready \? ''READY'' : ''NOT READY'';'
$newStatus = @'
      const securityBlocked = id === 'motion-rmr-isolation' && !ready;
      el.className = `motion-rm-status-badge ${ready ? 'ready' : securityBlocked ? 'blocked' : 'pending'}`;
      el.textContent = ready ? 'READY' : securityBlocked ? 'SECURITY BLOCKED' : 'NOT READY';
      if (securityBlocked) {
        el.title = 'Rendering remains disabled until Windows filesystem, network and process isolation are independently verified.';
      } else {
        el.removeAttribute('title');
      }
'@
if ($MotionText -match 'el\.textContent = ready \? ''READY'' : ''NOT READY'';') {
  $MotionText = Replace-RegexBlock $MotionText $statusPattern $newStatus 'security status badge wording'
  Write-Host "  Changed the unverified isolation badge to SECURITY BLOCKED without enabling it." -ForegroundColor Green
} else {
  Write-Host "  Security badge wording already updated." -ForegroundColor Green
}

$MotionText = $MotionText.Replace(
  'style="display:flex;gap:10px"',
  'style="display:flex;gap:10px;flex-wrap:wrap;justify-content:flex-end"'
)
$MotionText = $MotionText.Replace(
  'Windows Job Object process containment and filesystem isolation gate.',
  'Imported-project rendering remains blocked until Windows filesystem, network and process isolation are independently validated.'
)
$MotionText = $MotionText.Replace(
  'Fail-closed Gate',
  'Security validation pending'
)
$MotionText = $MotionText.Replace(
  'Rendering is isolated within Windows Job Objects to prevent workstation tampering.',
  'Rendering remains locked until Windows filesystem and network isolation are independently verified.'
)
$MotionText = $MotionText.Replace(
  '1. Windows Job Object Containment (Active)',
  '1. Windows Job Object (Capability Check Only — Not Enforced for Rendering)'
)
$MotionText = $MotionText.Replace(
  'FramePilot creates a dedicated Windows Job Object for the Remotion worker process tree with:',
  'The current code can create and inspect a Windows Job Object, but it is not wired into the Remotion render-worker launch path. These limits are therefore not currently enforced for imported-project rendering.'
)
$MotionText = $MotionText.Replace(
  '<li><strong>KILL_ON_JOB_CLOSE (0x2000):</strong> When the job terminates or is cancelled, Windows immediately terminates every child process (Node, Chromium, Compositor).</li>',
  '<li>Required: attach Node, Chromium, the compositor and every descendant to the job before imported code executes.</li>'
)
$MotionText = $MotionText.Replace(
  '<li><strong>Memory Limit:</strong> Virtual memory is strictly capped at 4,096 MB to prevent memory exhaustion DoS.</li>',
  '<li>Required: verify memory and CPU caps with independent Windows tests.</li>'
)
$MotionText = $MotionText.Replace(
  '<li><strong>Process Limit:</strong> A maximum of 32 concurrent processes is enforced.</li>',
  '<li>Required: prove active-process limits and full process-tree containment.</li>'
)
$MotionText = $MotionText.Replace(
  '<li><strong>UI Restrictions:</strong> The worker cannot access the clipboard, system parameters, desktop windows, or display settings.</li>',
  '<li>Required: verify cancellation and cleanup terminate all child processes without granting broad workstation access.</li>'
)

if (-not $MotionText.Contains('runtimeOperationInFlight')) {
  throw "Runtime Manager patch verification failed."
}
if (-not $MotionText.Contains('SECURITY BLOCKED')) {
  throw "Security badge patch verification failed."
}
Write-Utf8NoBom $MotionPath $MotionText

Write-Host "[4/7] Ensuring Job Object capability is not misreported as active process-tree isolation..." -ForegroundColor Cyan
$SandboxPath = Join-Path $ProjectRoot 'backend\motion\sandbox_launcher.py'
$SandboxText = [System.IO.File]::ReadAllText($SandboxPath)
$OldContainment = '            report["process_tree_containment"] = True'
$NewContainment = @'
            # Creating a Job Object only proves API availability; no renderer worker
            # has been assigned and independently verified by this capability probe.
            report["process_tree_containment"] = False
'@
if ($SandboxText.Contains($OldContainment)) {
  $SandboxText = $SandboxText.Replace($OldContainment, $NewContainment.TrimEnd())
} elseif (-not $SandboxText.Contains('report["process_tree_containment"] = False')) {
  throw "Could not safely locate the Job Object containment readiness assignment."
}

$BlockedReasonAnchor = '    # Evaluate whether full containment is validated'
$BlockedReasonInsert = @'
    # A Job Object API capability probe is not proof that the Remotion worker
    # and all descendants are assigned to the job before untrusted code runs.
    if not report["process_tree_containment"]:
        report["reasons_blocked"].append(
            "Job Object API is available, but the Remotion worker process tree is not wired and independently verified."
        )

    # Evaluate whether full containment is validated
'@
if ($SandboxText.Contains($BlockedReasonAnchor) -and -not $SandboxText.Contains('Remotion worker process tree is not wired and independently verified')) {
  $SandboxText = $SandboxText.Replace($BlockedReasonAnchor, $BlockedReasonInsert.TrimStart())
}

$ContainmentGatePattern = '(?m)^        report\["job_objects_available"\]$'
if ($SandboxText -match $ContainmentGatePattern -and $SandboxText -notmatch '(?m)^\s+and report\["process_tree_containment"\]$') {
  $SandboxText = Replace-RegexBlock $SandboxText $ContainmentGatePattern ('        report["job_objects_available"]' + "`r`n" + '        and report["process_tree_containment"]') 'fail-closed process-tree requirement'
}
if ($SandboxText -notmatch '(?m)^\s+and report\["process_tree_containment"\]$') {
  throw "Failed to add the process-tree containment requirement to render_allowed."
}
Write-Utf8NoBom $SandboxPath $SandboxText
Write-Host "  Job Object availability alone can no longer make process-tree containment look validated." -ForegroundColor Green

Write-Host "[5/7] Applying responsive Runtime Manager layout..." -ForegroundColor Cyan
$CssPath = Join-Path $ProjectRoot 'src\renderer\motion-studio\motion-studio.css'
$CssText = [System.IO.File]::ReadAllText($CssPath)
$Responsive = @'

/* FramePilot repair pack: responsive runtime manager rows and controls. */
@media (max-width: 760px) {
  .motion-rm-row-large {
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 10px 12px;
    padding: 14px;
  }
  .motion-rm-row-large > div:last-child {
    grid-column: 1 / -1;
  }
}
@media (max-width: 480px) {
  .motion-rm-row-large {
    grid-template-columns: minmax(0, 1fr);
  }
  .motion-rm-row-large > .motion-rm-status-badge {
    justify-self: start;
  }
}
'@
if (-not $CssText.Contains('FramePilot repair pack: responsive runtime manager rows')) {
  $CssText += $Responsive
  Write-Utf8NoBom $CssPath $CssText
  Write-Host "  Added narrow-window layout rules for Runtime Component Status." -ForegroundColor Green
} else {
  Write-Host "  Responsive Runtime Manager CSS already exists." -ForegroundColor Green
}

Write-Host "[6/7] Running source syntax checks and automated tests..." -ForegroundColor Cyan
$Report = New-Object System.Collections.Generic.List[string]
$Report.Add("FramePilot Studio one-click repair report")
$Report.Add("Date: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')")
$Report.Add("Project: $ProjectRoot")
$Report.Add("Backup: $BackupRoot")
$Report.Add("Native command stderr is captured separately; warnings do not abort repair.")
$Report.Add("")

$Node = Get-Command node.exe -ErrorAction SilentlyContinue
if (-not $Node) { $Node = Get-Command node -ErrorAction SilentlyContinue }
if ($Node) {
  foreach ($relative in @('src\main\main.js','src\renderer\motion-studio\motion-studio.js')) {
    $nodeCheck = Invoke-NativeCaptured -FilePath $Node.Source `
      -Arguments @('--check', (Join-Path $ProjectRoot $relative)) `
      -WorkingDirectory $ProjectRoot -Label ("node-check-" + [IO.Path]::GetFileName($relative))
    if ($nodeCheck.ExitCode -ne 0) {
      $Report.Add("FAIL: node --check $relative (exit $($nodeCheck.ExitCode)); stderr: $($nodeCheck.StderrPath)")
      throw "Node syntax check failed for $relative. Exit code: $($nodeCheck.ExitCode)."
    }
    $Report.Add("PASS: node --check $relative")
    if ($nodeCheck.Stderr.Trim()) { $Report.Add("Node warning/info: $($nodeCheck.Stderr.Trim())") }
  }
} else {
  $Report.Add("NOT RUN: Node.js is not installed or not on PATH.")
}

$Python = @(
  (Join-Path $ProjectRoot '.build-runtime-venv\Scripts\python.exe'),
  (Join-Path $ProjectRoot '.venv\Scripts\python.exe')
) | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
if (-not $Python) {
  $PythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
  if ($PythonCommand) { $Python = $PythonCommand.Source }
}

if ($Python) {
  $compile = Invoke-NativeCaptured -FilePath $Python `
    -Arguments @('-m','py_compile',
      (Join-Path $ProjectRoot 'backend\framepilot\bridge.py'),
      (Join-Path $ProjectRoot 'backend\motion\sandbox_launcher.py')) `
    -WorkingDirectory $ProjectRoot -Label 'python-compile'
  if ($compile.ExitCode -eq 0) {
    $Report.Add('PASS: Python backend compile check')
    if ($compile.Stderr.Trim()) { $Report.Add("Python compile warning: $($compile.Stderr.Trim())") }
  } else {
    $Report.Add("FAIL: Python backend compile check (exit $($compile.ExitCode)); stderr: $($compile.StderrPath)")
    throw "Python backend compile check failed. Exit code: $($compile.ExitCode)."
  }

  $runtime = Invoke-NativeCaptured -FilePath $Python `
    -Arguments @((Join-Path $ProjectRoot 'backend\framepilot\bridge.py'),'runtime-info') `
    -WorkingDirectory $ProjectRoot -Label 'audio-runtime-info'
  $RuntimeLines = @($runtime.Stdout -split "\r?\n" | Where-Object { $_.Trim() })
  $RuntimeJson = $RuntimeLines | Where-Object { $_ -match '^\s*\{"event"\s*:' } | Select-Object -Last 1
  if ($runtime.Stderr.Trim()) {
    $Report.Add("Audio runtime stderr/warnings captured (not treated as failure): $($runtime.StderrPath)")
    $runtime.Stderr.Trim() -split "\r?\n" | Select-Object -Last 8 | ForEach-Object { $Report.Add("WARNING: $_") }
  }
  if ($runtime.ExitCode -ne 0) {
    $Report.Add("NOT VERIFIED: runtime-info exited with code $($runtime.ExitCode). See $($runtime.StderrPath)")
  } elseif ($RuntimeJson) {
    try {
      $Parsed = $RuntimeJson | ConvertFrom-Json
      if ($Parsed.runtime.audio_engine_ready -eq $true) {
        $Report.Add('PASS: Audio Engine runtime-info reports READY.')
      } else {
        $Report.Add("BLOCKED: Audio Engine not ready. Missing: $($Parsed.runtime.missing_components -join '; ')")
      }
    } catch {
      $Report.Add("NOT VERIFIED: Could not parse runtime-info JSON: $($_.Exception.Message)")
    }
  } else {
    $Report.Add('NOT VERIFIED: runtime-info did not return a JSON result line.')
    $RuntimeLines | Select-Object -Last 20 | ForEach-Object { $Report.Add($_) }
  }

  $coreLog = Join-Path $BackupRoot 'core-python-tests.log'
  $core = Invoke-NativeCaptured -FilePath $Python `
    -Arguments @('-m','unittest','discover','-s',(Join-Path $ProjectRoot 'tests'),'-p','test_*.py','-v') `
    -WorkingDirectory $ProjectRoot -Label 'core-python-tests'
  $coreCombined = ($core.Stdout + [Environment]::NewLine + $core.Stderr).Trim()
  [System.IO.File]::WriteAllText($coreLog, $coreCombined, [System.Text.UTF8Encoding]::new($false))
  if ($core.ExitCode -eq 0) { $Report.Add('PASS: Core Python unittest suite') }
  else { $Report.Add("FAIL: Core Python unittest suite (exit $($core.ExitCode)). Log: $coreLog") }

  $MotionTests = Join-Path $ProjectRoot 'product-assets\motion-producer\tests'
  if (Test-Path -LiteralPath $MotionTests -PathType Container) {
    $motionLog = Join-Path $BackupRoot 'motion-security-tests.log'
    $motion = Invoke-NativeCaptured -FilePath $Python `
      -Arguments @('-m','unittest','discover','-s',$MotionTests,'-p','test_*.py','-v') `
      -WorkingDirectory $ProjectRoot -Label 'motion-security-tests'
    $motionCombined = ($motion.Stdout + [Environment]::NewLine + $motion.Stderr).Trim()
    [System.IO.File]::WriteAllText($motionLog, $motionCombined, [System.Text.UTF8Encoding]::new($false))
    if ($motion.ExitCode -eq 0) { $Report.Add('PASS: Motion Producer test suite') }
    else { $Report.Add("FAIL: Motion Producer test suite (exit $($motion.ExitCode)). Log: $motionLog") }
  }
} else {
  $Report.Add('NOT RUN: No project Python interpreter was found.')
}

$Report.Add("")
$Report.Add("IMPORTANT SECURITY STATUS:")
$Report.Add("Motion imported-project rendering remains intentionally BLOCKED.")
$Report.Add("Do not change worker-policy.json or its template to validated.")
$Report.Add("Windows project-only filesystem isolation and outbound network denial still require implementation and independent adversarial testing.")
$Report.Add("This repair pack does not claim a production-ready Remotion renderer.")
$ReportPath = Join-Path $BackupRoot 'REPAIR_REPORT.txt'
$Report | Set-Content -LiteralPath $ReportPath -Encoding UTF8
Write-Host "[7/7] Repair sequence finished. Report: $ReportPath" -ForegroundColor Green
Write-Host "Backup preserved at: $BackupRoot" -ForegroundColor Green
Write-Host "No user projects, media, settings, runtime models or outputs were deleted." -ForegroundColor Green
