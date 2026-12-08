---
name: wiki-query
description: Answer questions, synthesize cross-page comparisons, or draft structured outputs (Markdown, tables, Canvas, Marp) strictly grounded in the wiki using a two-tier pluggable retrieval protocol. Read-only by default.
---

# Wiki Query Skill

基于个人知识库执行高精度溯源检索与综合分析。本技能默认**严格只读**，未经用户确认不得修改 `wiki/` 或 `raw/` 中的任何文件。

## 1. 自适应两级可插拔检索协议（Adaptive Two-Tier Retrieval）

先读取 `wiki/hot.md` 恢复近期活跃焦点与待审线索，再按库规模与工具可用性选择最高信噪比路径（**避免在大库中每轮盲目全读庞大的 `wiki/index.md`**）：

### Tier 1：全局目录导航主干（中小型库 ≤150 页 / 宏观盘点问题首选）
1. **目录定位**：读取 `wiki/index.md`，从分类目录与一句话 `summary` 快速锁定最相关的 `topics/`（MOC）、`syntheses/`、`concepts/`、`entities/`、`sources/` 与 `outputs/` 页面。
2. **下钻阅读与图谱追踪**：
   - 读取命中的核心页面全文，并顺着关键 `[[wikilinks]]` 扩展一跳关联页；
   - 必要时配合本地关键词检索（`rg` 或在线 `obsidian search`）捕捉未在标题/摘要中体现的细节；
   - 仅当需要核对原始精确数据、原话引用或图表细节时，按 `wiki/sources/` 中的 `raw_path` 下探查阅 `raw/sources/` 原件。

### Tier 2：统一 CLI 混合检索与目录切片（大规模库 >150 页 / 精准专题检索首选）
- 零常驻开销调用统一 CLI 检索入口（自动优先走项目级 `.qmd/` 的 BM25 / 向量 / 混合重排检索，不可用时无缝降级至内置 Python Okapi BM25F 双语检索与片段提取）：
  ```bash
  python3 scripts/wiki.py search "<查询词>" --mode auto --json
  # 需要本地向量语义或混合重排时（需已执行 qmd embed）：
  python3 scripts/wiki.py search "<查询词>" --mode hybrid --json
  # 按领域、原语类型或待审状态做目录切片盘点时：
  python3 scripts/wiki.py list [--domain <domain>] [--type <type>] [--compact] --json
  ```
- 拿到 Top-K 候选页后，精读命中 Markdown 页面并顺着 `[[wikilinks]]` 扩展关联上下文完成严格溯源综合。

## 2. 溯源回答与多形态产出规范

1. **严格基于库内证据**：
   - 使用自然流畅的中文作答，精准保留专业英文术语；
   - 每一个关键事实、数据与论点均须附带管道双链引用（如 `[[knowledge-graph|知识图谱]]`、`[[karpathy-llm-wiki|Karpathy: LLM Wiki]]`）；引用封存原件时写显式路径 `[[raw/sources/YYYY-MM-DD-slug|原件标题]]`；
   - 若知识库中存在 `status: disputed` 或 `[!warning] 观点冲突` 记录，必须如实呈现正反双方依据，不得擅自抹平分歧；
   - 若库内证据不足或存在空白，明确标注「当前知识库尚未覆盖」，可区分说明哪些属于你的补充推演或建议下一步补充检索的方向，绝不将库外臆测伪装成库内事实。
2. **按问题形态选择最佳呈现**：
   - 常规问答 / 原理串联：结构化 Markdown；
   - 多方案对比 / 演化梳理：Markdown 对比表（表内双链转义为 `[[slug\|显示名]]`）；
   - 知识网络白板：参照 `_templates/canvas.canvas`（JSON Canvas Spec 1.0，中文节点按 1.5× 宽度排版，16 位小写十六进制唯一 ID）；
   - 演讲演示文稿：参照 `_templates/marp.md`（含 `marp: true` / `paginate: true` 与 `---` 分页符）。

## 3. 问答复利引导（Promote Hook）

当本次回答产出了具有长期复用价值的对比表、深度综合分析、决策框架或新跨页连接时，在回复末尾简短提示用户：

> 如希望将这份分析沉淀入知识库持续复利，可回复确认归档或直接调用 `/wiki-promote`。
