#!/usr/bin/env python3
"""Restore the most recent Paper Highlight installation using its saved backup."""
from __future__ import annotations
import argparse
import hashlib
import json
import shutil
import os
from pathlib import Path


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def safe_child(base: Path, relative: str) -> Path:
    raw = Path(relative)
    if raw.is_absolute() or ".." in raw.parts:
        raise ValueError(f"Unsafe backup path in restore record: {relative}")
    resolved_base = base.resolve()
    resolved_target = (base / raw).resolve()
    if resolved_target == resolved_base or resolved_base not in resolved_target.parents:
        raise ValueError(f"Restore path escapes its allowed folder: {relative}")
    return resolved_target


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', required=True)
    args = parser.parse_args()
    root = Path(args.root).resolve()
    latest = root / 'backups' / 'PaperHighlightFeature' / 'LATEST.txt'
    if not latest.is_file():
        print('No Paper Highlight backup record was found.')
        return 2
    backup_rel = latest.read_text(encoding='utf-8').strip().replace('\\', os.sep).replace('/', os.sep)
    backup_root = root / 'backups' / 'PaperHighlightFeature'
    try:
        backup = safe_child(root, backup_rel)
        if backup_root.resolve() not in backup.parents:
            raise ValueError('Backup location is outside backups/PaperHighlightFeature.')
    except ValueError as exc:
        print(f'Unsafe restore record: {exc}')
        return 2
    state_path = backup / 'install-state.json'
    if not state_path.is_file():
        print(f'Backup state is missing: {state_path}')
        return 2
    state = json.loads(state_path.read_text(encoding='utf-8'))
    try:
        for item in state.get('created_files', []):
            safe_child(root, item['path'])
        for relative in state.get('original_files', []):
            safe_child(root, relative)
        for destination_rel in state.get('moved_docs', {}).values():
            safe_child(root, destination_rel)
    except (ValueError, TypeError) as exc:
        print(f'Unsafe paths in restore state: {exc}')
        return 2

    print(f"Restoring Paper Highlight integration from: {backup}")
    for item in state.get('created_files', []):
        target = safe_child(root, item['path'])
        if target.is_file() and digest(target) == item['sha256']:
            target.unlink()
            print(f"Removed unchanged feature file: {item['path']}")
        elif target.exists():
            print(f"Kept modified feature file for safety: {item['path']}")

    installed_hashes = state.get('installed_file_hashes', {})
    for relative in state.get('original_files', []):
        source = safe_child(backup / 'original', relative)
        target = safe_child(root, relative)
        expected = installed_hashes.get(relative)
        if target.is_file() and expected and digest(target) != expected:
            print(f"Kept modified file for safety: {relative}")
            continue
        if source.is_file():
            copy_file(source, target)
            print(f"Restored: {relative}")

    moved_hashes = state.get('moved_doc_hashes', {})
    for name, destination_rel in state.get('moved_docs', {}).items():
        original = backup / 'original-root-docs' / name
        root_file = root / name
        destination = safe_child(root, destination_rel)
        if original.is_file() and not root_file.exists():
            copy_file(original, root_file)
            print(f"Restored root document: {name}")
        expected = moved_hashes.get(name)
        if destination.is_file() and expected and digest(destination) == expected:
            destination.unlink()
            print(f"Removed moved copy: {destination_rel}")
        elif destination.exists():
            print(f"Kept moved document because it has changed since installation: {destination_rel}")

    try:
        latest.unlink()
    except OSError:
        pass
    print('\nRestore complete. The backup folder has been retained; the active restore pointer was cleared.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
