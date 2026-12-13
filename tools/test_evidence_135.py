"""Synthetic retrieval, scoped reading and actual panel citations. No network or real data."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from pubmed import client, eutils
from wfcore import buildproof, discussion, registry
from wfcore.checks import Ctx
from wfcore.checks import artifacts, editorial, refs
from wfcore.readiness import atomic_json
import test_discussion_127 as fixture


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="medpaper-135-evidence-")
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        env = patch.dict(os.environ, {"MEDPAPER_PROJECT": str(self.root)})
        env.start()
        self.addCleanup(env.stop)
        self.pipe = registry.load()

    def gate(self, sid, fn, **extra):
        stage = self.pipe.stage(sid)
        spec = next(s for s in stage.gate if s["check"] == fn.__name__)
        return fn(Ctx(self.pipe, None, self.root, stage, {**spec, **extra}))

    def write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def search(self, ids=("1001",), abstract="A synthetic trial abstract", query="test"):
        args = SimpleNamespace(query=query, years=None, sort="relevance", retmax=50, journals=False)
        response = {"count": str(len(ids)), "idlist": ids, "querytranslation": query}
        xml = "<PubmedArticleSet>" + "".join(
            f"<PubmedArticle><MedlineCitation><PMID>{pmid}</PMID><Article><ArticleTitle>Study {pmid}</ArticleTitle>"
            f"<Abstract><AbstractText>{abstract}</AbstractText></Abstract></Article></MedlineCitation></PubmedArticle>"
            for pmid in ids) + "</PubmedArticleSet>"
        payloads = [json.dumps({"esearchresult": response}).encode(), xml.encode()]
        with patch.object(eutils, "http_get", side_effect=payloads), redirect_stdout(io.StringIO()):
            client.cmd_search(args)
        return eutils.load_manifest()["queries"][-1]

    def scan(self):
        return self.gate("S02_feasibility", refs.pubmed_cache_fresh)

    def cite(self, key="pmid1001"):
        self.write("01_protocol/feasibility.md", f"Prior trial [@{key}].")
        return self.gate("S02_feasibility", refs.citekeys_resolve)

    def test_zero_hit_is_search_evidence_only(self):
        self.search((), query="narrow")
        self.assertTrue(self.scan().ok)
        self.assertFalse(self.cite().ok)
        self.search(query="broader")
        self.assertTrue(self.cite().ok)
        self.assertFalse(self.cite("pmid1111").ok)

    def test_manifest_without_real_cache_fails(self):
        row = self.search()
        del row["cache_file"]
        atomic_json(eutils.manifest_path(), {"queries": [row]})
        self.assertFalse(self.scan().ok)
        self.assertFalse(self.cite().ok)

    def test_fake_hits_and_tampered_responses_fail(self):
        row = self.search()
        row["ids"] = ["999"]
        atomic_json(eutils.manifest_path(), {"queries": [row]})
        self.assertFalse(self.scan().ok)
        row["ids"] = ["1001"]
        atomic_json(eutils.manifest_path(), {"queries": [row]})
        self.assertTrue(self.cite().ok)
        path = self.root / next(iter(row["fetch_files"]))
        path.write_bytes(path.read_bytes().replace(b"abstract", b"changed"))
        self.assertFalse(self.cite().ok)
        path = self.root / row["cache_file"]
        path.write_bytes(path.read_bytes()+b"\n")
        self.assertFalse(self.scan().ok)

    def test_legacy_search_reconstructs_only_matching_raw_batches(self):
        row = self.search()
        for field in ("cache_sha256", "sort", "fetch_files"):
            row.pop(field)
        atomic_json(eutils.manifest_path(), {"queries": [row]})
        self.assertTrue(self.cite().ok)
        path = next((self.root/"06_refs/cache").glob("efetch*.xml"))
        path.write_bytes(path.read_bytes().replace(b"1001", b"9999"))
        self.assertFalse(self.cite().ok)

    def test_missing_abstract_needs_readable_source(self):
        self.search(abstract="")
        self.assertFalse(self.cite().ok)

    def fulltext(self):
        entry = dict(citekey="study", pmid="1001", doi="10.0000/synthetic", abstract="A PubMed abstract")
        local = "06_refs/fulltext/study.xml"
        path = self.write(local, '<article><front><article-meta><article-id pub-id-type="pmid">1001</article-id>'
                          '</article-meta></front><body><p>' + 'Synthetic study. '*100 + '</p></body></article>')
        notes = "06_refs/deepread/study.md"
        self.write(notes, "# Evidence\n" + "Synthetic readback " * 30)
        atomic_json(self.root / refs.LIB, {"entries":[entry]})
        atomic_json(self.root / "06_refs/deepread/deepread_index.json", {"selected":[
            dict(citekey="study", notes=notes, fulltext=local, reason="clinical premise", sections=["introduction"])]})
        return dict(**entry, access="oa", fulltext=local, sha256=hashlib.sha256(path.read_bytes()).hexdigest())

    def read(self, record):
        atomic_json(self.root / refs.RETRIEVALS, {"retrievals":[record]})
        return self.gate("S15_deepread", refs.deepread_complete)

    def test_fulltext_identity_required_even_with_abstract(self):
        record = self.fulltext()
        self.assertTrue(self.read(record).ok)
        record.pop("sha256")
        self.assertFalse(self.read(record).ok)
        path = self.root/record["fulltext"]
        path.write_bytes(path.read_bytes().replace(b"1001", b"1002"))
        record["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertFalse(self.read(record).ok)

    def test_metadata_only_or_missing_library_fails(self):
        record = self.fulltext()
        path = self.root/record["fulltext"]
        path.write_bytes(path.read_bytes().replace(b"body", b"stub"))
        record["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertFalse(self.read(record).ok)
        record = self.fulltext()
        atomic_json(self.root / refs.LIB, {"entries":[]})
        self.assertFalse(self.read(record).ok)

    def test_introduction_only_changes_do_not_invalidate_discussion(self):
        case = fixture.DiscussionTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        index = case.project/"06_refs/deepread/deepread_index.json"
        data = json.loads(index.read_text(encoding="utf-8"))
        intro = dict(citekey="background", notes="06_refs/deepread/intro.md", sections=["introduction"])
        case.text(intro["notes"], "Clinical background only.")
        data["selected"].append(intro)
        atomic_json(index, data)
        case.prepare()
        packet = (case.project/discussion.MATERIALS).read_text(encoding="utf-8")
        self.assertNotIn("background", packet)
        self.assertIn("@previous", packet)
        receipt = buildproof.load(case.project)[discussion.MATERIALS]
        case.text(intro["notes"], "Updated clinical premise.")
        intro["reason"] = "new background context"
        atomic_json(index, data)
        self.assertTrue(buildproof.inputs_current(receipt))
        self.assertFalse(discussion.check(case.project)[0])
        intro["sections"].append("discussion")
        atomic_json(index, data)
        self.assertFalse(buildproof.inputs_current(receipt))
        with self.assertRaisesRegex(ValueError, "comparison point"):
            discussion.prepare(case.project)

    def panels(self, text, expected, label="Figure 1"):
        group = "main_figures" if label == "Figure 1" else "supp_figures"
        atomic_json(self.root/artifacts.PLAN,{group:[{"id":label,"panels":["A","B","C"]}]})
        self.write("07_manuscript/full_manuscript.md", "# Results\n\n"+text)
        for fn in (editorial.display_numbering_consistent, artifacts.artifact_refs_consistent):
            result = self.gate("S17_assemble", fn, require_rendered=False)
            self.assertEqual(result.ok, expected, (text, fn.__name__, result.detail))

    def test_panel_ranges_and_lists(self):
        for text in ("Figure 1A-C", "Figure 1A–C", "Figure 1A–1C", "Figure 1A, B and C", "Figure 1a–c, P < 0.05"):
            self.panels(text, True)
        self.panels("Fig. S1A–C", True, "Figure S1")
        self.panels("Supplementary Figure 1A–C", True, "Figure S1")

    def test_unknown_panels_do_not_hide_behind_whole_figure(self):
        for text in ("Figure 1. Figure 1D.", "Figure 1A–D", "Figure 1A, B, C, and D", "Figure 1C–A"):
            self.panels(text, False)
        self.panels("Figure S1. Fig. S1D", False, "Figure S1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
