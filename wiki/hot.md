# 热记忆缓存 (Hot Context)

> 每次 `ingest` / `promote` / `lint` 结束后滚动覆写，硬性上限 **≤500 词且 ≤80 行**，供新会话低 Token 秒级恢复上下文。

## 近期活跃线程 (Active Threads)
- 完成首篇奠基资料 [[karpathy-llm-wiki|LLM Wiki：基于大语言模型的个人知识库范式]] 的端到端摄入与编译，激活 `knowledge-management` 与 `ai-agents` 两个领域，并在 `knowledge-management` 簇达到 5 页后涌现首个主题枢纽 [[knowledge-management|知识管理与个人维基]]。

## 待审与争议队列 (Review & Disputed)
- 当前无 `review_needed: true` 或 `status: disputed` 页面。

## 最近触达簇 (Recently Touched)
- **主题枢纽**：[[knowledge-management|知识管理与个人维基]]
- **文献摘要**：[[karpathy-llm-wiki|LLM Wiki：基于大语言模型的个人知识库范式]]
- **核心概念**：[[llm-wiki|LLM Wiki 范式]]、[[retrieval-augmented-generation|检索增强生成 (RAG)]]、[[memex|Memex 联想记忆库]]
- **关键实体**：[[andrej-karpathy|Andrej Karpathy]]、[[obsidian|Obsidian]]、[[qmd|qmd]]

## 下一步待探问题 (Open Questions)
- 后续引入更多 PKM、Agent 记忆系统或向量 RAG 架构文献，对照验证 [[llm-wiki|LLM Wiki 范式]] 与 [[retrieval-augmented-generation|检索增强生成 (RAG)]] 在不同规模与更新频率下的实证边界。
- 随着 `ai-agents` 领域新增更多概念与实体（当前 3 页，距 MOC 阈值差 1 页），关注该领域主题枢纽的涌现时机。
