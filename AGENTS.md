# LLM Wiki Agent Schema (SSOT)

本文件是个人知识库框架的唯一权威操作宪章（`CLAUDE.md -> AGENTS.md`），同时约束 **Antigravity / `agy`** 与 **Obsidian Claudian** 双端运行时。仅在此维护全局铁律与路由，多步操作细则见 `.agents/skills/wiki-*/SKILL.md`。

## 1. 仓库分层与只读边界

- **引擎层（通用可复用）**：`AGENTS.md`、`CLAUDE.md`、`.agents/`、`.claude/`、`_templates/`、`views/`、`scripts/`、`tests/`、`.obsidian/`（白名单安全配置）。
- **数据层（个人实例）**：`raw/`（原始资料真相源）与 `wiki/`（LLM 编译态知识库）。日常 GTD 待办不纳入 `wiki/`。
- **原始资料不可变契约**：
  - `raw/inbox/`：可变投递缓冲池（Web Clipper / 本地拖入）。
  - `raw/sources/`：经 `intake` 定型后的**永久只读封存区**（命名 `YYYY-MM-DD-<source-slug>.<ext>`），**严禁修改或删除已封存原件**。
  - `raw/assets/<YYYY-MM-DD-source-slug>/`：按篇隔离的本地化附件目录。

## 2. `wiki/` 本体路由与双语命名铁律

`wiki/` 下仅允许 6 类认知原语目录，Frontmatter `type` 必须与所在子目录 **1:1 严格一致**：

| 目录 | `type` | 知识角色 |
| :--- | :--- | :--- |
| `wiki/sources/` | `source` | 单篇资料精读、核心论断（Claims）提取与原文锚点映射 |
| `wiki/concepts/` | `concept` | 跨资料抽象的概念、原理、心智模型与方法论 |
| `wiki/entities/` | `entity` | 人物、机构、开源项目、工具、书籍等具象专有对象 |
| `wiki/syntheses/` | `synthesis` | 跨多源专题综述、演化论点与正反观点交锋 |
| `wiki/topics/` | `moc` | 主题枢纽地图（同主题簇满 **≥4 页**或用户指定时按需涌现） |
| `wiki/outputs/` | `output` | Query 沉淀的高价值对比表、调研简报、Marp 或配同名宿主 `.md` 的 `.canvas` |

- **双语融合与唯一页面**：`raw/` 保持原文语言；`wiki/` 一律以**中文为主叙事**（专业术语与专有名词保留精准英文），同一概念/实体全库仅建**唯一页面**。
- **文件名规范**：全库词条采用英文小写 `kebab-case`（`^[a-z0-9]+(-[a-z0-9]+)*\.md$`），**跨 `wiki/` 全子目录全局唯一**，不得占用系统保留名（`index`、`overview`、`hot`、`log`）。
- **Obsidian Flavored Markdown（OFM）链接规范**：
  - 内部词条正文引用**强制使用管道双链**：`[[slug|中文或标准显示名]]`（Markdown 表格内必须转义管道符：`[[slug\|显示名]]`）；外部网页用标准 `[文本](URL)`。
  - 引用封存原件必须写显式路径：`[[raw/sources/YYYY-MM-DD-slug|原件标题]]`；嵌入图片用 `![[raw/assets/YYYY-MM-DD-slug/fig-01.png]]` 并配中文图注。

## 3. YAML Frontmatter 强契约

所有 `wiki/` 词条页必须以 YAML Frontmatter 开头，遵循以下最小强契约：

- **公共必填（7 项）**：
  - `title`：中文主标题（或固有英文专名标准名）
  - `aliases`：非空列表，强制同时覆盖标准中文名与英文名/常见缩写
  - `type`：`source | concept | entity | synthesis | moc | output`
  - `summary`：≤120 字一句话中文核心摘要（驱动 `index.md` 编译与 `.base` 摘要列）
  - `domains`：非空小写 `kebab-case` 领域列表（参照 `.agents/wiki-config.json` 中受控词表，新领域按需登记以防同义分裂）
  - `status`：`seed | active | evergreen | disputed | deprecated`
  - `created`、`updated`：`YYYY-MM-DD`（要求 `updated >= created`）
- **条件必填与可选**：
  - `sources`：`concept`、`entity`、`synthesis` 页必填 ≥1 项 `wiki/sources/` 文献页裸词干双链（如 `["[[karpathy-llm-wiki]]"]`），**严禁引用 `output` 页或无源造页**（个人一手思考须先入 `raw/inbox/` 编译为 `source` 页）；须与文末 `## 参考来源` 一致。
  - `raw_path`、`raw_sha256`：`source` 页必填，精确对应 `raw/sources/` 文件及其 64 位小写 SHA-256。
  - 可选：`review_needed: true`（存在未裁决冲突或低置信度待审时标记）、`tags`、`source_url`、`author`、`published`。

## 4. 溯源、观点冲突与系统页规范

- **内联溯源**：正文关键事实/论断使用管道双链标注来源摘要页，文末固定 `## 参考来源` 章节。
- **冲突与演进不静默抹除**：
  - 正反分歧并存：使用 `> [!warning] 观点冲突 (Contradiction)` 并列双方论据与来源，联动 `status: disputed` 与 `review_needed: true`。
  - 旧认知被新证据取代：更新正文共识，并将旧表述收折入 `> [!note]- 认知演进 (Superseded)` 留痕。
- **四大系统文件职责**：
  - `wiki/index.md`：**严禁手工修改**，必须运行 `python3 scripts/wiki.py index` 从 Frontmatter 100% 确定性编译。
  - `wiki/log.md`：只追加审计日志，使用 `python3 scripts/wiki.py log` 写入规范头部 `## [YYYY-MM-DD HH:MM] <ingest|promote|lint|maintain> | <标题>`。
  - `wiki/hot.md`：高频滚动热记忆，每次写操作后更新，Linter 硬限 **≤500 词且 ≤80 行**（仅留近期焦点、待审项与最近触达簇）。
  - `wiki/overview.md`：低频全景图，仅在新增领域/MOC 或阶段性维护时更新。

## 5. 执行安全、通道与 Git 契约

- **读写通道**：笔记正文读写一律走**文件系统 UTF-8 原子读写**（离线可靠、避免长文与 LaTeX 反斜杠损坏）；重命名/移动已入网页面优先调在线 `obsidian rename/move`，离线则回退确定性重写脚本。
- **两步式编译与风险门控**：Ingest 必须先基于 `raw_sha256` 幂等查重，再先执行 **Step 1（对照 `index.md` 生成受影响页、关联与冲突规划）**，后执行 **Step 2（落盘与索引日志同步）**。遇知识冲突、合并/拆分/重命名既有页、批量 >3 篇或用户指定精读时，在 Step 1 后停顿确认。Query 与 Lint 默认只读输出。
- **校验与 Git 规则**：任何写入结束前必须运行 `python3 scripts/wiki.py index` 与 `python3 scripts/wiki.py lint` 确认零错误。单次交互保留工作区 Diff 供审阅（若已有未提交改动先提醒提交检查点）；批量入库（>1 篇）每篇校验通过后自动打本地原子 Commit；**严禁自动 `git push`**。

## 6. 技能与确定性 CLI 路由

| 任务意图 | 触发技能（`.agents/skills/`） | 确定性辅助命令（`scripts/wiki.py`） |
| :--- | :--- | :--- |
| 资料入库与跨页编译 | `wiki-ingest` | `intake` / `status` / `list` / `index` / `log` / `search-sync` / `lint` |
| 检索问答与综合分析 | `wiki-query` | `search` / `list` / `status`（`≤150` 页读 `index.md`，`>150` 页走 `search`+`list`） |
| 高价值问答沉淀入库 | `wiki-promote` | `list` / `index` / `log` / `search-sync` / `lint` |
| 健康体检与语义巡检 | `wiki-lint` | `lint` / `list` / `status` / `search-sync` |
| 重命名、MOC 重组与导出 | `wiki-maintain` | `rename` / `export-template` / `install-hooks` / `search-setup` / `search-sync` |
