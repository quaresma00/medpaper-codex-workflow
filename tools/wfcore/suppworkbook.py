"""Build one supplementary workbook from the ordered, approved reader tables."""
from __future__ import annotations

from contextlib import ExitStack
from copy import copy
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from . import buildproof, journalcontext, revision, xlsxlite
from .packagefreeze import _safe_path, _sha256
from .readiness import atomic_json, load
from .submissionlayout import PLAN, TARGET

SCIENCE = "01_protocol/artifact_plan.json"
BUNDLE = "08_submission/bundle/"
TOOL = "tools/journal.py"
OPERATION = "supplement-tables"


def _plan(project):
    if (project / PLAN).is_file() or journalcontext.enabled(project):
        return PLAN
    return SCIENCE


def entries(project):
    """The current plan owns selection and order. An upload never acts as its own source."""
    result, seen = [], set()
    rows = load(project, _plan(project)).get("supp_tables", [])
    if not isinstance(rows, list):
        raise ValueError("supp_tables must list the current supplementary tables")
    for i, row in enumerate(rows, 1):
        label = f"Table S{i}"
        if not isinstance(row, dict) or row.get("id") != label:
            raise ValueError(f"Expected {label} in the current supplementary table order")
        name = row.get("source_sheet") or row.get("sheet") or label
        raw = row.get("source_file") or row.get("file")
        if not isinstance(raw, str) or not raw.strip() or not isinstance(name, str) or not name.strip():
            raise ValueError(f"{label}: identify an actual source workbook and sheet")
        rel, path = _safe_path(project, raw)
        if (not rel.startswith(("04_tables/", "08_submission/integration/")) or
                path != project.resolve()/rel or path.suffix.lower() != ".xlsx" or not path.is_file()):
            raise ValueError(f"{label}: source_file must point to an existing table workbook in 04_tables or 08_submission/integration")
        key = (path, name)
        if key in seen:
            raise ValueError(f"{label}: source sheet already used by another table")
        seen.add(key)
        result.append({"id":label, "source_file":rel, "source_sheet":name})
    return result


def _output(project, output):
    path = Path(output)
    raw = path.relative_to(project.resolve()).as_posix() if path.is_absolute() else str(path)
    rel, path = _safe_path(project, raw)
    if (not rel.startswith(BUNDLE) or path != project.resolve()/rel or path.suffix.lower() != ".xlsx"
            or path.name.startswith("~$")):
        raise ValueError("Use an .xlsx file under 08_submission/bundle")
    return rel, path


def _open(stack, path):
    from openpyxl import load_workbook
    try:
        book = load_workbook(path, data_only=False, keep_links=False)
    except (OSError, ValueError, KeyError, BadZipFile, ET.ParseError) as exc:
        raise ValueError(f"{path.name}: unreadable workbook") from exc
    stack.callback(book.close)
    return book


def _table(sheet, *, upload=False):
    """Compare values with types and displayed precision. Never substitute cached formula values."""
    if sheet.sheet_state != "visible" or any(
        d.hidden for dims in (sheet.row_dimensions, sheet.column_dimensions) for d in dims.values()
    ) or sheet.sheet_format.zeroHeight:
        raise ValueError(f"{sheet.title}: hidden rows, columns or worksheet")
    if sheet.auto_filter.ref or sheet.conditional_formatting or sheet.tables:
        raise ValueError(f"{sheet.title}: use a static three-line table without filtering or conditional display")
    if upload and any(part.text for block in (sheet.oddHeader, sheet.oddFooter, sheet.evenHeader,
                      sheet.evenFooter, sheet.firstHeader, sheet.firstFooter)
                      for part in (block.left, block.center, block.right)):
        raise ValueError(f"{sheet.title}: verify and remove unplanned header/footer content")
    values, last = {}, None
    for i, row in enumerate(sheet.iter_rows(), 1):
        if i>2 and any(c.border.bottom and c.border.bottom.style for c in row):
            last=i
        if (i==1 or last and i>last) and any(c.value is not None for c in row[1:]):
            raise ValueError(f"{sheet.title}: unplanned cells outside the table body at row {i}")
        for cell in row:
            if upload and (cell.comment or cell.hyperlink):
                raise ValueError(f"{sheet.title}!{cell.coordinate}: embedded annotation or link")
            if cell.value is None:
                continue
            if cell.data_type in {"f", "e"} or cell.number_format.replace(" ", "") == ";;;":
                raise ValueError(f"{sheet.title}!{cell.coordinate}: resolve formulas, errors or hidden values at source")
            values[cell.coordinate] = (cell.data_type, cell.value, cell.number_format)
    return values


def _copy(sheet, result):
    """Copy only the table and its visible formatting, never other sheets or workbook metadata."""
    for row in sheet.iter_rows():
        for cell in row:
            if cell.value is None and not cell.has_style:
                continue
            dest = result.cell(cell.row, cell.column)
            dest.value = cell.value
            if cell.data_type == "s":
                dest.data_type = "s"  # a literal string beginning with '=' must remain literal
            dest.font, dest.alignment = copy(cell.font), copy(cell.alignment)
            dest.border, dest.fill = copy(cell.border), copy(cell.fill)
            dest.number_format = cell.number_format
    for area in sheet.merged_cells.ranges:
        result.merge_cells(str(area))
    for i, dim in sheet.column_dimensions.items():
        result.column_dimensions[i].width = dim.width
        result.column_dimensions[i].min = dim.min
        result.column_dimensions[i].max = dim.max
    for i, dim in sheet.row_dimensions.items():
        result.row_dimensions[i].height = dim.height
    result.freeze_panes = sheet.freeze_panes
    result.sheet_view.showGridLines = False
    result.sheet_properties.pageSetUpPr.fitToPage = True
    result.page_setup.fitToWidth = 1
    result.page_setup.fitToHeight = 0
    result.page_setup.orientation = sheet.page_setup.orientation


def _read(project, stack, dest=None):
    plan = _plan(project)
    inputs = {plan: _sha256(project/plan)}
    books, tables = {}, {}
    for item in entries(project):
        rel, name, label = item["source_file"], item["source_sheet"], item["id"]
        if rel not in books:
            inputs[rel] = _sha256(project/rel)
            books[rel] = _open(stack, project/rel)
        if name not in books[rel].sheetnames:
            raise ValueError(f"{label}: missing source sheet {name!r} in {rel}")
        sheet = books[rel][name]
        data = _table(sheet)
        title = str(sheet["A1"].value or "").strip()
        if not re.match(re.escape(label)+r"\b", title, re.I):
            raise ValueError(f"{label}: align the actual title in {rel} / {name} with the current journal plan")
        tables[label] = (data, set(map(str, sheet.merged_cells.ranges)))
        if dest is not None:
            _copy(sheet, dest.create_sheet(label))
    if not tables:
        raise ValueError("The current display plan has no supplementary tables")
    return inputs, tables


def _check(path, tables, stack):
    from .checks.artifacts import _audit_sheet
    book = _open(stack, path)
    if book.sheetnames != list(tables):
        raise ValueError("Expected exactly these worksheets in order: " + ", ".join(tables))
    with ZipFile(path) as archive:
        if any(name.startswith(("xl/externalLinks/", "xl/embeddings/", "xl/drawings/", "xl/pivotCache/",
                                "xl/media/", "xl/vbaProject", "xl/connections", "customXml/", "docProps/custom"))
               for name in archive.namelist()):
            raise ValueError("Remove embedded objects, links, private metadata or caches from the upload")
    if (book.defined_names or book.properties.lastModifiedBy or book.properties.creator not in (None, "", "openpyxl")
            or any(getattr(book.properties, k) for k in ("description","keywords","subject","identifier"))):
        raise ValueError("Check workbook metadata and defined names before delivery")
    parsed = xlsxlite.Workbook(path)
    for label, (expected, ranges) in tables.items():
        sheet = book[label]
        actual = _table(sheet, upload=True)
        if actual != expected:
            diff = next(key for key in (*expected, *actual) if actual.get(key) != expected.get(key))
            raise ValueError(f"{label}!{diff}: actual value, type or number format differs from the planned source")
        if set(map(str, sheet.merged_cells.ranges)) != ranges:
            raise ValueError(f"{label}: merged ranges differ from the planned table")
        defects = _audit_sheet(parsed, parsed.sheet(label))
        if defects:
            raise ValueError(f"{label}: " + ", ".join(defects[:3]))


def problems(project, item, sources=None):
    """Audit the actual file. Return compact defects and bind only the observed sources."""
    try:
        _, path = _output(project, item["file"])
        with ExitStack() as stack:
            inputs, tables = _read(project, stack)
            if sources is not None:
                sources.update(inputs)
            missing = set(inputs) - {_plan(project)} - set(item.get("source_files", []))
            if "source_files" in item and missing:
                raise ValueError("Missing source_files for " + ", ".join(sorted(missing)))
            _check(path, tables, stack)
        return []
    except (OSError, ValueError, KeyError, TypeError, AttributeError, BadZipFile, ET.ParseError) as exc:
        return [f"Supplementary tables ({item.get('file', '')}): {exc}"]


def build(project, output, *, apply=False):
    """Preview by default. Publish a verified generated workbook only to the active bundle."""
    from openpyxl import Workbook
    from .dependencies import guard_build
    from .determinism import normalize
    from .state import State
    project = project.resolve()
    rel, path = _output(project, output)
    if apply:
        guard_build(project)
        revision.guard_outputs(project, [path])
        state = State(project)
        if state.exists() and state.load().current != "S23_package" and not revision.permits(project, "S23_package"):
            raise ValueError("Use S23 or a scoped S23 rebuild to change a submission workbook")
        identity = journalcontext.build_identity(project)
        if (project/TARGET).is_file():
            from .supplements import resolve
            if resolve(project)["tables_format"] != "xlsx":
                raise ValueError("This journal requires a different supplementary table format")
    before = _sha256(path) if path.is_file() else None
    receipt = buildproof.load(project).get(rel, {})
    if apply and before and (receipt.get("tool") != TOOL or receipt.get("sha256") != before
                             or receipt.get("parameters", {}).get("operation") != OPERATION):
        raise ValueError(f"{rel}: preserve the existing or author-edited workbook and reconcile the source before rebuilding")
    if apply and path.with_name("~$"+path.name).exists():
        raise ValueError("Active Office lock on the workbook. Close the file before rebuilding.")
    if (apply and before and not revision.active(project) and str((project/_plan(project)).resolve()) in receipt.get("sources",{}) and
            all(receipt.get(k)==v for k,v in identity.items()) and buildproof.inputs_current(receipt) and
            all(_sha256(Path(name))==receipt["sources"][name] for name in receipt.get("engine_inputs",[]))):
        return {"file":rel,"role":"supplementary_tables","source_files":[_plan(project),*receipt["entrypoints"]],
                "sheets":receipt["parameters"]["sheets"],"changed":False,"applied":True}
    with ExitStack() as stack:
        book = Workbook()
        stack.callback(book.close)
        book.remove(book.active)
        book.properties.creator = None
        inputs, tables = _read(project, stack, book)
        result = {"file":rel, "role":"supplementary_tables", "source_files":list(inputs),
                  "sheets":list(tables), "changed":True, "applied":False}
        if apply:
            path.parent.mkdir(parents=True, exist_ok=True)
        folder = stack.enter_context(TemporaryDirectory(dir=path.parent if apply else None))
        staged = Path(folder) / path.name
        book.save(staged)
        normalize(staged)
        _check(staged, tables, stack)
        digest = _sha256(staged)
        result["changed"] = digest != before
        if not apply:
            return result
        if (any(_sha256(project/p) != h for p,h in inputs.items()) or
                (_sha256(path) if path.is_file() else None) != before or path.with_name("~$"+path.name).exists()):
            raise ValueError("Source, output or Office lock changed during the workbook build")
        fallback = Path(folder) / "previous" / path.name
        if result["changed"] and before:
            fallback.parent.mkdir()
            shutil.copyfile(path, fallback)
        if result["changed"]:
            staged.replace(path)
        deps = [project/p for p in inputs]
        try:
            revision.record_build(project, path, deps+[Path(__file__), Path(__file__).parents[1]/"journal.py"],
                                  entrypoints=deps[1:], tool=TOOL, parameters={"operation":OPERATION,"sheets":list(tables)})
        except Exception:
            # Restore only this build's bytes and receipt if registration was interrupted.
            if result["changed"] and path.is_file() and _sha256(path)==digest:
                if before:
                    fallback.replace(path)
                else:
                    path.unlink()
            records = buildproof.load(project)
            if records.get(rel, {}).get("sha256")==digest:
                if receipt:
                    records[rel]=receipt
                else:
                    records.pop(rel,None)
                atomic_json(project/buildproof.RECEIPTS,records)
            raise
        result["applied"] = True
        return result
