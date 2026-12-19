from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import continuity_store as store
import novelctl as ctl


class AuthorWorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="作者 samples ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.book = self.root / "book 一"
        self.src = self.root / "draft.md"
        self.parser = ctl.build_parser()

    def cli(self, *items):
        args = self.parser.parse_args([str(i) for i in items])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = args.handler(args)
        self.assertEqual(0, rc, out.getvalue())
        return json.loads(out.getvalue())

    def test_preview_bound_to_files_options_and_destination(self):
        self.src.write_bytes("扉页\r\n# 第一章 夜\r\n雷声。\r\n```\nChapter 20\n```\n第2章\n第2章\n钟响。".encode())
        original = self.src.read_bytes()
        cmd = ["import-manuscript", self.book, "--source", self.src, "--title", "书"]
        preview = self.cli(*cmd)
        self.assertFalse(self.book.exists())
        self.assertEqual(3, len(preview["chapters"]))
        self.assertIn("duplicate", str(preview["warnings"]))
        self.assertIn("empty chapter", str(preview["warnings"]))
        with self.assertRaisesRegex(ValueError, "preview"):
            self.cli(*cmd, "--confirm", preview["version"], "--mode", "auto")
        self.src.write_bytes(original + b"!")
        with self.assertRaisesRegex(ValueError, "preview"):
            self.cli(*cmd, "--confirm", preview["version"])
        self.assertFalse(self.book.exists())
        self.src.write_bytes(original)
        self.cli(*cmd, "--confirm", preview["version"])
        self.assertEqual(original, self.src.read_bytes())
        folder = self.book / "imports"
        self.assertEqual(original, (folder / "preface_001.md").read_bytes() + b"".join(
            file.read_bytes() for file in sorted(folder.glob("manuscript*.md"))))
        self.assertTrue(self.cli("validate", self.book)["valid"])
        with self.assertRaisesRegex(ValueError, "new workspace"):
            self.cli(*cmd, "--confirm", preview["version"])

    def test_natural_file_order_and_no_headings(self):
        for name in ("10.md", "2.txt", "notes.csv"):
            (self.root / name).write_text("No heading.", encoding="utf-8")
        cmd = ["import-manuscript", self.book, "--source", self.root, "--title", "Unbound", "--language", "en"]
        report = self.cli(*cmd)
        self.assertEqual(["2.txt", "10.md"], [r["file"] for r in report["chapters"]])
        self.assertEqual(2, len(report["warnings"]))
        self.assertEqual([], self.cli(*cmd, "--split", "files")["warnings"])

    def test_english_import_to_review_and_handoff(self):
        self.src.write_text("Chapter One\nI hid the key.\n", encoding="utf-8")
        cmd = ["import-manuscript", self.book, "--source", self.src, "--title", "Keys",
               "--language", "en", "--mode", "auto"]
        preview = self.cli(*cmd)
        self.assertEqual(4, preview["chapters"][0]["body_words"])
        self.cli(*cmd, "--confirm", preview["version"])
        self.cli("set-opening-choices", self.book, "--channel", "adult", "--publication-format",
                 "novel", "--primary-reader-reward", "mystery", "--delegated")
        state = ctl.read_state(self.book)
        self.assertIsNone(state["continuity"]["last_committed_chapter"])
        self.assertTrue(state["artifacts"]["manuscript_001"]["protected"])

        def step(name, target, path, text, *flags):
            args = [self.book, "--step", name, "--target", target, "--artifact", path]
            self.cli("start-step", *args)
            dest = self.book / path
            dest.parent.mkdir(exist_ok=True, parents=True)
            if name == "context_package":
                self.cli("context", self.book, "--chapter", int(target[-3:]), "--output", path)
            else:
                dest.write_text(text, encoding="utf-8")
            self.cli("finish-step", *args, "--measurement", "unavailable",
                     "--reason", "runtime_usage_not_exposed", *flags)

        for key, item in state["artifacts"].items():
            if item["status"] == "missing":
                step(ctl.step_from_key(key), key, item["path"], "Find the lost key.")
        step("chapter_plan", "chapter_001", "one/plan.md", "Hide it.")
        step("context_package", "chapter_001", "one/context.md", "")
        self.assertEqual("adopt_draft", self.cli("next", self.book)["type"])
        adopt = ["start-step", self.book, "--from-import", "--step", "chapter_draft",
                 "--target", "chapter_001", "--artifact", "one/draft.md"]
        ledger = self.book / "production/token-usage.jsonl"
        before = ledger.read_bytes()
        source = self.book / "imports/manuscript_001.md"
        source.write_text("changed", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.cli(*adopt)
        source.write_bytes(self.src.read_bytes())
        self.cli(*adopt)
        self.assertEqual(before, ledger.read_bytes())
        self.assertEqual(self.src.read_bytes(), (self.book / "one/draft.md").read_bytes())
        self.assertEqual("chapter_001_humanized", self.cli("next", self.book)["target"])
        step("humanization_revision", "chapter_001", "one/final.md", "I hid the key under the clock.")
        step("chapter_review", "chapter_001", "one/review.md", "OK", "--review-decision", "accepted")
        step("continuity_update", "chapter_001", "one/delta.md", "Key under clock.")
        step("chapter_plan", "chapter_002", "two/plan.md", "Clock strikes.")
        step("context_package", "chapter_002", "two/context.md", "")
        self.assertIn("under the clock", (self.book / "two/context.md").read_text(encoding="utf-8"))
        self.assertEqual(self.src.read_bytes(), source.read_bytes())
        self.assertTrue(self.cli("validate", self.book)["valid"])

    def test_edits_accept_only_selected_unchanged_bom_and_stale_guard(self):
        src = self.src
        proposal, output = self.root / "changes.md", self.root / "candidate.md"
        original = b"\xef\xbb\xbf" + b"".join(f"Line {n}\r\n".encode() for n in range(10))
        src.write_bytes(original)
        proposal.write_bytes(original.replace(b"Line", b"Edit"))
        report = self.cli("edits", src, proposal)
        cmd = ["edits", src, proposal, "--accept", "2,4", "--confirm", report["version"], "--output", output]
        src.write_bytes(original + b"!")
        with self.assertRaisesRegex(ValueError, "preview changed"):
            self.cli(*cmd)
        self.assertFalse(output.exists())
        src.write_bytes(original)
        self.assertEqual(8, self.cli(*cmd)["unchanged_edits"])
        self.assertEqual(original.replace(b"Line 1", b"Edit 1").replace(b"Line 3", b"Edit 3"), output.read_bytes())
        with self.assertRaises(FileExistsError):
            self.cli(*cmd)
        self.assertEqual(original, src.read_bytes())

    def test_edits_insert_delete_and_replace(self):
        self.src.write_bytes(b"One\nDrop\nTwo\nThree")
        proposal = self.root / "new.md"
        proposal.write_bytes(b"New\nOne\nTwo\nThree\nFour")
        cmd = ["edits", self.src, proposal]
        preview = self.cli(*cmd)
        output = self.root / "accepted.md"
        flags = ["--confirm", preview["version"], "--output", output]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.cli(*cmd, *flags, "--accept", "1,1")
        ids = ",".join(str(item["id"]) for item in preview["changes"])
        self.cli(*cmd, *flags, "--accept", ids)
        self.assertEqual(proposal.read_bytes(), output.read_bytes())

    def test_query_explicit_knowledge_only(self):
        self.cli("init", self.book, "--title", "灯")
        state = ctl.read_state(self.book)
        state["continuity"]["last_committed_chapter"] = "chapter_005"
        state["next_action"] = ctl.decide_next(state)
        ctl.atomic_write_state(self.book, state)
        folder = self.book / "continuity"
        (folder / "fact-ledger.md").write_text(
            "| ID | 章节 | 已证事实 |\n|---|---|---|\n| F1 | 1 | 钥匙 |\n| F2 | 4 | 真凶 |\n", encoding="utf-8")
        path = folder / "disclosures.yaml"
        path.write_text("F1: {reader: 2, CHAR-A: 3}\n", encoding="utf-8")
        def query(view, phase="before", chapter=2):
            return self.cli("knowledge", self.book, "--chapter", chapter, "--view", view, "--phase", phase)["facts"]
        self.assertEqual("钥匙", query("author")[0]["summary"])
        self.assertFalse(query("reader"))
        self.assertEqual("F1", query("reader", "after")[0]["id"])
        self.assertFalse(query("CHAR-A", "after"))
        self.assertEqual(1, len(query("CHAR-A", "after", 5)))
        self.assertFalse(query("CHAR-B", "after", 5))
        path.write_text("F2: {reader: 2}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "invalid disclosure"):
            query("reader")
        self.assertTrue(ctl.validation_report(self.book, state)[0])

    def test_history_filters_optional_pins_and_latest_payoff(self):
        folder = self.root / "continuity"
        folder.mkdir()
        (folder / "fact-ledger.md").write_text(
            "| ID | 章节 | 已证事实 |\n|---|---|---|\n| F1 | 1 | 灯 |\n| F2 | 2 | 同章 |\n"
            "| F3 | 3 | 后文 |\n| F4 | ? | 未知 |\n|---|---|---|\n不得追加", encoding="utf-8")
        (folder / "payoff-ledger.md").write_text(
            "| ID | 首现 | 承诺/伏笔 | 目标窗口 | 当前状态 | 最近推进 |\n|---|---|---|---|---|---|\n"
            "| P1 | 第1章 | 灯芯 | 第2章 | paid_off | 第6章凶手 |\n", encoding="utf-8")
        required, optional = store.markdown_context_rows(self.root, 2, [], historical=True)
        self.assertEqual(1, len(required))
        self.assertIn("灯芯", str(required))
        self.assertNotIn("凶手", str(required))
        self.assertEqual([("continuity/fact-ledger.md", "| F1 | 1 | 灯 |")], optional)
        for key in ("F2", "F3", "F4"):
            with self.assertRaisesRegex(ValueError, "unavailable"):
                store.markdown_context_rows(self.root, 2, [key], historical=True)
        required, _ = store.markdown_context_rows(self.root, 2, ["F2"], historical=True, after=True)
        self.assertIn("同章", str(required))
