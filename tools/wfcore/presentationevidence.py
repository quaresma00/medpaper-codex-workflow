"""Narrow, source-checked presentation changes. No blanket section exemptions."""
from __future__ import annotations

import hashlib
import json
import re
from xml.etree import ElementTree as ET

from .packagefreeze import _sha256

AUTHOR = "00_input/author_info.json"
PRE = "08_submission/integration/prepolish/"


def _read(project, path):
    source = project / path
    return json.loads(source.read_text(encoding="utf-8")) if source.is_file() else {}


def snapshot_problem(project, revision, baseline, current, changed):
    """A new prepolish snapshot describes pre-edit files from THIS feedback round."""
    from text.polish import CANONICAL_ORDER, facts
    pending = {r for r in changed if r.startswith(PRE)}
    if not pending:
        return ""
    record = _read(project, PRE + "facts.json")
    sources = record.get("source_hashes", {})
    round_id = revision.get("round_id")
    if (not round_id or record.get("round_id") != round_id or not sources
            or not isinstance(sources, dict) or set(sources) - set(CANONICAL_ORDER)
            or set(record.get("files", {})) != set(sources)):
        return "prepolish: use polish.py snapshot --new-round before editing the current sources"
    identity = hashlib.sha256(json.dumps({"round": round_id, "sources": sources}, sort_keys=True).encode()).hexdigest()
    if record.get("snapshot_id") != identity:
        return "prepolish: snapshot identity mismatch"
    expected = {PRE + "facts.json"}
    for rel, digest in sources.items():
        copy = PRE + rel.rsplit("/", 1)[1]
        expected.add(copy)
        if (not digest or baseline.get(rel) != digest or current.get(copy) != digest
                or facts((project / copy).read_text(encoding="utf-8")) != record["files"][rel]):
            return f"{rel}: prepolish facts do not match the pre-edit revision baseline"
    if pending - expected or any(r in baseline and revision.get("presentation_baseline", {}).get(r, {}).get("text")
                                 and r not in sources for r in CANONICAL_ORDER):
        return "prepolish: missing baseline source or unregistered snapshot change"
    return ""


_COI_LABEL = re.compile(r"(?i)^(?:conflicts? of interests?|competing interests?|conflicts?)"
                        r"(?:\s+statement)?(?:\s*:\s*(.*))?$")
_NONE = re.compile(
    r"(?i)(?:none(?: declared| reported)?|nothing to disclose|"
    r"(?:(?:(?:all|the) authors|authors|we) (?:report|disclose|have|declare(?: that (?:they|we) have)?) |there (?:is|are) )?"
    r"no (?:conflicts? of interests?|competing interests?|conflicts?)(?: to (?:declare|disclose|report)| (?:are |were |is )?(?:declared|reported))?)\.?"
)


def _clean(line):
    return re.sub(r"^#{1,6}\s+", "", line.strip()).replace("**", "").strip()


def _declarations(lines):
    declarations = []
    for i, line in enumerate(lines):
        match = _COI_LABEL.fullmatch(_clean(line))
        if not match:
            continue
        if match[1]:
            declarations.append((i, match[1], line[:line.index(":") + 1]))
        else:
            j = next((k for k in range(i + 1, len(lines)) if lines[k].strip()), None)
            if j is not None:
                declarations.append((j, _clean(lines[j]), ""))
    return declarations


def _absent(value):
    value = _clean(value)
    label = _COI_LABEL.fullmatch(value)
    return bool(_NONE.fullmatch(label[1] if label and label[1] else value))


_ISSUE = re.compile(r"\s*\(?\bSuppl(?:ement)?\.?\s*([A-Za-z]?\d+)\b\)?", re.I)


def _verified_supplement(project, line, match):
    """Verify the issue in the matching article's source XML, not just a CSL sidecar."""
    from . import refproof
    def words(value):
        return " ".join(re.findall(r"\w+", str(value).casefold()))
    library = _read(project, "06_refs/library.json")
    matches = []
    for entry in library.get("entries", []):
        title = words(entry.get("title", ""))
        doi = str(entry.get("doi") or "").strip()
        if ((len(title) >= 12 and f" {title} " in f" {words(line)} ")
                or (doi and re.search(r"(?<![\w.])" + re.escape(doi) + r"(?=[\s.,;)]|$)", line, re.I))):
            matches.append(entry)
    if len(matches) != 1:
        return False
    entry = matches[0]
    key = entry.get("citekey")
    if not key or not refproof.validate_local_proof(project, {key})[0]:
        return False
    evidence = _read(project, "06_refs/verified.json")["records"][key]["evidence"]
    payload = project / evidence["cache_file"]
    if _sha256(payload).casefold() != evidence["payload_sha256"].casefold():
        return False
    articles = [art for art in ET.parse(payload).iter("PubmedArticle")
                if art.findtext("MedlineCitation/PMID") == str(entry.get("pmid"))]
    if len(articles) != 1:
        return False
    journal = articles[0].find("MedlineCitation/Article/Journal/JournalIssue")
    if journal is None:
        return False
    issue, volume = journal.findtext("Issue", "").strip(), journal.findtext("Volume", "").strip()
    year = str(entry.get("year", "")).strip()
    found = _ISSUE.search(issue)
    return bool(found and found[1].casefold() == match[1].casefold() and volume and year
                and words(entry.get("issue", "")) == words(issue)
                and str(entry.get("volume", "")) == volume
                and re.search(r"\b" + re.escape(year) + r"\b.*\b" + re.escape(volume) + r"\s*$", line[:match.start()]))


def _bibliography(lines, names):
    start = next((i for i, s in enumerate(lines) if _clean(s).casefold() in names), None)
    if start is None:
        return []
    out = []
    for index in range(start + 1, len(lines)):
        line = lines[index]
        if line.startswith(("#", "word/")) or _clean(line).casefold() in names:
            break
        if line.strip():
            out.append(index)
    return out


def compare(project, rel, prior, new, baseline, current):
    """Normalize only proven spans and leave all surrounding prose in the ordinary checks."""
    from .journalspec import aliases, load
    before, after = prior.splitlines(), new.splitlines()
    issue = ""
    left, right = _declarations(before), _declarations(after)
    if [v for _, v, _ in left] != [v for _, v, _ in right]:
        fact = _read(project, AUTHOR).get("conflicts")
        if (len(left) != 1 or len(right) != 1 or not isinstance(fact, str)
                or not baseline.get(AUTHOR) or baseline[AUTHOR] != current.get(AUTHOR)
                or not all(_absent(value) for value in (fact, left[0][1], right[0][1]))):
            issue = f"{rel}: reconcile the conflicts statement with confirmed author facts at S21/S24"
        if len(left) != 1 or len(right) != 1:
            return prior, new, issue
        for rows, (i, _, prefix) in ((before, left[0]), (after, right[0])):
            rows[i] = prefix + " declaration_under_separate_check"
    if _ISSUE.search(new):
        labels = {"references", aliases(load(project)).get("References", "References").casefold()}
        for i, j in zip(_bibliography(before, labels), _bibliography(after, labels)):
            if before[i] == after[j]:
                continue
            hit = _ISSUE.search(after[j])
            if not hit or _ISSUE.search(before[i]):
                continue
            reduced = after[j][:hit.start()] + after[j][hit.end():]
            if (re.sub(r"\s+", "", reduced) == re.sub(r"\s+", "", before[i])
                    and _verified_supplement(project, after[j], hit)):
                after[j] = before[i]
    return "\n".join(before), "\n".join(after), issue
