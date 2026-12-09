---
title: "Obsidian"
aliases:
  - "Obsidian"
  - "Obsidian 知识库"
type: entity
summary: "本地优先的 Markdown 知识库与双链笔记工具，在 LLM Wiki 范式中承担知识库的 IDE 角色，提供图谱视图、剪藏、本地附件与插件生态。"
domains:
  - "knowledge-management"
status: seed
created: "2026-12-09"
updated: "2026-12-09"
sources:
  - "[[karpathy-llm-wiki]]"
tags:
  - "obsidian"
  - "pkm-tool"
  - "markdown"
---

# Obsidian

## 实体概述 (Overview)

**Obsidian** 是一款基于本地 Markdown 文件的知识管理应用。在 [[andrej-karpathy|Andrej Karpathy]] 提出的 [[llm-wiki|LLM Wiki 范式]] 中，Obsidian 扮演人机协同工作流的视觉界面与“**IDE**”角色——LLM Agent 在一侧直接编辑本地 Markdown 知识库，用户在另一侧通过 Obsidian 实时浏览更新页面、沿双向链接跳转并审查图谱结构（参见 [[karpathy-llm-wiki|LLM Wiki：基于大语言模型的个人知识库范式]]）。

## 关键事实与架构特征 (Key Facts & Attributes)

- **图谱视图（Graph View）**：直观呈现知识库的拓扑形状，便于观察页面连接密度、识别枢纽页（Hubs）与无入链的孤岛页（Orphans）（[[karpathy-llm-wiki|LLM Wiki 原文]]）。
- **Obsidian Web Clipper**：浏览器扩展插件，可将网页文章快速转换为 Markdown 并投入原始资料收集区（[[karpathy-llm-wiki|LLM Wiki 原文]]）。
- **图片附件本地化**：支持将附件目录固定配置至指定文件夹（如 `raw/assets/`），并通过快捷键绑定“Download attachments for current file”一键拉取远程图片至本地磁盘，避免外链失效并供 LLM 按需单独读图补充上下文（[[karpathy-llm-wiki|LLM Wiki 原文]]）。
- **插件生态扩展**：
  - **Marp 插件**：直接基于维基中的 Markdown 内容生成演示幻灯片。
  - **Dataview 插件**：基于页面 YAML Frontmatter（如标签、日期、来源计数）执行动态查询并生成汇总表格与列表。
- **Git 原生友好**：由于底层完全是纯文本 Markdown 文件夹，天然适配 Git 版本控制、分支管理与团队协作（[[karpathy-llm-wiki|LLM Wiki 原文]]）。

## 在知识网络中的关联 (Connections)

- **核心概念**：[[llm-wiki|LLM Wiki 范式]]
- **相关实体**：[[andrej-karpathy|Andrej Karpathy]]、[[qmd|qmd]]

## 参考来源

- [[karpathy-llm-wiki|LLM Wiki：基于大语言模型的个人知识库范式]]
