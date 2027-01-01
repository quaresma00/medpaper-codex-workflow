"""Source-bound project benchmarks and executor acceptance, not universal quotas."""
from __future__ import annotations

from html.parser import HTMLParser
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from statistics import median

from .packagefreeze import _safe_path, _sha256
from .readiness import atomic_json, load
from .benchmarkmetrics import BODY, SOURCES, metrics_report, split_md

SCIENCE = "01_protocol/artifact_benchmark.md"
JOURNAL = "08_submission/integration/journal_benchmark.md"
SECTIONS = ("introduction", "methods", "discussion", "supplementary")
DIMENSIONS = ("methods_logic", "literature_coverage", "display_completeness", "discussion_flow",
              "declarations", "legends_and_crossrefs", "reader_comprehension")
RETIRED_TARGETS = {"reflib_min", "reflib_max", "deepread_count", "intro_words_min", "intro_words_max",
                   "intro_refs_min", "intro_refs_max", "discussion_words_min", "discussion_words_max",
                   "discussion_refs_min", "discussion_refs_max", "main_figures_max", "main_tables_max"}


def substantive(value):
    return isinstance(value, str) and len(value.strip()) >= 20 and value.strip().casefold() not in {"todo", "pending"}


def dossier(project: Path, layer="science") -> dict:
    path = project / (SCIENCE if layer == "science" else JOURNAL)
    blocks = [json.loads(text) for text in re.findall(r"```json\s*\n(.*?)\n```", path.read_text(encoding="utf-8"), re.S)]
    selected = [row for row in blocks if isinstance(row, dict) and row.get("benchmark_version") == 1]
    if len(selected) != 1:
        raise ValueError(f"{path.name}: exactly one benchmark_version=1 object is required")
    return selected[0]


def text_of(path: Path) -> str:
    if path.suffix.lower() == ".xml":
        return " ".join(ET.fromstring(path.read_bytes()).itertext())
    if path.suffix.lower() in {".html", ".htm"}:
        class Text(HTMLParser):
            def __init__(self): super().__init__(); self.parts = []
            def handle_data(self, data): self.parts.append(data)
        parser = Text(); parser.feed(path.read_text(encoding="utf-8")); return " ".join(parser.parts)
    if path.suffix.lower() == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise ValueError("PDF comparator needs pypdf in the verified venv, or a registered XML/HTML full text; never substitute an abstract") from exc
        return " ".join(page.extract_text() or "" for page in PdfReader(path).pages)
    raise ValueError("Comparator must be registered XML/HTML/PDF full text, not notes or an abstract")


def _norm(text): return re.sub(r"\s+", " ", text).strip().casefold()


def _supplementary_texts(project, row, entry):
    """Read only hash-bound supplements linked by this article's own JATS metadata."""
    import xml.etree.ElementTree as ET
    from zipfile import ZipFile
    texts = []
    for source in row.get("supplementary_sources", []):
        rel, path = _safe_path(project, source.get("file", ""))
        xml_rel, xml = _safe_path(project, source.get("article_xml", ""))
        if (not rel.startswith("06_refs/fulltext/supplements/" + row["citekey"] + "/")
                or path.suffix.lower() not in {".docx", ".pdf"}
                or not path.is_file() or str(source.get("sha256", "")).upper() != _sha256(path)
                or not xml_rel.startswith("06_refs/fulltext/") or xml.suffix.lower() != ".xml"
                or not xml.is_file() or str(source.get("article_xml_sha256", "")).upper() != _sha256(xml)):
            raise ValueError("Supplementary source/own-article XML is absent, changed or outside its declared article directory")
        article = ET.fromstring(xml.read_text(encoding="utf-8"))
        ids = {a.get("pub-id-type"): (a.text or "").strip()
               for a in article.findall("./front/article-meta/article-id")}
        if (ids.get("pmid") != str(entry.get("pmid", ""))
                or ids.get("pmcid") != entry.get("pmcid")
                or ids.get("doi", "").casefold() != str(entry.get("doi", "")).casefold()):
            raise ValueError("Supplementary XML own PMID/PMCID/DOI does not match the verified article")
        href = "{http://www.w3.org/1999/xlink}href"
        linked = {Path(a.get(href, "")).name
                  for parent in article.findall(".//supplementary-material") for a in parent.iter()
                  if a.get(href)}
        expected_url = "https://www.ebi.ac.uk/europepmc/webservices/rest/" + str(entry["pmcid"]) + "/supplementaryFiles"
        if path.name not in linked or source.get("source_url") != expected_url:
            raise ValueError("Supplement is not linked by this article's own metadata and its exact public OA source")
        if path.suffix.lower() == ".docx":
            with ZipFile(path) as archive:
                document = ET.fromstring(archive.read("word/document.xml"))
            ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            text = "\n".join("".join(t.text or "" for t in p.iter(ns + "t"))
                             for p in document.iter(ns + "p"))
        else:
            text = text_of(path)
        if not text.strip(): raise ValueError("Supplement is not text-readable; inspect/resolve the actual source")
        texts.append(_norm(text))
    return texts


def _display_present(actual, supplements, display):
    match = re.fullmatch(r"(?i)(?:figure|fig\.?|table)\s+(S?\d+)", str(display.get("id", "")))
    if not match: return False
    kind = r"(?:figure|fig\.?)" if str(display.get("kind", "")).endswith("figure") else "table"
    if not str(display.get("kind", "")).startswith("supp_"):
        if match[1].upper().startswith("S"): return False
        # A single paper can contain both Figure 1 and Supplementary Figure 1.
        # Only accept an unqualified main-text mention for a main display.
        pattern = r"\b(?:(supplementary|supplemental|suppl\.?)\s+)?" + kind + r"\s*" + match[1] + r"\b"
        return any(not hit[1] for hit in re.finditer(pattern, actual, re.I))
    if not match[1].upper().startswith("S"): return False
    number = re.escape(match[1][1:])
    # Publishers use both 'Supplementary Figure 1' and 'Figure S1'.
    caption = r"\b(?:(?:supplementary|supplemental|suppl\.?)\s+" + kind + r"s?\s+S?" + number + r"\b|" + kind + r"\s*S" + number + r"\b)"
    return any(re.search(caption, text, re.I) for text in [actual, *supplements])


def protected_plan(doc):
    """Fix prewriting rationale/ranges; later evidence mappings may be completed without a reset."""
    adaptation = doc.get("adaptation", {})
    references = adaptation.get("references", {})
    result = {"comparators": [{k: row.get(k) for k in ("citekey", "fulltext", "sha256", "relevance", "observations", "evidence")} for row in doc.get("comparators", [])],
            "structure": adaptation.get("structure"), "displays": adaptation.get("displays"),
            "references": {"ranges": references.get("ranges"), "basis": references.get("basis"),
                           "roles": [{k: row.get(k) for k in ("id", "section", "claim", "source_type", "required")} for row in references.get("roles", [])]}}
    # Preserve historical plan hashes byte-for-byte when the new fields were absent.
    for field in ("comparator_selection", "closest_citekey"):
        if field in doc: result[field] = doc[field]
    if "floor_source" in references: result["references"]["floor_source"] = references["floor_source"]
    if "library_floor" in references: result["references"]["library_floor"] = references["library_floor"]
    for original, fixed in zip(doc.get("comparators", []), result["comparators"]):
        if "study_match" in original: fixed["study_match"] = original["study_match"]
        if "published_at" in original: fixed["published_at"] = original["published_at"]
        if "supplementary_sources" in original: fixed["supplementary_sources"] = original["supplementary_sources"]
    return result


def recent_benchmark_required(project, doc):
    """Engine refresh never rewrites older completed comparator selections."""
    if doc.get("comparator_selection", {}).get("version") == 1: return True
    from .state import State, version_tuple
    if not State(project).exists(): return False
    try: state = State(project).load()
    except (OSError, ValueError): return False
    return version_tuple(str(state.data.get("engine_pin", "0"))) >= (1, 28, 0)


def measured_benchmark(project, doc):
    """A sealed legacy plan does not gain invented readings when installing a new engine."""
    if "closest_citekey" in doc: return True
    from .state import State, version_tuple
    state = State(project)
    return state.exists() and version_tuple(str(state.load().data.get("engine_pin", "0"))) >= (1,36,0)


def inventory_problems(row):
    key = row.get("citekey")
    obs = row.get("observations", {})
    inventory = obs.get("display_inventory")
    if not isinstance(inventory, list) or any(not isinstance(d,dict) for d in inventory):
        return [f"{key}: read the actual figure/table inventory"]
    problems = []
    grouped = {"main_figure":"main_figures","main_table":"main_tables","supp_figure":"supp_figures","supp_table":"supp_tables"}
    identifiers = [re.sub(r"^fig\.?\s+", "figure ", _norm(str(d.get("id","")))) for d in inventory]
    if len(identifiers) != len(set(identifiers)):
        problems.append(f"{key}: duplicate comparator display identifiers")
    for kind, field in grouped.items():
        count = sum(d.get("kind")==kind for d in inventory)
        if obs.get(field) is None and kind.startswith("supp_") and not count:
            continue
        if count != obs.get(field):
            problems.append(f"{key}: actual {field} display inventory must match the observed count")
    for display in inventory:
        if (display.get("kind") not in grouped or not display.get("id") or not display.get("locator")
                or any(not substantive(display.get(field)) for field in ("type","clinical_role","analysis_shown"))):
            problems.append(f"{key}: every actual display needs type, clinical role, analysis shown and exact page/legend locator")
    return problems


def observed_inputs(doc):
    """Current assets, including separately linked original illustrations."""
    for row in doc.get("comparators", []):
        for item in row.get("supplementary_sources", []):
            yield item["file"]
            yield item["article_xml"]
        for display in row.get("observations", {}).get("display_inventory") or []:
            if isinstance(display, dict) and display.get("visual_file"):
                yield display["visual_file"]


def _native_tables(xml, display):
    """Do not let an unrelated JATS table certify another unobserved table."""
    number = re.search(r"S?\d+$", display["id"], re.I)
    if not number:
        return False
    for wrap in xml.iter("table-wrap"):
        label = wrap.find("label")
        if label is not None and _display_present("".join(label.itertext()), [], display):
            return wrap.find(".//table") is not None
    return False


def _visual_problem(project, row, display, path, xml):
    """A caption is usable content evidence, never an actual image observation."""
    state = display.get("view")
    if state in {"caption_only", "mention_only"}:
        if display.get("visual_reading") or display.get("visual_file"):
            return "caption or mention alone cannot support a visual reading"
        return None
    if state != "inspected" or not substantive(display.get("visual_reading")):
        return "identify inspected, caption_only or mention_only evidence and describe actual visual readings"
    allowed = {row["fulltext"], *(s.get("file") for s in row.get("supplementary_sources", []))}
    rel, visual = _safe_path(project, display.get("visual_file", row["fulltext"]))
    if not rel.startswith("06_refs/fulltext/") or not visual.is_file():
        return "locate the inspected image or page inside registered full texts"
    ext = visual.suffix.casefold()
    if rel in allowed and ext == ".pdf":
        from pypdf import PdfReader
        page = display.get("page")
        if type(page) is not int or not 1 <= page <= len(PdfReader(visual).pages):
            return "identify a real page of the registered PDF"
        return None
    if rel in allowed and ext == ".docx":
        from zipfile import ZipFile
        with ZipFile(visual) as archive:
            document = ET.fromstring(archive.read("word/document.xml"))
        tag = "drawing" if display["kind"].endswith("figure") else "tbl"
        if document.find(".//{*}" + tag) is None:
            return f"the supplement has no {tag} content"
        return None
    if rel == row["fulltext"] and display["kind"].endswith("table"):
        if xml is not None and _native_tables(xml, display):
            return None
        if ext in {".html",".htm"} and re.search(r"<table\b", path.read_text(encoding="utf-8"),re.I):
            return None
    if ext not in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".svg"}:
        return "a text file or figure mention is not the inspected visual"
    if str(display.get("visual_sha256","")).upper()!=_sha256(visual):
        return "the inspected figure is missing or changed"
    if ext == ".svg":
        if ET.parse(visual).getroot().tag.split("}")[-1]!="svg":
            return "not an SVG figure"
    else:
        from PIL import Image
        with Image.open(visual) as image: image.verify()
    if xml is not None and display["kind"]=="main_figure":
        match = re.search(r"\d+$", display["id"])
        owners = [fig for fig in xml.iter("fig") if match and
                  re.search(r"\b0*"+match[0]+r"\b", "".join(fig.find("label").itertext()) if fig.find("label") is not None else "")]
        links = [Path(node.get("{http://www.w3.org/1999/xlink}href", "")).stem
                 for fig in owners for node in fig.iter("graphic")]
        if any(links) and visual.stem not in links and not substantive(display.get("source_locator")):
            return "give the original graphic for this figure or document the alternate publisher asset locator"
    return None


def observation_problems(project, row, path, *, defer_counts=False):
    from .benchmarkmetrics import _article, jats_metrics
    key = row["citekey"]
    obs = row["observations"]
    problems = []
    if not substantive(obs.get("introduction_argument")):
        problems.append(f"{key}: describe the actual clinical argument and unresolved question")
    actual = {}
    xml = None
    if path.suffix.casefold() == ".xml":
        xml = _article(path)
        if not defer_counts:
            from .maturity import enabled
            from .benchmarkmetrics import current_rules
            actual = jats_metrics(path, xml, legacy=not enabled(project), current=current_rules(project))
        inventory = obs.get("display_inventory") or []
        for tag, prefix, kind in (("fig", r"(?:figure|fig\.?)", "main_figure"), ("table-wrap",r"table","main_table")):
            registered = {int(num[0]) for d in inventory if isinstance(d,dict) and d.get("kind")==kind
                          if (num:=re.search(r"\d+$",str(d.get("id",""))))}
            for root in (xml.find("body"), xml.find("floats-group")):
                if root is None:
                    continue
                for owner in root.iter(tag):
                    label = owner.find("label")
                    if label is None:
                        continue
                    number = re.fullmatch(prefix+r"\s*(\d+)\.?", "".join(label.itertext()).strip(), re.I)
                    if number and int(number[1]) not in registered:
                        problems.append(f"{key}: missing {kind} {number[1]} identified in article XML")
    for kind, section in () if defer_counts else [(k,s) for k in ("words","citations") for s in BODY] + [("main_total",None)]:
        observed = obs.get(kind,{}).get(section) if section else obs.get(kind)
        calculated = actual.get(kind,{}).get(section) if section else actual.get(kind)
        field = f"{kind}.{section}" if section else kind
        if calculated is not None and observed!=calculated and not substantive(obs.get("measurement_notes",{}).get(field)):
            problems.append(f"{key}: {field} differs from JATS measurement {calculated}; check the actual source and give a located correction")
        if observed is None and calculated is None and substantive(obs.get("measurement_notes",{}).get(field)):
            continue
        if type(observed) is not int or observed < (0 if kind=="citations" else 1):
            problems.append(f"{key}: {field} needs an observed count or an explicit unresolved source limitation")
    status = obs.get("supplement_access")
    values = [obs.get("supp_figures"), obs.get("supp_tables")]
    if not defer_counts:
        values.append(obs.get("citations",{}).get("supplementary"))
    if status=="unavailable":
        if any(v is not None for v in values) or not substantive(obs.get("supplement_basis")):
            problems.append(f"{key}: unobserved supplementary totals must be null with a source limitation, never zero")
    elif status=="none":
        if any(type(v) is not int or v!=0 for v in values) or not substantive(obs.get("supplement_basis")):
            problems.append(f"{key}: confirmed absence needs zero counts and the actual basis")
        if row.get("supplementary_sources") or (xml is not None and xml.find(".//supplementary-material") is not None):
            problems.append(f"{key}: published supplementary material exists. Read it or keep totals unknown")
    elif status=="inspected":
        if any(type(v) is not int or v<0 for v in values) or not substantive(obs.get("supplement_basis")):
            problems.append(f"{key}: bind actual inspected supplement counts to their locations")
    else:
        problems.append(f"{key}: distinguish supplementary access inspected, none or unavailable")
    for display in obs.get("display_inventory") or []:
        if not isinstance(display,dict) or not display.get("id") or not display.get("kind"): continue
        if display["kind"] not in {"main_figure", "main_table", "supp_figure", "supp_table"}:
            problems.append(f"{key}: unknown comparator display kind")
            continue
        prefix = r"(?:figure|fig\.?)" if display["kind"].endswith("figure") else "table"
        if not re.fullmatch(prefix+r"\s+"+("S" if display["kind"].startswith("supp_") else "")+r"\d+", str(display["id"]), re.I):
            problems.append(f"{key}: {display['id']} contradicts {display['kind']}")
            continue
        try:
            issue = _visual_problem(project, row, display, path, xml)
        except (OSError, ValueError, KeyError, ET.ParseError, ImportError) as exc:
            issue = str(exc)
        if issue: problems.append(f"{key} {display.get('id')}: {issue}")
    return problems


def recent_comparator_problems(project, doc, entries, *, fresh=False):
    """Check current selection and actual display observations, not medical understanding."""
    if not recent_benchmark_required(project, doc): return []
    problems=[]; selection=doc.get("comparator_selection", {})
    try:
        searched=date.fromisoformat(selection["searched_at"])
        since=date.fromisoformat(selection["period_start"])
        today=datetime.now(timezone.utc).date()
        if searched>today or since>=searched or (fresh and (today-searched).days>90):
            raise ValueError("Search the current literature before sealing; future or stale search dates are not current evidence")
        if (searched-since).days>731:
            raise ValueError("Start with the latest 24 months; older relevant papers need article-specific scientific exceptions")
    except (KeyError, TypeError, ValueError) as exc:
        return ["Recent comparator search: "+str(exc)]
    if not substantive(selection.get("selection_basis")):
        problems.append("Explain how recent topic/design/method similarity determined comparator selection")
    searches=selection.get("searches", [])
    if not searches: problems.append("Bind the actual recent PubMed search query and raw search response, not a claimed search-complete boolean")
    for search in searches:
        try:
            rel,path=_safe_path(project,search.get("cache_file", ""))
            if (not rel.startswith("06_refs/cache/esearch_") or not path.is_file()
                    or search.get("sha256", "").upper()!=_sha256(path)):
                raise ValueError("Actual comparator search response is absent or changed")
            raw=json.loads(path.read_text(encoding="utf-8")).get("esearchresult")
            if (not isinstance(raw,dict) or not isinstance(raw.get("idlist"),list)
                    or not str(search.get("query", "")).strip() or not raw.get("querytranslation")
                    or search.get("translation")!=raw["querytranslation"]):
                raise ValueError("Keep the actual query/translation and raw ESearch results for the recent search")
        except (OSError, ValueError, TypeError, KeyError) as exc: problems.append(str(exc))
    rows=doc.get("comparators", [])
    if not 5<=len(rows)<=10:
        exception=selection.get("count_exception", {})
        if not substantive(exception.get("reason")) or len(str(exception.get("reason", "")))<80:
            problems.append("Read about 5–10 recent close full texts; a genuinely sparse/different field needs a concrete search-based count exception, never cost or convenience")
    from .benchmarkmetrics import current_rules
    if current_rules(project):
        from .draftquality import comparator_issues
        problems.extend(comparator_issues(rows))
    exceptions=selection.get("older_article_exceptions", {})
    for row in rows:
        key=row.get("citekey"); entry=entries.get(key,{})
        try:
            published=date.fromisoformat(row.get("published_at", ""))
            if str(published.year)!=str(entry.get("year")):
                raise ValueError("publication date conflicts with genuine PubMed year")
            if published>searched: raise ValueError("comparator was published after the recorded search")
            if published<since and not substantive(exceptions.get(key)):
                raise ValueError("older comparator needs an article-specific scientific reason after the recent search")
        except (TypeError, ValueError) as exc: problems.append(f"{key}: actual publication date/recency: {exc}")
        problems.extend(inventory_problems(row))
    from .maturity import enabled
    if enabled(project):
        return problems  # Compare actual reader tasks, not the median number of files.
    displays=doc.get("adaptation", {}).get("displays", {})
    observed=[r.get("observations", {}).get("main_figures") for r in rows]
    if observed and all(type(n) is int for n in observed):
        plan=load(project,"01_protocol/artifact_plan.json")
        planned=len(plan.get("main_figures", [])); middle=median(observed)
        if planned<middle:
            comparison=displays.get("count_comparison", {})
            if (comparison.get("planned_main_figures")!=planned or comparison.get("comparator_median_main_figures")!=middle
                    or len(str(comparison.get("scientific_reason", "")).strip())<80):
                problems.append("Main figures are fewer than recent comparators: compare the actual counts and explain design/evidence differences while covering required reader tasks; compactness or cost is insufficient")
    return problems


def plan_hash(doc): return hashlib.sha256(json.dumps(protected_plan(doc), sort_keys=True).encode()).hexdigest()


def verify_benchmark(project: Path, layer="science", *, require_lock=True) -> list[str]:
    from pubmed.identity import errors
    from .refproof import validate_local_proof
    doc = dossier(project, layer); problems = []
    if layer == "science":
        ok, defects, _ = validate_local_proof(project)
        if not ok: return ["Benchmark reference identity: " + "; ".join(defects[:3])]
    entries = {e["citekey"]: e for e in load(project, "06_refs/library.json").get("entries", [])}
    records = {r["citekey"]: r for r in load(project, "06_refs/fulltext/retrieval_manifest.json").get("retrievals", [])}
    rows = doc.get("comparators", [])
    from .maturity import enabled
    defer_counts = layer == "science" and enabled(project)
    measured = measured_benchmark(project, doc)
    if measured and doc.get("closest_citekey") not in {row.get("citekey") for row in rows}:
        problems.append("Identify the closest actual comparator by closest_citekey")
    from .benchmarkmetrics import current_rules
    sparse = (layer == "science" and current_rules(project) and len(rows) == 1 and
              len({s.get("cache_file") for s in doc.get("comparator_selection",{}).get("searches",[])}) >= 2)
    if (len(rows) < 2 and not sparse) or len({row.get("citekey") for row in rows}) != len(rows):
        problems.append("Use multiple distinct close full texts. A single original needs documented expanded searches and a scientific count exception")
    if not substantive(doc.get("adequacy_rationale")): problems.append("Explain comparator fit and evidence/access limitations")
    if layer=="science":
        problems.extend(recent_comparator_problems(project,doc,entries,fresh=not require_lock))
    seen_pmids = {}
    for row in rows:
        key = row.get("citekey"); entry = entries.get(key); record = records.get(key, {})
        if not entry and layer == "journal":
            from pubmed.eutils import parse_pubmed_xml
            rel, metadata = _safe_path(project, record.get("metadata_cache", ""))
            if (not re.fullmatch(r"06_refs/cache/benchmark_efetch_pubmed_[A-Za-z0-9_.-]+\.xml", rel) or
                    not metadata.is_file() or str(record.get("metadata_sha256", "")).upper() != _sha256(metadata)):
                problems.append(f"{key}: comparator-only fresh PubMed payload missing/changed"); continue
            entry = next((e for e in parse_pubmed_xml(metadata.read_text(encoding="utf-8")) if e["pmid"] == record.get("pmid")), None)
        if entry and layer == "journal" and key in entries:
            ok, defects, _ = validate_local_proof(project, required_keys={key})
            if not ok: problems.append(f"{key}: formal reference proof invalid: " + "; ".join(defects[:2]))
        if not entry: problems.append(f"{key}: absent from genuine PubMed source records"); continue
        pmid = str(entry.get("pmid") or "").strip()
        if pmid and pmid in seen_pmids:
            problems.append(f"{key} and {seen_pmids[pmid]} identify the same PubMed article; count it only once")
        if pmid: seen_pmids[pmid] = key
        if any("RETRACT" in flag or "CONCERN" in flag for flag in entry.get("flags", [])):
            problems.append(f"{key}: retracted/concern-flagged paper is not a credible comparator")
        rel, path = _safe_path(project, row.get("fulltext", ""))
        if (not rel.startswith("06_refs/fulltext/") or not path.is_file() or record.get("fulltext") != rel or
                record.get("access") not in {"oa", "authorized", "external"} or record.get("sha256", "").upper() != _sha256(path) or
                str(row.get("sha256", "")).upper() != _sha256(path)):
            problems.append(f"{key}: full-text retrieval/hash/access evidence missing or changed"); continue
        if record.get("access")=="external" and not substantive(record.get("authorization_note")):
            problems.append(f"{key}: preserve the actual user-selected external access basis; do not label it OA/institutional access")
        problems.extend(f"{key}: {error}" for error in errors(entry, path, record))
        relevance = row.get("relevance", {})
        for field in ("topic", "design", "analysis"):
            if not substantive(relevance.get(field)): problems.append(f"{key}: concrete {field} comparability needed")
        if layer == "journal":
            target = load(project, "08_submission/target_journal.json")
            same_issn = target.get("issn") and str(target["issn"]) in str(entry.get("issn", ""))
            if not same_issn and _norm(entry.get("journal", "")) != _norm(target.get("journal", "")):
                problems.append(f"{key}: comparator is not from the selected journal")
        observations = row.get("observations", {})
        for field in ("methods_outline", "discussion_structure", "reference_roles", "display_roles"):
            if not substantive(observations.get(field)): problems.append(f"{key}: substantive observations.{field} needed")
        for field in ("main_figures", "main_tables", "supp_figures", "supp_tables"):
            if measured and field.startswith("supp_"): continue
            if type(observations.get(field)) is not int or observations[field] < 0: problems.append(f"{key}: observed {field} count needed")
        citations = observations.get("citations", {})
        if not measured and any(type(citations.get(section)) is not int or citations[section] < 0 for section in SECTIONS):
            problems.append(f"{key}: separate observed section/supplement citation counts needed")
        excerpts = row.get("evidence", [])
        if measured:
            if layer == "journal" or not recent_benchmark_required(project, doc):
                problems.extend(inventory_problems(row))
            problems.extend(observation_problems(project, row, path, defer_counts=defer_counts))
            if not any(e.get("kind")=="introduction" for e in excerpts):
                problems.append(f"{key}: locate the actual comparator introduction argument")
        if not {"methods", "discussion", "display"}.issubset({e.get("kind") for e in excerpts}):
            problems.append(f"{key}: methods/discussion/display full-text locators needed")
        actual = _norm(text_of(path))
        try:
            supplements = _supplementary_texts(project, row, entry)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            problems.append(f"{key}: {exc}"); supplements = []
        if measured or (layer=="science" and recent_benchmark_required(project,doc)):
            for display in observations.get("display_inventory") or []:
                if not isinstance(display, dict): continue
                if not _display_present(actual, supplements, display):
                    problems.append(f"{key}: actual comparator display {display.get('id')} is absent from the registered full text; read its real caption/figure instead of inventing an inventory")
        for evidence in excerpts:
            if not evidence.get("locator") or not substantive(evidence.get("quote")) or _norm(evidence["quote"]) not in actual:
                problems.append(f"{key}: excerpt not found in registered full text; never backfill quotations")
    adaptation = doc.get("adaptation", {}); structure = adaptation.get("structure", {})
    if measured:
        if not substantive(structure.get("introduction")):
            problems.append("Explain how the closest studies shape the clinical argument and what remains unresolved")
        for kind in ("main_figure","main_table"):
            items = [item for row in rows for item in row.get("observations",{}).get("display_inventory") or []
                     if isinstance(item,dict) and item.get("kind")==kind]
            if items and not any(item.get("view")=="inspected" for item in items):
                if not substantive(adaptation.get("displays",{}).get("visual_limitations",{}).get(kind)):
                    problems.append(f"No {kind} was visually inspected: locate a real example, or state the access limitation and alternative design evidence")
    for field in ("methods", "discussion", "main_vs_supplement", "declarations"):
        if not substantive(structure.get(field)): problems.append(f"project structure.{field}: explain actual adaptation")
    refs = adaptation.get("references", {})
    science_draft = defer_counts
    if science_draft:
        from .literaturereview import limits
        try:
            limits(project, refs)
        except ValueError as exc:
            problems.append(str(exc))
    elif layer=="science" and recent_benchmark_required(project,doc):
        floor=refs.get("library_floor",45)
        if type(floor) is not int or floor < 45:
            problems.append("Keep the agreed literature-pool floor (normally45); do not autonomously reduce it to match the current library. A changed author requirement must be handled explicitly before resealing")
    if not substantive(refs.get("basis")): problems.append("Explain how the evidence needs of this study determine the literature roles")
    for section in (() if science_draft else (*SECTIONS, "library", "main_total")):
        value = refs.get("ranges", {}).get(section)
        if not isinstance(value, list) or len(value) != 2 or any(type(v) is not int or v < 0 for v in value) or value[0] > value[1]:
            problems.append(f"{section}: evidence-based expected range required (advisory, not a quota)")
    roles = refs.get("roles", [])
    if measured and not any(r.get("section")=="introduction" and r.get("required") for r in roles):
        problems.append("Map the actual clinical introduction argument to required literature support")
    if not roles or len({r.get("id") for r in roles}) != len(roles): problems.append("Unique project-specific literature argument roles required")
    for role in roles:
        if not role.get("id") or role.get("section") not in SECTIONS or type(role.get("required")) is not bool or not substantive(role.get("claim")) or not role.get("source_type"):
            problems.append("Invalid literature argument role")
    displays = adaptation.get("displays", {})
    for field in ("inventory_rationale", "essential_questions", "omissions"):
        if not substantive(displays.get(field)): problems.append(f"Display adaptation.{field} needs a study-specific account")
    if layer == "journal":
        expected = {rel: _sha256(project / rel) for rel in ("08_submission/target_journal.json", "08_submission/submission_requirements.json")}
        if doc.get("target_hashes") != expected: problems.append("Journal benchmark does not match selected journal/article-type requirements")
    if require_lock:
        lock = load(project, f".wf/benchmark_{layer}_lock.json")
        if lock.get("plan_hash") != plan_hash(doc): problems.append("Prewriting benchmark plan changed: do not lower ranges/reset evidence to pass; use scoped, justified replan")
        if layer=="science" and recent_benchmark_required(project,doc):
            agreed=lock.get("library_floor")
            if type(agreed) is not int or agreed < (1 if science_draft else 45):
                problems.append("Seal the actual agreed literature-pool floor before writing; a later lower configuration is not an exception")
    return problems


def seal(project: Path, layer="science"):
    from .state import State
    from .revision import permits, guard_outputs
    owner = "S07_artifacts" if layer == "science" else "S20_journal"
    state = State(project).load()
    if state.current != owner and not permits(project, owner): raise ValueError(f"Benchmark plan belongs to {owner}; no late untracked reset")
    problems = verify_benchmark(project, layer, require_lock=False)
    if layer == "science" and not state.pin_excludes(owner,"1.22.0"):
        from .state import version_tuple
        if version_tuple(str(state.data.get("pipeline_version","0"))) >= (1,22,0):
            from .displayquality import story_problems
            problems += story_problems(load(project,"01_protocol/artifact_plan.json"),dossier(project), project=project)
    if problems: raise ValueError("; ".join(problems[:8]))
    path = project / f".wf/benchmark_{layer}_lock.json"; doc = dossier(project, layer)
    if path.is_file() and load(project, path.relative_to(project).as_posix()).get("plan_hash") != plan_hash(doc):
        revision = __import__("wfcore.revision", fromlist=["active"]).active(project)
        if not revision or revision.get("status") != "active": raise ValueError("Changed sealed plan requires an explicit scoped feedback replan, never a pass-seeking reset")
    payload={"plan_hash":plan_hash(doc),"owner":owner}
    from .maturity import enabled
    if layer == "science" and enabled(project):
        from .literaturereview import seal_limits
        payload.update(seal_limits(project, doc["adaptation"]["references"]))
    elif layer=="science" and recent_benchmark_required(project,doc):
        floor=doc["adaptation"]["references"].get("library_floor",45)
        explicit=state.config().get("targets",{}).get("reflib_min",0)
        if type(explicit) is int and explicit>floor: floor=explicit
        if path.is_file():
            previous=load(project,path.relative_to(project).as_posix()).get("library_floor",floor)
            if type(previous) is int and previous>floor:
                raise ValueError("Do not lower the sealed agreed literature-pool floor to fit current references; report an infeasible author requirement")
        payload["library_floor"]=floor
    guard_outputs(project, [path]); atomic_json(path,payload)


def citation_metrics(project, layer="science", final=False):
    data = metrics_report(project, layer, final)
    return {key:data[key] for key in SOURCES}


def coverage(project: Path, section=None, *, library_only=False, layer="science", enforce=False) -> list[str]:
    from .checks.refs import citekeys
    from .maturity import enabled
    doc=dossier(project, layer); refs = doc["adaptation"]["references"]
    entries = {e["citekey"]:e for e in load(project, "06_refs/library.json").get("entries", [])}
    keys = entries.keys(); problems = []
    review = layer == "science" and section is None and (enforce or enabled(project))
    if review:
        from .literaturereview import USAGE, pool_problems, reverse_problems
        usage = load(project, USAGE) if (project / USAGE).is_file() else {}
        problems.extend(pool_problems(project, refs, entries, usage))
    elif layer=="science" and section is None and recent_benchmark_required(project,doc):
        from .state import State
        floor=refs.get("library_floor",45)
        explicit=State(project).load().config().get("targets",{}).get("reflib_min",0)
        if type(explicit) is int and explicit>floor: floor=explicit
        lock_path=project/".wf/benchmark_science_lock.json"
        agreed=load(project,".wf/benchmark_science_lock.json").get("library_floor",0) if lock_path.is_file() else 0
        if type(agreed) is int and agreed>floor: floor=agreed
        if len(keys)<floor:
            problems.append(f"Verified literature pool has {len(keys)} unique sources versus agreed minimum{floor}; complete relevant role coverage, do not lower the locked floor or pad unrelated citations. Report infeasible coverage to the author")
    combined = None
    if not library_only and (review or layer=="journal" or (section is None and measured_benchmark(project,doc))):
        root = "08_submission/integration" if layer=="journal" else "07_manuscript"
        combined = split_md(project,(project/root/"full_manuscript.md").read_text(encoding="utf-8"),layer=="journal")
    for role in refs["roles"]:
        if section and role["section"] != section: continue
        chosen = role.get("citekeys", [])
        if role["required"] and not chosen: problems.append(f"{role['id']}: missing literature basis for {role['claim']}")
        if any(key not in keys for key in chosen): problems.append(f"{role['id']}: selected source absent from library")
        if library_only or not chosen: continue
        name = "supplementary_methods" if role["section"] == "supplementary" else role["section"]
        rel = f"07_manuscript/{name}.md" if layer == "science" else "08_submission/integration/" + ("supplementary_methods.md" if name == "supplementary_methods" else "full_manuscript.md")
        path = project / rel; passage = role.get("passage", "")
        body = combined.get(role["section"],"") if combined is not None and name!="supplementary_methods" else None
        text = (body if layer=="journal" and body is not None else
                path.read_text(encoding="utf-8") if path.is_file() else "")
        if (not substantive(passage) or passage not in text or (body is not None and passage not in body)
                or not set(chosen).issubset(set(citekeys(passage)))):
            problems.append(f"{role['id']}: actual argument passage does not cite its declared supporting sources")
    if review:
        problems.extend(reverse_problems(project, doc, entries, combined, usage, reassess=enforce))
    elif layer == "science" and section in {"introduction","discussion"}:
        from .benchmarkmetrics import current_rules
        if current_rules(project):
            from .literaturereview import section_problems
            problems.extend(section_problems(project, doc, entries, section))
    return problems


def display_fit(project: Path, layer="science"):
    plan_rel = "01_protocol/artifact_plan.json" if layer == "science" else "08_submission/integration/artifact_plan.json"
    plan = load(project, plan_rel); problems = []; purposes = {}
    from .clinicalpresentation import verify_plan
    problems.extend(verify_plan(project,layer=="journal"))
    for group in ("main_figures", "main_tables", "supp_figures", "supp_tables"):
        for entry in plan.get(group, []):
            key = entry["id"]; contract = entry.get("reader_contract", {})
            for field in ("question", "placement_reason", "nonredundancy", "misinterpretation_risk"):
                if not substantive(contract.get(field)): problems.append(f"{key}: specific reader_contract.{field} needed")
            purpose = _norm(str(contract.get("question", "")) + " " + str(contract.get("placement_reason", "")))
            if purpose in purposes: problems.append(f"{key} and {purposes[purpose]} reuse the same purpose/placement; explain their actual distinct contribution")
            purposes[purpose] = key
    return problems


def acceptance_rel(layer, final=False):
    suffix = "science" if layer == "science" else "journal_final" if final else "journal_pre"
    return f".wf/executor_acceptance_{suffix}.json"


def contract_hash(entry):
    return hashlib.sha256(json.dumps(entry.get("reader_contract", {}), sort_keys=True).encode()).hexdigest()


def display_source(project, entry, layer, final):
    candidates = [entry.get("file")]
    if layer == "journal" and not final:
        candidates = [entry.get("preview"), entry.get("source_file"), entry.get("file")]
    for rel in candidates:
        if rel and _safe_path(project, rel)[1].is_file(): return rel
    raise ValueError(f"{entry['id']}: actual render or explicit preproduction preview/source_file required; no guessed role source")


class _DisplayReadings:
    """One operation's file reads; never retain fingerprints across invocations."""
    def __init__(self, project):
        self.project = project
        self.records, self.digests = {}, {}

    def record(self, rel):
        if rel not in self.records:
            self.records[rel] = load(self.project, rel)
        return self.records[rel]

    def digest(self, rel):
        if rel not in self.digests:
            self.digests[rel] = _sha256(_safe_path(self.project, rel)[1])
        return self.digests[rel]


def display_reference(project, ref, default_id, readings=None):
    """Resolve exactly the same safe reference for validation and gate dependencies."""
    allowed = {"01_protocol/display_review.json", acceptance_rel("science"),
               acceptance_rel("journal"), acceptance_rel("journal", True)}
    if not isinstance(ref, dict) or ref.get("path") not in allowed:
        raise ValueError(f"{default_id}: reuse must name an existing production/executor reading")
    readings = readings or _DisplayReadings(project)
    origin = readings.record(ref["path"])
    production = ref["path"] == "01_protocol/display_review.json"
    old = origin.get("final_reviews" if production else "display_findings", {}).get(ref.get("id", default_id), {})
    stamp = hashlib.sha256(json.dumps(old, sort_keys=True).encode()).hexdigest()
    if not old or old.get("reuse") or ref.get("finding_sha256") != stamp:
        raise ValueError(f"{default_id}: changed/missing/chained display reading; cite the original concrete finding")
    return origin, old, production


def _resolve_display(project, entry, ref, layer, final, readings):
    import copy
    origin, old, production = display_reference(project, ref, entry["id"], readings)
    current = display_source(project, entry, layer, final)
    old_digest = old.get("sha256") if production else origin.get("inputs", {}).get(old.get("reviewed_file"))
    if readings.digest(current) != old_digest or old.get("contract_hash") != contract_hash(entry):
        raise ValueError(f"{entry['id']}: display bytes/clinical contract changed; inspect this display again")
    sources = {r: readings.digest(r) for r in entry.get("source_results", [])}
    if old.get("source_hashes") != sources:
        raise ValueError(f"{entry['id']}: result sources changed or were not bound by the original display reading")
    if production:
        preview = old.get("rendered_preview", "")
        if (old.get("verdict") != "PASS" or not preview
                or readings.digest(preview) != old.get("rendered_sha256")):
            raise ValueError(f"{entry['id']}: original production render/review is stale")
    expanded = copy.deepcopy(old)
    expanded.update(reviewed_file=current, observation=old.get("observation", old.get("reader_explanation", "")))
    return expanded


def display_reference_inputs(project, findings):
    readings = _DisplayReadings(project)
    dependencies = set()
    for key, finding in findings.items():
        ref = finding.get("reuse")
        if not ref: continue
        _, old, _ = display_reference(project, ref, key, readings)
        dependencies.add(ref["path"])
        if old.get("rendered_preview"): dependencies.add(old["rendered_preview"])
        dependencies.update(old.get("source_hashes", {}))
    return dependencies


def resolve_display_findings(project, report, layer="science", final=False):
    """Reference an actual prior reading of identical display bytes and meaning.

    Reuse is per display, not a claim that an earlier agent read a new package.
    Chained references are rejected; the original concrete observations stay readable.
    """
    import copy
    resolved = copy.deepcopy(report)
    readings = _DisplayReadings(project)
    plan = load(project, "01_protocol/artifact_plan.json" if layer == "science" else "08_submission/integration/artifact_plan.json")
    for group in ("main_figures", "main_tables", "supp_figures", "supp_tables"):
        for entry in plan.get(group, []):
            row = report.get("display_findings", {}).get(entry["id"], {})
            ref = row.get("reuse")
            if not ref: continue
            resolved.setdefault("display_findings", {})[entry["id"]] = _resolve_display(project, entry, ref, layer, final, readings)
    return resolved


def acceptance_files(project, layer="science", *, final=False, legacy_v2=False):
    from .readiness import reader_inputs
    if layer == "science": files = set(reader_inputs(project)) | {SCIENCE}
    else:
        files = {JOURNAL, "08_submission/target_journal.json", "08_submission/submission_requirements.json"}
        # Bind reader-facing sources and real custom build inputs, not polish logs.
        folder = "08_submission/integration"
        names = ("full_manuscript.md", "supplementary_methods.md", "title_page.md", "statements.md",
                 "figure_legends.md", "supplementary_figure_legends.md", "table_captions.md", "cover_letter.md")
        files.update(f"{folder}/{name}" for name in names if (project / folder / name).is_file())
        manifest_path = project / "08_submission/bundle/manifest.json"
        if manifest_path.is_file():
            from .buildproof import load as build_receipts, project_inputs
            receipts = build_receipts(project)
            for item in load(project, "08_submission/bundle/manifest.json").get("items", []):
                if not item.get("upload", True): continue
                files.update(item.get("source_files", []))
                files.update(item[key] for key in ("source", "build_entrypoint") if item.get(key))
                files.update(rel for rel in project_inputs(project, receipts.get(item.get("file"), {}))
                             if not legacy_v2 or rel.startswith(folder + "/"))
        files.add("08_submission/integration/artifact_plan.json")
        for group in ("main_figures", "main_tables", "supp_figures", "supp_tables"):
            for entry in load(project, "08_submission/integration/artifact_plan.json").get(group, []):
                files.add(display_source(project, entry, layer, final))
        if final:
            manifest = load(project, "08_submission/bundle/manifest.json")
            files.add("08_submission/bundle/manifest.json")
            files.update(item["file"] for item in manifest["items"] if legacy_v2 or item.get("upload", True))
    files.update({"06_refs/library.json", "06_refs/refs.bib"})
    from .maturity import enabled, STORY, IDEA
    if enabled(project):
        # Partial build inventories can be inspected before all evidence exists.
        # verify_acceptance independently requires reporting_problems and coverage.
        evidence = {STORY, IDEA, "01_protocol/protocol_final.md", "07_manuscript/claim_bindings.json"}
        if (project/STORY).is_file():
            files.update(load(project, STORY)["result_sources"])
        if layer == "science":
            evidence.update({"06_refs/usage.json", "01_protocol/feasibility.md", "06_refs/deepread/deepread_index.json"})
        else:
            evidence.add("08_submission/integration/claim_bindings.json")
            adapted = load(project, "08_submission/integration/artifact_plan.json")
            files.update(t["source_file"] for name in ("main_tables", "supp_tables") for t in adapted.get(name, [])
                         if str(t.get("source_file") or "").lower().endswith(".xlsx"))
        files.update(rel for rel in evidence if (project / rel).is_file())
    doc = dossier(project,layer)
    files.update(row["fulltext"] for row in doc["comparators"])
    if measured_benchmark(project, doc):
        files.update(observed_inputs(doc))
        if layer=="journal" and (project/"08_submission/docx_style.json").is_file():
            files.add("08_submission/docx_style.json")
    folder = "07_manuscript" if layer == "science" else "08_submission/integration"
    if not final:
        files.update(f"{folder}/{name}.md" for name in ("introduction", "methods", "results", "discussion", "abstract") if (project / folder / f"{name}.md").is_file())
    plan = load(project, "01_protocol/artifact_plan.json" if layer == "science" else "08_submission/integration/artifact_plan.json")
    for group in ("main_figures", "main_tables", "supp_figures", "supp_tables"):
        for entry in plan.get(group, []): files.update(entry.get("source_results", []))
    return files


def acceptance_inputs(project, layer="science", *, final=False, report=None, legacy=False):
    if report is None and (project/acceptance_rel(layer,final)).is_file():
        report=load(project,acceptance_rel(layer,final))
    # Existing v1.31 receipts retain their actual dependency scheme until a new
    # executor acceptance is created; upgrading cannot silently rebase a reading.
    files = acceptance_files(project, layer, final=final, legacy_v2=bool(report and report.get("acceptance_version") == 2))
    if legacy:
        # Verify an existing pre-1.31 receipt against exactly its historic inputs.
        # Never rewrite or upgrade that receipt merely because the engine changed.
        from .readiness import reader_inputs
        if layer == "science":
            files = set(reader_inputs(project)) | {SCIENCE}
        else:
            files = {JOURNAL, "08_submission/target_journal.json", "08_submission/submission_requirements.json",
                     "08_submission/integration/artifact_plan.json"}
            files.update(p.relative_to(project).as_posix() for p in (project / "08_submission/integration").glob("*.md"))
            plan = load(project, "08_submission/integration/artifact_plan.json")
            for group in ("main_figures", "main_tables", "supp_figures", "supp_tables"):
                files.update(display_source(project, entry, layer, final) for entry in plan.get(group, []))
            if final:
                files.add("08_submission/bundle/manifest.json")
                files.update(item["file"] for item in load(project, "08_submission/bundle/manifest.json")["items"])
        files.update({"06_refs/library.json", "06_refs/refs.bib"})
        files.update(row["fulltext"] for row in dossier(project, layer)["comparators"])
    result={rel: _sha256(_safe_path(project, rel)[1]) for rel in sorted(files)}
    if report and final:
        from .medicalstyle import layout_inputs
        result.update(layout_inputs(project,report))
    from .medicalstyle import display_language_inputs
    result.update(display_language_inputs(project,layer,final,report))
    return result


def bind_display_findings(project, report, layer="science", final=False):
    """Bind supplied observations and reuse matching real readings for omitted rows."""
    import copy
    report = copy.deepcopy(report)
    plan = load(project, "01_protocol/artifact_plan.json" if layer == "science" else "08_submission/integration/artifact_plan.json")
    findings = report.setdefault("display_findings", {})
    readings = _DisplayReadings(project)
    candidates = ["01_protocol/display_review.json", acceptance_rel("science"), acceptance_rel("journal")]
    # Do not create a self-reference that overwriting this receipt would invalidate.
    candidates = [rel for rel in candidates if rel != acceptance_rel(layer, final) and (project / rel).is_file()]
    if all(entry["id"] in findings for group in ("main_figures", "main_tables", "supp_figures", "supp_tables")
           for entry in plan.get(group, [])):
        candidates = []  # Fresh complete readings do not depend on optional old reports.
    # Index recorded fingerprints once, then inspect only actual matching readings.
    # The live bytes and preview are still verified before a reference is accepted.
    index = {}
    def signature(digest, contract, sources):
        return json.dumps([digest, contract, sources], sort_keys=True)
    for path in candidates:
        try:
            origin = readings.record(path)
        except (OSError, ValueError):
            continue  # An unreadable optional candidate cannot supply a reading.
        if not isinstance(origin, dict): continue
        production = path == "01_protocol/display_review.json"
        rows = origin.get("final_reviews" if production else "display_findings", {})
        if not isinstance(rows, dict): continue
        for old_key, old in rows.items():
            if not isinstance(old, dict): continue
            if old.get("reuse"): continue
            digest = old.get("sha256") if production else origin.get("inputs", {}).get(old.get("reviewed_file"))
            fingerprint = signature(digest, old.get("contract_hash"), old.get("source_hashes"))
            ref = {"path": path, "id": old_key, "finding_sha256": hashlib.sha256(json.dumps(old, sort_keys=True).encode()).hexdigest()}
            index.setdefault(fingerprint, []).append(ref)
    for group in ("main_figures", "main_tables", "supp_figures", "supp_tables"):
        for entry in plan.get(group, []):
            key = entry["id"]
            if key in findings:
                if not findings[key].get("reuse"):
                    findings[key].setdefault("source_hashes", {r: readings.digest(r) for r in entry.get("source_results", [])})
                continue
            try:
                fingerprint = signature(readings.digest(display_source(project, entry, layer, final)), contract_hash(entry),
                                        {r: readings.digest(r) for r in entry.get("source_results", [])})
            except (OSError, ValueError, KeyError, TypeError):
                continue  # Missing evidence cannot generate an observation.
            for ref in index.get(fingerprint, []):
                try:
                    row = _resolve_display(project, entry, ref, layer, final, readings)
                    from .medicalstyle import FIELDS
                    checks = row.get("medical_checks", {})
                    wording = row.get("visible_wording", {})
                    kind = "table" if "tables" in group else "figure"
                    if (not substantive(row.get("observation"))
                            or any(not substantive(checks.get(field)) for field in FIELDS[kind])
                            or not wording.get("quote") or not wording.get("locator")
                            or not substantive(wording.get("clinical_reading"))):
                        continue
                except (OSError, ValueError, KeyError, TypeError):
                    continue
                findings[key] = {"reuse": ref}
                break
    return report


def verify_acceptance(project, layer="science", *, final=False, report=None):
    report = load(project, acceptance_rel(layer, final)) if report is None else report
    problems = []
    from .maturity import enabled, reporting_problems, deviation_problems
    current_policy = enabled(project)
    from .benchmarkmetrics import current_rules
    if layer == "science" and current_rules(project):
        from .sectionwriting import problems as section_problems
        problems.extend(section_problems(project, BODY))
    if current_policy:
        problems.extend(reporting_problems(project, journal=layer == "journal", final=final))
    problems.extend(coverage(project, layer=layer))
    problems.extend(display_fit(project, layer))
    expected = acceptance_inputs(project, layer, final=final,report=report)
    current = report.get("inputs") == expected
    if not current and "acceptance_version" not in report:
        from .state import State, version_tuple
        pin = str(State(project).load().data.get("engine_pin", "0"))
        if version_tuple(pin) < (1, 31, 0):
            current = report.get("inputs") == acceptance_inputs(project, layer, final=final, report=report, legacy=True)
    if not current or report.get("final_outputs") is not final: problems.append("Executor acceptance is missing/stale for actual current outputs")
    try:
        report = resolve_display_findings(project, report, layer, final)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return problems + [str(exc)]
    if not substantive(report.get("reviewer")): problems.append("Identify actual executor review; do not claim a human or independent reviewer")
    # Preproduction checks the journal adaptation delta. The scientific manuscript
    # already had full acceptance; final uploads still receive all seven dimensions.
    dimensions = ("declarations", "legends_and_crossrefs", "reader_comprehension") if layer == "journal" and not final else DIMENSIONS
    for dimension in dimensions:
        row = report.get("findings", {}).get(dimension, {})
        if row.get("verdict") != "PASS" or not substantive(row.get("observation")): problems.append(f"Executor must resolve and describe {dimension}, not merely label PASS")
    if report.get("unresolved") != []: problems.append("Unresolved routine defects prevent delivery")
    plan = load(project, "01_protocol/artifact_plan.json" if layer == "science" else "08_submission/integration/artifact_plan.json")
    if layer == "journal":
        from .journalrules import display_limits, compare
        counts = {group: len(plan.get(group, [])) for group in ("main_figures", "main_tables", "supp_figures", "supp_tables")}
        counts["main_display_items"] = counts["main_figures"] + counts["main_tables"]
        problems.extend(compare(counts, display_limits(project)))
    if load(project, f".wf/benchmark_{layer}_lock.json").get("plan_hash") != plan_hash(dossier(project, layer)):
        problems.append("Sealed project benchmark changed; acceptance cannot bless an untracked replan")
    displays = [entry for group in ("main_figures", "main_tables", "supp_figures", "supp_tables") for entry in plan.get(group, [])]
    findings = report.get("display_findings", {}); unique = set()
    if set(findings) != {entry["id"] for entry in displays}: problems.append("Executor findings must cover each actual figure/table once")
    for entry in displays:
        row = findings.get(entry["id"], {})
        if row.get("reviewed_file") != display_source(project, entry, layer, final):
            problems.append(f"{entry['id']}: finding must identify the actual inspected display file")
        if row.get("contract_hash") != contract_hash(entry): problems.append(f"{entry['id']}: reader finding does not bind its current specific contract")
        observation = row.get("observation", "")
        if not substantive(observation) or _norm(observation) in unique: problems.append(f"{entry['id']}: concrete non-copied rendered-display observation required")
        unique.add(_norm(observation))
    deviations = report.get("range_deviations", {})
    doc = dossier(project,layer)
    if measured_benchmark(project,doc) or report.get("acceptance_version")==4:
        metrics = metrics_report(project,layer,final)
        anchored = current_policy and layer == "science"
        if anchored:
            problems.extend(deviation_problems(project, metrics["attention"], report))
            from .maturity import measurement_problems
            problems.extend(measurement_problems(project, doc, report))
        for key, notices in ({} if anchored else metrics["attention"]).items():
            if not substantive(deviations.get(key)):
                problems.append(f"{key}: {', '.join(notices)}. Describe actual coverage vs closest examples in range_deviations.{key}, never pad")
        if final:
            for key,(before,after) in metrics["differences"].items():
                if key=="main_total" or (after is not None and key=="supplementary"):
                    problems.append(f"{key}: adaptation cites {before}, final Word has {after} bibliography entries. Reconcile current upload and sources")
                elif not substantive(report.get("citation_reconciliation",{}).get(key)):
                    problems.append(f"{key}: source citations {before}, rendered numeric count {after}. Identify actual CSL markers/Word citations in citation_reconciliation.{key}")
    elif layer == "science":
        metrics = citation_metrics(project); ranges = doc["adaptation"]["references"]["ranges"]
        for key, actual in metrics.items():
            if actual is not None and not ranges[key][0] <= actual <= ranges[key][1] and not substantive(deviations.get(key)):
                problems.append(f"{key} observed {actual}, benchmark range {ranges[key]}: justify coverage, never pad or lower the locked range")
    from .medicalstyle import verify as verify_medical_style
    problems.extend(verify_medical_style(project,report,layer,final))
    return problems
