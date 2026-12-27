"""Numeric provenance.

Rule enforced here: a number may appear in the manuscript or in a table only if
executed code already wrote it to 03_analysis/results/*.json. This is what stops
plausible-looking statistics from being invented during writing.
"""
from __future__ import annotations

import json
import re
from decimal import Decimal

from .. import xlsxlite
from . import Ctx, Result, check

RESULTS_GLOB = "03_analysis/results/*.json"
ALLOWLIST = "03_analysis/results/number_allowlist.tsv"

# Numbers that are conventions rather than findings.
CONVENTIONS = set()  # A small estimate or denominator is still a scientific finding.

CITE_RE = re.compile(r"\[@[^\]]*\]")
FENCE_RE = re.compile(r"```.*?```", re.S)
ARTIFACT_RE = re.compile(
    r"\b(?:supplementary\s+)?(?:fig(?:ure)?s?|tables?|panels?|appendix|eq(?:uation)?s?)\.?\s*"
    r"[A-Za-z]?\d+[A-Za-z]?(?:\s*[-,and]+\s*[A-Za-z]?\d+[A-Za-z]?)*",
    re.I,
)
NUM_RE = re.compile(r"(?<![\w.])([+\-−]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+\-]?\d+)?)(?![\w])")
P_RE = re.compile(r"\b[Pp]\s*([<>=≤≥])\s*(0?\.\d+(?:[eE][+-]?\d+)?)\b")


def normalize_grouping(text):
    # Strict three-digit groups only: never merge a comma-separated list or round a value.
    pattern=r"(?<![\w.,])([+\-−]?\d{1,3}(?:[,\u00a0\u2009\u202f]\d{3})+(?:\.\d+)?)(?!\w|\.\d|,\d)"
    return re.sub(pattern,lambda m:re.sub(r"[,\u00a0\u2009\u202f]","",m[0]),text)


# ---------------------------------------------------------------------------
# building the pool of legitimate values
# ---------------------------------------------------------------------------
def _walk(obj, sink: set[str]) -> None:
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        sink.add(_norm(obj))
        return
    if isinstance(obj, str):
        for m in NUM_RE.finditer(normalize_grouping(obj)):
            sink.add(_norm(m.group(1)))
        return
    if isinstance(obj, dict):
        for key, v in obj.items():
            if key != "environment":  # Versions, seeds and file hashes are not scientific findings.
                _walk(v, sink)
        return
    if isinstance(obj, (list, tuple)):
        for v in obj:
            _walk(v, sink)


def _norm(v) -> str:
    try:
        f = float(str(v).replace("−", "-"))
    except (TypeError, ValueError):
        return str(v)
    if f == int(f) and abs(f) < 1e15:
        return str(int(f))
    return repr(round(f, 10))


def _pool(ctx: Ctx) -> tuple[set[float], set[str], list[str]]:
    """-> (float pool, raw-string pool, source file names)"""
    strings: set[str] = set()
    sources: list[str] = []
    for p in ctx.glob(RESULTS_GLOB):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        sources.append(p.name)
        _walk(data, strings)
    floats: set[float] = set()
    for s in strings:
        try:
            floats.add(float(s))
        except ValueError:
            pass
    return floats, strings, sources


def _allowlist(ctx: Ctx) -> set[str]:
    allowed = set(CONVENTIONS)
    p = ctx.p(ALLOWLIST)
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            columns=line.split("\t")
            if len(columns)!=4 or columns[1]!="constant" or len(columns[3].strip())<20:
                continue  # old free-number allowlists cannot authorize invented evidence
            from ..packagefreeze import _safe_path
            try:
                _,source=_safe_path(ctx.project,columns[2])
                if source.is_file() and columns[0] in source.read_text(encoding="utf-8"):
                    allowed.add(columns[0])
            except (OSError,ValueError): pass
    return allowed


def _matches(token: str, floats: set[float], strings: set[str]) -> bool:
    if token in strings:
        return True
    try:
        val = float(token.replace("−", "-"))
    except ValueError:
        return False
    if val in floats:
        return True
    # Tolerate rounding to the precision the author displayed.
    dp = -Decimal(token.replace("−", "-")).as_tuple().exponent
    for f in floats:
        if (f < 0) != (val < 0) and f != 0 and val != 0:
            continue
        if round(f, dp) == val:
            return True
        if dp == 0 and abs(f - val) < 0.5 and f != 0:
            return True
    return False


def _scrub(text: str) -> str:
    text=normalize_grouping(text)
    from ..displayrefs import scrub
    text = scrub(text)
    text = FENCE_RE.sub(" ", text)
    text = CITE_RE.sub(" ", text)
    text = ARTIFACT_RE.sub(" ", text)
    text = re.sub(r"\b[A-Za-z][A-Za-z0-9]*-\d+[A-Za-z]?\b", " ", text)  # codes, not measurements
    text = re.sub(r"^[ \t]*#{1,6}[ \t]+[^\r\n]*$", " ", text, flags=re.M)
    text = re.sub(r"\b(?:90|95|99)%\s*(?:CI|confidence interval)\b", "CI", text, flags=re.I)
    text = re.sub(r"\b(19|20)\d{2}\s*[-\u2013]\s*(19|20)?\d{2}\b", " ", text)  # not scrubbed values
    return text


def _offenders(text: str, floats, strings, allowed, p_values=None) -> list[tuple[int, str]]:
    bad: list[tuple[int, str]] = []
    for lineno, raw in enumerate(_scrub(text).splitlines(), start=1):
        def pvalue(match):
            op, token = match.groups()
            threshold = float(token)
            candidates = [f for f in (floats if p_values is None else p_values) if 0 <= f <= 1]
            ok = (any(f < threshold for f in candidates) if op == "<" else
                  any(f <= threshold for f in candidates) if op == "≤" else
                  any(f > threshold for f in candidates) if op == ">" else
                  any(f >= threshold for f in candidates) if op == "≥" else
                  _matches(token, set(candidates), {_norm(p) for p in candidates}))
            if token in allowed:
                ok = True  # Explicit Methods constants; bound findings pass no allowlist.
            if not ok:
                bad.append((lineno, "P" + op + token))
            return " "
        raw = P_RE.sub(pvalue, raw)
        # Formatted table cells use a threshold without the P label.
        if re.fullmatch(r"\s*[<≤]\s*0?\.\d+\s*", raw):
            raw = P_RE.sub(pvalue, "P" + raw.strip())
        for m in NUM_RE.finditer(raw):
            tok = m.group(1)
            if tok in allowed:
                continue
            if _matches(tok, floats, strings):
                continue
            bad.append((lineno, tok))
    return bad


def _prose_offenders(ctx, rel, text, floats, strings, allowed):
    """Carry typed Methods constants only through the exact composed source block.

    A Methods allowance must never become a Results/Abstract number exemption.
    Changed, duplicate or missing source blocks fail closed rather than borrowing it.
    """
    if not rel.endswith("full_manuscript.md"):
        return _offenders(text, floats, strings, allowed)
    from ..manuscript_scope import blank_spans, chapter_names, chapters
    references = chapter_names({"References", "Reference", "Bibliography"}, ctx.project, rel)
    text = blank_spans(text, [(start, end) for title, start, _, end in chapters(text)
                             if title in references])
    source = ctx.p("07_manuscript/methods.md")
    block = source.read_text(encoding="utf-8").strip() if source.is_file() else ""
    if not block or text.count(block) != 1:
        # Only unchanged accepted paragraphs in one journal Methods section.
        if rel.startswith("08_submission/integration/") and block:
            matches = list(re.finditer(r"(?m)^# Methods\s*$", text))
            if len(matches) == 1:
                lo = matches[0].end()
                end = re.search(r"(?m)^# [^#]", text[lo:])
                hi = lo + end.start() if end else len(text)
                constants = _allowlist(ctx)
                paragraphs = [part.strip() for part in re.split(r"\n\s*\n", block)
                              if part.strip() and not part.lstrip().startswith("#")]
                spans = []
                for part in paragraphs:
                    if text.count(part) == 1:
                        at = text.find(part, lo, hi)
                        if at >= 0: spans.append((at, at+len(part)))
                if spans:
                    offenders=[]; pos=0
                    for lo, hi in sorted(spans):
                        for start, stop, allowed_values in ((pos,lo,set()),(lo,hi,constants)):
                            offenders.extend((line+text[:start].count("\n"), token)
                                for line,token in _offenders(text[start:stop],floats,strings,allowed_values))
                        pos=hi
                    offenders.extend((line+text[:pos].count("\n"),token)
                        for line,token in _offenders(text[pos:],floats,strings,set()))
                    return offenders
        return _offenders(text, floats, strings, set())
    start = text.index(block); end = start + len(block)
    pieces = ((text[:start], set(), 0),
              (text[start:end], _allowlist(ctx), text[:start].count("\n")),
              (text[end:], set(), text[:end].count("\n")))
    return [(line + offset, token) for part, constants, offset in pieces
            for line, token in _offenders(part, floats, strings, constants)]


# ---------------------------------------------------------------------------
# checks
# ---------------------------------------------------------------------------
@check("numbers_have_provenance")
def numbers_have_provenance(ctx: Ctx) -> Result:
    source = ctx.spec.get("source", "markdown")
    if source != "tables":
        rel = ctx.spec["path"]
        if not ctx.p(rel).exists():
            if ctx.spec.get("optional", False):
                return Result(True, "numbers_have_provenance", f"{rel}: optional file absent")
            return Result(False, "numbers_have_provenance", f"{rel} missing")

    floats, strings, sources = _pool(ctx)
    if not sources:
        return Result(
            False,
            "numbers_have_provenance",
            f"no result files under {RESULTS_GLOB}",
            ["Analysis code must dump every reported statistic to JSON before any prose is written."],
        )
    allowed = _allowlist(ctx) if source != "tables" and rel.endswith(("methods.md","supplementary_methods.md")) else set()
    if source == "tables":
        offenders = []
        for p in ctx.glob("04_tables/main/*.xlsx") + ctx.glob("04_tables/supplementary/*.xlsx"):
            try:
                cells = xlsxlite.numeric_cell_values(p)
            except PermissionError as exc:
                return Result(False,"numbers_have_provenance",f"Workbook IO pending: {p.name}: {exc}",
                              ["Close or finish saving this workbook in Excel, then rerun the check; do not regenerate data or mark provenance passed."])
            except Exception as exc:  # noqa: BLE001 - report, do not crash the gate
                return Result(False, "numbers_have_provenance", f"cannot read {p.name}: {exc}")
            for sheet, ref, val in cells:
                from ..claims import table_unit_constants
                try: constants=table_unit_constants(ctx.project,p,sheet,ref,val)
                except (OSError,ValueError,KeyError,TypeError,StopIteration) as exc:
                    return Result(False,"numbers_have_provenance",f"{p.name}[{sheet}]!{ref}: {exc}")
                if _offenders(str(val), floats, strings, allowed|constants):
                    offenders.append(f"{p.name}[{sheet}]!{ref}={val}")
        from ..claims import validate_tables
        offenders.extend(validate_tables(ctx.project, ctx.glob("04_tables/main/*.xlsx") + ctx.glob("04_tables/supplementary/*.xlsx")))
        if offenders:
            uniq = sorted(set(offenders))
            return Result(
                False,
                "numbers_have_provenance",
                f"{len(uniq)} table value(s) not traceable to results JSON: " + "; ".join(uniq[:8]),
                [
                    "Tables must be generated from 03_analysis/results/*.json, not retyped.",
                    f"If a value is a legitimate constant, add it to {ALLOWLIST} with a reason.",
                ],
            )
        return Result(True, "numbers_have_provenance", f"all table values trace to {len(sources)} result file(s)")

    from ..journalspec import admin_scrub
    from ..sourceclaims import mask
    masked, external_problems = mask(ctx.project,rel,ctx.read(rel))
    if external_problems:
        return Result(False,"numbers_have_provenance","; ".join(external_problems[:8]))
    bad = _prose_offenders(ctx, rel, admin_scrub(masked, ctx.project, rel), floats, strings, allowed)
    if bad:
        shown = "; ".join(f"line {ln}: {tok}" for ln, tok in bad[:10])
        return Result(
            False,
            "numbers_have_provenance",
            f"{rel}: {len(bad)} number(s) with no provenance -> {shown}",
            [
                "Every statistic must already exist in 03_analysis/results/*.json, written by executed code.",
                "Own findings require executed facts; cited numbers require exact full-text source_claims. Only documented Methods constants use the typed allowlist.",
                "Do not fix this by rounding differently. Re-run the analysis and dump the value.",
            ],
        )
    from ..claims import validate_prose
    problems = validate_prose(ctx.project, rel, ctx.read(rel))
    return Result(not problems, "numbers_have_provenance", "; ".join(problems[:8]) or
                  f"{rel}: numeric source checks passed; clinical interpretation still requires scientific review")


@check("numbers_cross_match")
def numbers_cross_match(ctx: Ctx) -> Result:
    """Numbers attributed to 'Table N' in Results must actually appear in Table N."""
    rel = "07_manuscript/results.md"
    if not ctx.p(rel).exists():
        return Result(False, "numbers_cross_match", f"{rel} missing")
    try:
        plan = ctx.read_json("01_protocol/artifact_plan.json")
    except Exception:  # noqa: BLE001
        return Result(False, "numbers_cross_match", "artifact_plan.json unreadable")

    from ..displayrefs import callouts
    from ..manuscript_scope import prose_sentences
    table_files: dict[str, set[str]] = {}
    workbooks = {}
    for entry in plan.get("main_tables", []) + plan.get("supp_tables", []):
        label = str(entry.get("id", "")).strip()
        fp = entry.get("file")
        if not label or not fp:
            continue
        p = ctx.p(fp)
        try:
            # Supplementary tables share a workbook. Keep a separate pool for
            # each declared sheet, reading the workbook only once.
            if p not in workbooks:
                workbooks[p] = xlsxlite.Workbook(p)
            book = workbooks[p]
            sheet = book.sheet(entry["sheet"]) if entry.get("sheet") else (
                book.sheets[0] if len(book.sheets) == 1 else None)
            if sheet is None:
                return Result(False, "numbers_cross_match", f"{label}: select the exact sheet in {fp}")
            table_files[label.casefold()] = {
                match[1].replace("−", "-") for cell in sheet.cells if cell.value
                for match in NUM_RE.finditer(_scrub(str(cell.value)))}
        except Exception as exc:  # noqa: BLE001 - unreadable values cannot prove agreement
            return Result(False, "numbers_cross_match", f"{label}: cannot read {fp}: {exc}")

    if not table_files:
        return Result(False, "numbers_cross_match", "no rendered tables found to cross-match against")

    text = CITE_RE.sub(" ", FENCE_RE.sub(" ", ctx.read(rel)))
    problems: list[str] = []
    checked = 0
    # Keep independently cited clauses distinct. A value in the second table
    # cannot support the first clause just because they share a sentence.
    for sent in (part for sentence in prose_sentences(text) for part in sentence.split(";")):
        refs = {f"Table {number}" for kind, number, _ in callouts(sent) if kind == "Table"}
        if not refs:
            continue
        missing = [ref for ref in sorted(refs) if ref.casefold() not in table_files]
        if missing:
            problems.append("No matching rendered table: " + ", ".join(missing))
            continue
        pool = set().union(*(table_files[ref.casefold()] for ref in refs))
        floats = {float(value) for value in pool}
        checked += 1
        for m in NUM_RE.finditer(_scrub(sent)):
            if not _matches(m[1], floats, pool):
                problems.append(f"{m[1]} absent from cited {', '.join(sorted(refs))}")
    if problems:
        uniq = sorted(set(problems))
        return Result(
            False,
            "numbers_cross_match",
            f"{len(uniq)} mismatch(es): " + "; ".join(uniq[:8]),
            ["Either the sentence cites the wrong table or the table was built from different values."],
        )
    return Result(
        True,
        "numbers_cross_match",
        f"{checked} table-citing sentence(s) agree with the rendered tables",
    )
