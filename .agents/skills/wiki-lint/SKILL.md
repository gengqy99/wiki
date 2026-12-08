---
name: wiki-lint
description: Run two-layer health check on the LLM Wiki — deterministic structural linting (broken links, orphans, frontmatter/sources parity, raw hash immutability) followed by LLM semantic audit (contradictions, stale claims, missing concepts, MOC emergence). Read-only until user approves fixes.
---

# Wiki Lint Skill

对个人知识库执行「确定性结构硬校验 + LLM 语义深体检」双层健康巡检。**默认严格只读输出诊断报告**，经用户确认后再执行写盘修复。

## 1. 第一层：确定性结构硬校验（必选）

依次执行并解析 JSON 结果：
```bash
python3 scripts/wiki.py lint --json
python3 scripts/wiki.py status --json
```

重点归类以下客观结构问题：
- **P0（阻断性错误 `ERROR`）**：YAML 契约缺失、`type <-> 目录` 错配、文件名/全局 Stem 冲突、双向断链（`BROKEN_WIKILINK` / `BROKEN_ASSET_EMBED` / `BROKEN_SOURCE_LINK`）、表格内未转义管道符（`UNESCAPED_TABLE_PIPE`）、YAML `sources` 与 `## 参考来源` 双向不一致或非法引用 `output` 页、`raw/sources/` SHA-256 篡改报警、`.canvas` 缺少同名宿主 `.md` 页（`CANVAS_MISSING_HOST_PAGE`）、`index.md` 漂移、`hot.md` 超限、遗留命令包装冲突。
- **P2（结构卫生警告 `WARN`）**：孤岛页（`ORPHAN_PAGE`）、孤儿附件（`ORPHAN_ASSET`）、未编译原件（`UNCOMPILED_RAW_SOURCE`）、未登记领域（`UNREGISTERED_DOMAIN`）、裸双链缺少中文显示别名（`UNPIPED_WIKILINK`）、已满 ≥4 页但缺少 `topics/` MOC 的领域（`MOC_CANDIDATE`）。

## 2. 第二层：LLM 语义深度体检

读取 `wiki/hot.md` 与 `wiki/overview.md`（≤150 页时通读 `wiki/index.md`，>150 页时用 `python3 scripts/wiki.py list [--domain <domain>] [--review-needed]` 分片拉取清单），抽样或按领域巡检高价值页面，重点挖掘脚本无法判定的 **P1 语义问题**：
1. **潜在观点矛盾**：跨多篇概念/综述页是否存在尚未标红（`[!warning]` / `status: disputed`）的隐性结论冲突；
2. **陈旧待迭代论断**：较新入库的 `sources/` 是否已推翻或细化了旧概念页的表述；
3. **缺失的核心词条**：多篇页面反复提及但尚未建立独立页的高频概念或实体；
4. **重复语义页**：不同文件名但实质表达同一概念的候选合并页；
5. **知识盲区与下一步阅读建议**：指出当前主题链条上的关键数据缺口，推荐值得补充检索的问题或原始资料。

## 3. 输出分级体检报告与受控修复

1. 按 **P0（结构阻断） → P1（语义矛盾/缺口/MOC 建议） → P2（卫生清理）** 输出清晰清单，并为每项附具体修复提案。
2. **停顿等待用户拍板**（明确确认要修复全部项还是指定子集）。
3. 获批修复后：
   - 涉及重命名/改分类时优先调用 `wiki-maintain`（`scripts/wiki.py rename`）；
   - 修复完成后依次运行 `python3 scripts/wiki.py index`、`python3 scripts/wiki.py log lint "<体检与修复摘要>" --files ...`、`python3 scripts/wiki.py search-sync --if-enabled`、更新 `wiki/hot.md`（若新建 MOC 或领域则同步更新 `wiki/overview.md`），并以 `python3 scripts/wiki.py lint` 归零错误收尾；
   - 保留工作区 Diff 供用户审阅（严禁自动 `git push`）。
