"""Replay an annotated Chinese serial or check four deliberate English continuity errors."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import yaml


HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parents[1] / "scripts/novelctl.py"


def run(book, command, *args):
    out = subprocess.check_output([sys.executable, "-X", "utf8", str(SCRIPT), command, str(book), *map(str, args)])
    return json.loads(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--english", action="store_true", help="use the short English error example")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    folder = HERE / ("signal-room" if args.english else "书中末行")
    filename = "signal-room.txt" if args.english else "书中末行-第1至37章.txt"
    with tempfile.TemporaryDirectory(prefix="Ani demo ") as tmp:
        book = Path(tmp) / "book"
        src = Path(tmp) / filename
        # Normalize only this disposable copy so note hashes reproduce across Git checkouts.
        src.write_text((folder / filename).read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        options = ["--source", src, "--title", "Signal Room" if args.english else "书中末行",
                   "--language", "en" if args.english else "zh"]
        preview = run(book, "import-manuscript", *options)
        run(book, "import-manuscript", *options, "--confirm", preview["version"])
        state = (book / "novel-state.yaml").read_bytes()
        fixture = folder / "reading-example.yaml"
        rows = yaml.safe_load(fixture.read_text(encoding="utf-8"))
        first = Path(tmp) / "first.yaml"
        first.write_text(yaml.safe_dump(rows[:1 if args.english else 20], allow_unicode=True), encoding="utf-8")
        run(book, "takeover", "--record", first)
        pending = run(book, "takeover")
        result = run(book, "takeover", "--record", fixture)
        key = "code" if args.english else "孔豆"
        audit = run(book, "story-check", "--source", "imported", "--impact", key)
        report = {"source": filename, "input": "pre-annotated example", "coverage": result["coverage"],
                  "resumed_at": pending["next_batch"][0]["chapter"], "trace": key,
                  "occurrences": [{"chapter": e["chapter"], "line": e["source_line"], "text": e["quote"]}
                                  for e in audit["impact"]],
                  "unresolved": [e["id"] for e in result["open_promises"]], "findings": audit["findings"],
                  "missing_evidence": audit["missing_evidence"],
                  "candidate_chapter": result["brief"]["candidate_chapter"],
                  "production_state_unchanged": (book / "novel-state.yaml").read_bytes() == state}
        expected = ({"after_death", "after_destruction", "knowledge_before_learning", "payoff_before_plant"}
                    if args.english else set())
        if (not report["production_state_unchanged"] or report["missing_evidence"]
                or report["resumed_at"] != (2 if args.english else 21)
                or report["candidate_chapter"] != (3 if args.english else 38)
                or [x["chapter"] for x in report["occurrences"]] != ([1, 2] if args.english else [1, 12, 35])
                or {f["rule"] for f in report["findings"]} != expected or len(report["findings"]) != len(expected)):
            raise ValueError("unexpected demo result, review the example and its evidence")
        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
