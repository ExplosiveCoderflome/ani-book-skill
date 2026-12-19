# 通用技能验证记录

2026 年 12 月 19 日 · Windows，Python 3.12 · [实施方案](../plans/2026-12-19-portable-agent-skill.md)

## 安装包与客户端

执行 `python scripts/sync_skill_mirror.py package . dist/produce-long-form-novel.zip`。初次通用化包内共 47 个文件，顶层为 `produce-long-form-novel/`。解压目录通过 `skills-ref 0.1.1 validate` 和本机 Skill 快速校验。初次通用化入口按 `cl100k_base` 计算为 4,681 个 token，其他分词器的结果会不同。

| 检查项 | 结果 | 范围 |
| --- | --- | --- |
| Codex CLI 0.114.0 | 通过 | 新建临时 Git 项目和空白用户目录。通过 [App Server](https://learn.chatgpt.com/docs/app-server) 的 `skills/list` 确认启用项目下 `.agents/skills/produce-long-form-novel/SKILL.md`，无解析错误 |
| Gemini CLI 0.74.1 | 用户级通过 | 临时用户目录的 `.agents/skills/` 被 `gemini skills list` 识别并启用。未受信任的项目目录被跳过，未修改信任设置 |
| Claude Code | 仅验证目录结构与本地脚本 | 本机 1.0.89 缺少技能验证命令，临时安装新版客户端未成功。尚未验证真实发现和调用 |
| 无客户端界面配置 | 通过 | 第二份安装去掉 `agents/`，未设置 `CODEX_HOME` 或 `PYTHONPATH`，从含空格及中文的作者项目调用脚本 |

未让任何客户端调用模型生成正文，未上传书稿，未使用真实用户工作区。客户端发现、脚本互操作与生成质量是三项不同的验证。真实跨模型续写仍待独立试写。

## 中英文版本复验

加入英文指引与计数模块后，安装包共 49 个文件，入口按 `cl100k_base` 计算为 4,847 个 token。Codex CLI 再次从独立项目中发现并启用技能。英文版使用 `init --language en`，旧书仍默认中文。部分内部台账表头和诊断信息保持中文。

另在临时项目用两份解压目录串行写入原创英文样稿 *Last Crossing*。第一章 190 词，第二章 230 词。第二个目录成功恢复并读取前章定稿。回到第一份安装运行 `finish-book`，通过 350 词下限和版本校验。导出文件共 420 个正文词，标题、标点、章节顺序和正文均与验收版本一致。该样本用于核验脚本，不能证明不同客户端的长篇文风一致。

[英文回归测试](../../tests/test_workflow_integrity.py)另覆盖标题、编辑注释、缩写、连字符、带重音人名、词数差额、单位冲突、修改最低篇幅后旧验收失效，以及分章和全本导出一致性。

## 可复现检查

在源码根目录运行 `python -m unittest discover -s tests -v`。以下是覆盖本次变更的关键用例。

- [独立安装与交接](../../tests/test_portable_installation.py)生成两次 ZIP 并逐字节比较。第一份安装初始化作品并完成第一章，第二份读取状态并完成第二章，再由第一份核对收束和交付。测试正文是固定样本。检查顺序、范围、验收稿和无意外落盘。
- [交接版本](../../tests/test_workflow_integrity.py)在独立副本分别修改或移除定稿、审校、差分。要求装配失败时保留已有文件，重审及重新提交后拒绝沿用旧上下文，重建后可续写。
- [共享资产](../../tests/test_asset_graph.py)覆盖历史委托只读、重新委托、撤销、候选自授权、跨命名空间发布和快照回传。拒绝发布时保留原始库与工作区。
- [主线装配](../../tests/test_mainline_context.py)覆盖缺失及冲突卷号、预算不足、空锚点、既有作者文件保护和合法重新装配。

CI 配置覆盖 Ubuntu 的 Python 3.10、3.12 与 Windows 的 Python 3.12。本次本机验证不代表远程 CI 已运行。
