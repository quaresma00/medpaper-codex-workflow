"""Install the verified release as the user's discoverable Codex medpaper skill."""
from __future__ import annotations

import argparse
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
        from medpaper_launcher import verified_members, replace_group
        verified_members(zf)
        version = tomllib.loads(zf.read("medpaper-codex/pipeline/pipeline.toml").decode("utf-8"))["meta"]["version"]
        launcher = zf.read("medpaper-codex/tools/medpaper_launcher.py")
        template = zf.read("medpaper-codex/reference/global-medpaper-skill.md").decode("utf-8")
    skill = template.replace("{{VERSION}}", str(version))
    if f'  version: "{version}"' not in skill.splitlines():
        raise ValueError("Release skill metadata does not match the engine")
    target.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".medpaper-install-", dir=target) as folder:
        staging = Path(folder)
        (staging / "SKILL.md").write_bytes(skill.encode("utf-8"))
        (staging / "start_medpaper.py").write_bytes(launcher)
        shutil.copyfile(archive, staging / archive.name)
        updates = []
        for source, relative in ((archive.name, "assets/medpaper-codex-ready.zip"),
                                 ("start_medpaper.py", "scripts/start_medpaper.py"), ("SKILL.md", "SKILL.md")):
            dest = target / relative
            if not dest.resolve().is_relative_to(target):
                raise ValueError("Skill destination resolves outside the selected directory")
            updates.append((staging / source, dest))
        replace_group(updates)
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
