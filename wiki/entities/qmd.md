---
title: "qmd"
aliases:
  - "qmd"
  - "qmd 本地 Markdown 搜索引擎"
type: entity
summary: "面向 Markdown 文件的端侧本地搜索引擎，支持 BM25 与向量混合检索及 LLM 重排，提供 CLI 与 MCP 接口以支撑大规模 LLM Wiki 检索。"
domains:
  - "knowledge-management"
status: seed
created: "2026-12-09"
updated: "2026-12-09"
sources:
  - "[[karpathy-llm-wiki]]"
tags:
  - "search-engine"
  - "markdown"
  - "mcp"
---

# qmd

## 实体概述 (Overview)

**qmd**（开源仓库：[tobi/qmd](https://github.com/tobi/qmd)）是一款专为 Markdown 文件设计的端侧本地搜索引擎。在 [[llm-wiki|LLM Wiki 范式]] 中，当知识库规模超越单靠 `index.md` 目录即可高效导航的中等体量后，[[andrej-karpathy|Andrej Karpathy]] 将其推荐为代表性的本地检索扩展工具（参见 [[karpathy-llm-wiki|LLM Wiki：基于大语言模型的个人知识库范式]]）。

## 关键事实与架构特征 (Key Facts & Attributes)

- **端侧混合检索与重排**：完全在本地设备运行，融合 BM25 词法检索、向量语义检索与 LLM 重排（Re-ranking），兼顾精确词项匹配与语义召回（[[karpathy-llm-wiki|LLM Wiki 原文]]）。
- **双通道智能体集成**：同时提供命令行界面（CLI，便于 LLM Agent 通过 Shell 直接调用）与 MCP 服务器（Model Context Protocol，便于 Agent 作为原生工具调用）（[[karpathy-llm-wiki|LLM Wiki 原文]]）。
- **渐进式引入定位**：属于可选的 CLI 工具层——小型或中等规模维基可直接依赖 `index.md` 目录，仅在页面规模持续膨胀、需要专业全文/语义检索引擎时按需启用（[[karpathy-llm-wiki|LLM Wiki 原文]]）。

## 在知识网络中的关联 (Connections)

- **核心概念**：[[llm-wiki|LLM Wiki 范式]]、[[retrieval-augmented-generation|检索增强生成 (RAG)]]
- **相关实体**：[[andrej-karpathy|Andrej Karpathy]]、[[obsidian|Obsidian]]

## 参考来源

- [[karpathy-llm-wiki|LLM Wiki：基于大语言模型的个人知识库范式]]
