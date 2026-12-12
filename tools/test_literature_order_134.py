"""Full-text reading before writing, without replaying an upgraded study."""
import argparse
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from wfcore import cli, registry
from wfcore.checks import Ctx
from wfcore.checks.refs import deepread_cited, _deepread_sections
from wfcore.state import State


class LiteratureOrderTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(prefix="medpaper-literature-order-")
        self.addCleanup(self.folder.cleanup)
        self.project = Path(self.folder.name)
        self.pipe = registry.load()

    def advance(self, current, done=()):
        state = State(self.project).create("medpaper", "1.33.0", current)
        for sid in done:
            state.data["stages"][sid] = {"status": "done", "completed_at": "2026-12-01T00:00:00Z"}
        state.save()
        with patch.object(cli, "_load", return_value=(self.pipe, state, self.project)), \
                patch.object(cli.gates, "run_stage", return_value=[]), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.cmd_advance(argparse.Namespace(force=False, note="Synthetic transition check")), 0)
        return State(self.project).load()

    def test_new_route_reads_before_introduction_without_extra_stage(self):
        self.assertEqual(len(self.pipe.stages), 25)
        self.assertEqual(self.advance("S13_reflib").current, "S15_deepread")
        self.assertEqual(self.advance("S15_deepread").current, "S14_introduction")
        self.assertEqual(self.advance("S14_introduction", ["S15_deepread"]).current, "S16_discussion")

    def test_in_progress_old_introduction_is_preserved_then_reading_completed(self):
        paper = self.project / "07_manuscript/introduction.md"
        paper.parent.mkdir()
        paper.write_text("# Introduction\nAccepted author wording.\n", encoding="utf-8")
        before = paper.read_bytes()
        state = self.advance("S14_introduction")
        self.assertEqual(state.current, "S15_deepread")
        self.assertTrue(state.is_done("S14_introduction"))
        self.assertEqual(paper.read_bytes(), before)
        self.assertEqual(self.advance("S15_deepread", ["S14_introduction"]).current, "S16_discussion")

    def citation_check(self, selected, section, text):
        rel = f"07_manuscript/{section}.md"
        path = self.project / rel
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
        index = self.project / "06_refs/deepread/deepread_index.json"
        index.parent.mkdir(parents=True, exist_ok=True)
        index.write_text(json.dumps({"selected": selected}), encoding="utf-8")
        sid = "S14_introduction" if section == "introduction" else "S16_discussion"
        state = State(self.project).create("medpaper", "1.34.0", sid)
        return deepread_cited(Ctx(self.pipe, state, self.project, self.pipe.stage(sid),
                                 {"check": "deepread_cited", "path": rel, "section": section}))

    def test_sources_only_required_in_the_sections_they_actually_support(self):
        selected = [{"citekey": "burden", "sections": ["introduction"]},
                    {"citekey": "contrast", "sections": ["discussion"]},
                    {"citekey": "shared", "sections": ["introduction", "discussion"]}]
        self.assertTrue(self.citation_check(selected, "introduction", "Context [@burden; @shared].").ok)
        self.assertTrue(self.citation_check(selected, "discussion", "Comparison [@contrast; @shared].").ok)
        self.assertFalse(self.citation_check(selected, "discussion", "Comparison [@contrast].").ok)

    def test_legacy_selection_still_requires_discussion_engagement(self):
        selected = [{"citekey": "prior"}]
        self.assertFalse(self.citation_check(selected, "discussion", "No reference.").ok)
        self.assertTrue(self.citation_check(selected, "discussion", "Comparison [@prior].").ok)
        self.assertTrue(self.citation_check(selected, "introduction", "Unrelated background.").ok)

    def test_empty_or_unknown_roles_are_not_a_citation_waiver(self):
        for sections in ([], "introduction", ["other"], ["discussion", "discussion"]):
            with self.subTest(sections=sections):
                with self.assertRaises(ValueError):
                    _deepread_sections({"sections": sections})


if __name__ == "__main__":
    unittest.main(verbosity=2)
