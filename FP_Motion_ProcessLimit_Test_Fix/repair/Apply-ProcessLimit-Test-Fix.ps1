$ErrorActionPreference = "Stop"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

function Find-ProjectRoot {
    $candidate = Get-Item -LiteralPath $scriptDir
    while ($null -ne $candidate) {
        $testFile = Join-Path $candidate.FullName "product-assets\motion-producer\tests\test_phase5_security_and_containment.py"
        $launcher = Join-Path $candidate.FullName "backend\motion\sandbox_launcher.py"
        if ((Test-Path -LiteralPath $testFile -PathType Leaf) -and (Test-Path -LiteralPath $launcher -PathType Leaf)) {
            return $candidate.FullName
        }
        $candidate = $candidate.Parent
    }
    throw "Could not locate FramePilot Studio project root above $scriptDir."
}

$root = Find-ProjectRoot
$target = Join-Path $root "product-assets\motion-producer\tests\test_phase5_security_and_containment.py"
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$backupDir = Join-Path $root "backups\FP_MotionProcessLimitFix_$stamp"
New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
Copy-Item -LiteralPath $target -Destination (Join-Path $backupDir "test_phase5_security_and_containment.py") -Force

$source = [System.IO.File]::ReadAllText($target)
$pattern = '(?s)    @unittest\.skipUnless\(sys\.platform == "win32", "Requires Windows OS"\)\r?\n    def test_job_active_process_limit_enforced\(self\):.*?(?=\r?\n    @unittest\.skipUnless\(sys\.platform == "win32", "Requires Windows OS"\)\r?\n    def test_job_cpu_rate_control\(self\):)'
$replacement = @'
    @unittest.skipUnless(sys.platform == "win32", "Requires Windows OS")
    def test_job_active_process_limit_enforced(self):
        """The OS must reject a third process when the Job Object limit is two."""
        job = sl.WindowsJobObject(max_processes=2)
        self.assertTrue(job.create())

        with tempfile.TemporaryDirectory() as temp_dir:
            start_file = Path(temp_dir) / "start-child-spawn.txt"
            parent_script = (
                "import os, subprocess, sys, time\n"
                f"start_file = {str(start_file)!r}\n"
                "while not os.path.exists(start_file): time.sleep(0.01)\n"
                "p2 = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
                "try:\n"
                "    p3 = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
                "    print('P3_SPAWNED_UNEXPECTEDLY', flush=True)\n"
                "    p3.terminate()\n"
                "except OSError as exc:\n"
                "    if getattr(exc, 'winerror', None) == 1816:\n"
                "        print(f'P3_SPAWN_FAILED: WinError 1816: {exc}', flush=True)\n"
                "    else:\n"
                "        print(f'P3_SPAWN_ERROR_UNEXPECTED: {exc!r}', flush=True)\n"
                "finally:\n"
                "    p2.terminate()\n"
                "    p2.wait(timeout=5)\n"
            )
            proc = subprocess.Popen(
                [sys.executable, "-c", parent_script],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                self.assertTrue(
                    job.assign_process(int(proc._handle)),
                    "Failed to assign process to Job Object before child creation.",
                )
                start_file.write_text("go", encoding="utf-8")
                stdout, stderr = proc.communicate(timeout=15)
                self.assertEqual(
                    proc.returncode, 0,
                    f"Helper process failed. exit={proc.returncode}; stdout={stdout!r}; stderr={stderr!r}",
                )
                self.assertIn(
                    "P3_SPAWN_FAILED: WinError 1816",
                    stdout,
                    f"Active process quota was not confirmed. stdout={stdout!r}; stderr={stderr!r}",
                )
                self.assertNotIn("P3_SPAWNED_UNEXPECTEDLY", stdout)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)
                job.close()
'@
$newSource = [regex]::Replace($source, $pattern, $replacement, 1)
if ($newSource -eq $source) {
    throw "Could not locate the exact Active Process Limit test block. No source change was made."
}
[System.IO.File]::WriteAllText($target, $newSource, [System.Text.UTF8Encoding]::new($false))

# Verify the patched test file parses without importing/running Windows-only tests.
$python = Join-Path $root ".build-runtime-venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    $python = "python"
}
$compile = Start-Process -FilePath $python -ArgumentList @("-m","py_compile",$target) -Wait -PassThru -NoNewWindow
if ($compile.ExitCode -ne 0) {
    Copy-Item -LiteralPath (Join-Path $backupDir "test_phase5_security_and_containment.py") -Destination $target -Force
    throw "Python syntax check failed; original test file restored from $backupDir."
}
Write-Host ""
Write-Host "PASS: Active Process Limit test updated and Python syntax check passed."
Write-Host "Project: $root"
Write-Host "Backup:  $backupDir"
Write-Host "Security launcher and worker policy were not modified."
