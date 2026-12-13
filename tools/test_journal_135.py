"""Current guide identity, strictest compatible caps and paired inline image regressions."""
from unittest.mock import patch
import unittest

from docx import Document
from docx.oxml.ns import qn
from PIL import Image

import test_submission_structure_127 as fixtures
import test_journal_portal_128 as portal
from wfcore import journalcontext as jc, journalrules, submissionlayout as sl, journalspec
from wfcore.readiness import load


DOUBLE = "This journal requires double-anonymous peer review and an anonymised main manuscript."
SINGLE = "This journal uses single-blind review. Authors must identify themselves in the main manuscript."


class GuideDecisions(unittest.TestCase):
    def setUp(self):
        case = self.case = fixtures.SubmissionStructureTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.project = case.project
        case.plan["main_tables"] = []
        case.data(sl.PLAN, case.plan)

    def guide(self, mode="double_blind", manual=False, **opts):
        case = self.case
        with patch.object(fixtures, "GUIDE", fixtures.GUIDE + "\n" + DOUBLE + "\n" + SINGLE):
            case.captured_override(**(opts or {"separate_title_page":False}))
        state = case.state.load()
        state.data.update(pipeline_version="1.35.0", engine_pin="1.35.0")
        state.save()
        req = load(self.project, jc.REQUIREMENTS)
        req["blinding"] = mode
        row = next(r for r in req["guide_rules"] if r["topic"] == "blinding")
        check = {"type":"manual", "roles":["manuscript"]} if manual else {
            "type":"profile", "field":"blinded_main_manuscript", "roles":["manuscript"], "value":mode=="double_blind"}
        row.update(status="required", quote=DOUBLE if mode=="double_blind" else SINGLE, check=check)
        case.data(jc.REQUIREMENTS, req)
        return req, row

    def test_manual_guide_decision_applies_to_front_matter_metadata_and_audit(self):
        self.guide(manual=True)
        jc.seal(self.project)
        self.assertNotIn("blinded_main_manuscript", load(self.project, jc.TARGET))
        self.assertTrue(sl.policy(self.project)["separate_title_page"])
        main = self.case.successful()
        doc = Document(main)
        self.assertNotIn("Synthetic Author", "\n".join(p.text for p in doc.paragraphs))
        self.assertFalse(doc.core_properties.author)
        doc.sections[0].footer.paragraphs[0].text = "Synthetic Author"
        doc.save(main)
        self.assertTrue(journalspec.blind_problems(main, self.project, "manuscript"))
        page = Document(self.case.successful("title_page"))
        self.assertIn("Synthetic Author", "\n".join(p.text for p in page.paragraphs))

    def test_current_guide_controls_metadata_even_without_optional_target_boolean(self):
        req, row = self.guide()
        old = jc.seal(self.project)["seal"]["build_id"]
        self.assertTrue(sl.policy(self.project)["blinded"])
        req["blinding"] = "single_blind"
        row["quote"] = SINGLE
        row["check"]["value"] = False
        self.case.data(jc.REQUIREMENTS, req)
        self.assertTrue(jc.problems(self.project))
        self.assertNotEqual(jc.seal(self.project)["seal"]["build_id"], old)
        self.assertFalse(sl.policy(self.project)["separate_title_page"])
        self.assertIn("Synthetic Author", "\n".join(p.text for p in Document(self.case.successful()).paragraphs))

    def test_unknown_contradictory_and_stale_policy_stop_the_build(self):
        req, row = self.guide()
        self.case.data(jc.TARGET, {**self.case.target, "blinded_main_manuscript": False})
        with self.assertRaisesRegex(ValueError, "conflict"):
            jc.seal(self.project)
        self.case.data(jc.TARGET, self.case.target)
        row["status"] = "unspecified"
        self.case.data(jc.REQUIREMENTS, req)
        with self.assertRaisesRegex(ValueError, "Blinding unresolved"):
            jc.seal(self.project)
        row["status"] = "required"
        req.update(journal_context_id="foreign")
        self.case.data(jc.REQUIREMENTS, req)
        with self.assertRaisesRegex(ValueError, "another journal"):
            sl.policy(self.project)
        req.pop("journal_context_id")
        self.case.data(jc.REQUIREMENTS, req)
        source = jc.current(self.project)["sources"][row["source_id"]]
        (self.project / source["text"]).write_text(SINGLE, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "blinding clause"):
            sl.policy(self.project)

    def test_prohibition_in_next_sentence_does_not_hide_double_blind_policy(self):
        clause="This journal uses double-blind review. Do not include names in the main manuscript."
        with patch(__name__ + ".DOUBLE",clause):
            req,row=self.guide("single_blind")
        row["quote"]=clause
        self.case.data(jc.REQUIREMENTS,req)
        with self.assertRaisesRegex(ValueError,"conflicts"):
            sl.policy(self.project)

    def test_refresh_preserves_historical_layout_without_suppressing_current_evidence(self):
        req,row=self.guide()
        state=self.case.state.load()
        state.data["engine_pin"]="1.25.0"
        state.save()
        self.assertTrue(sl.policy(self.project)["blinded"])
        req.pop("blinding")
        req["guide_rules"].remove(row)
        self.case.data(jc.REQUIREMENTS,req)
        self.assertFalse(sl.policy(self.project)["blinded"])
        state.data["engine_pin"]="1.35.0"
        state.save()
        with self.assertRaisesRegex(ValueError,"Blinding unresolved"):
            sl.policy(self.project)

    def test_short_author_name_in_word_footer(self):
        self.guide()
        jc.seal(self.project)
        main=self.case.successful()
        self.case.data("00_input/author_info.json",{"authors":[{"name":"王小明"},"张三","Li"]})
        doc=Document(main)
        doc.sections[0].footer.paragraphs[0].text="张三 王小明"
        doc.save(main)
        self.assertEqual(len(journalspec.blind_problems(main,self.project,"manuscript")),2)

    def test_explicit_resolved_portal_policy_does_not_reapply_the_old_clause(self):
        req,row=self.guide()
        context=jc.current(self.project)
        context["sources"]["portal"]={**context["sources"][row["source_id"]],"source_kind":"portal"}
        row.update(superseded_by="portal.blinding",conflict_reason="The observed required portal policy governs the current article type and upload.")
        req["guide_rules"].append({**row,"id":"portal.blinding","source_id":"portal","quote":SINGLE,
            "superseded_by":None,"resolves":row["id"],"check":{**row["check"],"value":False}})
        req["blinding"]="single_blind"
        self.case.data(jc.REQUIREMENTS,req)
        self.assertFalse(journalrules.blinded(self.project,self.case.target,context=context))
        req["guide_rules"][-1].pop("resolves")
        self.case.data(jc.REQUIREMENTS,req)
        with self.assertRaisesRegex(ValueError,"conflict"):
            journalrules.blinded(self.project,self.case.target,context=context)

    def test_same_citation_pair_order_swapped_drawings_and_caption_movement(self):
        case = self.case
        entry = case.plan["main_figures"][0]
        anchor = "The two synthetic panels show independent layout specimens (Figure 1 and Figure 2)."
        source = fixtures.PAPER.replace(entry["anchor"], anchor)
        entry.update(anchor=anchor, legend_anchor=anchor)
        case.plan["main_figures"].append({**entry, "id":"Figure 2", "file":"05_figures/out/Figure2.png"})
        for item, colour in zip(case.plan["main_figures"], ("#36819F", "#C08846")):
            Image.new("RGB", (1200, 100), colour).save(self.project/item["file"])
        case.data(sl.PLAN, case.plan)
        case.source.write_text(source.split("## Figure 1")[0] +
            "## Figure 1. First synthetic image.\n\nThe blue swatch marks the first position in this controlled Word layout test.\n\n"
            "## Figure 2. Second synthetic image.\n\nThe ochre swatch marks the second position in this controlled Word layout test.\n",
            encoding="utf-8")
        self.guide(figures="inline",figure_legends="inline")
        jc.seal(self.project)
        output = case.successful()
        doc = Document(output)
        sequence = ["image" if p._p.xpath(".//a:blip") else p.text[:8] for p in doc.paragraphs
                    if p._p.xpath(".//a:blip") or p.text.startswith("Figure ")]
        self.assertEqual(sequence, ["image", "Figure 1", "image", "Figure 2"])
        self.assertEqual(sl.docx_problems(output, self.project, "manuscript"), [])
        case.preview(output, "InlinePaired.docx")
        a, b = doc.element.iter(qn("a:blip"))
        rid = qn("r:embed")
        first, second = a.get(rid), b.get(rid)
        a.set(rid, second)
        b.set(rid, first)
        doc.save(output)
        self.assertTrue(any("inline image" in s for s in sl.docx_problems(output,self.project,"manuscript")))
        captions = [p._p for p in doc.paragraphs if p.text.startswith("Figure ")]
        captions[1].addnext(captions[0])
        self.assertTrue(sl.caption_problems(doc, ["Figure 1", "Figure 2"]))


class CombinedCeilings(unittest.TestCase):
    def test_multiple_limits_are_sealed_at_the_strictest_value_and_keep_both_sources(self):
        case = portal.JournalPortalTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        project = case.project
        with patch.object(portal,"PORTAL",portal.PORTAL + "\nMain text must not exceed 4500 words.\n"):
            portal_source = case.portal()
        req = load(project,jc.REQUIREMENTS)
        req.update(word_count={"limit":4500,"source":"Synthetic guide and portal"})
        guide_source = req["guide_rules"][0]["source_id"]
        for source_id, limit in ((guide_source, 4000),(portal_source["id"], 4500)):
            req["guide_rules"].append({"id":f"length.{limit}","topic":"length","status":"required",
                "quote":f"Main text must not exceed {limit} words.", "source_id":source_id,
                "locator":"Main text maximum", "check":{"type":"limit", "field":"main", "value":limit}})
        case.base.data(jc.REQUIREMENTS, req)
        jc.seal(project)
        self.assertEqual(jc.problems(project), [])
        actual, parsed = journalrules.limits(project)
        self.assertEqual(parsed["main"]["value"], 4000)
        self.assertTrue(journalrules.compare({"main":4001},parsed))
        self.assertEqual([r["check"]["value"] for r in actual["guide_rules"][-2:]], [4000,4500])

    def test_abstract_and_display_fields_stay_independent(self):
        rows = [{"status":"required","check":{"type":"limit","field":field,"value":value}}
                for field,value in (("abstract",300),("abstract",250),("main_figures",5),("main_figures",3))]
        rows.append({"status":"recommended","check":{"type":"limit","field":"abstract","value":100}})
        req={"guide_rules":rows,"limits":{"abstract":{"status":"required","value":250}},
             "display_limits":{"main_figures":{"status":"required","value":5}}}
        self.assertEqual(journalrules.effective_ceilings(req),{"abstract":250,"main_figures":3})
        self.assertEqual(req["display_limits"]["main_figures"]["value"],3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
