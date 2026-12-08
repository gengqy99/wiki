---
name: wiki-promote
description: File valuable query answers, comparisons, analyses, or distilled insights back into the wiki (typically wiki/outputs/ or wiki/syntheses/) with full frontmatter, cross-links, and deterministic index/log/lint verification.
---

# Wiki Promote Skill

将对话中产生的高价值检索回答、跨源对比分析或结构化沉淀归档回 `wiki/`，让每一次探索与原始资料一样在知识库中持续复利。

## 1. 目标目录与命名路由

1. 读取 `.agents/wiki-config.json`（≤150 页时读取 `wiki/index.md`，>150 页时运行 `python3 scripts/wiki.py list --compact` 与 `wiki.py search`），确定合适的英文小写 `kebab-case` 文件名（确保跨 `wiki/` 全局唯一且不占用系统保留名）及归属 `domains`。
2. 按内容定位选择归档目录（遵循 `type <-> 目录` 1:1 强路由）：
   - **默认归档 `wiki/outputs/<slug>.md`（`type: output`）**：适用于专题问答结论、横向对比矩阵、调研简报、决策备忘、`.canvas` 白板或 Marp 演示产出。
   - **升级归档 `wiki/syntheses/<slug>.md`（`type: synthesis`）或 `wiki/concepts/<slug>.md`（`type: concept`）**：当该产出形成跨越多个 `wiki/sources/` 来源的长期演化论点或稳定概念时升级归档；注意这两类页面**必须**在 YAML `sources` 中引用至少 1 个已有文献摘要页（裸词干双链 `[[<source-slug>]]`，严禁带 `wiki/sources/` 目录前缀，且**严禁引用 `[[<output-slug>]]`**；无外部文献的一手原创思考须先投递 `raw/inbox/` 经 `/wiki-ingest` 编译生成 `source` 页）。

## 2. 标准化写入与图谱挂接

1. 参照对应模板与 `AGENTS.md` Frontmatter 契约，以 UTF-8 原子方式写入目标文件：
   - **标准 Markdown 产出**：参照 `_templates/output.md`（或目标类型模板），补全全部 7 项公共必填属性、管道双链溯源（表格内转义为 `[[slug\|显示名]]`）及与 YAML `sources` 一致的 `## 参考来源`；
   - **Marp 演示文稿**：参照 `_templates/marp.md` 写入 `wiki/outputs/<slug>.md`（保留完整 `type: output` Frontmatter + `marp: true` + `---` 分页）；
   - **JSON Canvas 知识白板**：参照 `_templates/canvas.canvas` 直接用 JSON 序列化写入 `wiki/outputs/<slug>.canvas`（中文节点宽度 ×1.5，严禁通过 `obsidian create content=` 写入以免破坏 `\n` 转义），且**必须同步创建同名宿主页面 `wiki/outputs/<slug>.md`**（承载完整 `type: output` Frontmatter、溯源字段并通过 `![[wiki/outputs/<slug>.canvas]]` 嵌入该白板；孤立 `.canvas` 会触发 `CANVAS_MISSING_HOST_PAGE` 阻断报错）。
2. **避免孤岛页**：检查是否存在对应的 `wiki/topics/<topic>.md`（MOC）或相关 `wiki/syntheses/` 页面；若存在，顺手补充 1 条指向新归档页面的反向入口链接。

## 3. 确定性簿记与校验

1. 依次执行：
   ```bash
   python3 scripts/wiki.py index
   python3 scripts/wiki.py log promote "<归档标题>" --summary "<一句话沉淀摘要>" --files <touched_files...>
   python3 scripts/wiki.py search-sync --if-enabled
   ```
2. 滚动更新 `wiki/hot.md`（保持 **≤500 词且 ≤80 行**）。
3. 运行 `python3 scripts/wiki.py lint` 确认退出码为 `0`（零错误）。
4. 保留改动在 Git 工作区供用户审阅 Diff（绝不自动 `git push`），并汇报新增/更新文件清单。
