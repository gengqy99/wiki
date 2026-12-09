---
title: "Andrej Karpathy"
aliases:
  - "Andrej Karpathy"
  - "Karpathy"
  - "安德烈·卡帕西"
type: entity
summary: "AI 研究者与实践者，提出 LLM Wiki 个人知识库构建范式，倡导以 LLM Agent 持续编译并维护持久化互链 Markdown 知识库。"
domains:
  - "ai-agents"
status: seed
created: "2026-12-09"
updated: "2026-12-09"
sources:
  - "[[karpathy-llm-wiki]]"
tags:
  - "researcher"
  - "llm-wiki"
---

# Andrej Karpathy

## 实体概述 (Overview)

**Andrej Karpathy** 是 [[llm-wiki|LLM Wiki 范式]] 的提出者。他通过一份面向 AI 编程智能体（如 OpenAI Codex、Claude Code、OpenCode / Pi 等）直接复用的“理念文档（Idea File）”GitHub Gist，系统阐述了如何利用 LLM 将个人知识管理从查询时 [[retrieval-augmented-generation|检索增强生成 (RAG)]] 升级为持久化、可复利的维基编译体系（参见 [[karpathy-llm-wiki|LLM Wiki：基于大语言模型的个人知识库范式]]）。

## 关键事实与架构特征 (Key Facts & Attributes)

- **方法论倡导**：主张“人类负责策展、定向与提问，LLM 负责全部摘要、互链与簿记维护”，并用“[[obsidian|Obsidian]] 是 IDE，LLM 是程序员，Wiki 是代码库”概括其日常双屏协作方式（[[karpathy-llm-wiki|LLM Wiki 原文]]）。
- **个人工作流偏好**：在资料摄入（Ingest）环节倾向于**逐篇处理并保持人在回路（Human-in-the-loop）**——阅读模型生成的摘要、审阅跨页更新并引导模型把握论述侧重点，同时指出模式也兼容低监督的批量入库（[[karpathy-llm-wiki|LLM Wiki 原文]]）。
- **文档设计理念**：刻意将 `llm-wiki.md` 保持在抽象模式层而非绑定单一代码实现，鼓励用户直接将其交给各自的 LLM Agent，按领域与个人偏好协作实例化与演化 Schema（[[karpathy-llm-wiki|LLM Wiki 原文]]）。

## 在知识网络中的关联 (Connections)

- **核心概念**：[[llm-wiki|LLM Wiki 范式]]、[[retrieval-augmented-generation|检索增强生成 (RAG)]]、[[memex|Memex 联想记忆库]]
- **相关实体**：[[obsidian|Obsidian]]、[[qmd|qmd]]

## 参考来源

- [[karpathy-llm-wiki|LLM Wiki：基于大语言模型的个人知识库范式]]
