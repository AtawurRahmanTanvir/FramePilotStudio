$ErrorActionPreference = 'Stop'
$Phase5Relative = 'product-assets\motion-producer\tests\test_phase5_security_and_containment.py'
$WorkerRelative = 'product-assets\motion-producer\tests\test_worker_isolation.py'

# Resolve the real FramePilot project root by walking upward from this script.
# This supports ZIPs extracted into a wrapper folder such as:
# E:\FramePilot_Studio\FP_Motion_Test_Fix\repair\Apply-MotionTestFixes.ps1
$ProjectRoot = $null
$SearchCursor = Get-Item -LiteralPath $PSScriptRoot
$SearchTrace = @()
for ($depth = 0; $depth -lt 8 -and $null -ne $SearchCursor; $depth++) {
  $candidate = $SearchCursor.FullName
  $SearchTrace += $candidate
  $phaseCandidate = Join-Path $candidate $Phase5Relative
  $workerCandidate = Join-Path $candidate $WorkerRelative
  if ((Test-Path -LiteralPath $phaseCandidate -PathType Leaf) -and
      (Test-Path -LiteralPath $workerCandidate -PathType Leaf)) {
    $ProjectRoot = $candidate
    break
  }
  $SearchCursor = $SearchCursor.Parent
}
if (-not $ProjectRoot) {
  throw "Could not locate the FramePilot Studio project root. Looked in: $($SearchTrace -join '; '). Extract this patch somewhere inside E:\FramePilot_Studio, or place FP_Motion_Test_Fix directly under the project root."
}

$Phase5Path = Join-Path $ProjectRoot $Phase5Relative
$WorkerPath = Join-Path $ProjectRoot $WorkerRelative
Write-Host "Detected FramePilot project root: $ProjectRoot" -ForegroundColor Cyan

foreach ($p in @($Phase5Path, $WorkerPath)) {
  if (-not (Test-Path -LiteralPath $p -PathType Leaf)) {
    throw "Required test file not found: $p. Extract this ZIP into the FramePilot Studio project root."
  }
}

$Stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$BackupRoot = Join-Path $ProjectRoot ("backups\FP_MotionTestFix_" + $Stamp)
New-Item -ItemType Directory -Path $BackupRoot -Force | Out-Null
foreach ($relative in @($Phase5Relative, $WorkerRelative)) {
  $src = Join-Path $ProjectRoot $relative
  $dst = Join-Path $BackupRoot $relative
  New-Item -ItemType Directory -Path (Split-Path -Parent $dst) -Force | Out-Null
  Copy-Item -LiteralPath $src -Destination $dst -Force
}
[System.IO.File]::WriteAllText((Join-Path $PSScriptRoot 'last-backup.txt'), $BackupRoot, [System.Text.UTF8Encoding]::new($false))

function Write-Utf8NoBom([string]$Path, [string]$Text) {
  [System.IO.File]::WriteAllText($Path, $Text, [System.Text.UTF8Encoding]::new($false))
}

try {
  $PhaseText = [System.IO.File]::ReadAllText($Phase5Path)
  $WorkerText = [System.IO.File]::ReadAllText($WorkerPath)

  # Update the status assertion: a Job Object API probe alone is not proof that
  # the renderer worker tree is integrated and independently validated.
  $oldPhaseAssert = '        self.assertTrue(data["process_tree_containment"])'
  $newPhaseAssert = @'
        # Conservative runtime probe: Job Object creation alone does not validate
        # that the production Remotion worker tree is assigned before code executes.
        self.assertFalse(data["process_tree_containment"])
'@
  if ($PhaseText.Contains($oldPhaseAssert)) {
    $PhaseText = $PhaseText.Replace($oldPhaseAssert, $newPhaseAssert.TrimEnd())
  } elseif (-not $PhaseText.Contains('self.assertFalse(data["process_tree_containment"])')) {
    throw 'Could not locate the expected process_tree_containment assertion in the Phase 5 test.'
  }

  $oldWorkerAssert = '            self.assertTrue(data["process_tree_containment"], "Process tree containment must be supported")'
  $newWorkerAssert = @'
            # Do not promote Job Object availability to a validated renderer boundary.
            self.assertFalse(
                data["process_tree_containment"],
                "Renderer process-tree containment must remain unvalidated until the production launch path is proven."
            )
'@
  if ($WorkerText.Contains($oldWorkerAssert)) {
    $WorkerText = $WorkerText.Replace($oldWorkerAssert, $newWorkerAssert.TrimEnd())
  } elseif (-not $WorkerText.Contains('Renderer process-tree containment must remain unvalidated')) {
    throw 'Could not locate the expected process_tree_containment assertion in test_worker_isolation.py.'
  }

  # Make ActiveProcessLimit deterministic: start the helper in a blocked state,
  # assign it to the Job Object, and only then permit it to spawn descendants.
  $pattern = '(?ms)^    @unittest\.skipUnless\(sys\.platform == "win32", "Requires Windows OS"\)\r?\n    def test_job_active_process_limit_enforced\(self\):.*?(?=^    @unittest\.skipUnless\(sys\.platform == "win32", "Requires Windows OS"\)\r?\n    def test_job_cpu_rate_control)'
  $rx = [regex]::new($pattern)
  $hits = $rx.Matches($PhaseText)
  if ($hits.Count -eq 1) {
    $newMethod = @'
    @unittest.skipUnless(sys.platform == "win32", "Requires Windows OS")
    def test_job_active_process_limit_enforced(self):
        """The third process must be refused after the parent is assigned to the Job Object."""
        job = sl.WindowsJobObject(max_processes=2)
        self.assertTrue(job.create())
        proc = None

        # The helper waits on stdin. This prevents it from spawning children
        # before the test process has assigned the helper to the Job Object.
        spawn_script = (
            "import subprocess, sys\n"
            "sys.stdin.readline()\n"
            "p2 = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
            "try:\n"
            "    try:\n"
            "        p3 = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
            "    except OSError as exc:\n"
            "        print('P3_SPAWN_FAILED: winerror=%s errno=%s: %s' % (getattr(exc, 'winerror', None), exc.errno, exc), flush=True)\n"
            "    else:\n"
            "        print('P3_SPAWNED_UNEXPECTEDLY', flush=True)\n"
            "        p3.terminate()\n"
            "        p3.wait(timeout=5)\n"
            "finally:\n"
            "    p2.terminate()\n"
            "    p2.wait(timeout=5)\n"
        )
        try:
            proc = subprocess.Popen(
                [sys.executable, "-c", spawn_script],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.assertTrue(job.assign_process(int(proc._handle)))
            stdout, stderr = proc.communicate(input="GO\n", timeout=10)
            self.assertIn(
                "P3_SPAWN_FAILED",
                stdout,
                f"Process cap was not enforced. exit={proc.returncode}; stdout={stdout!r}; stderr={stderr!r}",
            )
        finally:
            job.close()
            if proc is not None and proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)


'@
    $PhaseText = $rx.Replace($PhaseText, $newMethod, 1)
  } elseif ($PhaseText -notmatch 'The third process must be refused after the parent is assigned') {
    throw "Active process limit test anchor was not unique (matches: $($hits.Count))."
  }

  if (-not $PhaseText.Contains('Process cap was not enforced. exit=')) {
    throw 'Active process limit test verification failed after patch.'
  }
  if (-not $WorkerText.Contains('Renderer process-tree containment must remain unvalidated')) {
    throw 'Worker isolation test verification failed after patch.'
  }

  Write-Utf8NoBom $Phase5Path $PhaseText
  Write-Utf8NoBom $WorkerPath $WorkerText
  Write-Host 'PASS: Security status assertions now match the conservative runtime gate.' -ForegroundColor Green
  Write-Host 'PASS: Active Process Limit test now assigns the helper before allowing child creation.' -ForegroundColor Green
  Write-Host "Backup preserved at: $BackupRoot" -ForegroundColor Green
  Write-Host 'No application runtime, projects, media, models, settings or outputs were modified.' -ForegroundColor Green
} catch {
  foreach ($relative in @($Phase5Relative, $WorkerRelative)) {
    $saved = Join-Path $BackupRoot $relative
    $target = Join-Path $ProjectRoot $relative
    if (Test-Path -LiteralPath $saved -PathType Leaf) {
      Copy-Item -LiteralPath $saved -Destination $target -Force
    }
  }
  throw
}
