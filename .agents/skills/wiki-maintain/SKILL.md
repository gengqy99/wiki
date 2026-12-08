---
name: wiki-maintain
description: Perform structural wiki refactoring and framework maintenance — safe page rename/re-categorization (obsidian-cli online preference with offline Python rewrite fallback), page merge/split, MOC reorganization, domain registry grooming, and clean template export.
---

# Wiki Maintain Skill

负责知识库的低频结构重构与通用框架运维。凡涉及**重命名、合并、拆分或跨目录迁移**的操作，默认先展示影响面规划并获得用户确认后再落盘。

## 1. 安全重命名与跨类型迁移（Rename / Move）

- **严禁直接使用 shell `mv` 移动已入网的 `wiki/` 页面**，必须通过确定性双链重写保障零断链：
  1. 先用 `--dry-run` 预览所有受影响的反向双链文件：
     ```bash
     python3 scripts/wiki.py rename <old-slug> <new-slug> [--move-type <type>] --dry-run --json
     ```
  2. 确认无误后执行（若 Obsidian 桌面端在线且未改变 `type` 可加 `--prefer-obsidian` 优先联动 `obsidian rename`，离线自动回退至 Python 全库原子双链重写并自动重编 `wiki/index.md`）：
     ```bash
     python3 scripts/wiki.py rename <old-slug> <new-slug> [--move-type <type>] --prefer-obsidian
     ```
  3. 同步检查旧名称是否需要保留在目标页面的 `aliases` 中，以便未来双链补全仍能命中旧称呼。

## 2. 页面合并（Merge）与拆分（Split）

- **合并重复概念/实体页**：
  1. 选定保留的规范主词条（Canonical Slug），将次词条的核心内容、来源引用与双语别名完整并入主词条；
  2. 将全库指向次词条的双链与 YAML `sources` 统一改写指向主词条（可先借 `rename` 思路扫描所有引用），再删除冗余次词条；
  3. 同步更新 `index.md`、`hot.md` 并记录 `log maintain`。
- **拆分过载大页**：
  1. 当单一概念/综述页膨胀为多个独立子主题时，按 `_templates/` 拆分为独立原子页并在原页保留总览与管道双链导航；
  2. 当主题簇达到 **≥4 页**时，按 `_templates/moc.md` 创建 `wiki/topics/<topic>.md` 并更新 `wiki/overview.md`。

## 3. 受控领域词表与框架导出（Domains & Export）

- **领域词表梳理**：维护 `.agents/wiki-config.json` 中的 `registered_domains`，合并同义变体（如统一 `pkm` → `knowledge-management`）。
- **一键导出通用空白框架模板**：
  ```bash
  python3 scripts/wiki.py export-template <target_dir>
  ```
  自动剥离 `raw/` 与 `wiki/` 个人实例数据，导出纯净可复用引擎层并自动跑通 `lint` 验收。
- **安装/修复 Git 校验钩子**：
  ```bash
  python3 scripts/wiki.py install-hooks
  ```

## 4. 收尾验收

每次重构或维护完成后，必须执行：
1. `python3 scripts/wiki.py index`
2. `python3 scripts/wiki.py log maintain "<重构或维护摘要>" --files <touched_files...>`
3. `python3 scripts/wiki.py search-sync --if-enabled`
4. 按需滚动更新 `wiki/hot.md` 与 `wiki/overview.md`
5. `python3 scripts/wiki.py lint` 确保退出码为 `0`（零错误），保留工作区 Diff 供审阅（绝不自动 `git push`）。
