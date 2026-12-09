# 操作审计日志 (Wiki Log)

> 只追加（Append-Only）时间线记录，采用 `## [YYYY-MM-DD HH:MM] <ingest|promote|lint|maintain> | <标题>` 规范格式，便于脚本与 `grep "^## \[" wiki/log.md` 快速检索。请通过 `python3 scripts/wiki.py log` 追加新条目。

## [2026-12-08 19:36] maintain | 初始化 Stage 1 最小生产级闭环内核
- 建立引擎层与数据层物理隔离骨架、`.obsidian/` 安全白名单、双端 SSOT 与核心工具链。
- 涉及范围：仓库基础骨架（零测试数据污染）。

## [2026-12-09 09:34] ingest | LLM Wiki：基于大语言模型的个人知识库范式
- 摘要：封存并编译 Karpathy LLM Wiki 理念文档，新建文献摘要、3 篇核心概念、3 篇实体页与 knowledge-management 主题枢纽 MOC，登记 knowledge-management 与 ai-agents 领域。
- 涉及文件：`wiki/sources/karpathy-llm-wiki.md`, `wiki/concepts/llm-wiki.md`, `wiki/concepts/retrieval-augmented-generation.md`, `wiki/concepts/memex.md`, `wiki/entities/andrej-karpathy.md`, `wiki/entities/obsidian.md`, `wiki/entities/qmd.md`, `wiki/topics/knowledge-management.md`, `wiki/hot.md`, `wiki/overview.md`, `.agents/wiki-config.json`

## [2026-12-09 10:13] promote | LLM Wiki 的核心思想与哲学
- 摘要：归档 LLM Wiki 五大核心哲学支柱及摄入复利/探索回流、人机分工/契约治理边界辨析，并挂接至知识管理主题枢纽。
- 涉及文件：`wiki/outputs/llm-wiki-core-philosophy.md`, `wiki/topics/knowledge-management.md`
