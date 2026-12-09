---
title: "LLM Wiki 范式"
aliases:
  - "LLM Wiki 范式"
  - "LLM Wiki"
  - "大语言模型维基"
type: concept
summary: "以大语言模型持续编译和维护的持久化互链 Markdown 知识库范式，采用三层架构与 Ingest/Query/Lint 闭环，实现跨资料的知识复利。"
domains:
  - "knowledge-management"
  - "ai-agents"
status: active
created: "2026-12-09"
updated: "2026-12-09"
sources:
  - "[[karpathy-llm-wiki]]"
tags:
  - "llm-wiki"
  - "knowledge-architecture"
  - "pkm"
---

# LLM Wiki 范式

## 定义与核心机制 (Definition & Mechanism)

**LLM Wiki** 是由 [[andrej-karpathy|Andrej Karpathy]] 提出的一种个人及团队知识库构建范式：不再依赖查询时临时检索原始文件切片，而是由大语言模型（LLM Agent）在用户与原始资料之间**增量构建并持续维护一个持久化的结构化 Markdown 维基**（参见 [[karpathy-llm-wiki|LLM Wiki：基于大语言模型的个人知识库范式]]）。每当引入新资料时，LLM 并非简单建立检索索引，而是精读原文、提炼关键事实，并主动将其织入现有知识网络——更新实体页、修订概念与主题综述、标记新旧论断冲突，从而让知识“编译一次并持续保鲜”，转化为随资料与提问不断增值的**复利型知识资产（Compounding Artifact）**（[[karpathy-llm-wiki|LLM Wiki 原文]]）。

该范式之所以成立，核心在于**将知识库的簿记维护成本压降至近乎为零**：人类往往因交叉引用更新、摘要保鲜与一致性校对的负担增速超过收益而放弃传统维基，而 LLM 不会厌倦且可单次协同更新十余个页面（[[karpathy-llm-wiki|LLM Wiki 原文]]）。由此形成清晰的人机分工——人类负责资料策展、研究定向、提出好问题与最终思考，LLM 负责全部摘要、互链、归档与健康巡检，构成“**[[obsidian|Obsidian]] 是 IDE，LLM 是程序员，Wiki 是代码库**”的协同形态（[[karpathy-llm-wiki|LLM Wiki 原文]]）。

## 关键维度与应用场景 (Dimensions & Applications)

### 三层解耦架构 (Three-Layer Architecture)

1. **原始资料层（Raw Sources）**：经过策展的文章、论文、图片与数据文件集合，遵循**只读不可变（Immutable）**契约，LLM 仅读取不修改，作为全库真相源（Source of Truth）。
2. **维基编译层（The Wiki）**：完全由 LLM 生成和维护的 Markdown 目录，包含资料摘要、实体页、概念页、对比分析、全景概览与专题综述；人类阅读，LLM 写入并维持全库一致。
3. **契约规范层（The Schema）**：位于仓库根目录的规则文档（如 `CLAUDE.md` 或 `AGENTS.md`），定义目录结构、命名与写作约定以及各项操作工作流；由人类与 LLM 在使用过程中共同演进，是将通用模型约束为纪律严明的维基维护者的核心配置（[[karpathy-llm-wiki|LLM Wiki 原文]]）。

### 三大核心操作闭环 (Core Operations)

- **摄入（Ingest）**：将新资料放入原始目录后，由 LLM 阅读原文、提炼要点（可与人类讨论侧重点）、撰写摘要页、更新目录索引与全库相关概念/实体页（单篇资料常触达 10–15 页）并追加日志；支持逐篇人机协同精读或批量自动入库。
- **查询（Query）**：基于维基检索并综合生成带引用的回答（形式涵盖 Markdown 文档、对比表、Marp 幻灯片、matplotlib 图表或 Canvas）。关键洞见在于**高价值问答结果应回流沉淀为维基新页**，使探索思考与原始资料同样产生复利，而非消散在聊天记录中。
- **巡检（Lint）**：定期对维基执行健康检查，识别跨页观点冲突、已被新证据取代的过时论断、无入链的孤岛页、频繁提及但缺页的重要概念、缺失交叉引用及可通过外部检索补全的数据缺口。

### 渐进式导航与工具栈

- **双系统文件**：`index.md` 面向内容，按分类汇总全部页面链接与单行摘要，使 LLM 在中等规模（约百篇来源、数百页面）下无需复杂向量基础设施即可先查目录再按需钻取；`log.md` 面向时间线，采用统一前缀（如 `## [YYYY-MM-DD] ingest | Title`）的只追加记录，便于 Unix 工具解析与追踪近期演进（[[karpathy-llm-wiki|LLM Wiki 原文]]）。
- **按需扩展工具**：随规模扩大可引入 [[qmd|qmd]] 等本地混合搜索引擎（BM25/向量 + LLM 重排，支持 CLI 与 MCP）；结合 [[obsidian|Obsidian]] 的图谱视图、Web Clipper、本地化附件下载与 Git 版本控制形成完整工作台。

### 典型适用场景

- **个人成长与自我记录**：汇整日记、文章与播客笔记，持续构建关于健康、心理与目标的结构化个人画像。
- **中长期深度研究**：围绕单一主题在数周至数月内消化论文与报告，迭代演化核心论点。
- **伴读维基（Book Companion Wiki）**：逐章归档人物、主题与线索关系，以个人之力构建类似 Tolkien Gateway 般的互链伴读维基。
- **团队内部知识库与专题分析**：吸收 Slack 讨论、会议纪要、项目文档与客户访谈，亦适用于竞品分析、尽职调查、课程笔记与旅行/爱好深挖（[[karpathy-llm-wiki|LLM Wiki 原文]]）。

## 与相关概念的边界 (Relations & Distinctions)

| 对比维度 | [[llm-wiki\|LLM Wiki 范式]] | [[retrieval-augmented-generation\|检索增强生成 (RAG)]] |
| :--- | :--- | :--- |
| 知识加工时机 | **摄入时预编译**并持续更新，维护持久化互链结构 | **查询时临时检索**原始分块并现场拼接答案 |
| 知识累积效应 | 强复利：交叉引用、冲突标记与综述随每次摄入与查询沉淀 | 无结构化累积：每次复杂综合提问都需从零重新推导 |
| 基础设施复杂度 | 纯文本 Markdown + Git + `index.md` 起步，规模扩大后按需接 [[qmd\|qmd]] | 通常依赖切片、向量化与检索管线 |

- 与 [[memex|Memex 联想记忆库]] 的思想渊源：[[llm-wiki|LLM Wiki 范式]] 延续了 Vannevar Bush“私人策展、文档间关联轨迹与文档本身同等重要”的理念，并借助 LLM 解决了当年无人承担持续维护的核心难题（[[karpathy-llm-wiki|LLM Wiki 原文]]）。
- **抽象模式而非僵化实现**：原文特别强调该范式具有高度模块化，具体目录结构、Schema 规范与工具链应结合领域需求与所选 Agent 协作定制（[[karpathy-llm-wiki|LLM Wiki 原文]]）。

## 参考来源

- [[karpathy-llm-wiki|LLM Wiki：基于大语言模型的个人知识库范式]]
