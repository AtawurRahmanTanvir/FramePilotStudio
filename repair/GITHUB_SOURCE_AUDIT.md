# FramePilot Studio — GitHub Source Audit (2026-11-07)

Repository: https://github.com/AtawurRahmanTanvir/FramePilotStudio
Branch: main
Reviewed commit: `a3bf8d88c99f8607bf7db210d7f5c643ab838895`

## Confirmed findings
- `src/main/main.js` now selects `.build-runtime-venv\Scripts\python.exe` for the development Audio backend. The previous Python-path bug is corrected in the reviewed main branch.
- Direct `bridge.py runtime-info` output supplied by the user returned `audio_engine_ready: true` and `missing_components: []`; torchcodec emitted a warning but did not prevent readiness.
- Motion Runtime Manager front-end had no single-flight guard and did not disable Install/Verify/Repair/Refresh buttons while an operation was active. This can cause repeated IPC calls and the visible `A Motion runtime operation is already running` error.
- Runtime Component Status labelled the isolation gate generically as NOT READY and its security details presented Job Object containment as Active, despite repository security audits saying the Job Object launcher is not wired into the Remotion worker and file/network restrictions are not implemented.
- The isolation probe marked process-tree containment true when only a Job Object handle had been created. The repair makes this check remain false until worker assignment is wired and independently verified, and includes that requirement in the fail-closed decision.
- The repair overlay changes the UI to clearly show `SECURITY BLOCKED`, adds one-operation-at-a-time UI behavior, fixes responsive Runtime Manager rows, and corrects the explanatory copy.

## Still blocked / not certified
- Motion rendering must remain disabled. Repository `SECURITY_ARCHITECTURE.md` and `MOTION_SECURITY_AUDIT.md` explicitly state that filesystem boundary, outbound network denial and independent Windows adversarial verification are not complete.
- The Worker Isolation policy template must remain `not-validated`.
- The old local test run reported a failure in `test_job_active_process_limit_enforced`; the exact Windows test result must be confirmed by the one-click validation log on the target PC.
- No real Filmora WFP regression, clean-machine install/uninstall test, offline-after-install test, long-form render test or visual QA can be performed from the GitHub source connector.
- A full production release cannot honestly be certified until the security boundary and the listed Windows tests pass.

## Safe repair policy
- Files changed by BAT are backed up before modification.
- No user media, Filmora projects, Motion Projects, settings, runtime models, `node_modules`, or release outputs are deleted.
- A rollback BAT restores the last backed-up source files.

## Repair-pack script correction
The first BAT run confirmed a PowerShell native-stderr handling issue: a pyannote UserWarning emitted during Audio runtime-info was promoted to a terminating PowerShell error under `$ErrorActionPreference = 'Stop'`, causing the safety rollback. The updated repair script runs native commands through `System.Diagnostics.Process`, captures stdout/stderr independently, and judges success from the native process exit code. Warning output is retained in the backup logs and does not itself trigger rollback.
