from __future__ import annotations

import subprocess
import json
import sys
import tempfile
import unittest
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "continuity_store.py"
CHECKER = ROOT / "scripts" / "check_continuity_workspace.py"


class ContinuityStoreCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.workspace = Path(self.temporary.name)
        (self.workspace / "continuity").mkdir()
        (self.workspace / "production").mkdir()
        (self.workspace / "characters").mkdir()
        (self.workspace / "chapters/chapter-012").mkdir(parents=True)
        (self.workspace / "chapters/chapter-012/plan.md").write_text("# 未验收第十二章\n", encoding="utf-8")
        (self.workspace / "novel-state.yaml").write_text(
            "schema_version: 2\ncontinuity:\n  baseline_chapter: chapter_001\n  last_committed_chapter: chapter_011\n  recovery_path: production/recovery.md\n  quality_debt_open_count: 0\n",
            encoding="utf-8",
        )
        state = yaml.safe_load((self.workspace / "novel-state.yaml").read_text(encoding="utf-8"))
        state["artifacts"] = {"chapter_012_plan": {"path": "chapters/chapter-012/plan.md", "volume": 1}}
        for key, relative in (("story_bible", "story-bible.md"), ("volume_01_skeleton", "volumes/volume-01.md")):
            path = self.workspace / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("## 主线锚点\n核验失踪案物证。", encoding="utf-8")
            state["artifacts"][key] = {"path": relative, "status": "ready"}
        (self.workspace / "novel-state.yaml").write_text(yaml.safe_dump(state, allow_unicode=True), encoding="utf-8")
        (self.workspace / "continuity/baseline.md").write_text(
            "# 连续性基线\n\n- 基线章节：`chapter-001`\n- 已确认：第十一章为最后验收章。\n",
            encoding="utf-8",
        )
        (self.workspace / "continuity/fact-ledger.md").write_text(
            "# 事实账本\n\n| ID | 稳定事实 | 发生章节 | 证据 | 涉及角色 | 状态与后续约束 |\n| --- | --- | --- | --- | --- | --- |\n| FACT-001 | 已发生的事实。 | chapter-011 | 正文证据 | CHAR-001 | 稳定；不得提前解释。 |\n",
            encoding="utf-8",
        )
        (self.workspace / "continuity/payoff-ledger.md").write_text(
            "# 伏笔账本\n\n| ID | 承诺/伏笔 | 来源 | 首现 | 目标窗口 | 当前状态 | 最近推进 | 风险与下次窗口 |\n| --- | --- | --- | --- | --- | --- | --- |\n| PAYOFF-001 | 未结承诺。 | 第一章正文 | chapter-001 | chapter-012 | pending | 第十一章推进 | 第十二章核验。 |\n",
            encoding="utf-8",
        )
        (self.workspace / "continuity/resource-ledger.md").write_text(
            "# 资源账本\n\n| ID | 资源 | 持有人/归属 | 可见性与状态 | 来源 | 使用窗口与禁止误用 |\n| --- | --- | --- | --- | --- | --- |\n| RESOURCE-001 | 封存物证。 | 大理寺 | 可复核 | chapter-011 | 不得单方拆封。 |\n",
            encoding="utf-8",
        )
        (self.workspace / "production/recovery.md").write_text("# 恢复\n", encoding="utf-8")
        (self.workspace / "production/quality-debt.md").write_text("# 质量债\n", encoding="utf-8")
        (self.workspace / "characters/character-roster.md").write_text(
            "# 角色\n\n| ID | 姓名/称呼 | 公开身份或功能 | 启用窗口 | 一眼识别锚点 | 档案 |\n| --- | --- | --- | --- | --- | --- |\n| CHAR-001 | 主角 | 调查者 | 开篇 | 纸角 | - |\n\n## 关系矩阵\n\n| 角色 A | 角色 B | 公开关系 | 隐秘绑定 | 当前方向 | 不可越过边界 |\n| --- | --- | --- | --- | --- | --- |\n| CHAR-001 | CHAR-001 | 自我关系 | 无 | 稳定 | 不得越界。 |\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def run_cli(self, *arguments: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *arguments],
            check=check,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    def test_migrate_render_index_context_checkpoint_and_validate(self) -> None:
        original_state = (self.workspace / "novel-state.yaml").read_bytes()
        preview = self.run_cli("migrate", str(self.workspace), "--dry-run")
        self.assertIn('"facts": 1', preview.stdout)
        self.assertFalse((self.workspace / "continuity/data").exists())

        migrated = self.run_cli("migrate", str(self.workspace))
        self.assertIn('"last_committed_chapter": "chapter_011"', migrated.stdout)
        self.assertTrue((self.workspace / "continuity/data/facts.yaml").is_file())
        self.assertTrue((self.workspace / "continuity/index.sqlite3").is_file())
        self.assertTrue((self.workspace / "continuity/legacy-markdown").is_dir())
        self.assertTrue((self.workspace / "continuity/data/checkpoints/checkpoint-011.yaml").is_file())

        facts = yaml.safe_load((self.workspace / "continuity/data/facts.yaml").read_text(encoding="utf-8"))
        self.assertEqual(facts[0]["introduced_in"], "chapter-011")
        self.assertFalse(any("012" in str(item) for item in facts))
        state = yaml.safe_load((self.workspace / "novel-state.yaml").read_text(encoding="utf-8"))
        self.assertEqual(state["schema_version"], 2)
        backups = list(self.workspace.glob("novel-state.yaml.bak.*"))
        self.assertEqual(1, len(backups))
        self.assertEqual(original_state, backups[0].read_bytes())
        self.assertEqual(state["continuity"]["structured_store"]["authority"], "yaml")
        self.assertIn("generated-from: continuity/data revision 1", (self.workspace / "continuity/fact-ledger.md").read_text(encoding="utf-8"))

        self.run_cli("validate", str(self.workspace))
        checked = subprocess.run([sys.executable, str(CHECKER), str(self.workspace)], check=False, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)

        indexed = self.run_cli("assemble-context", str(self.workspace), "--chapter", "12", "--characters", "CHAR-001")
        self.assertIn("SQLite candidates + YAML authority", indexed.stdout)
        (self.workspace / "continuity/index.sqlite3").unlink()
        fallback = self.run_cli("assemble-context", str(self.workspace), "--chapter", "12")
        self.assertIn("YAML direct fallback", fallback.stdout)
        self.run_cli("build-index", str(self.workspace))
        self.run_cli("checkpoint", str(self.workspace), "--chapter", "chapter-020", "--reason", "volume-end")
        self.assertTrue((self.workspace / "continuity/data/checkpoints/checkpoint-020.yaml").is_file())

    def test_structured_history_filters_onset_updates_and_disclosure_with_or_without_index(self) -> None:
        self.run_cli("migrate", str(self.workspace))
        data = self.workspace / "continuity/data/facts.yaml"
        facts = yaml.safe_load(data.read_text(encoding="utf-8"))
        facts.append(dict(facts[0], id="FACT-002", introduced_in="chapter-001", updated_in="chapter-011"))
        data.write_text(yaml.safe_dump(facts, allow_unicode=True), encoding="utf-8")
        self.run_cli("build-index", str(self.workspace))
        (self.workspace / "continuity/disclosures.yaml").write_text("FACT-001: {reader: 11}\n", encoding="utf-8")
        sys.path.insert(0, str(ROOT / "scripts"))
        import continuity_store
        self.assertFalse(continuity_store.knowledge(self.workspace, 11, "reader", "before")["facts"])
        after = continuity_store.knowledge(self.workspace, 11, "reader", "after")["facts"]
        self.assertEqual(["FACT-001"], [x["id"] for x in after])
        for indexed in (True, False):
            if not indexed:
                (self.workspace / "continuity/index.sqlite3").unlink()
            result = continuity_store.assemble_context(self.workspace, 11, set(), 9000)
            self.assertNotIn("FACT-001", result)
            self.assertNotIn("FACT-002", result)
            self.assertNotIn("第十一章推进", result)
            with self.assertRaisesRegex(ValueError, "unavailable"):
                continuity_store.assemble_context(self.workspace, 11, set(), 9000, ["FACT-002"])
            self.assertIn("FACT-001", continuity_store.assemble_context(self.workspace, 11, set(), 9000, after=True))

    def test_novel_context_keeps_plan_and_one_previous_tail_after_migration(self) -> None:
        (self.workspace / "novel-brief.md").write_text("# 简报\n调查与解谜。", encoding="utf-8")
        previous = self.workspace / "chapters/chapter-011"
        previous.mkdir()
        (previous / "draft-humanized.md").write_text("OLD_PREFIX" + "旧" * 4000 + "ACCEPTED_TAIL", encoding="utf-8")
        (previous / "draft.md").write_text("DO_NOT_DUPLICATE_RAW_DRAFT", encoding="utf-8")
        (self.workspace / "writing-style.md").write_text("STYLE-01：对白不代替行动。", encoding="utf-8")
        self.run_cli("migrate", str(self.workspace))
        cmd = [sys.executable, str(ROOT / "scripts/novelctl.py"), "context", str(self.workspace), "--chapter", "12"]
        result = subprocess.run(cmd + ["--max-chars", "9000"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(0, result.returncode, result.stderr)
        for required in ("未验收第十二章", "ACCEPTED_TAIL", "STYLE-01", "FACT-001"):
            self.assertIn(required, result.stdout)
        self.assertNotIn("DO_NOT_DUPLICATE_RAW_DRAFT", result.stdout)
        self.assertNotIn("OLD_PREFIX", result.stdout)
        self.assertLessEqual(len(result.stdout), 9000)
        rejected = subprocess.run(cmd + ["--max-chars", "1000"], capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(0, rejected.returncode)
        self.assertIn("required source", rejected.stderr)

    def test_validate_rejects_duplicate_ids_and_future_fact(self) -> None:
        self.run_cli("migrate", str(self.workspace))
        facts_path = self.workspace / "continuity/data/facts.yaml"
        facts = yaml.safe_load(facts_path.read_text(encoding="utf-8"))
        duplicate = dict(facts[0])
        duplicate["introduced_in"] = "chapter-012"
        facts.append(duplicate)
        facts_path.write_text(yaml.safe_dump(facts, allow_unicode=True, sort_keys=False), encoding="utf-8")
        result = self.run_cli("validate", str(self.workspace), check=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn("duplicate id FACT-001", result.stdout)
        self.assertIn("beyond last committed chapter", result.stdout)

    def test_markdown_volume_checkpoint_uses_current_sources_without_migration(self) -> None:
        args = ("checkpoint", str(self.workspace), "--chapter", "11", "--reason", "volume-end")
        path = Path(json.loads(self.run_cli(*args).stdout)["checkpoint"])
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.assertEqual("markdown", payload["authority"])
        self.assertIn("PAYOFF-001", payload["snapshot"]["continuity/payoff-ledger.md"])
        self.assertFalse((self.workspace / "continuity/data").exists())
        self.assertEqual(str(path), json.loads(self.run_cli(*args).stdout)["checkpoint"])
        missing = self.run_cli(*args, "--chapter", "chapter-012", check=False)
        self.assertNotEqual(0, missing.returncode)
        self.assertIn("last committed chapter", missing.stderr)

    def test_new_workspace_payoff_template_recalls_due_but_not_already_paid_off(self) -> None:
        book = self.workspace / "new"
        init = [sys.executable, str(ROOT / "scripts/novelctl.py"), "init", str(book), "--title", "新书"]
        subprocess.run(init, check=True, capture_output=True)
        ledger = book / "continuity/payoff-ledger.md"
        with ledger.open("a", encoding="utf-8") as handle:
            handle.write("| P-01 | 补纸 | 第一章残根 | chapter-001 | 第2章 | advanced | 找到同纹纸 | 对照 |\n")
            handle.write("| P-02 | 印记 | 第一章封条 | chapter-001 | 第2章 | paid_off | 已核实 | 无 |\n")
        sys.path.insert(0, str(ROOT / "scripts"))
        import continuity_store
        rows = continuity_store.required_markdown_rows(book, 2, [])
        self.assertEqual(1, len(rows))
        self.assertIn("P-01", rows[0][1])
        self.assertEqual("paid_off", continuity_store.migrate_payoffs(ledger)[1]["status"])
        ledger.write_text("| ID | 状态与证据 |\n| --- | --- |\n| P-01 | 找到同纹纸 |\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "migration needs columns.*当前状态"):
            continuity_store.migrate_payoffs(ledger)

    def test_due_payoff_and_required_resource_survive_crowded_budget(self) -> None:
        fact_path = self.workspace / "continuity/fact-ledger.md"
        with fact_path.open("a", encoding="utf-8") as handle:
            for i in range(2, 162):
                handle.write(f"| FACT-{i:03d} | 旧案现场的普通物件{i}。 | chapter-001 | 案簿 | CHAR-001 | 稳定；证物已经收存。 |\n")
        payoff = self.workspace / "continuity/payoff-ledger.md"
        payoff.write_text(payoff.read_text(encoding="utf-8").replace("chapter-012", "第12–14章"), encoding="utf-8")
        self.run_cli("migrate", str(self.workspace))
        args = ("assemble-context", str(self.workspace), "--chapter", "12", "--max-chars", "2000",
                "--characters", "CHAR-001", "--require-id", "RESOURCE-001")
        indexed = self.run_cli(*args).stdout
        (self.workspace / "continuity/index.sqlite3").unlink()
        direct = self.run_cli(*args).stdout
        for result in (indexed, direct):
            self.assertLessEqual(len(result), 2000)
            self.assertIn("不得单方拆封", result)
            self.assertIn("到期伏笔 `PAYOFF-001`", result)
            self.assertIn("角色 `CHAR-001`", result)
            self.assertNotIn("FACT-161", result)
        missing = self.run_cli(*args, "--require-id", "RESOURCE-100", check=False)
        self.assertNotEqual(0, missing.returncode)
        self.assertIn("RESOURCE-100", missing.stderr)
        payoff_yaml = self.workspace / "continuity/data/payoffs.yaml"
        payoffs = yaml.safe_load(payoff_yaml.read_text(encoding="utf-8"))
        payoffs[0]["risks_next_window"] = "关键证据" * 300
        payoff_yaml.write_text(yaml.safe_dump(payoffs, allow_unicode=True), encoding="utf-8")
        rejected = self.run_cli(*args, "--max-chars", "1000", check=False)
        self.assertNotEqual(0, rejected.returncode)
        self.assertIn("required continuity ID", rejected.stderr)

    def test_legacy_context_selects_due_row_and_preserves_existing_output_on_failure(self) -> None:
        (self.workspace / "novel-brief.md").write_text("查清失踪案。", encoding="utf-8")
        previous = self.workspace / "chapters/chapter-011"
        previous.mkdir()
        (previous / "draft.md").write_text("证物仍在衙门。", encoding="utf-8")
        with (self.workspace / "continuity/fact-ledger.md").open("a", encoding="utf-8") as handle:
            handle.write("旧事实占用预算。" * 500)
        args = [sys.executable, str(ROOT / "scripts/novelctl.py"), "context", str(self.workspace), "--chapter", "12",
                "--require-id", "RESOURCE-001", "--max-chars", "1000", "--output", "context.md"]
        result = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(0, result.returncode, result.stderr)
        out = self.workspace / "context.md"
        expected = out.read_text(encoding="utf-8")
        self.assertLessEqual(len(expected), 1000)
        self.assertIn("不得单方拆封", expected)
        self.assertIn("第十二章核验", expected)
        self.assertNotIn("旧事实占用预算", expected)
        failed = subprocess.run(args + ["--require-id", "FACT-00"], capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(0, failed.returncode)
        self.assertEqual(expected, out.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
