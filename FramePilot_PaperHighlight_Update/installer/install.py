#!/usr/bin/env python3
"""Safely install the Paper Highlight workspace into FramePilot Studio."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

FEATURE_VERSION = "1.0.1"
REQUIRED_FILES = [
    "package.json",
    "src/main/main.js",
    "src/preload/preload.js",
    "src/renderer/index.html",
    "src/renderer/app.js",
    "README.md",
    "tools/check_release_runtime.py",
    "PaperAnimation/skills/paper-animation/scripts/make.py",
    "PaperAnimation/skills/paper-animation/scripts/requirements.txt",
]
PATCH_ROOT = Path(__file__).resolve().parents[1]


class InstallError(RuntimeError):
    pass


def say(message: str = "") -> None:
    print(message, flush=True)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def replace_exact(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise InstallError(f"Cannot safely patch {label}: expected one anchor, found {count}.")
    return text.replace(old, new, 1)


def choose_python(root: Path) -> Path | None:
    local_python = root / ".build-runtime-venv" / "Scripts" / "python.exe"
    candidates: list[list[str]] = []
    if local_python.is_file():
        candidates.append([str(local_python)])
    if os.name == "nt":
        candidates.extend([["py", "-3.12"], ["py", "-3.11"], ["python"]])
    else:
        candidates.extend([["python3.12"], ["python3.11"], ["python3"]])

    for candidate in candidates:
        try:
            result = subprocess.run(
                candidate + ["-c", "import sys; print(sys.executable); raise SystemExit(0 if sys.version_info >= (3,11) else 2)"],
                capture_output=True, text=True, timeout=20, check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if result.returncode == 0:
            selected = result.stdout.strip().splitlines()[-1]
            path = Path(selected)
            if path.is_file():
                return path
    return None


def prepare_paper_animation_environment(root: Path, python_path: Path) -> Path:
    requirements = root / "PaperAnimation" / "skills" / "paper-animation" / "scripts" / "requirements.txt"
    req_hash = hashlib.sha1(requirements.read_bytes()).hexdigest()[:8]
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        cache_root = Path(local_app_data)
    else:
        cache_root = Path.home() / ".cache"
    env_dir = cache_root / "paper-animation" / f"venv-{req_hash}"
    env_python = env_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    env_dir.parent.mkdir(parents=True, exist_ok=True)

    say("\n[2/4] Preparing the PaperAnimation Python environment")
    say(f"Python: {python_path}")
    say(f"Environment: {env_dir}")
    if not env_python.exists():
        say("Creating an isolated environment (the existing FramePilot runtime will not be modified)…")
        try:
            created = subprocess.run([str(python_path), "-m", "venv", str(env_dir)], check=False)
            if created.returncode != 0:
                raise InstallError("The selected Python interpreter could not create a virtual environment.")
        except OSError as exc:
            raise InstallError(f"Could not create PaperAnimation's isolated Python environment: {exc}") from exc

    say("Checking / installing the pinned rendering packages. First install may download around 250 MB…")
    command = [str(env_python), "-m", "pip", "install", "--disable-pip-version-check", "-r", str(requirements)]
    result = subprocess.run(command, cwd=str(requirements.parent), check=False)
    if result.returncode != 0:
        raise InstallError("PaperAnimation package installation failed. No FramePilot source files have been changed.")

    verify = subprocess.run(
        [str(env_python), "-c", "import numpy, cv2, skia, imageio_ffmpeg; print('PaperAnimation dependencies verified')"],
        capture_output=True, text=True, check=False,
    )
    if verify.returncode != 0:
        raise InstallError("PaperAnimation dependency verification failed: " + (verify.stderr[-1500:] or verify.stdout[-1500:]))
    say(verify.stdout.strip() or "PaperAnimation dependencies verified.")
    return env_python


def patch_main_js(text: str) -> str:
    text = replace_exact(
        text,
        "const { registerMotionService } = require('./motion-service');",
        "const { registerMotionService } = require('./motion-service');\nconst { registerPaperAnimationService } = require('./paper-animation-service');",
        "src/main/main.js (service import)",
    )
    text = replace_exact(
        text,
        "let activeChild = null;\nlet stagedUpdate = null;",
        "let activeChild = null;\nlet paperAnimationService = null;\nlet stagedUpdate = null;",
        "src/main/main.js (service state)",
    )
    text = replace_exact(
        text,
        "      const isMotionOutput = requested.hostname === 'motion-output';\n      if (!isApplicationAsset && !isMotionOutput) return new Response('Not found', { status: 404 });",
        "      const isMotionOutput = requested.hostname === 'motion-output';\n      const isPaperOutput = requested.hostname === 'paper-output';\n      if (!isApplicationAsset && !isMotionOutput && !isPaperOutput) return new Response('Not found', { status: 404 });",
        "src/main/main.js (paper output protocol allow-list)",
    )
    text = replace_exact(
        text,
        "      const relative = decodeURIComponent(requested.pathname).replace(/^\\/+/, '');\n      const contentRoot = isApplicationAsset\n        ? rendererRoot\n        : path.join(app.getPath('documents'), 'FramePilot Studio', 'Motion Projects');\n      const filePath = path.resolve(contentRoot, relative);\n      if (filePath !== contentRoot && !filePath.startsWith(contentRoot + path.sep)) return new Response('Forbidden', { status: 403 });\n      if (!fs.existsSync(filePath) || !fs.statSync(filePath).isFile()) return new Response('Not found', { status: 404 });\n      return net.fetch(pathToFileURL(filePath).toString());",
        "      const relative = decodeURIComponent(requested.pathname).replace(/^\\/+/, '');\n      if (isPaperOutput) {\n        const paperFile = paperAnimationService?.resolvePreviewPath(relative);\n        if (!paperFile) return new Response('Forbidden', { status: 403 });\n        if (!fs.existsSync(paperFile) || !fs.statSync(paperFile).isFile()) return new Response('Not found', { status: 404 });\n        return net.fetch(pathToFileURL(paperFile).toString());\n      }\n      const contentRoot = isApplicationAsset\n        ? rendererRoot\n        : path.join(app.getPath('documents'), 'FramePilot Studio', 'Motion Projects');\n      const filePath = path.resolve(contentRoot, relative);\n      if (filePath !== contentRoot && !filePath.startsWith(contentRoot + path.sep)) return new Response('Forbidden', { status: 403 });\n      if (!fs.existsSync(filePath) || !fs.statSync(filePath).isFile()) return new Response('Not found', { status: 404 });\n      return net.fetch(pathToFileURL(filePath).toString());",
        "src/main/main.js (secure Paper Highlight preview protocol)",
    )
    text = replace_exact(
        text,
        "  handle('dialog:open', async (_event, options = {}) => dialog.showOpenDialog(mainWindow, options));",
        "  paperAnimationService = registerPaperAnimationService({ handle, app, appRoot, dialog, shell, getWindow: () => mainWindow, send });\n  handle('dialog:open', async (_event, options = {}) => dialog.showOpenDialog(mainWindow, options));",
        "src/main/main.js (register Paper Highlight IPC service)",
    )
    text = replace_exact(
        text,
        "const promptPath = path.join(appRoot, 'Master_promt.txt');",
        "const promptPath = path.join(appRoot, 'docs', 'prompts', 'Master_promt.txt');",
        "src/main/main.js (relocated Master Prompt path)",
    )
    text = replace_exact(
        text,
        "app.on('before-quit', () => { if (activeChild) terminateProcessTree(activeChild); });",
        "app.on('before-quit', () => { paperAnimationService?.terminate(); if (activeChild) terminateProcessTree(activeChild); });",
        "src/main/main.js (stop Paper Highlight renderer on application exit)",
    )
    return text


def patch_preload(text: str) -> str:
    anchor = "  onJobEvent: callback => { const listener = (_e, data) => callback(data); ipcRenderer.on('job:event', listener); return () => ipcRenderer.removeListener('job:event', listener); },"
    insert = (
        "  paperAnimationInfo: () => ipcRenderer.invoke('paper-animation:info'),\n"
        "  paperAnimationChooseOutput: () => ipcRenderer.invoke('paper-animation:choose-output'),\n"
        "  paperAnimationGenerate: input => ipcRenderer.invoke('paper-animation:generate', input),\n"
        "  paperAnimationCancel: () => ipcRenderer.invoke('paper-animation:cancel'),\n"
        "  paperAnimationOpenFolder: folder => ipcRenderer.invoke('paper-animation:open-folder', folder),\n"
        "  onPaperAnimationEvent: callback => { const listener = (_e, data) => callback(data); ipcRenderer.on('paper-animation:event', listener); return () => ipcRenderer.removeListener('paper-animation:event', listener); },\n"
        + anchor
    )
    return replace_exact(text, anchor, insert, "src/preload/preload.js (Paper Highlight allow-listed IPC API)")


def patch_renderer_index(text: str) -> str:
    text = replace_exact(
        text,
        '  <link rel="stylesheet" href="./motion-studio/motion-studio.css" />',
        '  <link rel="stylesheet" href="./motion-studio/motion-studio.css" />\n  <link rel="stylesheet" href="./paper-highlight/paper-highlight.css" />',
        "src/renderer/index.html (Paper Highlight stylesheet)",
    )
    nav_button = (
        '      <button class="nav-item" data-page="paper-highlight"><span class="nav-icon"><svg viewBox="0 0 24 24"><path d="M5 3h14v18H5zM8 7h8M8 11h8M8 15h5"/><path d="M8 18h8"/></svg></span><span>Paper Highlight</span><span class="nav-tag">NEW</span></button>\n'
    )
    text = replace_exact(
        text,
        '      <button class="nav-item" data-page="timeline"><span class="nav-icon"><svg viewBox="0 0 24 24"><path d="M4 4v16M4 7h16M4 12h12M4 17h8"/><circle cx="17" cy="12" r="2"/><circle cx="13" cy="17" r="2"/></svg></span><span>Timeline Engine</span></button>\n    </nav>',
        '      <button class="nav-item" data-page="timeline"><span class="nav-icon"><svg viewBox="0 0 24 24"><path d="M4 4v16M4 7h16M4 12h12M4 17h8"/><circle cx="17" cy="12" r="2"/><circle cx="13" cy="17" r="2"/></svg></span><span>Timeline Engine</span></button>\n' + nav_button + '    </nav>',
        "src/renderer/index.html (Paper Highlight sidebar tab)",
    )
    page = '''    <section class="page" id="page-paper-highlight">
      <div class="page-heading"><div><h1>Paper Highlight Studio</h1><p class="page-intro">Create a cinematic newspaper hook from a word or phrase. Render locally with the PaperAnimation engine.</p></div><span class="paper-highlight-tag" id="paper-highlight-engine-state">Checking renderer…</span></div>
      <div class="paper-highlight-layout">
        <section class="surface-panel paper-highlight-panel">
          <div class="paper-highlight-kicker">Newspaper motion graphic</div>
          <h2 class="paper-highlight-title">Create a highlighted-word sequence</h2>
          <p class="paper-highlight-copy">23 printed and web-style pages flip past with your phrase highlighted in yellow and held near the centre. The original PaperAnimation look is preserved.</p>
          <div class="paper-highlight-field"><label for="paper-highlight-keyword">Word or phrase to highlight</label><input class="paper-highlight-input" id="paper-highlight-keyword" type="text" maxlength="100" placeholder="e.g. TESLA, Elon Musk, Artificial Intelligence" autocomplete="off" /></div>
          <div class="paper-highlight-field"><div class="paper-highlight-field-label">Output format</div><div class="paper-highlight-format-grid"><button class="paper-highlight-format" type="button" data-paper-format="both" aria-pressed="true"><strong>Both formats</strong><span>9:16 + 16:9</span></button><button class="paper-highlight-format" type="button" data-paper-format="vertical" aria-pressed="false"><strong>Vertical</strong><span>9:16 · Shorts / Reels</span></button><button class="paper-highlight-format" type="button" data-paper-format="horizontal" aria-pressed="false"><strong>Landscape</strong><span>16:9 · YouTube</span></button></div></div>
          <label class="paper-highlight-switch"><input id="paper-highlight-sound" type="checkbox" checked /><span>Add mechanical projector sound effect</span></label>
          <div class="paper-highlight-field"><div class="paper-highlight-field-label">Save location</div><div class="paper-highlight-output"><span class="paper-highlight-output-path" id="paper-highlight-output-path">Loading default output folder…</span><button class="paper-highlight-secondary" type="button" id="paper-highlight-output-folder">Change folder</button></div></div>
          <div class="paper-highlight-actions"><button class="primary-button" type="button" id="paper-highlight-generate"><span>Generate Newspaper Animation</span><svg viewBox="0 0 20 20"><path d="M3 10h13M10 4l6 6-6 6"/></svg></button><button class="paper-highlight-secondary" type="button" id="paper-highlight-cancel" hidden>Cancel render</button></div>
          <div class="paper-highlight-progress" id="paper-highlight-progress" hidden><div class="paper-highlight-progress-head"><strong id="paper-highlight-progress-label">Preparing…</strong><span id="paper-highlight-progress-number">0%</span></div><div class="paper-highlight-progress-track"><div class="paper-highlight-progress-fill" id="paper-highlight-progress-fill"></div></div></div>
          <p class="paper-highlight-status" id="paper-highlight-status" role="status" aria-live="polite">Checking local renderer…</p>
          <p class="paper-highlight-note" id="paper-highlight-first-run-note">First render may download the pinned Python rendering packages. The download is cached for later jobs.</p>
        </section>
        <section class="surface-panel paper-highlight-panel">
          <div class="paper-highlight-kicker">Render output</div>
          <div class="paper-highlight-result-head"><h2 class="paper-highlight-title" id="paper-highlight-results-title">Your videos will appear here</h2><button class="paper-highlight-secondary" id="paper-highlight-open-latest" type="button" hidden>Open folder</button></div>
          <div class="paper-highlight-result-path" id="paper-highlight-results-folder"></div>
          <div class="paper-highlight-results" id="paper-highlight-results"><div class="paper-highlight-preview-empty"><div><div class="preview-icon">▧</div><strong>Ready for your first render</strong><p>Enter a keyword, choose a format and generate.</p></div></div></div>
          <p class="paper-highlight-note">The engine creates the 3-second sequence at 4K and 60 FPS. Each render is saved in a new timestamped folder so existing videos are never overwritten.</p>
        </section>
      </div>
    </section>
'''
    text = replace_exact(
        text,
        '    <section class="page" id="page-activity">',
        page + '    <section class="page" id="page-activity">',
        "src/renderer/index.html (Paper Highlight workspace)",
    )
    # Do not depend on the name/order of another renderer module. Local FramePilot
    # builds may load a different set of scripts (or use a versioned asset URL).
    # Inject after all existing scripts but before </body>, so app.js and any
    # workspace modules have initialized first and the DOM is already present.
    module_tag = '<script src="./paper-highlight/paper-highlight.js"></script>'
    module_count = text.count(module_tag)
    if module_count > 1:
        raise InstallError("Cannot safely patch src/renderer/index.html: Paper Highlight module script appears more than once.")
    if module_count == 0:
        body_closers = list(re.finditer(r"</body\s*>", text, flags=re.IGNORECASE))
        if len(body_closers) != 1:
            raise InstallError(
                "Cannot safely patch src/renderer/index.html: expected one closing </body> tag, "
                f"found {len(body_closers)}."
            )
        closing = body_closers[0]
        insertion = f"  {module_tag}\n"
        text = text[:closing.start()] + insertion + text[closing.start():]
    return text


def patch_app_js(text: str) -> str:
    old = "const labels = { dashboard: 'Overview', audio: 'Audio to CSV', 'script-mapping': 'Script-to-Image Mapping', timeline: 'Timeline Engine', activity: 'Activity & QA', settings: 'Settings', help: 'Help & Guide' };"
    new = "const labels = { dashboard: 'Overview', audio: 'Audio to CSV', 'script-mapping': 'Script-to-Image Mapping', timeline: 'Timeline Engine', 'paper-highlight': 'Paper Highlight Studio', activity: 'Activity & QA', settings: 'Settings', help: 'Help & Guide' };"
    return replace_exact(text, old, new, "src/renderer/app.js (Paper Highlight navigation label)")


def patch_preflight_checker(text: str) -> str:
    return replace_exact(
        text,
        "notices_path = ROOT / 'THIRD_PARTY_NOTICES.md'",
        "notices_path = ROOT / 'docs' / 'legal' / 'THIRD_PARTY_NOTICES.md'",
        "tools/check_release_runtime.py (relocated legal notices path)",
    )


def patch_package_json(root: Path, package_data: dict) -> dict:
    extra = package_data.get("build", {}).get("extraResources")
    if not isinstance(extra, list):
        raise InstallError("package.json build.extraResources is missing or is not an array.")

    converted = []
    for item in extra:
        if isinstance(item, str) and item == "Master_promt.txt":
            converted.append({"from": "docs/prompts/Master_promt.txt", "to": "docs/prompts/Master_promt.txt"})
        elif isinstance(item, str) and item == "THIRD_PARTY_NOTICES.md":
            converted.append({"from": "docs/legal/THIRD_PARTY_NOTICES.md", "to": "docs/legal/THIRD_PARTY_NOTICES.md"})
        elif isinstance(item, dict) and item.get("from") == "Master_promt.txt":
            updated = dict(item)
            updated["from"] = "docs/prompts/Master_promt.txt"
            updated["to"] = "docs/prompts/Master_promt.txt"
            converted.append(updated)
        elif isinstance(item, dict) and item.get("from") == "THIRD_PARTY_NOTICES.md":
            updated = dict(item)
            updated["from"] = "docs/legal/THIRD_PARTY_NOTICES.md"
            updated["to"] = "docs/legal/THIRD_PARTY_NOTICES.md"
            converted.append(updated)
        else:
            converted.append(item)
    extra[:] = converted

    if not any(isinstance(item, dict) and item.get("from") == "PaperAnimation/skills/paper-animation" for item in extra):
        extra.append({
            "from": "PaperAnimation/skills/paper-animation",
            "to": "PaperAnimation/skills/paper-animation",
            "filter": ["**/*", "!**/__pycache__/**", "!**/*.pyc"],
        })

    paper_license = root / "PaperAnimation" / "LICENSE"
    if paper_license.is_file() and not any(isinstance(item, dict) and item.get("from") == "PaperAnimation/LICENSE" for item in extra):
        extra.append({"from": "PaperAnimation/LICENSE", "to": "PaperAnimation/LICENSE"})
    return package_data


def destination_for(filename: str) -> str:
    name = filename.lower()
    if name == "master_promt.txt":
        return "docs/prompts/Master_promt.txt"
    if name == "third_party_notices.md" or "copyright" in name or "license" in name or "attribution" in name:
        return f"docs/legal/{filename}"
    if "diagnostic" in name or "runtime_info" in name or "crash-log" in name:
        return f"docs/diagnostics/{filename}"
    if "security" in name:
        return f"docs/security/{filename}"
    if "report" in name:
        return f"docs/reports/{filename}"
    if "checklist" in name or "release" in name or "replacement_guide" in name or "readme_bn" in name:
        return f"docs/guides/{filename}"
    return f"docs/project-reference/{filename}"


def update_local_markdown_links(root: Path, moved: dict[str, str]) -> None:
    if not moved:
        return
    link_pattern = re.compile(r"(?P<open>\]\()(?P<target>[^)]+)(?P<close>\))")
    files = [root / "README.md"] + [root / relative for relative in moved.values()]
    root_resolved = root.resolve()
    for current in dict.fromkeys(files):
        try:
            original = current.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue

        def rewrite(match: re.Match) -> str:
            target = match.group("target").strip()
            if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target) or target.startswith("#"):
                return match.group(0)
            path_part, hash_sep, fragment = target.partition("#")
            path_part, query_sep, query = path_part.partition("?")
            if not path_part:
                return match.group(0)
            path_part = path_part.removeprefix("./")
            # Root documents were authored before relocation, so resolve their links from
            # the original project root, then express the target relative to the new folder.
            relocated_target = moved.get(path_part)
            if relocated_target:
                absolute_target = (root / relocated_target).resolve()
            else:
                absolute_target = (root / path_part).resolve()
            if absolute_target != root_resolved and root_resolved not in absolute_target.parents:
                return match.group(0)
            if not absolute_target.exists():
                return match.group(0)
            relative = os.path.relpath(absolute_target, current.parent).replace(os.sep, "/")
            return f"{match.group('open')}{relative}{query_sep}{query}{hash_sep}{fragment}{match.group('close')}"

        updated = link_pattern.sub(rewrite, original)
        if updated != original:
            write_text(current, updated)


def move_root_documents(root: Path, backup_dir: Path, state: dict) -> dict[str, str]:
    moved: dict[str, str] = {}
    candidates = sorted([p for p in root.iterdir() if p.is_file() and p.suffix.lower() in (".md", ".txt")])
    for source in candidates:
        if source.name.lower() == "readme.md":
            continue
        destination_rel = destination_for(source.name)
        destination = root / destination_rel
        if destination.exists():
            if destination.is_file() and sha256(source) == sha256(destination):
                # Keep the already-existing docs copy and leave the identical root copy untouched.
                # This avoids treating a pre-existing user file as installer-owned during rollback.
                continue
            raise InstallError(f"Cannot relocate {source.name}: destination already exists: {destination_rel}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(destination))
        moved[source.name] = destination_rel
        state["moved_docs"][source.name] = destination_rel
    return moved


def write_docs_index(root: Path, moved: dict[str, str]) -> None:
    rows = [
        "<!-- FRAMEPILOT_PAPER_HIGHLIGHT_DOCS_INDEX_START -->",
        "## Auto-organized project documentation",
        "",
        "Supporting reports, diagnostics, legal notices and prompts are organized below. The main `README.md` remains in the project root.",
        "",
        "### Folders",
        "",
        "- `docs/development/` — development notes already maintained by the project.",
        "- `docs/diagnostics/` — runtime information and diagnostic logs.",
        "- `docs/guides/` — release checklists, replacement instructions and the Bengali guide.",
        "- `docs/legal/` — copyright, proprietary license, attribution and third-party notices.",
        "- `docs/prompts/` — original Master Prompt used by Script-to-Image Mapping.",
        "- `docs/project-reference/` — architecture and feature reference documents.",
        "- `docs/reports/` — implementation, integration and release test reports.",
        "- `docs/security/` — security architecture and audit reports.",
        "",
        "### Relocated root files",
        "",
    ]
    for name, relative in sorted(moved.items(), key=lambda item: item[0].lower()):
        href = os.path.relpath(root / relative, root / "docs").replace(os.sep, "/")
        rows.append(f"- [{name}]({href})")
    rows.extend([
        "",
        "### Feature integration",
        "",
        "Paper Highlight Studio is available from the FramePilot Studio workspace navigation. Its renderer is retained under `PaperAnimation/skills/paper-animation/` and uses the existing secure Electron preload/IPC boundary.",
        "",
        "<!-- FRAMEPILOT_PAPER_HIGHLIGHT_DOCS_INDEX_END -->",
    ])
    section = "\n".join(rows)
    index_path = root / "docs" / "INDEX.md"
    if index_path.exists():
        existing = index_path.read_text(encoding="utf-8")
        start_marker = "<!-- FRAMEPILOT_PAPER_HIGHLIGHT_DOCS_INDEX_START -->"
        end_marker = "<!-- FRAMEPILOT_PAPER_HIGHLIGHT_DOCS_INDEX_END -->"
        if start_marker in existing and end_marker in existing:
            before, rest = existing.split(start_marker, 1)
            _, after = rest.split(end_marker, 1)
            existing = before.rstrip() + "\n\n" + section + after
        else:
            existing = existing.rstrip() + "\n\n" + section + "\n"
        write_text(index_path, existing)
    else:
        write_text(index_path, "# FramePilot Studio — Documentation Index\n\n" + section + "\n")


def append_readme_link(root: Path) -> None:
    readme = root / "README.md"
    if not readme.exists():
        return
    content = readme.read_text(encoding="utf-8")
    content = content.replace("See THIRD_PARTY_NOTICES.md", "See docs/legal/THIRD_PARTY_NOTICES.md")
    marker = "## Documentation index"
    if marker not in content:
        content = content.rstrip() + "\n\n" + marker + "\n\nProject reports, diagnostics, legal notices and prompts are organized in [docs/INDEX.md](docs/INDEX.md).\n"
        write_text(readme, content)


def write_feature_notice(root: Path) -> None:
    content = """# PaperAnimation — Third-party attribution\n\nFramePilot Studio integrates the PaperAnimation newspaper-highlight renderer from:\n\n- Upstream project: https://github.com/meetjunaid/PaperAnimation\n- Local source: `PaperAnimation/skills/paper-animation/`\n- Declared license: MIT (as identified by the upstream `SKILL.md` and project README)\n- Entrypoint: `PaperAnimation/skills/paper-animation/scripts/make.py`\n- Pinned Python dependencies: `PaperAnimation/skills/paper-animation/scripts/requirements.txt`\n\nThe upstream source and its bundled license/attribution files are retained in the project. The renderer's first run creates a separate user-cache virtual environment and installs its pinned Python packages; it does not modify FramePilot Studio's existing Python runtime. Review the individual dependency licenses before redistributing a packaged build.\n"""
    target = root / "docs" / "legal" / "PAPERANIMATION_ATTRIBUTION_FRAMEPILOT.md"
    if target.exists():
        raise InstallError(f"Refusing to overwrite existing attribution document: {target.relative_to(root)}")
    write_text(target, content)


def safe_copy(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def install(root: Path, launch: bool) -> Path:
    root = root.resolve()
    say("FramePilot Studio — Paper Highlight Studio installer")
    say(f"Project root: {root}")

    missing = [name for name in REQUIRED_FILES if not (root / name).is_file()]
    if missing:
        raise InstallError("This does not look like the expected FramePilot Studio project. Missing: " + ", ".join(missing))

    package_path = root / "package.json"
    try:
        package_data = json.loads(package_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise InstallError(f"Could not read package.json: {exc}") from exc
    if package_data.get("main") != "src/main/main.js":
        raise InstallError(f"Unexpected Electron entry point: {package_data.get('main')!r}. No changes made.")

    # Prepare all edits in memory first. This rejects an unknown source revision before mutation.
    main_path = root / "src/main/main.js"
    preload_path = root / "src/preload/preload.js"
    index_path = root / "src/renderer/index.html"
    app_path = root / "src/renderer/app.js"
    preflight_path = root / "tools/check_release_runtime.py"
    main_old = main_path.read_text(encoding="utf-8")
    preload_old = preload_path.read_text(encoding="utf-8")
    index_old = index_path.read_text(encoding="utf-8")
    app_old = app_path.read_text(encoding="utf-8")
    preflight_old = preflight_path.read_text(encoding="utf-8")

    if ("paper-animation-service.js" in main_old and "paper-highlight" in index_old
            and (root / "src/main/paper-animation-service.js").is_file()
            and (root / "src/renderer/paper-highlight/paper-highlight.js").is_file()):
        say("Paper Highlight Studio is already installed. No files will be modified again.")
        if launch:
            launch_project(root)
        latest = root / "backups" / "PaperHighlightFeature" / "LATEST.txt"
        if latest.is_file():
            return root / latest.read_text(encoding="utf-8").strip().replace("/", os.sep)
        return root

    main_new = patch_main_js(main_old)
    preload_new = patch_preload(preload_old)
    index_new = patch_renderer_index(index_old)
    app_new = patch_app_js(app_old)
    preflight_new = patch_preflight_checker(preflight_old)

    package_data = patch_package_json(root, package_data)
    package_new = json.dumps(package_data, ensure_ascii=False, indent=2) + "\n"

    # Locate the interpreter and pre-install dependencies before touching project files.
    say("\n[1/4] Checking project and source revision")
    python_path = choose_python(root)
    if not python_path:
        raise InstallError("Python 3.11 or newer was not found. The project source has not been changed. Restore the project's .build-runtime-venv or install Python 3.11+ and run this BAT again.")
    prepare_paper_animation_environment(root, python_path)

    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_dir = root / "backups" / "PaperHighlightFeature" / stamp
    backup_dir.mkdir(parents=True, exist_ok=False)
    state = {"feature_version": FEATURE_VERSION, "created_at": dt.datetime.now().isoformat(timespec="seconds"), "backup_dir": str(backup_dir), "moved_docs": {}, "original_files": [], "created_files": []}

    changed = {
        "src/main/main.js": main_new,
        "src/preload/preload.js": preload_new,
        "src/renderer/index.html": index_new,
        "src/renderer/app.js": app_new,
        "tools/check_release_runtime.py": preflight_new,
        "package.json": package_new,
        "README.md": (root / "README.md").read_text(encoding="utf-8") if (root / "README.md").is_file() else "# FramePilot Studio\n",
    }
    try:
        say("\n[3/4] Backing up and integrating the feature")
        for relative in changed:
            source = root / relative
            safe_copy(source, backup_dir / "original" / relative)
            state["original_files"].append(relative)

        # Back up every top-level documentation file that is eligible for relocation.
        for source in root.iterdir():
            if source.is_file() and source.suffix.lower() in (".md", ".txt") and source.name.lower() != "readme.md":
                safe_copy(source, backup_dir / "original-root-docs" / source.name)
        for relative in ("docs/INDEX.md", "docs/legal/PAPERANIMATION_ATTRIBUTION_FRAMEPILOT.md"):
            existing = root / relative
            if existing.is_file():
                safe_copy(existing, backup_dir / "original" / relative)
                if relative not in state["original_files"]:
                    state["original_files"].append(relative)

        for relative, content in changed.items():
            write_text(root / relative, content)

        service_source = PATCH_ROOT / "src" / "main" / "paper-animation-service.js"
        renderer_js_source = PATCH_ROOT / "src" / "renderer" / "paper-highlight" / "paper-highlight.js"
        renderer_css_source = PATCH_ROOT / "src" / "renderer" / "paper-highlight" / "paper-highlight.css"
        new_files = {
            "src/main/paper-animation-service.js": service_source,
            "src/renderer/paper-highlight/paper-highlight.js": renderer_js_source,
            "src/renderer/paper-highlight/paper-highlight.css": renderer_css_source,
        }
        for relative, source in new_files.items():
            destination = root / relative
            if destination.exists():
                raise InstallError(f"Refusing to overwrite existing feature file: {relative}")
            safe_copy(source, destination)
            state["created_files"].append({"path": relative, "sha256": sha256(destination)})

        moved = move_root_documents(root, backup_dir, state)
        update_local_markdown_links(root, moved)
        write_docs_index(root, moved)
        state["created_files"].append({"path": "docs/INDEX.md", "sha256": sha256(root / "docs/INDEX.md")})
        write_feature_notice(root)
        state["created_files"].append({"path": "docs/legal/PAPERANIMATION_ATTRIBUTION_FRAMEPILOT.md", "sha256": sha256(root / "docs/legal/PAPERANIMATION_ATTRIBUTION_FRAMEPILOT.md")})
        append_readme_link(root)
        state["moved_doc_hashes"] = {
            name: sha256(root / relative)
            for name, relative in state["moved_docs"].items()
            if (root / relative).is_file()
        }
        state["installed_file_hashes"] = {
            relative: sha256(root / relative)
            for relative in state["original_files"]
            if (root / relative).is_file()
        }

        # Store a portable install record, including the backup location used by the restore script.
        write_text(backup_dir / "install-state.json", json.dumps(state, ensure_ascii=False, indent=2) + "\n")

        say("\n[4/4] Verifying installed files")
        for relative in [*changed.keys(), *new_files.keys(), "docs/INDEX.md", "docs/legal/PAPERANIMATION_ATTRIBUTION_FRAMEPILOT.md"]:
            if not (root / relative).is_file():
                raise InstallError(f"Post-install verification failed: {relative}")
        package_after = json.loads((root / "package.json").read_text(encoding="utf-8"))
        resources = package_after["build"]["extraResources"]
        if not any(isinstance(item, dict) and item.get("from") == "PaperAnimation/skills/paper-animation" for item in resources):
            raise InstallError("Post-install verification failed: PaperAnimation is not included in extraResources.")

        write_text(root / "backups" / "PaperHighlightFeature" / "LATEST.txt", str(backup_dir.relative_to(root)).replace(os.sep, "/") + "\n")
        say("\nInstallation completed successfully.")
        say(f"Backup: {backup_dir}")
        say("Root documentation cleanup: completed. README.md remains at the root; supporting .md/.txt files are organized under docs/.")
        say("Paper Highlight Studio is now registered as a FramePilot workspace tab.")
        say("The original Audio-to-CSV, Timeline, Motion Studio and other project files were not deleted or replaced.")

    except Exception:
        say("\nAn installation step failed. Restoring the files backed up by this installer…")
        # Remove installer-created files first, then restore any pre-existing file at that path.
        for item in state["created_files"]:
            target = root / item["path"]
            if target.is_file() and sha256(target) == item["sha256"]:
                target.unlink()
        for relative in state["original_files"]:
            backup_file = backup_dir / "original" / relative
            if backup_file.exists():
                safe_copy(backup_file, root / relative)
        for name, destination_rel in state["moved_docs"].items():
            destination = root / destination_rel
            original = backup_dir / "original-root-docs" / name
            root_file = root / name
            if original.exists():
                safe_copy(original, root_file)
            if destination.is_file() and original.exists() and sha256(destination) == sha256(original):
                destination.unlink()
        raise

    if launch:
        launch_project(root)
    return backup_dir


def launch_project(root: Path) -> None:
    say("\nLaunching FramePilot Studio from the updated source tree…")
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm:
        say("npm was not found. Feature is installed; start the project with `npm start` when Node.js is available.")
        return
    node_modules = root / "node_modules" / "electron"
    if not node_modules.exists():
        say("Node dependencies are missing; running `npm ci` from package-lock.json…")
        result = subprocess.run([npm, "ci"], cwd=root, check=False)
        if result.returncode != 0:
            say("npm ci failed. The source feature is installed; install Node dependencies and run `npm start` later.")
            return
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        subprocess.Popen([os.environ.get("COMSPEC", "cmd.exe"), "/c", "npm", "start"], cwd=root, creationflags=flags)
    else:
        subprocess.Popen([npm, "start"], cwd=root)
    say("FramePilot Studio launch command sent.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Install Paper Highlight Studio into FramePilot Studio")
    parser.add_argument("--root", required=True, help="FramePilot Studio project root")
    parser.add_argument("--no-launch", action="store_true", help="Do not start npm after installation")
    args = parser.parse_args()
    try:
        backup = install(Path(args.root), launch=not args.no_launch)
        say(f"\nBackup folder: {backup}")
        return 0
    except InstallError as exc:
        say(f"\nINSTALLATION STOPPED: {exc}")
        return 2
    except Exception as exc:
        say(f"\nINSTALLATION FAILED: {type(exc).__name__}: {exc}")
        say("Review the backup folder. Do not delete it until the application has been tested.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
