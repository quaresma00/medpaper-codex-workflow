"""Fast installation checks using synthetic local files, never a real study."""
from __future__ import annotations

from pathlib import Path
import tempfile


def main() -> int:
    from docx import Document
    from openpyxl import Workbook, load_workbook
    from wfcore import checks, registry
    from wfcore.engineintegrity import verify_engine
    from wfcore.state import State

    verify_engine(Path(__file__).resolve().parents[1])
    pipe = registry.load()
    checks.load_all()
    assert len(pipe.stages) == 25
    assert all(checks.get(spec["check"]) for stage in pipe.stages for spec in stage.gate)
    with tempfile.TemporaryDirectory(prefix="medpaper-install-smoke-") as folder:
        project = Path(folder)
        state = State(project).create("medpaper", pipe.meta["version"], pipe.stages[0].id)
        assert State(project).load().current == pipe.stages[0].id
        spec = {"check": "md_sections", "path": "methods.md", "headings": ["Methods"]}
        context = checks.Ctx(pipe, state, project, pipe.stages[0], spec)
        (project / "methods.md").write_text("# Methods\n\nSynthetic installation example.\n", encoding="utf-8")
        assert checks.get("md_sections")(context).ok
        (project / "methods.md").write_text("No required section", encoding="utf-8")
        assert not checks.get("md_sections")(context).ok
        workbook = Workbook()
        workbook.active.append(["Synthetic value", 2])
        workbook.save(project / "table.xlsx")
        returned = load_workbook(project / "table.xlsx")
        assert returned.active.cell(1, 2).value == 2
        returned.close()
        document = Document()
        document.add_paragraph("Synthetic installation example.")
        document.save(project / "paper.docx")
        assert Document(project / "paper.docx").paragraphs[0].text == "Synthetic installation example."
    print("Installation smoke OK — state, registered gates, rejection behavior and Office read/write.")
    print("Study scientific/medical/visual acceptance remains pending at its own stages.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
