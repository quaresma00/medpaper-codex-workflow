"""Small manuscript locators: actual H1 chapters and conservative prose sentences."""
from __future__ import annotations

import re


def chapters(text):
    """Return H1 content spans; an Abstract's H2 Results is not the Results chapter."""
    headings = []
    fence = None
    offset = 0
    for line in text.splitlines(keepends=True):
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if marker:
            token = marker[1]
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
        elif fence is None:
            heading = re.match(r"^ {0,3}#\s+([^#\r\n].*?)\s*#*\s*$", line)
            if heading:
                headings.append((heading[1].strip().casefold(), offset, offset + len(line)))
        offset += len(line)
    return [(title, start, content, headings[i + 1][1] if i + 1 < len(headings) else len(text))
            for i, (title, start, content) in enumerate(headings)]


def chapter_names(names, project=None, rel=""):
    accepted = {name.casefold() for name in names}
    # A journal's aliases must not rename the scientific master.
    if project is not None and rel.startswith("08_submission/"):
        from .journalspec import aliases, load
        accepted.update(value.casefold().strip() for name, value in aliases(load(project)).items()
                        if name.casefold() in accepted)
    return accepted


def blank_spans(text, spans):
    """Preserve character offsets and source line numbers when excluding a block."""
    output = list(text)
    for start, end in spans:
        output[start:end] = ["\n" if char == "\n" else " " for char in text[start:end]]
    return "".join(output)


def prose_sentences(text):
    """Split adjacent assertions without separating decimals or common citation abbreviations."""
    # Match boundaries on a same-length masked copy, then return the original wording.
    protected = re.sub(r"\b(?:e\.g\.|i\.e\.|et\s+al\.|vs\.|Dr\.|Prof\.|Fig\.|Figs\.|Suppl\.|No\.)",
                       lambda match: match[0].replace(".", "\u2060"), text, flags=re.I)
    boundaries = list(re.finditer(r"[.!?](?:[\"'”’)]*)\s+|\n\s*\n", protected))
    start = 0
    pending = ""
    for end in [boundary.end() for boundary in boundaries] + [len(text)]:
        chunk = text[start:end].strip()
        if chunk:
            # Citation after sentence punctuation belongs to the prior assertion,
            # even when the next sentence follows that citation on the same line.
            leading = re.match(r"^(?:\[@[^\]]+\][ \t]*)+[.!?]?(?:\s+|$)", chunk) if pending else None
            if leading:
                pending += " " + leading[0].strip()
                chunk = chunk[leading.end():].strip()
            if chunk:
                if pending:
                    yield pending
                pending = chunk
        start = end
    if pending:
        yield pending
