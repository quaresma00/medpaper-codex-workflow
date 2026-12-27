#!/usr/bin/env python3
"""Source for the global skill's scripts/start_medpaper.py; invoke that installed copy."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import stat
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path, PurePosixPath


SKILL_DIR = Path(__file__).resolve().parents[1]
ARCHIVE = SKILL_DIR / "assets" / "medpaper-codex-ready.zip"
ARCHIVE_ROOT = "medpaper-codex"


def is_pipeline(path: Path) -> bool:
    definition = path / "pipeline/pipeline.toml"
    skill = path / ".agents/skills/medpaper-codex-pipeline/SKILL.md"
    if not definition.is_file() or not (path / "tools/wf.py").is_file() or not skill.is_file():
        return False
    try:
        meta = tomllib.loads(definition.read_text(encoding="utf-8")).get("meta", {})
        return (meta.get("name") == "medpaper" and meta.get("runtime", "codex") == "codex" and
                "name: medpaper-codex-pipeline" in skill.read_text(encoding="utf-8").splitlines())
    except (OSError, ValueError):
        return False


def pipeline_version(path: Path) -> str:
    definition = path / "pipeline" / "pipeline.toml"
    data = tomllib.loads(definition.read_text(encoding="utf-8"))
    return str(data.get("meta", {}).get("version", "unknown"))


def bundled_version() -> str:
    with zipfile.ZipFile(ARCHIVE) as zf:
        raw = zf.read(f"{ARCHIVE_ROOT}/pipeline/pipeline.toml").decode("utf-8")
    return str(tomllib.loads(raw).get("meta", {}).get("version", "unknown"))


def default_workspace() -> Path:
    current = Path.cwd().resolve()
    return current if is_pipeline(current) else current / "medpaper-study"


def safe_members(zf: zipfile.ZipFile) -> list[tuple[zipfile.ZipInfo, PurePosixPath]]:
    members: list[tuple[zipfile.ZipInfo, PurePosixPath]] = []
    seen = set()
    for info in zf.infolist():
        name = PurePosixPath(info.filename)
        if name.is_absolute() or ".." in name.parts or any(":" in part or "\\" in part for part in name.parts):
            raise RuntimeError(f"unsafe archive member: {info.filename}")
        if not name.parts or name.parts[0] != ARCHIVE_ROOT:
            raise RuntimeError(f"unexpected archive root: {info.filename}")
        mode = info.external_attr >> 16
        if stat.S_ISLNK(mode):
            raise RuntimeError(f"symbolic links are not allowed: {info.filename}")
        relative = PurePosixPath(*name.parts[1:])
        if relative.parts:
            key = relative.as_posix().casefold()
            if key in seen:
                raise RuntimeError(f"duplicate release path: {relative}")
            seen.add(key)
            members.append((info, relative))
    return members


def verified_members(zf):
    members = safe_members(zf)
    bad = zf.testzip()
    if bad:
        raise RuntimeError(f"corrupt release member: {bad}")
    manifest = json.loads(zf.read(f"{ARCHIVE_ROOT}/.medpaper-engine.json"))
    files = manifest.get("files") if isinstance(manifest, dict) else None
    if not isinstance(files, dict) or not files or manifest.get("schema_version") != 1:
        raise RuntimeError("missing or invalid engine inventory")
    managed = {p.as_posix() for info, p in members if not info.is_dir() and
               (p.parts[0] in {"tools", "pipeline", "reference", ".agents"} or
                p.as_posix() in {"AGENTS.md", "bootstrap.py", "requirements.txt"})}
    if managed != set(files):
        raise RuntimeError("release inventory does not match its managed files")
    for name, digest in files.items():
        if hashlib.sha256(zf.read(f"{ARCHIVE_ROOT}/{name}")).hexdigest() != digest:
            raise RuntimeError("release file does not match baseline: " + name)
    return members


def replace_group(updates, retired=()):
    """Roll back earlier writes on a locked file or another failed replacement."""
    previous = []
    try:
        for source, destination in updates:
            destination.parent.mkdir(parents=True, exist_ok=True)
            old = destination.read_bytes() if destination.is_file() else None
            if old is not None and old == source.read_bytes():
                continue
            source.replace(destination)
            previous.append((destination, old))
        for target in retired:
            old = target.read_bytes()
            target.unlink()
            previous.append((target, old))
    except OSError:
        for destination, old in reversed(previous):
            if old is None:
                destination.unlink(missing_ok=True)
            else:
                destination.write_bytes(old)
        raise


def verify_skill_version():
    with zipfile.ZipFile(ARCHIVE) as zf:
        version = tomllib.loads(zf.read(f"{ARCHIVE_ROOT}/pipeline/pipeline.toml").decode("utf-8"))["meta"]["version"]
        if (Path(__file__).read_bytes() != zf.read(f"{ARCHIVE_ROOT}/tools/medpaper_launcher.py")
                or f'  version: "{version}"' not in (SKILL_DIR/"SKILL.md").read_text(encoding="utf-8").splitlines()):
            raise RuntimeError("Skill, launcher and engine do not match. Reinstall together with tools/install_codex_skill.py")


def extract_new(workspace: Path) -> None:
    if not ARCHIVE.is_file():
        raise RuntimeError(f"bundled pipeline archive is missing: {ARCHIVE}")
    workspace.parent.mkdir(parents=True, exist_ok=True)
    if workspace.exists() and any(workspace.iterdir()):
        raise RuntimeError(f"refusing to overwrite non-empty unrelated directory: {workspace}")

    temp_root = Path(tempfile.mkdtemp(prefix=".medpaper-install-", dir=workspace.parent))
    try:
        with zipfile.ZipFile(ARCHIVE) as zf:
            members = verified_members(zf)
            for info, relative in members:
                destination = temp_root.joinpath(*relative.parts)
                if info.is_dir():
                    destination.mkdir(parents=True, exist_ok=True)
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as source, destination.open("wb") as sink:
                    shutil.copyfileobj(source, sink)
        if not is_pipeline(temp_root):
            raise RuntimeError("bundled archive does not contain a valid medpaper pipeline")
        if workspace.exists():
            workspace.rmdir()
        temp_root.replace(workspace)
    except Exception:
        shutil.rmtree(temp_root, ignore_errors=True)
        raise


def refresh_existing(workspace: Path) -> bool:
    """Replace only bundled engine files; preserve project data, venv, git and extras."""
    if not is_pipeline(workspace):
        raise RuntimeError("The selected directory is not a recognized Codex medpaper workspace; no files were changed")
    installed = pipeline_version(workspace)
    baseline=workspace/".medpaper-engine.json"
    previous_files = {}
    if baseline.is_file():
        try: manifest=json.loads(baseline.read_text(encoding="utf-8"))
        except (ValueError,UnicodeError) as exc: raise RuntimeError("Installed engine baseline is unreadable; preserve the workspace for explicit maintenance") from exc
        if not isinstance(manifest,dict) or manifest.get("schema_version")!=1 or not isinstance(manifest.get("files"),dict) or not manifest["files"]:
            raise RuntimeError("Installed engine baseline is invalid; maintain explicitly rather than silently refreshing study code")
        for relative,expected in manifest["files"].items():
            part=PurePosixPath(relative); file=(workspace/part).resolve()
            if part.is_absolute() or ".." in part.parts or not file.is_relative_to(workspace.resolve()) or not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest()!=expected:
                raise RuntimeError("Installed engine was modified; preserve it and report the maintenance defect before upgrade: "+relative)
        previous_files = manifest["files"]
    bundled = bundled_version()
    if installed == bundled:
        return False
    try:
        installed_key = tuple(int(n) for n in installed.split("-")[0].split("."))
        bundled_key = tuple(int(n) for n in bundled.split("-")[0].split("."))
    except ValueError as exc:
        raise RuntimeError("Engine version cannot be compared; maintain it explicitly instead of guessing an upgrade") from exc
    if installed_key > bundled_key:
        print(f"preserved newer project engine {installed}; global bundle is {bundled}")
        return False
    temp_root = Path(tempfile.mkdtemp(prefix=".medpaper-refresh-", dir=workspace.parent))
    try:
        with zipfile.ZipFile(ARCHIVE) as zf:
            members = verified_members(zf)
            for info, relative in members:
                if relative.parts[0] == "project":
                    continue
                destination = temp_root.joinpath(*relative.parts)
                if info.is_dir():
                    destination.mkdir(parents=True, exist_ok=True)
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as source, destination.open("wb") as sink:
                    shutil.copyfileobj(source, sink)
        workspace_resolved = workspace.resolve()
        # Update exactly the files carried by the engine bundle. Never replace whole
        # tools/reference/.agents directories: they may also contain user helpers.
        updates = []
        for source in temp_root.rglob("*"):
            if not source.is_file():
                continue
            destination = workspace / source.relative_to(temp_root)
            try:
                destination.resolve().relative_to(workspace_resolved)
            except ValueError as exc:
                raise RuntimeError(f"unsafe engine refresh target: {destination}") from exc
            if destination.is_dir():
                raise RuntimeError(f"engine file conflicts with an existing directory: {destination}")
            rel = source.relative_to(temp_root).as_posix()
            if (previous_files and rel.startswith(("tools/", "reference/", "pipeline/", ".agents/"))
                    and rel not in previous_files and destination.is_file()
                    and destination.read_bytes() != source.read_bytes()):
                raise RuntimeError(f"New engine path collides with a workspace file: {rel}")
            updates.append((source, destination))
        # Retire only files owned by the previous verified release. This removes old
        # execution/test entrypoints after a rename without deleting user helpers.
        incoming = {source.relative_to(temp_root).as_posix() for source, _ in updates}
        retired = []
        for relative, expected in previous_files.items():
            if relative in incoming:
                continue
            if not (relative.startswith(("tools/", "pipeline/", "reference/", ".agents/")) or
                    relative in {"AGENTS.md", "bootstrap.py", "requirements.txt"}):
                raise RuntimeError("Unrecognized engine-owned retirement path: " + relative)
            target = (workspace / relative).resolve()
            if not target.is_relative_to(workspace_resolved) or not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != expected:
                raise RuntimeError("Obsolete managed file changed during refresh; preserve and review: " + relative)
            retired.append(target)
        updates.sort(key=lambda pair: pair[1] == baseline)
        replace_group(updates, retired)
        print(f"updated bundled medpaper engine {installed} -> {bundled}; project data preserved")
        return True
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)


def run_pipeline(workspace: Path, no_bootstrap: bool, refreshed: bool = False) -> int:
    if no_bootstrap:
        print(f"medpaper workspace ready: {workspace}")
        return 0
    uv = shutil.which("uv")
    venv_python = workspace / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if not venv_python.is_file():
        if not uv:
            raise RuntimeError("uv was not found on PATH; install uv before bootstrapping medpaper")
        command = [uv, "run", "--python", "3.13", "python", "bootstrap.py"]
    elif refreshed:
        if not uv:
            raise RuntimeError("uv was not found on PATH; it is required to refresh pinned dependencies")
        command = [uv, "run", "--python", "3.13", "python", "bootstrap.py"]
    else:
        command = [str(venv_python), "tools/wf.py", "status"]
    print(f"medpaper workspace: {workspace}")
    result = subprocess.run(command, cwd=workspace).returncode
    if result == 0 and command[-1] != "status":
        return subprocess.run([str(venv_python), "tools/wf.py", "status"], cwd=workspace).returncode
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="initialize or resume bundled medpaper pipeline")
    parser.add_argument("--workspace", type=Path, help="target workspace; defaults to cwd or cwd/medpaper-study")
    parser.add_argument("--no-bootstrap", action="store_true", help="extract only (for inspection/testing)")
    args = parser.parse_args()

    workspace = (args.workspace.expanduser() if args.workspace else default_workspace()).resolve()
    try:
        verify_skill_version()
        refreshed = False
        if not is_pipeline(workspace):
            extract_new(workspace)
            print(f"installed bundled medpaper pipeline {pipeline_version(workspace)} at {workspace}")
        else:
            refreshed = refresh_existing(workspace)
            print(f"resuming existing medpaper workspace at {workspace}")
        return run_pipeline(workspace, args.no_bootstrap, refreshed)
    except (OSError, RuntimeError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        print(f"medpaper launcher error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
