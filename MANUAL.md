# LLM Wiki 使用说明书 (User Manual)

> 本说明书覆盖 [README.md](README.md) 之外的全部功能细节、数据契约、双端（Antigravity / `agy` + Obsidian Claudian）操作流、12 个 CLI 子命令参考、可视化工作台用法与故障排查。

---

## 1. 框架定位与核心架构

本仓库是一套基于 Andrej Karpathy「LLM Wiki」范式构建的**中英双语、零后台服务依赖、双端原生兼容**的通用个人知识库框架：

- **核心理念**：用 LLM 持续将原始资料编译为结构化、强互链、可溯源的持久化 Markdown 知识图谱（知识编译一次、持续复利），替代每次提问都从零拼接碎片的无状态 RAG。
- **职责边界**：聚焦**可复利的编译态长效知识**（科研、技术、读书、商业分析、个人方法论等），日常 GTD 待办不混入 `wiki/`。
- **双层解耦设计**：
  - **框架引擎层（通用可复用，可由 `export-template` 一键导出）**：`AGENTS.md`、`CLAUDE.md`、`README.md`、`MANUAL.md`、`.gitignore`、`.obsidian/`（白名单安全配置）、`.agents/`、`.claude/`、`_templates/`、`views/`、`scripts/`、`tests/`。
  - **个人数据层（实例内容）**：`raw/`（不可变原始资料真相源）与 `wiki/`（LLM 编译态知识库）。
- **确定性护栏 + LLM 语义分工**：
  - 零外部依赖 Python 3 脚本 [`scripts/wiki.py`](scripts/wiki.py) 强制把关所有结构性不变量（Schema、目录路由、断链、表格管道符转义、双向溯源、`raw/` 哈希锁、`index.md` 编译、`.base`/`.canvas` 语法）；
  - 五大正交 Agent Skills 专注深度阅读、语义综合、交叉织网与观点矛盾发现。

---

## 2. 环境初始化与双端配置

### 2.1 基础依赖

| 组件 | 必要性 | 安装/说明 |
| :--- | :--- | :--- |
| **Python 3.10+** | 必需 | 仅使用 Python 标准库，零第三方 `pip` 依赖 |
| **Git** | 必需 | 版本历史、回滚安全网与 `pre-commit` 硬护栏（原生面向 macOS / Linux；Windows 克隆前须开启 `git config --global core.symlinks true`） |
| **Obsidian Desktop** | 推荐 | 知识库可视化 IDE（含 Bases 仪表盘、Graph View 与官方 `obsidian` CLI） |
| **Defuddle CLI** | 推荐 | 裸 URL 网页正文抽取：`npm install -g defuddle` |
| **QMD CLI** | 可选（已预装） | 本地 BM25 / 向量 / 混合重排加速后端：`npm install -g @tobilu/qmd` |

### 2.2 克隆或首次启用后的标准初始化

```bash
# 1. 安装 Git pre-commit 校验钩子（拦截敏感配置、原件篡改与 lint 错误）
python3 scripts/wiki.py install-hooks

# 2. 确认仓库软链与结构契约健康
python3 scripts/wiki.py lint

# 3. （可选）初始化项目级 .qmd/ 本地检索索引（已加入 .gitignore，不污染 Git）
python3 scripts/wiki.py search-setup

# 4. 运行沙箱隔离单元测试，确认本机环境 100% 正常
python3 -m unittest discover -s tests -v
```

### 2.3 双端 Agent 运行时协同（SSOT）

仓库采用**单一真相源（SSOT）**机制，两端共享 100% 相同的规则与技能，且**不挂载任何常驻 MCP 服务**以保持零额外系统提示词开销：

- **Antigravity / `agy` 端**：
  - 自动发现根目录 [`AGENTS.md`](AGENTS.md) 与 `.agents/skills/wiki-*/SKILL.md`。
- **Obsidian + Claudian 插件端**：
  - 通过 Git 原生相对软链自动共享：`CLAUDE.md -> AGENTS.md`、`.claude/skills -> ../.agents/skills`（无需 `.claude/commands/` 重复包装层，消除技能重名冲突与双倍描述 Token 开销）。
  - 推荐本机保持用户级软链 `~/.claude/skills -> ~/.agents/skills`，让 Claudian 共享全局 `obsidianmd/obsidian-skills`。
- **`.obsidian/` 密钥安全白名单**：
  - [`.gitignore`](.gitignore) 默认忽略 `.obsidian/*`，仅白名单追踪 `app.json`、`appearance.json`、`core-plugins.json`、`community-plugins.json`、`hotkeys.json`、`snippets/*.css`。
  - `.obsidian/workspace*.json`、`.obsidian/plugins/` 与根目录 `.claudian/`（特别是插件设置中可能保存的环境变量、设备指纹与 API Key）由 `.gitignore`、`lint` 与 `pre-commit` **多重拦截**，绝不会误提交到远端仓库。

### 2.4 浏览器 Obsidian Web Clipper 配置

1. 打开浏览器扩展 **Obsidian Web Clipper** 设置 → **Templates** → **Import**；
2. 导入仓库内置模板 [`_templates/web-clipper-template.json`](_templates/web-clipper-template.json)；
3. 之后在浏览器一键剪藏网页，文章将自动落入 `raw/inbox/` 并附带 `title`、`source_url`、`author`、`published`、`clipped_at` 标准元数据。

---

## 3. 核心数据契约与写作规范

### 3.1 `raw/` 原始资料三分区与不可变契约

| 目录 | 定位与流转规则 |
| :--- | :--- |
| `raw/inbox/` | **可变投递缓冲池**：Web Clipper 剪藏、本地拖入的 Markdown/PDF/图片先放此处，可自由清理或删改 |
| `raw/sources/` | **永久只读封存区**：经 `wiki.py intake` 定型后统一命名为 `YYYY-MM-DD-<source-slug>.<ext>` 并计算 SHA-256；入库后**严禁修改或删除** |
| `raw/assets/<YYYY-MM-DD-source-slug>/` | **按篇隔离本地附件区**：`intake` 自动将外链图片与散落本地图归拢至对应子目录并改写链接，删除单篇资料时零孤儿垃圾 |

### 3.2 `wiki/` 六大认知原语强路由（1:1 绑定）

`wiki/` 目录下禁止自造野生文件夹，Frontmatter `type` 必须与所在目录严格一致：

| 目录 | `type` | 模板 | 职责说明 |
| :--- | :--- | :--- | :--- |
| `wiki/sources/` | `source` | [`_templates/source.md`](_templates/source.md) | 单篇原始资料精读摘要、可证伪核心论断（Claims）与原件哈希锚点 |
| `wiki/concepts/` | `concept` | [`_templates/concept.md`](_templates/concept.md) | 跨资料抽象出的概念、原理、心智模型、方法论 |
| `wiki/entities/` | `entity` | [`_templates/entity.md`](_templates/entity.md) | 人物、机构、开源项目、工具、书籍、系统等具象对象 |
| `wiki/syntheses/` | `synthesis` | [`_templates/synthesis.md`](_templates/synthesis.md) | 跨多源专题综述、演化论点（Evolving Thesis）与正反交锋 |
| `wiki/topics/` | `moc` | [`_templates/moc.md`](_templates/moc.md) | 主题导航枢纽（同主题簇积累 **≥4 页**或人工指定时按需涌现） |
| `wiki/outputs/` | `output` | [`_templates/output.md`](_templates/output.md) | Query 沉淀的高价值分析、对比表、`.canvas` 白板或 Marp 幻灯片 |

### 3.3 中英双语、命名与双链铁律

- **单页融合**：`raw/` 保留原文语言；`wiki/` 一律以**中文为主叙事**（精准保留英文专业术语与专有名词），同一概念/实体全库仅建**唯一页面**。
- **全局唯一文件名**：`wiki/` 下所有词条文件名必须为英文小写 `kebab-case`（`^[a-z0-9]+(-[a-z0-9]+)*\.md$`），**跨 6 个子目录全局唯一**，禁止占用系统保留名（`index`、`overview`、`hot`、`log`）。
- **管道双链规范**：
  - 正文引用内部页强制使用管道双链：`[[knowledge-graph|知识图谱]]`、`[[transformer|Transformer]]`；
  - **Markdown 表格内**必须转义管道符：`[[knowledge-graph\|知识图谱]]`；
  - 引用封存原件使用显式路径：`[[raw/sources/2026-12-08-karpathy-llm-wiki|Karpathy 原文]]`；
  - 嵌入附件使用：`![[raw/assets/2026-12-08-karpathy-llm-wiki/fig-01.png]]` 并配中文图注。

### 3.4 YAML Frontmatter 强契约

| 字段 | 必填性 | 约束与用途 |
| :--- | :--- | :--- |
| `title` | 全页必填 | 中文主标题（或固有英文专名标准名） |
| `aliases` | 全页必填 | 非空列表，覆盖中英文标准名与缩写（用于双链补全与检索） |
| `type` | 全页必填 | `source \| concept \| entity \| synthesis \| moc \| output`（1:1 匹配目录） |
| `summary` | 全页必填 | ≤120 字一句话中文核心摘要（驱动 `index.md` 编译与 `.base` 表格） |
| `domains` | 全页必填 | 非空小写 `kebab-case` 领域列表（参照 `.agents/wiki-config.json` 受控词表） |
| `status` | 全页必填 | `seed \| active \| evergreen \| disputed \| deprecated` |
| `created` / `updated` | 全页必填 | `YYYY-MM-DD`，且 `updated >= created` |
| `sources` | `concept`/`entity`/`synthesis` 必填 | ≥1 条 `[[source-slug]]` 文献摘要页裸双链（**严禁引用 `output` 页**；个人一手随笔先投 `raw/inbox/` 编译），须与文末 `## 参考来源` **双向一致** |
| `raw_path` / `raw_sha256` | `source` 页必填 | 精确指向 `raw/sources/...` 与 64 位小写 SHA-256 指纹 |
| `review_needed` | 可选布尔值 | 触发冲突或低置信度待审时置 `true`，自动进入 `views/review-queue.base` |
| `tags` / `source_url` / `author` / `published` / `marp` | 可选 | 横切标签、文献出处与 Marp 演示开关 |

### 3.5 观点冲突与认知演进标记

遇到与既有认知不一致的新资料时，**绝不静默覆盖旧观点**：

```markdown
> [!warning] 观点冲突 (Contradiction)
> - **观点 A**（[[source-a|来源 A]]）：...
> - **观点 B**（[[source-b|来源 B]]）：...
```
同时将该页 Frontmatter 置为 `status: disputed` 与 `review_needed: true`。若旧认知已被更权威的新证据替代，更新正文共识并将历史表述收入折叠块：

```markdown
> [!note]- 认知演进 (Superseded)
> - **早期观点**（[[old-source|旧来源]]）：...
```

### 3.6 四大系统页面与上下文预算

| 文件 | 更新方式与频率 | 护栏上限 |
| :--- | :--- | :--- |
| [`AGENTS.md`](AGENTS.md) | 人工/架构调整低频维护 | **≤180 行**（由 `lint` 强校验） |
| [`wiki/index.md`](wiki/index.md) | **严禁手改**，由 `wiki.py index` 100% 确定性编译 | 与全库 Frontmatter 字节级一致 |
| [`wiki/hot.md`](wiki/hot.md) | 每次写操作后滚动覆写近期焦点与待审项 | **≤500 词且 ≤80 行**（由 `lint` 强校验） |
| [`wiki/log.md`](wiki/log.md) | 仅通过 `wiki.py log` 规范化只追加 | 严格头部 `## [YYYY-MM-DD HH:MM] <ingest\|promote\|lint\|maintain> \| <标题>` |
| [`wiki/overview.md`](wiki/overview.md) | 仅在新领域/MOC 涌现或阶段维护时低频更新 | 宏观版图与 `.base` 仪表盘入口 |

---

## 4. 五大 Agent Skills 日常操作手册

在 **Antigravity / `agy`** 或 **Obsidian Claudian** 侧边栏中，可直接输入自然语言或触发 `/wiki-*` 斜杠命令：

### 4.1 `/wiki-ingest` — 原始资料入库与跨页编译
- **适用场景**：将 `raw/inbox/` 剪藏/本地文件（Markdown/PDF/图片）或裸网页 URL 编译织网进 `wiki/`。
- **执行机制**：
  1. 先调用 `wiki.py intake` 完成标准化命名、本地/外链图片本地化与 SHA-256 幂等查重（相同指纹自动跳过）；
  2. **Step 1（规划）**：通读原件并对照 `hot.md` / `index.md` 生成受影响页面、关联双链与冲突分析清单；
  3. **风险分级门控**：常规无冲突增量（≤3 篇）直接连续落盘；一旦遇到**观点冲突、拟合并/拆分/重命名既有页、批量 >3 篇、或你指定先讨论要点**，在 Step 1 后强制停顿等你确认；
  4. **Step 2（落盘与簿记）**：原子写盘 → `wiki.py index` → `wiki.py log ingest` → 更新 `hot.md` → `wiki.py search-sync` → `wiki.py lint` 归零错误。
- **典型用法**：
  - `用 /wiki-ingest 处理 raw/inbox/ 里的最新文章`
  - `/wiki-ingest https://example.com/article 请先和我讨论核心要点再落盘`
  - `/wiki-ingest 批量处理 raw/inbox/ 中所有文件`

### 4.2 `/wiki-query` — 溯源检索与综合分析（默认只读）
- **适用场景**：跨文档问答、多方案对比、演化脉络梳理或起草可视化图表/演示文稿。
- **自适应两级检索机制**：
  - **Tier 1（中小型库 ≤150 页 / 全景盘点）**：先读 `hot.md` + `index.md` 定位，再下钻全文与 `[[wikilinks]]`（必要时下探 `raw/sources/` 核对原话）；
  - **Tier 2（大规模库 >150 页 / 精准专题检索）**：零常驻开销调用 `wiki.py search --mode auto|hybrid` 与 `wiki.py list` 切片定位 Top-K 候选页再精读综合，免去全读庞大 `index.md`。
- **输出承诺**：严禁编造库外事实冒充库内结论，关键断言必附管道双链引用，如实呈现 `disputed` 观点冲突；高价值回答末尾提示是否通过 `/wiki-promote` 沉淀入库。

### 4.3 `/wiki-promote` — 高价值问答沉淀复利
- **适用场景**：将对话中产生的高质量对比分析、决策备忘、JSON Canvas 白板或 Marp 幻灯片持久化归档回 `wiki/`。
- **路由规则**：默认写入 `wiki/outputs/<slug>.md`（若产出 `.canvas` 白板，必须同时建立同名宿主页面 `wiki/outputs/<slug>.md` 承载 Frontmatter 与嵌入）；若形成跨多源的长期演进论点或稳定概念，可升级写入 `wiki/syntheses/` 或 `wiki/concepts/`（须引用已有 `wiki/sources/` 文献页），并自动更新 `index.md`、`hot.md`、`log.md`、`search-sync` 与 `lint`。

### 4.4 `/wiki-lint` — 双层健康巡检（默认只读）
- **第一层（确定性硬校验）**：运行 `wiki.py lint --json` 与 `status --json`，精准抓取断链、孤岛、未转义表格管道符、双向溯源不一致、孤儿附件、MOC 候选与 `raw/` 哈希异常；
- **第二层（LLM 语义深体检）**：巡检跨页隐性矛盾、被新文献推翻的陈旧表述、反复提及却缺页的高频概念、潜在重复词条及知识盲区；
- 按 **P0（阻断错误）→ P1（语义缺口/矛盾）→ P2（卫生清理）** 输出报告，等你确认修复范围后再落盘。

### 4.5 `/wiki-maintain` — 结构重构与框架运维
- **适用场景**：安全重命名/跨类型迁移词条、合并重复页、拆分过载大页、梳理 `.agents/wiki-config.json` 受控 `domains` 与 `topics/` MOC、导出纯净空白通用模板。

---

## 5. 确定性 CLI 引擎 `scripts/wiki.py` 完整参考

全局选项：`--root <PATH>`（默认自动定位仓库根目录）。  
标准退出码：`0` = 成功 / 零错误，`1` = 校验失败 / 漂移 / 冲突，`2` = 参数或环境错误。

| 子命令 | 用途 | 常用示例 |
| :--- | :--- | :--- |
| `status` | 查看收件箱、未编译原件、各类型页数、待审/争议页与 MOC 候选 | `python3 scripts/wiki.py status --json` |
| `list` | 按类型、领域、状态或待审标记过滤输出目录切片（支持 `--compact` 省流） | `python3 scripts/wiki.py list --domain ai --compact`<br>`python3 scripts/wiki.py list --review-needed --json` |
| `intake` | 封存本地文件或裸 URL（调用 `defuddle`），自动归拢/下载图片并计算 SHA-256 | `python3 scripts/wiki.py intake raw/inbox/a.md --slug my-note`<br>`python3 scripts/wiki.py intake "https://..." --slug my-post` |
| `index` | 从全库 Frontmatter 100% 确定性编译 `wiki/index.md`（`--check` 仅校验） | `python3 scripts/wiki.py index`<br>`python3 scripts/wiki.py index --check` |
| `log` | 按标准格式追加写操作时间线记录到 `wiki/log.md` | `python3 scripts/wiki.py log ingest "标题" --summary "摘要" --files wiki/sources/a.md` |
| `lint` | 运行全量深度结构、断链、双向溯源、孤岛、`.base`/`.canvas` 与哈希校验 | `python3 scripts/wiki.py lint`<br>`python3 scripts/wiki.py lint --json` |
| `search` | 统一检索接口（`auto` 优先 `qmd`，不可用时无缝降级内置 Okapi BM25F + 片段提取） | `python3 scripts/wiki.py search "知识图谱" --mode auto --json`<br>`python3 scripts/wiki.py search "RAG" --mode hybrid -n 10` |
| `search-setup` | 初始化项目级 `.qmd/`、注册 `llm-wiki` 子目录集合并构建初始 BM25 索引 | `python3 scripts/wiki.py search-setup`<br>`python3 scripts/wiki.py search-setup --embed` |
| `search-sync` | 增量刷新 `.qmd/` BM25 索引（若已激活向量库则自动联动增量 `embed`） | `python3 scripts/wiki.py search-sync --if-enabled` |
| `rename` | 安全重命名或跨类型迁移词条并原子重写全库双链与同名配套 `.canvas` | `python3 scripts/wiki.py rename old-slug new-slug --move-type synthesis --dry-run` |
| `export-template` | 剥离 `raw/` 与 `wiki/` 个人数据，导出零错误纯净通用模板 | `python3 scripts/wiki.py export-template /tmp/clean-wiki` |
| `install-hooks` | 安装可执行 `.git/hooks/pre-commit` 三重防线钩子 | `python3 scripts/wiki.py install-hooks` |

> **提示**：`intake` 支持 `--date YYYY-MM-DD`、`--no-download-images`（离线跳过外链图片下载）、`--dry-run` 与 `--json`；`search` 支持 `--mode auto|bm25|vsearch|hybrid|fallback` 与 `-c <collection>`。

---

## 6. Obsidian 可视化工作台与多形态输出

### 6.1 四套开箱即用 Obsidian Bases 仪表盘（`views/`）

在 Obsidian 中确保开启核心插件 **Bases**，即可直接打开以下动态视图（亦可从 [`wiki/overview.md`](wiki/overview.md) 一键跳转）：

- [`views/all-pages.base`](views/all-pages.base)：最近更新表、按认知原语分组表、知识卡片画廊（含状态徽章、待审标记、引用源数公式列）；
- [`views/review-queue.base`](views/review-queue.base)：一键聚合全库 `status: disputed` 与 `review_needed: true` 页面；
- [`views/domains.base`](views/domains.base)：主题枢纽 MOC、演化综述、概念/实体与问答产出多维切片；
- [`views/sources.base`](views/sources.base)：原始文献精读台账（含 `raw_path` 与 `raw_sha256` 前 12 位）及网页来源清单。

### 6.2 JSON Canvas 白板与 Marp 演示文稿

- **JSON Canvas（`.canvas`）**：使用 [`_templates/canvas.canvas`](_templates/canvas.canvas) 作为基线存放于 `wiki/outputs/<slug>.canvas`（中文节点按 1.5× 宽度排版，16 位小写十六进制唯一 ID），且**必须配套同名宿主页面 `wiki/outputs/<slug>.md`** 承载 Frontmatter 与 `![[wiki/outputs/<slug>.canvas]]` 嵌入；`wiki.py lint` 自动校验宿主配对、JSON Canvas 1.0 结构、ID 唯一性、无悬空边及 `file` 节点存在性。
- **Marp 幻灯片**：使用 [`_templates/marp.md`](_templates/marp.md) 存放于 `wiki/outputs/<slug>.md`（完整保留 `type: output` Frontmatter + `marp: true` + `---` 分页符），配合 Obsidian Marp 插件即时预览演示。

---

## 7. 安全护栏、Git 工作流与自动化

### 7.1 `.git/hooks/pre-commit` 三重拦截
每次 `git commit` 自动触发以下校验，任一项不通过即中止提交：
1. **防密钥泄露**：禁止提交任何 `.obsidian/workspace*.json`、`.obsidian/plugins/*` 或 `.claudian/*` 文件；
2. **原件不可变锁**：禁止修改、删除或重命名已提交的 `raw/sources/*` 文件（仅当人工确需修正历史归档时，可显式设置 `WIKI_ALLOW_RAW_EDIT=1 git commit ...` 放行）；
3. **全库零错误体检**：强制执行 `python3 scripts/wiki.py lint` 返回退出码 `0`。

### 7.2 Git 提交习惯与定期巡检
- **单次交互操作**：Agent 写盘并过 `lint` 后保留改动在 Git 工作区，方便你审阅 Diff 后手动 `git commit`；
- **批量入库（>1 篇）**：每成功编译一篇即打一个本地原子 Commit（`wiki(ingest): <slug>`）防混杂；
- **远端推送**：框架永不自动执行 `git push`，完全由你掌控同步时机；
- **定期健康巡检**：推荐在 Antigravity 中使用 `/schedule` 或 `/automation` 配置每周定时运行 `python3 scripts/wiki.py search-sync` 与只读 `/wiki-lint`，持续保持知识库高内聚、零腐化。

### 7.3 启用 `qmd` 本地向量与重排模型（进阶可选）
当前已默认开箱支持零模型毫秒级 **BM25**（`--mode bm25` / `auto`）。当知识库增长至数百页、需要本地 GGUF 向量语义检索与重排（`--mode vsearch` / `hybrid`）时，在终端一次性执行：

```bash
npm install -g @tobilu/qmd --allow-scripts=node-llama-cpp,tree-sitter-go,tree-sitter-python,tree-sitter-rust,tree-sitter-typescript,tree-sitter-javascript
qmd pull --progress
python3 scripts/wiki.py search-sync --embed
```

---

## 8. 常见问题排查（FAQ）

| 报错 / 现象 | 原因 | 解决方法 |
| :--- | :--- | :--- |
| `INDEX_OUT_OF_SYNC` | 页面 Frontmatter 变动后未重编目录，或手工改了 `wiki/index.md` | 运行 `python3 scripts/wiki.py index` 自动重编 |
| `CANVAS_MISSING_HOST_PAGE` | `wiki/outputs/<slug>.canvas` 缺少同名宿主 `.md` 说明页 | 创建配套 `wiki/outputs/<slug>.md` 补齐 Frontmatter 并嵌入该白板 |
| `RAW_HASH_MISMATCH` | `raw/sources/` 已封存原件被意外改动，或 `wiki/sources/` 中 `raw_sha256` 写错 | 用 `git checkout -- raw/sources/...` 恢复原件，或核对真实 SHA-256 |
| `UNESCAPED_TABLE_PIPE` | Markdown 表格内的双链别名前未转义竖线符号 | 在表格内将管道双链的竖线前加反斜杠，写作 `[[slug\\|别名]]` |
| `SOURCES_SECTION_MISSING_ENTRY` / `SOURCES_FM_MISSING_ENTRY` | YAML `sources` 数组与文末 `## 参考来源` 章节不一致 | 补齐两者使引用列表双向一致 |
| `UNREGISTERED_DOMAIN`（WARN） | 使用了尚未登记的新领域名 | 确认无同义词后，将其加入 `.agents/wiki-config.json` 的 `registered_domains` |
| `BASE_UNPREFIXED_PROPERTY` / `BASE_INVALID_DIRECTION` | `.base` 文件顶层 `properties:` 漏写 `note.` 前缀，或排序 `direction` 写了小写 | 改为 `note.<prop>` 与大写 `ASC` / `DESC` |
| `search --mode hybrid` 报错 | 本地 GGUF 向量模型尚未拉取或未执行 `embed` | 日常使用 `--mode auto`（自动回退 BM25/纯 Python），或按第 7.3 节拉取模型 |
