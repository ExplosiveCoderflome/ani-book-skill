"""Preview and stage author manuscripts. Produce independent selective edit candidates."""

from __future__ import annotations

import difflib
import hashlib
import json
import re
from pathlib import Path

from manuscript_text import length_metric


HEADING = re.compile(
    r"^(?:#{1,6}\s*)?(?:第\s*([零〇一二三四五六七八九十百千万两\d]+)\s*[章节回]"
    r"|chapter\s+(\d+|[ivxlcdm]+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve"
    r"|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen"
    r"|(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[ -](?:one|two|three|four|five|six|seven|eight|nine))?)"
    r"(?=$|[\s:：.\-–—]))", re.I)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def version(value) -> str:
    return digest(json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8"))


def read_text(path: Path) -> tuple[bytes, str]:
    data = path.read_bytes()
    if b"\0" in data:
        raise ValueError(f"expected UTF-8 text: {path.name}")
    return data, data.decode("utf-8-sig")


def natural_order(path: Path):
    return [int(s) if s.isdecimal() else s.casefold() for s in re.split(r"(\d+)", path.name)], path.name


def headings(lines):
    fence = None
    for i, line in enumerate(lines):
        clean = line.strip()
        marker = re.match(r"^(`{3,}|~{3,})", clean)
        if marker:
            if not fence:
                fence = marker[1]
            elif clean.startswith(fence) and not clean.strip(fence[0]):
                fence = None
        if not fence and (match := HEADING.match(clean)):
            label = match[1] or match[2]
            yield i, str(int(label)) if label.isdecimal() else label.casefold()


def scan(source: Path, title: str, language: str, split: str) -> tuple[dict, dict[str, str]]:
    if not title.strip():
        raise ValueError("provide a book title")
    candidates = sorted(source.iterdir(), key=natural_order) if source.is_dir() else [source]
    paths = [p for p in candidates if p.suffix.lower() in {".txt", ".md"} and p.is_file()]
    if not paths:
        raise ValueError("no .txt or .md manuscripts found")
    metric, measure, _ = length_metric({"language": language})
    report = {"title": title, "language": language, "split": split, "sources": [], "chapters": [], "warnings": []}
    chapters = report["chapters"]
    warnings = report["warnings"]
    pieces = {}
    labels = {}
    for file_number, path in enumerate(paths, 1):
        if path.is_symlink():
            raise ValueError(f"use a regular manuscript file: {path.name}")
        data, text = read_text(path)
        lines = text.splitlines(keepends=True)
        info = {"file": path.name, "sha256": digest(data)}
        report["sources"].append(info)
        if not text.strip():
            raise ValueError(f"empty manuscript: {path.name}")
        starts = list(headings(lines))
        if split == "files" or not starts:
            if not starts and split != "files":
                warnings.append(f"{path.name}: no chapter heading, treating file as one chapter")
            starts = [(0, starts[0][1] if starts and starts[0][0] == 0 else None)]
        first = starts[0][0]
        if first:
            prefix = "".join(lines[:first])
            info["preface"] = f"preface_{file_number:03d}"
            pieces[info["preface"]] = prefix
            if prefix.strip():
                warnings.append(f"{path.name}: separate front matter before line {first + 1}, check for prologue")
        for i, (start, label) in enumerate(starts):
            end = starts[i + 1][0] if i + 1 < len(starts) else len(lines)
            number = len(chapters) + 1
            key = f"manuscript_{number:03d}"
            heading = lines[start].strip() if label else ""
            body = "".join(lines[start + bool(label):end])
            if label:
                if label in labels:
                    warnings.append(f"{key}: duplicate chapter label {label} (also {labels[label]})")
                if label.isdecimal() and int(label) != number:
                    warnings.append(f"{key}: source number {label} differs from import order")
                labels[label] = key
            if not body.strip():
                warnings.append(f"{key}: empty chapter body, check for an unfinished draft")
            pieces[key] = "".join(lines[start:end])
            chapters.append({"key": key, "file": path.name, "lines": [start + 1, end],
                             "heading": heading, metric: measure(body), "sha256": digest(pieces[key].encode())})
    return report, pieces


def edits(original: Path, proposal: Path, accept: str | None, confirm: str | None, output: Path | None) -> dict:
    raw, text = read_text(original)
    proposed_raw, proposed = read_text(proposal)
    # Compare logical lines while retaining the author's line endings in untouched regions.
    old, new = text.splitlines(keepends=True), proposed.splitlines(keepends=True)

    def comparable(lines):
        return [s.replace("\r\n", "\n").replace("\r", "\n") for s in lines]

    matcher = difflib.SequenceMatcher(None, comparable(old), comparable(new), autojunk=False)
    changes = []
    for op, a, b, c, d in matcher.get_opcodes():
        if op == "equal":
            continue
        # Adjacent one-to-one changes can be chosen independently.
        spans = ((a + i, a + i + 1, c + i, c + i + 1) for i in range(b - a)) if b - a == d - c else [(a, b, c, d)]
        for start, stop, left, right in spans:
            changes.append({"id": len(changes) + 1, "line": start + 1, "remove": stop - start,
                            "before": "".join(old[start:stop]), "after": "".join(new[left:right])})
    report = {"source_sha256": digest(raw), "proposal_sha256": digest(proposed_raw), "changes": changes}
    report["version"] = version(report)
    if accept is None and confirm is None and output is None:
        return report
    if not accept or not output or not confirm:
        raise ValueError("provide --accept, --confirm and a new --output together")
    if confirm != report["version"]:
        raise ValueError("edit preview changed, compare again before applying")
    chosen = [int(x) for x in accept.split(",")]
    if len(set(chosen)) != len(chosen) or not all(1 <= x <= len(changes) for x in chosen):
        raise ValueError("unknown or duplicate change ID")
    for i in sorted(chosen, reverse=True):
        change = changes[i - 1]
        start = change["line"] - 1
        old[start:start + change["remove"]] = [change["after"]]
    # A selected final line may have no terminator while an unselected neighbour remains.
    newline = "\r\n" if "\r\n" in text else "\n"
    retained = [part for part in old if part]
    candidate = "".join(part if part.endswith(("\r", "\n")) else part + newline for part in retained[:-1])
    candidate += retained[-1] if retained else ""
    if not candidate.strip():
        raise ValueError("selection would leave empty prose")
    encoded = (b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b"") + candidate.encode()
    with output.open("xb") as stream:
        stream.write(encoded)
    return {"candidate": str(output), "sha256": digest(encoded), "accepted": sorted(chosen),
            "unchanged_edits": len(changes) - len(chosen)}
