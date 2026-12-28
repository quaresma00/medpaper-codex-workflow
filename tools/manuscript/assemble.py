#!/usr/bin/env python3
"""Assemble the canonical medical manuscript in a fixed, testable order."""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))


def project_root() -> Path:
    raw = os.environ.get("MEDPAPER_PROJECT")
    return Path(raw).resolve() if raw else ROOT / "project"


def read_required(project: Path, rel: str) -> str:
    path = project / rel
    if not path.is_file() or not path.read_text(encoding="utf-8", errors="replace").strip():
        raise ValueError(f"missing or empty: project/{rel}")
    return path.read_text(encoding="utf-8", errors="replace").strip()


HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)\s*$")
ALIASES = {
    "Methods": {"materials and methods", "patients and methods", "subjects and methods"},
    "Declarations and Statements": {"declarations", "statements and declarations", "statements"},
    "Figure legends": {"figure captions", "figure legend"},
}


def normalize_h1(text: str, expected: str) -> str:
    """Canonicalize only a chapter label. Keep distinct medical subheadings."""
    lines = text.strip().lstrip("\ufeff").splitlines()
    names = {expected.casefold(), *ALIASES.get(expected, set())}
    leading = True
    nested = False
    body = []
    for line in lines:
        head = HEADING.fullmatch(line.strip())
        if head:
            label = head[2].strip(" #*_:").casefold()
            if leading and label in names:
                body.clear()
                continue
            # A genuine subheading written as H1 should not replace the chapter.
            if head[1] == "#":
                nested = True
            if nested and len(head[1]) < 6:
                line = "#" + line.strip()
        if line.strip():
            leading = False
        body.append(line)
    pending = None
    for line in body:
        if not line.strip():
            continue
        head = HEADING.fullmatch(line.strip())
        if head and pending:
            if head[2].strip(" #*_:").casefold() == pending[2].strip(" #*_:").casefold():
                raise ValueError(f"repeated adjacent heading in {expected}: {head[2]}")
            if len(head[1]) <= len(pending[1]) and expected != "Figure legends":
                raise ValueError(f"empty manuscript subsection: {pending[2]}")
        pending = head
    if expected != "Figure legends" and (pending or not any(line.strip() for line in body)):
        raise ValueError(f"empty manuscript section: {expected}")
    return "\n".join([f"# {expected}", *body]).strip()


def selected_title(text: str) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) != 1 or not lines[0].startswith("# ") or lines[0].startswith("## "):
        raise ValueError("project/07_manuscript/title.md must contain exactly one level-1 heading")
    title = re.sub(r"^#\s+", "", lines[0]).strip()
    if len(re.findall(r"[A-Za-z][A-Za-z'-]*", title)) < 5:
        raise ValueError("selected title is too short to identify the study")
    if re.search(r"\b(?:untitled|working title|title here|todo|tbd)\b", title, re.I):
        raise ValueError("selected title contains placeholder text")
    return title


def validate_keywords(text: str) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) != 1 or not re.match(r"^keywords\s*:", lines[0], re.I):
        raise ValueError("keywords.md must be one line beginning 'Keywords:'")
    payload = re.sub(r"^keywords\s*:\s*", "", lines[0], flags=re.I)
    if any(ch in payload for ch in "/;&"):
        raise ValueError("keywords must use commas only; '/', ';' and '&' are forbidden")
    items = [x.strip() for x in payload.split(",") if x.strip()]
    if len(items) < 3 or len(items) > 6:
        raise ValueError(f"keywords must contain 3-6 comma-separated terms, found {len(items)}")
    if len({x.casefold() for x in items}) != len(items):
        raise ValueError("keywords contain duplicates")
    return "Keywords: " + ", ".join(items)


def assemble(project: Path) -> str:
    title = selected_title(read_required(project, "07_manuscript/title.md"))
    abstract = normalize_h1(read_required(project, "07_manuscript/abstract.md"), "Abstract")
    keywords = validate_keywords(read_required(project, "07_manuscript/keywords.md"))
    sections = [
        normalize_h1(read_required(project, "07_manuscript/introduction.md"), "Introduction"),
        normalize_h1(read_required(project, "07_manuscript/methods.md"), "Methods"),
        normalize_h1(read_required(project, "07_manuscript/results.md"), "Results"),
        normalize_h1(read_required(project, "07_manuscript/discussion.md"), "Discussion"),
    ]
    statements_path = project / "07_manuscript/statements.md"
    if statements_path.is_file():
        statements = read_required(project, "07_manuscript/statements.md")
        sections.append(normalize_h1(statements, "Declarations and Statements"))
    legends = normalize_h1(read_required(project, "05_figures/legends.md"), "Figure legends")
    parts = [f"# {title}", abstract, keywords, *sections,
             "# References\n\n::: {#refs}\n:::", legends]
    return "\n\n".join(p.strip() for p in parts) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="assemble project/07_manuscript/full_manuscript.md")
    ap.add_argument("--check", action="store_true", help="fail if the current file differs")
    args = ap.parse_args()
    project = project_root()
    try:
        if not args.check:
            from wfcore.state import State
            if State(project).exists():
                from wfcore import earlyreview,sectionwriting
                problems = earlyreview.verify(project)
                problems += sectionwriting.problems(project,
                    ["methods","supplementary_methods","results","introduction","discussion","abstract"],
                    optional=["supplementary_methods"])
                if problems: raise ValueError("; ".join(problems))
        expected = assemble(project)
    except ValueError as exc:
        print(f"assemble: {exc}", file=sys.stderr)
        return 2
    output = project / "07_manuscript/full_manuscript.md"
    if args.check:
        if not output.is_file():
            print(f"assemble: missing {output}", file=sys.stderr)
            return 2
        if output.read_text(encoding="utf-8", errors="replace") != expected:
            print("assemble: full_manuscript.md differs from its gated source sections", file=sys.stderr)
            return 2
        print("canonical manuscript matches its source sections")
        return 0
    from wfcore.revision import guard_outputs
    from wfcore.claims import assembled_bindings
    from wfcore.readiness import atomic_json
    claim_payload = assembled_bindings(project, expected)
    claim_path = project / "07_manuscript/claim_bindings.json"
    guard_outputs(project, [output] + ([claim_path] if claim_payload is not None else []))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(expected, encoding="utf-8")
    if claim_payload is not None:
        atomic_json(claim_path, claim_payload)
    print(f"assembled canonical manuscript -> {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
