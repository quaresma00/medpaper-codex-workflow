"""Read real source pages and analysis records. No stored row values or patient identifiers."""
from __future__ import annotations

import csv
import hashlib
import json
import random

from .dataproof import _integer, _json_pointer, file_sha256, MANIFEST_REL, SUMMARY_REL
from .datasources import input_path
from .readiness import load


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def _headers(header):
    if not header or len(set(header)) != len(header):
        raise ValueError("Missing or duplicate column names")


def records(project, spec):
    """Read row-oriented sources locally, streaming large delimited files and workbooks."""
    path = input_path(project, spec["path"])
    kind = spec.get("kind")
    suffix = path.suffix.lower()
    encoding = spec.get("encoding", "utf-8-sig")
    if kind == "delimited_rows" or suffix in {".csv", ".tsv", ".tab"}:
        delimiter = spec.get("delimiter", "\t" if suffix in {".tsv", ".tab"} else ",")
        with path.open(encoding=encoding, newline="") as f:
            rows = csv.reader(f, delimiter=delimiter)
            header = next(rows, ()) if spec.get("header", True) else spec.get("columns")
            _headers(header)
            for row in rows:
                if len(row) != len(header):
                    raise ValueError("A data row does not match its column count")
                yield dict(zip(header, row))
    elif kind == "jsonl_rows" or suffix in {".jsonl", ".ndjson"}:
        with path.open(encoding=encoding) as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)
    elif suffix == ".json" or kind in {"json_array_length", "json_pointer_length"}:
        obj = _json_pointer(json.loads(path.read_text(encoding=encoding)), spec.get("pointer", ""))
        if not isinstance(obj, (list, dict)):
            raise ValueError("JSON record selector must identify a collection")
        yield from obj.values() if isinstance(obj, dict) else obj
    elif suffix == ".xlsx":
        from openpyxl import load_workbook
        book = load_workbook(path, read_only=True, data_only=True)
        try:
            rows = book[spec["sheet"]].iter_rows(values_only=True)
            header = next(rows, ())
            _headers(header)
            for row in rows:
                yield dict(zip(header, row))
        finally:
            book.close()
    elif suffix == ".parquet":
        import pyarrow.parquet as pq
        with pq.ParquetFile(path) as table:
            for batch in table.iter_batches(batch_size=16384):
                yield from batch.to_pylist()
    else:
        raise ValueError("Use a supported row source or an audited conversion at its producer")


def _value(row, field):
    if not isinstance(field, str) or not field:
        raise ValueError("Name an actual source/analysis field")
    if field.startswith("/"):
        return _json_pointer(row, field)
    if not isinstance(row, dict) or field not in row:
        raise ValueError("Mapped field missing from actual records")
    return row[field]


def _key(row, fields):
    if not isinstance(fields, list) or not fields or len(set(fields)) != len(fields):
        raise ValueError("Record key needs a nonempty list of distinct columns")
    values = [_value(row, name) for name in fields]
    if any(x is None or isinstance(x, (list, dict)) or x != x or not str(x).strip() for x in values):
        raise ValueError("Record key has a missing or nonscalar value")
    return tuple(str(int(x)) if isinstance(x, float) and x.is_integer() else str(x) for x in values)


def _page(meta, pagination, position, length, previous, cursors):
    """Check source-exposed pagination. Never copy opaque cursors into logs."""
    paged = pagination.get("applicable")
    data = meta if isinstance(meta, dict) else {}
    def field(name, defaults):
        pointer = pagination.get(name + "_pointer")
        if pointer is None:
            return next((data[k] for k in defaults if k in data), ...)
        if not isinstance(pointer, str) or not pointer:
            raise ValueError("Invalid pagination field pointer")
        return _json_pointer(data, pointer)

    next_token = field("next", ("next_cursor", "nextCursor", "next_page_token", "nextPageToken", "next"))
    more = field("has_more", ("has_more", "hasMore"))
    number = field("page", ("page", "page_number"))
    total = field("total_pages", ("total_pages", "pages"))
    base = pagination.get("page_base", 1)
    if not paged:
        # An API response can expose only page/total, with no cursor at all.
        # Accept a single-page static export, including zero-based page numbering.
        if ((next_token is not ... and next_token is not None and next_token != "" and next_token is not False)
                or more is True or (str(total).isdecimal() and int(total) > 1)
                or (str(number).isdecimal() and int(number) > (0 if base == 0 else 1))):
            raise ValueError("Source exposes more pages despite pagination.applicable=false")
        return None
    if number is not ...:
        if type(base) is not int or base not in (0, 1) or _integer(number) != position + base:
            raise ValueError("Missing, repeated or out-of-order raw page number")
    if total is not ... and _integer(total) != length:
        raise ValueError("Raw source page count differs from the actual page inventory")
    if next_token is ... and more is ... and (number is ... or total is ...):
        raise ValueError("Missing raw terminal proof: retain actual page/total, next cursor or has_more")
    last = position == length-1
    if more is not ... and (type(more) is not bool or more != (not last)):
        raise ValueError("Source has_more disagrees with the page sequence")
    if next_token is not ...:
        empty = next_token is None or next_token == "" or next_token is False
        if empty != last:
            raise ValueError("Source next cursor disagrees with terminal page")
        if not empty:
            token = _digest(next_token)
            if token in cursors:
                raise ValueError("Repeated next cursor in source responses")
            cursors.add(token)
    if previous is not None:
        current = field("cursor", ("cursor", "request_cursor", "pageToken"))
        if current is ... and number is ...:
            raise ValueError("Retain the actual cursor used for each request or source page numbers")
        if current is not ... and _digest(current) != previous:
            raise ValueError("Source request cursor does not follow the previous response")
    return None if last or next_token is ... else _digest(next_token)


def received_count(project, source, specs, counts, raw_paths, payloads):
    """Recount actual rows only, never substitute a scalar total for a downloaded payload."""
    pagination = source.get("pagination") or {}
    if not isinstance(pagination, dict):
        raise ValueError("Invalid pagination declaration")
    paged = pagination.get("applicable")
    if paged and len(specs) != pagination.get("pages_received"):
        raise ValueError("Keep one received payload per actual page")
    keys = source.get("record_key")
    expected = source.get("source_total_evidence")
    total, previous = 0, None
    seen, blocks, cursors, receipts = set(), set(), set(), set()
    for index, spec in enumerate(specs):
        if not isinstance(spec, dict) or spec.get("path") not in raw_paths:
            raise ValueError("Every received payload must be inventoried")
        path = spec["path"]
        kind = spec.get("kind")
        if kind not in {"delimited_rows", "jsonl_rows", "json_array_length", "json_pointer_length", "table_rows"}:
            raise ValueError("A count receipt alone does not prove acquisition of actual records")
        if ((paged or source.get("type") == "api") and isinstance(expected, dict)
                and expected.get("kind") not in {"json_pointer_integer", "text_integer"}
                and counts.hashes.get(expected.get("path")) == counts.hashes[path]):
            raise ValueError("API or paged data need a source-reported total independent of downloaded row counts")
        json_table = kind == "table_rows" and input_path(project, path).suffix.lower() == ".json"
        json_rows = json_table or kind in {"json_array_length", "json_pointer_length"}
        pointer = spec.get("pointer", "") if json_table or kind == "json_pointer_length" else ""
        payload = (counts.hashes[path], pointer, spec.get("sheet") if kind == "table_rows" else None)
        if payload in payloads:
            raise ValueError("Duplicate received payload or identical copied page")
        payloads.add(payload)
        data = None
        if json_rows:
            data = json.loads(input_path(project, path).read_text(encoding=spec.get("encoding","utf-8-sig")))
            rows = _json_pointer(data, pointer)
            if not isinstance(rows, (list, dict)):
                raise ValueError("JSON pointer must identify the actual returned records")
            if isinstance(rows, dict):
                rows = rows.values()
        else:
            rows = records(project, spec)
        if "page_receipt" in spec:
            ref = spec["page_receipt"]
            if ref not in raw_paths or counts.hashes[ref] in receipts:
                raise ValueError("Each page needs a distinct inventoried receipt")
            receipts.add(counts.hashes[ref])
            receipt = json.loads(input_path(project, ref).read_text(encoding="utf-8-sig"))
            if not isinstance(receipt, dict) or str(receipt.get("payload_sha256", "")).lower() != counts.hashes[path]:
                raise ValueError("Page receipt must bind its actual response payload SHA-256")
            # Native response fields take precedence over transport metadata.
            data = {**receipt, **(data if isinstance(data, dict) else {})}
        previous = _page(data, pagination, index, len(specs), previous, cursors)
        # Even a header-only transport receipt can reveal an unfinished export.
        if not paged and not json_rows and keys is None:
            total += counts.count(spec, raw_paths)
            continue
        block = hashlib.sha256()
        n = 0
        for row in rows:
            if paged and keys is None and isinstance(row, dict):
                candidate = next((k for k in ("id", "record_id") if k in row), None)
                if candidate:
                    keys = [candidate]
            if keys is not None:
                identity = hashlib.sha256(json.dumps(_key(row, keys)).encode()).digest()
                if identity in seen:
                    raise ValueError("Duplicate record key; check overlapping pages or declare real composite key")
                seen.add(identity)
            if paged:
                block.update(_digest(row).encode())
            n += 1
        if paged and n and block.digest() in blocks:
            raise ValueError("Identical records repeated across pages")
        blocks.add(block.digest())
        total += n
    return total


def _derived(project, spec, manifest, summary):
    path = spec.get("path", "")
    if not path.startswith(("02_data/derived/", "02_data/processed/")):
        raise ValueError("Identify the real derived analysis dataset")
    resolved = input_path(project, path)
    if not any(resolved.is_relative_to((project / folder).resolve()) for folder in ("02_data/derived", "02_data/processed")):
        raise ValueError("Derived source escapes its authorized directory")
    analysis = manifest.get("analysis_dataset", {})
    steps = analysis.get("join_steps", [])
    owner = steps[-1]["output"] if steps else analysis.get("output", {})
    if not owner or any(spec.get(k) != owner.get(k) for k in ("path", "sheet", "pointer", "encoding", "delimiter")):
        raise ValueError("Select the actual final analysis output used for acquisition reconciliation")
    population = _integer(summary.get("n_rows"))
    if not population or population != analysis.get("n_rows"):
        raise ValueError("Eligible population must match the S04 reconciled analysis dataset")
    return resolved, population


def trace(project):
    """Return deidentified evidence only. The executor still resolves transformations."""
    summary = load(project, SUMMARY_REL)
    manifest = load(project, MANIFEST_REL)
    check = summary.get("source_record_check", {})
    plan = check.get("plan", {})
    derived, mappings = plan.get("derived", {}), plan.get("comparisons")
    file, population = _derived(project, derived, manifest, summary)
    if not isinstance(mappings, list) or not mappings:
        raise ValueError("Map actual source and analysis fields for the spotcheck")
    if check.get("eligible_records", population) != population:
        raise ValueError("Eligible-record count disagrees with the real analysis population")
    inventory = {r["path"]: r["sha256"].lower() for r in manifest["raw_files"]}
    sources = {r["id"]: r for r in manifest["sources"]}
    from .dataproof import bundle_sha256
    if (not summary.get("source_hash") or summary["source_hash"] != manifest.get("raw_bundle_sha256")
            or summary["source_hash"] != bundle_sha256(manifest["raw_files"])):
        raise ValueError("Source hash differs from current acquisition manifest")
    # Fixed uniform sample without replacement. Optional strata ensure rare groups are seen.
    rng = random.Random(summary["source_hash"])
    strata = plan.get("stratify_by", [])
    if not isinstance(strata, list):
        raise ValueError("stratify_by must be a list of low-cardinality analysis fields")
    sample, counts = {}, {}
    n = 0
    for n, row in enumerate(records(project, derived), 1):
        group = _digest([_value(row, field) for field in strata])
        counts[group] = counts.get(group, 0) + 1
        if len(counts) > 100:
            raise ValueError("Use clinically meaningful strata rather than a high-cardinality or private identifier")
        bucket = sample.setdefault(group, [])
        if len(bucket) < 10:
            bucket.append((n, row))
        else:
            pos = rng.randrange(counts[group])
            if pos < 10:
                bucket[pos] = (n, row)
    if n != population:
        raise ValueError("Actual analysis row count disagrees with the reconciled population")
    groups = sorted(sample)
    rng.shuffle(groups)
    selected = []
    while len(selected) < min(n, 10):
        for group in groups:
            if sample[group]:
                selected.append(sample[group].pop(rng.randrange(len(sample[group]))))
            if len(selected) == 10:
                break
    selected.sort(key=lambda x: x[0])
    bindings = {"derived": file_sha256(file), "plan": plan, "summary":summary["source_hash"]}
    # Gather requested source keys once per projection and read each raw page only once.
    wanted, results, names = {}, {}, set()
    for m in mappings:
        sid, variable = m["source_id"], m["variable"]
        if sid not in sources or variable in names:
            raise ValueError("Each comparison needs a unique analysis field and current S04 source")
        names.add(variable)
        keys = m.get("source_key", sources[sid].get("record_key"))
        output_keys = m.get("derived_key", keys)
        if not keys or not isinstance(keys, list) or not isinstance(output_keys, list) or len(output_keys) != len(keys):
            raise ValueError("Bind actual source and derived keys, including composite keys when needed")
        lookup = wanted.setdefault(sid, {}).setdefault(tuple(keys), {})
        for i, row in selected:
            key = _key(row, output_keys)
            lookup.setdefault(key, []).append((i, m, _value(row, variable)))
    for sid, projections in wanted.items():
        source_specs = sources[sid]["received_count_evidence"]
        for spec in source_specs if isinstance(source_specs, list) else [source_specs]:
            rel = spec["path"]
            if rel not in inventory or file_sha256(input_path(project, rel)) != inventory[rel]:
                raise ValueError("Spotcheck source changed or was not inventoried")
            for j, raw in enumerate(records(project, spec), 1):
                for keys, lookup in projections.items():
                    if keys == ("@row",):
                        key = (str(j),)
                    else:
                        key = _key(raw, list(keys))
                    for i, mapping, after in lookup.get(key, ()):
                        variable = mapping["variable"]
                        if (i, variable) in results:
                            raise ValueError("Ambiguous source row for selected key; use the true composite record key")
                        before = _value(raw, mapping.get("source_field", variable))
                        results[i, variable] = (rel, j, before, after)
    if len(results) != len(selected) * len(mappings):
        raise ValueError("At least one selected analysis record lacks a real matched source row")
    differences, cases = set(), []
    for (i, variable), (rel, j, before, after) in sorted(results.items()):
        same = before == after or (before is not None and after is not None and str(before) == str(after))
        if not same:
            differences.add(variable)
        cases.append({"analysis_row": i, "variable": variable, "source": rel,
                      "source_row": j, "equal": same})
    bindings["observations"] = sorted(results.items())
    return {"eligible_records": population, "cases_checked": len(selected), "observations": cases,
            "differences": sorted(differences), "observed_sha256": _digest(bindings)}


def verify(project):
    summary = load(project, SUMMARY_REL)
    check = summary.get("source_record_check", {})
    if not check.get("reviewer") or not check.get("checked_at") or len(str(check.get("selection_basis", "")).strip()) < 20:
        raise ValueError("Record the actual reviewer, check time and clinical selection rationale")
    if "plan" not in check:
        raise ValueError("Declare the actual source-to-analysis mapping and run data_manifest.py trace")
    observed = trace(project)
    if check.get("observed_sha256") != observed["observed_sha256"]:
        raise ValueError("Run data_manifest.py trace and read the actual observations before accepting them")
    for field in observed["differences"]:
        reason = check.get("resolved_by", {}).get(field)
        if not isinstance(reason, str) or len(reason.strip()) < 20:
            raise ValueError("Resolve the observed transformation or correct the producer for " + field)
