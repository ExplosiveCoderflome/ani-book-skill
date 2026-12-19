<div align="center">

# Ani Book Skill

**Start with a premise or pick up a half-written novel in English or Chinese.**

[Try four continuity checks](docs/examples/signal-room/README.md) · [Resume a Chinese serial](docs/examples/continuation.md) · [Download the latest release](https://github.com/ExplosiveCoderflome/ani-book-skill/releases/latest) · [Install](#quick-start)

[![Validate](https://github.com/ExplosiveCoderflome/ani-book-skill/actions/workflows/validate.yml/badge.svg)](https://github.com/ExplosiveCoderflome/ani-book-skill/actions/workflows/validate.yml)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](requirements.txt)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)

[Read the novel and see the detector result](#novel-sample) · [Quick start](#quick-start) · [Compatibility and catalog notes](docs/catalog.md) · [Novel pathway](#from-first-idea-to-a-finished-novel) · [Analysis pathway](#from-reference-analysis-to-writing) · [Style and humanization](#style-and-humanization) · [Changelog](docs/releases/release-notes.md) · [中文](README.md)

</div>

![ANI Book Skill editorial banner with book-page linework and a cobalt narrative thread](assets/workflow-hero.png)

Ani Book Skill is a **portable [Agent Skill](https://agentskills.io/specification) for long-form fiction in English and Chinese**. It organizes research, planning, prose, revision, and continuity into a resumable workflow, with artifacts stored in local Markdown / YAML files that you can read, edit, and back up.

**Your assistant writes and reviews. The Skill defines the workflow. Local tools verify state, versions and dependencies.** You can decide key settings yourself or delegate a defined scope to your assistant. Originals stay untouched and story findings point back to chapters and source lines.

## Can you spot all four problems?

Tom was buried on Monday. He came in for breakfast on Tuesday. Read [Signal Room](docs/examples/signal-room/README.md), then replay its annotated chapters from the repository root with Python 3.10+ and PyYAML.

```sh
python docs/examples/replay_takeover.py --english
```

The demo checks supplied evidence for character, object, knowledge and plot order. It runs locally without a model. For your own draft, the assistant reads the chapters, records short quotations and separates possible contradictions from missing evidence. [See how the checks work](references/reading-and-checks.md).

## Working with an existing manuscript

| Ask the assistant | What happens |
| --- | --- |
| “Preview my half-finished book before continuing.” | Check the chapter breaks in a UTF-8 TXT, Markdown file or chapter folder. Confirm the preview to create protected copies in a new workspace. Review each chapter before continuing. |
| “Resume the last reading batch and propose the next chapter.” | Recover the missing chapters, cite the ending and open questions, then suggest a plan without changing the manuscript’s approval status. |
| “What does Mae know at the start of chapter 15?” | Look up facts recorded by that point. Compare explicit disclosures to Mae with what the reader has seen. Missing evidence stays unknown. |
| “Keep changes 2 and 4 only.” | Compare the drafts, select numbered edits and save a separate candidate. Recheck if either file changes. |
| “Give me an ebook too.” | After whole-book review, `export-epub` generates a navigable EPUB from the same accepted chapters as the TXT. |

[Import and edit guide](references/author-manuscripts.md) · [Scene and reader checks](references/scene-and-reader-checks.md)

For point-of-view checks, record established fact IDs in `continuity/disclosures.yaml`, for example `F-001: {reader: 3, CHAR-02: 5}`. Use `novelctl.py knowledge "<book>" --chapter 5 --view CHAR-02` to see that character’s knowledge before chapter 5. Append `--phase after` to include that chapter. Replace the view with `reader` or `author` for the reader or established facts. Use the author’s plan separately for future constraints.

## Writing in English

> Use `produce-long-form-novel` to plan a standalone mystery in British English. Twenty years after the ferry closed, the ticket clerk still sells one single ticket every day. Use close third person and past tense. Aim for 70,000 words. Show me two directions first.

The [English fiction guide](references/english-fiction.md) covers readership, narrative distance, tense, dialogue, spelling and revision. You can discuss the project in Chinese and write the manuscript in English. The book keeps its language when the conversation changes.

For a new book, specify `--language en`. Older books with no language field retain Chinese counting rules. These commands assume a source checkout and an explicit commitment to **at least** 70,000 words over 35 chapters. Omit `--min-body-words` for approximate targets.

```sh
python scripts/novelctl.py init novels/last-crossing --title "Last Crossing" --language en
python scripts/novelctl.py set-ending novels/last-crossing --chapter 35 --min-body-words 70000
python scripts/novelctl.py status novels/last-crossing --measure-length
```

Only accepted chapters with committed continuity count. Headings and HTML comments are excluded. Contractions and hyphenated compounds count once. Em dashes separate words. Some internal ledger headers and diagnostics remain in Chinese and stay out of the exported manuscript.

## Novel sample

This was the starting premise for *书中末行*.

> A book restorer can hear the last sentence erased from every book.

In the first chapter, Ji Zhu hears a voice say “The remainder is on the bank” from a dockworkers’ ledger. It sounds exactly like her own. The Skill took that premise through volume planning, drafting, revision and chapter review. The Chinese manuscript currently reaches chapter 37 in the third volume, with **82,171 Chinese characters of prose**. [Read chapters 1–37 (TXT, Chinese)](docs/examples/书中末行/书中末行-第1至37章.txt)

The chapter 37 snapshot includes volume plans, drafts, revisions and payoff records. You can unpack it and inspect where chapter 38 was about to begin. [Workspace guide (Chinese)](docs/examples/书中末行/README.md) · [Download the snapshot (ZIP)](docs/examples/书中末行/书中末行-第37章工程快照.zip)

The screenshot shows one detector run on the opening passage of chapter 1. The tool reported **100%** in its “人工特征” (human-writing features) category for that excerpt.

![Detector result for the opening of chapter 1, showing 100% in the human-writing features category](docs/examples/书中末行/AI检测截图.png)

## Capabilities

| Your goal | What you get |
| --- | --- |
| **Start a novel** | Five opening seeds, two distinct brief previews, reader positioning, a story engine, and early volume plans. A selected direction can proceed directly. |
| **Find genre opportunities** | Public chart metadata snapshots, chart composition, and opportunity cards. Comparable dates support claims about change. |
| **Analyze a reference work** | Reading scope and coverage, segment notes, core reader promises, characters and relationships, structure, craft mechanisms, and traceable evidence. |
| **Use research in an original novel** | Mechanisms selected for the target story, an original transformation, bounded chapter references, and review of their actual effect. |
| **Write fanfic** | Continue from a fully documented chapter ending, or start a new story using authorized canon within the read scope. |
| **Maintain style and reduce template-like prose** | A book-level writing contract and character voice guidance, applied from the first draft through targeted revision and review. |
| **Serialize and revise** | Volume strategies, beat sheets, chapter plans, coherent prose, review, continuity commits, recovery, and stable exports. |
| **Develop a series or shared universe** | Cross-book assets, independent forks, shared update notices, canon timelines, and impact checks. |

## From first idea to a finished novel

**One idea is enough to begin.** Establish the reader experience, develop the book direction, and plan the current volume and chapter. Produce chapters within the approved scope, then review the ending and export the completed text.

```mermaid
flowchart TD
    idea["Enter the first idea"] --> choice["Choose a direction and key settings"]
    choice --> brief["Save the brief and novel workspace"]
    brief --> foundation["Story engine, world, cast, and style"]
    foundation --> volume["Volume strategy → current skeleton and beats"]
    volume --> plan["Chapter plan and context"]
    plan --> draft["Complete draft → constrained revision"]
    draft --> review{"Review result"}
    review -->|Repair needed| repair["Targeted repair or rewrite"]
    repair --> review
    review -->|Replanning needed| volume
    review -->|Safe to proceed| continuity["Commit continuity and recovery records"]
    continuity --> scope{"Current progress"}
    scope -->|Next chapter is authorized| plan
    scope -->|Next volume| volume
    scope -->|Approved range ends| checkpoint["Save a checkpoint and await further direction"]
    checkpoint -->|Update approved scope| scope
    scope -->|Book ending reached| closure["Review book closure with the author"]
    closure --> export["Validate stable chapters → export ordered TXT"]
```

| Stage | Your part | What the Skill produces or advances |
| --- | --- | --- |
| **1. Supply a starting point** | Describe a character, conflict, scene, or reading experience. | Five seeds if you have no idea; two briefs when exploring; direct reuse of a selected direction or explicit delegation. |
| **2. Set the direction** | Confirm or delegate the reader, genre, core reward, publication format, and content boundaries needed now. | `novel-brief.md`; durable production saves a `novels/<title>/` workspace with progress and the next action in `novel-state.yaml`. |
| **3. Build the foundation** | Establish the main thread, character choices, ending direction, and style preferences. | The story engine, `story-bible.md`, world and character documents, and an optional `writing-style.md`. |
| **4. Plan the current volume** | Confirm stage goals, major conflicts, and the production range. | Book-level volume strategy develops into the current skeleton, beat sheet, and chapter responsibilities. Near-term plans are concrete; distant plans remain flexible. |
| **5. Produce chapters** | Read, correct, or accept at agreed checkpoints; you can delegate a range. | Chapter plan → context → complete prose → revision → review. Repairs are reviewed again; structural problems return to planning. |
| **6. Sustain progress** | Give feedback and decide the next scope when the approved range ends. | Chapters cleared to proceed commit facts, promises, and character and relationship changes before the next chapter. Volume endings trigger payoff checks and rolling plans. |
| **7. Close the book** | Confirm the ending and any intentionally open questions. | The assistant compares the brief, story bible, volume plans, and continuity to check main-thread payoffs, character arcs, promises, and unresolved issues, then revises gaps. |
| **8. Accept and export** | Confirm the final prose and delivery scope. | Check chapter coverage, matching review versions, and continuity commits; resolve blockers, then export stable prose to TXT. |

**Completion means fulfilling the story's promises.** The main conflict and ending need a result, as do character and relationship changes. Outstanding promises should be paid off or deliberately left open by the author. The assistant reviews closure using the existing artifacts, the author confirms it, and the exporter checks and combines stable chapters.

**Delegate the whole book**

> Use `produce-long-form-novel` to write a complete English novel about a bookbinder who hears the last sentence cut from every book. Choose the remaining details, write through the ending, and deliver the full TXT.

The workspace preserves the original premise and the last accepted chapter across sessions. For a guided project, try the following request.

> Use `produce-long-form-novel`. My first idea is: … Guide me from opening to completion. Save a novel workspace, confirm key settings progressively, and work within the chapter ranges I approve. At the ending, review book closure and export TXT.

Resume with:

> Continue `novels/my-book/`. Read state and recovery records first, summarize progress, unresolved issues, and the next action, then proceed within existing authorization.

[Opening and settings](references/novel-brief.md) · [Book and volume planning](references/story-and-volume-planning.md) · [Workspaces and artifacts](references/artifact-contracts.md) · [Chapter production](references/chapter-production.md)

## From reference analysis to writing

### From source text to analysis delivery

**Decide what to read and why, then build evidence segment by segment.** Analyze a selected window or work through the full text in batches. Every conclusion retains its actual reading scope, supporting later analysis and creative use.

```mermaid
flowchart TD
    source["Provide authorized source text"] --> estimate["Estimate size; choose goal, depth, and scope"]
    estimate --> snapshot["Save source snapshot, fingerprint, and state"]
    snapshot --> lens["Compare reader promises; confirm the analysis lens"]
    lens --> notes["Read in batches → segment notes and coverage"]
    notes --> evidence["Check evidence, counterexamples, and uncertainty; build retrieval"]
    evidence --> sections["Overview → requested specialist sections"]
    sections --> cards["Distill mechanism cards and limits"]
    cards --> progress{"Agreed scope complete?"}
    progress -->|Unread material remains| notes
    progress -->|Current scope complete| delivery["Deliver conclusions, coverage, and gaps"]
    delivery -->|Extend analysis| notes
    delivery -->|Original fiction| original["Transform mechanisms → target book and chapter contracts"]
    delivery -->|Fanfic| fanfic["Check read boundaries → handoff and separate workspace"]
```

| Stage | Work | Saved results |
| --- | --- | --- |
| **1. Source and scope** | Provide authorized text, estimate length and tokens, and choose full or partial coverage plus structural, character, craft, or other goals. | `source-manifest.md`, the `source/` snapshot, and source fingerprints. |
| **2. Confirm the lens** | Compare evidence-backed core candidates, separate reader rewards from surface events, and confirm priorities and optional character tracking. | `analysis-state.yaml` and a confirmed `analysis-lens.md`. |
| **3. Read in batches** | Record events, choices, relationship changes, and promises within each window. | `notes/segment-NNN.md`, `coverage-map.md`, and optional `characters/` cards. |
| **4. Evidence and analysis** | Distinguish facts, inferences, and hypotheses; retain source anchors, counterexamples, and gaps. Build retrieval from notes, then create the overview and requested sections. | `evidence-ledger.md`, `uncertainty-ledger.md`, `sections/overview.md`, and specialist sections. |
| **5. Extract reusable mechanisms** | Explain why each works, its conditions, how to transform it, and what remains uncertain. | `pattern-cards.md`; original chapter integration also prepares validated `pattern-cards.yaml` and evidence references. |
| **6. Deliver, extend, or write** | Inspect coverage and remaining scope. Continue reading or choose original transfer, new fanfic, or continuation. | A resumable analysis workspace and a transformation plan or fanfic handoff for the chosen destination. |

**Completing a partial scope is labeled as partial analysis.** Full-text coverage requires actually reading the agreed full text. Further batches read existing state, the lens, and notes before taking the next `remaining_scope`. Expanded coverage or changed core conclusions trigger checks of affected summaries, cards, and creative references.

Start with:

> Use `produce-long-form-novel` to analyze this text I am authorized to use: `<file path>`. Estimate its size and agree on scope and priorities with me, then compare and confirm the core reader promise. Keep batch notes and evidence; deliver an overview, requested sections, reusable mechanisms, and coverage gaps.

Then continue with:

> Continue the remaining scope in `analyses/my-reference/`; or use its confirmed mechanisms to design original novel directions, explaining which reader rewards carry forward and how the cast and events will be rebuilt.

### Identify what sustains the reader's interest

Analysis starts with an authorized source, a reading scope, and a purpose. It compares candidate reader promises, keeping **the experience readers repeatedly seek** separate from **the events that deliver it**. Evidence, counterexamples, and counterfactual checks help identify which elements are essential.

Reusable results include:

- **Story engines:** why characters act, and how rewards and costs create a repeatable cycle.
- **Character and relationship mechanisms:** desire, choice, information gaps, changing relationships, and consequences.
- **Structure and pacing:** escalating conflict, information release, staged payoffs, and chapter endings.
- **Craft methods:** viewpoint, scene organization, distinct dialogue, and detail selection.
- **Evidence and limits:** where a conclusion comes from, how much was read, its prerequisites, and its failure conditions.

Dimensions follow the genre and source evidence. Analysis does not require every book to use the same power ladder or relationship model. Notes and cards are searchable; conclusions retain their sources and coverage, with facts, inferences, and hypotheses kept distinct.

### Three creative uses for the same research

| Mode | What carries forward | How it proceeds |
| --- | --- | --- |
| **Original mechanism transfer** | Abstract principles, reader rewards, and operating conditions | Rebuild the cast, world, and events; put the transformed mechanism into the target chapter contract. |
| **New fanfic story** | Established characters and setting within the read scope | Define the starting point and new-story boundaries in a separate novel workspace. |
| **Fanfic continuation** | A fully documented ending and its unresolved promises | Complete a handoff, then continue with a step that has not already happened. |

Handoffs and references pin the analysis they use. **A changed core conclusion invalidates the old handoff even when the original text is unchanged.** Sources are checked again before production continues.

[Analysis workflow](references/book-analysis.md) · [Retrieval and evidence](references/book-analysis-retrieval.md) · [Research into original fiction](references/analysis-to-novel.md) · [Fanfic workflow](references/fanfic.md)

## Style and humanization

The project's approach to a writing-style engine is an editable **book-level style contract**: narrative distance, character voice, dialogue, rhythm, detail, and clear permissions for observations versus targeted edits.

Style can come from the author's own samples, accepted chapters, explicit preferences, or transferable methods in authorized analysis. Each book keeps a `writing-style.md` snapshot; reusable cards live in private `styles/`. Style configuration is optional at the beginning and can develop after the first chapters.

`Effective style → first-draft application → one constrained revision → review against the same contract → targeted repair`

Humanization focuses on clusters of templated language, vague explanation, converging character voices, and scenes that fail to progress. Edits need concrete evidence and preserve effective passages. Observation-only rules remain the author's decision. Corrections are saved with their scope—wording, expression, or story settings—for later chapters to read.

### Add methods from GitHub

You can explicitly ask your assistant to obtain writing-style or humanization Skills:

`Register source → fetch candidate → pin version and verify content → review rules → author confirmation → local book snapshot`

Candidates stay in a private directory with checks for file boundaries, content digests, and size. Updates retain the current version until reviewed; chapter production uses local snapshots. Prose evidence determines whether a rule helps. Detector scores are not the sole acceptance criterion.

[Style contract](references/style-engine.md) · [Chinese-fiction revision](references/chinese-novel-humanization.md) · [GitHub Skill sources](references/remote-skill-sources.md)

## Sustaining a long novel

Along the [first-idea-to-completion pathway](#from-first-idea-to-a-finished-novel), these checks apply to each chapter cycle:

| Stage | Current support |
| --- | --- |
| **Opening decisions** | Confirm high-impact choices progressively and reuse accepted directions and delegation. |
| **Chapter context** | Combine the plan, previous prose ending, brief, style, and relevant continuity; report missing required sources. |
| **Review and acceptance** | Bind acceptance to prose and contract versions; protect accepted prose and save old content before approved replacement. |
| **Changes and repair** | Invalidate outdated reviews after upstream regeneration; review repairs again and stop for structural replanning. |
| **Continuity and recovery** | Track facts, promises, resources, character state, and relationships; use state, recovery records, and checkpoints to resume. |
| **Volumes and export** | Assign chapters to volumes explicitly; export committed prose with matching accepted versions in numeric chapter order. |

The current chapter commits continuity before the next begins. Older workspaces support previews, backups, and explicit migration. YAML and accepted Markdown retain their respective authority; SQLite indexes and reader views are rebuildable.

Series projects can also extract private assets from accepted work. `fork` keeps an independent book version; `sync` tracks shared updates or conflicts. Author approval or active delegation governs shared canon publication, with timeline and impact checks supporting decisions.

[Chapter production](references/chapter-production.md) · [Review and repair](references/quality-and-repair.md) · [Recovery](references/auto-director-and-recovery.md) · [Cross-book assets and canon](references/cross-book-asset-graph.md)

## Quick start

For previews, give the assistant access to [SKILL.md](SKILL.md) and its references. You can also download the packaged Skill from the [latest Release](https://github.com/ExplosiveCoderflome/ani-book-skill/releases/latest).

### 1. Install in a writing project

For previews, give the assistant access to [SKILL.md](SKILL.md) and its references. Managed writing requires file access, **Python 3.10+ and PyYAML 6.x**. Without execution tools, keep work as previews or separate candidates. State verification and final export require the scripts. Local writing needs no additional model key.

Extract `produce-long-form-novel.zip` into the project's chosen `skills/` directory. The archive contains the named folder. Avoid duplicate installations. Gemini CLI may skip skills in an untrusted project. Its user-level alternative is `~/.agents/skills/`.

| Client | Installed entry point relative to the writing project |
| --- | --- |
| [Codex](https://learn.chatgpt.com/docs/build-skills) or [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `.agents/skills/produce-long-form-novel/SKILL.md` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `.claude/skills/produce-long-form-novel/SKILL.md` |
| Other Agent Skills clients | Place the entire `produce-long-form-novel/` folder in the client's skills directory |

For an extracted archive, run `python -m pip install -r ".agents/skills/produce-long-form-novel/requirements.txt"` from the writing project using the assistant's Python environment. Substitute `.claude` for `.agents` for Claude Code.

To install or update from source, run these commands at the repository root with your target directory. Updates preserve files unique to the destination.

```sh
python -m pip install -r requirements.txt
python scripts/sync_skill_mirror.py sync . "../my-writing/.agents/skills/produce-long-form-novel"
python scripts/sync_skill_mirror.py check . "../my-writing/.agents/skills/produce-long-form-novel"
```

`in_sync: true` confirms the source runtime files match. Build a distributable archive with `python scripts/sync_skill_mirror.py package . dist/produce-long-form-novel.zip`. Books, private libraries, tests and developer docs stay outside the package.

**Switching clients** — Stop the previous writer. Open the same project and ask the new assistant to check state, the last accepted chapter and approvals before resuming. Old `codex_delegated` publishing rights require [explicit renewal](references/cross-book-asset-graph.md) for cross-client use. Installation paths follow the linked client docs. The two-chapter handoff test exercises independent script installations. Actual writing depends on client version, model and file permissions.

### 2. Describe the work you want

| Starting point | Example for your assistant |
| --- | --- |
| No idea | “Use `produce-long-form-novel`. I have no idea yet; give me five opening seeds.” |
| Selected direction | “Use `produce-long-form-novel` to create a novel from this selected direction. Recommend the remaining settings: …” |
| Reference analysis | “Analyze this text I am authorized to use. Estimate its size, confirm the scope, and compare its core reader promises.” |
| Original adaptation | “Design original directions from this analysis. Rebuild the cast and world, and explain which mechanisms carry over and how they change.” |
| Fanfic | “Continue from the last fully documented ending in this authorized analysis. Check the handoff conditions first.” |
| Style and humanization | “Distill a style contract from my samples. Check character voices and templated expression, showing evidence and suggested treatment.” |
| External methods | “Find GitHub humanization Skills suitable for Chinese fiction. Verify and review candidates, then propose useful rules.” |
| Serialization | “Continue `novels/my-book/`. Check state first, then finish prose, review, and continuity serially within the approved range.” |
| Export | “Check `novels/my-book/` and export stable chapters with matching accepted versions to TXT in order.” |

An explicit no-idea request starts with five seeds; direction exploration compares two briefs. **A concrete selected direction, a complete brief, or direct-production delegation reuses existing decisions and proceeds.** Artifacts are saved after durable workspace production is requested or confirmed; early exploration can remain in the conversation.

<details>
<summary><strong>Existing workspaces: common inspection and export commands</strong></summary>

These examples assume a source checkout. For an installed Skill, use the full path to its scripts and supply the author’s workspace path.

```powershell
$book = 'novels/my-book'
python scripts/novelctl.py status $book --format markdown
python scripts/novelctl.py next $book
python scripts/novelctl.py validate $book
python scripts/novelctl.py export $book --dry-run
python scripts/novelctl.py export $book
```

Preview an older workspace migration with `python scripts/novelctl.py migrate $book --dry-run`. Tools inspect, maintain, and export; your assistant carries out creative steps. See [SKILL.md](SKILL.md) and the [artifact contracts](references/artifact-contracts.md).

</details>

## Files, privacy, and project scope

```text
SKILL.md                 Portable workflow entry point
references/              Planning, analysis, style, chapters, recovery, and asset contracts
scripts/                 State, validation, retrieval, candidate checks, and export
apps/workspace-reader/   Retired web reader prototype
docs/                    Release history and bounded quality self-checks
novels/                  Private novel workspaces
analyses/                Private reference analysis, sources, and evidence
styles/                  Private reusable style cards
trends/                  Private chart snapshots and research
libraries/               Private cross-book assets and shared canon
```

This checkout ignores manuscripts, source texts, research and private assets by default, with additional rules for environment files, keys, and backups. Check ignore rules separately in other projects. Authors can edit files directly and the workflow protects user edits and checks downstream invalidation. Token reporting distinguishes exact, estimated, and runtime-unavailable usage without presenting character counts as measured tokens.

The active assistant plans, writes and reviews. Python validates state, retrieves material, and exports chapters. Authors can read and edit manuscripts and reference analyses directly in their local workspaces. The project draws on long-form production experience from [AI-Novel-Writing-Assistant](https://github.com/ExplosiveCoderflome/AI-Novel-Writing-Assistant).

Chart research uses public metadata. Reference analysis uses authorized text and retains sources, scope, and evidence. Original work transfers abstract mechanisms; fanfic stays within the read scope. Humanization preserves facts, character goals, and author choices, with outcomes judged through prose and feedback.

[Full Skill rules](SKILL.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Apache License 2.0](LICENSE)

## Latest update

### 2026-12-19

- **Added**　Resume reading an existing manuscript in batches, trace recorded events, select individual changes and export a verified book as TXT or EPUB.
- **Improved**　[English fiction](#writing-in-english) supports word targets and a dedicated line edit. [Portable installations](#quick-start) check the previous accepted chapter during handoff.
- **Fixed**　Rebuilding an earlier chapter no longer appends full ledgers containing later events.

See the [changelog](docs/releases/release-notes.md) for the full history.
