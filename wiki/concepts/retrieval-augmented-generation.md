---
title: "检索增强生成 (RAG)"
aliases:
  - "检索增强生成 (RAG)"
  - "检索增强生成"
  - "Retrieval-Augmented Generation"
  - "RAG"
type: concept
summary: "在查询时从原始文档集合中动态检索相关文本切片并交由大语言模型生成回答的范式，擅长即席检索但在长期个人知识累积上缺乏持久化编译。"
domains:
  - "ai-agents"
  - "knowledge-management"
status: seed
created: "2026-12-09"
updated: "2026-12-09"
sources:
  - "[[karpathy-llm-wiki]]"
tags:
  - "rag"
  - "information-retrieval"
---

# 检索增强生成 (RAG)

## 定义与核心机制 (Definition & Mechanism)

**检索增强生成（Retrieval-Augmented Generation，简称 RAG）** 是目前大语言模型处理外部文档集合最常见的使用模式：用户上传一批原始文件，系统在**查询时（Query Time）**通过检索机制（通常基于向量嵌入等检索基础设施）召回与问题相关的文档切片（Chunks），再由 LLM 依据这些片段现场生成回答（参见 [[karpathy-llm-wiki|LLM Wiki：基于大语言模型的个人知识库范式]]）。NotebookLM、ChatGPT 文件上传以及大多数文档问答系统均遵循这一范式（[[karpathy-llm-wiki|LLM Wiki 原文]]）。

## 关键维度与应用场景 (Dimensions & Applications)

- **即时文档问答**：适合快速上传一批文件后立即发起即席查询，免去前置手工整理。
- **在长期知识管理中的结构性局限**：[[andrej-karpathy|Andrej Karpathy]] 指出，纯查询时 RAG 缺乏跨提问的知识累积机制——每当提出一个需要综合多篇文档（例如五份资料）的微妙问题时，LLM 都必须在每次提问时重新定位碎片、从零重新推导并拼合结论，交叉引用、矛盾识别与演进中的综合观点均无法在底层持久留存（[[karpathy-llm-wiki|LLM Wiki 原文]]）。

## 与相关概念的边界 (Relations & Distinctions)

- 与 [[llm-wiki|LLM Wiki 范式]] 的核心区别：RAG 侧重于**查询时对原始文档的动态召回**；而 [[llm-wiki|LLM Wiki 范式]] 强调在**摄入时预编译**并维护一层持久化的互链 Markdown 维基，使综合理解与冲突标记持续累积，避免重复劳动（[[karpathy-llm-wiki|LLM Wiki 原文]]）。
- 与轻量化目录索引及 [[qmd|qmd]] 的关系：在中等规模知识库（约百篇资料、数百页面）下，基于内容目录 `index.md` 的分层阅读即可替代重型向量 RAG 管线；当编译态维基进一步扩容时，可引入 [[qmd|qmd]] 等本地 BM25/向量混合检索工具来检索**已编译的维基页面**，将检索能力与持久化编译优势结合（[[karpathy-llm-wiki|LLM Wiki 原文]]）。

## 参考来源

- [[karpathy-llm-wiki|LLM Wiki：基于大语言模型的个人知识库范式]]
