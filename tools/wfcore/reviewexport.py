"""Opt-in local third-party reading snapshot; never a default archive or upload."""
import posixpath
import re
import shutil
import stat
from urllib.parse import quote, unquote, urlsplit

from . import reviewrounds
from .packagefreeze import _safe_path, _sha256


def _reader_texts(project, current, plan):
    """Render only the opt-in copy. Never alter the editable, citekey-bearing sources."""
    from .checks.refs import citekeys, BIB
    from .displayrefs import callouts, panel_callout_problems
    from .execution import run_logged
    from .manuscript_scope import chapters
    from .readiness import load

    main = "07_manuscript/full_manuscript.md"
    files = {row["id"]: row["file"] for group in ("main_figures", "main_tables", "supp_figures", "supp_tables")
             for row in plan.get(group, [])}
    for label, path in files.items():
        if path not in current or not path.startswith(("04_tables/", "05_figures/")):
            raise ValueError(f"Reader attachment must be an actual manuscript display: {label}")
    texts = {rel: (project/rel).read_text(encoding="utf-8") for rel in current if rel.endswith(".md")}
    calls = [call for rel, text in texts.items() if rel.startswith("07_manuscript/") for call in callouts(text)]
    unknown = {f"{kind} {number}" for kind, number, _ in calls} - files.keys()
    problems = panel_callout_problems(plan, calls)
    if unknown or problems:
        raise ValueError("Broken reader display references: " + ", ".join(sorted(unknown) + problems))
    keys = {key for text in texts.values() for key in citekeys(text)}
    if keys:
        from .refproof import validate_local_proof
        from pubmed.build_library import to_bibtex
        valid, errors, _ = validate_local_proof(project, required_keys=keys)
        if not valid:
            raise ValueError("Verify reader references: " + "; ".join(errors[:3]))
        entries = sorted(load(project, "06_refs/library.json")["entries"], key=lambda row: row["citekey"])
        if BIB not in current or (project/BIB).read_text(encoding="utf-8").strip() != to_bibtex(entries).strip():
            raise ValueError("Regenerate the bibliography from the verified library before reader export")
        pandoc = shutil.which("pandoc")
        if not pandoc:
            raise ValueError("Pandoc is required to expand citations in the optional reader copy")
    for rel, text in texts.items():
        if citekeys(text):
            command = [pandoc, str(project/rel), "--from=markdown-yaml_metadata_block", "--to=gfm-raw_html",
                       "--wrap=none", "--citeproc", "--fail-if-warnings", f"--bibliography={project/BIB}"]
            if rel != main and "{#refs}" not in text:
                command.append("--metadata=reference-section-title:References")
            run = run_logged(command, project=project, timeout=90)
            if run.returncode or not run.stdout.strip() or citekeys(run.stdout):
                raise ValueError(f"Unresolved reader citations in {rel}. See {run.log_path}")
            text = run.stdout
        if "{#refs}" in text or re.search(r"(?i)\[@[^\]]+\]", text):
            raise ValueError(f"Unexpanded references in reader copy: {rel}")
        if rel == main:
            for title, offset, body, end in chapters(text):
                if not offset or (title == "figure legends" and not any(key.startswith("Figure ") for key in files)):
                    continue
                if not text[body:end].strip():
                    raise ValueError(f"Empty chapter in reader copy: {title}")
            if re.search(r"(?im)^#{1,6}[ \t]+([^\n]+?)\s*\n#{1,6}[ \t]+\1[ \t]*$", text):
                raise ValueError("Repeated adjacent headings in reader copy")
            links = dict(files)
            for label, path in (("Supplementary Methods", "07_manuscript/supplementary_methods.md"),
                                ("Table captions", "04_tables/table_captions.md")):
                if path in current:
                    links[label] = path
            if links:
                text = text.rstrip() + "\n\n# Accompanying files\n\n" + "".join(
                    f"- [{label}]({quote(posixpath.relpath(path, posixpath.dirname(rel)))})\n"
                    for label, path in links.items())
        for link in re.findall(r"\]\(<?([^\s)>]+)", text):
            url = urlsplit(link)
            if url.scheme in {"https", "http", "mailto"} or not url.path:
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(rel), unquote(url.path)))
            if url.scheme or url.netloc or target not in current or target == BIB:
                raise ValueError(f"Missing or unsafe local attachment in {rel}: {link}")
        texts[rel] = text
    return texts


def verify_author_copy(project, record):
    proof = record["author_copy"]
    if (proof["round"] != record["id"] or not proof["files"] or
            "07_manuscript/full_manuscript.md" not in proof["files"]):
        raise ValueError("The reading copy does not identify this manuscript round")
    folder = _safe_path(project,proof["folder"])[1]
    if (not proof["folder"].startswith(".wf/author_reading/") or not folder.is_dir()
            or {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()} != set(proof["files"])):
        raise ValueError("The actual author copy attachment list changed. Reconcile and present the current version")
    for rel, digest in proof["files"].items():
        if rel not in record["after"]:
            raise ValueError(f"Unbound author attachment: {rel}")
        item = _safe_path(project, proof["folder"] + "/" + rel)[1]
        if not item.is_file() or _sha256(item) != digest:
            raise ValueError(f"Author copy changed: {rel}. Reconcile the original source and present the current version.")


def export(project,scope,words, *, author=False):
    current=reviewrounds.inputs(project,scope)
    rendered={}
    record = reviewrounds.latest(project,scope) or {}
    if scope == "manuscript":
        from .draftquality import require_draft
        require_draft(project, record, current=current)
    if author:
        if (scope != "manuscript" or not record.get("closed_at") or record.get("user_decision")
                or record.get("unresolved") or record.get("after") != current):
            raise ValueError("Only present a closed, current manuscript awaiting its actual author response")
        if record.get("author_copy"):
            try:
                verify_author_copy(project,record)
            except (OSError,ValueError):
                if not words.strip():
                    raise ValueError("The reading copy drifted. Reconcile edits first. Record the reason for reissuing with --why")
            else:
                return project / record["author_copy"]["folder"]
    if scope=="package":
        from .packagefreeze import expected_files
        uploads=expected_files(project)
        current={rel:digest for rel,digest in current.items() if rel in uploads}
    else:
        from .readiness import load
        plan=load(project,"01_protocol/artifact_plan.json")
        if _sha256(project/"01_protocol/artifact_plan.json") != current["01_protocol/artifact_plan.json"]:
            raise ValueError("Display plan changed before reader rendering")
        human={"07_manuscript/full_manuscript.md","07_manuscript/supplementary_methods.md",
               "05_figures/legends.md","04_tables/table_captions.md","06_refs/refs.bib"}
        human.update(e["file"] for group in ("main_figures","supp_figures","main_tables","supp_tables") for e in plan.get(group,[]))
        current={rel:digest for rel,digest in current.items() if rel in human}
        rendered=_reader_texts(project,current,plan)
        if any(_sha256(project/rel)!=digest for rel,digest in current.items()):
            raise ValueError("Reader source changed during citation rendering")
        current.pop("06_refs/refs.bib", None)
    root = "author_reading" if author else "external_review"
    folder=project/".wf"/root/f"{scope}-{reviewrounds.now().replace(':','').replace('.','')}"
    folder.mkdir(parents=True,exist_ok=False)
    try:
        for rel,digest in current.items():
            destination=folder/rel; destination.parent.mkdir(parents=True,exist_ok=True)
            if rel in rendered:
                destination.write_text(rendered[rel], encoding="utf-8")
            else:
                shutil.copy2(project/rel,destination)
                if _sha256(destination)!=digest: raise ValueError("Reading snapshot drifted while copying")
            if _sha256(project/rel)!=digest: raise ValueError("Reader source changed while copying")
            destination.chmod(destination.stat().st_mode & ~stat.S_IWUSR)
        if author:
            if reviewrounds.inputs(project,scope) != record["after"] or reviewrounds.latest(project,scope) != record:
                raise ValueError("Manuscript round changed while rendering the author copy")
            proof = dict(round=record["id"], folder=folder.relative_to(project).as_posix(),
                         files={rel:_sha256(folder/rel) for rel in current})
            if record.get("author_copy"):
                proof["reissued_because"] = words.strip()
            record["author_copy"] = proof
            verify_author_copy(project,record)
            reviewrounds.save(project,record)
            return folder
        changes=record.get("changes",[])
        detail="\n".join(f"- {rel}: {why}" for rel,why in changes)
        if len(detail)>2500: detail="Changes are recorded in the workflow round; ask for the specific affected section.\n"+"\n".join(f"- {r}" for r,_ in changes)
        summary=folder/"变更说明.md"
        summary.write_text(f"# 第三方只读审阅版本\n\n用户请求：{words}\n\n轮次：{record.get('id','current')}；范围：{scope}。\n\n{detail or '本次为初始只读版本，无此前修订。'}\n\n此副本不是新的审阅通过或投稿确认。\n",encoding="utf-8")
        summary.chmod(summary.stat().st_mode & ~stat.S_IWUSR)
    except Exception:
        # Preserve partial evidence for diagnosis rather than deleting user material.
        raise
    return folder
