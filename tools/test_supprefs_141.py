"""Supplement identifiers must not conceal clinical values or stand in for prose citations."""
import unittest

from wfcore import displayrefs
from wfcore.checks.numbers import _scrub, NUM_RE


class SupplementReferences(unittest.TestCase):
    def setUp(self):
        self.names = ("Supplemental Digital Content", "Supplemental File", "Supporting Information")

    def test_identifier_only_masked_at_actual_offsets(self):
        for name in self.names:
            with self.subTest(name=name):
                text = f"See {name}\u00a01. Of 142 participants, 36.5% had an event (HR 1.02)."
                masked = _scrub(text)
                self.assertEqual(len(text),len(masked))
                self.assertEqual(NUM_RE.findall(masked),["142","36.5","1.02"])
                self.assertEqual(masked.index("36.5"),text.index("36.5"))
                self.assertEqual(NUM_RE.findall(displayrefs.scrub(text)),["142","36.5","1.02"])

    def test_neighbouring_clinical_numbers_not_part_of_label(self):
        for name in self.names:
            for value in ("1.27", "1%", "1 / 9", "1–3 patients", "1 patient", "1 mg",
                          "1 year", "1,285", "1e3", "1 per 100 participants"):
                with self.subTest(name=name,value=value):
                    text = f"{name} {value}"
                    self.assertIsNone(displayrefs.LABEL.search(text))
                    self.assertEqual(displayrefs.scrub(text),text)
            self.assertEqual(NUM_RE.findall(_scrub(name+"\n103 participants")),["103"])
        self.assertEqual(NUM_RE.findall(_scrub("In Supplemental File 1, 42 patients were assessed.")),["42"])

    def test_alias_is_exact_and_guide_bound(self):
        for name in self.names:
            target = {"display_reference_aliases":{name+" 1":"supplementary_tables"}}
            with self.assertRaises(ValueError):
                displayrefs.normalize(name+" 1",target)
            target["display_reference_rule_source"]="Synthetic active instructions"
            text = f"{name}\u00a01, {name} 10 and {name} 1.25"
            self.assertEqual(displayrefs.normalize(text,target),
                             f"Supplementary tables, {name} 10 and {name} 1.25")
            target["display_reference_aliases"][name+" 1.25"]="supplementary_methods"
            with self.assertRaises(ValueError):
                displayrefs.aliases(target)

    def test_directory_does_not_replace_real_article_callouts(self):
        for heading in ("List of Supplemental Digital Content","Supplementary Material",
                        "Supporting Information","List of Supplemental Files"):
            text = ("# Results\nSee Figure 1A and Tables S1–S3.\n"
                    f"# {heading}\nSupplemental File 2. Figure S9 and legend (.docx)\n"
                    "Supplemental File 3. Tables S4–S7 (.xlsx)\n"
                    "# Discussion\nSee Table 2.\n# References\nTable 10\n")
            self.assertEqual(list(displayrefs.callouts(text)),
                             [("Figure","1",["A"]),("Table","S1",[]),("Table","S2",[]),
                              ("Table","S3",[]),("Table","2",[])])

    def test_new_labels_do_not_suppress_other_mentions(self):
        refs = list(displayrefs.callouts("See Figure S2 in Supplemental Digital Content 1, "
                                        "and Table 3 in Supporting Information 2."))
        self.assertEqual(refs,[("Figure","S2",[]),("Table","3",[])])


if __name__=="__main__":
    unittest.main()
