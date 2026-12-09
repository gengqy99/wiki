---
title: "Memex 联想记忆库"
aliases:
  - "Memex 联想记忆库"
  - "Memex"
  - "Vannevar Bush Memex"
type: concept
summary: "Vannevar Bush 于 1945 年提出的私人策展知识存储构想，强调文档间的联想轨迹与文档本身同等重要，被视为 LLM Wiki 范式的思想源流。"
domains:
  - "knowledge-management"
status: seed
created: "2026-12-09"
updated: "2026-12-09"
sources:
  - "[[karpathy-llm-wiki]]"
tags:
  - "memex"
  - "history-of-pkm"
---

# Memex 联想记忆库

## 定义与核心机制 (Definition & Mechanism)

**Memex** 是 Vannevar Bush 于 1945 年提出的个人知识系统构想，核心愿景是打造一个**私人拥有、主动策展的知识存储库**，并在不同文档之间建立持久的**联想轨迹（Associative Trails）**（参见 [[karpathy-llm-wiki|LLM Wiki：基于大语言模型的个人知识库范式]]）。在这一理念中，文档之间的关联网络与文档内容本身具有同等价值。

## 关键维度与应用场景 (Dimensions & Applications)

- **与现代公共互联网的分野**：[[andrej-karpathy|Andrej Karpathy]] 指出，Bush 当年的构想更接近私密、由个人持续策展和编织关联的知识空间，而非后来演变成开放广播式网络的万维网（[[karpathy-llm-wiki|LLM Wiki 原文]]）。
- **历史上悬而未决的维护瓶颈**：Memex 构想在落地层面始终面临一个未能解决的核心问题——**究竟由谁来承担长期繁琐的关联维护与整理工作**（[[karpathy-llm-wiki|LLM Wiki 原文]]）。

## 与相关概念的边界 (Relations & Distinctions)

- 与 [[llm-wiki|LLM Wiki 范式]] 的承继关系：[[llm-wiki|LLM Wiki 范式]] 在精神上直接呼应 Memex 的私人策展与关联轨迹理念，并通过让大语言模型全权负责摘要、交叉引用更新、冲突标注与结构巡检，首次在工程上将维护成本降至近乎为零，从而补齐了 Bush 当年未能解决的维护者缺口（[[karpathy-llm-wiki|LLM Wiki 原文]]）。

## 参考来源

- [[karpathy-llm-wiki|LLM Wiki：基于大语言模型的个人知识库范式]]
