"""Synthetic author-copy and final-audit regressions. Nothing is submitted."""
import json
from pathlib import Path
import tempfile
import unittest

from docx import Document
from manuscript.build_docx import normalize_docx
from test_source_aligned import DEFAULT_STYLE
from wfcore import finalcopy, journalcontext, packagefreeze, registry
from wfcore.checks import Ctx
from wfcore.checks.artifacts import submission_audit_matches_freeze
from wfcore.readiness import atomic_json
from wfcore.state import State


class SubmissionIntegrity(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="medpaper-delivery-")
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name).resolve()
        self.state = State(self.project).create("medpaper", "1.36.0", "S25_submission_audit")
        pipe = registry.load()
        self.ctx = Ctx(pipe, self.state, self.project, pipe.stage(self.state.current), {})
        self.rel = "08_submission/bundle/tables.docx"
        self.docx = self.project / self.rel
        self.docx.parent.mkdir(parents=True)
        self.manifest = self.project / packagefreeze.MANIFEST_REL
        self.item = {"file": self.rel, "role": "tables"}
        atomic_json(self.manifest, {"items": [self.item]})
        self.audit = self.project / "08_submission/independent_submission_audit.md"
        self.freeze = "A" * 64
        atomic_json(self.project / packagefreeze.FREEZE_REL, {"freeze_id": self.freeze})
        self.context = packagefreeze.sync_evidence(self.project)["audit_context_id"]

    def verdict(self, freeze=None, context=None, extra=""):
        text = (f"## Verdict\nPASS\nFreeze ID: {freeze or self.freeze}\n"
                f"Audit context ID: {context or self.context}\n{extra}")
        for title in ("Reader comprehension", "Medical presentation", "Editorial screening and low-level errors"):
            text += (f"\n## {title}\nThe synthetic comparison includes its population and follow-up "
                     "interval, and each unadjusted estimate uses the denominator shown in the table.\n")
        self.audit.write_text(text, encoding="utf-8")
        return submission_audit_matches_freeze(self.ctx)

    def test_reject_stale_or_duplicate_verdict_ids_when_current_ids_appear_elsewhere(self):
        self.assertTrue(self.verdict().ok)
        self.assertFalse(self.verdict("B"*64, extra=f"## History\nFreeze ID: {self.freeze}").ok)
        self.assertFalse(self.verdict(context="C"*64, extra=f"~~~\nAudit context ID: {self.context}\n~~~").ok)
        self.assertFalse(self.verdict(extra=f"Freeze ID: {self.freeze}").ok)
        self.assertFalse(self.verdict(extra=f"Audit context ID: {'D'*64}").ok)

    def test_inheritance_requires_actual_ancestor_and_substantive_prior_reading(self):
        old = "B" * 64
        atomic_json(self.project / ".wf/revisions/R001.json", {
            "status": "complete", "validation": {"ok": True}, "content_classification": {"class": "presentation"}})
        atomic_json(self.project / packagefreeze.FREEZE_REL, {
            "freeze_id": self.freeze, "presentation_approval": {"round": "R001", "ancestors": [old]}})
        self.assertTrue(self.verdict(old).ok)
        self.assertFalse(self.verdict("C"*64, extra=f"## History\nFreeze ID: {old}").ok)
        self.audit.write_text(f"## Verdict\nPASS\nFreeze ID: {old}\nAudit context ID: {self.context}\n")
        self.assertFalse(submission_audit_matches_freeze(self.ctx).ok)

    def test_portal_only_content_changes_require_delta_reading_without_refreezing_uploads(self):
        portal = self.project / "08_submission/portal_fields.json"
        fields = {"portal_declarations": {"funding": "Synthetic grant 100"}, "source_hashes": {"x": "v1"}}
        atomic_json(portal, fields)
        current = packagefreeze.sync_evidence(self.project)["audit_context_id"]
        self.assertTrue(self.verdict(context=current).ok)
        fields["source_hashes"]["x"] = "v2"
        atomic_json(portal, fields)
        self.assertTrue(submission_audit_matches_freeze(self.ctx).ok)
        fields["portal_declarations"]["funding"] = "Synthetic grant 200"
        atomic_json(portal, fields)
        self.assertFalse(submission_audit_matches_freeze(self.ctx).ok)
        self.assertEqual(json.loads((self.project/packagefreeze.FREEZE_REL).read_text()), {"freeze_id": self.freeze})

    def test_reject_ambiguous_or_unintended_uploads_before_copy_or_freeze(self):
        for bad in (dict(self.item, file="08_submission/bundle/private.docx", upload="false"),
                    dict(self.item, file=r"08_submission\bundle\letter.docx"),
                    dict(self.item, file="08_submission/bundle/~$tables.docx"),
                    dict(self.item, file="08_submission/bundle/TABLES.docx")):
            with self.subTest(bad=bad):
                atomic_json(self.manifest, {"items": [self.item, bad]})
                with self.assertRaises(ValueError):
                    packagefreeze.expected_files(self.project, require_exists=False)
        atomic_json(self.manifest, {"items":[self.item, {"file":"08_submission/bundle/temp.txt","upload":False}]})
        self.assertEqual(list(packagefreeze.expected_files(self.project, require_exists=False)), [self.rel])

    def test_reject_manifest_from_different_journal_attempt(self):
        target = {"journal":"Synthetic", "issn":"1234-1234","article_type":"Research"}
        atomic_json(self.project/journalcontext.TARGET, target)
        atomic_json(self.project/journalcontext.CONTEXT, {
            "context_id":"C"*64, "identity":journalcontext.identity(target), "sources":{}})
        atomic_json(self.manifest, {"journal_context_id":"B"*64, "items":[self.item]})
        with self.assertRaisesRegex(ValueError, "journal context"):
            packagefreeze.expected_files(self.project, require_exists=False)

    def test_final_copy_cannot_hide_scientific_text_or_pass_with_an_open_lock(self):
        doc = Document()
        doc.add_paragraph("Observed participants: ").add_run("162")
        doc.save(self.docx)
        normalize_docx(self.docx, DEFAULT_STYLE, "tables")
        atomic_json(self.project / "08_submission/docx_style.json", DEFAULT_STYLE)
        packagefreeze.write_freeze(self.project)
        self.audit.write_text("## Verdict\nPASS\n")
        finalcopy.prepare(self.project)
        finalcopy.record(self.project, ["Manual adjustment of paragraph spacing."], "Author chose final copy.")
        path = self.project / finalcopy.DIR / self.docx.name
        doc = Document(path)
        doc.paragraphs[0].paragraph_format.space_after = 0
        doc.save(path)
        self.assertEqual(finalcopy.check(self.project), [])
        lock = path.with_name("~$bles.docx")
        lock.write_bytes(b"lock")
        self.assertTrue(finalcopy.verified(self.project))
        self.assertTrue(finalcopy.check(self.project))
        lock.unlink()
        doc.paragraphs[0].runs[-1].font.hidden = True
        doc.save(path)
        self.assertTrue(finalcopy.check(self.project))
        self.assertTrue(finalcopy.verified(self.project))


if __name__ == "__main__":
    unittest.main(verbosity=2)
