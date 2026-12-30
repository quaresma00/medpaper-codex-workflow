"""Journal end-matter routing in synthetic Markdown and a real final Word build."""
import unittest

from docx import Document
import test_submission_structure_127 as base
from wfcore import benchmarkmetrics, journalcontext as jc, submissionlayout as sl
from wfcore.submission import docx_sections


def rule(field, **extra):
    return {"status": "required", "check": {"type": "declaration", "at": "end_matter",
                                           "field": field, **extra}}


def manuscript(end):
    return base.PAPER.replace("# References", end + "\n\n# References")


def arrange(end, target=None, rules=()):
    target = target or {}
    settings = sl.declaration_settings(None, target, rules)
    result = sl._arranged(manuscript(end), target, rules, settings)
    if sl._arranged(result, target, rules, settings) != result:
        raise AssertionError("Repeated arrangement must not change the source")
    return result


class DeclarationLayout(unittest.TestCase):
    def sample(self):
        sample = base.SubmissionStructureTests("runTest")
        self.addCleanup(sample.doCleanups)
        sample.setUp()
        return sample

    def test_zero_one_and_glossary_only(self):
        self.assertEqual(arrange("# Declarations"), base.PAPER)
        result = arrange("# Declarations\n### Author contributions\nA drafted the paper.")
        self.assertEqual(result, manuscript("# Author contributions\n\nA drafted the paper."))
        result = arrange("# Declarations\n## Abbreviations\nCI, confidence interval.")
        self.assertEqual(result, manuscript("# Abbreviations\n\nCI, confidence interval."))
        target = {"abbreviation_policy":{"central":{"heading":"Glossary","position":"standalone"}}}
        result = arrange("# Abbreviations\nCI, confidence interval.",target)
        self.assertIn("# Glossary\nCI,", result)

    def test_multi_flat_preserved_and_required_order_group(self):
        flat = "# Funding\n\nNo funding.\n\n# Competing interests\n\nNo conflicts."
        self.assertEqual(arrange(flat), manuscript(flat))
        rules = [rule("conflicts", order=1, group_heading="Declarations"),
                 rule("funding", order=2), rule("funding", at="title_page", order=1)]
        result = arrange(flat, rules=rules)
        self.assertIn("# Declarations\n\n## Competing interests\n\nNo conflicts.\n\n## Funding",result)
        target = {"submission_layout":{"declarations":{"heading":"Other information"}}}
        result = arrange("# Funding\nNo funding.", target,
                         [rule("funding", group_heading="Other information")])
        self.assertIn("# Other information\n\n## Funding",result)
        result = arrange("# Funding\nNo funding.", rules=[rule("funding",label="Financial support")])
        self.assertEqual(result,manuscript("# Financial support\n\nNo funding."))

    def test_title_page_allowed_placement_and_per_field_evidence(self):
        from test_declarations_136 import Declarations
        from wfcore import declarations
        f = Declarations()
        self.addCleanup(f.doCleanups)
        f.setUp()
        f.context["declaration_schema"] = 2
        f.case.data(jc.CONTEXT, f.context)
        settings = f.case.target["submission_layout"]
        settings["title_page_statements"].pop("heading")
        settings["evidence"].pop("title_page_statements")
        f.case.data(jc.TARGET, f.case.target)
        funding = declarations.items(f.req)[0]
        funding.update(status="allowed")
        funding["check"].update(included=True, placement_basis="guide_allowed")
        f.save()
        self.assertEqual(sl.policy(f.project)["title_page_statements"],settings["title_page_statements"])
        funding["check"]["included"] = False
        f.save()
        with self.assertRaisesRegex(ValueError,"selected field"):
            sl.policy(f.project)
        funding["check"]["included"] = True
        funding["quote"] = "Different journal tells authors to provide funding on the title page."
        f.save()
        with self.assertRaisesRegex(ValueError,"exact guide passage"):
            sl.policy(f.project)

    def test_explicit_glossary_placement(self):
        end = "# Declarations\n## Funding\nNone.\n## Conflicts of interest\nNone.\n## Abbreviations\nCI, confidence interval."
        target = {"abbreviation_policy":{"central":{"position":"standalone"}}}
        result = arrange(end,target)
        self.assertIn("\n# Abbreviations\n", result)
        self.assertIn("\n## Funding\n", result)
        target["abbreviation_policy"]["central"]["position"] = "declarations"
        result = arrange("# Abbreviations\nCI, confidence interval.\n# Funding\nNone.",target)
        self.assertIn("\n## Abbreviations\n", result)
        self.assertIn("\n## Funding\n", result)

    def test_ambiguous_science_or_unmapped_declarations_never_silently_deleted(self):
        for end in ("# Funding", "# Conflicts of interest\nNone.\n# Competing interests\nNone.",
                    "# Declarations\nUnlabelled facts.", "# Declarations\n## Unknown\nUnknown field.",
                    "# Funding\nNone.\n# Other text\nFact.\n# Guarantor\nA.",
                    "# Abbreviations\nCI.\n# List of abbreviations\nOR."):
            with self.subTest(end=end), self.assertRaises(ValueError):
                arrange(end)
        with self.assertRaisesRegex(ValueError, "Flat"):
            arrange("# Funding\nNone.", {"submission_layout":{"declarations":{"format":"flat"}}},
                    [rule("funding",group_heading="Declarations")])
        with self.assertRaisesRegex(ValueError, "scientific"):
            arrange("# Funding\nNone.",rules=[rule("funding",label="Methods")])

    def test_preview_stage_guard_and_atomic_apply(self):
        f = self.sample()
        f.captured_override(tables="inline")
        raw = manuscript("# Declarations\n## Funding\nNo funding.").replace("\n", "\r\n").encode("utf-8-sig")
        f.source.write_bytes(raw)
        self.assertTrue(sl.arrange(f.project)["changed"])
        with self.assertRaisesRegex(ValueError, "S22"):
            sl.arrange(f.project,apply=True)
        self.assertEqual(f.source.read_bytes(),raw)
        f.state.data["current"] = "S22_polish"
        f.state.save()
        self.assertTrue(sl.arrange(f.project,apply=True)["applied"])
        self.assertEqual(f.source.read_bytes(),manuscript("# Funding\n\nNo funding.").replace(
            "\n","\r\n").encode("utf-8-sig"))
        self.assertFalse(sl.arrange(f.project,apply=True)["changed"])

    def test_journal_author_identifiers_never_mask_science(self):
        from wfcore.journalspec import admin_scrub
        f = self.sample()
        f.data(sl.AUTHOR_FACTS,{"funding":"Grant SYNTH-12345"})
        f.data(jc.REQUIREMENTS,{"guide_rules":[rule("funding",label="Financial disclosure")]})
        text = ("# Results\nSYNTH-12345 and 21.\n# Financial disclosure\nGrant SYNTH-12345 and 21."
                "\n# Discussion\nSYNTH-12345 and 21.")
        masked = admin_scrub(text,f.project,"08_submission/integration/full_manuscript.md")
        self.assertEqual(len(masked),len(text))
        self.assertEqual(masked.count("SYNTH-12345"),2)
        self.assertEqual(masked.count("21"),3)
        self.assertEqual(admin_scrub(text,f.project,"07_manuscript/full_manuscript.md"),text)
        f.data(jc.REQUIREMENTS,{"guide_rules":[rule("funding",label="Results")]})
        with self.assertRaisesRegex(ValueError,"scientific"):
            admin_scrub(text,f.project,"08_submission/integration/full_manuscript.md")

    def test_word_flat_custom_labels_keep_discussion_and_end_matter_separate(self):
        f = self.sample()
        f.target["abbreviation_policy"] = {"central":{"heading":"Glossary","position":"standalone"}}
        f.data(jc.TARGET,f.target)
        rules = [rule("author_contributions",label="Contributor roles")]
        f.data(jc.REQUIREMENTS,{"guide_rules":rules,"required_upload_roles":["manuscript"]})
        f.source.write_text(arrange("# Declarations\n## Contributor roles\nA drafted the paper.\n"
                                    "## Abbreviations\nCI, confidence interval.",f.target,rules), encoding="utf-8")
        out = f.successful()
        _,parts,_ = docx_sections(out)
        self.assertEqual(parts[sl.DECLARATIONS],"Contributor roles\nA drafted the paper.")
        self.assertEqual(parts["Abbreviations"],"CI, confidence interval.")
        self.assertEqual(parts["Discussion"],"This specimen tests formatting without making a clinical inference.")
        counts = benchmarkmetrics._word_content(out,f.project)
        self.assertEqual(counts["discussion"],[parts["Discussion"]])
        self.assertIn("A drafted the paper.",counts["end_matter"])
        doc = Document(out)
        self.assertFalse(doc.element.xpath(".//w:outlineLvl"))
        self.assertFalse(any(p.text=="Declarations" for p in doc.paragraphs))
        f.preview(out,"FlatDeclarations.docx")

    def test_nested_word_glossary_uses_real_heading_boundaries(self):
        from wfcore import abbreviations
        f = self.sample()
        f.source.write_text(manuscript("# Declarations\n\n## Funding\n\nNo funding.\n\n"
                                       "## Abbreviations\n\nCI, confidence interval.\n\n"
                                       "## Author contributions\n\nA drafted the paper."), encoding="utf-8")
        out = f.successful()
        text = abbreviations._word(out, out.name, f.target, [], [], [])
        blocks = list(abbreviations.glossary_blocks(text, f.target))
        self.assertEqual([(place,label,content.strip()) for place,label,content in blocks],
                         [("declarations","abbreviations","CI, confidence interval.")])


if __name__ == "__main__":
    unittest.main()
