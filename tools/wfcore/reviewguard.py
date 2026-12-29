"""Small source snapshots and exact report ingestion; not a host security sandbox."""
from __future__ import annotations

import re
from pathlib import Path

from .packagefreeze import _sha256, _safe_path

ROOTS = ("00_input", "01_protocol", "03_analysis/code", "03_analysis/results",
         "04_tables", "05_figures", "06_refs", "07_manuscript", "08_submission")
SKIP = {"__pycache__", "releases", "review_packages", "journal_archives", "cache", "fulltext"}


def snapshot(project: Path) -> dict[str, str]:
    # No patient data, external data sources or full-text library rereads. The review's
    # selected inputs separately bind any full texts actually supplied to the reviewer.
    files = {}
    from .revision import _regular_files
    for root in ROOTS:
        directory = project / root
        if directory.is_symlink() or directory.is_junction():
            raise ValueError("Independent review source cannot be a linked directory: " + root)
        if not directory.is_dir():
            continue
        links = set()
        for path, relative, _ in _regular_files(directory, skip=lambda rel, name: name in SKIP,
                include_file=lambda rel: not Path(rel).name.startswith("~$") and Path(rel).suffix.lower() not in {".pyc", ".log", ".tmp"},
                skipped_links=links):
            rel = f"{root}/{relative}"
            files[rel] = _sha256(_safe_path(project, rel)[1])
        if links:
            raise ValueError("Independent review source contains unbound links: " + ", ".join(sorted(links)[:8]))
    return files


def differences(before, current):
    return {k: sorted(v) for k, v in {
        "added": current.keys() - before.keys(), "removed": before.keys() - current.keys(),
        "modified": {p for p in before.keys() & current.keys() if before[p] != current[p]}
    }.items() if v}


def verify(project: Path, before: dict[str, str]) -> None:
    drift = differences(before, snapshot(project))
    if drift:
        detail = " | ".join(f"{k} ({len(v)}): {', '.join(v[:8])}" for k,v in drift.items())
        raise ValueError("Files changed during independent reading; restart or prepare current revalidation: " + detail)


def extract(raw: str) -> str:
    """Accept the actual supplied Markdown reply, never search host/thread state JSON."""
    start, end = "<<<REPORT>>>", "<<<END>>>"
    if start in raw or end in raw:
        if raw.count(start) != 1 or raw.count(end) != 1 or raw.index(end) < raw.index(start):
            raise ValueError("Expected exactly one complete <<<REPORT>>> ... <<<END>>> block")
        return raw.split(start, 1)[1].split(end, 1)[0]
    if raw.lstrip().startswith(("{", "[")) or not re.search(r"(?m)^#{1,3}\s", raw):
        raise ValueError("Supply the actual Markdown report, not a host state or report summary")
    return raw
