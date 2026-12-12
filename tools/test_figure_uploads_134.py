"""Actual split-caption Word builds and upload checks on synthetic files only."""
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from docx import Document
from docx.oxml.ns import qn
from PIL import Image

import test_submission_structure_127 as fixtures
from wfcore import buildproof, figureuploads as fu, packagecontent, rebuild, submissionlayout as sl
from wfcore import guidelinerules as gr
from manuscript.build_docx import audit_docx, load_style

LEGENDS = """## Figure S1. Distribution of follow-up duration.

Each point represents one synthetic participant. The horizontal line indicates the median.

## Figure S2. Change in symptom scores during follow-up.

Lines connect visits for the same participant. Higher scores indicate more frequent symptoms.
"""


class FigureUploads(unittest.TestCase):
    def setUp(self):
        s = self.sample = fixtures.SubmissionStructureTests()
        s.setUp()
        self.addCleanup(s.doCleanups)
        self.project = s.project
        s.plan["main_tables"] = []
        s.plan["supp_figures"] = []
        for number, color in enumerate(("blue", "green"), 1):
            image = f"05_figures/out/supp{number}.png"
            Image.new("RGB", (400, 180), color).save(self.project/image)
            s.plan["supp_figures"].append({"id": f"Figure S{number}", "file": image})
        s.data(sl.PLAN, s.plan)
        s.source.write_text(fixtures.PAPER + "\n" + LEGENDS, encoding="utf-8")
        self.legend = s.text("08_submission/integration/figure_legends.md", "# Figure legends\n" +
                             fixtures.PAPER.split("# Figure legends\n")[1] + "\n" + LEGENDS)
        self.main = "08_submission/bundle/manuscript.docx"
        self.supp = "08_submission/bundle/Supplemental_File_1_Supplementary_Figures.docx"
        self.manifest = {"items": [
            {"file": self.main, "role": "manuscript", "legend_scope": "main"},
            {"file": self.supp, "role": "supplementary_figures"},
            {"file": "08_submission/bundle/Figure_1.png", "role": "figure", "id": "Figure 1"},
            {"file": "08_submission/evidence/preview.docx", "upload": False}]}
        s.data("08_submission/bundle/manifest.json", self.manifest)

    def build(self, main=False, success=True):
        s = self.sample
        output = self.project / (self.main if main else self.supp)
        cmd=[sys.executable,str(fixtures.ROOT/"tools/manuscript/build_docx.py"),"build",
             "--kind","manuscript" if main else "supplementary_figures",
             "--input",str(s.source if main else self.legend),
             "--style-config",str(s.style),"--output",str(output)]
        if main:
            cmd.extend(["--legend-scope", "main"])
        proc=subprocess.run(cmd,env={**os.environ,"MEDPAPER_PROJECT":str(self.project)},
                            capture_output=True,text=True,timeout=60)
        self.assertEqual(proc.returncode == 0, success, proc.stdout+proc.stderr)
        return output

    def test_real_split_build_guide_scope_receipts_and_missing_destination(self):
        before=self.sample.source.read_bytes()
        main=self.build(True)
        self.assertNotIn("Figure S1", "\n".join(p.text for p in Document(main).paragraphs))
        self.assertEqual(before, self.sample.source.read_bytes())
        self.assertTrue(sl.manifest_problems(self.project, self.manifest))
        supplement=self.build()
        self.assertEqual(sl.manifest_problems(self.project, self.manifest), [])
        self.assertEqual(len(Document(supplement).inline_shapes), 2)
        self.assertNotIn("Figure 1.", "\n".join(p.text for p in Document(supplement).paragraphs))
        row={"id":"layout", "status":"required", "source_id":"official", "topic":"layout",
             "check":{"type":"style","roles":["manuscript","supplementary_figures"]}}
        with patch.object(gr.jc,"current",return_value={"sources":{"official":{}}}), patch.object(gr,"rules",return_value=[row]):
            result = gr.measure(self.project,{})[0]
        self.assertEqual(result["status"], "PASS", result)
        receipt=buildproof.load(self.project)[self.supp]
        self.assertEqual(receipt["entrypoints"],["08_submission/integration/figure_legends.md"])
        self.sample.source.write_bytes(before.replace(b"controlled test fixture", b"revised synthetic fixture"))
        self.assertTrue(buildproof.inputs_current(receipt))
        self.assertEqual(sl.manifest_problems(self.project, self.manifest), [])
        self.sample.source.write_bytes(before.replace(b"Higher scores", b"Lower scores"))
        self.assertTrue(any("legends differ" in x for x in sl.manifest_problems(self.project, self.manifest)))
        self.sample.source.write_bytes(before)
        self.assertIn("supplementary_figures", rebuild.command(self.project,self.supp,receipt))
        packagecontent.write_baseline(self.project)
        self.assertTrue(packagecontent.verify_baseline(self.project)[0])
        Image.new("RGB",(400,180),"red").save(self.project/"05_figures/out/supp2.png")
        self.assertFalse(buildproof.inputs_current(receipt))
        self.assertFalse(packagecontent.verify_baseline(self.project)[0])
        self.assertTrue(buildproof.inputs_current(buildproof.load(self.project)[self.main]))

    def test_image_coverage_is_independent_of_caption_location(self):
        items = [dict(self.manifest["items"][0], legend_scope="all"), self.manifest["items"][2]]
        def problems():
            return " ".join(sl.manifest_problems(self.project, {"items": items}))
        self.assertIn("image upload for S1, S2", problems())
        for i, entry in enumerate(self.sample.plan["supp_figures"], 1):
            rel = f"08_submission/bundle/Supplemental_File_{i}_Figure_S{i}.png"
            (self.project/rel).write_bytes((self.project/entry["file"]).read_bytes())
            items.append({"file": rel, "role":"supp_figure", "artifact_id":entry["id"]})
        self.assertEqual(problems(), "")
        items[-1]["upload"]=False
        self.assertIn("image upload for S2", problems())
        items[0]["legend_scope"]="main"
        self.assertIn("legend upload for S1, S2", problems())
        rel="08_submission/bundle/legends.docx"
        Document().save(self.project/rel)
        items.append({"file":rel,"role":"figure_legends","legend_scope":"supp"})
        self.assertIn("image upload for S2", problems())
        self.assertNotIn("legend upload", problems())

    def test_swapped_drawings_fail_even_if_file_count_and_text_match(self):
        target=self.build()
        doc=Document(target)
        left,right=doc.element.iter(qn("a:blip"))
        key=qn("r:embed")
        a,b=left.get(key),right.get(key)
        left.set(key,b);right.set(key,a);doc.save(target)
        issues=audit_docx(target,load_style(self.sample.style),"supplementary_figures")
        self.assertTrue(any("embedded image" in issue for issue in issues), issues)

    def test_missing_or_duplicate_legends_preserve_existing_output(self):
        output=self.build()
        before=output.read_bytes()
        self.legend.write_text("# Figure legends\n"+LEGENDS.split("## Figure S2")[0],encoding="utf-8")
        self.build(success=False)
        self.assertEqual(output.read_bytes(),before)
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            fu.select_markdown("# Figure legends\n"+LEGENDS+"\n"+LEGENDS,"supp")

    def test_scoped_projection_keeps_prose_and_rejects_unknown_headings(self):
        text=fixtures.PAPER.replace("shown in Figure 1", "shown in Figure 1 and Figure S2")+"\n"+LEGENDS
        projected=fu.select_markdown(text,"main")
        self.assertIn("and Figure S2",projected)
        self.assertNotIn("## Figure S2",projected)
        with self.assertRaises(ValueError):
            fu.select_markdown(text+"\n## Unknown legend\n","main")

    def test_title_and_journal_limit_exclude_only_supplement_only_citations(self):
        from wfcore.checks.refs import journal_reference_count, actual_reference_count
        from manuscript.reference_count import load
        text=fixtures.PAPER.replace("fixture.", "fixture [@main].")+"\n"+LEGENDS+"\nSee [@main; @supp]."
        self.sample.source.write_text(text,encoding="utf-8")
        self.sample.authors["title_page_fields"]={"References":70}
        self.sample.data(sl.AUTHOR_FACTS,self.sample.authors)
        self.assertEqual(actual_reference_count(text),2)
        self.assertEqual(load(self.project)[-1],1)
        self.assertIn("References: 1",sl.admin_lines(self.project))
        self.manifest["items"][0]["legend_scope"]="all"
        self.sample.data("08_submission/bundle/manifest.json",self.manifest)
        self.assertEqual(journal_reference_count(self.project,text),2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
