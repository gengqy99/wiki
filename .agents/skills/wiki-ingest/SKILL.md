---
name: wiki-ingest
description: Ingest raw sources (from raw/inbox/, web URLs via defuddle, sealed raw/sources/, or local files) into the compiled LLM Wiki using two-step planning, remote/local image localization, SHA-256 idempotency, risk-tiered gating, and deterministic index/log/lint sync.
---

# Wiki Ingest Skill

将原始资料编译并织网进 `wiki/`，严格遵循根目录 `AGENTS.md` 中的双语、命名、Frontmatter 与不可变契约。

## 1. 前置检查与原始资料封存（Intake）

1. 运行 `python3 scripts/wiki.py status --json` 了解当前 `raw/inbox/`、`raw/sources/` 待编译队列及已登记领域。
2. 检查 `git status -s`：若为**单篇交互入库**且工作区已有上次未提交的无关改动，先提醒用户确认是否先提交检查点，避免两次操作 Diff 混杂。
3. **多渠道封存与幂等查重**：
   - **渠道 A（Obsidian Web Clipper / 本地拖入 `raw/inbox/`）**：确定简洁英文小写 `kebab-case` 词干 `--slug` 与 `--date YYYY-MM-DD`，运行：
     ```bash
     python3 scripts/wiki.py intake raw/inbox/<filename> --slug <source-slug> --date <YYYY-MM-DD> --json
     ```
   - **渠道 B（裸 URL 直抓）**：直接把网页 URL 传给 `intake`，引擎将自动调用全局 `defuddle` CLI 提取干净 Markdown 与出处元数据，并自动下载外链图片至 `raw/assets/YYYY-MM-DD-<source-slug>/`：
     ```bash
     python3 scripts/wiki.py intake "https://example.com/article" --slug <source-slug> --json
     ```
     （如需离线跳过外链抓图，可附加 `--no-download-images`。）
   - **幂等与不可变**：若返回 `"duplicate": true` 且 `wiki/sources/` 已有对应编译页，**直接报告幂等跳过**（除非用户明确要求重新编译）。若资料已在 `raw/sources/` 中但尚未编译，直接读取其 `raw_path` 与 `raw_sha256` 进入下一步。**严禁修改 `raw/sources/` 内已封存文件。**

## 2. 两步式思维链编译（Two-Step CoT）

### Step 1：精读与变更规划（禁止边读边写）

1. 完整阅读封存原件（PDF 与图片直接用多模态能力阅读；Markdown 中若含本地图片 `![[raw/assets/...]]`，按需读取关键图表以补全上下文与中文图注）。
2. 读取 `wiki/hot.md` 与 `.agents/wiki-config.json`（核对已登记 `registered_domains`，避免造出同义领域词）；中小型库（≤150 页）直接通读 `wiki/index.md`，大规模库（>150 页）改用 `python3 scripts/wiki.py list [--domain <domain>] --compact` 核对既有词干与领域簇，并配合 `python3 scripts/wiki.py search "<核心主题词>" --mode auto --json` 召回高相关候选页，避免全读巨型 `index.md`。
3. 形成结构化编译计划：
   - **文献摘要页**：拟新建 `wiki/sources/<slug>.md`（含核心摘要、可证伪 Key Claims、关键摘录及与全库关联）。
   - **跨页增量织网**：列出拟更新的既有 `concepts/`、`entities/`、`syntheses/`、`topics/` 页，以及确实需要新建的原子页（**优先更新既有页，避免语义重复造页**）。
   - **冲突与演进检测**：对照既有页面，识别是否存在正面观点冲突或旧认知被新证据取代的情况。
   - **MOC 涌现检查**：检查是否有某一主题簇达到 **≥4 个相关概念/实体/综述页**但尚未建立 `wiki/topics/<topic>.md`。

### 风险分级门控（Adaptive Gate）

满足以下**任意一项**时，**必须在 Step 1 结束时暂停**，向用户清晰展示变更规划与分歧点，等待确认后再执行 Step 2：
- 发现与既有页面结论存在直接观点冲突（Contradiction）；
- 计划对既有页面执行合并、拆分或重命名；
- 单次批量入库数量 **>3 篇**；
- 用户在指令中要求先讨论核心要点或侧重点。

若为常规无冲突增量入库（且无上述高风险条件），直接连续执行 Step 2。

### Step 2：UTF-8 原子落盘与确定性簿记

1. 依据 `_templates/` 与 `AGENTS.md` 契约，直接通过文件系统 UTF-8 写入/更新受影响页面：
   - 文件名严格英文 `kebab-case` 且跨 `wiki/` 全局唯一，不与 `index`/`overview`/`hot`/`log` 撞名；
   - 中文主叙事 + 精准保留英文术语；正文中内部引用强制用管道双链 `[[slug|中文或标准显示名]]`（Markdown 表格内转义为 `[[slug\|显示名]]`）；
   - `concept`/`entity`/`synthesis` 页的 YAML `sources` 至少包含 1 项且与文末 `## 参考来源` 保持双向一致；
   - 若存在待决争议，按规范插入 `> [!warning] 观点冲突 (Contradiction)` 并设置 `status: disputed` 与 `review_needed: true`；旧认知迭代使用 `> [!note]- 认知演进 (Superseded)`。
2. 若引入了经确认的新一级领域，同步登记到 `.agents/wiki-config.json` 的 `registered_domains`。
3. **绝对不要手工编辑 `wiki/index.md`**，依次执行确定性簿记命令：
   ```bash
   python3 scripts/wiki.py index
   python3 scripts/wiki.py log ingest "<文章标题>" --summary "<一句话编译摘要>" --files <touched_files...>
   ```
4. 滚动覆写 `wiki/hot.md`（严格控制在 **≤500 词且 ≤80 行**）；仅在新增领域或新增 `topics/` MOC 时按需更新 `wiki/overview.md`。
5. 同步刷新项目级 `.qmd/` 本地检索索引（未初始化时自动静默跳过）：`python3 scripts/wiki.py search-sync --if-enabled`。
6. 运行最终结构硬校验，确保退出码为 `0`：
   ```bash
   python3 scripts/wiki.py lint
   ```

## 3. Git 交付规则

- **单篇交互模式**：校验通过后保留修改在 Git 工作区不自动 Commit，输出清晰的变更页面清单、核心洞见与任何 `WARN` 提示供用户审阅。
- **批量入库模式（>1 篇）**：每成功编译并通过 `wiki.py lint` 一篇，创建一个规范本地原子提交（如 `wiki(ingest): <source-slug>`），防止多篇混杂。
- **严禁自动执行 `git push`**。
