from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import novelctl as ctl
from manuscript_text import body_word_count


class WorkflowIntegrityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.workspace = self.root / "novel"
        ctl.ensure_workspace_directories(self.workspace)
        state = ctl.initial_state("验证小说", "auto")
        state["opening_choices"] = {"status": "confirmed", "channel": "泛读者", "publication_format": "免费", "primary_reader_reward": "解谜"}
        for key, item in state["artifacts"].items():
            self.ready_file(item, f"# {key}\n已确认。")
        state["next_action"] = ctl.decide_next(state)
        ctl.atomic_write_state(self.workspace, state)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def ready_file(self, item: dict, text: str = "已确认。") -> None:
        path = self.workspace / item["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        item.update(status="ready", approval="not_required", sha256=ctl.file_sha256(path))

    def command(self, name: str, *args: str) -> str:
        parsed = ctl.build_parser().parse_args([name, str(self.workspace), *args])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(0, parsed.handler(parsed))
        return out.getvalue()

    def step(self, step: str, filename: str, decision: str | None = None, *, chapter: int = 1, content: str | None = None) -> None:
        relative = f"chapters/chapter-{chapter:03d}/{filename}"
        args = ["--step", step, "--target", f"chapter_{chapter:03d}", "--artifact", relative]
        self.command("start-step", *args)
        path = self.workspace / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content or f"# {filename}\n场景原版本。", encoding="utf-8")
        args += ["--measurement", "unavailable", "--reason", "runtime_usage_not_exposed"]
        if decision:
            args += ["--review-decision", decision]
        self.command("finish-step", *args)

    def prepare_prose(self, review: str | None = "accepted", *, chapter: int = 1) -> None:
        for step, name in (("chapter_plan", "plan.md"), ("context_package", "context.md"),
                           ("chapter_draft", "draft.md"), ("humanization_revision", "draft-humanized.md")):
            self.step(step, name, chapter=chapter)
        if review:
            self.step("chapter_review", "review.md", review, chapter=chapter)

    def test_story_check_uses_the_accepted_revision(self) -> None:
        self.prepare_prose()
        self.step("continuity_update", "delta.md")
        batch = json.loads(self.command("story-check"))["next_batch"]
        self.assertTrue(batch[0]["path"].endswith("draft-humanized.md"))
        note = {"chapter": 1, "sha256": batch[0]["sha256"], "summary": "首章",
                "quote": "场景原版本", "events": [{"kind": "voice", "id": "林", "quote": "场景原版本"}]}
        path = self.root / "note.yaml"
        path.write_text(yaml.safe_dump([note]), encoding="utf-8")
        result = json.loads(self.command("story-check", "--record", str(path), "--strict"))
        self.assertEqual(1, result["coverage"]["with_events"])
        (self.workspace / batch[0]["path"]).write_text("手改", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.command("story-check")

    def test_story_check_distinguishes_disclosures_from_same_scene_order(self) -> None:
        for n in (1, 2):
            self.prepare_prose(chapter=n)
            self.step("continuity_update", "delta.md", chapter=n)
        folder = self.workspace / "continuity"
        (folder / "fact-ledger.md").write_text(
            "| ID | 章节 | 已证事实 |\n|---|---|---|\n| F1 | 1 | 钥匙 |\n", encoding="utf-8")
        timeline = folder / "disclosures.yaml"
        timeline.write_text("F1: {Lin: 2}", encoding="utf-8")
        chapters = json.loads(self.command("story-check"))["next_batch"]
        path = self.root / "read.yaml"
        notes = [{"chapter": row["chapter"], "sha256": row["sha256"], "summary": "门",
                  "quote": "场景原版本", "events": [{"kind": "act_on", "id": "F1", "actor": "Lin", "quote": "场景原版本"}]}
                 for row in chapters]
        path.write_text(yaml.safe_dump(notes), encoding="utf-8")
        result = json.loads(self.command("story-check", "--record", str(path), "--impact", "Lin"))
        self.assertEqual(3, len(result["impact"]))
        self.assertEqual(1, result["findings"][0]["at"]["chapter"])
        self.assertEqual(2, result["missing_evidence"][0]["at"]["chapter"])
        cut = json.loads(self.command("story-check", "--through", "1", "--impact", "Lin"))
        self.assertEqual(1, len(cut["impact"]))
        self.assertEqual([], cut["findings"])
        timeline.write_text("F1: {Lin: 1}", encoding="utf-8")
        updated = json.loads(self.command("story-check"))
        self.assertFalse(updated["findings"])
        self.assertNotEqual(result["version"], updated["version"])

    def test_later_style_changes_preserve_stable_export_and_validation(self) -> None:
        self.prepare_prose()
        self.step("continuity_update", "delta.md")
        style = self.workspace / "writing-style.md"
        style.write_text("使用短句。", encoding="utf-8")
        self.command("reconcile")
        self.prepare_prose(chapter=2)
        before = ctl.read_state(self.workspace)["artifacts"]["chapter_002_review"]["review_inputs"]
        self.assertEqual(ctl.file_sha256(style), before["writing_style"]["sha256"])
        style.write_text("对白随人物而变。", encoding="utf-8")
        self.command("reconcile")
        self.step("continuity_update", "delta.md", chapter=2)
        self.command("validate")
        out = self.root / "export.txt"
        self.command("export", "--output", str(out))
        self.assertEqual(2, out.read_text(encoding="utf-8-sig").count("场景原版本。"))
        state = ctl.read_state(self.workspace)
        self.assertEqual(before, state["artifacts"]["chapter_002_review"]["review_inputs"])
        (self.workspace / "chapters/chapter-001/draft-humanized.md").write_text("未重新验收", encoding="utf-8")
        self.command("export", "--output", str(out))
        self.assertEqual(1, out.read_text(encoding="utf-8-sig").count("场景原版本。"))

    def test_one_sentence_to_verified_book_and_reopening(self) -> None:
        self.workspace = self.root / "paper"
        idea = "修书匠能听到被删去的最后一句话。"
        self.command("init", "--title", "末行", "--idea", idea, "--mode", "auto")
        self.command("set-opening-choices", "--channel", "泛读者", "--publication-format", "单行本",
                     "--primary-reader-reward", "解谜", "--delegated")
        for key, item in ctl.initial_artifacts("auto").items():
            args = ("--step", ctl.step_from_key(key), "--target", key, "--artifact", item["path"])
            self.command("start-step", *args)
            (self.workspace / item["path"]).write_text(idea, encoding="utf-8")
            finished = json.loads(self.command("finish-step", *args, "--measurement", "unavailable", "--reason", "runtime_usage_not_exposed"))
            self.assertEqual(key, finished["finished"])
            self.assertEqual("unavailable", finished["usage"]["event"]["measurement"])
        self.command("set-ending", "--chapter", "2")
        self.command("approve", "--target", "chapter_range", "--range-start", "1", "--range-end", "1")
        self.assertEqual(idea, ctl.read_state(self.workspace)["novel"]["idea"])
        with self.assertRaisesRegex(ValueError, "commit the declared ending"):
            self.command("finish-book", "--check")
        self.prepare_prose(chapter=1)
        self.step("continuity_update", "delta.md")
        self.assertEqual("request_chapter_range", json.loads(self.command("next"))["type"])
        self.command("approve", "--target", "chapter_range", "--range-start", "2", "--range-end", "2")
        self.prepare_prose("repair_required", chapter=2)
        self.step("chapter_repair", "repair.md", chapter=2, content="# 归还\n她把末行抄回母亲的信，纸上第一次安静下来。")
        self.step("chapter_review", "review.md", "accepted", chapter=2)
        self.step("continuity_update", "delta.md", chapter=2)
        self.assertEqual("review_book", json.loads(self.command("next"))["type"])
        with self.assertRaisesRegex(ValueError, "declared ending"):
            self.command("context", "--chapter", "3")
        check = json.loads(self.command("finish-book", "--check"))
        report = self.workspace / check["review"]
        self.assertFalse(report.exists())
        self.assertEqual([], list((self.workspace / "exports").iterdir()))
        with self.assertRaisesRegex(ValueError, "manuscript changed"):
            self.command("finish-book", "--reviewed-version", "out-of-date")
        with self.assertRaisesRegex(ValueError, "record the conclusion"):
            self.command("finish-book", "--reviewed-version", check["version"])
        report.write_text("旧稿的结论。", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "review_marker"):
            self.command("finish-book", "--reviewed-version", check["version"])
        report.write_text(check["review_marker"] + "\n第二章以补回母亲的末行兑现承诺。", encoding="utf-8")
        receipt = json.loads(self.command("finish-book", "--reviewed-version", check["version"]))
        output = self.workspace / receipt["path"]
        body = output.read_text(encoding="utf-8-sig")
        self.assertEqual(1, body.count("场景原版本。"))
        self.assertLess(body.index("场景原版本。"), body.index("纸上第一次安静下来"))
        self.assertEqual(receipt, json.loads(self.command("finish-book", "--reviewed-version", check["version"])))
        self.assertEqual("book_complete", json.loads(self.command("next"))["type"])
        self.command("validate")
        delta = self.workspace / "chapters/chapter-001/delta.md"
        original = delta.read_bytes()
        delta.unlink()
        self.assertNotEqual("book_complete", json.loads(self.command("next"))["type"])
        with self.assertRaisesRegex(ValueError, "chapter_001_delta"):
            self.command("finish-book", "--check")
        delta.write_bytes(original)
        output.write_bytes(b"author's copy")
        with self.assertRaisesRegex(ValueError, "export has been edited"):
            self.command("finish-book", "--reviewed-version", check["version"])
        self.assertEqual(b"author's copy", output.read_bytes())
        self.command("set-ending", "--chapter", "3")
        self.assertEqual("request_chapter_range", json.loads(self.command("next"))["type"])

    def test_handoff_rejects_missing_or_modified_previous_accepted_files(self) -> None:
        self.prepare_prose()
        self.step("continuity_update", "delta.md")
        self.step("chapter_plan", "plan.md", chapter=2)
        args = ("context", "--chapter", "2", "--output", "next.md")
        self.command(*args)
        context = self.workspace / "next.md"
        before = context.read_bytes()
        for filename in ("draft-humanized.md", "review.md", "delta.md"):
            path = self.workspace / "chapters/chapter-001" / filename
            original = path.read_bytes()
            for content in (None, b"unreviewed"):
                if content is None:
                    path.unlink()
                else:
                    path.write_bytes(content)
                with self.assertRaisesRegex(ValueError, "changed|missing"):
                    self.command(*args)
                self.assertEqual(before, context.read_bytes())
            path.write_bytes(original)
        context.write_bytes(b"author changes")
        with self.assertRaisesRegex(ValueError, "preserve edits"):
            self.command(*args)
        self.assertEqual(b"author changes", context.read_bytes())

    def test_previous_revision_requires_rebuilding_pending_context(self) -> None:
        self.prepare_prose()
        self.step("continuity_update", "delta.md")
        self.step("chapter_plan", "plan.md", chapter=2)
        self.step("context_package", "context.md", chapter=2)
        self.command("approve", "--target", "chapter_001_humanized", "--overwrite")
        self.step("humanization_revision", "draft-humanized.md", content="她留下了车票。")
        self.step("chapter_review", "review.md", "accepted")
        self.step("continuity_update", "delta.md", content="车票仍在。")
        errors, _ = ctl.validation_report(self.workspace, ctl.read_state(self.workspace))
        self.assertTrue(any("rebuild the context" in error for error in errors))
        with self.assertRaisesRegex(ValueError, "rebuild the context"):
            self.step("chapter_draft", "draft.md", chapter=2)
        self.step("context_package", "context.md", chapter=2, content="她留下了车票。")
        self.step("chapter_draft", "draft.md", chapter=2)

    def test_revised_historical_chapter_can_recommit_without_rewinding_progress(self) -> None:
        for chapter in (1, 2):
            self.prepare_prose(chapter=chapter)
            self.step("continuity_update", "delta.md", chapter=chapter)
        self.command("approve", "--target", "chapter_001_humanized", "--overwrite")
        self.step("humanization_revision", "draft-humanized.md", content="新结局。")
        with self.assertRaisesRegex(ValueError, "accepted chapter review"):
            self.command("start-step", "--step", "continuity_update", "--target", "chapter_001",
                         "--artifact", "chapters/chapter-001/delta.md")
        self.step("chapter_review", "review.md", "accepted")
        state = ctl.read_state(self.workspace)
        self.assertEqual("chapter_001_delta", state["next_action"]["target"])
        with self.assertRaisesRegex(ValueError, "recommit continuity for chapter_001"):
            self.command("start-step", "--step", "chapter_plan", "--target", "chapter_003",
                         "--artifact", "chapters/chapter-003/plan.md")
        self.step("continuity_update", "delta.md", content="根据新结局更新事实。")
        state = ctl.read_state(self.workspace)
        self.assertEqual("ready", state["artifacts"]["chapter_001_delta"]["status"])
        self.assertEqual("chapter_002", state["continuity"]["last_committed_chapter"])
        self.assertEqual("chapter_003_plan", state["next_action"]["target"])
        self.command("validate")
        out = self.root / "export.txt"
        self.command("export", "--output", str(out))
        self.assertIn("新结局。", out.read_text(encoding="utf-8-sig"))

    def test_english_book_tracks_words_review_and_both_exports(self) -> None:
        self.workspace = self.root / "english"
        title = "Mae's Ferry: Last Call"
        self.command("init", "--title", title, "--language", "en", "--mode", "auto", "--idea", "明天的船票。")
        self.command("set-opening-choices", "--channel", "Adult", "--publication-format", "Standalone",
                     "--primary-reader-reward", "Mystery", "--delegated")
        for key, item in ctl.initial_artifacts("auto").items():
            args = ("--step", ctl.step_from_key(key), "--target", key, "--artifact", item["path"])
            self.command("start-step", *args)
            content = "Find Mae."
            if key in {"story_bible", "volume_01_skeleton"}:
                content = "## Mainline Anchors\nFind Mae.\n## Later\nSecret."
            (self.workspace / item["path"]).write_text(content, encoding="utf-8")
            self.command("finish-step", *args, "--measurement", "unavailable", "--reason", "runtime_usage_not_exposed")
        self.command("set-ending", "--chapter", "1", "--min-body-words", "9")
        with self.assertRaisesRegex(ValueError, "use --min-body-words"):
            self.command("set-ending", "--chapter", "1", "--min-body-han", "5")
        with self.assertRaisesRegex(ValueError, "positive"):
            self.command("set-ending", "--chapter", "1", "--min-body-words", "0")
        self.step("chapter_plan", "plan.md", content="Catch the ferry.")
        context = self.command("context", "--chapter", "1")
        self.assertIn("## Mainline Anchors", context)
        self.assertNotIn("Secret.", context)
        self.step("context_package", "context.md", content=context)
        self.step("chapter_draft", "draft.md", content="A much longer draft that must never count towards the minimum.")
        prose = "“I can’t swim,” Mae said. “Take my ticket.”"
        self.step("humanization_revision", "draft-humanized.md", content=prose)
        self.step("chapter_review", "review.md", "accepted", content="The ticket changes hands.")
        self.assertEqual(0, json.loads(self.command("status", "--measure-length"))["length"]["body_words"])
        self.step("continuity_update", "delta.md", content="Mae gives up her ticket.")
        status = json.loads(self.command("status", "--measure-length"))
        self.assertEqual("en", status["language"])
        self.assertEqual({"1": 8}, status["length"]["chapter_body_words"])
        self.assertEqual(1, status["length"]["remaining_body_words"])
        self.assertIn("Accepted words: 8", self.command("status", "--measure-length", "--format", "markdown"))
        with self.assertRaisesRegex(ValueError, "8 words.*short by 1"):
            self.command("finish-book", "--check")
        self.command("set-ending", "--chapter", "1", "--min-body-words", "8")
        check = json.loads(self.command("finish-book", "--check"))
        self.assertEqual(8, check["body_words"])
        (self.workspace / check["review"]).write_text(check["review_marker"] + "\nMae made her choice.", encoding="utf-8")
        receipt = json.loads(self.command("finish-book", "--reviewed-version", check["version"]))
        self.assertEqual(8, receipt["body_words"])
        self.assertIn("-complete-", receipt["path"])
        import zipfile
        epub = json.loads(self.command("export-epub"))
        self.assertEqual(check["version"], epub["version"])
        with zipfile.ZipFile(epub["path"]) as archive:
            self.assertIn("<dc:language>en</dc:language>", archive.read("EPUB/book.opf").decode())
            self.assertIn(prose, archive.read("EPUB/chapter-001.xhtml").decode())
        self.assertEqual("book_complete", json.loads(self.command("next"))["type"])
        self.command("export")
        partial = self.workspace / "exports/Mae's Ferry- Last Call-chapters-001-001.txt"
        for path in (partial, self.workspace / receipt["path"]):
            self.assertEqual(f"{title}\n\nChapter 1\n\n{prose}\n", path.read_text(encoding="utf-8-sig"))
        self.command("set-ending", "--chapter", "1", "--min-body-words", "7")
        with self.assertRaisesRegex(ValueError, "manuscript changed"):
            self.command("finish-book", "--reviewed-version", check["version"])

    def test_english_word_boundaries_and_legacy_defaults(self) -> None:
        text = "# Title\n## Part One\nO’Neil can't re-enter—Zoë owes 1,500.50.\n<!-- hidden\nwords --> 中文。"
        self.assertEqual(6, body_word_count(text))
        self.assertEqual(3, body_word_count("Café cafe\u0301 state-of-the-art"))
        self.assertEqual("zh", json.loads(self.command("status"))["language"])
        with self.assertRaisesRegex(ValueError, "use --min-body-han"):
            self.command("set-ending", "--chapter", "1", "--min-body-words", "200")
        path = self.workspace / "novel-brief.md"
        for line in ("# Brief — Pending confirmation", "> Status: Awaiting approval", "| Ending | Pending approval |"):
            path.write_text(line, encoding="utf-8")
            self.assertTrue(ctl.pending_confirmation(path))
        path.write_text("The application was pending approval.", encoding="utf-8")
        self.assertFalse(ctl.pending_confirmation(path))

    def test_hard_book_length_counts_only_accepted_body_and_survives_resume(self) -> None:
        self.command("set-ending", "--chapter", "2", "--min-body-han", "100000")
        self.prepare_prose()
        self.assertEqual(0, json.loads(self.command("status", "--measure-length"))["length"]["body_han"])
        self.step("continuity_update", "delta.md")
        self.command("set-ending", "--chapter", "1")
        length = json.loads(self.command("status", "--measure-length"))["length"]
        self.assertEqual({"1": 5}, length["chapter_body_han"])
        self.assertEqual(99995, length["remaining_body_han"])
        with self.assertRaisesRegex(ValueError, "minimum 100000, short by 99995"):
            self.command("finish-book", "--check")
        self.assertEqual([], list((self.workspace / "exports").iterdir()))
        with self.assertRaisesRegex(ValueError, "positive"):
            self.command("set-ending", "--chapter", "1", "--min-body-han", "0")
        self.command("set-ending", "--chapter", "1", "--min-body-han", "5")
        check = json.loads(self.command("finish-book", "--check"))
        self.assertEqual(5, check["body_han"])
        (self.workspace / check["review"]).write_text(check["review_marker"] + "\n末章已审。", encoding="utf-8")
        self.command("finish-book", "--reviewed-version", check["version"])
        self.command("set-ending", "--chapter", "1", "--min-body-han", "4")
        self.assertEqual("review_book", json.loads(self.command("next"))["type"])
        with self.assertRaisesRegex(ValueError, "manuscript changed"):
            self.command("finish-book", "--reviewed-version", check["version"])

    def test_body_han_count_excludes_headings_punctuation_and_editorial_comments(self) -> None:
        text = "## 卷名\n〇點，𠮷来。123Ａ\n<!-- 不计\n这段 -->\n"
        self.assertEqual(4, ctl.book_completion.body_han_count(text))

    def test_rolling_beats_preserve_committed_prose_and_refresh_the_unwritten_chapter(self) -> None:
        self.prepare_prose()
        self.step("continuity_update", "delta.md")
        self.step("chapter_plan", "plan.md", chapter=2)
        key = "volume_01_beat_sheet"
        sheet = "volumes/volume-01-beat-sheet.md"
        args = ("--step", "beat_sheet", "--target", key, "--artifact", sheet)
        self.command("start-step", *args)
        (self.workspace / sheet).write_text("第一章证物已毁，第二章改找证人。", encoding="utf-8")
        self.command("finish-step", *args, "--measurement", "unavailable", "--reason", "runtime_usage_not_exposed")
        state = ctl.read_state(self.workspace)
        self.assertEqual("ready", state["artifacts"]["chapter_001_delta"]["status"])
        self.assertEqual("stale", state["artifacts"]["chapter_002_plan"]["status"])
        self.step("chapter_plan", "plan.md", chapter=2)
        (self.workspace / sheet).write_text("证人已经离开，第二章必须追赶。", encoding="utf-8")
        result = json.loads(self.command("reconcile"))
        self.assertEqual([], result["protected_conflicts"])
        self.assertEqual(["chapter_002_plan"], result["stale"])
        self.command("validate")

    def test_closure_reopens_committed_final_chapter_for_repair_before_delta(self) -> None:
        self.command("set-ending", "--chapter", "1")
        self.prepare_prose()
        self.step("continuity_update", "delta.md")
        self.assertEqual("review_book", json.loads(self.command("next"))["type"])
        self.step("chapter_review", "review.md", "repair_required")
        self.assertEqual("chapter_001_repair", json.loads(self.command("next"))["target"])
        self.step("chapter_repair", "repair.md", content="第一次补写。")
        self.assertEqual("chapter_001_review", json.loads(self.command("next"))["target"])
        self.step("chapter_review", "review.md", "repair_required")
        self.assertEqual("chapter_001_repair", json.loads(self.command("next"))["target"])
        self.step("chapter_repair", "repair.md", content="她当众叫出了妹妹的名字。")
        self.step("chapter_review", "review.md", "accepted")
        self.assertEqual("chapter_001_delta", json.loads(self.command("next"))["target"])
        self.step("continuity_update", "delta.md", content="当众正名。")
        self.assertEqual("review_book", json.loads(self.command("next"))["type"])

    def test_completed_range_requires_explicit_approval_to_continue(self) -> None:
        self.command("approve", "--target", "chapter_range", "--range-start", "1", "--range-end", "1")
        self.prepare_prose()
        self.step("continuity_update", "delta.md")
        state_path = self.workspace / "novel-state.yaml"
        before = state_path.read_bytes()
        args = ("--step", "chapter_plan", "--target", "chapter_002", "--artifact", "chapters/chapter-002/plan.md")
        with self.assertRaisesRegex(ValueError, "chapter_range"):
            self.command("start-step", *args)
        with self.assertRaisesRegex(ValueError, "chapter_range"):
            self.command("start-step", *args, "--range-start", "2", "--range-end", "3")
        with self.assertRaisesRegex(ValueError, "chapter_range"):
            self.command("context", "--chapter", "2", "--output", "chapter-002.md")
        self.assertFalse((self.workspace / "chapter-002.md").exists())
        self.assertEqual(before, state_path.read_bytes())
        self.command("approve", "--target", "chapter_range", "--range-start", "2", "--range-end", "2")
        self.command("start-step", *args)
        self.command("approve", "--target", "chapter_range", "--range-start", "1", "--range-end", "1")
        with self.assertRaisesRegex(ValueError, "chapter_range"):
            self.command("finish-step", *args, "--measurement", "unavailable", "--reason", "runtime_usage_not_exposed")

    def test_accepted_prose_is_protected_and_approved_revision_invalidates_review(self) -> None:
        self.prepare_prose()
        state = ctl.read_state(self.workspace)
        self.assertTrue(state["artifacts"]["chapter_001_humanized"]["protected"])
        args = ("--step", "humanization_revision", "--target", "chapter_001", "--artifact", "chapters/chapter-001/draft-humanized.md")
        with self.assertRaisesRegex(ValueError, "protected"):
            self.command("start-step", *args)
        old = (self.workspace / args[-1]).read_bytes()
        self.command("approve", "--target", "chapter_001_humanized", "--overwrite")
        self.command("start-step", *args)
        backups = list((self.workspace / "production/revisions/chapter_001_humanized").iterdir())
        self.assertEqual(old, backups[0].read_bytes())
        (self.workspace / args[-1]).write_text("未经复审的新结局。", encoding="utf-8")
        self.command("finish-step", *args, "--measurement", "unavailable", "--reason", "runtime_usage_not_exposed")
        review = ctl.read_state(self.workspace)["artifacts"]["chapter_001_review"]
        self.assertEqual("stale", review["status"])
        self.assertNotIn("review_decision", review)
        with self.assertRaisesRegex(ValueError, "accepted chapter review"):
            self.command("start-step", "--step", "continuity_update", "--target", "chapter_001", "--artifact", "chapters/chapter-001/delta.md")

    def test_content_tampering_and_contract_changes_cannot_reuse_acceptance(self) -> None:
        self.prepare_prose()
        for filename in ("plan.md", "context.md", "draft-humanized.md"):
            path = self.workspace / "chapters/chapter-001" / filename
            original = path.read_bytes()
            path.write_text("用户修改内容。", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "review input changed"):
                self.command("start-step", "--step", "continuity_update", "--target", "chapter_001", "--artifact", "chapters/chapter-001/delta.md")
            path.write_bytes(original)

    def test_review_rejects_inputs_changed_during_generation(self) -> None:
        self.prepare_prose(review=None)
        self.command("start-step", "--step", "chapter_review", "--target", "chapter_001", "--artifact", "chapters/chapter-001/review.md")
        (self.workspace / "chapters/chapter-001/review.md").write_text("已检查。", encoding="utf-8")
        (self.workspace / "chapters/chapter-001/draft-humanized.md").write_text("新的正文。", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.command("finish-step", "--step", "chapter_review", "--target", "chapter_001", "--artifact", "chapters/chapter-001/review.md",
                         "--review-decision", "accepted", "--measurement", "unavailable", "--reason", "runtime_usage_not_exposed")

    def test_missing_inputs_and_skipped_chapters_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "required chapter plan"):
            self.command("context", "--chapter", "1")
        with self.assertRaisesRegex(ValueError, "dependency is not ready"):
            self.command("start-step", "--step", "chapter_draft", "--target", "chapter_001", "--artifact", "chapters/chapter-001/draft.md")
        with self.assertRaisesRegex(ValueError, "chapter sequence"):
            self.command("start-step", "--step", "chapter_plan", "--target", "chapter_008", "--artifact", "chapters/chapter-008/plan.md")

    def test_volume_selection_is_explicit_and_persists(self) -> None:
        state = ctl.read_state(self.workspace)
        state["artifacts"]["volume_02_beat_sheet"] = {"path": "volumes/volume-02-beat-sheet.md", "depends_on": []}
        self.ready_file(state["artifacts"]["volume_02_beat_sheet"])
        ctl.atomic_write_state(self.workspace, state)
        args = ("--step", "chapter_plan", "--target", "chapter_001", "--artifact", "chapters/chapter-001/plan.md")
        with self.assertRaisesRegex(ValueError, "volume is ambiguous"):
            self.command("start-step", *args)
        self.command("start-step", *args, "--volume", "2")
        plan = ctl.read_state(self.workspace)["artifacts"]["chapter_001_plan"]
        self.assertEqual(2, plan["volume"])
        self.assertEqual(["volume_02_beat_sheet"], plan["depends_on"])

    def test_repair_requires_new_review_and_then_commits(self) -> None:
        self.prepare_prose(review="repair_required")
        self.step("chapter_repair", "repair.md")
        self.step("chapter_review", "review.md", "accepted")
        self.step("continuity_update", "delta.md")
        state = ctl.read_state(self.workspace)
        self.assertEqual("chapter_001", state["continuity"]["last_committed_chapter"])
        self.assertTrue(state["artifacts"]["chapter_001_repair"]["protected"])
        (self.workspace / "chapters/chapter-001/repair.md").write_text("作者修订后的结局。", encoding="utf-8")
        self.command("reconcile")
        self.step("chapter_review", "review.md", "accepted")
        state = ctl.read_state(self.workspace)
        self.assertEqual("stale", state["artifacts"]["chapter_001_delta"]["status"])
        self.step("continuity_update", "delta.md", content="登记作者修订的结局。")
        self.assertEqual("chapter_002_plan", ctl.read_state(self.workspace)["next_action"]["target"])

    def test_analysis_conclusion_change_invalidates_handoff_without_source_change(self) -> None:
        root = self.root / "analysis"
        root.mkdir()
        data = {"source": {"fingerprint": "sha256:source", "scope": "第1-3章", "coverage": "sampled"}, "analysis_lens": {"status": "ready"}}
        (root / "analysis-state.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
        lens = root / "analysis-lens.md"
        lens.write_text("最初结论。", encoding="utf-8")
        state = {"novel": {"mode": "fanfic"}, "source_analysis": {"path": str(root)}}
        ctl.validate_fanfic_source(state, refresh=True)
        ctl.validate_fanfic_source(state)
        lens.write_text("作者纠正并确认后的结论。", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "analysis source changed"):
            ctl.validate_fanfic_source(state)


if __name__ == "__main__":
    unittest.main()
