"""Verify an unabridged, reviewed manuscript before delivering the complete book."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from export_novel_txt import chapter_content, safe_filename
from manuscript_text import body_han_count, length_metric


REVIEW_PATH = "production/book-review.md"


def accepted_chapters(workspace: Path, state: dict, last: int):
    from novelctl import accepted_chapter, artifact_location, chapter_target

    used = set()
    for number in range(1, last + 1):
        target = chapter_target(number)
        prose, snapshot, hashes = accepted_chapter(workspace, state, number)
        path = artifact_location(workspace, prose).resolve()
        if path in used:
            raise ValueError(f"{target}: chapter prose is already used by another chapter")
        used.add(path)
        heading, body = chapter_content(number, path, state["novel"].get("language", "zh"))
        if not body.strip() or all(re.match(r"^#{1,6}(?:\s|$)", line.strip()) for line in body.splitlines() if line.strip()):
            raise ValueError(f"{target}: chapter has no prose")
        yield number, heading, body, [snapshot, *hashes]


def length_progress(workspace: Path, state: dict) -> dict:
    from novelctl import chapter_number

    last = chapter_number(state["continuity"].get("last_committed_chapter")) or 0
    key, measure, _ = length_metric(state["novel"])
    counts = {number: measure(body) for number, _, body, _ in accepted_chapters(workspace, state, last)}
    total = sum(counts.values())
    minimum = state["novel"].get(f"minimum_{key}")
    return {key: total, f"minimum_{key}": minimum, f"remaining_{key}": max(0, minimum - total) if minimum else None,
            f"chapter_{key}": counts}


def manuscript(workspace: Path, state: dict) -> tuple[str, str, int]:
    from novelctl import chapter_number, ensure_dependencies_ready, step_from_key

    novel = state["novel"]
    end = novel.get("final_chapter")
    last = chapter_number(state["continuity"].get("last_committed_chapter"))
    if type(end) is not int or end < 1 or last != end:
        raise ValueError("finish-book requires a declared and committed final chapter")
    parts = [novel["title"]]
    bindings = []
    artifacts = state["artifacts"]
    planning_keys = ["novel_brief", "story_bible", "volume_strategy"]
    planning_keys.extend(key for key in artifacts if step_from_key(key) in {"volume_skeleton", "beat_sheet"}
                         and artifacts[key].get("status") == "ready")
    ensure_dependencies_ready(artifacts, planning_keys, workspace)
    planning = {key: artifacts[key]["sha256"] for key in planning_keys}
    key, measure, unit = length_metric(novel)
    total = 0
    for number, heading, body, binding in accepted_chapters(workspace, state, end):
        parts.append(f"{heading}\n\n{body}")
        bindings.append(binding)
        size = measure(body)
        if key == "body_words" and not size:
            raise ValueError(f"chapter {number}: no English prose words")
        total += size
    text = "\n\n".join(parts) + "\n"
    evidence = [novel.get("idea"), planning, bindings, text]
    if novel.get("language") == "en":
        evidence.append({"language": "en"})
    minimum = novel.get(f"minimum_{key}")
    if minimum is not None:
        if total < minimum:
            raise ValueError(f"accepted prose has {total} {unit}; minimum {minimum}, short by {minimum - total}")
        evidence.append({f"minimum_{key}": minimum})
    signature = json.dumps(evidence, ensure_ascii=False, sort_keys=True)
    return text, hashlib.sha256(signature.encode("utf-8")).hexdigest(), total


def finish(workspace: Path, state: dict, reviewed_version: str | None) -> dict:
    from novelctl import atomic_write_text, file_sha256

    if state["director"].get("status") == "blocked":
        raise ValueError("resolve the director blocker before finishing the book")
    text, version, total = manuscript(workspace, state)
    key, _, _ = length_metric(state["novel"])
    marker = f"manuscript-version: {version}"
    if reviewed_version is None:
        return {"final_chapter": state["novel"]["final_chapter"], key: total, "version": version,
                "review": REVIEW_PATH, "review_marker": marker}
    if version != reviewed_version:
        raise ValueError("manuscript changed since whole-book review; check and review again")
    review = workspace / REVIEW_PATH
    if not review.is_file():
        raise ValueError(f"record the conclusion of the whole-book review in {REVIEW_PATH}")
    lines = review.read_text(encoding="utf-8-sig").splitlines()
    markers = [line for line in lines if line.startswith("manuscript-version:")]
    if markers != [marker] or not any(line.strip() and line != marker for line in lines):
        raise ValueError(f"record the review conclusion and current review_marker in {REVIEW_PATH}")
    name = safe_filename(state["novel"]["title"])
    label = "complete" if state["novel"].get("language") == "en" else "全本"
    relative = f"exports/{name}-{label}-{version[:12]}.txt"
    output = workspace / relative
    rendered = "\ufeff" + text
    digest = hashlib.sha256(rendered.encode("utf-8")).hexdigest()
    if output.exists():
        if file_sha256(output) != digest:
            raise ValueError(f"export has been edited; preserve it at another path first: {relative}")
    else:
        atomic_write_text(output, rendered)
    return {"version": version, "path": relative, key: total, "sha256": digest, "review_sha256": file_sha256(review)}


def current(workspace: Path, state: dict) -> bool:
    from novelctl import artifact_location, file_sha256

    receipt = state["novel"]["completion"]
    if not isinstance(receipt, dict):
        return False
    try:
        return (file_sha256(workspace / REVIEW_PATH) == receipt["review_sha256"]
                and file_sha256(artifact_location(workspace, receipt)) == receipt["sha256"]
                and manuscript(workspace, state)[1] == receipt["version"])
    except (KeyError, OSError, ValueError):
        return False
