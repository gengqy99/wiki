# 热记忆缓存 (Hot Context)

> 每次 `ingest` / `promote` / `lint` 结束后滚动覆写，硬性上限 **≤500 词且 ≤80 行**，供新会话低 Token 秒级恢复上下文。

## 近期活跃线程 (Active Threads)
- 通过 `/wiki-promote` 归档首篇问答沉淀 [[llm-wiki-core-philosophy|LLM Wiki 的核心思想与哲学]]，系统提炼五大哲学支柱并辨析“摄入复利 vs 探索复利”与“人机分工 vs 契约治理”边界，已挂接至主题枢纽 [[knowledge-management|知识管理与个人维基]]。
- 先前已完成奠基资料 [[karpathy-llm-wiki|LLM Wiki：基于大语言模型的个人知识库范式]] 的端到端摄入，激活 `knowledge-management` 与 `ai-agents` 两个领域。

## 待审与争议队列 (Review & Disputed)
- 当前无 `review_needed: true` 或 `status: disputed` 页面。

## 最近触达簇 (Recently Touched)
- **专题产出**：[[llm-wiki-core-philosophy|LLM Wiki 的核心思想与哲学]]
- **主题枢纽**：[[knowledge-management|知识管理与个人维基]]
- **文献摘要**：[[karpathy-llm-wiki|LLM Wiki：基于大语言模型的个人知识库范式]]
- **核心概念**：[[llm-wiki|LLM Wiki 范式]]、[[retrieval-augmented-generation|检索增强生成 (RAG)]]、[[memex|Memex 联想记忆库]]
- **关键实体**：[[andrej-karpathy|Andrej Karpathy]]、[[obsidian|Obsidian]]、[[qmd|qmd]]

## 下一步待探问题 (Open Questions)
- 后续引入更多 PKM、Agent 记忆系统或向量 RAG 架构文献，对照验证 [[llm-wiki|LLM Wiki 范式]] 与 [[retrieval-augmented-generation|检索增强生成 (RAG)]] 在不同规模与更新频率下的实证边界。
- 随着 `ai-agents` 领域新增更多概念与实体（当前 3 个非产出页 / 共 5 页含产出，关注非产出核心页增长），评估该领域主题枢纽的涌现时机。
