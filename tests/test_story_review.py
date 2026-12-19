from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import novelctl as ctl


class ReadingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="读稿 test ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.book = self.root / "旧稿"
        self.batch = self.root / "read.yaml"
        self.parser = ctl.build_parser()
        src = self.root / "book.txt"
        src.write_text("Front matter\nChapter 1\nEve died. The map burned.\nAva used the code.\n"
                       "The bell sounded.\nChapter 2\nEve entered. They unfolded the map.\n"
                       "Ava learned the code.\nThey installed the bell.\n", encoding="utf-8")
        args = ["import-manuscript", self.book, "--source", src, "--title", "River", "--language", "en"]
        preview = self.cli(*args)
        self.cli(*args, "--confirm", preview["version"])
        self.before = (self.book / "novel-state.yaml").read_bytes()
        self.notes = [
            dict(chapter=1, sha256=preview["chapters"][0]["sha256"], summary="A loss.", quote="Eve died", events=[
                dict(kind="death", id="Eve", quote="Eve died"),
                dict(kind="destroy", id="map", quote="map burned"),
                dict(kind="act_on", id="secret", actor="Ava", quote="used the code"),
                dict(kind="payoff", id="bell", quote="bell sounded"),
            ]),
            dict(chapter=2, sha256=preview["chapters"][1]["sha256"], summary="Return.", quote="Eve entered", events=[
                dict(kind="appear", id="Eve", quote="Eve entered"),
                dict(kind="use", id="map", quote="unfolded the map"),
                dict(kind="learn", id="secret", actor="Ava", quote="learned the code"),
                dict(kind="plant", id="bell", quote="installed the bell"),
            ]),
        ]

    def cli(self, *args, rc=0):
        args = self.parser.parse_args(list(map(str, args)))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(rc, args.handler(args), out.getvalue())
        return json.loads(out.getvalue())

    def record(self, notes, *args, rc=0):
        self.batch.write_text(yaml.safe_dump(notes, allow_unicode=True), encoding="utf-8")
        return self.cli("takeover", self.book, "--record", self.batch, *args, rc=rc)

    def test_resume_impact_and_strict_audit_preserve_manuscript(self):
        start = self.cli("takeover", self.book, "--batch-size", 1)
        self.assertEqual(2, start["remaining"])
        self.assertEqual(1, len(start["next_batch"]))
        self.assertFalse((self.book / "production/reading").exists())
        first = self.record(self.notes[:1])
        self.assertEqual(2, first["next_batch"][0]["chapter"])
        self.assertNotIn("brief", first)
        self.assertEqual(first, self.record(self.notes[:1]))
        report = self.record(self.notes, "--strict", rc=1)
        self.assertEqual(3, report["brief"]["candidate_chapter"])
        self.assertEqual(8, report["coverage"]["events"])
        self.assertEqual({"after_death", "after_destruction", "knowledge_before_learning",
                          "payoff_before_plant"}, {f["rule"] for f in report["findings"]})
        self.assertEqual(3, report["brief"]["recent"][0]["source_line"])
        self.assertEqual(1, len(report["open_promises"]))
        cmd = ["story-check", self.book, "--source", "imported"]
        impact = self.cli(*cmd, "--impact", "Ava", "--from-chapter", 2)["impact"]
        self.assertEqual(["learn"], [e["kind"] for e in impact])
        past = self.cli(*cmd, "--through", 1)
        self.assertFalse(past["findings"])
        self.assertEqual(2, len(past["missing_evidence"]))
        self.assertNotIn("learned the code", str(past))
        self.assertEqual(self.before, (self.book / "novel-state.yaml").read_bytes())

    def test_exception_and_recovery_do_not_cancel_unrelated_rules(self):
        events = self.notes[1]["events"]
        events[0]["exception"] = "A flashback to last spring."
        events[1]["exception"] = "A facsimile."
        events[2]["actor"] = "Someone else"
        report = self.record(self.notes)
        self.assertEqual(2, len(report["exceptions"]))
        self.assertEqual(["payoff_before_plant"], [f["rule"] for f in report["findings"]])
        self.assertEqual("learn", report["missing_evidence"][0]["missing"])

    def test_order_by_source_location_and_explicit_reset(self):
        self.notes[0]["events"] = self.notes[0]["events"][:2]
        self.notes[1]["events"] = [
            dict(kind="use", id="map", quote="unfolded"),
            dict(kind="restore", id="map", quote="They", line=2),
            dict(kind="return", id="Eve", quote="Eve"),
            dict(kind="appear", id="Eve", quote="entered"),
        ]
        report = self.record(self.notes, "--strict")
        self.assertFalse(report["findings"])

    def test_bad_batch_is_rejected_before_any_writes(self):
        for key, bad in (("quote", "invented"), ("line", 1), ("sha256", "wrong"), ("chapter", 1), ("chapter", 3)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.record([self.notes[0], dict(self.notes[1], **{key: bad})])
        self.assertFalse((self.book / "production/reading").exists())
        self.record(self.notes[:1])
        with self.assertRaisesRegex(ValueError, "preserve existing"):
            self.record([dict(self.notes[0], summary="Override.")])
        (self.book / "imports/manuscript_001.md").write_text("changed", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.cli("takeover", self.book)

    def test_repeated_quote_requires_line_and_batch_no_extra_fields(self):
        self.notes[1]["events"][1]["quote"] = "They"
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            self.record(self.notes)
        self.notes[1]["events"][1]["line"] = 2
        self.notes[1]["events"][1]["reason"] = "wrong key"
        with self.assertRaisesRegex(ValueError, "unknown event"):
            self.record(self.notes)
        self.assertFalse((self.book / "production/reading").exists())

    def test_public_manuscript_resumes_at_21_and_prepares_38_without_promoting(self):
        folder = ROOT / "docs/examples/书中末行"
        src = self.root / "demo.txt"
        src.write_text((folder / "书中末行-第1至37章.txt").read_text(encoding="utf-8"),
                       encoding="utf-8", newline="\n")
        self.book = self.root / "纸"
        cmd = ["import-manuscript", self.book, "--source", src, "--title", "书中末行"]
        preview = self.cli(*cmd)
        self.assertEqual(37, len(preview["chapters"]))
        self.assertEqual(82171, sum(row["body_han"] for row in preview["chapters"]))
        self.cli(*cmd, "--confirm", preview["version"])
        state = (self.book / "novel-state.yaml").read_bytes()
        records = yaml.safe_load((folder / "reading-example.yaml").read_text(encoding="utf-8"))
        self.record(records[:20])
        resume = self.cli("takeover", self.book)
        self.assertEqual(21, resume["next_batch"][0]["chapter"])
        finished = self.record(records)
        self.assertEqual(38, finished["brief"]["candidate_chapter"])
        self.assertEqual(37, finished["coverage"]["summaries"])
        self.assertIn("全到齐了", finished["brief"]["tail"])
        self.assertEqual(["全到齐了"], [e["id"] for e in finished["open_promises"]])
        self.assertFalse(finished["findings"])
        affected = self.cli("story-check", self.book, "--source", "imported", "--impact", "孔豆")
        self.assertEqual([1, 12, 35], [event["chapter"] for event in affected["impact"]])
        self.assertEqual(state, (self.book / "novel-state.yaml").read_bytes())

    def test_summary_alone_does_not_pass_strict_mode(self):
        report = self.record([dict(item, events=[]) for item in self.notes], "--strict", rc=1)
        self.assertEqual(0, report["coverage"]["with_events"])
        self.assertEqual(2, report["coverage"]["summaries"])
        with self.assertRaisesRegex(ValueError, "no chapters"):
            self.cli("story-check", self.book)
