"""Publication labels are not measurements. Alias roles are narrowly scoped and sourced."""
import re

SUPPLEMENT_HEADINGS = frozenset(
    prefix + heading
    for prefix in ("", "list of ")
    for heading in ("supplemental digital content", "supplementary material", "supplementary materials",
                    "supplemental material", "supplemental materials", "supplementary files",
                    "supplemental files", "supplementary information", "supporting information")
)
# Document labels may contain nonbreaking spaces, but never cross a paragraph
# boundary or swallow the beginning of a percentage, decimal, ratio or quantity.
_SPACE = r"[^\S\r\n]+"
_SUPPLEMENT = rf"(?:Supplemental{_SPACE}(?:Digital{_SPACE}Content|File)|Supporting{_SPACE}Information)"
_MEASUREMENT = (
    r"(?![.,]\d|[^\S\r\n]*(?:[%‰/]|[–—−-]\s*\d|\b(?:patients?|participants?|people|subjects?|"
    r"individuals?|cases?|events?|records?|samples?|visits?|days?|years?|months?|hours?|"
    r"mg|g|kg|mL|mmol|mmHg|points?|per)\b))"
)
LABEL = re.compile(
    rf"\b(?:{_SUPPLEMENT}{_SPACE}S?[1-9][0-9]*\b{_MEASUREMENT}|"
    r"(?:Online Resource|Supplementary (?:File|Material|Methods)|Appendix|Panel|Figure|Fig\.|Table)"
    r"\s+[A-Z]?\d+[A-Za-z]?\b)", re.I)
ROLES={"supplementary_methods":"Supplementary Methods","supplementary_tables":"Supplementary tables","supplementary_figures":"Supplementary figures"}

def aliases(target):
    rows=target.get("display_reference_aliases",{})
    if not isinstance(rows,dict): raise ValueError("Display reference aliases must map publication labels to explicit supplement roles")
    if rows and not target.get("display_reference_rule_source"): raise ValueError("Display reference aliases need the journal's official source")
    if any(not LABEL.fullmatch(key) or value not in ROLES for key,value in rows.items()): raise ValueError("Only recognized numbered publication labels and supplement roles can be aliased, never a scientific value")
    return rows

def normalize(text,target):
    def name(label):
        return " ".join(label.casefold().split())
    mapping = {}
    for key, role in aliases(target).items():
        if mapping.setdefault(name(key), ROLES[role]) != ROLES[role]:
            raise ValueError("Conflicting supplement roles for the same publication label")
    return LABEL.sub(lambda m: mapping.get(name(m[0]), m[0]), text) if mapping else text

_TABLE_SERIES = re.compile(
    r"\b(?:(supplementary|supplemental|suppl\.?)\s+)?tables\s*(S?\d{1,4})"
    r"(?:\s*(?:[-–—−]|to)\s*(S?\d{1,4})|((?:\s*,\s*S?\d{1,4})*,?\s+(?:and|&)\s+S?\d{1,4}))"
    r"\b(?!\.\d|\s*%)", re.I)


def scrub(text): return LABEL.sub(" ", _TABLE_SERIES.sub(" ", text))


_CALL = re.compile(
    r"\b(?:(supplementary|supplemental|suppl\.?)\s+)?(figures?|figs?\.?|tables?)\s*(S?\d+)([A-Z])?\b", re.I)
_PANEL_TAIL = re.compile(
    r"(?P<range>\s*(?:[-–—−]|(?i:\bto\b))\s*)?(?(range)|(?:\s*,\s*(?:and\s+)?|\s+(?:and|&)\s+))"
    r"(?P<num>[Ss]?\d+)?(?P<panel>[A-Z]|(?(range)[a-z]|[b-z]))\b(?!\s*[=<>≤≥])")


def callouts(text):
    """Read bracketed and in-prose Figure 1A–C, 1A–1C or Fig. S1A, B and C callouts."""
    from .manuscript_scope import blank_spans, chapters
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.split(r"(?mi)^#\s+(?:References|Figure legends)\s*$", text)[0]
    # A directory of files must not satisfy a missing in-prose figure/table callout.
    if re.search(r"(?mi)^ {0,3}#\s+\**(?:list of |supplement|supporting )",text):
        text = blank_spans(text, ((start,end) for title,start,_,end in chapters(text)
                                  if title.strip("* :") in SUPPLEMENT_HEADINGS))
    for match in _CALL.finditer(text):
        kind = "Figure" if match[2].casefold().startswith("fig") else "Table"
        number = match[3].upper()
        if match[1] and not number.startswith("S"):
            number = "S" + number
        series = _TABLE_SERIES.match(text, match.start()) if kind == "Table" else None
        if series:
            prefix = "S" if number.startswith("S") else ""
            if series[3]:
                first, last = int(number.lstrip("S")), int(series[3].upper().lstrip("S"))
                if last < first or (not prefix and series[3].upper().startswith("S")):
                    # Preserve the actual two endpoints for numbering/order checks.
                    yield kind, number, []
                    yield kind, series[3].upper() if series[3].upper().startswith("S") else prefix + str(last), []
                else:
                    for i in range(first, last+1):
                        yield kind, prefix + str(i), []
            else:
                yield kind, number, []
                for item in re.findall(r"S?\d+",series[4].upper()):
                    yield kind, item if item.startswith("S") else prefix + item, []
            continue
        panels = [match[4].upper()] if match[4] and kind == "Figure" else []
        end = match.end()
        while panels and (tail := _PANEL_TAIL.match(text, end)):
            if tail["num"] and tail["num"].upper() != number:
                break
            letter = tail["panel"].upper()
            if tail["range"]:
                if letter < panels[-1]:
                    panels.append(f"{panels[-1]}–{letter} (reversed)")
                    break
                panels.extend(chr(i) for i in range(ord(panels[-1])+1, ord(letter)+1))
            else:
                panels.append(letter)
            end = tail.end()
        yield kind, number, panels


def panel_callout_problems(plan, calls, *, coverage=False):
    problems = []
    for group in ("main_figures", "supp_figures"):
        for entry in plan.get(group, []):
            figure = entry["id"]
            mentions = [panels for kind, number, panels in calls if f"{kind} {number}" == figure]
            declared = entry.get("panels", [])
            expected = {str(panel.get("label", "") if isinstance(panel, dict) else panel).strip("() ").upper()
                        for panel in declared}
            observed = {letter for panels in mentions for letter in panels}
            if observed - expected:
                problems.append(f"{figure}: unknown panel callouts {', '.join(sorted(observed-expected))}")
            if coverage and observed and all(mentions) and expected - observed:
                problems.append(f"{figure}: missing panel callouts {', '.join(sorted(expected-observed))}")
    return problems
