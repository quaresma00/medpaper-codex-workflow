"""Localize displayed numbers to executed facts and fields, before checking coverage."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .checks.numbers import INTERVAL_LABEL, NUM_RE, P_RE, _matches, _offenders, _scrub, normalize_grouping


@dataclass
class Number:
    start: int
    end: int
    token: str
    bundle: int
    role: str = ""
    percent: bool = False

    @property
    def percentage_point(self):
        return self.percent and self.role not in _ENDS


def field_role(field):
    name = field.casefold()
    if name in {"p", "p_value", "pvalue", "adjusted_p", "q_value"}:
        return "p"
    if re.search(r"(?:^|_)(?:lower|low|lcl|lci|lwr|lower_ci|ci_l|ci_lo|ci_lower_bound)$", name):
        return "ci_low"
    if re.search(r"(?:^|_)(?:upper|high|ucl|uci|upr|upper_ci|ci_u|ci_hi|ci_upper_bound)$", name):
        return "ci_high"
    if name in {"q1", "p25", "q25", "first_quartile", "min", "minimum"}:
        return "range_low"
    if name in {"q3", "p75", "q75", "third_quartile", "max", "maximum"}:
        return "range_high"
    if name in {"estimate", "point", "point_estimate", "effect", "mean", "median", "hr", "or", "rr", "auc"}:
        return "estimate"
    if name in {"percentage", "pct", "percent", "weighted_percentage", "weighted_percent"}:
        return "percent"
    if name in {"denominator", "total", "available", "n_total", "d"}:
        return "denominator"
    if name in {"numerator", "events", "cases", "n_events"}:
        return "numerator"
    if name in {"n", "count", "sample_size", "unweighted_n"}:
        return "count"
    return ""


_LOW = r"\b(?:lower|low|lcl)\b"
_HIGH = r"\b(?:upper|high|ucl)\b"
_BOUND = re.compile(r"\b(?:lcl|ucl|(?:upper|lower)\s+(?:bound|limit|CI|confidence|credible|prediction))\b", re.I)
_ENDS = {"ci_low", "ci_high", "range_low", "range_high"}


def numbers(text, *, context_spans=(), header=""):
    """Keep local positions. Link a point with its bounds, and counts with their bases."""
    if header:
        from .proportions import table_percentage_text
        text = table_percentage_text(text, header)
    line = _scrub(text)
    p_values = {m.start(2): m[0] for m in P_RE.finditer(line)}
    if re.fullmatch(r"\s*[<≤]\s*0?\.\d+\s*", line):
        p_values[NUM_RE.search(line).start()] = "P" + line.strip()
    slots = []
    for m in NUM_RE.finditer(line):
        if any(a <= m.start() and m.end() <= b for a, b in context_spans):
            continue
        p = p_values.get(m.start())
        item = Number(m.start(), m.end(), p or m[1], len(slots), "p" if p else "",
                      bool(re.match(r"\s*%", line[m.end():])))
        if not p and re.search(r"\bn\s*=\s*$", line[:m.start()], re.I):
            item.role = "count"
        slots.append(item)
    if len(slots) == 1 and not slots[0].role:
        hint = header or line[:slots[0].start]
        endpoint = _BOUND.search(hint) or (header and re.search(
            r"(?:^|\s)(?:lower|upper)(?:\s+(?:limit|bound))?\s*$", header, re.I))
        if endpoint and re.search(_LOW, hint, re.I) and not re.search(_HIGH, hint, re.I):
            slots[0].role = "ci_low"
        elif endpoint and re.search(_HIGH, hint, re.I) and not re.search(_LOW, hint, re.I):
            slots[0].role = "ci_high"
        elif re.search(r"\b[pq](?:[ -]?value\b|\s*$|\s+for\b)", header, re.I):
            slots[0].role = "p"
        elif re.search(r"\b(?:estimate|point estimate)\b", hint, re.I):
            slots[0].role = "estimate"
    for i, right in enumerate(slots[1:], 1):
        left = slots[i-1]
        between = line[left.end:right.start]
        prev = slots[i-2] if i >= 2 else None
        prefix = line[prev.end if prev else 0:left.start]
        if right.role == "p":
            if re.fullmatch(r"[\s,;%)\]]*P\s*[=<>≤≥]\s*", between, re.I):
                right.bundle = left.bundle
            continue
        if left.role == "p":
            continue
        if re.fullmatch(r"\s*(?:/|(?:out\s+)?of)\s*", between, re.I):
            left.role, right.role = "numerator", "denominator"
            right.bundle = left.bundle
            continue
        if right.percent and re.fullmatch(r"\s*[(\[]\s*", between):
            left.role = left.role or "count"
            right.bundle = left.bundle
            continue
        paired = re.fullmatch(r"\s*%?\s*(?:to|[-–—,])\s*", between, re.I)
        marked = re.search(INTERVAL_LABEL + r"[\s,:;(\[]*$", prefix, re.I)
        implicit = prev and re.fullmatch(r"\s*%?\s*[(\[]\s*", prefix)
        caption = re.search(INTERVAL_LABEL, header, re.I)
        if paired and (marked or implicit or (len(slots) == 2 and caption)):
            left.role, right.role = (("ci_low", "ci_high") if marked or caption else
                                     ("range_low", "range_high"))
            if prev and not prev.role and (implicit or re.fullmatch(
                    r"[\s%(),:;\[]*" + INTERVAL_LABEL + r"[\s,:;(\[]*", prefix, re.I)):
                prev.role = "percent" if prev.percent else "estimate"
                left.bundle = prev.bundle
            right.bundle = left.bundle
    return slots


def matches(item, field, value, *, roles=(), legacy=False):
    """Do not allow a compatible magnitude to override an incompatible display role."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    role = field_role(field)
    p_value = P_RE.fullmatch(item.token) if item.role == "p" else None
    if p_value:
        if p_value[1] == "=" and float(p_value[2]) == 0 and value != 0 and not legacy:
            return False
        return role == "p" and not _offenders(item.token, {value}, set(), set(), {value})
    if (value != 0 and float(item.token.replace("−", "-")) == 0) or not _matches(item.token, {float(value)}, set()):
        return False
    if legacy:
        return True
    if item.role == "p":
        return role == "p" and 0 <= value <= 1
    if item.role in {"ci_low", "ci_high"}:
        if role != item.role:
            return False
    elif item.role in {"range_low", "range_high"}:
        if role not in {item.role, item.role.replace("range_", "ci_")}:
            return False
    elif role in _ENDS and (item.role or "estimate" in roles):
        return False
    if item.role == "estimate" and role != "estimate" and (role or "estimate" in roles):
        return False
    if item.role in {"count", "numerator", "denominator"}:
        if role in {"estimate", "percent", "p"} or {role, item.role} == {"numerator", "denominator"}:
            return False
    if item.percent and role in {"count", "denominator", "numerator", "p"}:
        return False
    if item.percentage_point and "percent" in roles and role != "percent":
        return False
    return True


def _markers(labels, text):
    """Prefer complete labels, e.g. 'all patients' over the contained 'patients'."""
    found = {}
    for label, ids in labels.items():
        pattern = r"(?<!\w)" + r"\s+".join(map(re.escape, label.split())) + r"(?!\w)"
        for m in re.finditer(pattern, text, 0 if len(label) == 1 else re.I):
            found.setdefault(m.span(), set()).update(ids)
    result = []
    for a, b in sorted(found, key=lambda pos: (pos[0], -pos[1])):
        if not result or a >= result[-1][1]:
            result.append((a, b, found[a, b]))
    return result


def _local_owners(marks, slots, text):
    """Map interleaved labels on either side, or ordered 'respectively' lists."""
    if not marks or not slots:
        return {}
    if len(marks) == 1:
        return {s.bundle: marks[0][2] for s in slots}
    first = {}
    for slot in slots:
        first.setdefault(slot.bundle, slot.start)
    if marks[-1][1] <= slots[0].start or marks[0][0] >= slots[-1].end:
        if len(first) == len(marks) and re.search(r"\brespectively\b|分别", text, re.I):
            return dict(zip(first, (m[2] for m in marks)))
        return {}
    prefix = marks[0][0] < slots[0].start
    chosen = {}
    for bundle, pos in first.items():
        options = [i for i, (a, b, _) in enumerate(marks) if (b <= pos if prefix else a > pos)]
        if not options:
            return {}
        chosen[bundle] = options[-1] if prefix else options[0]
    if len(set(chosen.values())) != len(marks):
        return {}
    return {bundle: marks[i][2] for bundle, i in chosen.items()}


def _bindings(row, text, slots):
    overrides = {}
    bindings = row.get("value_bindings", [])
    if not isinstance(bindings, list):
        raise ValueError("value_bindings must be a list of local numeric occurrences")
    for entry in bindings:
        if not isinstance(entry, dict) or not isinstance(entry.get("quote"), str):
            raise ValueError("A value binding needs the exact local quote")
        index = entry.get("occurrence")
        if type(index) is not int or index in overrides or not 1 <= index <= len(slots):
            raise ValueError(f"Invalid or repeated numeric occurrence {index!r}")
        quote = normalize_grouping(entry["quote"])
        item = slots[index-1]
        start = text.find(quote)
        if (not quote.strip() or entry["quote"] not in row["text"] or text.count(quote) != 1
                or not start <= item.start < item.end <= start+len(quote)
                or any(s.bundle != item.bundle and start <= s.start < start+len(quote) for s in slots)):
            raise ValueError(f"Numeric occurrence {index} needs a unique current local quote including that number")
        overrides[index] = (entry["fact_id"], entry["field"])
    return overrides


def _count_with_percentage(item, field, values, ratio):
    """Retain actual n/N arithmetic without turning an unweighted n into a survey weight."""
    if item.role in {"numerator", "denominator"}:
        return ratio[item.role + "_key"] == field
    if field == ratio["denominator_key"] or field_role(field) == "denominator":
        return False
    if "unweighted_n" in values:
        return field == "unweighted_n"
    return field == ratio["numerator_key"] or field_role(field) == "count"


def resolve(row, catalog, *, label_lookup=str, scope="", header=""):
    """Return the one supported (fact, field) per displayed occurrence, or fail closed."""
    from .claims import CONTEXT_KEYS, _not_applicable
    ids = row["fact_ids"]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("Select distinct facts for the current finding")
    text = normalize_grouping(row["text"])
    dimensions, spans = {}, []
    for dim in sorted(CONTEXT_KEYS):
        labels = {}
        for key in ids:
            raw = catalog[key]["context"][dim]
            if not _not_applicable(raw):
                label = normalize_grouping(label_lookup(raw))
                labels.setdefault(label, set()).add(key)
        marks = _markers(labels, text)
        # Numeric parts of literal source labels (e.g. day 30) are context, not estimates.
        if dim in {"timepoint", "model", "outcome", "comparison", "population"}:
            spans.extend((a, b) for a, b, _ in marks if re.search(r"[^\W\d_]", text[a:b])
                         or (dim == "timepoint" and re.fullmatch(r"\d{4}\s*[-–—]\s*\d{2,4}", text[a:b])))
        if len(labels) < 2:
            continue
        if not marks and scope and re.search(r"\brespectively\b|分别", text, re.I):
            prior = normalize_grouping(scope.rpartition(row["text"])[0]).strip()
            previous = re.split(r"(?<=[.!?。])\s+", prior)[-1]
            inherited = _markers(labels, previous)
            marks = [(-len(previous)+a, -len(previous)+b, keys) for a,b,keys in inherited]
        if not marks:
            # Existing narrow read-backs can locate a shorthand, never overrule a literal.
            aliases = {}
            for key in ids:
                observation = row.get("context_evidence", {}).get(key, {}).get("observations", {}).get(dim)
                if isinstance(observation, dict) and observation.get("mode") == "read_back":
                    alias = normalize_grouping(observation["quote"])
                    if not NUM_RE.search(_scrub(alias)) and alias.strip():
                        aliases.setdefault(alias, set()).add(key)
            marks = _markers(aliases, text)
        dimensions[dim] = marks
    slots = numbers(row["text"], context_spans=spans, header=header)
    explicit = _bindings(row, text, slots)
    owners = {s.bundle: set(ids) for s in slots}
    for marks in dimensions.values():
        mapping = _local_owners(marks, slots, text)
        # Without "respectively" parallel lists still need human localization.
        # A supplied mapping must not reverse the only visible ordering.
        if (not mapping and marks and len(marks) == len(owners)
                and (marks[-1][1] <= slots[0].start or marks[0][0] >= slots[-1].end)):
            order = dict(zip(owners, (m[2] for m in marks)))
            for index, (key, _) in explicit.items():
                if key not in order[slots[index-1].bundle]:
                    raise ValueError(f"#{index} {key}: binding reverses the displayed order. "
                                     "Identify each finding beside its own population or comparison")
        for bundle, keys in mapping.items():
            owners[bundle].intersection_update(keys)
    # An explicit n/N must be the numerator and denominator actually used for
    # the adjacent percentage. An unweighted count next to a weighted estimate
    # has no such implication.
    ratios = {}
    for slot in slots:
        if slot.percentage_point and row.get("proportions"):
            options = [r for r in row["proportions"] if r["fact_id"] in owners[slot.bundle]
                       and str(r["reported"]).strip().rstrip("%").replace("−","-") == slot.token.replace("−","-")]
            if not options:
                raise ValueError(f"{slot.token}%: percentage belongs to another fact or denominator")
            ratios[slot.bundle] = options
    choices, errors = [], []
    for i, item in enumerate(slots, 1):
        keys = owners[item.bundle]
        possible = []
        for key in sorted(keys):
            values = catalog[key]["values"]
            roles = {field_role(f) for f in values}
            for field, value in values.items():
                if item.bundle in ratios and item.role in {"numerator", "denominator", "count"}:
                    if not any(r["fact_id"] == key and _count_with_percentage(item, field, values, r)
                               for r in ratios[item.bundle]):
                        continue
                if item.percentage_point and item.bundle in ratios and not any(
                        r["fact_id"] == key and field not in {r["numerator_key"], r["denominator_key"]}
                        for r in ratios[item.bundle]):
                    continue
                if matches(item, field, value, roles=roles):
                    possible.append((key, field))
        if i in explicit:
            pair = explicit[i]
            if pair not in possible:
                errors.append(f"#{i} {item.token}: {pair} contradicts its local context, field or value")
                continue
            possible = [pair]
        elif not possible:
            errors.append(f"#{i} {item.token}: incompatible {item.role or 'value'} for {sorted(keys)}")
            continue
        elif len(keys) != 1 or len(possible) != 1:
            errors.append(f"#{i} {item.token}: ambiguous {sorted(keys)}, fields {possible}. "
                          "Locate this number in value_bindings")
            continue
        choices.append(possible[0])
    if errors:
        raise ValueError("; ".join(errors))
    # Every occurrence must have its own basis, even if two percentages print identically.
    if row.get("proportions"):
        from collections import Counter
        printed = Counter((key, s.token.replace("−", "-"))
                          for s, (key, _) in zip(slots, choices) if s.percentage_point)
        declared = Counter((r["fact_id"], str(r["reported"]).strip().rstrip("%").replace("−", "-"))
                           for r in row["proportions"])
        if printed != declared:
            raise ValueError("Bind the actual denominator to each percentage occurrence and its own fact")
    absent = set(ids) - {key for key, _ in choices}
    if absent and slots:
        raise ValueError(f"No distinct displayed number for {sorted(absent)}")
    return choices


def table_labels(sheet, row):
    """Follow the actual row and column, including a spanning header's top-left cell."""
    cell = sheet[row["cell"]]
    merged = list(sheet.merged_cells.ranges)

    def origin(r, c):
        for area in merged:
            if area.min_row <= r <= area.max_row and area.min_col <= c <= area.max_col:
                return sheet.cell(area.min_row, area.min_col)
        return sheet.cell(r, c)

    # The managed three-line layout puts a title in row 1 and column labels in
    # row 2. Include actual spanning headers above the target and their subheads.
    columns = [origin(2, cell.column)] if cell.row > 2 else []
    for area in merged:
        if (area.min_col <= cell.column <= area.max_col and area.max_row < cell.row
                and area.max_col - area.min_col + 1 < sheet.max_column):
            columns.append(origin(area.min_row, cell.column))
            if area.max_row + 1 < cell.row:
                columns.append(origin(area.max_row + 1, cell.column))
    labels = [origin(cell.row, 1)] if cell.column > 1 else []
    for ref in row.get("label_cells", []):
        location = sheet[ref]
        label = origin(location.row, location.column)
        if not ((label.row <= cell.row and label == origin(label.row, cell.column)) or
                (label.column <= cell.column and label == origin(cell.row, label.column))):
            raise ValueError(f"{ref} is outside this cell's row or spanning column headers")
        labels.append(label)
    header = " ".join(dict.fromkeys(str(c.value) for c in columns if c.value is not None))
    wording = " ".join(dict.fromkeys(str(c.value) for c in labels if c.value is not None))
    return wording, header


def table_context_checker(catalog, label_lookup):
    """Read the vocabulary once, then resolve each repeated axis only once per run."""
    from functools import cache
    from .claims import CONTEXT_KEYS, _not_applicable
    dimensions = {}
    for dim in sorted(CONTEXT_KEYS):
        labels = {}
        for key, fact in catalog.items():
            raw = fact["context"][dim]
            if not _not_applicable(raw):
                labels.setdefault(label_lookup(raw), set()).add(key)
        if len(labels) > 1:
            dimensions[dim] = labels

    @cache
    def candidates(axis):
        result = {}
        for dim, labels in dimensions.items():
            marks = _markers(labels, axis)
            if marks:
                result[dim] = set().union(*(keys for _, _, keys in marks))
        return result

    def check(row, wording, header):
        # Checking both axes prevents evading the real heading by selecting a stub alone.
        for axis in (header, wording):
            for dim, keys in candidates(axis).items():
                if not keys.intersection(row["fact_ids"]):
                    raise ValueError(f"Displayed {dim} {axis!r} contradicts {row['fact_ids']}")
    return check
