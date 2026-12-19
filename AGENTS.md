# Repository Guidance

## Product Boundary

- Maintain one portable `produce-long-form-novel` Agent Skill. The active assistant handles creative work and judgment. Python handles deterministic workspace state, validation, indexes, conflict detection and export. No model SDK, API service, database authority, queue or custom agent runtime.
- Keep `SKILL.md`, `references/`, `scripts/`, `assets/` and `requirements.txt` self-contained. Client UI metadata is optional. Provider and model names are usage diagnostics only.
- Resolve bundled resources from the skill directory and private workspaces from the author's project directory. Writing must work without a source checkout, network, client-specific environment variables or installation tools.
- `apps/workspace-reader` is a retired read-only prototype. `AI-Novel-Writing-Assistant-v2` may be consulted for ideas only. Never make either a runtime dependency.

## Data Safety

- Treat user-edited artifacts and accepted prose as protected. Mark dependent unwritten artifacts `stale`; never rewrite protected content to repair state.
- Keep YAML and accepted Markdown authoritative. SQLite, summaries, rendered ledgers, and exports are rebuildable derivatives.
- Back up `novel-state.yaml` before schema migration and use atomic replacement for state writes.

## Development

- Use Python 3.10 or newer and UTF-8 explicitly.
- Add or update tests for every deterministic workflow change.
- Run `python -m compileall -q scripts` and `python -m unittest discover -s tests -v`. Validate the distributed directory and isolated two-installation workflow, including paths containing spaces and non-ASCII characters. When available, also run `python -X utf8 <skill-creator>/scripts/quick_validate.py .`.
- Treat the checkout as the editable source. Use `python scripts/sync_skill_mirror.py check <source> <target>` for explicitly configured development mirrors. Only sync validated changes, preserve extra files, then check again. Keep installation and maintenance out of ordinary writing sessions.
- For the existing Codex development setup only, retain the authorized local mirror at `$CODEX_HOME/skills/produce-long-form-novel` (fallback `~/.codex/skills/produce-long-form-novel`). When maintaining this checkout in that setup, check before editing and automatically synchronize functional edits after compile, tests and the Skill quick validator pass. Do not create or update other client installations implicitly.
