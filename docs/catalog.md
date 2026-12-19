# Catalog and compatibility

This page is the source of truth for the current public positioning. A directory may cache an older README or rewrite the summary. Check the linked [repository](https://github.com/ExplosiveCoderflome/ani-book-skill), [latest Release](https://github.com/ExplosiveCoderflome/ani-book-skill/releases/latest), and `SKILL.md` before installing.

## Current description

Ani Book Skill is a portable Agent Skill for long-form fiction in English and Chinese. It can import a half-written manuscript, resume reading in batches, trace plot evidence, check continuity against source lines, revise selectively, and export a verified book. Originals stay untouched and the author decides which changes to accept.

中文定位是面向中英文长篇的通用 Agent Skill。它能导入写到一半的小说，分批恢复阅读，按原文追踪伏笔和剧情证据，检查连续性。原稿保持不变，修改由作者决定。

## Compatibility claims

| Label | Meaning | Current evidence |
| --- | --- | --- |
| **Agent Skills format** | A client can discover a folder containing `SKILL.md` and read its Markdown resources | Package validation and relative-link checks pass |
| **Script portability** | The deterministic tools run without a provider SDK or model key | 123 local tests, paths containing spaces and non-ASCII characters |
| **Codex** | The current local development installation discovers and runs the Skill | Local mirror check and GitHub Actions Windows/Linux tests |
| **Gemini CLI** | The user-level directory layout has been discovered in a local test | Discovery test only, not a model-writing quality claim |
| **Claude Code** | The `.claude/skills/` layout and scripts are packaged | Directory and script test only. A full client discovery test is pending |
| **TypingMind** | TypingMind can import the public GitHub folder | Directory page instructions, not an independent writing-quality test |

Client discovery, script interoperability, and generated prose quality are separate claims. The Skill does not send manuscripts to a catalog or collect usage telemetry. Models, client versions, permissions, and the author's chosen workflow affect results.

## Public examples

- [Chinese manuscript takeover](examples/continuation.md) shows a 37-chapter annotated reading replay and a candidate Chapter 38 plan.
- [English continuity challenge](examples/signal-room/README.md) shows four evidence-backed findings from a two-chapter example.
- [Portable verification notes](qa/2026-12-19-portable-skill.md) record installation and handoff checks.

## Directory update policy

The repository metadata and README are authoritative. When a catalog page is stale, use its claim or contact route if available and provide the repository URL, the current Release URL, and this page. Do not describe a directory listing as official endorsement, user count, or model-quality certification.
