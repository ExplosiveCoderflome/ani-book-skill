from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class PortableWorkflowDocsTests(unittest.TestCase):
    def test_required_architecture_documents_and_routes_exist(self) -> None:
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        for relative in (
            "docs/plans/2026-12-19-portable-agent-skill.md",
            "references/generation-contracts.md",
            "references/auto-director-and-recovery.md",
            "references/cross-book-asset-graph.md",
            "scripts/novelctl.py",
            "scripts/asset_graph.py",
        ):
            self.assertTrue((ROOT / relative).is_file(), relative)
        self.assertIn("references/generation-contracts.md", skill)
        self.assertIn("references/auto-director-and-recovery.md", skill)
        self.assertIn("scripts/novelctl.py", skill)
        self.assertIn("references/cross-book-asset-graph.md", skill)

    def test_complete_serial_generation_chain_is_documented(self) -> None:
        contract = (ROOT / "references" / "generation-contracts.md").read_text(encoding="utf-8")
        steps = (
            "novel_brief",
            "story_bible",
            "world_and_cast",
            "volume_strategy",
            "volume_skeleton",
            "beat_sheet",
            "chapter_plan",
            "context_package",
            "chapter_draft",
            "humanization_revision",
            "chapter_review",
            "chapter_repair",
            "continuity_update",
        )
        positions = [contract.index(step) for step in steps]
        self.assertEqual(sorted(positions), positions)

    def test_no_client_installation_or_provider_dependency_for_writing(self) -> None:
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        for marker in ("CODEX_HOME", "sync_skill_mirror.py", "skill-installer", "Codex is the only"):
            self.assertNotIn(marker, skill)
        requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
        for forbidden in ("openai", "anthropic", "litellm", "langchain"):
            self.assertNotIn(forbidden, requirements)

    def test_opening_inspiration_and_two_brief_previews_are_documented(self) -> None:
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        brief = (ROOT / "references" / "novel-brief.md").read_text(encoding="utf-8")
        seeds = (ROOT / "references" / "opening-seeds.md").read_text(encoding="utf-8")
        routing = (ROOT / "references" / "workflow-routing.md").read_text(encoding="utf-8")
        self.assertIn("exactly five", skill)
        self.assertIn("exactly two", skill)
        self.assertIn("references/opening-seeds.md", skill)
        for document in (brief, routing):
            self.assertIn("五条", document)
            self.assertIn("两份", document)
        for requirement in (
            "顶尖连载网文作者兼商业责编",
            "先发散，后输出",
            "读者代入什么幻想",
            "前三章完成第一次有效反击或回报",
            "长篇发展路线",
            "十秒可售",
            "三章兑现",
            "追读承诺",
        ):
            self.assertIn(requirement, seeds)
        self.assertIn("功能机械等同于题材分类", brief)
        self.assertIn("不得写入 `novel-brief.md`", brief)
        self.assertNotIn("第一响应固定只问三项", brief)

if __name__ == "__main__":
    unittest.main()
