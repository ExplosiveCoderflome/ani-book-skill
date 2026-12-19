# 生成步骤合同

## 目录

- 总体规则
- 步骤目录
- 章节循环
- 状态与失败
- Token 边界

## 总体规则

当前助手负责内容生成与创作判断。每个生成步骤必须消费权威上游、产出一个有界工件、执行验收、记录本次模型调用，然后才能把工件标为可用。确定性脚本不得代写创意内容，也不得通过关键词规则替代语义判断。

使用以下稳定状态：`missing`、`in_progress`、`ready`、`stale`、`blocked`。用户编辑和已验收正文优先于状态投影；不得为了恢复状态覆盖内容。

每步的必需依赖必须存在、就绪、批准且文件指纹一致；显式补充依赖不能移除必需上游。后续章节以连续性已提交章号承接。审校开始时锁定正文、计划、上下文和写法版本，结束时再次核对；输入改变时重启审校。通过验收的实际正文自动保护，旧审校不得沿用到新候选。旧工作区缺少审校版本绑定时，先重新审校，不补造历史批准。

## 步骤目录

| 步骤 ID | 必需上游 | 默认产物 | 核心验收 | 失败处理 |
| --- | --- | --- | --- | --- |
| `novel_brief` | 已确认或已委托的首轮选择 | `novel-brief.md` | 阅读承诺、故事发动机和关键确认状态明确 | 等待里程碑批准 |
| `story_bible` | 已批准简报 | `story-bible.md` | 全书目标、阶段因果、成长揭示与终局选择可执行，必需约束收于主线锚点 | 回到简报冲突点 |
| `world_and_cast` | 简报、故事圣经 | `world-bible.md`、`characters/` | 世界硬规则和活跃角色硬事实可引用 | 缩小范围或补硬约束 |
| `volume_strategy` | 书级资产 | `volumes/volume-strategy.md` | 每卷职责、阶段回报和升级关系明确 | 等待卷级批准 |
| `volume_skeleton` | 已批准卷战略 | `volumes/volume-XX.md` | 承接全书阶段，当前卷目标、转折条件与卷末接力明确，必需约束收于主线锚点 | 只重做当前卷 |
| `beat_sheet` | 当前卷骨架 | `volumes/volume-XX-beat-sheet.md` | 当前窗口节奏与回报分布明确 | 缩短规划窗口 |
| `chapter_plan` | 当前窗口、上一稳定章 | `chapters/chapter-XXX/plan.md` | 章节义务、读者体验及全书阶段—卷目标—本章变化关联明确 | 补计划，不写正文 |
| `context_package` | 章节计划、书级与当前卷主线、权威事实、可选跨书资产选择 | `chapters/chapter-XXX/context-package.md` | 必需主线来源与指纹可回读，裁剪项和缺口可解释；选中资产有固定快照和回读路径 | 缺硬约束或选中资产冲突时阻断 |
| `chapter_draft` | 计划、上下文包 | `draft.md` | 有可读正文并完成主要义务 | 无可用正文时阻断 |
| `humanization_revision` | 完整初稿、本章有效写法 | `draft-humanized.md` | 保留事实与合同，只修有证据的成簇表达问题 | 保留初稿并记录风险 |
| `chapter_review` | 最终正文候选、同一章节合同 | `review.md` | 正文先读、核对关键结果前提，再对照合同给出判定；到期附跨章连读证据 | 审查不可用记系统风险 |
| `chapter_repair` | review、保护清单 | 修订正文、更新 review | 局部一次、整章最多一次 | 可读则质量债，否则阻断 |
| `continuity_update` | 稳定正文、accepted 或安全 warning | delta、YAML/台账、recovery | 只提交已发生事实 | 失败时保持正文稳定、状态未提交 |

## 章节循环

用户批准一个章节范围后，对每章严格执行：

`计划 -> 最小上下文与有效写法 -> 整章初稿 -> 一次受约束表达修订 -> 同合同审查 -> 必要修复 -> 连续性提交`

当前章没有成为稳定事实源前，不得规划下一章、创建候选正文或让子代理预热。每十章或卷末创建检查点。

审校按 [质量审查与修复](quality-and-repair.md) 执行正文先读与关键结果前提核对；十章、卷末、卷中点或阶段目标交接的审校合并跨章连读。连读使用已提交正文与当前候选，记录在当前 `review.md`，完成判定与连续性提交后才保存既有检查点。不新增导演状态，不将检查点成功或字段齐全当作阅读效果通过。

使用跨书资产时，助手先创建可编辑的 `context-packages/chapter-XXX.assets.yaml`，再装配正文上下文。脚本只校验稳定 ID、锁定版本、本书快照、预算和冲突；不得从计划文本猜测资产，也不得自动采用共享更新。选中的同步冲突会阻断 `context_package`、`chapter_draft` 和 `chapter_review`。

通过 `novelctl finish-step` 完成 `chapter_review` 时，必须记录 `--review-decision accepted`、`repair_required` 或 `stop_for_replan`。`accepted` 直接进入连续性提交；`repair_required` 先进入修复并重新审校，只有取得 `accepted` 才提交；`stop_for_replan` 是结构性阻断。修复步骤默认第一次为局部修复、第二次为整章修复，超过两次不得继续重写，应记录质量债或进入明确重规划。

连续性提交后，助手可以把可复用结论写为 `production/asset-candidates/chapter-XXX/` 下的候选 YAML。该候选必须绑定已提交章节、正文 SHA-256 和证据；发布前仍由 `asset_graph.py verify-candidate` 与既有作者批准/委托规则校验。

共享 IP 的 `universe/event` 候选还必须先运行 `asset_graph.py canon-check` 与带显式 `--workspace` 的 `impact`。助手提出事件顺序、参与资产、因果与影响；脚本只校验端点、证据、顺序和受影响链接。影响风险不会自动改写正文、选择清单或快照，也不会阻断生产；只有已选同步资产的既有 `conflict` 会阻断。

## 状态与失败

使用已有拆书资源时，按 [analysis-to-novel.md](analysis-to-novel.md) 为当前章准备 `context-packages/chapter-XXX.references.yaml`。助手从本章目标选择机制，提出用途、原创改造、禁止元素和效果检查；`novelctl context` 校验来源及证据后加入独立预算的创作方法部分。来源失效或参考超限时先核对清单，不能用旧检索缓存继续生成，也不能把参考书内容当成本书事实。审校回看机制是否实际生效及是否过度相似。

- `continue_with_warning` 仅用作文字审校建议。可安全推进时，在 v3 命令中记录 `accepted` 并登记质量债。
- `local_patch_plan` 只允许一次局部修复。
- 局部修复不可行时最多升级一次 `rewrite_needed`。
- 只有 `stop_for_replan`、缺失硬约束、无可用正文、保护资产冲突或状态完整性错误停止全局链。
- 里程碑等待批准时，产物可以存在，但下游不得启动。

## Token 边界

每次真实模型调用独立记录。客户端未提供用量 时使用 `unavailable` 和 `runtime_usage_not_exposed`；不得用字符数伪造 Token。索引、校验、文件复制、状态迁移和导出不记 Token。
