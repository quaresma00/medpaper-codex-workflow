"""Assess available study facts; print only the specific unresolved questions."""
import argparse
import json
from pathlib import Path
from wfcore import paths, studypolicy
from wfcore.revision import guard_outputs

def main():
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("--project",type=Path)
    parser.add_argument("--apply",action="store_true",help="S21 only: fill missing supported declaration fields, never overwrite author facts")
    parser.add_argument("--questions",action="store_true",help="Show unresolved source-specific choices without modifying the study")
    parser.add_argument("--answers-file",type=Path,help="UTF-8 JSON of actual user selections, keyed by the returned source key")
    args=parser.parse_args(); project=(args.project or paths.project_dir()).resolve()
    try:
        if args.questions:
            if args.apply or args.answers_file: raise ValueError("Use --questions alone")
            print(json.dumps(studypolicy.assess(project)["questions"],ensure_ascii=False))
            return 0
        if args.apply or args.answers_file:
            from wfcore.state import State
            state=State(project).load()
            from wfcore.revision import permits
            if args.apply and state.current!="S21_authors" and not permits(project,"S21_authors"):
                raise ValueError("Declaration merge belongs to S21")
            if args.answers_file and state.current not in {"S03_protocol","S21_authors"} and not permits(project,"S03_protocol"):
                raise ValueError("Record actual answers at S03 or S21 or the scoped protocol correction")
        guard_outputs(project,[project/studypolicy.REPORT])
        answers=json.loads(args.answers_file.read_text(encoding="utf-8-sig")) if args.answers_file else None
        result=studypolicy.save(project,answers)
        if args.apply:
            from wfcore.state import State
            from wfcore.readiness import atomic_json
            path=project/"00_input/author_info.json"
            facts=json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
            merged=studypolicy.author_declarations(project,facts)
            if merged!=facts:
                guard_outputs(project,[path])
                atomic_json(path,merged)
        print(json.dumps({"assessment":studypolicy.REPORT,"specific_unresolved":result["unresolved"],"questions":result["questions"]},ensure_ascii=False))
        return 2 if result["unresolved"] else 0
    except (OSError,ValueError,KeyError) as exc: print(str(exc)); return 2
if __name__=="__main__": raise SystemExit(main())
