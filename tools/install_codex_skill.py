"""Install the verified release as the user's discoverable Codex medpaper skill."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def install(archive, target):
    archive, target = Path(archive).resolve(), Path(target).resolve()
    with zipfile.ZipFile(archive) as zf:
        from medpaper_launcher import safe_members
        safe_members(zf)
        if zf.testzip():
            raise ValueError("Release archive is corrupt")
        version = tomllib.loads(zf.read("medpaper-codex/pipeline/pipeline.toml").decode("utf-8"))["meta"]["version"]
        baseline = json.loads(zf.read("medpaper-codex/.medpaper-engine.json"))
        for rel, digest in baseline["files"].items():
            if hashlib.sha256(zf.read("medpaper-codex/" + rel)).hexdigest() != digest:
                raise ValueError("Release engine bytes differ from their baseline")
        launcher = zf.read("medpaper-codex/tools/medpaper_launcher.py")
        template = zf.read("medpaper-codex/reference/global-medpaper-skill.md").decode("utf-8")
    skill = template.replace("{{VERSION}}", str(version))
    target.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".medpaper-install-", dir=target) as folder:
        staging = Path(folder)
        (staging / "SKILL.md").write_text(skill, encoding="utf-8")
        (staging / "start_medpaper.py").write_bytes(launcher)
        shutil.copyfile(archive, staging / archive.name)
        for source, relative in (("SKILL.md", "SKILL.md"), ("start_medpaper.py", "scripts/start_medpaper.py"),
                                 (archive.name, "assets/medpaper-codex-ready.zip")):
            dest = target / relative
            if not dest.resolve().is_relative_to(target):
                raise ValueError("Skill destination resolves outside the selected directory")
            dest.parent.mkdir(parents=True, exist_ok=True)
            (staging / source).replace(dest)
    print(f"Installed Codex medpaper {version} at {target}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=ROOT / "dist/medpaper-codex-ready.zip")
    parser.add_argument("--target", type=Path, default=Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "skills/medpaper")
    args = parser.parse_args()
    install(args.archive, args.target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
