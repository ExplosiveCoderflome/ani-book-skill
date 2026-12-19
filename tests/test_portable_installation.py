"""Exercise the distributed artifact from two independent installations."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from xml.etree import ElementTree

import yaml


ROOT = Path(__file__).resolve().parents[1]
NAME = "produce-long-form-novel"


class PortableInstallationTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="ani skill ")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.project = self.root / "作者 项目"
        self.project.mkdir()
        self.env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        for var in ("CODEX_HOME", "PYTHONPATH", "CLAUDE_PROJECT_DIR", "GEMINI_CLI_HOME"):
            self.env.pop(var, None)
        self.archive = self.root / "技能.zip"
        self.run_script(ROOT / "scripts/sync_skill_mirror.py", "package", ROOT, self.archive)
        self.first = self.install(".agents")
        self.second = self.install(".claude", skip_ui=True)
        self.book = self.project / "novels/旧 书"

    def run_script(self, script: Path, *args, success=True):
        result = subprocess.run([sys.executable, str(script), *map(str, args)], cwd=self.project,
                                env=self.env, encoding="utf-8", capture_output=True)
        if not success:
            self.assertNotEqual(0, result.returncode, result.stdout)
            return result.stderr
        self.assertEqual(0, result.returncode, result.stderr)
        return json.loads(result.stdout)

    def install(self, parent: str, skip_ui=False) -> Path:
        base = self.project / parent / "skills"
        with zipfile.ZipFile(self.archive) as package:
            for name in package.namelist():
                self.assertTrue(name.startswith(NAME + "/"))
                self.assertNotIn("..", Path(name).parts)
                if not (skip_ui and name.startswith(NAME + "/agents/")):
                    package.extract(name, base)
        return base / NAME

    def test_distribution_is_complete_and_reproducible(self) -> None:
        original = self.archive.read_bytes()
        self.run_script(ROOT / "scripts/sync_skill_mirror.py", "package", ROOT, self.archive)
        self.assertEqual(original, self.archive.read_bytes())
        self.assertFalse((self.second / "agents").exists())
        self.assertTrue((self.first / "agents/openai.yaml").is_file())
        self.assertEqual({"SKILL.md", "scripts", "requirements.txt", "assets", "references", "LICENSE", "NOTICE"},
                         {p.name for p in self.second.iterdir()})
        self.assertFalse((self.second / "assets/workflow-hero.png").exists())
        skill = (self.second / "SKILL.md").read_text(encoding="utf-8")
        header, body = skill.split("---\n", 2)[1:]
        metadata = yaml.safe_load(header)
        self.assertEqual(self.second.name, metadata["name"])
        self.assertTrue(0 < len(metadata["description"]) <= 1024)
        for path in [self.second / "SKILL.md", *self.second.glob("references/*.md")]:
            for link in re.findall(r"\]\(([^) #]+)(?:#[^)]*)?\)", path.read_text(encoding="utf-8")):
                if "://" not in link:
                    self.assertTrue((path.parent / link).is_file(), (path, link))
        for script in re.findall(r"scripts/[a-z_]+\.py", body):
            self.assertTrue((self.second / script).is_file(), script)

    def test_resume_in_second_installation_and_return_for_delivery(self) -> None:
        def cli(command, *args, success=True):
            return self.run_script(active / "scripts/novelctl.py", command, self.book, *args, success=success)

        def step(name, target, path, text, *options):
            flags = ("--step", name, "--target", target, "--artifact", path)
            cli("start-step", *flags)
            output = self.book / path
            output.parent.mkdir(parents=True, exist_ok=True)
            if name == "context_package":
                cli("context", "--chapter", int(target.split("_")[1]), "--output", path)
            else:
                output.write_text(text, encoding="utf-8")
            cli("finish-step", *flags, "--measurement", "unavailable",
                "--reason", "runtime_usage_not_exposed", *options)

        active = self.first
        cli("init", "--title", "旧书", "--idea", "书里夹着明天的船票。", "--mode", "auto")
        cli("set-opening-choices", "--channel", "泛读者", "--publication-format", "单行本",
            "--primary-reader-reward", "解谜", "--delegated")
        state_file = self.book / "novel-state.yaml"
        initial = yaml.safe_load(state_file.read_bytes())
        for key, item in initial["artifacts"].items():
            names = {"volume_01_skeleton": "volume_skeleton", "volume_01_beat_sheet": "beat_sheet"}
            step(names.get(key, key), key, item["path"], "找到船票的主人。")
        cli("set-ending", "--chapter", 2)
        cli("approve", "--target", "chapter_range", "--range-start", 1, "--range-end", 2)
        for number, text in enumerate(("他翻出一张明天的船票。", "她拿着票登上渡轮。"), 1):
            target = f"chapter_{number:03d}"
            folder = f"chapters/chapter-{number:03d}/"
            if number == 2:
                active = self.second
                before = state_file.read_bytes()
                self.assertTrue(cli("validate")["valid"])
                cli("status")
                self.assertEqual("chapter_002_plan", cli("next")["target"])
                self.assertEqual(before, state_file.read_bytes())
                self.assertIn("declared ending", cli("context", "--chapter", 3, success=False))
            step("chapter_plan", target, folder + "plan.md", "查验船票。")
            step("context_package", target, folder + "context.md", "")
            if number == 2:
                context = (self.book / folder / "context.md").read_text(encoding="utf-8")
                self.assertIn("他翻出一张明天的船票。", context)
                self.assertNotIn("未验收的初稿", context)
            step("chapter_draft", target, folder + "draft.md", "未验收的初稿")
            step("humanization_revision", target, folder + "draft-humanized.md", text)
            step("chapter_review", target, folder + "review.md", "核对通过。", "--review-decision", "accepted")
            step("continuity_update", target, folder + "delta.md", "已核对事实。")
        active = self.first
        self.assertEqual("review_book", cli("next")["type"])
        check = cli("finish-book", "--check")
        (self.book / check["review"]).write_text(check["review_marker"] + "\n船票已归还。", encoding="utf-8")
        receipt = cli("finish-book", "--reviewed-version", check["version"])
        prose = (self.book / receipt["path"]).read_text(encoding="utf-8-sig")
        self.assertLess(prose.index("他翻出"), prose.index("她拿着"))
        self.assertNotIn("未验收的初稿", prose)
        self.assertEqual("book_complete", cli("next")["type"])
        active = self.second
        epub = cli("export-epub")
        self.assertEqual(receipt["version"], epub["version"])
        self.assertEqual(epub, cli("export-epub"))
        path = Path(epub["path"])
        with zipfile.ZipFile(path) as archive:
            self.assertEqual("mimetype", archive.namelist()[0])
            self.assertEqual(zipfile.ZIP_STORED, archive.infolist()[0].compress_type)
            self.assertEqual(b"application/epub+zip", archive.read("mimetype"))
            for name in archive.namelist()[1:]:
                ElementTree.fromstring(archive.read(name))
            self.assertIn(receipt["version"], archive.read("EPUB/book.opf").decode())
            self.assertIn("chapter-002.xhtml", archive.read("EPUB/nav.xhtml").decode())
            self.assertIn("他翻出", archive.read("EPUB/chapter-001.xhtml").decode())
            self.assertNotIn("未验收的初稿", archive.read("EPUB/chapter-001.xhtml").decode())
        path.write_bytes(b"edited")
        self.assertIn("preserve", cli("export-epub", success=False))
        self.assertEqual(b"edited", path.read_bytes())
        (self.book / receipt["path"]).write_bytes(b"edited")
        self.assertIn("finish-book receipt", cli("export-epub", success=False))
        for directory in (self.first, self.second):
            self.assertFalse((directory / "novels").exists())
