#!/usr/bin/env python3
"""Install or restore the minimal, native-style Paper Highlight workspace."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

FILES = (
    "src/renderer/index.html",
    "src/renderer/paper-highlight/paper-highlight.js",
    "src/renderer/paper-highlight/paper-highlight.css",
)
REQUIRED_ROOT = (
    "package.json",
    "src/renderer/index.html",
    "src/renderer/app.js",
    "src/main/paper-animation-service.js",
    "src/renderer/paper-highlight/paper-highlight.js",
    "src/renderer/paper-highlight/paper-highlight.css",
)
REQUIRED_IDS = (
    "page-paper-highlight",
    "paper-highlight-keyword",
    "paper-highlight-format",
    "paper-highlight-sound",
    "paper-highlight-output-path",
    "paper-highlight-output-folder",
    "paper-highlight-generate",
    "paper-highlight-cancel",
    "paper-highlight-status",
    "paper-highlight-progress",
    "paper-highlight-progress-label",
    "paper-highlight-progress-number",
    "paper-highlight-progress-fill",
    "paper-highlight-results-panel",
    "paper-highlight-results-title",
    "paper-highlight-results-folder",
    "paper-highlight-results",
    "paper-highlight-open-latest",
)
BACKUP_BASE = Path("backups") / "PaperHighlightSimpleUI"


class UpdateError(Exception):
    pass


def say(message: str) -> None:
    print(message, flush=True)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".{os.getpid()}.tmp")
    temporary.write_bytes(payload)
    os.replace(temporary, path)


def resolve_root(value: str) -> Path:
    root = Path(value).expanduser().resolve()
    if not root.is_dir():
        raise UpdateError(f"Project root does not exist: {root}")

    missing = [name for name in REQUIRED_ROOT if not (root / name).is_file()]
    if missing:
        raise UpdateError(
            "This is not the installed FramePilot Paper Highlight project, or its files are incomplete. Missing: "
            + ", ".join(missing)
        )

    try:
        package = json.loads((root / "package.json").read_text(encoding="utf-8-sig"))
    except Exception as exc:
        raise UpdateError(f"Could not read package.json: {exc}") from exc
    if not isinstance(package, dict) or not isinstance(package.get("build", {}), dict):
        raise UpdateError("package.json is not a valid FramePilot project configuration.")

    app_js = (root / "src/renderer/app.js").read_text(encoding="utf-8-sig")
    if "paper-highlight" not in app_js or "Paper Highlight Studio" not in app_js:
        raise UpdateError("Paper Highlight navigation is not registered. Install the Paper Highlight feature first.")

    service = (root / "src/main/paper-animation-service.js").read_text(encoding="utf-8-sig")
    if "paperAnimationGenerate" not in service and "paper-animation" not in service.lower():
        raise UpdateError("PaperAnimation main-process service does not match the expected integration.")
    return root


def prepare_changes(root: Path, patch_root: Path) -> dict[str, bytes]:
    template_path = patch_root / "templates/paper-highlight-section.html"
    js_path = patch_root / "src/renderer/paper-highlight/paper-highlight.js"
    css_path = patch_root / "src/renderer/paper-highlight/paper-highlight.css"
    for source in (template_path, js_path, css_path):
        if not source.is_file():
            raise UpdateError(f"Update package is incomplete. Missing: {source}")

    index_path = root / "src/renderer/index.html"
    index = index_path.read_text(encoding="utf-8-sig")
    if index.count('id="page-paper-highlight"') != 1:
        raise UpdateError("Expected exactly one Paper Highlight page in index.html. No changes have been made.")
    if index.count('id="page-activity"') != 1:
        raise UpdateError("Could not locate the Activity & QA page boundary. No changes have been made.")
    if 'href="./paper-highlight/paper-highlight.css"' not in index:
        raise UpdateError("Paper Highlight stylesheet link is missing from index.html. No changes have been made.")
    if 'src="./paper-highlight/paper-highlight.js"' not in index:
        raise UpdateError("Paper Highlight script link is missing from index.html. No changes have been made.")

    template = template_path.read_text(encoding="utf-8-sig").rstrip() + "\n"
    pattern = re.compile(
        r'(?ms)^[ \t]*<section\s+class="page(?:\s+[^"]*)?"\s+id="page-paper-highlight">.*?'
        r'(?=^[ \t]*<section\s+class="page(?:\s+[^"]*)?"\s+id="page-activity">)'
    )
    updated_index, count = pattern.subn(lambda _match: template, index, count=1)
    if count != 1:
        raise UpdateError("Could not safely replace the Paper Highlight page section. No changes have been made.")

    missing_ids = [element_id for element_id in REQUIRED_IDS if f'id="{element_id}"' not in updated_index]
    if missing_ids:
        raise UpdateError("Simple UI template is missing integration IDs: " + ", ".join(missing_ids))

    js_payload = js_path.read_bytes()
    js_text = js_payload.decode("utf-8-sig")
    required_calls = (
        "paperAnimationInfo",
        "paperAnimationChooseOutput",
        "paperAnimationGenerate",
        "paperAnimationCancel",
        "onPaperAnimationEvent",
        "copyPath",
        "paperAnimationOpenFolder",
    )
    missing_calls = [name for name in required_calls if name not in js_text]
    if missing_calls:
        raise UpdateError("Simple UI script is missing FramePilot IPC calls: " + ", ".join(missing_calls))

    return {
        FILES[0]: updated_index.encode("utf-8"),
        FILES[1]: js_payload,
        FILES[2]: css_path.read_bytes(),
    }


def check_js(path: Path) -> None:
    node = shutil.which("node")
    if not node:
        say("Node.js was not found on PATH; JavaScript syntax check skipped.")
        return
    result = subprocess.run(
        [node, "--check", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode:
        raise UpdateError("JavaScript syntax check failed:\n" + (result.stderr or result.stdout).strip())


def install(root: Path, patch_root: Path) -> None:
    # Complete all structural checks before making the backup directory or touching the app.
    changes = prepare_changes(root, patch_root)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_dir = root / BACKUP_BASE / stamp
    original_dir = backup_dir / "original"
    original_dir.mkdir(parents=True, exist_ok=False)

    say(f"Project root: {root}")
    say(f"Timestamped backup: {backup_dir}")
    say("\n[1/3] Backing up the three Paper Highlight UI files")
    manifest = {"created_at": datetime.now().isoformat(timespec="seconds"), "files": []}
    for relative in FILES:
        source = root / relative
        target = original_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        manifest["files"].append({"path": relative, "sha256": sha256(target)})
    (backup_dir / "ui-backup.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    say("[2/3] Applying the simplified FramePilot-native workspace")
    try:
        for relative, payload in changes.items():
            atomic_write(root / relative, payload)

        say("[3/3] Verifying updated HTML, JavaScript and CSS")
        for relative in FILES:
            if not (root / relative).is_file():
                raise UpdateError(f"Post-update file is missing: {relative}")

        new_index = (root / FILES[0]).read_text(encoding="utf-8")
        new_js = (root / FILES[1]).read_text(encoding="utf-8")
        new_css = (root / FILES[2]).read_text(encoding="utf-8")
        if new_index.count('id="page-paper-highlight"') != 1:
            raise UpdateError("Post-update page count verification failed.")
        if "ph-stage-panel" in new_index or "ph-sequence-panel" in new_index or "ph-output-panel" in new_index:
            raise UpdateError("Old preview/sequence/inspector markup remains in the new page.")
        if "paper-highlight-stage-video" in new_js or "paper-highlight-preview" in new_js:
            raise UpdateError("Old preview behavior remains in the new renderer script.")
        if ".paper-highlight-workspace" not in new_css or ".ph-keyword-input" not in new_css:
            raise UpdateError("Simple UI stylesheet verification failed.")
        check_js(root / FILES[1])
        (root / BACKUP_BASE / "LATEST.txt").write_text(stamp + "\n", encoding="utf-8")
    except Exception:
        say("Update failed. Restoring the three UI files from the timestamped backup…")
        for relative in FILES:
            backup = original_dir / relative
            if backup.is_file():
                atomic_write(root / relative, backup.read_bytes())
        raise

    say("\nPAPER HIGHLIGHT SIMPLE UI UPDATE COMPLETED.")
    say("Updated only: src/renderer/index.html, Paper Highlight JS and Paper Highlight CSS.")
    say("Unchanged: renderer engine, renderer service, Electron IPC, package.json, other workspaces and project media.")
    say(f"Backup: {backup_dir}")
    say("Close and reopen FramePilot Studio to load the simplified page.")


def restore(root: Path) -> None:
    latest_file = root / BACKUP_BASE / "LATEST.txt"
    if not latest_file.is_file():
        raise UpdateError("No Simple UI backup pointer found. Nothing was restored.")
    stamp = latest_file.read_text(encoding="utf-8-sig").strip()
    if not re.fullmatch(r"\d{8}_\d{6}_\d{6}", stamp):
        raise UpdateError("The Simple UI backup pointer is invalid. No changes were made.")

    backup_dir = root / BACKUP_BASE / stamp
    manifest_path = backup_dir / "ui-backup.json"
    if not manifest_path.is_file():
        raise UpdateError(f"Backup manifest is missing: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = manifest.get("files", [])
    if {item.get("path") for item in entries} != set(FILES):
        raise UpdateError("Backup manifest does not contain the expected UI files. No changes were made.")

    for item in entries:
        source = backup_dir / "original" / item["path"]
        if not source.is_file() or sha256(source) != item["sha256"]:
            raise UpdateError(f"Backup integrity check failed for {item['path']}. No source files were changed.")

    safety_dir = root / BACKUP_BASE / f"before_restore_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}" / "current"
    for relative in FILES:
        current = root / relative
        if current.is_file():
            destination = safety_dir / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(current, destination)
    for item in entries:
        relative = item["path"]
        atomic_write(root / relative, (backup_dir / "original" / relative).read_bytes())

    say(f"Simple Paper Highlight UI restored from: {backup_dir}")
    say(f"Current UI safety copy: {safety_dir.parent}")
    say("The renderer engine and other FramePilot workspaces were not changed.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Install or restore the simple FramePilot Paper Highlight UI.")
    parser.add_argument("--root", required=True)
    parser.add_argument("--patch-root")
    parser.add_argument("--restore", action="store_true")
    args = parser.parse_args()
    try:
        root = resolve_root(args.root)
        if args.restore:
            restore(root)
        elif args.patch_root:
            install(root, Path(args.patch_root).resolve())
        else:
            raise UpdateError("--patch-root is required for installation.")
        return 0
    except Exception as exc:
        say(f"\nUPDATE FAILED: {exc}")
        say("No success is reported. Check the error and backup path before retrying.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
