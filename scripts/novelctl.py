#!/usr/bin/env python3
"""Deterministic controller for local novel workspaces."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import yaml

import asset_graph
import analysis_reference
import book_completion
import continuity_store
import manuscript_tools
import story_review
import token_usage
from manuscript_text import length_metric


SCHEMA_VERSION = 3
SUPPORTED_READ_VERSIONS = {1, 2, 3}
ARTIFACT_STATUSES = {"missing", "in_progress", "ready", "stale", "blocked"}
DIRECTOR_MODES = {"milestone_approval", "auto"}
DIRECTOR_STATUSES = {"idle", "running", "waiting_approval", "blocked", "completed"}
APPROVALS = {"required", "approved", "delegated", "not_required"}
MILESTONE_STEPS = {"novel_brief", "story_bible", "volume_strategy"}
CHAPTER_STEPS = {
    "chapter_plan",
    "context_package",
    "chapter_draft",
    "humanization_revision",
    "chapter_review",
    "chapter_repair",
    "continuity_update",
}
STEP_ORDER = {
    "fanfic_handoff": 5,
    "novel_brief": 10,
    "story_bible": 20,
    "world_bible": 30,
    "character_roster": 31,
    "volume_strategy": 40,
    "volume_skeleton": 50,
    "beat_sheet": 60,
    "chapter_plan": 70,
    "context_package": 80,
    "chapter_draft": 90,
    "humanization_revision": 100,
    "chapter_review": 110,
    "chapter_repair": 120,
    "continuity_update": 130,
}
CHAPTER_TARGET = re.compile(r"^chapter[_-](\d+)$")
SAFE_NAME = re.compile(r"^[a-z][a-z0-9_.-]{1,63}$")


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def configure_utf8_output() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def safe_relative_path(value: str) -> str:
    path = Path(value)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("artifact path must be workspace-relative and cannot contain '..'")
    normalized = path.as_posix().strip("/")
    if not normalized:
        raise ValueError("artifact path cannot be empty")
    return normalized


def state_path(workspace: Path) -> Path:
    return workspace / "novel-state.yaml"


def read_state(workspace: Path) -> dict[str, Any]:
    path = state_path(workspace)
    if not path.is_file():
        raise ValueError(f"missing state file: {path}")
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError("novel-state.yaml must contain a mapping")
    version = loaded.get("schema_version")
    if version not in SUPPORTED_READ_VERSIONS:
        raise ValueError(f"unsupported schema_version: {version}")
    ending = loaded.get("novel", {}).get("final_chapter")
    if ending is not None and (type(ending) is not int or ending < 1):
        raise ValueError("novel.final_chapter must be a positive integer")
    novel = loaded.get("novel", {})
    if novel.get("language", "zh") not in ("zh", "en"):
        raise ValueError("novel.language must be zh or en")
    metric, _, _ = length_metric(novel)
    for key in ("minimum_body_han", "minimum_body_words"):
        minimum = novel.get(key)
        if minimum is not None and (type(minimum) is not int or minimum < 1):
            raise ValueError(f"novel.{key} must be a positive integer")
        if minimum is not None and key != f"minimum_{metric}":
            raise ValueError(f"novel.{key} conflicts with the manuscript language")
    if loaded.get("novel", {}).get("completion") and not book_completion.current(workspace, loaded):
        loaded["novel"].pop("completion")
        if loaded["director"].get("status") == "completed":
            loaded["director"]["status"] = "idle"
            loaded["novel"]["current_stage"] = "book_review"
        loaded["next_action"] = decide_next(loaded)
    return loaded


def require_v3(state: dict[str, Any]) -> None:
    if state.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("write operations require schema v3; run novelctl.py migrate first")


def atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, path)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)


def atomic_write_state(workspace: Path, state: dict[str, Any]) -> None:
    rendered = yaml.safe_dump(state, allow_unicode=True, sort_keys=False, width=120)
    atomic_write_text(state_path(workspace), rendered)
    refresh_recovery(workspace, state)


def recovery_snapshot(state: dict[str, Any]) -> str:
    artifacts = state.get("artifacts", {})
    director = state.get("director", {})
    action = decide_next(state)
    protected = [key for key, item in artifacts.items() if isinstance(item, dict) and item.get("protected")]
    stale = [key for key, item in artifacts.items() if isinstance(item, dict) and item.get("status") == "stale"]
    return "\n".join([
        "<!-- novelctl:recovery:start -->", "## 当前状态（由 novel-state.yaml 生成）", "",
        f"- 连续性已提交至：{state.get('continuity', {}).get('last_committed_chapter') or '无'}",
        f"- 当前步骤：{director.get('current_step') or '无'}",
        f"- 当前阻断：{director.get('stop_reason') or '无'}",
        f"- 受保护资产：{', '.join(protected) or '无'}",
        f"- stale 资产：{', '.join(stale) or '无'}",
        f"- 下一步：{action['type']} / {action['target']}；{action['reason']}",
        "<!-- novelctl:recovery:end -->",
    ])


def refresh_recovery(workspace: Path, state: dict[str, Any]) -> None:
    path = workspace / "production/recovery.md"
    existing = path.read_text(encoding="utf-8") if path.is_file() else ""
    snapshot = recovery_snapshot(state)
    pattern = r"<!-- novelctl:recovery:start -->.*?<!-- novelctl:recovery:end -->"
    if re.search(pattern, existing, re.S):
        rendered = re.sub(pattern, lambda _: snapshot, existing, count=1, flags=re.S)
    else:
        template = Path(__file__).resolve().parents[1] / "assets/workspace-template/production/recovery.md"
        notes = "" if existing.strip() == template.read_text(encoding="utf-8").strip() else existing.strip()
        rendered = "# 生产恢复记录\n\n" + snapshot + "\n"
        if notes:
            rendered += "\n## 保留的人工记录（历史信息，以当前状态为准）\n\n" + notes + "\n"
    atomic_write_text(path, rendered)


def pending_confirmation(path: Path) -> bool:
    if not path.is_file():
        return False
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith(("#", "|")) or re.match(r"^>\s*status\b", line, re.I):
            field = line.rstrip("|").split("|")[-1] if line.startswith("|") else line
            if re.search(r"\b(?:pending confirmation|awaiting approval|pending approval|awaiting confirmation)\b", field, re.I):
                return True
        if "待确认" in line and (line.startswith("#") or line.startswith("> 状态") or
                                  (line.startswith("|") and "待确认" in line.rstrip("|").split("|")[-1])):
            return True
    return False


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def artifact_location(workspace: Path, artifact: dict[str, Any]) -> Path:
    relative = safe_relative_path(str(artifact.get("path", "")))
    return workspace / relative


def chapter_number(value: str | None) -> int | None:
    if not value:
        return None
    match = CHAPTER_TARGET.fullmatch(value)
    return int(match.group(1)) if match else None


def chapter_target(number: int) -> str:
    return f"chapter_{number:03d}"


def artifact_key(step: str, target: str) -> str:
    if step in CHAPTER_STEPS:
        number = chapter_number(target)
        if number is None:
            raise ValueError(f"{step} requires target chapter_NNN")
        suffix = {
            "chapter_plan": "plan",
            "context_package": "context",
            "chapter_draft": "draft",
            "humanization_revision": "humanized",
            "chapter_review": "review",
            "chapter_repair": "repair",
            "continuity_update": "delta",
        }[step]
        return f"chapter_{number:03d}_{suffix}"
    return target if target else step


def step_from_key(key: str) -> str:
    if re.match(r"^chapter_\d+_plan$", key):
        return "chapter_plan"
    if re.match(r"^chapter_\d+_(context|context_package)$", key):
        return "context_package"
    if re.match(r"^chapter_\d+_draft$", key):
        return "chapter_draft"
    if re.match(r"^chapter_\d+_(humanized|humanized_draft)$", key):
        return "humanization_revision"
    if re.match(r"^chapter_\d+_review$", key):
        return "chapter_review"
    if re.match(r"^chapter_\d+_repair$", key):
        return "chapter_repair"
    if re.match(r"^chapter_\d+_delta$", key):
        return "continuity_update"
    if key.startswith("volume_") and key.endswith("_skeleton"):
        return "volume_skeleton"
    if key.startswith("volume_") and key.endswith("_beat_sheet"):
        return "beat_sheet"
    return key


def infer_dependencies(key: str, artifacts: dict[str, Any]) -> list[str]:
    direct: list[str] = []
    if key == "story_bible":
        direct = ["novel_brief"]
    elif key in {"world_bible", "character_roster", "character_profiles"}:
        direct = ["novel_brief", "story_bible"]
    elif key == "volume_strategy":
        direct = ["novel_brief", "story_bible", "world_bible", "character_roster"]
    elif re.fullmatch(r"volume_\d+_skeleton", key):
        direct = ["volume_strategy"]
    elif re.fullmatch(r"volume_\d+_beat_sheet", key):
        direct = [key.replace("_beat_sheet", "_skeleton")]
    else:
        match = re.fullmatch(r"chapter_(\d+)_(plan|context|context_package|draft|humanized|humanized_draft|review|repair|delta)", key)
        if match:
            number, kind = int(match[1]), match[2]
            prefix = f"chapter_{number:03d}"
            if kind == "plan":
                existing = artifacts.get(key, {})
                volume = existing.get("volume")
                windows = [item for item in existing.get("depends_on", []) if re.fullmatch(r"volume_\d+_beat_sheet", item)]
                if volume is not None:
                    direct = [f"volume_{int(volume):02d}_beat_sheet"]
                elif len(windows) == 1:
                    direct = windows
                else:
                    available = [item for item in artifacts if re.fullmatch(r"volume_\d+_beat_sheet", item)]
                    if len(available) > 1:
                        raise ValueError("chapter volume is ambiguous; supply --volume or an explicit beat-sheet dependency")
                    direct = available or ["volume_01_beat_sheet"]
            elif kind in {"context", "context_package"}:
                direct = [f"{prefix}_plan"]
            elif kind == "draft":
                direct = [f"{prefix}_plan", f"{prefix}_context"]
            elif kind in {"humanized", "humanized_draft"}:
                direct = [f"{prefix}_draft"]
            elif kind == "review":
                humanized = f"{prefix}_humanized"
                direct = [f"{prefix}_plan", f"{prefix}_context", humanized if humanized in artifacts else f"{prefix}_draft"]
            elif kind == "repair":
                direct = [f"{prefix}_review"]
            else:
                direct = [f"{prefix}_review"]
            if kind in {"context", "context_package", "review"} and "writing_style" in artifacts:
                direct.append("writing_style")
    return direct


def approval_for(step: str, mode: str, existing_ready: bool = False) -> str:
    if existing_ready:
        return "approved"
    if mode == "auto" and step in MILESTONE_STEPS:
        return "delegated"
    if step in MILESTONE_STEPS:
        return "required"
    return "not_required"


def initial_artifacts(mode: str, novel_mode: str = "original") -> dict[str, Any]:
    definitions = [
        ("novel_brief", "novel-brief.md", ["fanfic_handoff"] if novel_mode == "fanfic" else []),
        ("story_bible", "story-bible.md", ["novel_brief"]),
        ("world_bible", "world-bible.md", ["novel_brief", "story_bible"]),
        ("character_roster", "characters/character-roster.md", ["novel_brief", "story_bible"]),
        ("volume_strategy", "volumes/volume-strategy.md", ["novel_brief", "story_bible", "world_bible", "character_roster"]),
        ("volume_01_skeleton", "volumes/volume-01.md", ["volume_strategy"]),
        ("volume_01_beat_sheet", "volumes/volume-01-beat-sheet.md", ["volume_01_skeleton"]),
    ]
    if novel_mode == "fanfic":
        definitions.insert(0, ("fanfic_handoff", "fanfic-handoff.md", []))
    result: dict[str, Any] = {}
    for key, path, dependencies in definitions:
        step = step_from_key(key)
        result[key] = {
            "path": path,
            "status": "missing",
            "source": "ai_generated",
            "protected": False,
            "depends_on": dependencies,
            "sha256": None,
            "approval": approval_for(step, mode),
            "updated_at": None,
        }
    return result


def make_next(action_type: str, target: str, reason: str, requires_approval: bool = False) -> dict[str, Any]:
    return {
        "type": action_type,
        "target": target,
        "reason": reason,
        "requires_approval": requires_approval,
    }


def opening_choices_ready(state: dict[str, Any]) -> bool:
    choices = state.get("opening_choices")
    if not isinstance(choices, dict):
        return False
    if choices.get("status") == "legacy_migrated":
        return True
    return choices.get("status") in {"confirmed", "delegated"} and all(
        isinstance(choices.get(field), str) and choices[field].strip()
        for field in ("channel", "publication_format", "primary_reader_reward")
    )


def initial_state(title: str, mode: str, novel_mode: str = "original", source_analysis: dict[str, str] | None = None, fanfic_mode: str | None = None) -> dict[str, Any]:
    state = {
        "schema_version": SCHEMA_VERSION,
        "workspace": {"persistence_mode": "workspace", "promoted_from_preview": False},
        "novel": {"title": title, "mode": novel_mode, "current_stage": "fanfic_handoff" if novel_mode == "fanfic" else "novel_brief"},
        "opening_choices": {
            "status": "pending",
            "channel": None,
            "publication_format": None,
            "primary_reader_reward": None,
        },
        "director": {
            "mode": mode,
            "status": "idle",
            "run_id": None,
            "current_step": None,
            "current_target": None,
            "requested_range": None,
            "stop_reason": None,
        },
        "artifacts": initial_artifacts(mode, novel_mode),
        "continuity": {
            "baseline_chapter": None,
            "last_committed_chapter": None,
            "recovery_path": "production/recovery.md",
            "quality_debt_open_count": 0,
        },
        "usage": {
            "ledger_path": "production/token-usage.jsonl",
            "summary_path": "production/token-summary.json",
            "exact_tokens": 0,
            "estimated_tokens": 0,
            "unavailable_events": 0,
        },
        "next_action": make_next("collect_opening_choices", "opening_choices", "开书前需确认频道、发布形态和主要阅读回报", True),
    }
    if novel_mode == "fanfic":
        state["novel"]["fanfic_mode"] = fanfic_mode
        state["source_analysis"] = source_analysis
        state.pop("opening_choices")
        state["next_action"] = decide_next(state)
    return state


def ordered_artifacts(state: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    artifacts = state.get("artifacts", {})
    if not isinstance(artifacts, dict):
        return []
    return sorted(
        ((key, value) for key, value in artifacts.items() if isinstance(value, dict)),
        key=lambda item: (STEP_ORDER.get(step_from_key(item[0]), 999), item[0]),
    )


def request_chapter_range() -> dict[str, Any]:
    return make_next("request_chapter_range", "chapter_range", "已完成授权章节范围，需要用户指定下一范围", True)


def pending_committed_delta(state: dict[str, Any], last: int) -> int | None:
    chapters = (int(match[1]) for key, item in state.get("artifacts", {}).items()
                if isinstance(item, dict) and item.get("status") != "ready"
                and (match := re.fullmatch(r"chapter_(\d+)_delta", key)))
    return min((number for number in chapters if number <= last), default=None)


def review_followup(artifacts: dict, number: int) -> dict[str, Any] | None:
    prefix = chapter_target(number)
    key = f"{prefix}_review"
    review = artifacts[key]
    decision = review.get("review_decision")
    if decision == "accepted":
        return None
    if decision == "stop_for_replan":
        return make_next("resolve_blocker", key, f"第 {number} 章需要批准重规划并重新审校", True)
    if decision != "repair_required":
        return make_next("record_review_decision", key, f"第 {number} 章审校尚未给出验收结论")
    repair_key = f"{prefix}_repair"
    repair = artifacts.get(repair_key, {})
    if repair.get("status") == "ready" and repair_key not in review.get("review_inputs", {}):
        return make_next("review_repaired_chapter", key, f"第 {number} 章修复后需重新验收")
    if repair.get("repair_attempts", 0) >= 2:
        return make_next("resolve_blocker", key, f"第 {number} 章两轮修复仍未通过，需要重新规划", True)
    if repair.get("protected") and not repair.get("overwrite_approved"):
        return make_next("approve_milestone", repair_key, f"第 {number} 章定稿修订需要覆盖授权", True)
    return make_next("produce_artifact", repair_key, f"第 {number} 章审校要求修复")


def next_chapter_action(state: dict[str, Any]) -> dict[str, Any]:
    artifacts = state.get("artifacts", {})
    last = state.get("continuity", {}).get("last_committed_chapter") if isinstance(state.get("continuity"), dict) else None
    number = (chapter_number(last) or 0) + 1
    if state.get("novel", {}).get("final_chapter") == number - 1:
        if state["novel"].get("completion"):
            return make_next("book_complete", state["novel"]["completion"]["path"], "全书已验收并导出")
        return make_next("review_book", "book_review", "终章已提交，核对全书收束并导出完整正文")
    requested = state.get("director", {}).get("requested_range") if isinstance(state.get("director"), dict) else None
    if requested and not requested["start"] <= number <= requested["end"]:
        return request_chapter_range()
    prefix = f"chapter_{number:03d}"
    chain = (
        (f"{prefix}_plan", "chapter_plan"),
        (f"{prefix}_context", "context_package"),
        (f"{prefix}_draft", "chapter_draft"),
        (f"{prefix}_humanized", "humanization_revision"),
        (f"{prefix}_review", "chapter_review"),
    )
    for key, step in chain:
        if key not in artifacts:
            if step == "chapter_draft" and f"manuscript_{number:03d}" in artifacts:
                return make_next("adopt_draft", key, "用 start-step --from-import 取用本章作者稿，保留原稿并继续审校")
            return make_next("produce_artifact", key, f"第 {number} 章下一生产步骤：{step}")
    action = review_followup(artifacts, number)
    if action:
        return action
    if f"{prefix}_delta" not in artifacts:
        return make_next("produce_artifact", f"{prefix}_delta", f"第 {number} 章可提交连续性差分")
    return make_next("resume_step", f"{prefix}_delta", f"第 {number} 章连续性尚未完成提交")


def decide_next(state: dict[str, Any]) -> dict[str, Any]:
    director = state.get("director", {}) if isinstance(state.get("director"), dict) else {}
    last = chapter_number(state.get("continuity", {}).get("last_committed_chapter")) or 0
    final_chapter = state.get("novel", {}).get("final_chapter")
    if director.get("status") == "blocked":
        return make_next("resolve_blocker", str(director.get("current_target") or "director"),
                         str(director.get("stop_reason") or "流程阻断尚未解除"), True)
    if director.get("status") == "waiting_approval":
        current = str(director.get("current_target") or "milestone")
        if current != "chapter_range" or director.get("stop_reason") != "requested_range_completed":
            return make_next("approve_milestone", current, "当前里程碑需要用户批准", True)
        if final_chapter != last:
            return request_chapter_range()
    if state.get("novel", {}).get("mode") != "fanfic" and not opening_choices_ready(state):
        return make_next("collect_opening_choices", "opening_choices", "开书前需确认频道、发布形态和主要阅读回报", True)
    pending = pending_committed_delta(state, last)
    requested = director.get("requested_range")
    if pending and requested and not requested["start"] <= pending <= requested["end"]:
        return make_next("request_chapter_range", "chapter_range", f"第 {pending} 章连续性待重新提交，需要批准该章范围", True)
    for desired, action in (("in_progress", "resume_step"), ("blocked", "resolve_blocker"), ("stale", "refresh_artifact"), ("missing", "produce_artifact")):
        for key, artifact in ordered_artifacts(state):
            if artifact.get("status") == desired:
                chapter = re.fullmatch(r"chapter_(\d+)_.+", key)
                if chapter and final_chapter and int(chapter[1]) > final_chapter:
                    continue
                if chapter and pending and int(chapter[1]) > last:
                    continue
                if chapter and requested and not requested["start"] <= int(chapter[1]) <= requested["end"]:
                    continue
                if chapter and step_from_key(key) == "continuity_update":
                    number = int(chapter[1])
                    review = state["artifacts"].get(f"{chapter_target(number)}_review", {})
                    if review.get("status") == "ready":
                        followup = review_followup(state["artifacts"], number)
                        if followup:
                            return followup
                return make_next(action, key, f"首个 {desired} 产物：{key}", desired == "blocked")
    return next_chapter_action(state)


def ensure_workspace_directories(workspace: Path) -> None:
    for relative in (
        "characters/profiles",
        "volumes",
        "chapters",
        "context-packages",
        "continuity/chapter-deltas",
        "production",
        "exports",
    ):
        (workspace / relative).mkdir(parents=True, exist_ok=True)


def command_init(args: argparse.Namespace) -> int:
    workspace = args.workspace.resolve()
    if args.idea is not None and not args.idea.strip():
        raise ValueError("--idea must contain the author's premise")
    source_analysis = None
    if args.novel_mode == "fanfic":
        if not all((args.source_analysis, args.fanfic_mode, args.read_scope, args.branch_chapter)):
            raise ValueError("fanfic init requires --source-analysis, --fanfic-mode, --read-scope, and --branch-chapter")
        source_path = Path(args.source_analysis).resolve()
        source_state_path = source_path / "analysis-state.yaml"
        if not source_state_path.is_file():
            raise ValueError(f"missing analysis state: {source_state_path}")
        source_state = yaml.safe_load(source_state_path.read_text(encoding="utf-8"))
        source = source_state.get("source", {}) if isinstance(source_state, dict) else {}
        fingerprint = source.get("fingerprint") if isinstance(source, dict) else None
        if not isinstance(fingerprint, str) or not fingerprint.strip():
            raise ValueError("analysis source fingerprint is missing")
        source_analysis = {"path": str(source_path), "fingerprint": fingerprint, "read_scope": args.read_scope, "branch_chapter": args.branch_chapter,
                           "source_snapshot": analysis_snapshot(source_path, source_state)}
    if workspace.exists() and any(workspace.iterdir()):
        raise ValueError(f"workspace is not empty: {workspace}")
    state = initial_state(args.title, args.mode, args.novel_mode, source_analysis, args.fanfic_mode)
    state["novel"]["language"] = args.language
    if args.idea is not None:
        state["novel"]["idea"] = args.idea
    initialize_workspace(workspace, state)
    print(json.dumps({"created": str(workspace), "schema_version": SCHEMA_VERSION, "mode": args.mode, "language": args.language}, ensure_ascii=False, indent=2))
    return 0


def initialize_workspace(workspace: Path, state: dict) -> None:
    workspace.mkdir(parents=True, exist_ok=True)
    ensure_workspace_directories(workspace)
    for name, headers in continuity_store.LEDGER_HEADERS.items():
        atomic_write_text(workspace / "continuity" / name, continuity_store.markdown_table(headers, []))
    template = Path(__file__).resolve().parents[1] / "assets" / "workspace-template" / "production"
    for name in ("recovery.md", "quality-debt.md"):
        shutil.copy2(template / name, workspace / "production" / name)
    (workspace / "production" / "token-usage.jsonl").touch(exist_ok=True)
    atomic_write_state(workspace, state)


def command_import(args: argparse.Namespace) -> int:
    workspace = args.workspace.resolve()
    if args.workspace.is_symlink() or workspace.exists():
        raise ValueError("import requires a new workspace path, use status to resume a completed import")
    report, pieces = manuscript_tools.scan(args.source, args.title, args.language, args.split)
    report["mode"] = args.mode
    report["version"] = manuscript_tools.version(report)
    if args.confirm is None:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    if args.confirm != report["version"]:
        raise ValueError("manuscript or options changed, preview the import again")
    state = initial_state(args.title, args.mode)
    state["novel"].update(language=args.language, imported_chapters=len(report["chapters"]))
    workspace.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=workspace.parent, prefix=".ani-import-") as stage:
        root = Path(stage) / "workspace"
        pieces["import_manifest"] = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        for key, content in pieces.items():
            relative = "imports/" + key + (".json" if key == "import_manifest" else ".md")
            atomic_write_text(root / relative, content)
            state["artifacts"][key] = {
                "path": relative, "status": "ready", "source": "user_edited", "protected": True,
                "depends_on": [], "sha256": file_sha256(root / relative), "approval": "not_required",
                "updated_at": now_utc(),
            }
        initialize_workspace(root, state)
        root.rename(workspace)
    print(json.dumps({"created": str(workspace), "chapters": len(report["chapters"]),
                      "manifest": "imports/import_manifest.json", "next_action": state["next_action"]},
                     ensure_ascii=False, indent=2))
    return 0


def command_edits(args: argparse.Namespace) -> int:
    report = manuscript_tools.edits(args.original, args.proposal, args.accept, args.confirm, args.output)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def migrate_artifacts(workspace: Path, state: dict[str, Any], mode: str) -> dict[str, Any]:
    artifacts = state.setdefault("artifacts", {})
    if not isinstance(artifacts, dict):
        raise ValueError("artifacts must be a mapping")
    for key, value in list(artifacts.items()):
        if not isinstance(value, dict):
            raise ValueError(f"artifact {key} must be a mapping")
        step = step_from_key(key)
        path = artifact_location(workspace, value)
        ready = value.get("status") == "ready"
        value.setdefault("depends_on", infer_dependencies(key, artifacts))
        value.setdefault("sha256", file_sha256(path) if path.is_file() else None)
        value.setdefault("approval", approval_for(step, mode, existing_ready=ready))
        value.setdefault("updated_at", None)
    return state


def command_migrate(args: argparse.Namespace) -> int:
    workspace = args.workspace.resolve()
    state = read_state(workspace)
    director_defaults = {"mode": args.mode, "status": "idle", "run_id": None, "current_step": None,
                         "current_target": None, "requested_range": None, "stop_reason": None}
    complete_v3 = (isinstance(state.get("director"), dict) and director_defaults.keys() <= state["director"].keys()
                   and isinstance(state.get("next_action"), dict)
                   and (state.get("novel", {}).get("mode") == "fanfic" or isinstance(state.get("opening_choices"), dict))
                   and all(isinstance(item, dict) and "approval" in item for item in state.get("artifacts", {}).values()))
    if state.get("schema_version") == SCHEMA_VERSION and complete_v3:
        print(json.dumps({"migrated": False, "reason": "already_v3"}, ensure_ascii=False, indent=2))
        return 0
    original = state_path(workspace)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup = original.with_name(f"novel-state.yaml.bak.{stamp}")
    if not args.dry_run:
        shutil.copy2(original, backup)
    mode = state.get("director", {}).get("mode", args.mode)
    state["schema_version"] = SCHEMA_VERSION
    state.setdefault("workspace", {"persistence_mode": "workspace", "promoted_from_preview": True})
    state.setdefault("novel", {"title": workspace.name, "mode": "original", "current_stage": "recovery"})
    director = state.setdefault("director", {})
    for key, value in director_defaults.items():
        director.setdefault(key, value)
    migrate_artifacts(workspace, state, mode)
    brief = state.get("artifacts", {}).get("novel_brief", {})
    state.setdefault(
        "opening_choices",
        {
            "status": "legacy_migrated" if isinstance(brief, dict) and brief.get("status") == "ready" else "pending",
            "channel": None,
            "publication_format": None,
            "primary_reader_reward": None,
        },
    )
    state.setdefault("continuity", {"baseline_chapter": None, "last_committed_chapter": None, "recovery_path": "production/recovery.md", "quality_debt_open_count": 0})
    state.setdefault("usage", {"ledger_path": "production/token-usage.jsonl", "summary_path": "production/token-summary.json", "exact_tokens": 0, "estimated_tokens": 0, "unavailable_events": 0})
    state["next_action"] = decide_next(state)
    if args.dry_run:
        print(yaml.safe_dump(state, allow_unicode=True, sort_keys=False, width=120), end="")
        return 0
    atomic_write_state(workspace, state)
    print(json.dumps({"migrated": True, "backup": str(backup), "schema_version": SCHEMA_VERSION}, ensure_ascii=False, indent=2))
    return 0


def validation_report(workspace: Path, state: dict[str, Any]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    try:
        validate_fanfic_source(state)
    except (ValueError, OSError, yaml.YAMLError) as exc:
        errors.append(str(exc))
    if (workspace / "continuity/disclosures.yaml").is_file():
        try:
            continuity_store.knowledge(workspace, 1, "author", "before")
        except (ValueError, OSError, yaml.YAMLError) as exc:
            errors.append(f"invalid disclosures: {exc}")
    if state.get("schema_version") not in SUPPORTED_READ_VERSIONS:
        errors.append("unsupported schema_version")
    if state.get("schema_version") == SCHEMA_VERSION:
        if state.get("novel", {}).get("mode") == "fanfic":
            source = state.get("source_analysis")
            if state.get("novel", {}).get("fanfic_mode") not in {"continue_from_breakpoint", "new_story_with_canon"}:
                errors.append("fanfic_mode is invalid")
            if not isinstance(source, dict) or not all(isinstance(source.get(key), str) and source[key].strip() for key in ("path", "fingerprint", "read_scope", "branch_chapter")):
                errors.append("source_analysis requires path, fingerprint, read_scope, and branch_chapter")
            if not isinstance(state.get("artifacts"), dict) or "fanfic_handoff" not in state["artifacts"]:
                errors.append("fanfic_handoff artifact is missing")
        else:
            choices = state.get("opening_choices")
            if not isinstance(choices, dict) or choices.get("status") not in {"pending", "confirmed", "delegated", "legacy_migrated"}:
                errors.append("opening_choices has invalid or missing status")
            elif choices.get("status") in {"confirmed", "delegated"} and not opening_choices_ready(state):
                errors.append("confirmed opening_choices requires three non-empty values")
    artifacts = state.get("artifacts")
    if not isinstance(artifacts, dict):
        errors.append("artifacts must be a mapping")
        return errors, warnings
    for key, artifact in artifacts.items():
        if not isinstance(artifact, dict):
            errors.append(f"artifact {key} must be a mapping")
            continue
        status = artifact.get("status")
        if status not in ARTIFACT_STATUSES:
            errors.append(f"artifact {key} has invalid status: {status}")
        try:
            path = artifact_location(workspace, artifact)
        except ValueError as exc:
            errors.append(f"artifact {key}: {exc}")
            continue
        if status == "ready" and not path.exists():
            errors.append(f"ready artifact is missing: {key} -> {path}")
        recorded = artifact.get("sha256")
        if recorded and path.is_file() and file_sha256(path) != recorded:
            errors.append(f"artifact content changed; run reconcile: {key}")
        for dependency in artifact.get("depends_on", []) or []:
            if dependency not in artifacts:
                errors.append(f"artifact {key} has unknown dependency: {dependency}")
            elif status == "ready" and artifacts[dependency].get("status") != "ready":
                warnings.append(f"ready artifact {key} depends on non-ready {dependency}")
        approval = artifact.get("approval")
        if step_from_key(key) == "chapter_review" and status == "ready" and artifact.get("review_decision") == "accepted":
            try:
                target = chapter_target(int(re.fullmatch(r"chapter_(\d+)_review", key)[1]))
                accepted_review_inputs(workspace, state, target)
            except (ValueError, OSError) as exc:
                errors.append(f"accepted review input invalid: {key}: {exc}")
        if status == "ready" and approval in {"approved", "delegated"} and step_from_key(key) in MILESTONE_STEPS and pending_confirmation(path):
            errors.append(f"confirmation conflict: {key} is approved but its document still has pending choices")
        if state.get("schema_version") == 3 and approval not in APPROVALS:
            errors.append(f"artifact {key} has invalid approval: {approval}")
    if state.get("schema_version") == SCHEMA_VERSION:
        pending = (chapter_number(state.get("continuity", {}).get("last_committed_chapter")) or 0) + 1
        context_key = f"{chapter_target(pending)}_context"
        if pending > 1 and artifacts.get(context_key, {}).get("status") == "ready":
            try:
                check_handoff(workspace, state, chapter_target(pending), "chapter_draft", start=False)
            except (ValueError, OSError) as exc:
                errors.append(f"{context_key}: {exc}")
    if state.get("schema_version") == SCHEMA_VERSION and state.get("next_action") != decide_next(state):
        errors.append("persisted next_action drifted from deterministic next action")
    if state.get("schema_version") == 3:
        director = state.get("director")
        if not isinstance(director, dict):
            errors.append("director must be a mapping")
        else:
            if director.get("mode") not in DIRECTOR_MODES:
                errors.append("director.mode is invalid")
            if director.get("status") not in DIRECTOR_STATUSES:
                errors.append("director.status is invalid")
        action = state.get("next_action")
        if not isinstance(action, dict) or not all(field in action for field in ("type", "target", "reason", "requires_approval")):
            errors.append("next_action must contain type, target, reason, and requires_approval")
    recovery = workspace / "production/recovery.md"
    if not recovery.is_file() or recovery_snapshot(state) not in recovery.read_text(encoding="utf-8"):
        warnings.append("recovery snapshot is missing or outdated; run reconcile")
    style = workspace / "writing-style.md"
    if style.is_file() and "writing_style" not in artifacts:
        warnings.append("writing-style.md is not tracked; run reconcile before chapter production")
    return errors, warnings


def command_validate(args: argparse.Namespace) -> int:
    workspace = args.workspace.resolve()
    state = read_state(workspace)
    errors, warnings = validation_report(workspace, state)
    result = {"valid": not errors, "schema_version": state.get("schema_version"), "errors": errors, "warnings": warnings}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


def command_status(args: argparse.Namespace) -> int:
    workspace = args.workspace.resolve()
    state = read_state(workspace)
    artifacts = state.get("artifacts", {})
    counts = {status: 0 for status in ARTIFACT_STATUSES}
    protected: list[str] = []
    for key, artifact in artifacts.items():
        if isinstance(artifact, dict):
            counts[artifact.get("status")] = counts.get(artifact.get("status"), 0) + 1
            if artifact.get("protected"):
                protected.append(key)
    cross_book_assets: dict[str, int] = {}
    if (workspace / "continuity" / "data").is_dir():
        try:
            links = continuity_store.load_store(workspace).get("asset_links", [])
            for link in links:
                if isinstance(link, dict):
                    status = str(link.get("status", "unknown"))
                    cross_book_assets[status] = cross_book_assets.get(status, 0) + 1
        except ValueError:
            cross_book_assets["invalid"] = 1
    result = {
        "title": state.get("novel", {}).get("title"),
        "idea": state.get("novel", {}).get("idea"),
        "language": state.get("novel", {}).get("language", "zh"),
        "final_chapter": state.get("novel", {}).get("final_chapter"),
        "schema_version": state.get("schema_version"),
        "director": state.get("director"),
        "artifact_counts": counts,
        "protected_artifacts": sorted(protected),
        "continuity": state.get("continuity"),
        "cross_book_assets": cross_book_assets,
        "usage": state.get("usage"),
        "next_action": decide_next(state),
    }
    if args.measure_length:
        require_v3(state)
        result["length"] = book_completion.length_progress(workspace, state)
    if args.format == "json":
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif result["language"] == "en":
        print(f"# {result['title']}\n")
        print("- Manuscript language: English")
        if result["idea"]:
            print(f"- Original premise: {result['idea']}")
        if result["final_chapter"]:
            print(f"- Planned ending: Chapter {result['final_chapter']}")
        if args.measure_length:
            print(f"- Accepted words: {result['length']['body_words']}")
            if result["length"]["minimum_body_words"]:
                print(f"- Words remaining: {result['length']['remaining_body_words']}")
        print(f"- Schema: {result['schema_version']}")
        print(f"- Status: {(result['director'] or {}).get('status', 'legacy')}")
        print(f"- Last committed chapter: {(result['continuity'] or {}).get('last_committed_chapter') or 'none'}")
        print(f"- Cross-book assets: {result['cross_book_assets'] or 'none'}")
        print(f"- Protected artifacts: {len(protected)}")
        print(f"- Next: {result['next_action']['type']} / {result['next_action']['target']}")
    else:
        print(f"# {result['title']}\n")
        if result["idea"]:
            print(f"- 作者原句：{result['idea']}")
        if result["final_chapter"]:
            print(f"- 预定终章：第{result['final_chapter']}章")
        if args.measure_length:
            print(f"- 已提交正文汉字：{result['length']['body_han']}")
            if result["length"]["minimum_body_han"]:
                print(f"- 距最低篇幅尚差：{result['length']['remaining_body_han']} 字")
        print(f"- Schema：{result['schema_version']}")
        print(f"- 导演状态：{(result['director'] or {}).get('status', 'legacy')}")
        print(f"- 最后连续性章节：{(result['continuity'] or {}).get('last_committed_chapter') or '无'}")
        print(f"- 跨书资产：{result['cross_book_assets'] or '无'}")
        print(f"- 受保护产物：{len(protected)}")
        print(f"- 下一步：{result['next_action']['type']} / {result['next_action']['target']}")
        print(f"- 原因：{result['next_action']['reason']}")
    return 0


def command_next(args: argparse.Namespace) -> int:
    state = read_state(args.workspace.resolve())
    action = decide_next(state)
    print(json.dumps(action, ensure_ascii=False, indent=2))
    return 0


def reverse_dependencies(artifacts: dict[str, Any]) -> dict[str, set[str]]:
    result: dict[str, set[str]] = {key: set() for key in artifacts}
    for key, artifact in artifacts.items():
        if isinstance(artifact, dict):
            for dependency in artifact.get("depends_on", []) or []:
                result.setdefault(dependency, set()).add(key)
            # A repair consumes the review, then the next review consumes the repair.
            match = re.fullmatch(r"chapter_(\d+)_repair", key)
            if match:
                review_key = f"chapter_{int(match[1]):03d}_review"
                if review_key in artifacts:
                    result[key].add(review_key)
    return result


def descendants(start: str, graph: dict[str, set[str]]) -> set[str]:
    seen: set[str] = set()
    pending = list(graph.get(start, set()))
    while pending:
        current = pending.pop()
        if current == start or current in seen:
            continue
        seen.add(current)
        pending.extend(graph.get(current, set()))
    return seen


def command_reconcile(args: argparse.Namespace) -> int:
    workspace = args.workspace.resolve()
    state = read_state(workspace)
    require_v3(state)
    artifacts = state["artifacts"]
    changed: list[str] = []
    stale: list[str] = []
    protected_conflicts: list[str] = []
    style = workspace / "writing-style.md"
    if style.is_symlink():
        raise ValueError("writing-style.md must be a local book snapshot")
    if style.is_file() and "writing_style" not in artifacts:
        artifacts["writing_style"] = {"path": "writing-style.md", "status": "ready", "source": "user_edited",
                                      "protected": True, "depends_on": [], "sha256": None,
                                      "approval": "not_required", "updated_at": now_utc()}
    if "writing_style" in artifacts:
        for key, artifact in artifacts.items():
            match = re.match(r"^chapter_(\d+)_(context|context_package|review)$", key)
            if match and not stable_chapter_artifact(state, key):
                artifact["depends_on"] = list(dict.fromkeys([*(artifact.get("depends_on") or []), "writing_style"]))
    graph = reverse_dependencies(artifacts)
    for key, artifact in artifacts.items():
        path = artifact_location(workspace, artifact)
        recorded = artifact.get("sha256")
        if (recorded or key == "writing_style"):
            current = file_sha256(path) if path.is_file() else None
            if current != recorded:
                artifact.update({"sha256": current, "source": "user_edited", "protected": True, "updated_at": now_utc()})
                if current is None:
                    artifact["status"] = "missing"
                elif key == "writing_style":
                    artifact["status"] = "ready"
                changed.append(key)
                for dependent in descendants(key, graph):
                    candidate = artifacts[dependent]
                    if step_from_key(key) in {"writing_style", "beat_sheet"} and stable_chapter_artifact(state, dependent):
                        continue
                    if candidate.get("protected"):
                        protected_conflicts.append(dependent)
                    elif candidate.get("status") in {"ready", "in_progress"}:
                        candidate["status"] = "stale"
                        stale.append(dependent)
    if protected_conflicts:
        state["director"].update({"status": "blocked", "stop_reason": "protected_dependency_conflict"})
    state["next_action"] = decide_next(state)
    atomic_write_state(workspace, state)
    print(json.dumps({"changed": changed, "stale": sorted(set(stale)), "protected_conflicts": sorted(set(protected_conflicts)), "next_action": state["next_action"]}, ensure_ascii=False, indent=2))
    return 0


def dependency_list(args: argparse.Namespace, key: str, artifacts: dict[str, Any]) -> list[str]:
    supplied = list(dict.fromkeys(args.depends_on or []))
    if args.step == "chapter_plan":
        volume = getattr(args, "volume", None)
        windows = [item for item in supplied if re.fullmatch(r"volume_\d+_beat_sheet", item)]
        if volume is not None:
            if volume < 1:
                raise ValueError("--volume must be positive")
            window = f"volume_{volume:02d}_beat_sheet"
            if windows and windows != [window]:
                raise ValueError("--volume conflicts with explicit beat-sheet dependency")
            return list(dict.fromkeys([window, *supplied]))
        if len(windows) == 1:
            return supplied
        if len(windows) > 1:
            raise ValueError("a chapter plan must select one volume beat sheet")
    return list(dict.fromkeys([*infer_dependencies(key, artifacts), *supplied]))


def ensure_dependencies_ready(artifacts: dict[str, Any], dependencies: Iterable[str], workspace: Path | None = None) -> None:
    for dependency in dependencies:
        artifact = artifacts.get(dependency)
        if not isinstance(artifact, dict) or artifact.get("status") != "ready":
            raise ValueError(f"dependency is not ready: {dependency}")
        if artifact.get("approval") == "required":
            raise ValueError(f"dependency awaits milestone approval: {dependency}")
        if workspace is not None:
            path = artifact_location(workspace, artifact)
            if not path.is_file() or not artifact.get("sha256") or file_sha256(path) != artifact["sha256"]:
                raise ValueError(f"dependency file missing or changed; reconcile first: {dependency}")


def validate_chapter_progress(state: dict[str, Any], target: str, step: str) -> None:
    number = chapter_number(target)
    if number is None:
        return
    final_chapter = state.get("novel", {}).get("final_chapter")
    if final_chapter is not None and number > final_chapter:
        raise ValueError("chapter exceeds the declared ending; revise the ending first")
    director = state.get("director", {})
    requested = director.get("requested_range")
    if director.get("stop_reason") == "requested_range_completed" or (
        requested and not requested["start"] <= number <= requested["end"]
    ):
        raise ValueError("chapter is outside active production scope; approve a new chapter_range")
    last = chapter_number(state.get("continuity", {}).get("last_committed_chapter")) or 0
    if number < 1 or number > last + 1:
        raise ValueError(f"chapter sequence requires chapter_{last + 1:03d}; previous continuity is not committed")
    if number == last + 1:
        pending = pending_committed_delta(state, last)
        if pending is not None:
            raise ValueError(f"recommit continuity for chapter_{pending:03d} before starting another chapter")
    if step == "continuity_update" and number <= last:
        delta = state["artifacts"].get(artifact_key(step, target), {})
        if delta.get("status") not in {"stale", "missing", "blocked", "in_progress"}:
            raise ValueError("historical continuity update requires an existing delta that needs repair")


def review_snapshot(workspace: Path, state: dict[str, Any], target: str, *, include_style: bool = True) -> dict[str, dict[str, str]]:
    number = chapter_number(target)
    prefix = f"chapter_{number:03d}"
    artifacts = state["artifacts"]
    prose = next((f"{prefix}_{kind}" for kind in ("repair", "humanized", "draft")
                  if artifacts.get(f"{prefix}_{kind}", {}).get("status") == "ready"), None)
    if prose is None:
        raise ValueError("review requires ready prose")
    keys = [f"{prefix}_plan", f"{prefix}_context", prose]
    if include_style and "writing_style" in artifacts:
        keys.append("writing_style")
    ensure_dependencies_ready(artifacts, keys)
    snapshot = {}
    for key in keys:
        item = artifacts[key]
        path = artifact_location(workspace, item)
        if not path.is_file() or not item.get("sha256") or file_sha256(path) != item["sha256"]:
            raise ValueError(f"review input changed or fingerprint missing; reconcile first: {key}")
        snapshot[key] = {"path": item["path"], "sha256": item["sha256"]}
    return snapshot


def accepted_review_inputs(workspace: Path, state: dict[str, Any], target: str) -> dict[str, dict[str, str]]:
    review = state["artifacts"].get(artifact_key("chapter_review", target), {})
    recorded = review.get("review_inputs")
    if not isinstance(recorded, dict):
        raise ValueError("accepted review inputs are missing; review again")
    current = review_snapshot(workspace, state, target, include_style=False)
    # The accepted style is historical. Later book-wide style changes apply to future reviews.
    if "writing_style" in recorded or "writing_style" in (review.get("depends_on") or []):
        style = recorded.get("writing_style")
        if (not isinstance(style, dict) or style.get("path") != "writing-style.md"
                or not re.fullmatch(r"[0-9a-f]{64}", str(style.get("sha256", "")))):
            raise ValueError("accepted writing style fingerprint is missing or invalid; review again")
        current["writing_style"] = style
    if current != recorded:
        raise ValueError("accepted review does not match current prose or contract; review again")
    return recorded


def accepted_chapter(workspace: Path, state: dict[str, Any], number: int) -> tuple[dict, dict, list]:
    """Use the same accepted version for handoff, length measurement and delivery."""
    target = chapter_target(number)
    artifacts = state["artifacts"]
    review, delta = target + "_review", target + "_delta"
    ensure_dependencies_ready(artifacts, [review, delta], workspace)
    if artifacts[review].get("review_decision") != "accepted":
        raise ValueError(f"{target}: chapter review is not accepted")
    snapshot = accepted_review_inputs(workspace, state, target)
    prose = next(item for key, item in snapshot.items() if step_from_key(key) in {
        "chapter_draft", "humanization_revision", "chapter_repair"})
    return prose, snapshot, [artifacts[review]["sha256"], artifacts[delta]["sha256"]]


def previous_chapter_input(workspace: Path, state: dict[str, Any], number: int) -> dict[str, str]:
    """An old ledger with no review records can only provide an unverified tail."""
    prior = chapter_target(number - 1)
    artifacts = state.get("artifacts", {})
    legacy = (state.get("schema_version") != SCHEMA_VERSION
              or state.get("opening_choices", {}).get("status") == "legacy_migrated")
    if legacy and not any(f"{prior}_{kind}" in artifacts for kind in ("review", "delta")):
        for name in ("draft-humanized.md", "draft.md"):
            relative = f"chapters/chapter-{number - 1:03d}/{name}"
            path = workspace / relative
            if path.is_file():
                return {"path": relative, "sha256": file_sha256(path), "verification": "legacy_unverified"}
        raise ValueError("required previous chapter prose is missing")
    prose, _, (review_sha, delta_sha) = accepted_chapter(workspace, state, number - 1)
    return {**prose, "review_sha256": review_sha, "delta_sha256": delta_sha}


def check_handoff(workspace: Path, state: dict[str, Any], target: str, step: str, *, start: bool) -> None:
    number = chapter_number(target)
    last = chapter_number(state.get("continuity", {}).get("last_committed_chapter")) or 0
    if not number or number <= 1 or number <= last or step == "chapter_plan":
        return
    context = state["artifacts"].get(artifact_key("context_package", target))
    if context is None:
        raise ValueError("chapter context is missing")
    previous = previous_chapter_input(workspace, state, number)
    if step == "context_package" and start:
        context["previous_chapter"] = previous
    elif context.get("previous_chapter") != previous:
        raise ValueError("previous chapter changed or handoff missing; rebuild the context package")


def stable_chapter_artifact(state: dict[str, Any], key: str) -> bool:
    match = re.match(r"^(chapter_(\d+))_", key)
    if not match:
        return False
    last = chapter_number(state["continuity"].get("last_committed_chapter")) or 0
    review = state["artifacts"].get(f"{match[1]}_review", {})
    return int(match[2]) <= last or (review.get("status") == "ready" and review.get("review_decision") == "accepted")


def invalidate_dependents(state: dict[str, Any], key: str, keep: Iterable[str] = ()) -> list[str]:
    artifacts = state["artifacts"]
    stale = []
    for dependent in descendants(key, reverse_dependencies(artifacts)):
        if dependent in keep:
            continue
        if step_from_key(key) in {"writing_style", "beat_sheet"} and stable_chapter_artifact(state, dependent):
            continue
        item = artifacts[dependent]
        if item.get("status") in {"ready", "in_progress"} and not item.get("protected"):
            item["status"] = "stale"
            item.pop("review_decision", None)
            stale.append(dependent)
    return stale


def validate_confirmation_labels(workspace: Path, artifacts: dict[str, Any], keys: Iterable[str]) -> None:
    pending = list(keys)
    visited: set[str] = set()
    while pending:
        key = pending.pop()
        if key in visited:
            continue
        visited.add(key)
        artifact = artifacts.get(key, {})
        if step_from_key(key) in MILESTONE_STEPS and artifact.get("approval") in {"approved", "delegated"}:
            if pending_confirmation(artifact_location(workspace, artifact)):
                raise ValueError(f"confirmation conflict: dependency {key} still has pending choices")
        pending.extend(artifact.get("depends_on") or [])


def analysis_snapshot(root: Path, state: dict[str, Any]) -> dict[str, Any]:
    source = state.get("source", {})
    snapshot = {key: source.get(key) for key in ("fingerprint", "scope", "coverage")}
    paths = {name for name in ("analysis-lens.md", "overview.md", "coverage-map.md") if (root / name).is_file()}
    paths.update(path.relative_to(root).as_posix() for path in (root / "notes").glob("*.md"))
    artifacts = state.get("artifacts", {})
    if not isinstance(artifacts, dict):
        raise ValueError("analysis artifacts must be a mapping")
    registered = {}
    for item in artifacts.values():
        if isinstance(item, dict) and isinstance(item.get("path"), str):
            relative = item["path"]
            if Path(relative).suffix == ".md" and relative.split("/")[0] not in {"source", "retrieval"}:
                paths.add(relative)
                registered[relative] = item.get("status")
    snapshot["analysis_inputs"] = {}
    for relative in sorted(paths):
        path = root / safe_relative_path(relative)
        if not path.resolve().is_relative_to(root.resolve()):
            raise ValueError("analysis input escapes workspace")
        if registered.get(relative) == "ready" and not path.is_file():
            raise ValueError(f"ready analysis input is missing: {relative}")
        snapshot["analysis_inputs"][relative] = {"sha256": file_sha256(analysis_reference.local_file(root, relative)) if path.is_file() else None,
                                                  "status": registered.get(relative, "unregistered")}
    return snapshot


def validate_fanfic_source(state: dict[str, Any], refresh: bool = False) -> None:
    if state.get("novel", {}).get("mode") != "fanfic":
        return
    binding = state.get("source_analysis")
    if not isinstance(binding, dict) or not binding.get("path"):
        raise ValueError("source_analysis path is missing")
    source_state = yaml.safe_load((Path(binding["path"]) / "analysis-state.yaml").read_text(encoding="utf-8"))
    source = source_state.get("source", {}) if isinstance(source_state, dict) else {}
    if not isinstance(source, dict) or not source.get("fingerprint"):
        raise ValueError("analysis source fingerprint is missing")
    snapshot = analysis_snapshot(Path(binding["path"]), source_state)
    if refresh:
        binding.update({"fingerprint": source["fingerprint"], "source_snapshot": snapshot})
    elif binding.get("source_snapshot") != snapshot:
        raise ValueError("analysis source changed or snapshot missing; rebuild fanfic_handoff and confirm its scope")
    lens = source_state.get("analysis_lens")
    if isinstance(lens, dict) and lens.get("status") != "ready":
        raise ValueError("analysis lens is not ready; confirm before fanfic production")


def validate_continuity_preflight(workspace: Path, state: dict[str, Any], target: str) -> None:
    review_key = artifact_key("chapter_review", target)
    review = state.get("artifacts", {}).get(review_key, {})
    if review.get("status") != "ready" or review.get("review_decision") != "accepted":
        raise ValueError("continuity_update requires an accepted chapter review, including after repair or replan")
    accepted_review_inputs(workspace, state, target)
    if state.get("director", {}).get("status") == "blocked":
        raise ValueError("resolve the director blocker before continuity_update")


def validate_style_preflight(workspace: Path, state: dict[str, Any], require_registered: bool = False) -> None:
    style = state.get("artifacts", {}).get("writing_style")
    if require_registered and not style and (workspace / "writing-style.md").exists():
        raise ValueError("writing-style.md is not tracked; run reconcile before production")
    if style:
        path = workspace / "writing-style.md"
        if not path.is_file() or style.get("status") != "ready" or file_sha256(path) != style.get("sha256"):
            raise ValueError("writing-style.md changed or is missing; run reconcile before production")


def validate_chapter_asset_preflight(workspace: Path, target: str) -> None:
    number = chapter_number(target)
    if number is None:
        return
    selection = asset_graph.default_selection_path(workspace, number)
    if selection.is_file():
        asset_graph.validate_asset_selection(workspace, selection)


def validate_chapter_reference_preflight(workspace: Path, target: str) -> None:
    number = chapter_number(target)
    if number is not None:
        selection = analysis_reference.selection_path(workspace, number)
        if selection.exists() or selection.is_symlink():
            analysis_reference.render_context(workspace, number)


def chapter_range(start: int | None, end: int | None) -> dict[str, int]:
    if start is None or end is None or not 1 <= start <= end:
        raise ValueError("chapter range requires --range-start and --range-end with 1 <= start <= end")
    return {"start": start, "end": end}


def command_start_step(args: argparse.Namespace) -> int:
    workspace = args.workspace.resolve()
    state = read_state(workspace)
    require_v3(state)
    if state.get("director", {}).get("stop_reason") == "stop_for_replan":
        raise ValueError("stop_for_replan requires approval of the blocked review before restarting")
    if args.range_start is not None or args.range_end is not None:
        requested = chapter_range(args.range_start, args.range_end)
        previous = state["director"].get("requested_range")
        if previous is not None and requested != previous:
            raise ValueError("changing the active chapter_range requires approve --target chapter_range")
        state["director"]["requested_range"] = requested
    if args.step in CHAPTER_STEPS:
        validate_style_preflight(workspace, state, require_registered=True)
    if args.step == "continuity_update":
        validate_continuity_preflight(workspace, state, args.target)
    if args.step != "fanfic_handoff":
        validate_fanfic_source(state)
    if not SAFE_NAME.fullmatch(args.step):
        raise ValueError("step has invalid format")
    if args.step in {"context_package", "chapter_draft", "chapter_review"}:
        validate_chapter_asset_preflight(workspace, args.target)
    if args.step in CHAPTER_STEPS - {"continuity_update"}:
        validate_chapter_reference_preflight(workspace, args.target)
    if args.step == "novel_brief" and state.get("novel", {}).get("mode") != "fanfic" and not opening_choices_ready(state):
        raise ValueError("confirm channel, publication format, and primary reader reward before novel_brief")
    if state.get("novel", {}).get("mode") == "fanfic" and (args.step == "novel_brief" or args.step in CHAPTER_STEPS):
        if state.get("artifacts", {}).get("fanfic_handoff", {}).get("status") != "ready":
            raise ValueError("fanfic_handoff must be ready before novel brief or chapter production")
    key = artifact_key(args.step, args.target)
    if args.step in CHAPTER_STEPS:
        validate_chapter_progress(state, args.target, args.step)
    artifacts = state["artifacts"]
    existing = artifacts.get(key)
    accepted_source = False
    if args.step in {"chapter_draft", "humanization_revision", "chapter_repair"}:
        prior_review = artifacts.get(artifact_key("chapter_review", args.target), {})
        if prior_review.get("review_decision") == "accepted":
            bound = prior_review.get("review_inputs", {})
            accepted_source = key in bound or not bound
    if isinstance(existing, dict) and (existing.get("protected") or accepted_source) and not existing.get("overwrite_approved"):
        raise ValueError(f"artifact is protected; approve overwrite first: {key}")
    dependencies = dependency_list(args, key, artifacts)
    imported = getattr(args, "from_import", False)
    if imported:
        if args.step != "chapter_draft" or existing:
            raise ValueError("--from-import requires a new chapter_draft")
        source_key = f"manuscript_{chapter_number(args.target):03d}"
        dependencies.append(source_key)
    ensure_dependencies_ready(artifacts, dependencies, workspace)
    validate_confirmation_labels(workspace, artifacts, dependencies)
    relative = safe_relative_path(args.artifact)
    if "import_manifest" in artifacts and (workspace / relative).resolve().is_relative_to((workspace / "imports").resolve()):
        raise ValueError("preserve imported sources, use a separate working path")
    run_id = args.run_id or str(uuid.uuid4())
    entry = existing if isinstance(existing, dict) else {}
    if args.step == "chapter_review":
        entry["review_inputs"] = review_snapshot(workspace, state, args.target)
    if args.step == "chapter_plan":
        window = next(item for item in dependencies if re.fullmatch(r"volume_\d+_beat_sheet", item))
        entry["volume"] = int(window.split("_")[1])
    if existing and (existing.get("protected") or accepted_source) and existing.get("overwrite_approved"):
        old_path = artifact_location(workspace, existing)
        if old_path.is_file():
            backup = workspace / "production/revisions" / key / (file_sha256(old_path) + old_path.suffix)
            backup.parent.mkdir(parents=True, exist_ok=True)
            if not backup.exists():
                shutil.copy2(old_path, backup)
    if args.step == "chapter_repair":
        attempts = int(entry.get("repair_attempts", 0)) + 1
        if attempts > 2:
            raise ValueError("chapter repair limit reached; record quality debt or stop for replan")
        entry["repair_attempts"] = attempts
        entry["repair_scope"] = args.repair_scope or ("local" if attempts == 1 else "chapter")
    entry.update({
        "path": relative,
        "status": "in_progress",
        "source": "ai_generated",
        "protected": False,
        "depends_on": dependencies,
        "sha256": entry.get("sha256"),
        "approval": approval_for(args.step, state["director"]["mode"]),
        "updated_at": now_utc(),
    })
    entry.pop("overwrite_approved", None)
    artifacts[key] = entry
    if args.step in CHAPTER_STEPS:
        check_handoff(workspace, state, args.target, args.step, start=True)
    if imported:
        source = artifacts[source_key]
        path = workspace / relative
        if not path.resolve().is_relative_to(workspace) or path.is_symlink():
            raise ValueError("imported draft must be a new local workspace file")
        if any(other != key and artifact_location(workspace, item).resolve() == path.resolve()
               for other, item in artifacts.items()):
            raise ValueError("draft path belongs to an existing artifact")
        data = artifact_location(workspace, source).read_bytes()
        if hashlib.sha256(data).hexdigest() != source["sha256"]:
            raise ValueError("imported source changed")
        lines = data.decode("utf-8-sig").strip().splitlines()
        if not lines or (len(lines) == 1 and manuscript_tools.HEADING.match(lines[0])):
            raise ValueError("empty imported chapter, prepare a separate draft instead")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(data)
        entry.update(status="ready", source="user_edited", protected=True, sha256=source["sha256"])
        state["director"].update(status="running", current_step=None, current_target=None, stop_reason=None)
        state["novel"]["current_stage"] = args.step
        state["next_action"] = decide_next(state)
        atomic_write_state(workspace, state)
        print(json.dumps({"adopted": key, "source": source_key, "next_action": state["next_action"]}, ensure_ascii=False))
        return 0
    state["director"].update({"status": "running", "run_id": run_id, "current_step": args.step, "current_target": args.target, "stop_reason": None})
    state["novel"]["current_stage"] = args.step
    state["next_action"] = decide_next(state)
    atomic_write_state(workspace, state)
    print(json.dumps({"started": key, "run_id": run_id, "artifact": relative}, ensure_ascii=False, indent=2))
    return 0


def command_set_opening_choices(args: argparse.Namespace) -> int:
    workspace = args.workspace.resolve()
    state = read_state(workspace)
    require_v3(state)
    state["opening_choices"] = {
        "status": "delegated" if args.delegated else "confirmed",
        "channel": args.channel.strip(),
        "publication_format": args.publication_format.strip(),
        "primary_reader_reward": args.primary_reader_reward.strip(),
    }
    if not all(state["opening_choices"][field] for field in ("channel", "publication_format", "primary_reader_reward")):
        raise ValueError("all three opening choices must be non-empty")
    state["next_action"] = decide_next(state)
    atomic_write_state(workspace, state)
    print(json.dumps({"opening_choices": state["opening_choices"], "next_action": state["next_action"]}, ensure_ascii=False, indent=2))
    return 0


def refresh_usage_projection(workspace: Path, state: dict[str, Any]) -> None:
    records, errors = token_usage.read_records(workspace)
    if errors:
        raise ValueError("token ledger invalid after record: " + "; ".join(errors))
    summary = token_usage.build_summary(records)
    token_usage.atomic_write_json(workspace / "production" / "token-summary.json", summary)
    totals = summary["totals"]
    state["usage"] = {
        "ledger_path": "production/token-usage.jsonl",
        "summary_path": "production/token-summary.json",
        "exact_tokens": totals["exact_tokens"],
        "estimated_tokens": totals["estimated_tokens"],
        "unavailable_events": totals["unavailable_events"],
    }


def record_usage(args: argparse.Namespace, workspace: Path, run_id: str | None) -> dict[str, Any]:
    token_args = argparse.Namespace(
        workspace=workspace,
        route="novel",
        step=args.step,
        status="succeeded" if args.status == "ready" else "partial",
        measurement=args.measurement,
        provider=args.provider,
        model=args.model,
        run_id=run_id,
        request_id=args.request_id,
        artifact=args.artifact,
        reason=args.reason,
        input_tokens=args.input_tokens,
        cached_input_tokens=args.cached_input_tokens,
        output_tokens=args.output_tokens,
        reasoning_tokens=args.reasoning_tokens,
        total_tokens=args.total_tokens,
    )
    return token_usage.append_record(token_args)


def command_finish_step(args: argparse.Namespace) -> int:
    workspace = args.workspace.resolve()
    state = read_state(workspace)
    require_v3(state)
    if state.get("director", {}).get("stop_reason") == "stop_for_replan":
        raise ValueError("stop_for_replan requires approval before finishing production")
    if args.step in CHAPTER_STEPS:
        validate_style_preflight(workspace, state, require_registered=True)
    if args.step == "continuity_update":
        validate_continuity_preflight(workspace, state, args.target)
    validate_fanfic_source(state, refresh=args.step == "fanfic_handoff")
    if args.status == "ready" and args.step in CHAPTER_STEPS - {"continuity_update"}:
        validate_chapter_reference_preflight(workspace, args.target)
    key = artifact_key(args.step, args.target)
    artifact = state["artifacts"].get(key)
    if not isinstance(artifact, dict) or artifact.get("status") != "in_progress":
        raise ValueError(f"step is not in progress: {key}")
    if args.step in CHAPTER_STEPS:
        validate_chapter_progress(state, args.target, args.step)
        if args.status == "ready":
            check_handoff(workspace, state, args.target, args.step, start=False)
    ensure_dependencies_ready(state["artifacts"], artifact.get("depends_on") or [], workspace)
    validate_confirmation_labels(workspace, state["artifacts"], artifact.get("depends_on") or [])
    relative = safe_relative_path(args.artifact)
    if artifact.get("path") != relative:
        raise ValueError("artifact path differs from start-step")
    path = workspace / relative
    if args.status == "ready" and (not path.is_file() or path.stat().st_size == 0):
        raise ValueError(f"usable artifact is missing or empty: {path}")
    if args.step == "chapter_review" and args.status == "ready" and args.review_decision is None:
        raise ValueError("chapter_review requires --review-decision")
    if args.step == "chapter_review" and args.status == "ready" and artifact.get("review_inputs") != review_snapshot(workspace, state, args.target):
        raise ValueError("review inputs changed during review; restart review")
    if args.status == "ready" and args.step in MILESTONE_STEPS and artifact.get("approval") in {"approved", "delegated"} and pending_confirmation(path):
        raise ValueError("confirmation conflict: resolve document pending choices before marking approved work ready")
    run_id = state["director"].get("run_id")
    usage = record_usage(args, workspace, run_id)
    current_sha = file_sha256(path) if path.is_file() else None
    decision_changed = args.review_decision is not None and args.review_decision != artifact.get("review_decision")
    if artifact.get("sha256") != current_sha or decision_changed:
        invalidate_dependents(state, key, artifact.get("review_inputs", {}) if args.step == "chapter_review" else ())
    artifact.update({"status": args.status, "sha256": current_sha, "updated_at": now_utc()})
    if args.step == "chapter_review" and args.review_decision is not None:
        artifact["review_decision"] = args.review_decision
        if args.status == "ready" and args.review_decision == "accepted":
            for input_key in artifact["review_inputs"]:
                if step_from_key(input_key) in {"chapter_draft", "humanization_revision", "chapter_repair"}:
                    state["artifacts"][input_key]["protected"] = True
    if args.status == "ready" and artifact.get("approval") == "required":
        state["director"].update({"status": "waiting_approval", "current_step": args.step, "current_target": key, "stop_reason": None})
    elif args.status == "blocked":
        state["director"].update({"status": "blocked", "stop_reason": args.reason or "step_blocked"})
    elif args.review_decision == "stop_for_replan":
        state["director"].update({"status": "blocked", "current_step": args.step, "current_target": key, "stop_reason": "stop_for_replan"})
    else:
        state["director"].update({"status": "running", "current_step": None, "current_target": None, "stop_reason": None})
    number = chapter_number(args.target)
    if args.step == "continuity_update" and args.status == "ready" and number is not None:
        last = chapter_number(state["continuity"].get("last_committed_chapter")) or 0
        if number > last:
            state["continuity"]["last_committed_chapter"] = chapter_target(number)
        requested = state["director"].get("requested_range")
        if number == state["novel"].get("final_chapter"):
            state["novel"]["current_stage"] = "book_review"
        elif isinstance(requested, dict) and number >= int(requested.get("end", number + 1)):
            state["director"].update({"status": "waiting_approval", "current_step": None, "current_target": "chapter_range", "stop_reason": "requested_range_completed"})
    refresh_usage_projection(workspace, state)
    state["next_action"] = decide_next(state)
    atomic_write_state(workspace, state)
    print(json.dumps({"finished": key, "status": args.status, "approval": artifact.get("approval"),
                      "next_action": state["next_action"], "usage": usage}, ensure_ascii=False, indent=2))
    return 0


def command_block_step(args: argparse.Namespace) -> int:
    workspace = args.workspace.resolve()
    state = read_state(workspace)
    require_v3(state)
    key = artifact_key(args.step, args.target)
    artifact = state["artifacts"].get(key)
    if not isinstance(artifact, dict):
        raise ValueError(f"unknown artifact: {key}")
    artifact.update({"status": "blocked", "block_reason": args.reason, "updated_at": now_utc()})
    state["director"].update({"status": "blocked", "current_step": args.step, "current_target": key, "stop_reason": args.reason})
    state["next_action"] = decide_next(state)
    atomic_write_state(workspace, state)
    print(json.dumps({"blocked": key, "reason": args.reason, "next_action": state["next_action"]}, ensure_ascii=False, indent=2))
    return 0


def command_approve(args: argparse.Namespace) -> int:
    workspace = args.workspace.resolve()
    state = read_state(workspace)
    require_v3(state)
    if state["director"].get("stop_reason") == "stop_for_replan" and args.target != state["director"].get("current_target"):
        raise ValueError("approve the blocked review to authorize replan; other approvals cannot clear it")
    if args.target == "chapter_range":
        requested = chapter_range(args.range_start, args.range_end)
        last = chapter_number(state["continuity"].get("last_committed_chapter")) or 0
        if requested["start"] > last + 1:
            raise ValueError(f"chapter sequence requires chapter_{last + 1:03d} before this range")
        state["director"].update(
            {
                "status": "idle",
                "current_step": None,
                "current_target": None,
                "requested_range": requested,
                "stop_reason": None,
            }
        )
        state["next_action"] = decide_next(state)
        atomic_write_state(workspace, state)
        print(
            json.dumps(
                {
                    "approved": args.target,
                    "requested_range": state["director"]["requested_range"],
                    "next_action": state["next_action"],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    artifact = state["artifacts"].get(args.target)
    if not isinstance(artifact, dict):
        raise ValueError(f"unknown approval target: {args.target}")
    if not args.overwrite and step_from_key(args.target) in MILESTONE_STEPS and pending_confirmation(artifact_location(workspace, artifact)):
        raise ValueError("confirmation conflict: synchronize document choices with the author's decision before approval")
    artifact["approval"] = "delegated" if args.delegate else "approved"
    if args.overwrite:
        artifact["overwrite_approved"] = True
    state["director"].update({"status": "idle", "current_step": None, "current_target": None, "stop_reason": None})
    state["next_action"] = decide_next(state)
    atomic_write_state(workspace, state)
    print(json.dumps({"approved": args.target, "delegated": args.delegate, "overwrite": args.overwrite, "next_action": state["next_action"]}, ensure_ascii=False, indent=2))
    return 0


def run_script(name: str, arguments: list[str]) -> int:
    script = Path(__file__).resolve().with_name(name)
    completed = subprocess.run([sys.executable, str(script), *arguments], check=False)
    return completed.returncode


def chapter_volume_sources(plan: dict[str, Any]) -> tuple[str, str]:
    """Resolve the current volume without guessing from a workspace's first volume."""
    windows = list(dict.fromkeys(key for key in (plan.get("depends_on") or [])
                                if re.fullmatch(r"volume_\d+_beat_sheet", key)))
    volume = plan.get("volume")
    if (volume is not None and (type(volume) is not int or volume < 1)) or any(int(key.split("_")[1]) < 1 for key in windows):
        raise ValueError("chapter plan volume must be a positive integer")
    if len(windows) > 1 or (windows and volume is not None and int(windows[0].split("_")[1]) != volume):
        raise ValueError("chapter volume is ambiguous; reconcile its volume and beat-sheet dependency")
    if not windows and volume is None:
        raise ValueError("chapter volume is unknown; register its volume or beat-sheet dependency")
    window = windows[0] if windows else f"volume_{volume:02d}_beat_sheet"
    return window.replace("_beat_sheet", "_skeleton"), window


def mainline_source(workspace: Path, artifacts: dict[str, Any], key: str) -> tuple[str, dict[str, Any]]:
    """Select a declared short anchor, or preserve the full legacy source."""
    artifact = artifacts.get(key)
    if not isinstance(artifact, dict) or not artifact.get("path"):
        raise ValueError(f"required mainline source is not registered: {key}")
    path = artifact_location(workspace, artifact)
    if not path.is_file():
        raise ValueError(f"required mainline source is missing: {artifact['path']}")
    if artifact.get("status") != "ready" or artifact.get("approval") == "required":
        raise ValueError(f"required mainline source is not ready or approved: {key}")
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if artifact.get("sha256") and artifact["sha256"] != digest:
        raise ValueError(f"required mainline source changed; reconcile first: {artifact['path']}")
    lines = raw.decode("utf-8-sig").splitlines()
    headings = []
    fence = None
    for index, line in enumerate(lines):
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if marker:
            run, suffix = marker.groups()
            if fence is None:
                fence = (run[0], len(run))
            elif run[0] == fence[0] and len(run) >= fence[1] and not suffix.strip():
                fence = None
            continue
        if fence is None:
            heading = re.fullmatch(r" {0,3}(#{1,6})[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*", line)
            if heading:
                headings.append((index, len(heading[1]), heading[2]))
    anchors = [index for index, level, title in headings if level == 2 and title.casefold() in ("主线锚点", "mainline anchors")]
    label = lines[anchors[0]].strip().rstrip("#").strip() if anchors else "full_document"
    if len(anchors) > 1:
        raise ValueError(f"duplicate {label} in required mainline source: {artifact['path']}")
    start, end = 0, len(lines)
    if anchors:
        start = anchors[0]
        end = next((index for index, level, _ in headings if index > start and level <= 2), end)
        if not re.sub(r"<!--.*?-->", "", "\n".join(lines[start + 1:end]), flags=re.S).strip():
            raise ValueError(f"empty {label} in required mainline source: {artifact['path']}")
    content = "\n".join(lines[start:end]).strip()
    if not content:
        raise ValueError(f"required mainline source is empty: {artifact['path']}")
    selected = {"artifact": key, "path": path.relative_to(workspace).as_posix(), "sha256": digest,
                "selection": label, "start_line": start + 1, "end_line": end}
    return content, selected


def command_knowledge(args: argparse.Namespace) -> int:
    report = continuity_store.knowledge(args.workspace.resolve(), args.chapter, args.view, args.phase)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def command_context(args: argparse.Namespace) -> int:
    workspace = args.workspace.resolve()
    state = read_state(workspace)
    validate_confirmation_labels(workspace, state.get("artifacts", {}), ["novel_brief", "story_bible"])
    validate_fanfic_source(state)
    validate_style_preflight(workspace, state)
    number = args.chapter
    if number < 1 or args.max_chars < 1:
        raise ValueError("chapter and context budget must be positive")
    validate_chapter_progress(state, chapter_target(number), "context_package")
    structured = (workspace / "continuity/data").is_dir()
    sources: list[str] = []
    mainline_sources: list[dict[str, Any]] = []
    after = args.phase == "after"
    last = chapter_number(state.get("continuity", {}).get("last_committed_chapter")) or 0
    if after and number > last:
        raise ValueError("after requires a committed chapter")
    historical = (number if after else number - 1) < last
    english = state.get("novel", {}).get("language") == "en"
    parts = [f"# Chapter {number} context" if english else f"# 第{number:03d}章上下文包"]

    if after:
        parts.append("Post-chapter review only." if english else "章末审读材料，仅用于核对。")

    def append_file(relative: str, tail: bool = False, required: bool = True) -> bool:
        path = workspace / relative
        if not path.is_file():
            return False
        content = path.read_text(encoding="utf-8").strip()
        if tail:
            content = content[-3500:]
        section = f"### `{relative}`\n{content}"
        if len("\n\n".join(parts + [section])) + 1 > args.max_chars:
            if required:
                raise ValueError(f"context budget cannot fit required source {relative}; increase --max-chars")
            return False
        parts.append(section)
        if relative not in sources:
            sources.append(relative)
        return True

    # These sources have the same priority with Markdown and structured stores.
    plan = state.get("artifacts", {}).get(f"chapter_{number:03d}_plan", {})
    plan_path = safe_relative_path(plan.get("path", f"chapters/chapter-{number:03d}/plan.md"))
    if not append_file(plan_path):
        raise ValueError("required chapter plan is missing")
    artifacts = state.get("artifacts", {})
    skeleton, window = chapter_volume_sources(plan)
    for key in ("story_bible", skeleton):
        content, selected = mainline_source(workspace, artifacts, key)
        relative = selected["path"]
        section = (f"### `{relative}`\n"
                   f"<!-- mainline-source: {selected['sha256']} | {selected['selection']} | "
                   f"lines {selected['start_line']}-{selected['end_line']} -->\n{content}")
        if len("\n\n".join(parts + [section])) + 1 > args.max_chars:
            raise ValueError(f"context budget cannot fit required mainline source {relative}; increase --max-chars")
        parts.append(section)
        mainline_sources.append(selected)
        if relative not in sources:
            sources.append(relative)
    if number > 1:
        previous = previous_chapter_input(workspace, state, number)
        if previous.get("verification") == "legacy_unverified":
            parts.append("旧书缺少验收记录，以下章尾须人工核对。")
        if not append_file(safe_relative_path(previous["path"]), tail=True):
            raise ValueError("required previous chapter prose is missing")
    if not append_file("novel-brief.md"):
        raise ValueError("required novel-brief.md is missing")
    style_path = workspace / "writing-style.md"
    if style_path.is_symlink():
        raise ValueError("writing-style.md must be a local book snapshot")
    if style_path.is_file():
        style = style_path.read_text(encoding="utf-8").strip()
        if not style or len(style) > 2200:
            raise ValueError("writing-style.md must contain a concise, non-empty style contract (up to 2200 characters)")
        append_file("writing-style.md")
    if state.get("novel", {}).get("mode") == "fanfic":
        handoff = state.get("artifacts", {}).get("fanfic_handoff", {})
        if handoff.get("status") != "ready":
            raise ValueError("fanfic_handoff must be ready before chapter context")
        if not append_file(safe_relative_path(handoff["path"])):
            raise ValueError("fanfic_handoff file is missing")
    selection = analysis_reference.selection_path(workspace, number)
    reference_context = ""
    if selection.exists() or selection.is_symlink():
        reference_context = analysis_reference.render_context(workspace, number)
        sources.append(selection.relative_to(workspace).as_posix())
    if bool(args.asset_library) != bool(args.asset_selection):
        raise ValueError("--asset-library and --asset-selection must be used together")
    if args.asset_library:
        if not structured:
            raise ValueError("cross-book context requires a migrated structured continuity store")
        selection = workspace / safe_relative_path(args.asset_selection)
        parts.append(asset_graph.render_selection_context(args.asset_library.resolve(), workspace, selection,
                                                         min(2500, args.max_chars * 35 // 100)).strip())
        sources.append(safe_relative_path(args.asset_selection))
    remaining = args.max_chars - len("\n\n".join(parts)) - 3
    if remaining < 0:
        raise ValueError("context budget is too small for required sources and selected references")
    omitted = []
    if structured:
        characters = {item.strip() for item in args.characters.split(",") if item.strip()}
        parts.append(continuity_store.assemble_context(workspace, number, characters, remaining, args.require_id, after=after).strip())
        sources.append("continuity/data/*.yaml")
    else:
        required, extra = continuity_store.markdown_context_rows(
            workspace, number, args.require_id, historical=historical, after=after)
        for index, (relative, row) in enumerate(required + extra):
            section = f"`{relative}`\n{row}"
            if len(section) > remaining:
                if index < len(required):
                    raise ValueError(f"context budget cannot fit required continuity row in {relative}; increase --max-chars")
                if relative not in omitted:
                    omitted.append(relative)
                continue
            parts.append(section)
            remaining -= len(section) + 2
            if relative not in sources:
                sources.append(relative)
    # Current roster, world state and rolling beats cannot reconstruct historical state.
    optional = [] if historical else ["world-bible.md", "characters/character-roster.md"]
    if not historical and artifacts.get(window, {}).get("path"):
        optional.append(safe_relative_path(artifacts[window]["path"]))
    for relative in optional:
        if relative in sources:
            continue
        if not append_file(relative, required=False):
            omitted.append(relative)
    rendered = "\n\n".join(parts).strip() + "\n"
    if len(rendered) > args.max_chars:
        raise ValueError("context exceeds --max-chars; increase the budget for required sources")
    if reference_context:
        rendered += "\n" + reference_context
    if args.output:
        output = workspace / safe_relative_path(args.output)
        registered = artifacts.get(f"chapter_{number:03d}_context", {})
        if not output.exists() or output.read_bytes() != rendered.encode("utf-8"):
            if output.exists() and (registered.get("path") != safe_relative_path(args.output)
                                   or registered.get("status") != "in_progress" or registered.get("protected")
                                   or file_sha256(output) != registered.get("sha256")):
                raise ValueError("context output already exists; preserve edits or choose a new --output")
            atomic_write_text(output, rendered)
        print(json.dumps({"written": safe_relative_path(args.output), "sources": sources, "mainline_sources": mainline_sources,
                          "omitted_missing_or_over_budget": omitted}, ensure_ascii=False, indent=2))
    else:
        print(rendered, end="")
    return 0


def command_checkpoint(args: argparse.Namespace) -> int:
    return run_script("continuity_store.py", ["checkpoint", str(args.workspace.resolve()), "--chapter", args.chapter, "--reason", args.reason])


def command_usage(args: argparse.Namespace) -> int:
    forwarded = [args.action, str(args.workspace.resolve())]
    if args.action == "summarize" and args.write:
        forwarded.append("--write")
    return run_script("token_usage.py", forwarded)


def command_epub(args: argparse.Namespace) -> int:
    import epub_export
    workspace = args.workspace.resolve()
    state = read_state(workspace)
    require_v3(state)
    print(json.dumps(epub_export.export(workspace, state, args.output), ensure_ascii=False, indent=2))
    return 0


def command_export(args: argparse.Namespace) -> int:
    forwarded = [str(args.workspace.resolve()), "--source", args.source, "--stable-only"]
    if args.start is not None:
        forwarded += ["--start", str(args.start)]
    if args.end is not None:
        forwarded += ["--end", str(args.end)]
    if args.output:
        forwarded += ["--output", args.output]
    if args.dry_run:
        forwarded.append("--dry-run")
    return run_script("export_novel_txt.py", forwarded)


def command_set_ending(args: argparse.Namespace) -> int:
    workspace = args.workspace.resolve()
    state = read_state(workspace)
    require_v3(state)
    last = chapter_number(state["continuity"].get("last_committed_chapter")) or 0
    if args.chapter < max(1, last):
        raise ValueError("final chapter must be positive and include all committed chapters")
    for key, item in state["artifacts"].items():
        chapter = re.fullmatch(r"chapter_(\d+)_(draft|humanized|repair)", key)
        if chapter and int(chapter[1]) > args.chapter and item.get("status") != "missing":
            raise ValueError(f"final chapter would exclude existing prose: {key}")
    novel = state["novel"]
    metric, _, _ = length_metric(novel)
    minimum_key = f"minimum_{metric}"
    option = "--min-" + metric.replace("_", "-")
    if ((args.min_body_han is not None and metric != "body_han")
            or (args.min_body_words is not None and metric != "body_words")):
        raise ValueError(f"length unit conflicts with manuscript language; use {option}")
    minimum = getattr(args, f"min_{metric}")
    if minimum is None:
        minimum = novel.get(minimum_key)
    if minimum is not None and minimum < 1:
        raise ValueError(f"{option} must be positive")
    if novel.get("final_chapter") != args.chapter or novel.get(minimum_key) != minimum:
        novel["final_chapter"] = args.chapter
        if minimum is not None:
            novel[minimum_key] = minimum
        director = state["director"]
        if novel.pop("completion", None) and director["status"] == "completed":
            director["status"] = "idle"
        if args.chapter == last and director.get("stop_reason") == "requested_range_completed":
            director.update(status="idle", current_target=None, stop_reason=None)
        if args.chapter == last and not director.get("current_step") and director["status"] != "blocked":
            novel["current_stage"] = "book_review"
        elif args.chapter > last and novel.get("current_stage") in {"book_review", "completed"}:
            novel["current_stage"] = "chapter_plan"
    state["next_action"] = decide_next(state)
    atomic_write_state(workspace, state)
    print(json.dumps({"final_chapter": args.chapter, "next_action": state["next_action"]}, ensure_ascii=False))
    return 0


def command_finish_book(args: argparse.Namespace) -> int:
    workspace = args.workspace.resolve()
    state = read_state(workspace)
    require_v3(state)
    if decide_next(state)["type"] not in {"review_book", "book_complete"}:
        raise ValueError("resolve pending production steps and commit the declared ending before finishing")
    result = book_completion.finish(workspace, state, args.reviewed_version)
    if args.reviewed_version is not None:
        state["novel"].update(current_stage="completed", completion=result)
        state["director"].update(status="completed", current_step=None, current_target=None, stop_reason=None)
        state["next_action"] = decide_next(state)
        atomic_write_state(workspace, state)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def add_workspace(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("workspace", type=Path)


def add_step_identity(parser: argparse.ArgumentParser) -> None:
    add_workspace(parser)
    parser.add_argument("--step", required=True)
    parser.add_argument("--target", required=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init", help="create a schema-v3 novel workspace")
    add_workspace(init)
    init.add_argument("--title", required=True)
    init.add_argument("--language", choices=("zh", "en"), default="zh", help="manuscript language (default: zh)")
    init.add_argument("--idea", help="preserve the author's original one-sentence idea")
    init.add_argument("--mode", choices=sorted(DIRECTOR_MODES), default="milestone_approval")
    init.add_argument("--novel-mode", choices=("original", "fanfic"), default="original")
    init.add_argument("--source-analysis")
    init.add_argument("--fanfic-mode", choices=("continue_from_breakpoint", "new_story_with_canon"))
    init.add_argument("--read-scope")
    init.add_argument("--branch-chapter")
    init.set_defaults(handler=command_init)

    manuscript = commands.add_parser("import-manuscript", help="preview or stage an author's TXT/Markdown manuscript")
    add_workspace(manuscript)
    manuscript.add_argument("--source", required=True, type=Path)
    manuscript.add_argument("--title", required=True)
    manuscript.add_argument("--language", choices=("zh", "en"), default="zh")
    manuscript.add_argument("--mode", choices=sorted(DIRECTOR_MODES), default="milestone_approval")
    manuscript.add_argument("--split", choices=("headings", "files"), default="headings")
    manuscript.add_argument("--confirm", help="commit exactly the previewed version to a new workspace")
    manuscript.set_defaults(handler=command_import)
    story_review.register(commands)

    edits = commands.add_parser("edits", help="compare two drafts and optionally save selected changes separately")
    edits.add_argument("original", type=Path)
    edits.add_argument("proposal", type=Path)
    edits.add_argument("--accept", help="comma-separated change IDs")
    edits.add_argument("--confirm", help="version from the comparison")
    edits.add_argument("--output", type=Path, help="new candidate file")
    edits.set_defaults(handler=command_edits)

    migrate = commands.add_parser("migrate", help="back up and explicitly migrate a v1/v2 state")
    add_workspace(migrate)
    migrate.add_argument("--mode", choices=sorted(DIRECTOR_MODES), default="milestone_approval")
    migrate.add_argument("--dry-run", action="store_true")
    migrate.set_defaults(handler=command_migrate)

    status = commands.add_parser("status", help="show the recoverable workspace projection")
    add_workspace(status)
    status.add_argument("--format", choices=("json", "markdown"), default="json")
    status.add_argument("--measure-length", action="store_true", help="count Han characters in verified committed chapter bodies")
    status.set_defaults(handler=command_status)

    next_command = commands.add_parser("next", help="return the one deterministic next action")
    add_workspace(next_command)
    next_command.set_defaults(handler=command_next)

    validate = commands.add_parser("validate", help="validate state, paths, dependencies, and fingerprints")
    add_workspace(validate)
    validate.set_defaults(handler=command_validate)

    reconcile = commands.add_parser("reconcile", help="protect user edits and stale their downstream artifacts")
    add_workspace(reconcile)
    reconcile.set_defaults(handler=command_reconcile)

    opening = commands.add_parser("set-opening-choices", help="confirm the three required opening choices")
    add_workspace(opening)
    opening.add_argument("--channel", required=True)
    opening.add_argument("--publication-format", required=True)
    opening.add_argument("--primary-reader-reward", required=True)
    opening.add_argument("--delegated", action="store_true")
    opening.set_defaults(handler=command_set_opening_choices)

    start = commands.add_parser("start-step", help="start a generation step after dependency checks")
    add_step_identity(start)
    start.add_argument("--artifact", required=True)
    start.add_argument("--depends-on", action="append", default=[])
    start.add_argument("--volume", type=int, help="volume owning this chapter plan; required when ambiguous")
    start.add_argument("--from-import", action="store_true", help="copy the protected source as a ready draft")
    start.add_argument("--run-id")
    start.add_argument("--range-start", type=int)
    start.add_argument("--range-end", type=int)
    start.add_argument("--repair-scope", choices=("local", "chapter"))
    start.set_defaults(handler=command_start_step)

    finish = commands.add_parser("finish-step", help="validate artifact, record usage, then atomically finish a step")
    add_step_identity(finish)
    finish.add_argument("--artifact", required=True)
    finish.add_argument("--status", choices=("ready", "stale", "blocked"), default="ready")
    finish.add_argument("--measurement", choices=sorted(token_usage.MEASUREMENTS), required=True)
    finish.add_argument("--provider")
    finish.add_argument("--model")
    finish.add_argument("--request-id")
    finish.add_argument("--reason")
    finish.add_argument("--review-decision", choices=("accepted", "repair_required", "stop_for_replan"))
    token_usage.add_token_arguments(finish)
    finish.set_defaults(handler=command_finish_step)

    block = commands.add_parser("block-step", help="record a blocking condition and recovery target")
    add_step_identity(block)
    block.add_argument("--reason", required=True)
    block.set_defaults(handler=command_block_step)

    approve = commands.add_parser("approve", help="approve a milestone or a protected overwrite")
    add_workspace(approve)
    approve.add_argument("--target", required=True)
    approve.add_argument("--delegate", action="store_true")
    approve.add_argument("--overwrite", action="store_true")
    approve.add_argument("--range-start", type=int)
    approve.add_argument("--range-end", type=int)
    approve.set_defaults(handler=command_approve)

    knowledge = commands.add_parser("knowledge", help="query documented knowledge of the author, reader or a character")
    add_workspace(knowledge)
    knowledge.add_argument("--chapter", type=int, required=True)
    knowledge.add_argument("--view", required=True, help="author, reader or a character ID")
    knowledge.add_argument("--phase", choices=("before", "after"), default="before")
    knowledge.set_defaults(handler=command_knowledge)

    context = commands.add_parser("context", help="assemble bounded chapter context")
    add_workspace(context)
    context.add_argument("--chapter", type=int, required=True)
    context.add_argument("--phase", choices=("before", "after"), default="before")
    context.add_argument("--characters", default="")
    context.add_argument("--require-id", action="append", default=[], help="required local continuity ID, repeatable")
    context.add_argument("--max-chars", type=int, default=9000)
    context.add_argument("--output")
    context.add_argument("--asset-library", type=Path)
    context.add_argument("--asset-selection", help="workspace-relative context-packages/chapter-XXX.assets.yaml")
    context.set_defaults(handler=command_context)

    checkpoint = commands.add_parser("checkpoint", help="snapshot the workspace's Markdown or structured continuity")
    add_workspace(checkpoint)
    checkpoint.add_argument("--chapter", required=True)
    checkpoint.add_argument("--reason", default="manual")
    checkpoint.set_defaults(handler=command_checkpoint)

    usage = commands.add_parser("usage", help="validate or summarize token usage")
    add_workspace(usage)
    usage.add_argument("action", choices=("validate", "summarize"))
    usage.add_argument("--write", action="store_true")
    usage.set_defaults(handler=command_usage)

    epub = commands.add_parser("export-epub", help="export the entire verified finish-book version as EPUB")
    add_workspace(epub)
    epub.add_argument("--output", type=Path)
    epub.set_defaults(handler=command_epub)

    export = commands.add_parser("export", help="export stable chapter prose")
    add_workspace(export)
    export.add_argument("--start", type=int)
    export.add_argument("--end", type=int)
    export.add_argument("--source", choices=("auto", "humanized", "draft"), default="auto")
    export.add_argument("--output")
    export.add_argument("--dry-run", action="store_true")
    export.set_defaults(handler=command_export)
    ending = commands.add_parser("set-ending", help="declare or revise the planned final chapter")
    add_workspace(ending)
    ending.add_argument("--chapter", type=int, required=True)
    length = ending.add_mutually_exclusive_group()
    length.add_argument("--min-body-words", type=int, help="minimum accepted prose words in an English book")
    length.add_argument("--min-body-han", type=int, help="hard minimum of Han characters in the complete accepted prose")
    ending.set_defaults(handler=command_set_ending)
    finish_book = commands.add_parser("finish-book", help="verify and deliver every chapter of a reviewed book")
    add_workspace(finish_book)
    operation = finish_book.add_mutually_exclusive_group(required=True)
    operation.add_argument("--check", action="store_true", help="check completeness and print the manuscript version")
    operation.add_argument("--reviewed-version", help="deliver the exact manuscript reviewed by the assistant and the author or delegate")
    finish_book.set_defaults(handler=command_finish_book)
    return parser


def main() -> int:
    configure_utf8_output()
    parser = build_parser()
    args = parser.parse_args()
    try:
        if hasattr(args, "max_chars") and args.max_chars < 1000:
            raise ValueError("--max-chars must be at least 1000")
        return args.handler(args)
    except (OSError, ValueError, yaml.YAMLError) as error:
        print(f"novelctl failed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
