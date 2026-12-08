"""Sandboxed unit & end-to-end tests for scripts/wiki.py (Python stdlib only)."""

from __future__ import annotations

import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
WIKI_SCRIPT = REPO_ROOT / "scripts" / "wiki.py"

spec = importlib.util.spec_from_file_location("wiki_cli", WIKI_SCRIPT)
assert spec is not None and spec.loader is not None
wiki = importlib.util.module_from_spec(spec)
sys.modules["wiki_cli"] = wiki
spec.loader.exec_module(wiki)


def run_cli(*argv: str) -> tuple[int, str, str]:
    out = io.StringIO()
    err = io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = wiki.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def create_sandbox_vault(base: Path, registered_domains: list[str] | None = None) -> Path:
    """Create a clean isolated vault matching the repository layout."""
    for rel in (
        ".agents/skills/wiki-ingest",
        ".agents/skills/wiki-query",
        ".claude",
        ".obsidian",
        "_templates",
        "views",
        "scripts",
        "tests",
        "raw/inbox",
        "raw/sources",
        "raw/assets",
        "wiki/sources",
        "wiki/concepts",
        "wiki/entities",
        "wiki/syntheses",
        "wiki/topics",
        "wiki/outputs",
    ):
        (base / rel).mkdir(parents=True, exist_ok=True)

    (base / "AGENTS.md").write_text("# Agents Schema\n\nMinimal test schema.\n", encoding="utf-8")
    (base / "README.md").write_text("# Test Wiki\n", encoding="utf-8")
    (base / ".gitignore").write_text(".obsidian/*\n!.obsidian/app.json\n", encoding="utf-8")
    (base / ".obsidian/app.json").write_text('{"attachmentFolderPath": "raw/assets"}\n', encoding="utf-8")
    os.symlink("AGENTS.md", base / "CLAUDE.md")
    os.symlink("../.agents/skills", base / ".claude/skills")

    (base / ".agents/wiki-config.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "registered_domains": registered_domains if registered_domains is not None else ["ai"],
                "limits": {
                    "agents_max_lines": 180,
                    "hot_max_words": 500,
                    "hot_max_lines": 80,
                    "summary_max_chars": 120,
                    "moc_cluster_threshold": 4,
                    "binary_warn_mb": 10,
                },
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    for skill_name in ("wiki-ingest", "wiki-query"):
        (base / ".agents/skills" / skill_name / "SKILL.md").write_text(
            f'---\nname: {skill_name}\ndescription: "Run {skill_name}"\n---\n\n# {skill_name}\n',
            encoding="utf-8",
        )

    (base / "wiki/overview.md").write_text("# Overview\n", encoding="utf-8")
    (base / "wiki/hot.md").write_text("# Hot Context\n\nActive test thread.\n", encoding="utf-8")
    (base / "wiki/log.md").write_text(
        "# Log\n\n## [2026-12-08 10:00] maintain | Init sandbox\n- Init.\n",
        encoding="utf-8",
    )

    code, _, err = run_cli("--root", str(base), "index")
    assert code == 0, err
    return base


class FrontmatterParserTests(unittest.TestCase):
    def test_parses_quotes_lists_comments_and_dates(self) -> None:
        text = (
            "---\n"
            "# comment line\n"
            'title: "Karpathy: \\"LLM Wiki\\" #1"\n'
            'aliases: ["知识库, 个人", LLM Wiki]\n'
            "type: concept  # trailing comment\n"
            "summary: 简洁中文摘要\n"
            "domains:\n"
            "  - ai\n"
            "  - knowledge-management\n"
            "status: active\n"
            "review_needed: true\n"
            "created: 2026-12-08\n"
            "updated: 2026-12-08\n"
            "---\n\nBody text.\n"
        )
        fm, body, has_bom = wiki.parse_frontmatter(text)
        self.assertFalse(has_bom)
        self.assertEqual(fm["title"], 'Karpathy: "LLM Wiki" #1')
        self.assertEqual(fm["aliases"], ["知识库, 个人", "LLM Wiki"])
        self.assertEqual(fm["type"], "concept")
        self.assertEqual(fm["domains"], ["ai", "knowledge-management"])
        self.assertIs(fm["review_needed"], True)
        self.assertEqual(fm["created"], "2026-12-08")
        self.assertIn("Body text.", body)

    def test_parses_escaped_trailing_backslash_and_indented_literal_block(self) -> None:
        text = (
            "---\n"
            'title: "Path\\\\"\n'
            "summary: |\n"
            "  first line\n"
            "    indented second line\n"
            "---\n\nBody.\n"
        )
        fm, _, _ = wiki.parse_frontmatter(text)
        self.assertEqual(fm["title"], "Path\\")
        self.assertEqual(fm["summary"], "first line\n  indented second line")

    def test_detects_bom_and_missing_delimiter(self) -> None:
        _, _, has_bom = wiki.parse_frontmatter("\ufeff---\ntitle: Hi\n---\nbody")
        self.assertTrue(has_bom)
        with self.assertRaises(wiki.FrontmatterParseError):
            wiki.parse_frontmatter("no frontmatter here")


class IntakeAndEndToEndTests(unittest.TestCase):
    def test_markdown_intake_local_image_localization_and_idempotency(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = create_sandbox_vault(Path(tmp))
            img1 = root / "raw/assets/diagram.png"
            img1.write_bytes(b"\x89PNG\r\nfake1")
            img2 = root / "raw/inbox/chart.jpg"
            img2.write_bytes(b"\xff\xd8fake2")

            inbox_md = root / "raw/inbox/中文剪藏文章.md"
            inbox_md.write_text(
                "# LLM Wiki\n\n"
                "![[diagram.png|400]]\n"
                "![性能图](chart.jpg)\n"
                "![远程图](https://example.com/remote.png)\n",
                encoding="utf-8",
            )

            code, out, err = run_cli(
                "--root",
                str(root),
                "intake",
                "raw/inbox/中文剪藏文章.md",
                "--slug",
                "karpathy-llm-wiki",
                "--date",
                "2026-12-08",
                "--no-download-images",
                "--json",
            )
            self.assertEqual(code, 0, err)
            res = json.loads(out)
            self.assertFalse(res["duplicate"])
            self.assertEqual(res["raw_path"], "raw/sources/2026-12-08-karpathy-llm-wiki.md")
            self.assertEqual(len(res["assets_moved"]), 2)
            self.assertFalse(inbox_md.exists())
            self.assertFalse(img1.exists())
            self.assertFalse(img2.exists())

            sealed = (root / res["raw_path"]).read_text(encoding="utf-8")
            self.assertIn("![[raw/assets/2026-12-08-karpathy-llm-wiki/diagram.png|400]]", sealed)
            self.assertIn("![[raw/assets/2026-12-08-karpathy-llm-wiki/chart.jpg|性能图]]", sealed)
            self.assertIn("![远程图](https://example.com/remote.png)", sealed)

            # Re-intaking exact same sealed content triggers SHA-256 idempotent skip
            dup_drop = root / "raw/inbox/dup.md"
            dup_drop.write_text(sealed, encoding="utf-8")
            code, out2, err2 = run_cli(
                "--root",
                str(root),
                "intake",
                "raw/inbox/dup.md",
                "--slug",
                "another-slug",
                "--date",
                "2026-12-08",
                "--no-download-images",
                "--json",
            )
            self.assertEqual(code, 0, err2)
            res2 = json.loads(out2)
            self.assertTrue(res2["duplicate"])
            self.assertEqual(res2["raw_path"], res["raw_path"])

            # Re-intaking ORIGINAL unsealed markdown + local images on a different date & slug must also deduplicate
            (root / "raw/assets/diagram.png").write_bytes(b"\x89PNG\r\nfake1")
            (root / "raw/inbox/chart.jpg").write_bytes(b"\xff\xd8fake2")
            orig_redrop = root / "raw/inbox/reclip.md"
            orig_redrop.write_text(
                "# LLM Wiki\n\n"
                "![[diagram.png|400]]\n"
                "![性能图](chart.jpg)\n"
                "![远程图](https://example.com/remote.png)\n",
                encoding="utf-8",
            )
            code, out_cross, err_cross = run_cli(
                "--root",
                str(root),
                "intake",
                "raw/inbox/reclip.md",
                "--slug",
                "cross-day-slug",
                "--date",
                "2026-12-09",
                "--no-download-images",
                "--json",
            )
            self.assertEqual(code, 0, err_cross)
            res_cross = json.loads(out_cross)
            self.assertTrue(res_cross["duplicate"])
            self.assertEqual(res_cross["raw_path"], res["raw_path"])
            self.assertEqual(res_cross["raw_sha256"], res["raw_sha256"])
            self.assertFalse((root / "raw/sources/2026-12-09-cross-day-slug.md").exists())

            # Overwriting same sealed target with different content must fail
            diff_drop = root / "raw/inbox/diff.md"
            diff_drop.write_text("# Different Content\n", encoding="utf-8")
            code, _, _ = run_cli(
                "--root",
                str(root),
                "intake",
                "raw/inbox/diff.md",
                "--slug",
                "karpathy-llm-wiki",
                "--date",
                "2026-12-08",
            )
            self.assertEqual(code, 1)

    def test_url_defuddle_intake_and_remote_image_localization(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = create_sandbox_vault(Path(tmp))
            fake_md = (
                "---\n"
                'title: "Remote Article"\n'
                'source_url: "https://example.com/posts/llm-wiki"\n'
                "---\n\n"
                "# Remote Article\n\n"
                "![架构图](https://cdn.example.com/arch.png)\n"
                "![坏链图](https://cdn.example.com/broken.png)\n"
                "```markdown\n"
                "![代码示例不下载](https://cdn.example.com/code.png)\n"
                "```\n"
            )

            def fake_download(url: str) -> tuple[bytes, str]:
                if "broken.png" in url:
                    raise wiki.WikiError("HTTP 404")
                return b"\x89PNG\r\nremote-bytes", ".png"

            with mock.patch.object(
                wiki,
                "_fetch_url_with_defuddle",
                return_value=(fake_md, {"title": "Remote Article", "url": "https://example.com/posts/llm-wiki"}),
            ), mock.patch.object(wiki, "_download_remote_image", side_effect=fake_download):
                code, out, err = run_cli(
                    "--root",
                    str(root),
                    "intake",
                    "https://example.com/posts/llm-wiki",
                    "--date",
                    "2026-12-08",
                    "--json",
                )
            self.assertEqual(code, 0, err)
            res = json.loads(out)
            self.assertEqual(res["raw_path"], "raw/sources/2026-12-08-llm-wiki.md")
            self.assertEqual(len(res["assets_moved"]), 1)
            self.assertEqual(len(res["download_warnings"]), 1)

            sealed_text = (root / res["raw_path"]).read_text(encoding="utf-8")
            self.assertIn("![[raw/assets/2026-12-08-llm-wiki/img-01.png|架构图]]", sealed_text)
            self.assertIn("![坏链图](https://cdn.example.com/broken.png)", sealed_text)
            self.assertIn("![代码示例不下载](https://cdn.example.com/code.png)", sealed_text)
            self.assertTrue((root / "raw/assets/2026-12-08-llm-wiki/img-01.png").is_file())

            # Re-intaking same URL on a later date (with updated clipped_at & remote image) must deduplicate
            fake_md_next_day = (
                "---\n"
                'title: "Remote Article"\n'
                'source_url: "https://example.com/posts/llm-wiki"\n'
                'clipped_at: "2026-12-09"\n'
                "---\n\n"
                "# Remote Article\n\n"
                "![架构图](https://cdn.example.com/arch.png)\n"
                "![坏链图](https://cdn.example.com/broken.png)\n"
                "```markdown\n"
                "![代码示例不下载](https://cdn.example.com/code.png)\n"
                "```\n"
            )
            with mock.patch.object(
                wiki,
                "_fetch_url_with_defuddle",
                return_value=(fake_md_next_day, {"title": "Remote Article", "url": "https://example.com/posts/llm-wiki"}),
            ), mock.patch.object(wiki, "_download_remote_image", side_effect=fake_download):
                code2, out_dup, err_dup = run_cli(
                    "--root",
                    str(root),
                    "intake",
                    "https://example.com/posts/llm-wiki",
                    "--date",
                    "2026-12-09",
                    "--slug",
                    "llm-wiki-reclip",
                    "--json",
                )
            self.assertEqual(code2, 0, err_dup)
            res_dup = json.loads(out_dup)
            self.assertTrue(res_dup["duplicate"])
            self.assertEqual(res_dup["raw_path"], res["raw_path"])
            self.assertEqual(res_dup["raw_sha256"], res["raw_sha256"])

    def test_binary_pdf_intake_preserves_exact_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = create_sandbox_vault(Path(tmp))
            pdf_bytes = b"%PDF-1.7\n\x00\x01binary-payload\n%%EOF\n"
            src_pdf = root / "raw/inbox/论文终稿(1).pdf"
            src_pdf.write_bytes(pdf_bytes)

            code, out, err = run_cli(
                "--root",
                str(root),
                "intake",
                "raw/inbox/论文终稿(1).pdf",
                "--slug",
                "attention-paper",
                "--date",
                "2026-12-08",
                "--json",
            )
            self.assertEqual(code, 0, err)
            res = json.loads(out)
            sealed_pdf = root / res["raw_path"]
            self.assertEqual(sealed_pdf.read_bytes(), pdf_bytes)
            self.assertEqual(res["raw_sha256"], wiki.compute_sha256_bytes(pdf_bytes))

    def test_full_end_to_end_compile_index_log_status_and_lint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = create_sandbox_vault(Path(tmp), registered_domains=["ai"])
            (root / "raw/inbox/llm-wiki.md").write_text("# LLM Wiki\nPersistent wiki.\n", encoding="utf-8")
            code, out, err = run_cli(
                "--root",
                str(root),
                "intake",
                "raw/inbox/llm-wiki.md",
                "--slug",
                "karpathy-llm-wiki",
                "--date",
                "2026-12-08",
                "--json",
            )
            self.assertEqual(code, 0, err)
            intake_info = json.loads(out)

            (root / "wiki/sources/karpathy-llm-wiki.md").write_text(
                "---\n"
                'title: "Karpathy: LLM Wiki"\n'
                'aliases: ["LLM Wiki 原文", "Karpathy LLM Wiki"]\n'
                "type: source\n"
                'summary: "提出用 LLM 持续维护持久化 Markdown 知识库以替代无状态 RAG。"\n'
                "domains: [ai]\n"
                "status: active\n"
                "created: 2026-12-08\n"
                "updated: 2026-12-08\n"
                f'raw_path: "{intake_info["raw_path"]}"\n'
                f'raw_sha256: "{intake_info["raw_sha256"]}"\n'
                "---\n\n"
                "# Karpathy: LLM Wiki\n\n"
                "核心概念见 [[llm-wiki|LLM 知识库]]。\n\n"
                "## 参考来源\n\n"
                f'- [[{intake_info["raw_path"]}|原件]]\n',
                encoding="utf-8",
            )
            (root / "wiki/concepts/llm-wiki.md").write_text(
                "---\n"
                'title: "LLM 知识库 | 编译模式"\n'
                'aliases: ["LLM 知识库", "LLM Wiki"]\n'
                "type: concept\n"
                'summary: "通过增量编译而非查询时重算构建复利型知识图谱。"\n'
                "domains: [ai]\n"
                "status: active\n"
                "review_needed: true\n"
                "created: 2026-12-08\n"
                "updated: 2026-12-08\n"
                'sources: ["[[karpathy-llm-wiki]]"]\n'
                "---\n\n"
                "参见 [[karpathy-llm-wiki|Karpathy: LLM Wiki]]。\n\n"
                "| 概念 | 说明 |\n"
                "| :--- | :--- |\n"
                "| [[karpathy-llm-wiki\\|Karpathy 原文]] | 合法表格转义双链 |\n\n"
                "```markdown\n"
                "[[fake-link-in-code]]\n"
                "```\n"
                "%% [[fake-link-in-comment]] %%\n"
                "行内代码 `[[fake-inline]]` 与公式 $[[fake-math]]$。\n\n"
                "## 参考来源\n\n"
                "- [[karpathy-llm-wiki|Karpathy: LLM Wiki]]\n",
                encoding="utf-8",
            )

            code, _, err = run_cli("--root", str(root), "index")
            self.assertEqual(code, 0, err)
            index_content = (root / "wiki/index.md").read_text(encoding="utf-8")
            self.assertIn(r"[[llm-wiki\|LLM 知识库 \| 编译模式]]", index_content)
            self.assertIn("`active ⚑`", index_content)

            code, _, err = run_cli("--root", str(root), "index", "--check")
            self.assertEqual(code, 0, err)

            code, _, err = run_cli(
                "--root",
                str(root),
                "log",
                "ingest",
                "Karpathy LLM Wiki",
                "--summary",
                "首次编译入库测试",
                "--files",
                "wiki/sources/karpathy-llm-wiki.md",
                "wiki/concepts/llm-wiki.md",
                "--timestamp",
                "2026-12-08 12:30",
            )
            self.assertEqual(code, 0, err)

            code, status_out, err = run_cli("--root", str(root), "status", "--json")
            self.assertEqual(code, 0, err)
            st = json.loads(status_out)
            self.assertEqual(st["total_pages"], 2)
            self.assertEqual(st["raw_uncompiled"], [])
            self.assertEqual(st["review_needed"], ["wiki/concepts/llm-wiki.md"])

            code, lint_out, err = run_cli("--root", str(root), "lint", "--json")
            self.assertEqual(code, 0, err)
            lint_res = json.loads(lint_out)
            self.assertTrue(lint_res["ok"])
            self.assertEqual(lint_res["error_count"], 0)
            self.assertEqual(lint_res["warning_count"], 0)


class DeepLintAndRefactorTests(unittest.TestCase):
    def test_catches_deep_links_sources_parity_orphans_assets_and_moc_candidates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = create_sandbox_vault(Path(tmp), registered_domains=["ai"])

            raw_file = root / "raw/sources/2026-12-08-paper.md"
            raw_file.write_text("original truth\n", encoding="utf-8")
            orig_sha = wiki.compute_sha256_file(raw_file)

            # Uncompiled raw source + orphan asset
            (root / "raw/sources/2026-12-08-uncompiled.md").write_text("pending\n", encoding="utf-8")
            (root / "raw/assets/unused.png").write_bytes(b"\x89PNGunused")

            (root / "wiki/sources/paper.md").write_text(
                "---\n"
                'title: "Paper"\n'
                'aliases: ["论文", "Paper"]\n'
                "type: source\n"
                'summary: "测试来源页"\n'
                "domains: [new-domain]\n"
                "status: active\n"
                "created: 2026-12-08\n"
                "updated: 2026-12-08\n"
                'raw_path: "raw/sources/2026-12-08-paper.md"\n'
                f'raw_sha256: "{orig_sha}"\n'
                "---\n\n"
                "断链 [[non-existent|不存在]]，坏图 ![[raw/assets/nope.png]]，大小写错 [[Paper|大写]]。\n"
                "裸双链 [[c1]]。\n\n"
                "| 列1 | 列2 |\n"
                "| :--- | :--- |\n"
                "| [[c1|未转义表格管道符]] | 错误 |\n",
                encoding="utf-8",
            )
            # Tamper with immutable raw file!
            raw_file.write_text("tampered truth!\n", encoding="utf-8")

            # Create 4 concept pages in domain 'ai' to trigger MOC_CANDIDATE (>=4)
            for idx in range(1, 5):
                extra_body = (
                    "## 参考来源\n\n- [[paper|Paper]]\n"
                    if idx != 2
                    else "缺少参考来源章节。\n"
                )
                status_val = "disputed" if idx == 3 else "active"
                (root / f"wiki/concepts/c{idx}.md").write_text(
                    "---\n"
                    f'title: "概念 {idx}"\n'
                    f'aliases: ["概念 {idx}", "C{idx}"]\n'
                    "type: concept\n"
                    f'summary: "概念 {idx} 摘要"\n'
                    "domains: [ai]\n"
                    f"status: {status_val}\n"
                    "created: 2026-12-08\n"
                    "updated: 2026-12-08\n"
                    'sources: ["[[paper]]"]\n'
                    "---\n\n"
                    f"{extra_body}",
                    encoding="utf-8",
                )

            code, out, _ = run_cli("--root", str(root), "lint", "--json")
            self.assertEqual(code, 1)
            res = json.loads(out)
            err_codes = {e["code"] for e in res["errors"]}
            warn_codes = {w["code"] for w in res["warnings"]}

            self.assertIn("RAW_HASH_MISMATCH", err_codes)
            self.assertIn("BROKEN_WIKILINK", err_codes)
            self.assertIn("BROKEN_ASSET_EMBED", err_codes)
            self.assertIn("CASE_MISMATCH_LINK", err_codes)
            self.assertIn("UNESCAPED_TABLE_PIPE", err_codes)
            self.assertIn("MISSING_SOURCES_SECTION", err_codes)
            self.assertIn("INDEX_OUT_OF_SYNC", err_codes)

            self.assertIn("UNREGISTERED_DOMAIN", warn_codes)
            self.assertIn("UNPIPED_WIKILINK", warn_codes)
            self.assertIn("DISPUTED_MISSING_CALLOUT_OR_REVIEW", warn_codes)
            self.assertIn("ORPHAN_PAGE", warn_codes)
            self.assertIn("MOC_CANDIDATE", warn_codes)
            self.assertIn("UNCOMPILED_RAW_SOURCE", warn_codes)
            self.assertIn("ORPHAN_ASSET", warn_codes)

    def test_rename_and_move_type_rewrites_all_links_safely(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = create_sandbox_vault(Path(tmp), registered_domains=["ai"])
            raw_file = root / "raw/sources/2026-12-08-src.md"
            raw_file.write_text("source content\n", encoding="utf-8")
            sha = wiki.compute_sha256_file(raw_file)

            (root / "wiki/sources/src-one.md").write_text(
                "---\n"
                'title: "Source One"\n'
                'aliases: ["来源一", "Source One"]\n'
                "type: source\n"
                'summary: "来源摘要"\n'
                "domains: [ai]\n"
                "status: active\n"
                "created: 2026-12-08\n"
                "updated: 2026-12-08\n"
                'raw_path: "raw/sources/2026-12-08-src.md"\n'
                f'raw_sha256: "{sha}"\n'
                "---\n\n"
                "关联 [[old-idea|旧想法]] 与 [[old-idea#sec|章节]]。\n"
                "| 词条 |\n| :--- |\n| [[old-idea\\|表格内旧想法]] |\n"
                "```markdown\n[[old-idea|代码块内不改写]]\n```\n",
                encoding="utf-8",
            )
            (root / "wiki/concepts/old-idea.md").write_text(
                "---\n"
                'title: "旧想法"\n'
                'aliases: ["旧想法", "Old Idea"]\n'
                "type: concept\n"
                'summary: "待迁移概念"\n'
                "domains: [ai]\n"
                "status: active\n"
                "created: 2026-12-08\n"
                "updated: 2026-12-08\n"
                'sources: ["[[src-one]]"]\n'
                "---\n\n"
                "## 参考来源\n\n- [[src-one|Source One]]\n",
                encoding="utf-8",
            )
            (root / "wiki/outputs/memo.md").write_text(
                "---\n"
                'title: "备忘"\n'
                'aliases: ["备忘", "Memo"]\n'
                "type: output\n"
                'summary: "引用旧想法"\n'
                "domains: [ai]\n"
                "status: active\n"
                "created: 2026-12-08\n"
                "updated: 2026-12-08\n"
                'sources: ["[[old-idea]]"]\n'
                "---\n\n"
                "嵌入 ![[old-idea]]。\n\n"
                "## 参考来源\n\n- [[old-idea|旧想法]]\n",
                encoding="utf-8",
            )
            run_cli("--root", str(root), "index")

            code, out, err = run_cli(
                "--root",
                str(root),
                "rename",
                "old-idea",
                "new-thesis",
                "--move-type",
                "synthesis",
                "--json",
            )
            self.assertEqual(code, 0, err)
            res = json.loads(out)
            self.assertEqual(res["to"], "wiki/syntheses/new-thesis.md")
            self.assertFalse((root / "wiki/concepts/old-idea.md").exists())
            self.assertTrue((root / "wiki/syntheses/new-thesis.md").is_file())

            src_text = (root / "wiki/sources/src-one.md").read_text(encoding="utf-8")
            self.assertIn("[[new-thesis|旧想法]]", src_text)
            self.assertIn("[[new-thesis#sec|章节]]", src_text)
            self.assertIn(r"[[new-thesis\|表格内旧想法]]", src_text)
            self.assertIn("[[old-idea|代码块内不改写]]", src_text)

            memo_text = (root / "wiki/outputs/memo.md").read_text(encoding="utf-8")
            self.assertIn('sources: ["[[new-thesis]]"]', memo_text)
            self.assertIn("![[new-thesis]]", memo_text)

            code, lint_out, _ = run_cli("--root", str(root), "lint", "--json")
            self.assertEqual(code, 0, lint_out)

    def test_forbids_output_in_sources_and_rewrites_canvas_on_rename(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = create_sandbox_vault(Path(tmp), registered_domains=["ai"])
            raw_file = root / "raw/sources/2026-12-08-src.md"
            raw_file.write_text("source content\n", encoding="utf-8")
            sha = wiki.compute_sha256_file(raw_file)

            (root / "wiki/sources/src-base.md").write_text(
                "---\n"
                'title: "Base Source"\n'
                'aliases: ["基础文献", "Base Source"]\n'
                "type: source\n"
                'summary: "文献摘要"\n'
                "domains: [ai]\n"
                "status: active\n"
                "created: 2026-12-08\n"
                "updated: 2026-12-08\n"
                'raw_path: "raw/sources/2026-12-08-src.md"\n'
                f'raw_sha256: "{sha}"\n'
                "---\n\n关联 [[core-concept|核心概念]] 与 [[qna-memo|问答备忘]]。\n",
                encoding="utf-8",
            )
            (root / "wiki/outputs/qna-memo.md").write_text(
                "---\n"
                'title: "问答备忘"\n'
                'aliases: ["问答备忘", "QnA Memo"]\n'
                "type: output\n"
                'summary: "无外部源的纯问答产出"\n'
                "domains: [ai]\n"
                "status: active\n"
                "created: 2026-12-08\n"
                "updated: 2026-12-08\n"
                "---\n\n内容。\n",
                encoding="utf-8",
            )
            (root / "wiki/concepts/core-concept.md").write_text(
                "---\n"
                'title: "核心概念"\n'
                'aliases: ["核心概念", "Core Concept"]\n'
                "type: concept\n"
                'summary: "概念摘要"\n'
                "domains: [ai]\n"
                "status: active\n"
                "created: 2026-12-08\n"
                "updated: 2026-12-08\n"
                'sources: ["[[qna-memo]]"]\n'
                "---\n\n> | 列1 | 列2 |\n> | :--- | :--- |\n> | [[src-base|未转义引用块表格]] | 值 |\n\n## 参考来源\n\n- [[qna-memo|问答备忘]]\n",
                encoding="utf-8",
            )
            run_cli("--root", str(root), "index")

            # 1) Citing an output page in sources + unescaped pipe inside callout/blockquote table must fail lint
            code, bad_out, _ = run_cli("--root", str(root), "lint", "--json")
            self.assertEqual(code, 1)
            bad_codes = {e["code"] for e in json.loads(bad_out)["errors"]}
            self.assertIn("INVALID_SOURCE_TARGET_TYPE", bad_codes)
            self.assertIn("UNESCAPED_TABLE_PIPE", bad_codes)

            # 2) Moving an output page without raw-backed sources to 'concept' must be rejected early
            code_mv, _, err_mv = run_cli(
                "--root", str(root), "rename", "qna-memo", "qna-memo", "--move-type", "concept"
            )
            self.assertEqual(code_mv, 1)
            self.assertIn("raw-backed 'source' page", err_mv)

            # 3) Fix concept sources to cite raw-backed src-base, add a canvas referencing core-concept, and rename
            (root / "wiki/concepts/core-concept.md").write_text(
                "---\n"
                'title: "核心概念"\n'
                'aliases: ["核心概念", "Core Concept"]\n'
                "type: concept\n"
                'summary: "概念摘要"\n'
                "domains: [ai]\n"
                "status: active\n"
                "created: 2026-12-08\n"
                "updated: 2026-12-08\n"
                'sources: ["[[src-base]]"]\n'
                "---\n\n## 参考来源\n\n- [[src-base|Base Source]]\n",
                encoding="utf-8",
            )
            canvas_path = root / "wiki/outputs/concept-board.canvas"
            canvas_path.write_text(
                json.dumps(
                    {
                        "nodes": [
                            {
                                "id": "1111222233334444",
                                "type": "file",
                                "x": 0,
                                "y": 0,
                                "width": 450,
                                "height": 240,
                                "file": "wiki/concepts/core-concept.md",
                            },
                            {
                                "id": "5555666677778888",
                                "type": "text",
                                "x": 520,
                                "y": 0,
                                "width": 450,
                                "height": 200,
                                "text": "节点说明 [[core-concept|核心概念]]",
                            },
                        ],
                        "edges": [],
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            run_cli("--root", str(root), "index")

            # Unhosted .canvas must fail lint with CANVAS_MISSING_HOST_PAGE
            code_unhosted, unhosted_out, _ = run_cli("--root", str(root), "lint", "--json")
            self.assertEqual(code_unhosted, 1)
            self.assertIn(
                "CANVAS_MISSING_HOST_PAGE",
                {e["code"] for e in json.loads(unhosted_out)["errors"]},
            )

            # Add companion host page wiki/outputs/concept-board.md and link it from qna-memo.md
            (root / "wiki/outputs/concept-board.md").write_text(
                "---\n"
                'title: "概念白板"\n'
                'aliases: ["概念白板", "Concept Board"]\n'
                "type: output\n"
                'summary: "核心概念可视化白板宿主说明页"\n'
                "domains: [ai]\n"
                "status: active\n"
                "created: 2026-12-08\n"
                "updated: 2026-12-08\n"
                'sources: ["[[src-base]]"]\n'
                "---\n\n![[wiki/outputs/concept-board.canvas]]\n\n## 参考来源\n\n- [[src-base|Base Source]]\n",
                encoding="utf-8",
            )
            (root / "wiki/outputs/qna-memo.md").write_text(
                "---\n"
                'title: "问答备忘"\n'
                'aliases: ["问答备忘", "QnA Memo"]\n'
                "type: output\n"
                'summary: "无外部源的纯问答产出"\n'
                "domains: [ai]\n"
                "status: active\n"
                "created: 2026-12-08\n"
                "updated: 2026-12-08\n"
                "---\n\n参见白板 [[concept-board|概念白板]]。\n",
                encoding="utf-8",
            )
            run_cli("--root", str(root), "index")

            code_rn, _, err_rn = run_cli(
                "--root", str(root), "rename", "core-concept", "fundamental-concept", "--move-type", "synthesis"
            )
            self.assertEqual(code_rn, 0, err_rn)

            updated_canvas = json.loads(canvas_path.read_text(encoding="utf-8"))
            self.assertEqual(updated_canvas["nodes"][0]["file"], "wiki/syntheses/fundamental-concept.md")
            self.assertIn("[[fundamental-concept|核心概念]]", updated_canvas["nodes"][1]["text"])

            # Moving an output host page with a companion .canvas to non-output type must be blocked
            code_bad_mv, _, err_bad_mv = run_cli(
                "--root", str(root), "rename", "concept-board", "concept-atlas", "--move-type", "synthesis"
            )
            self.assertEqual(code_bad_mv, 1)
            self.assertIn("companion", err_bad_mv)

            # Renaming the output host page atomically renames companion .canvas and rewrites embeds
            code_rn_board, _, err_rn_board = run_cli(
                "--root", str(root), "rename", "concept-board", "concept-atlas"
            )
            self.assertEqual(code_rn_board, 0, err_rn_board)
            self.assertFalse(canvas_path.exists())
            self.assertTrue((root / "wiki/outputs/concept-atlas.canvas").is_file())
            self.assertIn(
                "![[wiki/outputs/concept-atlas.canvas]]",
                (root / "wiki/outputs/concept-atlas.md").read_text(encoding="utf-8"),
            )

            code_ok, ok_out, _ = run_cli("--root", str(root), "lint", "--json")
            self.assertEqual(code_ok, 0, ok_out)

    def test_export_template_strips_personal_data_and_passes_lint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = create_sandbox_vault(Path(tmp) / "src", registered_domains=["private-domain"])
            (root / "_templates/web-clipper-template.json").write_text('{"schemaVersion":"0.1.0"}\n', encoding="utf-8")
            (root / "raw/sources/2026-12-08-secret.md").write_text("private diary\n", encoding="utf-8")
            (root / "wiki/concepts/secret-note.md").write_text("---\ntitle: Secret\n---\n", encoding="utf-8")

            export_dir = Path(tmp) / "exported"
            code, out, err = run_cli("--root", str(root), "export-template", str(export_dir))
            self.assertEqual(code, 0, f"{out}\n{err}")

            self.assertFalse((export_dir / "raw/sources/2026-12-08-secret.md").exists())
            self.assertFalse((export_dir / "wiki/concepts/secret-note.md").exists())
            self.assertTrue((export_dir / "_templates/web-clipper-template.json").is_file())
            self.assertTrue((export_dir / "CLAUDE.md").is_symlink())
            self.assertEqual(os.readlink(export_dir / "CLAUDE.md"), "AGENTS.md")
            cfg = json.loads((export_dir / ".agents/wiki-config.json").read_text(encoding="utf-8"))
            self.assertEqual(cfg["registered_domains"], [])

            code, lint_out, _ = run_cli("--root", str(export_dir), "lint", "--json")
            self.assertEqual(code, 0, lint_out)

    def test_install_hooks_blocks_raw_tampering_and_sensitive_obsidian(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = create_sandbox_vault(Path(tmp), registered_domains=["ai"])
            # Copy actual scripts/wiki.py into sandbox so pre-commit can execute it
            (root / "scripts/wiki.py").write_text(WIKI_SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")

            subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.email", "test@example.com"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.name", "Test"], check=True)

            code, _, err = run_cli("--root", str(root), "install-hooks")
            self.assertEqual(code, 0, err)
            self.assertTrue((root / ".git/hooks/pre-commit").is_file())

            # Initial valid commit with a sealed raw source succeeds
            (root / "raw/sources/2026-12-08-base.md").write_text("immutable\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
            p1 = subprocess.run(
                ["git", "-C", str(root), "commit", "-m", "init"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p1.returncode, 0, p1.stderr + p1.stdout)

            # Mutating committed raw/sources/* must be blocked by pre-commit
            (root / "raw/sources/2026-12-08-base.md").write_text("tampered\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(root), "add", "raw/sources/2026-12-08-base.md"], check=True)
            p2 = subprocess.run(
                ["git", "-C", str(root), "commit", "-m", "bad raw edit"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(p2.returncode, 0)
            self.assertIn("immutable files under raw/sources/", p2.stderr)
            subprocess.run(["git", "-C", str(root), "checkout", "--", "raw/sources/2026-12-08-base.md"], check=True)
            subprocess.run(["git", "-C", str(root), "reset", "-q"], check=True)

            # Force-staging .obsidian/plugins/claudian/data.json must be blocked
            (root / ".obsidian/plugins/claudian").mkdir(parents=True, exist_ok=True)
            (root / ".obsidian/plugins/claudian/data.json").write_text('{"apiKey":"secret"}\n', encoding="utf-8")
            subprocess.run(
                ["git", "-C", str(root), "add", "-f", ".obsidian/plugins/claudian/data.json"],
                check=True,
            )
            p3 = subprocess.run(
                ["git", "-C", str(root), "commit", "-m", "leak key"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(p3.returncode, 0)
            self.assertIn("sensitive/volatile .obsidian", p3.stderr)
            subprocess.run(["git", "-C", str(root), "reset", "-q"], check=True)

            # Force-staging .claudian/claudian-settings.json must also be blocked
            (root / ".claudian").mkdir(parents=True, exist_ok=True)
            (root / ".claudian/claudian-settings.json").write_text('{"sharedEnvironmentVariables":"KEY=1"}\n', encoding="utf-8")
            subprocess.run(
                ["git", "-C", str(root), "add", "-f", ".claudian/claudian-settings.json"],
                check=True,
            )
            p4 = subprocess.run(
                ["git", "-C", str(root), "commit", "-m", "leak claudian settings"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(p4.returncode, 0)
            self.assertIn(".claudian", p4.stderr)


class Stage3VisualArtifactsTests(unittest.TestCase):
    def test_validates_bases_and_catches_syntax_bugs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = create_sandbox_vault(Path(tmp), registered_domains=["ai"])
            # Valid .base file passes
            (root / "views/good-view.base").write_text(
                "filters:\n"
                "  and:\n"
                '    - file.inFolder("wiki")\n'
                "formulas:\n"
                '  badge: \'if(status == "active", "OK", "NO")\'\n'
                "properties:\n"
                "  note.title:\n"
                '    displayName: "标题"\n'
                "  formula.badge:\n"
                '    displayName: "徽章"\n'
                "views:\n"
                "  - type: table\n"
                '    name: "Valid"\n'
                "    sort:\n"
                "      - property: updated\n"
                "        direction: DESC\n"
                "    order:\n"
                "      - file.name\n"
                "      - formula.badge\n",
                encoding="utf-8",
            )
            code, out, _ = run_cli("--root", str(root), "lint", "--json")
            self.assertEqual(code, 0, out)

            # Invalid .base file triggers undefined formula, lowercase direction, and unprefixed property
            (root / "views/bad-view.base").write_text(
                "properties:\n"
                "  title:\n"
                '    displayName: "Missing note prefix"\n'
                "  note.status:\n"
                "    displayName: Status: Active\n"
                "views:\n"
                "  - type: kanban\n"
                '    name: "Broken"\n'
                "    sort:\n"
                "      - property: updated\n"
                "        direction: desc\n"
                "    order:\n"
                "      - formula.not_defined\n",
                encoding="utf-8",
            )
            code, out, _ = run_cli("--root", str(root), "lint", "--json")
            self.assertEqual(code, 1)
            codes = {e["code"] for e in json.loads(out)["errors"]}
            self.assertIn("BASE_UNPREFIXED_PROPERTY", codes)
            self.assertIn("BASE_UNQUOTED_COLON", codes)
            self.assertIn("BASE_KANBAN_MISSING_GROUPBY", codes)
            self.assertIn("BASE_INVALID_DIRECTION", codes)
            self.assertIn("BASE_UNDEFINED_FORMULA", codes)

    def test_validates_canvas_and_marp_outputs_and_embeds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = create_sandbox_vault(Path(tmp), registered_domains=["ai"])
            (root / "views/all-pages.base").write_text(
                "views:\n  - type: table\n    name: All\n    order:\n      - file.name\n",
                encoding="utf-8",
            )
            raw_file = root / "raw/sources/2026-12-08-src.md"
            raw_file.write_text("source\n", encoding="utf-8")
            sha = wiki.compute_sha256_file(raw_file)

            (root / "wiki/sources/src-demo.md").write_text(
                "---\n"
                'title: "Demo Source"\n'
                'aliases: ["示例来源", "Demo Source"]\n'
                "type: source\n"
                'summary: "用于测试 Marp 与 Canvas 引用"\n'
                "domains: [ai]\n"
                "status: active\n"
                "created: 2026-12-08\n"
                "updated: 2026-12-08\n"
                'raw_path: "raw/sources/2026-12-08-src.md"\n'
                f'raw_sha256: "{sha}"\n'
                "---\n\n参见 [[demo-deck|演示文稿]]。\n",
                encoding="utf-8",
            )
            # Valid Canvas in wiki/outputs/ referencing existing file node
            (root / "wiki/outputs/demo-map.canvas").write_text(
                json.dumps(
                    {
                        "nodes": [
                            {
                                "id": "1111111111111111",
                                "type": "text",
                                "x": 0,
                                "y": 0,
                                "width": 400,
                                "height": 200,
                                "text": "# 主题",
                            },
                            {
                                "id": "2222222222222222",
                                "type": "file",
                                "x": 500,
                                "y": 0,
                                "width": 450,
                                "height": 240,
                                "file": "wiki/sources/src-demo.md",
                            },
                        ],
                        "edges": [
                            {
                                "id": "3333333333333333",
                                "fromNode": "1111111111111111",
                                "toNode": "2222222222222222",
                                "toEnd": "arrow",
                            }
                        ],
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            # Companion host page for demo-map.canvas
            (root / "wiki/outputs/demo-map.md").write_text(
                "---\n"
                'title: "示例白板"\n'
                'aliases: ["示例白板", "Demo Map"]\n'
                "type: output\n"
                'summary: "用于承载 demo-map.canvas 的同名宿主说明页"\n'
                "domains: [ai]\n"
                "status: active\n"
                "created: 2026-12-08\n"
                "updated: 2026-12-08\n"
                'sources: ["[[src-demo]]"]\n'
                "---\n\n![[wiki/outputs/demo-map.canvas]]\n\n## 参考来源\n\n- [[src-demo|Demo Source]]\n",
                encoding="utf-8",
            )
            # Valid Marp slide deck output embedding both .canvas and .base
            (root / "wiki/outputs/demo-deck.md").write_text(
                "---\n"
                'title: "演示文稿"\n'
                'aliases: ["演示文稿", "Demo Deck"]\n'
                "type: output\n"
                'summary: "测试 Marp 幻灯片分隔符与 Canvas/Base 嵌入"\n'
                "domains: [ai]\n"
                "status: active\n"
                "created: 2026-12-08\n"
                "updated: 2026-12-08\n"
                'sources: ["[[src-demo]]"]\n'
                "marp: true\n"
                "paginate: true\n"
                "---\n\n"
                "# 第一页\n\n"
                "参见白板 [[demo-map|示例白板]]。\n"
                "![[wiki/outputs/demo-map.canvas]]\n"
                "[[views/all-pages.base|总览表]]\n\n"
                "---\n\n"
                "## 参考来源\n\n"
                "- [[src-demo|Demo Source]]\n",
                encoding="utf-8",
            )
            run_cli("--root", str(root), "index")
            code, out, _ = run_cli("--root", str(root), "lint", "--json")
            self.assertEqual(code, 0, out)
            res = json.loads(out)
            self.assertEqual(res["error_count"], 0)
            self.assertEqual(res["warning_count"], 0)

            # Broken canvas (dangling edge + missing file ref + duplicate ID) must fail
            (root / "wiki/outputs/broken-map.canvas").write_text(
                json.dumps(
                    {
                        "nodes": [
                            {
                                "id": "aaaa000000000001",
                                "type": "file",
                                "x": 0,
                                "y": 0,
                                "width": 300,
                                "height": 200,
                                "file": "wiki/sources/does-not-exist.md",
                            },
                            {
                                "id": "aaaa000000000001",
                                "type": "text",
                                "x": 400,
                                "y": 0,
                                "width": 300,
                                "height": 200,
                                "text": "dup id",
                            },
                        ],
                        "edges": [
                            {
                                "id": "bbbb000000000001",
                                "fromNode": "aaaa000000000001",
                                "toNode": "nonexistent99999",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            code, out, _ = run_cli("--root", str(root), "lint", "--json")
            self.assertEqual(code, 1)
            codes = {e["code"] for e in json.loads(out)["errors"]}
            self.assertIn("CANVAS_BROKEN_FILE_REF", codes)
            self.assertIn("CANVAS_DUPLICATE_ID", codes)
            self.assertIn("CANVAS_DANGLING_EDGE", codes)
            self.assertIn("CANVAS_MISSING_HOST_PAGE", codes)


class Stage4SearchTests(unittest.TestCase):
    def test_fallback_bilingual_search_ranks_title_aliases_and_body(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = create_sandbox_vault(Path(tmp), registered_domains=["ai"])
            raw_file = root / "raw/sources/2026-12-08-k.md"
            raw_file.write_text("source\n", encoding="utf-8")
            sha = wiki.compute_sha256_file(raw_file)

            (root / "wiki/sources/karpathy-llm-wiki.md").write_text(
                "---\n"
                'title: "Karpathy: LLM Wiki"\n'
                'aliases: ["LLM Wiki 原文", "个人知识库模式"]\n'
                "type: source\n"
                'summary: "持久化 Markdown 知识库替代无状态 RAG"\n'
                "domains: [ai]\n"
                "status: active\n"
                "created: 2026-12-08\n"
                "updated: 2026-12-08\n"
                'raw_path: "raw/sources/2026-12-08-k.md"\n'
                f'raw_sha256: "{sha}"\n'
                "---\n\n正文讨论检索增强生成与持续编译。\n",
                encoding="utf-8",
            )
            (root / "wiki/concepts/knowledge-graph.md").write_text(
                "---\n"
                'title: "知识图谱"\n'
                'aliases: ["知识图谱", "Knowledge Graph"]\n'
                "type: concept\n"
                'summary: "实体与概念双向链接构成的图结构"\n'
                "domains: [ai]\n"
                "status: active\n"
                "created: 2026-12-08\n"
                "updated: 2026-12-08\n"
                'sources: ["[[karpathy-llm-wiki]]"]\n'
                "---\n\n首段背景铺垫。\n\n核心机制采用编译态双向图谱实现跨文献知识复利。\n\n## 参考来源\n\n- [[karpathy-llm-wiki|Karpathy: LLM Wiki]]\n",
                encoding="utf-8",
            )

            code, out, err = run_cli(
                "--root", str(root), "search", "知识图谱 Knowledge Graph", "--mode", "fallback", "--json"
            )
            self.assertEqual(code, 0, err)
            res = json.loads(out)
            self.assertEqual(res["engine"], "fallback")
            self.assertGreaterEqual(res["count"], 1)
            self.assertEqual(res["results"][0]["stem"], "knowledge-graph")

            # Contextual snippet extraction surfaces the matching prose paragraph in body
            code_snip, out_snip, _ = run_cli(
                "--root", str(root), "search", "编译态双向图谱", "--mode", "fallback", "--json"
            )
            self.assertEqual(code_snip, 0)
            res_snip = json.loads(out_snip)
            self.assertEqual(res_snip["results"][0]["stem"], "knowledge-graph")
            self.assertIn("编译态双向图谱", res_snip["results"][0]["snippet"])

            # Verify list CLI filtering and --compact summary omission
            code_ls, out_ls, err_ls = run_cli(
                "--root", str(root), "list", "--type", "concept", "--domain", "ai", "--compact", "--json"
            )
            self.assertEqual(code_ls, 0, err_ls)
            res_ls = json.loads(out_ls)
            self.assertEqual(res_ls["total_matched"], 1)
            self.assertEqual(res_ls["total_vault_pages"], 2)
            self.assertTrue(res_ls["compact"])
            self.assertEqual(res_ls["items"][0]["slug"], "knowledge-graph")
            self.assertNotIn("summary", res_ls["items"][0])

    def test_auto_search_uses_qmd_and_falls_back_gracefully_on_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = create_sandbox_vault(Path(tmp), registered_domains=["ai"])
            (root / ".qmd").mkdir()

            fake_hits = [{"file": "wiki/overview.md", "title": "Overview", "score": 0.91}]
            with mock.patch.object(wiki, "_find_qmd_bin", return_value="/usr/local/bin/qmd"), mock.patch.object(
                wiki, "_run_qmd_search", return_value=fake_hits
            ):
                code, out, err = run_cli("--root", str(root), "search", "overview", "--mode", "auto", "--json")
            self.assertEqual(code, 0, err)
            res = json.loads(out)
            self.assertEqual(res["engine"], "qmd")
            self.assertEqual(res["mode"], "bm25")
            self.assertEqual(res["count"], 1)

            # When qmd errors in auto mode, seamlessly fall back to Tier 1 without crashing
            with mock.patch.object(wiki, "_find_qmd_bin", return_value="/usr/local/bin/qmd"), mock.patch.object(
                wiki, "_run_qmd_search", side_effect=wiki.WikiError("model missing")
            ):
                code, out2, err2 = run_cli("--root", str(root), "search", "overview", "--mode", "auto", "--json")
            self.assertEqual(code, 0, err2)
            res2 = json.loads(out2)
            self.assertEqual(res2["engine"], "fallback")
            self.assertIn("model missing", res2["fallback_reason"])

    def test_search_sync_auto_detects_vectors_and_guards_log_and_stale_wrappers(self) -> None:
        import sqlite3

        with tempfile.TemporaryDirectory() as tmp:
            root = create_sandbox_vault(Path(tmp), registered_domains=["ai"])
            qmd_dir = root / ".qmd"
            qmd_dir.mkdir()
            db_path = qmd_dir / "index.sqlite"
            conn = sqlite3.connect(str(db_path))
            conn.execute("CREATE TABLE content_vectors (hash TEXT NOT NULL, seq INTEGER NOT NULL DEFAULT 0)")
            conn.commit()
            conn.close()

            calls: list[list[str]] = []

            def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                calls.append(list(cmd))
                return subprocess.CompletedProcess(cmd, 0, stdout="ok\n", stderr="")

            # 1) Empty content_vectors -> only 'qmd update', no 'qmd embed'
            with mock.patch.object(wiki, "_find_qmd_bin", return_value="/usr/local/bin/qmd"), mock.patch.object(
                wiki.subprocess, "run", side_effect=fake_run
            ):
                code1, _, err1 = run_cli("--root", str(root), "search-sync", "--if-enabled")
            self.assertEqual(code1, 0, err1)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][1], "update")

            # 2) Non-empty content_vectors -> automatically triggers incremental 'qmd embed'
            conn = sqlite3.connect(str(db_path))
            conn.execute("INSERT INTO content_vectors VALUES ('abc123', 0)")
            conn.commit()
            conn.close()
            calls.clear()

            with mock.patch.object(wiki, "_find_qmd_bin", return_value="/usr/local/bin/qmd"), mock.patch.object(
                wiki.subprocess, "run", side_effect=fake_run
            ):
                code2, _, err2 = run_cli("--root", str(root), "search-sync", "--if-enabled")
            self.assertEqual(code2, 0, err2)
            self.assertEqual([c[1] for c in calls], ["update", "embed"])

            # 3) Removed 'query' op in log must be rejected
            code_q, _, _ = run_cli("--root", str(root), "log", "query", "Read-only query should not log")
            self.assertEqual(code_q, 2)

            # 4) Stale .claude/commands/wiki-*.md wrapper must be flagged by lint
            (root / ".claude/commands").mkdir(parents=True, exist_ok=True)
            (root / ".claude/commands/wiki-ingest.md").write_text("stale\n", encoding="utf-8")
            code_l, out_l, _ = run_cli("--root", str(root), "lint", "--json")
            self.assertEqual(code_l, 1)
            self.assertIn(
                "STALE_CLAUDE_COMMAND_WRAPPER",
                {e["code"] for e in json.loads(out_l)["errors"]},
            )


class LiveRepositoryIntegrityTests(unittest.TestCase):
    def test_web_clipper_template_valid_json(self) -> None:
        tpl_path = REPO_ROOT / "_templates/web-clipper-template.json"
        self.assertTrue(tpl_path.is_file())
        data = json.loads(tpl_path.read_text(encoding="utf-8"))
        self.assertEqual(data["schemaVersion"], "0.1.0")
        self.assertEqual(data["path"], "raw/inbox")
        self.assertEqual(data["behavior"], "create")
        self.assertIsInstance(data["properties"], list)
        author_prop = next((p for p in data["properties"] if p.get("name") == "author"), None)
        self.assertIsNotNone(author_prop)
        self.assertNotIn("wikilink", str(author_prop.get("value", "")))

    def test_no_legacy_mcp_or_command_wrappers_present(self) -> None:
        self.assertFalse((REPO_ROOT / ".mcp.json").exists())
        self.assertFalse((REPO_ROOT / "_templates/antigravity-mcp-qmd.json").exists())
        self.assertFalse(list((REPO_ROOT / ".claude").glob("commands/wiki-*.md")))

    def test_all_stage3_views_and_templates_present(self) -> None:
        for rel in (
            "views/all-pages.base",
            "views/review-queue.base",
            "views/domains.base",
            "views/sources.base",
            "_templates/canvas.canvas",
            "_templates/marp.md",
        ):
            self.assertTrue((REPO_ROOT / rel).is_file(), f"Missing {rel}")

    def test_real_repository_passes_lint_cleanly(self) -> None:
        code, out, err = run_cli("--root", str(REPO_ROOT), "lint", "--json")
        self.assertEqual(code, 0, f"Live repo lint failed:\n{out}\n{err}")
        res = json.loads(out)
        self.assertTrue(res["ok"])
        self.assertEqual(res["error_count"], 0)
        self.assertEqual(res["warning_count"], 0)


if __name__ == "__main__":
    unittest.main()
