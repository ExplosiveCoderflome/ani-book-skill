"""Evidence-backed candidate notes for imported manuscripts and accepted chapters."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path

import yaml

from manuscript_tools import digest, version


KINDS = {"death", "return", "appear", "destroy", "restore", "use", "plant", "payoff",
         "learn", "act_on", "character", "relationship", "world", "voice", "resource", "question"}
CHECKS = {"appear": ("death", "after_death"), "use": ("destroy", "after_destruction")}
UNKNOWN_ORDER = {"payoff": ("plant", "payoff_before_plant"), "act_on": ("learn", "knowledge_before_learning")}


def text_field(item, key):
    if not isinstance(item, dict) or not isinstance(item.get(key), str) or not item[key].strip():
        raise ValueError(f"expected non-empty text for {key}")
    return item[key].strip()


def locate(lines, entry, offset=0):
    quote = text_field(entry, "quote")
    line = entry.get("line")
    if line is None:
        matches = [n for n, body in enumerate(lines, 1) if quote in body]
        if len(matches) != 1:
            raise ValueError("quote missing or ambiguous, provide an exact quote and chapter line")
        line = matches[0]
    if type(line) is not int or not 1 <= line <= len(lines) or quote not in lines[line - 1]:
        raise ValueError("quote does not match chapter line")
    return {"line": line, "source_line": line + offset, "column": lines[line - 1].index(quote) + 1, "quote": quote}


def verify_note(note, source):
    if not isinstance(note, dict) or note.get("sha256") != source["sha256"]:
        raise ValueError("chapter fingerprint changed, read the current source again")
    if set(note) - {"chapter", "sha256", "summary", "line", "quote", "events"}:
        raise ValueError("unknown chapter note field")
    if not isinstance(note.get("events"), list):
        raise ValueError("events must be a list, use [] for a summary only")
    lines = source["text"].splitlines()
    anchor = locate(lines, note, source["offset"])
    base = {"chapter": source["chapter"], "file": source["file"]}
    events = []
    for event in note["events"]:
        kind = text_field(event, "kind")
        if kind not in KINDS or set(event) - {"kind", "id", "actor", "quote", "line", "exception"}:
            raise ValueError(f"unknown event type or field: {kind}")
        item = {**base, "kind": kind, "id": text_field(event, "id"), **locate(lines, event, source["offset"])}
        if kind in {"learn", "act_on"}:
            item["actor"] = text_field(event, "actor")
        elif "actor" in event:
            raise ValueError("actor is only valid for learn or act_on")
        if "exception" in event:
            if kind not in CHECKS and kind not in UNKNOWN_ORDER:
                raise ValueError("exceptions only apply to appearances, uses, payoffs and actions")
            item["exception"] = text_field(event, "exception")
        events.append(item)
    return {**base, **anchor, "summary": text_field(note, "summary"), "events": events}


def analyse(events, disclosures):
    """Use text order for the reading timeline. An exception never mutates the underlying state."""
    state, first, pending = {}, {}, {}
    findings, exceptions, unknown = [], [], []

    def identity(event):
        return event["id"], event.get("actor")

    for e in events:
        first.setdefault((identity(e), e["kind"]), e)
    for e in events:
        kind, key = e["kind"], identity(e)
        if "exception" in e:
            exceptions.append(e)
        elif kind in {"death", "return"}:
            state["life", key] = e
        elif kind in {"destroy", "restore"}:
            state["object", key] = e
        elif kind in CHECKS:
            last = state.get(("life" if kind == "appear" else "object", key))
            forbidden, reason = CHECKS[kind]
            if last and last["kind"] == forbidden:
                findings.append({"rule": reason, "at": e, "evidence": last})
        elif kind in {"plant", "learn"}:
            state[kind, key] = e
            if kind == "plant":
                pending[key] = e
        elif kind in UNKNOWN_ORDER:
            prerequisite, reason = UNKNOWN_ORDER[kind]
            if kind == "act_on":
                disclosed = disclosures.get(e["id"], {}).get(e["actor"])
                if disclosed is not None and disclosed != e["chapter"]:
                    if disclosed > e["chapter"]:
                        findings.append({"rule": reason, "at": e,
                                         "evidence": {"chapter": disclosed, "file": "continuity/disclosures.yaml",
                                                      "id": e["id"], "actor": e["actor"]}})
                    continue
                # A chapter-level disclosure cannot establish within-scene order.
            if (prerequisite, key) not in state:
                later = first.get((key, prerequisite))
                if later:
                    findings.append({"rule": reason, "at": e, "evidence": later})
                else:
                    unknown.append({"missing": prerequisite, "at": e})
            elif kind == "payoff":
                pending.pop(key, None)
    return {"findings": findings, "missing_evidence": unknown, "exceptions": exceptions,
            "open_promises": list(pending.values()),
            "active_constraints": [e for e in state.values() if e["kind"] in {"death", "destroy"}]}


def sources(workspace, state, origin, through):
    import novelctl as ctl

    artifacts = state["artifacts"]
    if origin == "imported":
        ctl.ensure_dependencies_ready(artifacts, ["import_manifest"], workspace)
        manifest = json.loads(ctl.artifact_location(workspace, artifacts["import_manifest"]).read_bytes())
        rows = manifest["chapters"]
        count = len(rows)
    else:
        count = ctl.chapter_number(state["continuity"].get("last_committed_chapter")) or 0
    if not count or (through is not None and not 1 <= through <= count):
        raise ValueError(f"no chapters in the requested range for {origin} (available: {count})")
    for number in range(1, (through or count) + 1):
        if origin == "imported":
            row = rows[number - 1]
            key = f"manuscript_{number:03d}"
            artifact = artifacts.get(key)
            if row["key"] != key or not artifact or artifact.get("status") != "ready" or row["sha256"] != artifact.get("sha256"):
                raise ValueError(f"import manifest mismatch for {key}")
            filename, offset = row["file"], row["lines"][0] - 1
        else:
            artifact, _, _ = ctl.accepted_chapter(workspace, state, number)
            filename, offset = artifact["path"], 0
        path = ctl.artifact_location(workspace, artifact)
        if not path.resolve().is_relative_to(workspace):
            raise ValueError("chapter source must be inside the workspace")
        raw = path.read_bytes()
        sha = digest(raw)
        if sha != artifact["sha256"]:
            raise ValueError(f"chapter {number} changed, verify the source before continuing")
        yield {"chapter": number, "path": artifact["path"], "file": filename, "offset": offset,
               "sha256": sha, "text": raw.decode("utf-8-sig")}


def read_batch(path):
    if path is None:
        return {}
    notes = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    if not isinstance(notes, list) or not notes:
        raise ValueError("provide a non-empty YAML list of chapter notes")
    batch = {}
    for note in notes:
        number = note.get("chapter") if isinstance(note, dict) else None
        if type(number) is not int or number < 1 or number in batch:
            raise ValueError("invalid or duplicate chapter in batch")
        batch[number] = note
    return batch


def save_new_note(path: Path, note: dict) -> None:
    # Publish only a complete file, without replacing a concurrent edit.
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            yaml.safe_dump(note, f, allow_unicode=True, sort_keys=False)
        try:
            os.link(name, path)
        except FileExistsError:
            raise
        except OSError:
            # Some removable and network file systems cannot hard-link.
            with path.open("xb") as output:
                output.write(Path(name).read_bytes())
    finally:
        Path(name).unlink(missing_ok=True)


def review(workspace: Path, state: dict, args: argparse.Namespace) -> dict:
    origin = args.source
    if args.batch_size < 1 or args.from_chapter < 1:
        raise ValueError("batch size and first chapter must be positive")
    batch = read_batch(args.record)
    notes, missing, events = [], [], []
    writes, bindings = [], []
    folder = workspace / "production/reading" / origin
    for source in sources(workspace, state, origin, args.through):
        number = source["chapter"]
        bindings.append(source["sha256"])
        path = folder / f"{number:03d}-{source['sha256']}.yaml"
        if path.is_symlink() or not path.resolve().is_relative_to(workspace):
            raise ValueError("reading notes must be local workspace files")
        note = batch.pop(number, None)
        if path.exists():
            saved = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
            if note is not None and saved != note:
                raise ValueError(f"preserve existing reading notes for chapter {number}, review differences first")
            note = saved
            if not isinstance(note, dict) or type(note.get("chapter")) is not int or note["chapter"] != number:
                raise ValueError(f"invalid saved note for chapter {number}")
        elif note is not None:
            writes.append((path, note))
        if note is None:
            missing.append({k: source[k] for k in ("chapter", "path", "sha256")})
            continue
        try:
            verified = verify_note(note, source)
        except ValueError as exc:
            raise ValueError(f"chapter {number}: {exc}") from exc
        events.extend(verified.pop("events"))
        notes.append(verified)
    if batch:
        raise ValueError("batch contains chapters outside the selected range")
    if args.from_chapter > len(bindings):
        raise ValueError("first chapter exceeds the selected range")
    disclosures = {}
    timeline = workspace / "continuity/disclosures.yaml"
    if origin == "accepted" and timeline.is_file():
        import continuity_store
        # Reuse the same validation as the knowledge query. Never consult later
        # disclosure dates when deciding a finding in a restricted reading.
        continuity_store.knowledge(workspace, len(bindings), "author", "after")
        for key, audiences in continuity_store.read_yaml(timeline).items():
            visible = {who: n for who, n in audiences.items() if n <= len(bindings)}
            if visible:
                disclosures[key] = visible
    # Validate the whole batch before saving. A retry skips identical completed chapters.
    for path, note in writes:
        save_new_note(path, note)
    events.sort(key=lambda e: (e["chapter"], e["line"], e["column"]))
    result = analyse(events, disclosures)
    result.update(source=origin, candidate_only=True, version=version([origin, bindings, notes, events, disclosures]),
                  coverage={"chapters": len(bindings), "summaries": len(notes),
                            "with_events": len({e["chapter"] for e in events}), "events": len(events)},
                  next_batch=missing[:args.batch_size], remaining=len(missing))
    if args.impact:
        result["impact"] = [e for e in events if e["chapter"] >= args.from_chapter
                            and args.impact in {e["id"], e.get("actor")}]
        result["impact"] += [{"kind": "disclosure", "id": key, "actor": actor, "chapter": n,
                              "file": "continuity/disclosures.yaml"}
                             for key, audiences in disclosures.items() for actor, n in audiences.items()
                             if args.impact in {key, actor} and n >= args.from_chapter]
        result["impact"].sort(key=lambda e: e["chapter"])
    if args.command == "takeover" and not missing:
        # The assistant uses this evidence to propose the next chapter. No state promotion.
        result["brief"] = {"candidate_chapter": len(bindings) + 1, "recent": notes[-3:],
                           "tail": source["text"].strip()[-1200:],
                           "notes": [e for e in events if e["kind"] in
                                     {"character", "relationship", "world", "voice", "resource", "question"}]}
    return result


def command(args: argparse.Namespace) -> int:
    import novelctl as ctl
    workspace = args.workspace.resolve()
    state = ctl.read_state(workspace)
    ctl.require_v3(state)
    report = review(workspace, state, args)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(args.strict and bool(report["remaining"] or report["findings"] or report["missing_evidence"]
                                  or report["coverage"]["with_events"] < report["coverage"]["chapters"]))


def register(commands):
    for name, help_text in (("takeover", "resume reading an imported draft and prepare a continuation brief"),
                            ("story-check", "check evidence-backed story events and trace a proposed change")):
        parser = commands.add_parser(name, help=help_text)
        parser.add_argument("workspace", type=Path)
        parser.add_argument("--record", type=Path, help="YAML list of candidate chapter notes to verify and save")
        parser.add_argument("--batch-size", type=int, default=5, help="maximum chapters to show in the next reading batch")
        parser.add_argument("--strict", action="store_true", help="fail on findings, missing evidence or unannotated chapters")
        if name == "story-check":
            parser.add_argument("--source", choices=("accepted", "imported"), default="accepted")
            parser.add_argument("--impact", help="fact, character, object or promise ID to trace")
            parser.add_argument("--from-chapter", type=int, default=1, help="first chapter in the impact list")
            parser.add_argument("--through", type=int, help="ignore all chapters beyond this point")
        else:
            parser.set_defaults(source="imported", impact=None, from_chapter=1, through=None)
        parser.set_defaults(handler=command)
