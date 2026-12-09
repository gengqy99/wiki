---
title: "LLM Wiki：基于大语言模型的个人知识库范式"
aliases:
  - "LLM Wiki：基于大语言模型的个人知识库范式"
  - "Karpathy LLM Wiki"
  - "llm-wiki"
type: source
summary: "Andrej Karpathy 提出的 LLM Wiki 理念文档，阐述以大语言模型持续编译和维护持久化 Markdown 知识库以替代纯 RAG 的三层架构与三类核心操作。"
domains:
  - "knowledge-management"
  - "ai-agents"
status: active
created: "2026-12-09"
updated: "2026-12-09"
raw_path: "raw/sources/2026-12-09-karpathy-llm-wiki.md"
raw_sha256: "e27819282128def559b0ce2f9d8728925b08b45c88969d0d1a66b4135a9d0aea"
source_url: "https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f#file-llm-wiki-md"
author: "Andrej Karpathy"
published: ""
tags:
  - "llm-wiki"
  - "pkm"
  - "knowledge-base"
---

# LLM Wiki：基于大语言模型的个人知识库范式

> [!abstract] 资料定位
> 原件归档：[[raw/sources/2026-12-09-karpathy-llm-wiki|LLM Wiki（Karpathy 原始档案）]]
> 作者：[[andrej-karpathy|Andrej Karpathy]] ｜ 原文形式：面向 LLM Agent 协作落地的开放式理念文档（Idea File / GitHub Gist）

## 核心摘要 (Executive Summary)

本文由 [[andrej-karpathy|Andrej Karpathy]] 撰写，提出了一种以大语言模型作为核心维护者的个人知识库构建模式——[[llm-wiki|LLM Wiki 范式]]。文章指出，传统的 [[retrieval-augmented-generation|检索增强生成 (RAG)]] 模式在每次提问时都从原始文档片段重新拼凑知识，缺乏累积与复利；而 LLM Wiki 让模型在用户与不可变原始资料之间持续编译和维护一组结构化、互链的 Markdown 页面，使知识“编译一次并持续保鲜”。全文系统勾勒了原始资料、维基编译层与契约规范（Schema）三层架构，定义了摄入（Ingest）、查询（Query）与巡检（Lint）三类核心操作，并提出以 `index.md` 与 `log.md` 支撑中等规模导航、以 [[qmd|qmd]] 等本地工具平滑扩展的务实路径，将人类从枯燥的簿记成本中解放出来，呼应并补齐了 [[memex|Memex 联想记忆库]] 当年未能解决的维护难题。

## 核心论断与证据 (Key Claims)

- **论断 1（从查询时检索转向持久化知识复利）**：主流文档问答（如 NotebookLM、ChatGPT 文件上传等 [[retrieval-augmented-generation|检索增强生成 (RAG)]] 工作流）在每次提问时重复检索切片、从零重新推导跨文档综合结论，知识无法沉淀；而 [[llm-wiki|LLM Wiki 范式]] 将新资料增量编译为持久化互链维基，交叉引用、矛盾标记与演进综述持续累积，形成复利型知识资产。
- **论断 2（人机分工与“IDE / 程序员 / 代码库”隐喻）**：人类放弃手写维基页面，专注于资料策展、探索方向与提出好问题；LLM 承担全部摘要、交叉引用、归档与一致性维护等“苦活”。实践中呈现为“[[obsidian|Obsidian]] 是 IDE，LLM 是程序员，Wiki 是代码库”的实时协同工作流。
- **论断 3（三层解耦架构）**：系统清晰划分为三层——只读不可变的原始资料层（Raw Sources，真相源）、完全由 LLM 读写维护的维基编译层（The Wiki），以及由人机共同演进的规则契约层（The Schema，如 `CLAUDE.md` / `AGENTS.md`），后者是将通用聊天机器人转化为纪律严明的维基维护者的关键配置。
- **论断 4（三大核心操作与查询产出回流）**：知识库围绕 **Ingest**（单篇摄入可触达 10–15 页，支持人机协同精读或批量入库）、**Query**（基于维基综合回答，输出 Markdown、对比表、Marp 幻灯片、图表或 Canvas，并将高价值回答**重新沉淀为维基新页**以实现探索复利）与 **Lint**（周期性排查页面矛盾、过时论断、孤岛页、缺失概念与资料缺口）闭环运转。
- **论断 5（轻量目录 + 追加日志的渐进式导航）**：通过面向内容的 `index.md`（按类别列出链接与单行摘要）与面向时间线的 `log.md`（统一前缀、可被 Unix 工具解析的只追加记录），在约百篇原始资料、数百个页面的中等规模下即可避免重型向量 RAG 基础设施；规模进一步增长后可按需引入 [[qmd|qmd]]（本地 BM25/向量混合检索与 LLM 重排，支持 CLI 与 MCP）等工具。
- **论断 6（近零维护成本破解 Memex 困局）**：人类往往因维护负担增速超过收益而放弃知识库，LLM 不会厌倦也不会遗漏交叉引用，能一次性更新十余个页面，从而将维护成本压降至近乎为零；这在精神上延续了 Vannevar Bush 于 1945 年提出的 [[memex|Memex 联想记忆库]] 愿景，并补齐了“究竟由谁负责持续维护”这一历史缺口。

## 关键图表与摘录 (Figures & Excerpts)

> [!quote] 核心定位隐喻
> "Obsidian is the IDE; the LLM is the programmer; the wiki is the codebase."
> —— 精准概括了工具界面、智能体执行者与结构化 Markdown 知识资产三者的角色关系。

> [!quote] 知识复利的本质
> "The knowledge is compiled once and then *kept current*, not re-derived on every query. ... **the wiki is a persistent, compounding artifact.**"

> [!quote] 查询结果回流机制
> "The important insight: **good answers can be filed back into the wiki as new pages.** A comparison you asked for, an analysis, a connection you discovered — these are valuable and shouldn't disappear into chat history."

> [!quote] 与 Memex 的历史脉络
> "The idea is related in spirit to Vannevar Bush's Memex (1945) — a personal, curated knowledge store with associative trails between documents. ... The part he couldn't solve was who does the maintenance. The LLM handles that."

## 知识库关联影响 (Wiki Integration)

- **关联概念**：
  - 新建核心概念 [[llm-wiki|LLM Wiki 范式]]（系统提炼三层架构、三大操作、导航机制与适用场景）
  - 新建基础概念 [[retrieval-augmented-generation|检索增强生成 (RAG)]]（作为 LLM Wiki 的核心对照范式）
  - 新建历史原型 [[memex|Memex 联想记忆库]]（追溯关联轨迹与维护成本问题的思想源流）
- **关联实体**：
  - 新建人物实体 [[andrej-karpathy|Andrej Karpathy]]
  - 新建工具实体 [[obsidian|Obsidian]]（含 Web Clipper、本地附件下载、Graph View、Marp 与 Dataview 生态实践）
  - 新建工具实体 [[qmd|qmd]]（本地混合检索与 MCP 扩展方案）
- **关联主题枢纽**：
  - 领域 `knowledge-management` 聚集 5 个编译态概念/实体页（达到 ≥4 阈值），同步涌现主题枢纽 [[knowledge-management|知识管理与个人维基]]。

## 参考来源

- [[raw/sources/2026-12-09-karpathy-llm-wiki|LLM Wiki（Karpathy 原始档案）]]
