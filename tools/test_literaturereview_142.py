"""Synthetic PubMed and full-text lineage. No data from a real study or network calls."""
import hashlib
import json
import unittest

from pubmed import eutils
import test_evidence_135 as fixture
from wfcore import benchmark, literaturereview as review
from wfcore.readiness import atomic_json, load
from wfcore.state import State


class EvidenceTracing(unittest.TestCase):
    def setUp(self):
        self.fake = fixture.EvidenceTests()
        self.fake.setUp()
        self.addCleanup(self.fake.doCleanups)
        self.project = self.fake.root
        self.state = State(self.project).create("medpaper", "1.42.0", "S17_assemble")
        self.passage = "The earlier cohort compared referral criteria in adults [@study]."
        self.excerpt = "Referral policies were compared among adults."
        self.doc = {
            "benchmark_version":1, "closest_citekey":"study", "comparators":[{"citekey":"study"}],
            "adaptation":{"references":{"roles":[
                {"id":"prior", "required":True, "section":"introduction", "citekeys":["study"],
                 "claim":"Earlier studies of referral thresholds", "passage":self.passage}]}}}
        self.record = self.fake.fulltext()
        self.record["abstract"] = self.excerpt
        self.entries = [self.record] + [{"citekey":"other"+str(i), "pmid":str(i)} for i in range(2001,2060)]
        self.primary = self.fake.search(("1001",), abstract=self.excerpt, query="first comparison")
        self.screen = {"concepts":[["adults","adult"], ["referral"]],
                       "other_topics":"Unrelated imaging papers did not compare referral thresholds.",
                       "bibliographies":{"study":{"sha256":self.record["sha256"], "locator":"Reference list",
                        "finding":"No other directly relevant studies were identified.", "leads":[]}}}
        self.usage = {"screening":self.screen,
                      "source_review":{"study":{"decision":"cite", "section":"introduction", "signal":"direct",
                        "claim":"Prior referral criteria were compared in adults.",
                        "implication":"This study cannot claim the first such comparison.",
                        "excerpt":self.excerpt, "passage":self.passage}}}
        self.fake.write(benchmark.SCIENCE, "```json\n" + json.dumps(self.doc) + "\n```")
        self.fake.write("01_protocol/feasibility.md", "Prior work [@pmid1001].")
        self.fake.write("07_manuscript/introduction.md", self.passage)
        self.fake.write("07_manuscript/full_manuscript.md", "# Introduction\n\n"+self.passage)
        self.save()

    def save(self):
        atomic_json(self.project/"06_refs/library.json", {"entries":self.entries})
        atomic_json(self.project/review.USAGE, self.usage)
        atomic_json(self.project/review.RETRIEVALS, {"retrievals":[self.record]})

    def issues(self, **kwargs):
        self.save()
        return " ".join(benchmark.coverage(self.project, **kwargs))

    def add_reference(self, text):
        path = self.project/self.record["fulltext"]
        path.write_text(path.read_text(encoding="utf-8").replace("</article>", text+"</article>"), encoding="utf-8")
        self.record["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        self.screen["bibliographies"]["study"]["sha256"] = self.record["sha256"]

    def unavailable(self):
        return {"decision":"unavailable", "claim":"Our design is the first to examine these referrals.",
                "section":"introduction", "signal":"related", "passage":self.passage,
                "action":"withdraw", "implication":"Priority cannot be claimed without reading the report.",
                "uncertainty":"The age range and referral decision remain unknown.",
                "next_search":"Request the missing paper by author and year."}

    def test_sixty_entries_cannot_hide_unlisted_counterexample(self):
        self.assertEqual(self.issues(), "")
        evidence = "Adults did not benefit from referral."
        self.fake.search(("7777",), abstract=evidence, query="broadest comparison")
        self.assertIn("pmid7777", self.issues(library_only=True))
        self.assertIn("pmid7777", self.issues())
        self.usage["source_review"]["pmid7777"] = {
            "section":"introduction", "signal":"contrary", "claim":"Referral was expected to improve detection.",
            "implication":"Referral benefits may be smaller than expected.", "decision":"covered",
            "excerpt":evidence, "axis":"outcome", "difference":"Detection does not establish benefit.",
            "covered_by":"study", "replacement_excerpt":self.excerpt, "passage":self.passage}
        self.assertIn("confront contrary evidence", self.issues(library_only=True))
        self.entries.append({"citekey":"negative","pmid":"7777","abstract":evidence})
        paper = self.usage["source_review"].pop("pmid7777")
        paper.update(decision="cite", passage="A separate cohort found no referral benefit [@negative].")
        self.usage["source_review"]["negative"] = paper
        self.assertEqual(self.issues(library_only=True), "")
        self.assertIn("negative",self.issues(section="introduction"))
        self.assertIn("negative",self.issues())
        combined = self.passage+"\n\n"+paper["passage"]
        self.fake.write("07_manuscript/introduction.md", combined)
        self.fake.write("07_manuscript/full_manuscript.md", "# Introduction\n\n"+combined)
        self.assertEqual(self.issues(section="introduction"), "")
        self.assertEqual(self.issues(), "")
        paper["excerpt"] = "This text was fabricated by the executor."
        self.assertIn("actual abstract",self.issues(section="introduction"))

    def test_sparse_complete_search_does_not_need_padding(self):
        self.entries = self.entries[:1]
        other = self.fake.search(("3030","3031"), query="expanded synonyms")
        self.usage["scarcity"] = {"searches":[self.primary["cache_file"],other["cache_file"]],
            "expansion":"Wider anatomical scope", "limitations":"Only one applicable comparison."}
        self.assertEqual(self.issues(), "")
        self.usage["priority_sources"] = ["pmid3031"]
        self.assertIn("pmid3031", self.issues(library_only=True))

    def test_reference_only_lead_nested_list_and_unrelated_response(self):
        self.add_reference(
            '<back><ref-list><ref-list><ref>Referral among adults <pub-id pub-id-type="pmid">4321</pub-id>'
            '</ref></ref-list></ref-list></back><response><back><ref-list><ref>adult referral PMID 9876'
            '</ref></ref-list></back></response>')
        problems = self.issues(library_only=True)
        self.assertIn("pmid4321", problems)
        self.assertNotIn("9876", problems)
        self.fake.search(("4321",), abstract="", query="identified in references")
        self.usage["source_review"]["pmid4321"] = self.unavailable()
        self.assertEqual(self.issues(), "")
        self.usage["source_review"]["pmid4321"]["decision"] = "different_scope"
        self.assertIn("inaccessible",self.issues(library_only=True))
        self.screen["bibliographies"]["study"]["sha256"] = "stale"
        self.assertIn("bibliographies",self.issues())

    def test_zero_doi_search_can_only_limit_claim(self):
        doi = "10.0000/citation"
        self.add_reference('<back><ref-list><ref>Adult referral <pub-id pub-id-type="doi">'
                           +doi+'</pub-id></ref></ref-list></back>')
        self.assertIn("trace topic-matched",self.issues())
        self.fake.search((),query=doi+"[aid]")
        self.assertIn("doi:"+doi,self.issues())
        self.usage["source_review"]["doi:"+doi] = self.unavailable()
        self.assertEqual(self.issues(), "")
        self.assertEqual(self.issues(section="introduction"), "")
        self.usage["source_review"]["doi:"+doi]["decision"] = "cite"
        self.assertIn("unindexed",self.issues())

    def test_references_are_leads_not_evidence_of_the_article_result(self):
        claim = "Referral did not benefit adults in a separate study"
        self.add_reference('<back><ref-list><ref id="dup">Referral in adults PMID 9010</ref>'
                           '<ref id="dup">'+claim+' PMID 9011</ref></ref-list></back>')
        errors = self.issues(library_only=True)
        self.assertIn("pmid9010",errors)
        self.assertIn("pmid9011",errors)
        self.assertFalse(review._source_excerpt(self.project,self.record,claim))
        self.assertTrue(review._source_excerpt(self.project,self.record,"Synthetic study. Synthetic study."))

    def test_search_sources_deduplicate_without_counting_the_pool_as_verified(self):
        self.fake.search(("1001","4040"), query="overlapping broad search")
        data = review.discovery_summary(self.project,detailed=True)
        self.assertEqual(data["distinct_search_pmids_returned"],2)
        self.assertEqual(len(data["records"]["1001"]["origins"]),2)
        metrics = {"library":60,"reference_counts":{"body_union":1,"main_document_union":2,
                   "main_and_supplementary_methods_and_tables_union":5}}
        counts = review.evidence_counts(self.project,self.doc,metrics)
        self.assertEqual(counts["body_cited"],1)
        self.assertEqual(counts["supplementary_only"],3)
        self.assertIsNone(counts["local_proof_keys"])

    def test_real_links_and_discovery_integrity(self):
        manifest = eutils.load_manifest()
        batch = manifest["queries"][0]["fetch_files"]
        path = self.project/next(iter(batch))
        data = path.read_bytes().replace(b"</MedlineCitation>",
            b'<CommentsCorrectionsList><CommentsCorrections RefType="ErratumIn"><PMID>3000</PMID>'
            b'</CommentsCorrections></CommentsCorrectionsList></MedlineCitation>')
        path.write_bytes(data)
        batch[next(iter(batch))] = hashlib.sha256(data).hexdigest()
        atomic_json(eutils.manifest_path(),manifest)
        self.assertIn("version_note",self.issues(library_only=True))
        self.usage["source_review"]["study"]["version_note"] = "PMID 3000 corrected an unrelated affiliation."
        self.assertEqual(self.issues(), "")
        path.write_bytes(data+b"\n")
        with self.assertRaisesRegex(ValueError,"changed discovery"):
            self.issues()
        path.unlink()
        self.assertIn("Recover fetched",self.issues())

    def test_aliases_keep_followup_and_correction_distinct(self):
        studies = {str(i):{"pmid":str(i)} for i in range(10,15)}
        studies["11"]["doi"] = "10.0000/Work"
        studies["10"]["doi"] = "10.0000/work"
        keys = review._aliases(studies, {"article":studies["10"]},
            {"12":[("ReprintOf","11")],"13":[("ErratumFor","10")],"14":[("UpdateOf","11")]})
        self.assertEqual([keys[k] for k in ("10","11","12")],["article"]*3)
        self.assertEqual(len(set(keys.values())),3)

    def test_truncated_search_cannot_be_silently_ignored(self):
        row = self.fake.search(("3333",), query="broader demographic")
        manifest = eutils.load_manifest()
        path = self.project / row["cache_file"]
        raw = load(self.project,row["cache_file"])
        raw["esearchresult"]["count"]="199"
        atomic_json(path,raw)
        manifest["queries"][-1].update(count=199,cache_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        atomic_json(eutils.manifest_path(),manifest)
        self.assertIn("truncated",self.issues())
        follow = self.fake.search(("3333","3334"), query="relevant age subgroup")
        self.screen["truncated"] = {row["cache_file"]:{"searches":[follow["cache_file"]],
             "direction":"Narrowed to the relevant age range and outcome."}}
        self.assertEqual(self.issues(), "")
        self.assertEqual(review.discovery_summary(self.project)["truncated_searches"],1)

    def test_old_pin_reassessment_only(self):
        self.fake.search(("7777",), abstract="Referral among adults was inconclusive.", query="opposition")
        self.state.data.update(engine_pin="1.41.0")
        self.state.save()
        before = self.state.file.read_bytes()
        self.assertEqual(self.issues(), "")
        self.assertIn("pmid7777",self.issues(enforce=True))
        self.assertEqual(self.state.file.read_bytes(),before)


if __name__ == "__main__":
    unittest.main()
