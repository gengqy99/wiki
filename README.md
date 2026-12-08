# LLM Wiki — 生产级通用个人知识库框架

基于 Andrej Karpathy「LLM Wiki」范式，融合 `nashsu/llm_wiki`（Schema 强路由、两步式编译、SHA-256 入库幂等）、`AgriciDaniel/claude-obsidian`（`hot.md` 热记忆、`inbox` 缓冲隔离）与 `Ars Contexta` / `kepano`（MOC 枢纽、纯 Markdown + YAML 属性即数据库）社区最佳实践，打造的**中英双语、双端原生兼容（Antigravity / `agy` + Obsidian Claudian）、零后台服务依赖**的个人知识库框架。

> 📖 **完整功能与操作说明书**：请参阅根目录下的 [**MANUAL.md**](MANUAL.md)（含初始化清单、全量数据契约、5 大技能工作流、12 个 CLI 子命令参考、Obsidian 仪表盘与 FAQ）。

## 核心架构特性

- **引擎层与数据层物理/逻辑解耦**：框架代码（`AGENTS.md`、`.agents/`、`_templates/`、`views/`、`scripts/`、`tests/`）与个人数据（`raw/`、`wiki/`）清晰隔离，随时可通过 `export-template` 一键导出纯净空白框架。
- **双端单一真相源（SSOT）**：以 `AGENTS.md` 与 `.agents/skills/` 为唯一实体定义，通过 Git 相对软链接同步为 `CLAUDE.md` 与 `.claude/skills/`（零重复命令包装层、零双倍技能描述开销），使外部 Antigravity / `agy` 与 Obsidian 内 Claudian 侧边栏遵循 100% 一致的协议。
- **确定性护栏 + LLM 语义复利**：
  - 零外部依赖 Python 3 标准库引擎 [`scripts/wiki.py`](scripts/wiki.py) 兜底结构性不变量（Frontmatter 契约、`type <-> 目录` 1:1 路由、全局唯一 `kebab-case` 文件名、双向断链与表格管道符转义、YAML `sources` ↔ `## 参考来源` 双向一致、孤岛页与孤儿附件检测、SHA-256 幂等与原件防篡改锁、`index.md` 自动编译、`hot.md` 字数红线、Git `pre-commit` 钩子）。
  - 5 大正交 LLM Skills 专注精读编译、跨页织网、观点冲突标记、溯源问答与语义体检。
- **`.obsidian/` 与 `.claudian/` 安全白名单**：`.gitignore`、`lint` 与 Git `pre-commit` 多重拦截 `.obsidian/workspace*.json`、`.obsidian/plugins/` 及 `.claudian/`，严防泄露本机设备指纹与 Claudian 自定义 API Key。

## 目录拓扑

```text
.
├── AGENTS.md                 # 全局系统宪章 (SSOT, ≤180行)
├── CLAUDE.md -> AGENTS.md    # Claudian 兼容软链
├── README.md                 # 项目概览与快速上手
├── MANUAL.md                 # 完整功能与用法说明书
├── .agents/
│   ├── wiki-config.json      # 受控 domains 词表、校验阈值与 qmd 集合配置
│   └── skills/               # 5 大正交 Agent Skills (SSOT)
│       ├── wiki-ingest/
│       ├── wiki-query/
│       ├── wiki-promote/
│       ├── wiki-lint/
│       └── wiki-maintain/
├── .claude/
│   └── skills -> ../.agents/skills
├── _templates/
│   ├── {source,concept,entity,synthesis,moc,output,marp}.md
│   ├── canvas.canvas                # JSON Canvas 1.0 中文白板模板
│   └── web-clipper-template.json    # Obsidian Web Clipper 一键导入模板
├── views/                         # Obsidian Bases (.base) 动态数据库仪表盘 (引擎层随模板导出)
│   ├── all-pages.base             # 全库总览 / 按原语分组 / 卡片画廊
│   ├── review-queue.base          # 待审 (review_needed) 与争议 (disputed) 台账
│   ├── domains.base               # 领域切片 / MOC 枢纽 / 演化综述 / 产出视图
│   └── sources.base               # 原始文献精读与 SHA-256 溯源台账
├── scripts/wiki.py           # 零依赖 Python 3 确定性 CLI 引擎
├── tests/                    # 沙箱隔离 unittest 单测套件
├── raw/
│   ├── inbox/                # 待处理投递缓冲池 (Web Clipper / 本地文件)
│   ├── sources/              # SHA-256 封存只读原件 (YYYY-MM-DD-slug.ext)
│   └── assets/               # 按篇隔离本地附件 (raw/assets/<source-slug>/)
└── wiki/
    ├── index.md              # 脚本自动编译的全局分类目录
    ├── overview.md           # 低频演进的全库宏观全景图
    ├── hot.md                # 高频滚动热记忆 (≤500 词 / 80 行)
    ├── log.md                # 规范化只追加时间线审计日志
    ├── sources/              # type: source
    ├── concepts/             # type: concept
    ├── entities/             # type: entity
    ├── syntheses/            # type: synthesis
    ├── topics/               # type: moc (同簇 ≥4 页按需涌现)
    └── outputs/              # type: output
```

## 快速上手

### 1. 环境与采集配置
- **Python 3.10+**（仅使用标准库，零第三方 `pip` 依赖）
- **Obsidian Desktop**（建议启用官方 `obsidian` CLI 与 **Claudian** 插件，推荐全局安装 `obsidianmd/obsidian-skills`）
- **Defuddle CLI**（用于裸 URL 直接抽取干净 Markdown：`npm install -g defuddle`）
- **QMD 本地混合检索引擎（可选加速）**（`npm install -g @tobilu/qmd`）：运行 `python3 scripts/wiki.py search-setup` 即可在仓库本地生成 `.qmd/` SQLite 索引（已纳入 `.gitignore` 绝不污染 Git）。
  - **零常驻开销统一 CLI 入口**：双端统一按需调用 `python3 scripts/wiki.py search`（无需挂载常驻 MCP 服务，自动寻址 NVM 路径，未装 `qmd` 时无缝降级至内置 Python Okapi BM25F 双语检索与命中片段提取）；
  - **可选本地向量语义/重排激活**：BM25 关键词检索默认零模型秒级可用；当知识库达到数百页并需要本地 GGUF 向量检索与重排（`--mode vsearch|hybrid`）时，先授权 `node-llama-cpp` 后置脚本并运行 `qmd pull && python3 scripts/wiki.py search-sync --embed`（此后日常 `search-sync` 将自动探测向量库并增量同步嵌入）。
- **Obsidian Web Clipper**：在浏览器插件设置中直接导入 [`_templates/web-clipper-template.json`](_templates/web-clipper-template.json)，剪藏网页将自动落入 `raw/inbox/` 并附带标准出处元数据。
- **Git 校验钩子**：克隆或初始化仓库后运行 `python3 scripts/wiki.py install-hooks` 激活 `pre-commit` 硬护栏。
- **定期自动巡检（可选）**：可在 Antigravity 中通过 `/schedule` 或 `/automation` 配置每周定时运行 `python3 scripts/wiki.py search-sync` 与 `/wiki-lint` 输出只读健康报告。

### 2. 常用确定性命令

```bash
# 查看知识库全景状态与按领域/类型切片紧凑目录（省流免全读 index.md）
python3 scripts/wiki.py status
python3 scripts/wiki.py list --domain ai --compact

# 本地文件入库：规范命名、归拢本地/远程图片并封存至 raw/sources/
python3 scripts/wiki.py intake raw/inbox/example.md --slug example-article --date 2026-12-08

# 裸 URL 入库：自动调用 defuddle 抓取正文并下载外链图片到本地 raw/assets/<slug>/
python3 scripts/wiki.py intake "https://example.com/article" --slug example-article

# 从全库 Frontmatter 100% 确定性编译同步 wiki/index.md
python3 scripts/wiki.py index

# 运行全量深度结构、断链、孤岛、双向溯源与不可变校验
python3 scripts/wiki.py lint

# 安全重命名或跨类型迁移词条，并原子重写全库双链（支持在线 --prefer-obsidian）
python3 scripts/wiki.py rename old-slug new-slug [--move-type concept] --dry-run

# 剥离个人数据，导出一套纯净空白通用框架模板
python3 scripts/wiki.py export-template /path/to/clean-wiki-template

# 安装 Git pre-commit 校验钩子（拦截敏感配置、raw/sources 篡改与 lint 错误）
python3 scripts/wiki.py install-hooks

# 初始化/同步本地 qmd 混合检索引擎并检索知识库（自动降级纯 Python 检索）
python3 scripts/wiki.py search-setup
python3 scripts/wiki.py search "知识库" --mode auto --json
python3 scripts/wiki.py search-sync

# 运行完整隔离单测套件
python3 -m unittest discover -s tests -v
```

### 3. 日常 Agent 工作流（五大正交技能）
- **`/wiki-ingest`**：收件箱或 URL 入库 → 两步式思维链编译织网 → 自动 `index`/`log`/`hot`/`lint`。
- **`/wiki-query`**：只读两级检索（`hot.md` + `index.md` → 可扩展 `qmd`），输出严格带管道双链引用的回答。
- **`/wiki-promote`**：将高质量问答、对比表或分析一键沉淀回 `wiki/outputs/` 或 `syntheses/`。
- **`/wiki-lint`**：确定性结构体检 + LLM 语义巡检（矛盾、陈旧论断、概念缺口、MOC 建议），确认后修复。
- **`/wiki-maintain`**：安全重命名/合并/拆分词条、梳理受控领域与 MOC、导出空白框架模板。

## 渐进式建设路线图

- [x] **Stage 1（最小生产级闭环内核）**：双层目录拓扑、`.obsidian` 安全白名单、双端 SSOT、`AGENTS.md`、6 类模板、`scripts/wiki.py` 核心底座与单测、`wiki-ingest` / `wiki-query` / `wiki-promote`。
- [x] **Stage 2（完整工程护栏与采集管线）**：全量深度双向断链/表格转义/双向溯源/孤岛/孤儿附件 Linter、Git `pre-commit` 钩子、`defuddle` URL 自动抓取与外链图片本地化、专用 Web Clipper 模板、`wiki-lint` / `wiki-maintain`、`rename` 与 `export-template`。
- [x] **Stage 3（Obsidian 可视化工作台）**：`views/*.base` 四套动态数据库仪表盘（全库总览、待审与争议台账、领域与 MOC 切片、文献溯源台账）、`_templates/canvas.canvas` 中文白板模板、`_templates/marp.md` 幻灯片模板，以及 `wiki.py lint` 对 `.base` 与 JSON Canvas 1.0 的确定性校验。
- [x] **Stage 4（规模化混合检索与省流切片加速）**：支持项目级 `.qmd/`（`--mask "*/*.md"` 净索引，`.gitignore` 隔离）、统一零常驻开销 `scripts/wiki.py search` / `list` / `search-setup` / `search-sync`（Tier 2 `qmd` BM25/向量/混合检索 + 自动探测向量增量同步 + Tier 1 内置 Python Okapi BM25F 双语检索与片段提取）。
