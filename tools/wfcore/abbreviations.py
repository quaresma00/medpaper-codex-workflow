"""One reading policy for assembled science, journal drafts and actual uploads."""
from __future__ import annotations

import re
from collections import defaultdict

from . import abbrtext as terms
from .readiness import load
from .submissionlayout import declaration_parents, TARGET

SCOPES = ("title","abstract","body","tables","figures","supplements","central")
NAMES = dict(zip(SCOPES, ("题名","摘要","正文","表格","图片","独立补件","集中缩写表")))
DISPLAY = {"tables","figures"}
HEADING = re.compile(r"(?m)^(#{1,6})[ \t]+(.+?)[ \t]*$")
REFERENCE = re.compile(
    r"(?i)\b(?:see|refer to|listed in|defined in|given in|provided in|found in)\s+"
    r"(?:the\s+)?(?:central\s+|master\s+)?(?:list of abbreviations|abbreviations(?: list| section)?|"
    r"glossary)\b|\babbreviations?\b[^\n.]{0,65}\b(?:declarations(?: and statements)?|statements and declarations)\b")


def validate_policy(project, context, req):
    """Every mandatory override or exemption needs the current, applicable clause."""
    target = load(project,TARGET)
    policy = target.get("abbreviation_policy")
    if policy is None and not context.get("abbreviation_schema"):
        return _legacy_problems(target)
    if not isinstance(policy,dict) or set(policy) != set(SCOPES):
        return ["abbreviation_policy needs title, abstract, body, tables, figures, supplements and central. Use auto when unspecified"]
    rows = {r["id"]:r for r in req.get("guide_rules",[]) if isinstance(r,dict) and r.get("id") and not r.get("superseded_by")}
    problems = []
    for scope, cfg in policy.items():
        try:
            allowed = {"auto","avoid","forbidden","first_use","local_required"}
            keys = {"mode","rule_id","exempt","define"}
            if scope=="central":
                allowed = {"auto","required","forbidden"}
                keys = {"mode","position","heading","coverage","rule_id"}
                if cfg.get("position","auto") not in {"auto","declarations","standalone"}:
                    raise ValueError("position must be auto, declarations or standalone")
                if cfg.get("coverage","displays") not in {"displays","all"}:
                    raise ValueError("coverage must be displays or all")
                if not isinstance(cfg.get("heading",""),str) or ("heading" in cfg and not cfg["heading"].strip()):
                    raise ValueError("give the actual glossary heading")
            elif scope=="tables":
                keys.add("at")
                if cfg.get("at","any") not in {"any","footnotes"}:
                    raise ValueError("at must be any or footnotes")
            elif scope=="figures":
                keys.add("at")
                if cfg.get("at","any") not in {"any","legend"}:
                    raise ValueError("at must be any or legend")
            if not isinstance(cfg,dict) or set(cfg)-keys or cfg.get("mode") not in allowed:
                raise ValueError("unsupported fields or missing scope mode")
            for name in ("exempt","define"):
                if not isinstance(cfg.get(name,[]),list) or any(not isinstance(k,str) or not k.strip() for k in cfg.get(name,[])):
                    raise ValueError("exempt and define must be term lists")
            if {terms.term_key(t) for t in cfg.get("exempt",[])} & {terms.term_key(t) for t in cfg.get("define",[])}:
                raise ValueError("the same term cannot be exempt and required")
            if cfg.get("at") in {"footnotes","legend"} and cfg["mode"]!="local_required":
                raise ValueError("mandatory table notes or figure legends use local_required")
            # A guide hint (avoid) must never become a blanket prohibition.
            mandatory = cfg["mode"] not in {"auto","avoid"}
            if mandatory or cfg.get("exempt") or cfg.get("define") or "rule_id" in cfg:
                row = rows.get(cfg.get("rule_id"),{})
                if (row.get("status") not in ({"required"} if mandatory else {"required","allowed","recommended"})
                        or row.get("source_id") not in context["sources"]
                        or not row.get("locator") or not row.get("quote")):
                    raise ValueError("bind the applicable clause by rule_id in this attempt, not a URL or earlier guide")
                if row.get("check",{}).get("type") not in {"manual","profile"}:
                    raise ValueError("cite the abbreviation rule, not an unrelated measurement")
                if row["check"]["type"]=="profile" and row["check"].get("field")!="abbreviation_policy":
                    raise ValueError("profile rule must cover abbreviation_policy")
        except (KeyError, AttributeError, TypeError, ValueError) as exc:
            problems.append(f"abbreviation_policy.{scope}: {exc}")
    return problems


def _legacy_problems(target):
    placement = target.get("abbreviation_placement","central")
    if placement not in ("central","local_required"):
        return ["abbreviation_placement must be central or local_required"]
    if placement=="local_required":
        guide = target.get("guidelines_url")
        if not guide or guide not in str(target.get("abbreviation_rule_source","")):
            return ["local_required override lacks the exact official guidelines URL"]
    return []


def glossary_blocks(text, target=None):
    """Locate a free-standing or nested list with its actual parent, even if empty."""
    target = target or {}
    central = target.get("abbreviation_policy",{}).get("central",{})
    headings = {"abbreviations","list of abbreviations",central.get("heading","Abbreviations").casefold()}
    parent = ""
    marks = list(HEADING.finditer(text))
    for index, mark in enumerate(marks):
        level, title = len(mark[1]),mark[2].strip("* :#").casefold()
        if level==1:
            parent=title
        if title not in headings:
            continue
        position = ("standalone" if level==1 else
                    "declarations" if parent in declaration_parents(target) else "other")
        end = next((m.start() for m in marks[index+1:] if len(m[1])<=level),len(text))
        yield position,title,text[mark.end():end]


def _word_count(text):
    """Longest local definition list. Do not count surrounding legend sentences."""
    lengths=[]
    for line in re.split(r"\n\s*\n",text):
        labelled = re.search(r"(?is)\babbreviations?\s*[:：]\s*(.*)",line)
        if labelled:
            lengths.append(len(labelled[1].split()))
        elif re.search(r"(?i)\b(?:denotes|stands for|means)\b",line):
            lengths.append(sum(len(sentence.split()) for sentence in re.split(r"(?<=\.)\s+",line)
                               if re.search(r"(?i)\b(?:denotes|stands for|means)\b",sentence)))
    return max(lengths,default=0)


def _location(segments, offset):
    for rel, start, text in segments:
        if offset < len(text)+2:
            return f"{rel} ¶{start+text.count(chr(10),0,offset)}"
        offset -= len(text)+2
    return segments[-1][0]


def evaluate(scopes, full, target, plan, *, thresholds=(8,50), notes=None, warnings=()):
    """Independent local definitions and a central list can both be required."""
    policy = target.get("abbreviation_policy",{})
    local = not policy and target.get("abbreviation_placement")=="local_required"
    central = policy.get("central",{})
    mode = central.get("mode","auto")
    problems, advice = [] if policy else _legacy_problems(target), list(warnings)
    definitions = {}
    plan_defs = plan.get("abbreviation_policy",{}).get("definitions",{})
    planned = {terms.term_key(x if isinstance(x,str) else x.get("term",""))
               for x in plan_defs if isinstance(x,(dict,str))} - {""}
    blocks = list(glossary_blocks(full,target))
    if len(blocks)>1:
        problems.append("集中缩写表重复出现，请核对实际章节")
    if blocks:
        position,title,content=blocks[0]
        if mode=="forbidden":
            problems.append("期刊明确禁止集中缩写表")
        if position=="other" or central.get("position","auto") not in {"auto",position}:
            problems.append("集中缩写表所在章节不符")
        if central.get("heading") and title != central["heading"].casefold().strip():
            problems.append("集中缩写表标题与当前规则不符")
        glossary = terms.scan(content,known=planned,glossary=True)
        definitions = {key:pairs[0][1] for key,pairs in glossary.definitions.items()}
        if not definitions:
            problems.append("集中缩写表为空或无法解析，请核对实际释义")
        for key in sorted(glossary.conflicts):
            problems.append(f"集中缩写表 {key} 存在冲突释义")
        for key in sorted(glossary.uncertain-set(definitions)):
            advice.append(f"集中缩写表 {key} 释义未能判定")
    used,display,referenced,meanings = set(),set(),set(),{}
    local_only=True
    longest=0
    exceptions=[]
    unresolved=[]
    for label,segments in scopes.items():
        scope,_,name = label.partition(":")
        cfg = policy.get(scope,{})
        action = cfg.get("mode","local_required" if local and scope in DISPLAY else "auto")
        text = "\n\n".join(t for _,_,t in segments)
        known = set(cfg.get("define",[])) | (planned if scope in DISPLAY else set())
        result = terms.scan(text,known=known)
        if cfg.get("exempt"):
            applied = set(result.uses) & {terms.term_key(k) for k in cfg["exempt"]}
            if applied:
                exceptions.append(f"{NAMES[scope]} {', '.join(sorted(applied))} 按 {cfg['rule_id']} 豁免")
            result = terms.scan(text,known=known,exempt=cfg["exempt"])
        where = name or NAMES[scope]
        used.update(result.uses)
        if scope in DISPLAY:
            display.update(result.uses)
            if result.uses and action!="local_required":
                local_only=False
            longest = max(longest,_word_count(text))
            if REFERENCE.search(text):
                referenced.add(where)
            if re.search(r"(?i)\babbreviations?\s*:",text) and not result.definitions:
                advice.append(f"{where} {segments[0][0]} 缩写清单无法可靠解析")
        explained=set(result.definitions)
        local_scan=result
        if cfg.get("at") in {"footnotes","legend"}:
            local_scan=terms.scan((notes or {}).get(label,""),known=known)
            explained=set(local_scan.definitions)
        for key,positions in result.uses.items():
            loc = f"{where} {_location(segments,positions[0])} {key}"
            if key in result.conflicts:
                problems.append(f"{loc} 同一阅读范围内释义冲突")
            if key in result.definitions:
                value = result.definitions[key][0][1]
                if key in definitions and not terms.equivalent(value,definitions[key]):
                    problems.append(f"{loc} 与集中缩写表释义冲突")
                if key in meanings and not terms.equivalent(value,meanings[key]):
                    advice.append(f"{loc} 与其他阅读范围的释义不同，请复核语境")
                meanings[key]=value
            if action=="forbidden":
                problems.append(f"{loc} 期刊禁止在此使用")
            elif action=="avoid":
                advice.append(f"{loc} 尽量改用全称" + ("，首用未释义" if key in result.undefined else ""))
            elif action=="local_required" and key in local_scan.uncertain and key not in explained:
                advice.append(f"{loc} 本处释义存在歧义，请审读")
            elif action=="local_required" and key not in explained:
                problems.append(f"{loc} 缺少本处释义" + {"footnotes":"（表注）","legend":"（图注）"}.get(cfg.get("at"),""))
            elif action=="first_use" and positions[0] in result.ambiguous_at.get(key,[]):
                advice.append(f"{loc} 首次释义存在歧义，请审读")
            elif action=="first_use" and key in result.undefined:
                problems.append(f"{loc} 首用未释义")
            elif action=="auto" and key in result.undefined:
                if scope in DISPLAY:
                    if key not in explained and key not in definitions:
                        unresolved.append((loc,key))
                else:
                    advice.append(f"{loc} 首用未释义，请核对")
            if key in result.uncertain and key not in explained and action not in ("first_use","local_required"):
                advice.append(f"{loc} 释义存在歧义，请审读")
    crowded = len(display)>thresholds[0] or longest>thresholds[1]
    require = mode=="required" or referenced or (crowded and mode=="auto" and not local_only)
    if require and not blocks:
        reason = ("、".join(sorted(referenced))+" 指向的" if referenced else
                  "期刊要求的" if mode=="required" else "图表释义拥挤，所需的")
        problems.append(f"{reason}集中缩写表未找到")
    if blocks:
        expected = used if central.get("coverage")=="all" else display
        missing = sorted(expected - definitions.keys())
        if missing:
            problems.append("集中缩写表缺少 " + ", ".join(missing))
    advice.extend(f"{loc} 未找到可读释义" for loc,key in unresolved if not blocks)
    if planned:
        for group,delta in (("实际新增",display-planned),("计划有但成稿未检出",planned-display)):
            if delta:
                advice.append(f"图表缩写{group} {', '.join(sorted(delta))}，核对用词及计划")
    return {"defects":list(dict.fromkeys(problems)), "review":list(dict.fromkeys(advice)),
            "exceptions":sorted(set(exceptions)), "display_terms":sorted(display),"longest_list":longest,
            "central":blocks[0][0] if blocks else "absent", "crowded":crowded,
            "basis":"期刊规则" if mode!="auto" else "图表引用" if referenced else
                    "各图表均按本刊要求就地解释" if display and local_only else "图表拥挤程度与独立可读性"}


TABLE = re.compile(r"(?i)^\s*(?:(supplementary|supplemental)\s+)?table\s*(S?\d+)\b")


def _table_name(text, fallback):
    match = TABLE.match(text)
    if not match:
        return fallback
    number = match[2].upper()
    return "Table " + ("S" if match[1] and not number.startswith("S") else "") + number


def _tables(path, rel, entries, warnings):
    """Read displayed cells, keeping independent worksheets and note regions separate."""
    from openpyxl import load_workbook
    book = load_workbook(path, data_only=True)
    try:
        for sheet in book:
            if sheet.sheet_state!="visible":
                continue
            entry = next((e for e in entries if e.get("sheet")==sheet.title),{})
            if len(book.sheetnames)==1 and len(entries)==1:
                entry = entries[0]
            values = {}
            for i,row in enumerate(sheet.iter_rows(),1):
                if sheet.row_dimensions[i].hidden:
                    continue
                text = "\t".join(str(c.value) for c in row if c.value is not None)
                if text.strip():
                    values[i] = text
            source = rel+" / "+sheet.title
            if not values:
                warnings.append(source+" 未提取到可见单元格，请核对")
                continue
            label = _table_name(next(iter(values.values())),_table_name(sheet.title,entry.get("id",source)))
            last = entry.get("body_end")
            if not last:
                ruled = [i for i in values if i>int(entry.get("header_end",2))
                         and all(c.border.bottom and c.border.bottom.style for c in sheet[i])]
                if len(ruled)==1:
                    last = ruled[0]
            notes = [text for i,text in values.items() if (last and i>int(last)) or
                     (not last and re.match(r"(?i)^(?:abbreviations?|notes?)\s*[:：]",text.strip()))]
            yield "tables:"+label,(source,1,"\n".join(values.get(i,"") for i in range(1,max(values)+1))),"\n".join(notes)
    finally:
        book.close()


def _word(path, rel, target, tables, legends, warnings):
    """Use real paragraph markers, table cells and captions, without matching abstract subheads."""
    import xml.etree.ElementTree as ET
    import zipfile
    from .submission import W
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
    def text(p):
        return "".join(t.text or "" for t in p.iter(W+"t")).strip()
    explicit = any(b.get(W+"name","").startswith("medpaper_section_") for b in root.iter(W+"bookmarkStart"))
    headings = set(terms._PARTS) | declaration_parents(target) | {"abbreviations","list of abbreviations"}
    headings.update(s.casefold() for s in target.get("main_text_headings",{}).values())
    headings.add(target.get("abbreviation_policy",{}).get("central",{}).get("heading","Abbreviations").casefold())
    lines, after, count = [],False,0
    for p in root.find(W+"body"):
        if p.tag==W+"tbl":
            count+=1
            caption = p.find(W+"tblPr/"+W+"tblCaption")
            name = caption.get(W+"val","").removeprefix("medpaper-threeline:") if caption is not None else ""
            title = lines[-1].lstrip("# ") if lines else ""
            if TABLE.match(title) or (name and title and not lines[-1].startswith("#")):
                lines[-1]=""
            else:
                title=""
            label = _table_name(title,name or f"{rel} 表 {count}")
            cells = [title] + ["\t".join(text(c) for c in row.findall(W+"tc")) for row in p.findall(W+"tr")]
            tables.append(("tables:"+label,(rel, len(lines)+1,"\n".join(cells)),""))
            after=True
            continue
        if p.tag!=W+"p":
            continue
        value=text(p)
        marks = [b.get(W+"name","") for b in p.iter(W+"bookmarkStart")]
        if "medpaper_supplement_list" in marks:
            break  # The file directory is neither a figure legend nor a source of definitions.
        if any(b.startswith("medpaper_caption_") for b in marks):
            legends.append((rel,value))
            after=False
            lines.append("")
            continue
        if not value:
            lines.append("")
            continue
        style = p.find(W+"pPr/"+W+"pStyle")
        style = style.get(W+"val","") if style is not None else ""
        section = any(b.startswith("medpaper_section_") for b in marks)
        if after and not section and not TABLE.match(value) and (
                any(b.startswith("medpaper_table_") for b in marks) or
                re.match(r"(?i)^(?:notes?|abbreviations?)\s*[:：]",value)):
            key,(source,start,cells),notes=tables[-1]
            tables[-1]=(key,(source,start,cells+"\n"+value),notes+"\n"+value)
            lines.append("")
            continue
        after=False
        h1 = section if explicit else (style in {"Heading1","SectionHeading"} or
                                      value.casefold().rstrip(":") in headings and style!="Heading2")
        h2 = style in {"Heading2","SectionHeading"} or any(b.startswith("medpaper_enditem_") for b in marks)
        prefix = "# " if h1 or not any(lines) else "## " if h2 else ""
        lines.append(prefix+value)
    if not any(lines) and not count:
        warnings.append(rel+" 无可核实的正文文字，请目视核查")
    if any(True for _ in root.iter(W+"drawing")):
        warnings.append(rel+" 内嵌图中文字须看实图核对")
    return "\n".join(lines)


def _notes(scopes,tables):
    # Capture legends before appending image text. A panel label is not a legend definition.
    notes={key:"\n".join(t for _,_,t in parts) for key,parts in scopes.items() if key.startswith("figures:")}
    for key,segment,note in tables:
        if key in notes:
            key += " ("+segment[0]+")"
        scopes.setdefault(key,[]).append(segment)
        notes[key]=note
    return notes


def _figure(project,entry,rel,scopes,warnings,sources=None):
    from .medicalstyle import display_surfaces, _figure_text_inputs
    if sources is not None:
        sources.update(_figure_text_inputs(project,entry,rel))
    _,surfaces=display_surfaces(project,{**entry,"file":rel},final=True)
    visible="\n".join(text for _,text in surfaces)
    if visible.strip():
        scopes.setdefault("figures:"+entry["id"],[]).append((rel,1,visible))
    else:
        warnings.append(f"{entry['id']} {rel} 图内文字无法自动核实，须看实图核对")


def draft(ctx):
    science=ctx.stage.id.startswith("S17")
    target={} if science or not ctx.exists(TARGET) else ctx.read_json(TARGET)
    plan_path="01_protocol/artifact_plan.json"
    plan=ctx.read_json(plan_path) if ctx.exists(plan_path) else {}
    folder="07_manuscript/" if science else "08_submission/integration/"
    main=ctx.spec.get("manuscript",folder+"full_manuscript.md")
    full=ctx.read(main) if ctx.exists(main) else ""
    if ctx.stage.id.startswith("S21"):
        statements=ctx.spec.get("statements",folder+"statements.md")
        if ctx.exists(statements) and list(glossary_blocks(ctx.read(statements),target)):
            full=ctx.read(statements)
    paths=[main,folder+"supplementary_methods.md",*ctx.spec.get("display_text_paths",
           ["05_figures/legends.md","04_tables/table_captions.md"])]
    docs=[(ctx.p(p).relative_to(ctx.project).as_posix(),ctx.read(p)) for p in paths if ctx.exists(p)]
    scopes=terms.reading_scopes(docs,target)
    warnings,tables,images=[],[],[]
    books=defaultdict(list)
    from .benchmark import display_source
    for group in ("main_tables","supp_tables","main_figures","supp_figures"):
        for entry in plan.get(group,[]):
            try:
                rel=display_source(ctx.project,entry,"science" if science else "journal",False)
            except ValueError as exc:
                warnings.append(str(exc))
                continue
            if group.endswith("figures"):
                images.append((entry,rel))
            elif rel.lower().endswith(".xlsx"):
                books[rel].append(entry)
    if science and not books:
        for glob in ("04_tables/main/*.xlsx","04_tables/supplementary/*.xlsx"):
            for path in ctx.glob(glob):
                books[path.relative_to(ctx.project).as_posix()]=[]
    for rel,entries in books.items():
        tables.extend(_tables(ctx.project/rel,rel,entries,warnings))
    notes=_notes(scopes,tables)
    for entry,rel in images:
        _figure(ctx.project,entry,rel,scopes,warnings)
    if not scopes:
        warnings.append("未提取到可核实的阅读范围，须确认稿件与图表来源")
    report=evaluate(scopes,full,target,plan,notes=notes,warnings=warnings,
                    thresholds=(int(ctx.target("abbreviation_centralize_threshold",8)),
                                int(ctx.target("abbreviation_local_words_max",50))))
    if ctx.stage.id.startswith("S21") and target.get("abbreviation_policy"):
        # Routing precedes assembly. Check the adapted text at S22, not the unadapted copy.
        report["review"].extend(report.pop("defects"))
        report["defects"]=[]
    return report


def final_check(project, manifest, files, sources=None):
    """Only actual uploads may supply a definition at the submission gate."""
    from .submissionlayout import main_plan, _supplement
    from .medicalstyle import visible
    target=load(project,TARGET) if (project/TARGET).is_file() else {}
    plan=main_plan(project)
    figures=[e for key in ("main_figures","supp_figures") for e in plan.get(key,[])]
    entries=[e for key in ("main_tables","supp_tables") for e in plan.get(key,[])]
    warnings,tables,legends,docs,images=[],[],[],[],[]
    full,aliases="",{}
    def add(rel,name,content):
        key=f"{len(docs)}/{name}.md"
        aliases[key]=rel
        docs.append((key,content))
    for item in manifest.get("items",[]):
        rel,role=item.get("file"),item.get("role","")
        if rel not in files or not item.get("upload",True):
            continue
        path=files[rel]
        ext=path.suffix.lower()
        if role not in {"manuscript","title_page","figure_legends","table","tables","figure","figures","main_figure"} and not _supplement(item):
            continue
        if ext==".xlsx":
            tables.extend(_tables(path,rel,[e for e in entries if e.get("file")==rel],warnings))
            continue
        if ext in {".svg",".tif",".tiff",".png",".jpg",".jpeg"} or (ext==".pdf" and "figure" in role):
            entry=next((e for e in figures if e.get("file")==rel or e.get("id") in
                        {item.get("id"),item.get("artifact_id")}),{"id":item.get("artifact_id") or item.get("id") or rel})
            images.append((entry,rel))
            continue
        if ext==".docx":
            content=_word(path,rel,target,tables,legends,warnings)
        elif ext in {".md",".txt",".pdf"}:
            content=visible(path)
            if ext==".pdf":
                warnings.append(rel+" PDF 标题与阅读顺序须核对原页")
        else:
            warnings.append(rel+" 无法自动核对缩写，请核对原文件")
            continue
        if role=="manuscript":
            full=content
            add(rel,"full_manuscript",content)
        elif role=="title_page":
            add(rel,"title_page",content)
        elif "legend" in role or role=="supplementary_figures":
            add(rel,"supplementary_figure_legends" if role=="supplementary_figures" else role,content)
        elif _supplement(item) and content.strip():
            add(rel,"supplementary_"+path.name,content)
    for rel,content in legends:
        add(rel,"figure_legends",content)
    scopes=terms.reading_scopes(docs,target)
    scopes={key:[(aliases[r],n,t) for r,n,t in parts] for key,parts in scopes.items()}
    notes=_notes(scopes,tables)
    for entry,rel in images:
        _figure(project,entry,rel,scopes,warnings,sources)
    if not scopes.get("body") or not scopes.get("abstract"):
        warnings.append("主稿正文或摘要未能独立定位，请核对实际章节")
    return evaluate(scopes,full,target,plan,notes=notes,warnings=warnings)


def measured(project):
    from .submissionqc import RECEIPT
    if (project/RECEIPT).is_file():
        return next((r["abbreviations"] for r in load(project,RECEIPT).get("rows",[]) if "abbreviations" in r),None)


def summary(project):
    report=measured(project)
    if not report:
        return ""
    location={"absent":"未设","standalone":"独立成节","declarations":"声明内","other":"位置待核对"}
    lines=[f"集中缩写表{location[report['central']]}，依据为{report['basis']}。"]
    for label,key in (("漏项或冲突","defects"),("需人工辨别","review"),("适用例外","exceptions")):
        if report[key]:
            lines.append("- "+label+"　"+"；".join(report[key][:6]))
            if len(report[key])>6:
                lines.append(f"  另有 {len(report[key])-6} 项，见现有 SUBMISSION_CHECKLIST.md。")
    return "\n".join(lines)
