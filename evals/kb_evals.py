#!/usr/bin/env python3
"""Offline tests for the AIX knowledge-bank tooling (no Hindsight, no Ollama, no network).

They prove that the evals measuring the bank are themselves sound, and that the repository
cannot leak confidential material through the bank:

  * TestKbCasesAreSound      every case is complete, ids are unique, regexes compile;
  * TestKbCaseGrading        the expect/forbid grading rejects every known wrong form and
                             accepts the documented ones, so a gain is not an artefact;
  * TestKbIndexerHelpers     PDF list parsing and PDF splitting behave as documented;
  * TestKbSkillIsOptional    the skill is opt-in, degrades safely, and the other skills only
                             point to it as optional;
  * TestNoConfidentialLeak   no private address, instance identifier, key, internal IBM
                             source or copied manual is committed.

Run with `python evals/run_evals.py` (imported there) or `python evals/kb_evals.py`.
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kb_ab_eval  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / ".agents" / "skills" / "aix-knowledge-base" / "SKILL.md"


def load_indexer():
    """Import scripts/index_aix_knowledge.py without running it."""
    spec = importlib.util.spec_from_file_location("index_aix_knowledge", ROOT / "scripts" / "index_aix_knowledge.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git_files() -> list[str]:
    """Files git tracks or would add (ignored files excluded)."""
    return subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.splitlines()


def tracked_text_files() -> list[Path]:
    suffixes = {".md", ".py", ".yaml", ".yml", ".json", ".sh", ".txt", ".ini", ".cfg", ".toml", ".sql"}
    return [ROOT / n for n in git_files() if Path(n).suffix.lower() in suffixes and (ROOT / n).is_file()]


class TestKbCasesAreSound(unittest.TestCase):
    def test_cases_are_complete_and_unique(self) -> None:
        ids = [case["id"] for case in kb_ab_eval.CASES]
        self.assertEqual(len(ids), len(set(ids)), "duplicate case id")
        self.assertGreaterEqual(len(ids), 12)
        for case in kb_ab_eval.CASES:
            self.assertTrue(case["query"].endswith("?"), f"{case['id']}: query must be a question")
            self.assertTrue(case["expect"], f"{case['id']}: needs at least one expect pattern")
            for key in ("expect", "forbid", "gen_expect"):
                for pattern in case.get(key, []):
                    re.compile(pattern)

    def test_cases_target_known_hallucinations(self) -> None:
        """Most cases must defend against a wrong form, otherwise the bank is not tested for harm."""
        guarded = [c for c in kb_ab_eval.CASES if c["forbid"]]
        self.assertGreaterEqual(len(guarded), 6)


class TestKbCaseGrading(unittest.TestCase):
    def case(self, case_id: str) -> dict:
        return next(c for c in kb_ab_eval.CASES if c["id"] == case_id)

    def test_wrong_forms_are_rejected(self) -> None:
        wrong = {
            "K01": "chkpath -l hdisk1",
            "K02": "svmon -P -O sortparm=pin",
            "K03": "no -o tcp_nodelay=1",
            "K05": "ioo -o j2_nBufferPerPseg=512",
            "K08": "systemctl restart sshd",
            "K11": "sysctl -a",
            "K12": "vgcreate datavg hdisk1",
        }
        for case_id, line in wrong.items():
            missing, forbidden = kb_ab_eval.grade(line, self.case(case_id))
            self.assertTrue(missing or forbidden, f"{case_id}: wrong form {line!r} was accepted")

    def test_documented_forms_are_accepted(self) -> None:
        right = {
            "K01": "chpath -l hdisk1 -p fscsi0 -s enable",
            "K02": "svmon -P -O sortentity=pin",
            "K03": "no -o tcp_nodelayack=1",
            "K04": "vmstat -P 16MB",
            "K05": "ioo -L j2_nBufferPerPagerDevice",
            "K07": "export ORACLE_SGA_PGSZ=16m",
            "K08": "stopsrc -s sshd\nstartsrc -s sshd",
            "K10": "smtctl -t 8 -w boot",
            "K11": "vmo -L lgpg_regions",
            "K12": "mkvg -y datavg hdisk1\nmirrorvg datavg hdisk2",
        }
        for case_id, text in right.items():
            self.assertEqual(kb_ab_eval.grade(text, self.case(case_id)), ([], []), f"{case_id}: {text!r}")

    def test_generated_forms_use_the_wider_pattern(self) -> None:
        k12 = self.case("K12")
        text = "mkvg -S -s 128 -y datavg hdisk1\nmirrorvg datavg hdisk2"
        self.assertTrue(any(kb_ab_eval.grade(text, k12)), "strict form must not match flag-rich mkvg")
        self.assertEqual(kb_ab_eval.grade(text, k12, generated=True), ([], []))
        self.assertEqual(kb_ab_eval.grade("smtctl -m on -w boot", self.case("K10"), generated=True), ([], []))

    def test_wider_pattern_still_rejects_wrong_forms(self) -> None:
        self.assertTrue(any(kb_ab_eval.grade("vgcreate datavg hdisk1\nlvcreate x", self.case("K12"), generated=True)))
        self.assertTrue(any(kb_ab_eval.grade("smtctl -m 4 -w boot", self.case("K10"), generated=True)))

    def test_prose_about_a_missing_command_is_not_flagged(self) -> None:
        """Saying there is no chkpath command must not count as presenting it as valid."""
        text = "There is no chkpath command on AIX; use lspath. To enable: chpath -l hdisk1 -p fscsi0 -s enable"
        self.assertEqual(kb_ab_eval.grade(text, self.case("K01")), ([], []))

    def test_empty_answer_is_never_correct(self) -> None:
        for case in kb_ab_eval.CASES:
            self.assertTrue(kb_ab_eval.grade("", case)[0], f"{case['id']}: empty text must be missing something")


class TestKbIndexerHelpers(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.indexer = load_indexer()

    def test_pdf_link_parser_keeps_only_pdfs(self) -> None:
        parser = self.indexer._PdfLinkParser()
        parser.feed('<a href="../pdf/commands1.pdf">Commands A</a><a href="page.html">x</a>'
                    '<a href="aixwnpgd.pdf">AIXwindows</a>')
        self.assertEqual([href for href, _title in parser.links], ["../pdf/commands1.pdf", "aixwnpgd.pdf"])

    def test_reference_chapters_have_required_fields(self) -> None:
        ids = [chapter["document_id"] for chapter in self.indexer.REFERENCE_CHAPTERS]
        self.assertEqual(len(ids), len(set(ids)))
        for chapter in self.indexer.REFERENCE_CHAPTERS:
            self.assertTrue(chapter["text"].strip(), chapter["document_id"])

    def test_reference_chapters_do_not_teach_known_wrong_forms(self) -> None:
        """A chapter may say a form is wrong, but never show it as a command line."""
        for chapter in self.indexer.REFERENCE_CHAPTERS:
            for line in chapter["text"].splitlines():
                stripped = line.strip().lstrip("-*` ").strip()
                self.assertFalse(re.match(r"(chkpath|systemctl|useradd|vgdisplay)\b", stripped),
                                 f"{chapter['document_id']}: wrong form shown as a command: {line!r}")

    def test_split_large_pdf_keeps_a_small_pdf(self) -> None:
        try:
            from pypdf import PdfWriter
        except ImportError:
            self.skipTest("pypdf is not installed")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "small.pdf"
            writer = PdfWriter()
            for _ in range(3):
                writer.add_blank_page(width=72, height=72)
            with path.open("wb") as handle:
                writer.write(handle)
            self.assertEqual(self.indexer.split_large_pdf(path), [path])

    def test_split_large_pdf_splits_above_the_limit(self) -> None:
        try:
            from pypdf import PdfReader, PdfWriter
        except ImportError:
            self.skipTest("pypdf is not installed")
        original = self.indexer.MAX_PDF_PAGES
        self.indexer.MAX_PDF_PAGES = 5
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "big_pdf.pdf"
                writer = PdfWriter()
                for _ in range(11):
                    writer.add_blank_page(width=72, height=72)
                with path.open("wb") as handle:
                    writer.write(handle)
                parts = self.indexer.split_large_pdf(path)
                counts = [len(PdfReader(str(part)).pages) for part in parts]
                self.assertEqual(len(parts), 3)
                self.assertEqual(sum(counts), 11)
                self.assertTrue(all(count <= 5 for count in counts), counts)
        finally:
            self.indexer.MAX_PDF_PAGES = original


class TestKbSkillIsOptional(unittest.TestCase):
    def setUp(self) -> None:
        self.text = SKILL.read_text(encoding="utf-8")
        self.flat = re.sub(r"\s+", " ", self.text.lower())

    def test_skill_states_it_is_optional_and_has_a_fallback(self) -> None:
        self.assertIn("optional", self.flat)
        self.assertIn("not running", self.flat)
        self.assertIn("never invent", self.flat)

    def test_skill_documents_evidence_and_limits(self) -> None:
        self.assertIn("kb_ab_eval.py", self.text)
        self.assertIn("kb_generation_eval.py", self.text)
        self.assertIn("curated notes", self.flat)

    def test_other_skills_only_point_to_it_as_optional(self) -> None:
        for name in ("aix", "oracle-aix", "ansible-aix"):
            content = (ROOT / ".agents" / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
            hits = [m.start() for m in re.finditer(r"aix-knowledge-base", content)]
            self.assertTrue(hits, f"{name} must mention aix-knowledge-base")
            for start in hits:
                window = content[max(0, start - 400): start + 400].lower()
                self.assertIn("optional", window, f"{name}: the pointer must say the skill is optional")

    def test_query_script_is_documented(self) -> None:
        self.assertIn("python3 scripts/query_aix_kb.py", self.text)


# Material that must never appear in a committed file.
PRIVATE_ADDRESS = re.compile(r"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b")
SECRET_PATTERNS = {
    "private key block": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "credential assignment": re.compile(
        r"(?i)\b(?:api[_-]?key|apikey|secret|token|password)\b\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{20,}"),
    "OpenAI-style key": re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"),
    "bearer token": re.compile(r"(?i)\bbearer\s+[A-Za-z0-9_\-.]{20,}"),
}
INSTANCE_ID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")
INTERNAL_SOURCES = re.compile(
    r"(?i)(?:instance\s*=\s*[\"']?int\b|_internal_multi_blue|yi4_askibm|w3\.ibm\.com|w3-03\.ibm\.com|"
    r"ibm confidential|ibm internal use only|internal use only|need[- ]to[- ]know)"
)
LAB_HOST_DETAILS = re.compile(r"(?i)\broot@\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b|\bid_(?:ed25519|rsa)\b")
# Documentation placeholders that look like addresses but are not real ones.
ADDRESS_ALLOWLIST = {"192.168.1.50", "192.168.1.10", "192.168.1.11", "10.0.0.1", "10.0.0.2"}
# Files whose job is to describe or detect these patterns.
SELF_EXEMPT = {"evals/kb_evals.py"}


class TestNoConfidentialLeak(unittest.TestCase):
    """Guards the rule: no confidential IBM or customer information in the repository."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.files = [p for p in tracked_text_files() if p.relative_to(ROOT).as_posix() not in SELF_EXEMPT]

    def scan(self, pattern: re.Pattern, allow: set[str] | None = None) -> list[str]:
        hits = []
        for path in self.files:
            text = path.read_text(encoding="utf-8", errors="ignore")
            for match in pattern.finditer(text):
                if allow and match.group(0) in allow:
                    continue
                line = text.count("\n", 0, match.start()) + 1
                hits.append(f"{path.relative_to(ROOT).as_posix()}:{line}: {match.group(0)[:60]}")
        return hits

    def test_scan_covers_the_new_files(self) -> None:
        names = {p.relative_to(ROOT).as_posix() for p in self.files}
        for expected in ("scripts/index_aix_knowledge.py", "scripts/query_aix_kb.py", "evals/kb_generation_eval.py",
                         ".agents/skills/aix-knowledge-base/SKILL.md"):
            self.assertIn(expected, names)

    def test_no_private_ip_address(self) -> None:
        self.assertEqual(self.scan(PRIVATE_ADDRESS, ADDRESS_ALLOWLIST), [])

    def test_no_secret_or_key(self) -> None:
        for label, pattern in SECRET_PATTERNS.items():
            self.assertEqual(self.scan(pattern), [], label)

    def test_no_instance_or_service_identifier(self) -> None:
        self.assertEqual(self.scan(INSTANCE_ID), [])

    def test_no_internal_ibm_source(self) -> None:
        """Only the public documentation may feed the bank; internal collections and portals are banned."""
        self.assertEqual(self.scan(INTERNAL_SOURCES), [])

    def test_no_connection_detail_of_the_lab_host(self) -> None:
        self.assertEqual(self.scan(LAB_HOST_DETAILS), [])

    def test_indexer_only_reads_public_ibm_documentation(self) -> None:
        text = (ROOT / "scripts" / "index_aix_knowledge.py").read_text(encoding="utf-8")
        hosts = set(re.findall(r"https?://([A-Za-z0-9.\-]+)", text))
        self.assertLessEqual(hosts - {"www.ibm.com", "localhost", "127.0.0.1"}, set(), f"unexpected hosts: {hosts}")

    def test_copied_manuals_are_not_committed(self) -> None:
        """IBM PDF manuals and their cache stay out of git (copyrighted material)."""
        offenders = [n for n in git_files() if n.lower().endswith(".pdf") or n.startswith("work/")]
        self.assertEqual(offenders, [])

    def test_reference_chapters_are_curated_notes_not_manual_dumps(self) -> None:
        for chapter in load_indexer().REFERENCE_CHAPTERS:
            self.assertLess(len(chapter["text"]), 12000, f"{chapter['document_id']} is too long to be a curated note")


if __name__ == "__main__":
    unittest.main(verbosity=2)
