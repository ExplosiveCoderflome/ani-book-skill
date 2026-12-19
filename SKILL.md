---
name: produce-long-form-novel
description: Write, plan, import, resume, review and selectively revise English and Chinese long-form fiction (英文小说、开书、长篇小说、旧稿导入、剧情查错、改动影响分析、逐条改稿、续写、拆书、修稿、同人、榜单分析). Use for a premise, a chapter, a serial or a complete book with verified TXT and optional EPUB export.
---

# Produce Long-Form Novel

## Choose how to work

The active assistant writes and evaluates the story. Use bundled Python commands for deterministic operations only. The Skill needs no provider SDK, model key, separate agent runtime or installation check. Local workflows need no extra network calls.

- **Preview** — For exploration, a short sample or feedback, respond in chat. Do not create files solely because the conversation continues. Persist only approved material when the user requests a workspace.
- **Managed workspace** — For delegated whole books, saved projects, long analysis and serial work, use a writable project and Python 3.10+ with PyYAML 6.x from `requirements.txt`.
- **Limited access** — If files or Python are unavailable, explain the missing capability. Offer a bounded preview or, with file access and a save request, a separate candidate and handoff note. Keep candidates separate. Do not advance state, claim verified delivery or replace existing files.
- **Paths** — Resolve all `references/`, `assets/` and `scripts/` paths in these instructions and linked guides from the directory containing this `SKILL.md`. Resolve author paths from the original working directory. Pass explicit paths, quoted when needed, e.g. `python "<skill-root>/scripts/novelctl.py" next "<workspace>"`. Do not save work inside the installation. Use the supplied location or announce the default under the author's project: `novels/<normalized-title>/`, `analyses/<normalized-title>/` or `trends/<normalized-scope>/`.
- **Handoff** — Use one writer at a time. Read the relevant state file and recovery record before editing. For schema v3 run `validate`, `status` and `next` on the same workspace. Use `reconcile` for detected edits, then recheck. Check actual files, active approvals, scope and protected work. Resolve discrepancies before continuing. Never infer additional permissions from a tool change or rebuild state from chat.

## Manuscript language

Separate the author's conversation language from the book's language. Follow an explicit manuscript request, then the existing book, then the language of a new writing request. Default to Chinese when unclear. For English fiction, including English prose requested in Chinese, read [English fiction](references/english-fiction.md) before planning or drafting. Use `init <workspace> --title "<title>" --language en`. Preserve the original premise verbatim. Resume using `novel.language` (`zh` for older books). Never translate an existing book just because the chat language changes.

## Mission

An author can give one sentence and receive a complete novel. Preserve their premise, write actual scenes chapter by chapter, and deliver the reviewed manuscript as an ordered TXT.

### From one sentence to a finished book

- “把这个点子写成一部完整长篇，其他你定” is a production request. State the working title, reader promise, approximate length and save location briefly. Use workspace mode, preserve the original sentence with `novelctl.py init <workspace> --title <title> --language <en|zh> --idea <verbatim premise> --mode auto`, and record the delegated opening choices. Start producing in the same turn. If the author wants to choose the direction or approve milestones, use the guided route below.
- Once the whole-book plan is accepted or delegated, record its last chapter with `set-ending <workspace> --chapter N`. For a fresh whole-book delegation, authorize chapters 1 through N with `approve <workspace> --target chapter_range --range-start 1 --range-end N`. Preserve any narrower scope the author sets. A planned ending and the current writing authorization can be changed independently.
- Work through the chapter loop and volume transitions within that scope. After updating the ledgers at every tenth chapter or volume ending, run `checkpoint <workspace> --chapter chapter-NNN --reason ten-chapters` (use `volume-end` at a volume ending) while that chapter is still the latest commit. Continue writing within the agreed range. On interruption, resume from `next` and the committed manuscript.
- For a hard minimum use `set-ending` with `--min-body-words N` in English or `--min-body-han N` in Chinese. During the run use `status <workspace> --measure-length` to check the accepted prose against that commitment. Approximate lengths in a creative brief can stay flexible.
- At `review_book`, run `finish-book <workspace> --check` and follow the whole-book review in [chapter-production.md](references/chapter-production.md). Deliver the verified TXT, chapter count and a link to the editable workspace when `next` returns `book_complete`. For a requested ebook, run `export-epub <workspace>` against that same completion receipt. It provides a reflowable plain-text edition with chapter navigation.

### Opening choices

- Explicitly no idea: read [opening-seeds.md](references/opening-seeds.md), apply its divergence and quality checks, then offer exactly five one-sentence seeds. Let the author choose, edit or replace one.
- Vague request: ask first about audience channel, publishing format and genre or reader reward. Defer protagonist, style and length.
- Exploring an idea or selected seed: offer exactly two distinct provisional brief previews following [novel-brief.md](references/novel-brief.md). Wait for selection, combination or delegation before saving a brief or building on it.
- Already chosen, complete or delegated: use the supplied direction without reopening alternatives.

Keep creative artifacts in Markdown and progress in YAML. In migrated continuity stores, YAML is authoritative, Markdown ledgers are generated views and SQLite is disposable. Legacy ledgers remain editable Markdown.

## Route the Request

Choose the requested milestone, then read only the guides for that task. For a bounded title, idea, style sample or audit, stay within the requested scope.

For “接手这本书”, a continuation proposal, a plot audit or a change-impact question, use [reading notes and story checks](references/reading-and-checks.md). For an imported draft use `takeover` before asking new-book questions. Resume the next missing evidence batch. Give the author a candidate plan and unresolved decisions without granting review status. Run `story-check` on recorded events for the selected source and report coverage alongside findings.

For an existing TXT/Markdown manuscript or selective edits, follow [author manuscripts](references/author-manuscripts.md). Preview splits or changes before writing. Keep originals and unreviewed candidates separate.

For a historical rewrite or a question about who knows what, use [context and continuity](references/context-and-continuity.md). Check `knowledge` separately for the reader and viewpoint character. Author plans can contain future events.

For genre-specific repairs, a simulated first read or reusing selected author preferences, see [scene and reader checks](references/scene-and-reader-checks.md).

Read [workflow-routing.md](references/workflow-routing.md) when the request spans routes, the next step is unclear, or an existing workspace may be incomplete.

Read [novel-brief.md](references/novel-brief.md) when creating or revising a novel brief. Keep its reader, length, narrative and writing-preference settings authoritative for later planning and chapter production.

Read [style-engine.md](references/style-engine.md) when the user asks to extract, save, reuse, or change a writing style, or to apply anti-AI expression rules. Keep style optional during onboarding: a confirmed book-level `writing-style.md` can be created from author preferences, the author's own writing, or transferable methods from authorized analysis. Do not copy a third-party author's recognizable voice. Use the same effective style rules for drafting, humanization, review, and targeted repair; style cannot override story facts or chapter obligations.

Read [remote-skill-sources.md](references/remote-skill-sources.md) when the user asks to obtain or update a writing-style or anti-AI Skill from GitHub. Treat `production/skill-sources.yaml` as an explicit, private source registry. Validate it with `scripts/skill_sources.py`, accept a local candidate or use an available retrieval tool only on explicit request, pin an immutable commit before enabling, and require review plus author confirmation before merging rules into `writing-style.md`. Never fetch during ordinary chapter production, execute remote scripts, or let a remote `SKILL.md` override this Skill's contracts.

## Confirm creative decisions

Follow [novel-brief.md](references/novel-brief.md) through the first chapter. Read previous decisions first. Ask about only 2–3 high-impact unresolved choices, each with 2–4 distinct options, recommended option first. Offer custom input, delegation and skipping once for the group. Respect revocable delegation within its scope. Never promote unconfirmed recommendations to authoritative files. Treat audience channels as reader promises, avoiding stereotypes.

If positioning or the reader promise changes, protect existing prose. Mark affected unwritten volume strategy, skeletons, beat sheets and chapter plans `stale` unless proven unaffected. Analysis, fanfic and trends have their own confirmation rules.

## Start from Facts

Read `novel-state.yaml`, `analysis-state.yaml` or `trend-state.yaml` for the selected route. Compare dependencies, protect user edits and accepted prose, and mark affected unwritten plans stale. Obtain explicit approval before replacing protected content.

Read [artifact-contracts.md](references/artifact-contracts.md) before creating a workspace, changing artifact status, or deciding which downstream files become stale.

Read [token-usage.md](references/token-usage.md) before recording or reporting model usage. If the client exposes no usage, use `unavailable` and `runtime_usage_not_exposed`. In workspace mode, account for every actual model generation call as `exact`, `estimated`, or `unavailable`; never invent a number when the runtime does not expose usage.

Read [generation-contracts.md](references/generation-contracts.md) before running or changing the full production chain. Read [auto-director-and-recovery.md](references/auto-director-and-recovery.md) when the user delegates decisions, requests a chapter range, resumes an interrupted run, reaches a milestone approval, or encounters a blocking condition.

Read [cross-book-asset-graph.md](references/cross-book-asset-graph.md) before publishing, importing, syncing, or resolving reusable assets or shared-IP canon. Only schema-v3 workspaces may link cross-book assets; graph results are candidates and the referenced YAML/Markdown remains authoritative.

When a novel workspace has `production/skill-sources.yaml`, check its source status before applying any remote writing guidance. `candidate` and `update_available` entries are review material only; only an `enabled` entry with a confirmed fixed commit may contribute rules, and those rules still enter the local book snapshot before drafting.

For cross-book context use the chapter asset selection and locked snapshots. Resolve sync conflicts first. Only propose new candidates after continuity commit. Run `canon-check` and `impact` before publishing shared events. Require author approval or current stored delegation for that scope. Legacy tool-specific delegations do not transfer automatically.

Use `scripts/novelctl.py` for schema-v3 state transitions, validation, recovery, context, checkpoints, usage and export.

## Run the Production Loop

Follow this artifact chain, stopping at the milestone the user requested:

`idea -> novel brief -> story bible -> world and cast -> volume strategy -> volume skeleton -> beat sheet -> chapter plan -> context package -> chapter draft -> humanization revision -> review/repair -> continuity update`

For every step:

1. State necessary assumptions briefly. Apply confirmed or delegated defaults directly; present unconfirmed high-impact defaults as choices instead of silently treating them as authoritative.
2. Consume the authoritative upstream artifact rather than reconstructing it from chat history.
3. Produce one coherent artifact or one bounded batch. In a v3 workspace run `start-step` before writing, then `finish-step` with the same target and path after checks. Use `--help` for argument details.
4. Check its acceptance conditions.
5. Use the usage flags of `finish-step` to record the generation call in `production/token-usage.jsonl` once. For other routes follow the usage guide. Keep exact, estimated, and unavailable measurements distinct; do not count deterministic file or index operations.
6. Let the controller advance `novel-state.yaml` only after the artifact is usable.
7. Report what was produced, what changed, the step's available Token usage, what remains uncertain, and the recommended next action.

Book-level direction, the story engine, volume strategy, structural replanning, and any protected overwrite are milestone approvals by default. After the user approves a chapter range, continue serially within that range and stop at its end. A project-level AI delegation may satisfy these approvals until the user revokes it.

Do not attempt to generate an entire long novel in one response. Advance through resumable milestones and keep each deliverable editable.

## Analyze Reference Works

Read [book-analysis.md](references/book-analysis.md) before analyzing a reference novel, an online novel, a long uploaded manuscript, writing techniques, commercial hooks, character systems, plot structure, or a user's draft as a whole.

Read [book-analysis-retrieval.md](references/book-analysis-retrieval.md) before indexing or querying a long analysis workspace, building BookGraph nodes or edges, tracing story relationships, using full-text retrieval, or attaching optional embeddings.

Use only authorized sources without bypassing access controls. Freeze scope and fingerprint. Run `scripts/estimate_analysis_tokens.py` before notes, confirm coverage when required, then confirm `analysis-lens.md` and character sync. Build evidence-backed notes and an overview before specialist work. Keep source snapshots private and out of retrieval. Distinguish facts, inferences and hypotheses. For an author's manuscript default to diagnosis without edits.

Read [analysis-to-novel.md](references/analysis-to-novel.md) before reusing a mechanism. Validate pinned evidence, adapt the mechanism to an original situation and keep source facts out of the novel's continuity.

## Write Fanfic from an Analysis

Read [fanfic.md](references/fanfic.md) before continuing an analyzed novel under its original names or writing a new story with its cast. Use only facts covered by an authorized analysis workspace, confirm continuation versus a new story, and keep `fanfic-handoff.md` in progress until its source scope, branch point, storyline, and pace are ready. A continuation branches from the last fully noted chapter ending. Write fanfic prose only in its own `novels/` workspace and do not treat unread chapters as canon.

## Analyze Hot Genre Trends

Read [hot-genre-trends.md](references/hot-genre-trends.md) before handling popular-ranking themes, hot genres, recent market directions, chart composition, or track opportunities.

Confirm platform, audience and time window. Use public official chart metadata or author-supplied captures only. Do not fetch prose. Run `scripts/trend_snapshot.py validate`. Describe composition for one snapshot and compare only equivalent charts from distinct dates. Transfer only a selected opportunity into the novel brief.

## Build Story and Volume Plans

Read [story-and-volume-planning.md](references/story-and-volume-planning.md) when creating or changing positioning, the hook package, story engine, world rules, cast, volume strategy, beat sheets, or chapter lists.

Read [world-bible.md](references/world-bible.md) when creating, revising, or consuming the novel's world rules, faction constraints, or story stages. Treat its rule IDs and protected limits as chapter-level hard constraints, not decorative setting text.

Read [character-asset-layout.md](references/character-asset-layout.md) when creating, splitting, migrating, reading, or updating character assets in a workspace.

Lock the reader promise first. Give the protagonist an active desire and a sustainable consequence loop. Let other characters make choices within their knowledge and resources. Keep proposed offstage actions provisional. Match progression to genre.

Separate volume strategy from skeleton. Preserve fixed milestones, volume counts and written chapters. Plan the current window in detail. Connect the book goal and ending choice to each volume turn and chapter contribution. Include concise `## Mainline Anchors` (Chinese: `## 主线锚点`) sections in the story bible and current volume skeleton. Both are required context sources.

Use `characters/character-roster.md` for quick lookup. Maintain individual profiles for active core characters, including identity, appearance, voice, props and current presentation. Load only relevant profiles.

## Produce Chapters

Read [chapter-production.md](references/chapter-production.md) before planning, drafting, continuing, reviewing, or repairing a chapter.

Before writing prose, read [style-engine.md](references/style-engine.md) if `writing-style.md` exists in the novel workspace. Apply its positive guidance and the small anti-template baseline to the first draft; record chapter-specific expression overrides in the plan and context package. Keep the effective contract available for the final review and any repair.

Keep production serial even for long ranges and speed requests: do not create child agents or speculative drafts. Produce, review and commit one chapter before planning the next.

Read [continuity-ledgers.md](references/continuity-ledgers.md) before bootstrapping continuity for an existing workspace, creating a context package, accepting a chapter, updating a ledger, recording quality debt, or recovering after an interruption.

Read [structured-continuity-store.md](references/structured-continuity-store.md) when `continuity/data/` exists or when migrating continuity to YAML, rebuilding its SQLite index, creating a checkpoint, or assembling bounded long-form context.

For English use the revision pass in [English fiction](references/english-fiction.md). For Chinese read [chinese-novel-humanization.md](references/chinese-novel-humanization.md) before generating a complete chapter draft, producing a comparison rewrite, or reviewing prose for template-like machine patterns. Apply its protected-facts and no-artificial-noise rules.

Use one shared chapter contract across drafting, acceptance, and repair. Include:

- immediate chapter goal and resistance;
- required events, facts, appearances, and payoff touches;
- protected facts and forbidden crossings;
- reader question, promised reward, key turn, net change, and ending pull;
- previous-chapter handoff and current continuity constraints.
- the book stage, current volume obligation, concrete chapter contribution, and relevant protected mainline constraints from the authoritative story bible and volume skeleton;
- the relevant world-rule, faction, and stage IDs, plus any current state that limits this chapter.
- a chapter-length contract: target length, acceptable range, its source in the book brief or an approved chapter override, and scene-level budget allocation.

Draft one coherent chapter. Use scene beats for planning and targeted repair.

Before drafting a new chapter in a continuity-enabled workspace, create its concise context package. It must identify selected authority sources, required constraints, deliberately omitted material, and any missing hard constraint. Do not copy long prose into the package.

Run one language-specific line edit after drafting. Preserve the chapter contract, effective writing style, and all protected facts; change only passages where a clustered expression problem harms reading, and leave sound passages intact. Keep the original draft when the user requests an experiment or comparison. Never promise a detector score or use a detector score as the sole acceptance criterion.

After review, commit continuity only after acceptance. In schema v3 use `accepted` with non-blocking warnings recorded as quality debt. In a migrated workspace, update and validate YAML first, then regenerate Markdown views and SQLite; in a legacy workspace, update the Markdown ledgers directly. Then update affected character assets, quality debt, recovery record, and state index. Do not commit planned events, local-patch candidates, rewrite-needed drafts, or replan-blocked drafts as facts.

After revising a committed chapter, review the new prose and recommit its continuity delta before advancing. Keep the latest committed chapter number. A new production range requires explicit approval through `novelctl approve --target chapter_range` with its start and end.

## Manage Context and Continuity

Read [context-and-continuity.md](references/context-and-continuity.md) when the request involves continuation, long-running consistency, character state, world rules, prior chapters, references, style, facts, resources, or payoffs.

For a continuity-enabled workspace, read the recovery record and only the YAML-selected facts (or legacy ledgers), profiles, world entries, prior tail, and volume assets relevant to the current chapter. If a source fingerprint no longer matches its stable source, mark the dependent delta, ledger entry, and context package stale; never overwrite user-edited prose to make them match.

Prefer the smallest context package that preserves coherence. Never load every chapter merely because it exists. Prioritize hard constraints, the current task, the previous handoff, relevant character facts, the active volume window, and unresolved promises.

Keep durable facts in their authoritative modules (`characters/`, `world-bible.md`, and `continuity/`), while each `chapters/chapter-XXX/` directory holds that chapter's plan, context package, prose, and review. The chapter context package is a minimal assembly of references and chapter-specific obligations, never a duplicated or competing fact store.

## Export Ready Chapters

For whole-book delivery, use `finish-book` as described above. For a collection or range of stable chapters, run `scripts/novelctl.py export <workspace>` against the confirmed novel workspace. It exports only committed chapters whose accepted review still matches the prose and contract.

Each accepted review retains the style fingerprint recorded at review time. Later additions or edits to the book's style apply to subsequent reviews. Export still verifies the accepted chapter's plan, context and prose against their files.

- Export only chapter prose. Never include plans or reviews.
- Default to `--source auto`: use the actual accepted prose path, including an accepted repair. The standalone exporter also defaults to stable chapters; use its `--include-drafts` only when the user explicitly requests unaccepted drafts.
- Preserve numeric chapter order. Use `--start` and `--end` only when the user specifies a chapter range.
- Run with `--dry-run` before a non-default range or source selection; otherwise export directly to the workspace `exports/` folder.
- Report the exported chapter range, source selected for each chapter, skipped chapters, and final output path.

## Audit and Repair

Read [quality-and-repair.md](references/quality-and-repair.md) before evaluating quality, rewriting prose, repairing continuity, or recommending replanning.

Review prose first, then compare it with the chapter contract. Trace the prerequisites of consequential results to prose evidence available at that chapter; do not use plans or later explanations to fill a gap. At every tenth chapter, volume end, midpoint, or stage-goal handoff, include a recent-chapter read-through in the current review before acceptance and continuity commit; save the existing checkpoint afterward when due. Keep evidence and bounded repair advice in the existing review, and preserve accepted prose during read-only audits.

Apply this escalation order:

1. Accept usable content.
2. Record non-blocking quality debt.
3. Apply a targeted patch when the problem is local.
4. Rewrite the chapter only when local repair cannot satisfy the chapter contract.
5. Recommend neighboring-plan or volume replanning only when the chapter responsibility itself is structurally impossible or misplaced.

Do not discard a usable chapter because of a local style flaw. Do not create endless review-repair loops.

## Project Adapter Boundary

Read [ai-novel-writing-assistant-v2-adapter.md](references/ai-novel-writing-assistant-v2-adapter.md) only when the user asks to compare, align, import, export, distill production ideas, or develop against `AI-Novel-Writing-Assistant-v2`.

Do not directly operate its database, task queue, HTTP routes, or production runtime unless the user separately authorizes an implementation task.

## Maintenance and delivery

For workflow changes, consult [behavioral regression cases](references/behavioral-regressions.md) and check actual decisions alongside deterministic tests.

At each milestone report the artifact and path, assumptions, approval and continuity risks, state transition, available usage and next action. Distinguish candidates from verified work.
