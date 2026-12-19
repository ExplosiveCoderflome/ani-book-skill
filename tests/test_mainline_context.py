from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import novelctl as ctl


class MainlineContextTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.workspace = Path(self.temporary.name)
        self.state = ctl.initial_state("主线测试", "auto")
        self.state["opening_choices"] = {"status": "delegated", "channel": "泛读者",
                                         "publication_format": "单行本", "primary_reader_reward": "解谜"}
        self.state["artifacts"].update({
            "story_bible": {"path": "planning/story.md"},
            "volume_02_skeleton": {"path": "planning/current-volume.md", "depends_on": ["volume_strategy"]},
            "volume_02_beat_sheet": {"path": "planning/beats.md", "depends_on": ["volume_02_skeleton"]},
            "chapter_001_plan": {"path": "chapters/current-plan.md", "volume": 2,
                                  "depends_on": ["volume_02_beat_sheet"]},
        })
        for item in self.state["artifacts"].values():
            self.write(item["path"], "# 已确认\n本阶段调查失踪原因。\n")
            item.update(status="ready", approval="not_required", sha256=ctl.file_sha256(self.workspace / item["path"]))
        self.save()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def write(self, relative: str, content: str) -> None:
        path = self.workspace / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def source(self, key: str, content: str) -> None:
        item = self.state["artifacts"][key]
        self.write(item["path"], content)
        item["sha256"] = ctl.file_sha256(self.workspace / item["path"])
        self.save()

    def save(self) -> None:
        self.state["next_action"] = ctl.decide_next(self.state)
        ctl.atomic_write_state(self.workspace, self.state)

    def context(self, *arguments: str, output_path: str = "context.md") -> dict:
        parsed = ctl.build_parser().parse_args(["context", str(self.workspace), "--chapter", "1",
                                                "--output", output_path, *arguments])
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(0, parsed.handler(parsed))
        return json.loads(output.getvalue())

    def assert_preserved_failure(self, expected: str, *arguments: str) -> None:
        self.write("context.md", "作者已有上下文。")
        before = (self.workspace / "novel-state.yaml").read_bytes()
        with self.assertRaisesRegex(ValueError, expected):
            self.context(*arguments)
        self.assertEqual("作者已有上下文。", (self.workspace / "context.md").read_text(encoding="utf-8"))
        self.assertEqual(before, (self.workspace / "novel-state.yaml").read_bytes())

    def test_short_anchors_use_registered_current_volume_and_full_source_fingerprints(self) -> None:
        self.source("story_bible", "# 全局\n不应重载。\n## 主线锚点\n找回失踪者。\n### 限制\n不得泄露证人。\n## 旧资料\n" + "多余资料" * 1000)
        self.source("volume_02_skeleton", "# 本卷\n## 主线锚点\n本卷先查渡船。\n# 远期\n未来材料。")
        self.source("volume_02_beat_sheet", "可选节奏资料" * 1000)
        report = self.context("--max-chars", "1100")
        content = (self.workspace / "context.md").read_text(encoding="utf-8")
        self.assertLessEqual(len(content), 1100)
        for expected in ("找回失踪者", "### 限制", "不得泄露证人", "本卷先查渡船"):
            self.assertIn(expected, content)
        for excluded in ("不应重载", "多余资料", "未来材料", "可选节奏资料", "volumes/volume-01"):
            self.assertNotIn(excluded, content)
        self.assertEqual(["story_bible", "volume_02_skeleton"], [item["artifact"] for item in report["mainline_sources"]])
        self.assertEqual((3, 6), (report["mainline_sources"][0]["start_line"], report["mainline_sources"][0]["end_line"]))
        for selected in report["mainline_sources"]:
            self.assertEqual("## 主线锚点", selected["selection"])
            self.assertEqual(ctl.file_sha256(self.workspace / selected["path"]), selected["sha256"])
            self.assertIn(selected["sha256"], content)
            self.assertEqual(1, report["sources"].count(selected["path"]))
            self.assertNotIn(selected["path"], report["omitted_missing_or_over_budget"])
        self.assertIn("planning/beats.md", report["omitted_missing_or_over_budget"])

    def test_legacy_whole_sources_are_required_and_overflow_preserves_existing_artifacts(self) -> None:
        self.state["artifacts"]["story_bible"].pop("sha256")
        self.save()
        report = self.context()
        self.assertTrue(all(item["selection"] == "full_document" for item in report["mainline_sources"]))
        self.source("story_bible", "旧文档没有锚点。" * 1000)
        self.assert_preserved_failure("required mainline source planning/story.md", "--max-chars", "1000")

    def test_empty_duplicate_or_missing_sources_fail_without_falling_back(self) -> None:
        for content, error in (("# 全局\n## 主线锚点\n \n## 其余\n不能代填。", "empty ## 主线锚点"),
                               ("## 主线锚点\n<!-- 尚未填写 -->\n", "empty ## 主线锚点"),
                               ("## 主线锚点\n甲\n## 主线锚点\n乙", "duplicate ## 主线锚点")):
            with self.subTest(error=error):
                self.source("story_bible", content)
                self.assert_preserved_failure(error)
        (self.workspace / "planning/story.md").unlink()
        self.assert_preserved_failure("required mainline source is missing: planning/story.md")

    def test_anchor_headings_inside_fenced_examples_do_not_select_or_duplicate_sections(self) -> None:
        self.source("story_bible", "# 全局\n```markdown\n## 主线锚点\n示例。\n```\n## 主线锚点\n真实主线。\n### 下一步\n追查渡船。\n## 其他\n排除。")
        report = self.context()
        selected = report["mainline_sources"][0]
        self.assertEqual((6, 9), (selected["start_line"], selected["end_line"]))
        content = (self.workspace / "context.md").read_text(encoding="utf-8")
        self.assertIn("真实主线", content)
        self.assertNotIn("示例。", content)

    def test_unknown_or_conflicting_volume_does_not_guess_first_volume(self) -> None:
        plan = self.state["artifacts"]["chapter_001_plan"]
        for changes, error in (({"volume": None, "depends_on": []}, "chapter volume is unknown"),
                                ({"volume": 1, "depends_on": ["volume_02_beat_sheet"]}, "chapter volume is ambiguous"),
                                ({"volume": 2, "depends_on": ["volume_01_beat_sheet", "volume_02_beat_sheet"]}, "chapter volume is ambiguous")):
            with self.subTest(changes=changes):
                plan.update(changes)
                self.save()
                self.assert_preserved_failure(error)
        plan.update(volume=None, depends_on=["volume_02_beat_sheet"])
        self.save()
        self.assertEqual("volume_02_skeleton", self.context(output_path="generated.md")["mainline_sources"][1]["artifact"])
        plan.update(volume=2, depends_on=None)
        self.save()
        self.assertEqual("volume_02_skeleton", self.context(output_path="generated.md")["mainline_sources"][1]["artifact"])
        self.assertEqual("作者已有上下文。", (self.workspace / "context.md").read_text(encoding="utf-8"))

    def test_old_context_never_appends_raw_ledgers_or_current_roster(self) -> None:
        self.state["continuity"]["last_committed_chapter"] = "chapter_003"
        self.save()
        self.write("continuity/fact-ledger.md", "| ID | 章节 | 已证事实 |\n|---|---|---|\n"
                   "| F-1 | 1 | Onset |\n| F-3 | 3 | Spoiler |\n\nSpoiler\n")
        self.write("characters/character-roster.md", "Spoiler")
        for budget in ("9000", "50000"):
            name = f"pre-{budget}.md"
            self.context("--max-chars", budget, output_path=name)
            content = (self.workspace / name).read_text(encoding="utf-8")
            self.assertNotIn("Spoiler", content)
            self.assertNotIn("Onset", content)
        self.context("--phase", "after", "--require-id", "F-1", output_path="post.md")
        content = (self.workspace / "post.md").read_text(encoding="utf-8")
        self.assertEqual(1, content.count("Onset"))
        self.assertNotIn("Spoiler", content)
        self.assert_preserved_failure("unavailable", "--require-id", "F-3")

    def test_changed_or_unready_sources_are_not_used(self) -> None:
        self.write("planning/story.md", "用户改了主线。")
        self.assert_preserved_failure("required mainline source changed; reconcile first")
        self.source("story_bible", "主线已确认。")
        self.state["artifacts"]["volume_02_skeleton"]["status"] = "stale"
        self.save()
        self.assert_preserved_failure("required mainline source is not ready or approved: volume_02_skeleton")

    def test_existing_dependency_chain_invalidates_unwritten_context_and_review(self) -> None:
        self.state["artifacts"].update({
            "chapter_001_context": {"status": "ready", "depends_on": ["chapter_001_plan"]},
            "chapter_001_review": {"status": "ready", "depends_on": ["chapter_001_context"]},
        })
        affected = ctl.invalidate_dependents(self.state, "story_bible")
        for key in ("volume_02_skeleton", "volume_02_beat_sheet", "chapter_001_plan", "chapter_001_context", "chapter_001_review"):
            self.assertIn(key, affected)
            self.assertEqual("stale", self.state["artifacts"][key]["status"])


if __name__ == "__main__":
    unittest.main()
