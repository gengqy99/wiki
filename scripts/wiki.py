#!/usr/bin/env python3
"""Deterministic CLI engine for the LLM Wiki framework (Python 3 stdlib only).

Subcommands:
  status           Show inbox, uncompiled raw sources, and wiki metrics
  list             Query compact or filtered wiki page catalog by type/domain/status
  intake           Seal local files or URLs (via defuddle) with image localization & SHA-256
  index            Deterministically compile or verify wiki/index.md from frontmatters
  log              Append a standardized chronological entry to wiki/log.md
  lint             Run deep structural, link, provenance, orphan, and immutability checks
  rename           Safely rename/move a wiki page and rewrite all vault wikilinks
  export-template  Export a clean, zero-data reusable framework template to a target directory
  install-hooks    Install Git pre-commit guardrails (raw immutability, secrets, wiki lint)
  search           Search wiki pages via Tier 2 qmd (BM25/vector/hybrid) with Tier 1 BM25 fallback
  search-setup     Initialize project-local .qmd/ index excluding root housekeeping files
  search-sync      Refresh project-local .qmd/ BM25 & active vector embeddings (supports --if-enabled)

Exit codes:
  0 - Success / lint passed with zero errors
  1 - Operational failure / lint errors found / drift detected
  2 - Invalid CLI arguments or environment error
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import mimetypes
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TYPE_TO_DIR: dict[str, str] = {
    "moc": "topics",
    "synthesis": "syntheses",
    "concept": "concepts",
    "entity": "entities",
    "source": "sources",
    "output": "outputs",
}
DIR_TO_TYPE: dict[str, str] = {v: k for k, v in TYPE_TO_DIR.items()}

INDEX_SECTIONS: list[tuple[str, str, str]] = [
    ("moc", "topics", "主题枢纽 (Topics / MOCs)"),
    ("synthesis", "syntheses", "专题综述 (Syntheses)"),
    ("concept", "concepts", "核心概念 (Concepts)"),
    ("entity", "entities", "关键实体 (Entities)"),
    ("source", "sources", "原始资料摘要 (Sources)"),
    ("output", "outputs", "问答与专题产出 (Outputs)"),
]

VALID_STATUSES: set[str] = {"seed", "active", "evergreen", "disputed", "deprecated"}
SYSTEM_STEMS: set[str] = {"index", "overview", "hot", "log"}
VALID_LOG_OPS: tuple[str, ...] = ("ingest", "promote", "lint", "maintain")
SOURCE_REQUIRED_TYPES: set[str] = {"concept", "entity", "synthesis"}

KEBAB_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LOG_HEADING_RE = re.compile(
    r"^## \[(\d{4}-\d{2}-\d{2} \d{2}:\d{2})\] (ingest|promote|lint|maintain) \| .+$"
)
WIKILINK_EXACT_RE = re.compile(r"^\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]$")
WIKILINK_BODY_RE = re.compile(r"(!)?\[\[([^\[\]\n]+)\]\]")
MD_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
WORD_UNIT_RE = re.compile(r"[A-Za-z0-9_-]+|[\u4e00-\u9fff]")

DEFAULT_LIMITS: dict[str, int] = {
    "agents_max_lines": 180,
    "hot_max_words": 500,
    "hot_max_lines": 80,
    "summary_max_chars": 120,
    "moc_cluster_threshold": 4,
    "binary_warn_mb": 10,
}

IMAGE_EXTENSIONS: set[str] = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
    ".bmp",
    ".avif",
}

CONTENT_TYPE_EXT: dict[str, str] = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/svg+xml": ".svg",
    "image/bmp": ".bmp",
    "image/avif": ".avif",
}

REMOTE_IMAGE_TIMEOUT_SEC = 15
REMOTE_IMAGE_MAX_BYTES = 15 * 1024 * 1024
USER_AGENT = "Mozilla/5.0 (compatible; LLMWikiIntake/2.0)"


class WikiError(Exception):
    """Raised on validation or operational errors."""


class FrontmatterParseError(WikiError):
    """Raised when YAML frontmatter cannot be parsed cleanly."""


@dataclass
class Issue:
    severity: str  # "ERROR" or "WARN"
    code: str
    path: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {
            "severity": self.severity,
            "code": self.code,
            "path": self.path,
            "message": self.message,
        }


@dataclass
class WikiPage:
    rel_path: str
    subdir: str
    stem: str
    frontmatter: dict[str, Any]
    body: str
    has_bom: bool = False


@dataclass
class ParsedLink:
    is_embed: bool
    raw_match: str
    target_clean: str
    has_alias: bool
    in_table: bool
    escaped_pipe: bool
    line_no: int


@dataclass
class LintReport:
    errors: list[Issue] = field(default_factory=list)
    warnings: list[Issue] = field(default_factory=list)

    def add_error(self, code: str, path: str, message: str) -> None:
        self.errors.append(Issue("ERROR", code, path, message))

    def add_warn(self, code: str, path: str, message: str) -> None:
        self.warnings.append(Issue("WARN", code, path, message))


def atomic_write_text(path: Path, content: str) -> None:
    """Write UTF-8 text atomically using a sibling temp file and os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.parent / f".tmp.{os.getpid()}.{path.name}"
    try:
        with tmp_path.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def atomic_write_bytes(path: Path, data: bytes) -> None:
    """Write binary payload atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.parent / f".tmp.{os.getpid()}.{path.name}"
    try:
        tmp_path.write_bytes(data)
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def compute_sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_config(root: Path) -> dict[str, Any]:
    cfg_path = root / ".agents" / "wiki-config.json"
    config: dict[str, Any] = {
        "schema_version": 1,
        "registered_domains": [],
        "limits": dict(DEFAULT_LIMITS),
        "search": {
            "qmd_collection": "llm-wiki",
            "qmd_default_mode": "bm25",
        },
    }
    if cfg_path.is_file():
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            config["schema_version"] = raw.get("schema_version", 1)
            reg = raw.get("registered_domains", [])
            if isinstance(reg, list):
                config["registered_domains"] = [str(x) for x in reg]
            limits = raw.get("limits", {})
            if isinstance(limits, dict):
                merged = dict(DEFAULT_LIMITS)
                for k, v in limits.items():
                    if isinstance(v, int):
                        merged[k] = v
                config["limits"] = merged
            search_cfg = raw.get("search", {})
            if isinstance(search_cfg, dict):
                if isinstance(search_cfg.get("qmd_collection"), str) and search_cfg["qmd_collection"].strip():
                    config["search"]["qmd_collection"] = search_cfg["qmd_collection"].strip()
                if search_cfg.get("qmd_default_mode") in {"bm25", "vsearch", "hybrid"}:
                    config["search"]["qmd_default_mode"] = search_cfg["qmd_default_mode"]
    return config


def _strip_inline_comment(text: str) -> str:
    """Strip unquoted YAML inline comments starting with '#'."""
    in_single = False
    in_double = False
    escaped = False
    for idx, ch in enumerate(text):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_double:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or text[idx - 1].isspace():
                return text[:idx].rstrip()
    return text.rstrip()


def _parse_yaml_scalar(raw: str) -> Any:
    val = _strip_inline_comment(raw).strip()
    if val == "" or val in {"null", "Null", "NULL", "~"}:
        return None
    if val in {"true", "True", "TRUE"}:
        return True
    if val in {"false", "False", "FALSE"}:
        return False
    if (val.startswith('"') and val.endswith('"')) and len(val) >= 2:
        inner = val[1:-1]
        esc_map = {'"': '"', "\\": "\\", "n": "\n", "t": "\t", "r": "\r"}
        return re.sub(r'\\(["\\ntr])', lambda m: esc_map[m.group(1)], inner)
    if (val.startswith("'") and val.endswith("'")) and len(val) >= 2:
        return val[1:-1].replace("''", "'")
    if val.startswith("[") and val.endswith("]"):
        return _parse_inline_list(val[1:-1])
    if DATE_RE.match(val):
        return val
    if re.fullmatch(r"-?\d+", val):
        return int(val)
    return val


def _parse_inline_list(inner: str) -> list[Any]:
    items: list[Any] = []
    cur: list[str] = []
    in_single = False
    in_double = False
    escaped = False
    for ch in inner:
        if escaped:
            cur.append(ch)
            escaped = False
            continue
        if ch == "\\" and in_double:
            cur.append(ch)
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            cur.append(ch)
        elif ch == '"' and not in_single:
            in_double = not in_double
            cur.append(ch)
        elif ch == "," and not in_single and not in_double:
            token = "".join(cur).strip()
            if token:
                items.append(_parse_yaml_scalar(token))
            cur = []
        else:
            cur.append(ch)
    if in_single or in_double:
        raise FrontmatterParseError(f"Unclosed quote in inline YAML list: [{inner}]")
    tail = "".join(cur).strip()
    if tail:
        items.append(_parse_yaml_scalar(tail))
    return items


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str, bool]:
    """Parse YAML frontmatter from a Markdown string (zero third-party deps)."""
    has_bom = text.startswith("\ufeff")
    if has_bom:
        text = text[1:]
    normalized = text.replace("\r\n", "\n")
    lines = normalized.split("\n")
    if not lines or lines[0].strip() != "---":
        raise FrontmatterParseError("Missing opening '---' YAML frontmatter delimiter")

    end_idx: int | None = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        raise FrontmatterParseError("Missing closing '---' YAML frontmatter delimiter")

    fm_lines = lines[1:end_idx]
    body = "\n".join(lines[end_idx + 1 :])

    data: dict[str, Any] = {}
    i = 0
    while i < len(fm_lines):
        line = fm_lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue
        if line[0].isspace():
            raise FrontmatterParseError(
                f"Unexpected indentation at frontmatter line {i + 2}: {line}"
            )

        colon_idx = line.find(":")
        if colon_idx <= 0:
            raise FrontmatterParseError(f"Invalid YAML key-value line {i + 2}: {line}")

        key = line[:colon_idx].strip()
        rest = _strip_inline_comment(line[colon_idx + 1 :]).strip()

        if rest in {"|", ">", "|-", ">-"}:
            raw_block_lines: list[str] = []
            i += 1
            while i < len(fm_lines):
                nxt = fm_lines[i]
                if nxt.strip() == "":
                    raw_block_lines.append("")
                    i += 1
                    continue
                if nxt[0].isspace():
                    raw_block_lines.append(nxt.expandtabs(2))
                    i += 1
                else:
                    break
            non_empty = [ln for ln in raw_block_lines if ln.strip()]
            min_indent = min((len(ln) - len(ln.lstrip(" ")) for ln in non_empty), default=0)
            if rest.startswith("|"):
                block_lines = [ln[min_indent:] if ln.strip() else "" for ln in raw_block_lines]
                data[key] = "\n".join(block_lines).strip("\n")
            else:
                block_lines = [ln.strip() for ln in raw_block_lines]
                data[key] = " ".join(ln for ln in block_lines if ln).strip()
            continue

        if rest == "":
            items: list[Any] = []
            j = i + 1
            found_list = False
            while j < len(fm_lines):
                nxt = fm_lines[j]
                nxt_stripped = nxt.strip()
                if not nxt_stripped or nxt_stripped.startswith("#"):
                    j += 1
                    continue
                if nxt.startswith(" ") or nxt.startswith("\t") or nxt.startswith("- "):
                    if nxt_stripped.startswith("- "):
                        found_list = True
                        items.append(_parse_yaml_scalar(nxt_stripped[2:]))
                        j += 1
                        continue
                    if nxt_stripped == "-":
                        found_list = True
                        items.append("")
                        j += 1
                        continue
                    raise FrontmatterParseError(
                        f"Unsupported nested YAML block under '{key}' at line {j + 2}: {nxt}"
                    )
                break
            data[key] = items if found_list else ""
            i = j
            continue

        data[key] = _parse_yaml_scalar(rest)
        i += 1

    return data, body, has_bom


def strip_non_prose(text: str) -> str:
    """Strip fenced code blocks, inline code, Obsidian comments, and LaTeX math while keeping line counts."""
    normalized = text.replace("\r\n", "\n")

    # 1. Strip fenced code blocks (``` or ~~~) line-by-line
    out_lines: list[str] = []
    fence_char: str | None = None
    fence_len = 0
    for line in normalized.split("\n"):
        stripped = line.lstrip()
        m_fence = re.match(r"^(`{3,}|~{3,})", stripped)
        if fence_char is None:
            if m_fence:
                fence_char = m_fence.group(1)[0]
                fence_len = len(m_fence.group(1))
                out_lines.append("")
            else:
                out_lines.append(line)
        else:
            if m_fence and m_fence.group(1)[0] == fence_char and len(m_fence.group(1)) >= fence_len:
                rest = stripped[len(m_fence.group(1)) :].strip()
                if rest == "":
                    fence_char = None
                    fence_len = 0
            out_lines.append("")

    joined = "\n".join(out_lines)

    def _keep_newlines(match: re.Match[str]) -> str:
        return "\n" * match.group(0).count("\n")

    # 2. Strip HTML comments <!-- ... --> and Obsidian comments %% ... %%
    joined = re.sub(r"<!--.*?-->", _keep_newlines, joined, flags=re.DOTALL)
    joined = re.sub(r"%%.*?%%", _keep_newlines, joined, flags=re.DOTALL)

    # 3. Strip display LaTeX $$...$$
    joined = re.sub(r"\$\$.*?\$\$", _keep_newlines, joined, flags=re.DOTALL)

    # 4. Strip inline code `...` (single line)
    joined = re.sub(r"`[^`\n]+`", "", joined)

    # 5. Strip inline LaTeX $...$ (non-space boundaries, single line)
    joined = re.sub(r"(?<!\\)\$(?!\s)([^$\n]+?)(?<!\s)\$", "", joined)

    return joined


def _detect_table_lines(lines: list[str]) -> set[int]:
    """Return 1-based line numbers belonging to Markdown tables (including inside callouts/blockquotes)."""
    unquoted = [re.sub(r"^(?:\s*>\s*)+", "", ln).strip() for ln in lines]
    delim_re = re.compile(r"^\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?$")
    table_lines: set[int] = set()

    for idx, u in enumerate(unquoted):
        if u.startswith("|"):
            table_lines.add(idx + 1)
        if delim_re.match(u):
            table_lines.add(idx + 1)
            if idx > 0 and "|" in unquoted[idx - 1]:
                table_lines.add(idx)
            k = idx + 1
            while k < len(unquoted) and unquoted[k] and "|" in unquoted[k]:
                table_lines.add(k + 1)
                k += 1
    return table_lines


def extract_wikilinks(body: str) -> list[ParsedLink]:
    """Extract Obsidian wikilinks and embeds from Markdown prose (excluding code/comments/math)."""
    sanitized = strip_non_prose(body)
    split_lines = sanitized.split("\n")
    table_line_nos = _detect_table_lines(split_lines)
    links: list[ParsedLink] = []
    for line_no, line in enumerate(split_lines, start=1):
        in_table = line_no in table_line_nos
        for m in WIKILINK_BODY_RE.finditer(line):
            is_embed = bool(m.group(1))
            inner = m.group(2)
            escaped_pipe = r"\|" in inner
            has_alias = False
            if escaped_pipe:
                target_part = inner.split(r"\|", 1)[0]
                has_alias = True
            elif "|" in inner:
                target_part = inner.split("|", 1)[0]
                has_alias = True
            else:
                target_part = inner
            target_clean = target_part.split("#", 1)[0].strip()
            if not target_clean:
                # Same-page heading anchor [[#Heading]]
                continue
            links.append(
                ParsedLink(
                    is_embed=is_embed,
                    raw_match=m.group(0),
                    target_clean=target_clean,
                    has_alias=has_alias,
                    in_table=in_table,
                    escaped_pipe=escaped_pipe,
                    line_no=line_no,
                )
            )
    return links


def extract_sources_section(body: str) -> str | None:
    """Return the content under '## 参考来源' (up to the next '## ' heading), or None if absent."""
    sanitized = strip_non_prose(body)
    lines = sanitized.split("\n")
    start_idx: int | None = None
    for i, line in enumerate(lines):
        if re.match(r"^##\s+参考来源(?:\s|\(|$)", line.strip()):
            start_idx = i + 1
            break
    if start_idx is None:
        return None
    collected: list[str] = []
    for line in lines[start_idx:]:
        if re.match(r"^##\s+", line.strip()):
            break
        collected.append(line)
    return "\n".join(collected)


def load_wiki_pages(root: Path) -> tuple[list[WikiPage], list[Issue]]:
    """Scan all wiki category folders and parse valid Markdown pages."""
    pages: list[WikiPage] = []
    parse_issues: list[Issue] = []
    wiki_dir = root / "wiki"
    if not wiki_dir.is_dir():
        return pages, parse_issues

    for subdir_name in sorted(DIR_TO_TYPE.keys()):
        subdir = wiki_dir / subdir_name
        if not subdir.is_dir():
            continue
        for md_file in sorted(subdir.rglob("*.md")):
            rel = md_file.relative_to(root).as_posix()
            if md_file.parent != subdir:
                parse_issues.append(
                    Issue(
                        "ERROR",
                        "NESTED_WIKI_SUBDIR",
                        rel,
                        f"Pages under wiki/{subdir_name}/ must be flat (no nested folders).",
                    )
                )
                continue
            raw_text = md_file.read_text(encoding="utf-8")
            try:
                fm, body, has_bom = parse_frontmatter(raw_text)
                pages.append(
                    WikiPage(
                        rel_path=rel,
                        subdir=subdir_name,
                        stem=md_file.stem,
                        frontmatter=fm,
                        body=body,
                        has_bom=has_bom,
                    )
                )
            except FrontmatterParseError as exc:
                parse_issues.append(Issue("ERROR", "FRONTMATTER_PARSE", rel, str(exc)))
    return pages, parse_issues


def _escape_table_cell(text: str) -> str:
    return text.replace("\n", " ").replace("|", "\\|").strip()


def compile_index(root: Path) -> tuple[str, list[Issue]]:
    """Deterministically compile wiki/index.md from all wiki page frontmatters."""
    pages, parse_issues = load_wiki_pages(root)
    grouped: dict[str, list[WikiPage]] = {subdir: [] for _, subdir, _ in INDEX_SECTIONS}
    for page in pages:
        if page.subdir in grouped:
            grouped[page.subdir].append(page)

    total = sum(len(v) for v in grouped.values())
    lines: list[str] = [
        "<!-- AUTO-GENERATED by scripts/wiki.py index — DO NOT EDIT MANUALLY -->",
        "",
        "# 知识库全局目录 (Wiki Index)",
        "",
        f"> [!info] 由 `python3 scripts/wiki.py index` 依据各页面 Frontmatter 100% 确定性编译生成。当前共收录 **{total}** 篇编译态页面。",
        "",
        "## 分类统计 (Summary)",
        "",
        "| 类别 | 目录 | 页面数 |",
        "| :--- | :--- | ---: |",
    ]
    for _, subdir, heading in INDEX_SECTIONS:
        lines.append(f"| {heading} | `wiki/{subdir}/` | {len(grouped[subdir])} |")
    lines.append("")

    for page_type, subdir, heading in INDEX_SECTIONS:
        lines.append(f"## {heading}")
        lines.append("")
        section_pages = grouped[subdir]
        if not section_pages:
            lines.append("*暂无页面。*")
            lines.append("")
            continue

        if page_type in {"source", "output"}:
            section_pages.sort(
                key=lambda p: (str(p.frontmatter.get("created", "")), p.stem),
                reverse=True,
            )
        else:
            section_pages.sort(key=lambda p: p.stem)

        lines.append("| 页面 | 一句话摘要 | 领域 | 状态 | 更新日期 |")
        lines.append("| :--- | :--- | :--- | :--- | :--- |")
        for page in section_pages:
            title = _escape_table_cell(str(page.frontmatter.get("title", page.stem)))
            summary = _escape_table_cell(str(page.frontmatter.get("summary", "")))
            domains_raw = page.frontmatter.get("domains", [])
            domains = (
                ", ".join(f"`{d}`" for d in domains_raw)
                if isinstance(domains_raw, list)
                else f"`{domains_raw}`"
            )
            status = str(page.frontmatter.get("status", ""))
            if page.frontmatter.get("review_needed") is True:
                status = f"{status} ⚑"
            updated = str(page.frontmatter.get("updated", ""))
            link = f"[[{page.stem}\\|{title}]]"
            lines.append(f"| {link} | {summary} | {domains} | `{status}` | `{updated}` |")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n", parse_issues


def _validate_iso_date(val: Any) -> dt.date | None:
    if not isinstance(val, str) or not DATE_RE.match(val):
        return None
    try:
        return dt.date.fromisoformat(val)
    except ValueError:
        return None


def _count_bilingual_words(text: str) -> int:
    return len(WORD_UNIT_RE.findall(text))


def _check_git_sensitive_obsidian_files(root: Path, report: LintReport) -> None:
    if not (root / ".git").exists():
        return
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "ls-files", "--", ".obsidian", ".claudian", ".claude"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return
    if proc.returncode != 0:
        return
    for line in proc.stdout.splitlines():
        rel = line.strip()
        if not rel:
            continue
        if (
            rel.startswith(".obsidian/plugins/")
            or re.match(r"^\.obsidian/workspace.*\.json$", rel)
            or rel.startswith(".claudian/")
            or rel == ".claude/settings.local.json"
            or rel.startswith(".claude/sessions/")
        ):
            report.add_error(
                "SENSITIVE_OBSIDIAN_TRACKED",
                rel,
                "Volatile or API-key-bearing Obsidian/Claudian file is tracked in Git!",
            )


def _resolve_raw_target_exists(root: Path, target: str) -> str | None:
    """Resolve a raw/... wikilink target; returns normalized repo-relative path if found."""
    clean = target.lstrip("./")
    direct = root / clean
    if direct.is_file():
        return direct.relative_to(root).as_posix()
    if not clean.endswith(".md") and (root / f"{clean}.md").is_file():
        return (root / f"{clean}.md").relative_to(root).as_posix()
    return None


def _resolve_visual_target_exists(root: Path, target: str) -> str | None:
    """Resolve .base (under views/) and .canvas (under wiki/outputs/ or vault) targets."""
    clean = target.lstrip("./")
    if clean.endswith(".base"):
        for cand in (root / clean, root / "views" / Path(clean).name):
            if cand.is_file():
                return cand.relative_to(root).as_posix()
    if clean.endswith(".canvas"):
        for cand in (root / clean, root / "wiki" / "outputs" / Path(clean).name):
            if cand.is_file():
                return cand.relative_to(root).as_posix()
    return None


def _has_unbalanced_yaml_quotes(line: str) -> bool:
    in_single = False
    in_double = False
    escaped = False
    for idx, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_double:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or line[idx - 1].isspace():
                break
    return in_single or in_double


def _validate_base_file(root: Path, base_file: Path, report: LintReport) -> None:
    """Validate Obsidian Bases (.base) structural invariants."""
    rel = base_file.relative_to(root).as_posix()
    raw_text = base_file.read_text(encoding="utf-8")
    if raw_text.startswith("\ufeff"):
        report.add_error("UTF8_BOM", rel, "Base file contains UTF-8 BOM; save without BOM.")
        raw_text = raw_text[1:]

    if not KEBAB_RE.match(base_file.stem):
        report.add_error(
            "INVALID_BASE_FILENAME",
            rel,
            f"Base filename stem '{base_file.stem}' must be lowercase kebab-case.",
        )

    valid_view_types = {"table", "cards", "list", "map", "kanban"}
    lines = raw_text.replace("\r\n", "\n").split("\n")
    top_sections: set[str] = set()
    defined_formulas: set[str] = set()
    referenced_formulas: set[str] = set()
    current_section: str | None = None
    active_view_type: str | None = None
    active_view_has_groupby = False
    active_view_line = 0

    def _flush_active_view() -> None:
        if active_view_type == "kanban" and not active_view_has_groupby:
            report.add_error(
                "BASE_KANBAN_MISSING_GROUPBY",
                f"{rel}:{active_view_line}",
                "Kanban view in Obsidian Bases requires a 'groupBy:' property.",
            )

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if _has_unbalanced_yaml_quotes(line):
            report.add_error(
                "BASE_SYNTAX_ERROR",
                f"{rel}:{idx}",
                "Unbalanced quotes in .base YAML line.",
            )
            continue

        clean_line = _strip_inline_comment(line)
        clean_stripped = clean_line.strip()
        if not clean_stripped:
            continue

        if not line[0].isspace():
            _flush_active_view()
            active_view_type = None
            active_view_has_groupby = False
            key = clean_line.split(":", 1)[0].strip()
            top_sections.add(key)
            current_section = key
            continue

        # Indented line inside a top-level section
        indent = len(line) - len(line.lstrip(" "))
        if ":" in clean_stripped and not clean_stripped.startswith("-"):
            _, val_part = clean_stripped.split(":", 1)
            val_trimmed = val_part.strip()
            if (
                val_trimmed
                and not val_trimmed.startswith(('"', "'", "[", "{", "|", ">"))
                and ": " in val_trimmed
            ):
                report.add_error(
                    "BASE_UNQUOTED_COLON",
                    f"{rel}:{idx}",
                    "Unquoted ': ' inside YAML scalar value; wrap the string in quotes.",
                )

        if current_section == "formulas" and indent == 2 and ":" in clean_stripped and not clean_stripped.startswith("-"):
            fname = clean_stripped.split(":", 1)[0].strip()
            if fname:
                defined_formulas.add(fname)
        elif current_section == "properties" and indent == 2 and ":" in clean_stripped and not clean_stripped.startswith("-"):
            prop_key = clean_stripped.split(":", 1)[0].strip().strip("'\"")
            if prop_key and not prop_key.startswith(("note.", "file.", "formula.")):
                report.add_error(
                    "BASE_UNPREFIXED_PROPERTY",
                    f"{rel}:{idx}",
                    f"Top-level property key '{prop_key}' must use 'note.', 'file.', or 'formula.' prefix.",
                )
        elif current_section == "views":
            m_vstart = re.match(r"^\s*-\s*type\s*:\s*(.+)$", clean_line)
            if m_vstart:
                _flush_active_view()
                vtype = m_vstart.group(1).strip().strip("'\"")
                active_view_type = vtype
                active_view_has_groupby = False
                active_view_line = idx
                if vtype not in valid_view_types:
                    report.add_error(
                        "BASE_INVALID_VIEW_TYPE",
                        f"{rel}:{idx}",
                        f"View type must be one of {sorted(valid_view_types)}, got '{vtype}'.",
                    )
            elif re.match(r"^\s*groupBy\s*:", clean_line):
                active_view_has_groupby = True

        # Check sort/groupBy direction casing (Obsidian silently ignores lowercase directions)
        m_dir = re.match(r"^\s*direction\s*:\s*([^\s#]+)", clean_line)
        if m_dir:
            direction_val = m_dir.group(1).strip("'\"")
            if direction_val not in {"ASC", "DESC"}:
                report.add_error(
                    "BASE_INVALID_DIRECTION",
                    f"{rel}:{idx}",
                    f"Sort/groupBy direction must be uppercase 'ASC' or 'DESC', got '{direction_val}'.",
                )

        # Collect formula.<name> references anywhere outside the formulas definition key itself
        if current_section != "formulas":
            for m_ref in re.finditer(r"\bformula\.([A-Za-z0-9_-]+)\b", clean_line):
                referenced_formulas.add(m_ref.group(1))

    _flush_active_view()

    if "views" not in top_sections:
        report.add_error("BASE_MISSING_VIEWS", rel, "Obsidian .base file must declare a top-level 'views:' section.")

    for missing_formula in sorted(referenced_formulas - defined_formulas):
        report.add_error(
            "BASE_UNDEFINED_FORMULA",
            rel,
            f"Referenced 'formula.{missing_formula}' is not defined under 'formulas:'.",
        )


def _validate_canvas_file(
    root: Path, canvas_file: Path, report: LintReport, check_file_refs: bool = True
) -> None:
    """Validate JSON Canvas Spec 1.0 structure and node/edge referential integrity."""
    rel = canvas_file.relative_to(root).as_posix()
    if check_file_refs and not KEBAB_RE.match(canvas_file.stem):
        report.add_error(
            "INVALID_CANVAS_FILENAME",
            rel,
            f"Canvas filename stem '{canvas_file.stem}' must be lowercase kebab-case.",
        )

    try:
        data = json.loads(canvas_file.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        report.add_error("CANVAS_INVALID_JSON", rel, f"Invalid JSON Canvas file: {exc}")
        return

    if not isinstance(data, dict):
        report.add_error("CANVAS_INVALID_ROOT", rel, "Canvas root must be a JSON object.")
        return

    nodes = data.get("nodes", [])
    edges = data.get("edges", [])
    if not isinstance(nodes, list) or not isinstance(edges, list):
        report.add_error("CANVAS_INVALID_ARRAYS", rel, "Canvas 'nodes' and 'edges' must be JSON arrays.")
        return

    valid_types = {"text", "file", "link", "group"}
    valid_sides = {"top", "right", "bottom", "left"}
    valid_ends = {"none", "arrow"}
    valid_preset_colors = {"1", "2", "3", "4", "5", "6"}
    hex_color_re = re.compile(r"^#[0-9a-fA-F]{6}$")

    seen_ids: set[str] = set()
    node_ids: set[str] = set()

    for idx, node in enumerate(nodes):
        if not isinstance(node, dict):
            report.add_error("CANVAS_INVALID_NODE", rel, f"Node #{idx} must be a JSON object.")
            continue
        nid = node.get("id")
        if not isinstance(nid, str) or not nid.strip():
            report.add_error("CANVAS_MISSING_ID", rel, f"Node #{idx} missing non-empty string 'id'.")
            continue
        if nid in seen_ids:
            report.add_error("CANVAS_DUPLICATE_ID", rel, f"Duplicate canvas id: '{nid}'.")
        seen_ids.add(nid)
        node_ids.add(nid)

        ntype = node.get("type")
        if ntype not in valid_types:
            report.add_error("CANVAS_INVALID_NODE_TYPE", rel, f"Node '{nid}' has invalid type: {ntype!r}.")
        for coord in ("x", "y", "width", "height"):
            val = node.get(coord)
            if not isinstance(val, int) or isinstance(val, bool):
                report.add_error(
                    "CANVAS_INVALID_GEOMETRY",
                    rel,
                    f"Node '{nid}' attribute '{coord}' must be an integer, got {val!r}.",
                )

        if ntype == "text" and not isinstance(node.get("text"), str):
            report.add_error("CANVAS_MISSING_TEXT", rel, f"Text node '{nid}' requires string 'text'.")
        elif ntype == "link" and not isinstance(node.get("url"), str):
            report.add_error("CANVAS_MISSING_URL", rel, f"Link node '{nid}' requires string 'url'.")
        elif ntype == "file":
            fpath = node.get("file")
            if not isinstance(fpath, str) or not fpath.strip():
                report.add_error("CANVAS_MISSING_FILE", rel, f"File node '{nid}' requires string 'file'.")
            elif check_file_refs and not (root / fpath).is_file():
                report.add_error(
                    "CANVAS_BROKEN_FILE_REF",
                    rel,
                    f"File node '{nid}' references missing vault file: '{fpath}'.",
                )

        color = node.get("color")
        if color is not None and (
            not isinstance(color, str)
            or (color not in valid_preset_colors and not hex_color_re.match(color))
        ):
            report.add_error("CANVAS_INVALID_COLOR", rel, f"Node '{nid}' has invalid color: {color!r}.")

    for idx, edge in enumerate(edges):
        if not isinstance(edge, dict):
            report.add_error("CANVAS_INVALID_EDGE", rel, f"Edge #{idx} must be a JSON object.")
            continue
        eid = edge.get("id")
        if not isinstance(eid, str) or not eid.strip():
            report.add_error("CANVAS_MISSING_ID", rel, f"Edge #{idx} missing non-empty string 'id'.")
            continue
        if eid in seen_ids:
            report.add_error("CANVAS_DUPLICATE_ID", rel, f"Duplicate canvas id: '{eid}'.")
        seen_ids.add(eid)

        for endpoint in ("fromNode", "toNode"):
            target_id = edge.get(endpoint)
            if not isinstance(target_id, str) or target_id not in node_ids:
                report.add_error(
                    "CANVAS_DANGLING_EDGE",
                    rel,
                    f"Edge '{eid}' attribute '{endpoint}' references unknown node: {target_id!r}.",
                )

        for side_key in ("fromSide", "toSide"):
            if side_key in edge and edge[side_key] not in valid_sides:
                report.add_error(
                    "CANVAS_INVALID_SIDE",
                    rel,
                    f"Edge '{eid}' has invalid '{side_key}': {edge[side_key]!r}.",
                )
        for end_key in ("fromEnd", "toEnd"):
            if end_key in edge and edge[end_key] not in valid_ends:
                report.add_error(
                    "CANVAS_INVALID_END",
                    rel,
                    f"Edge '{eid}' has invalid '{end_key}': {edge[end_key]!r}.",
                )


def run_lint(root: Path) -> LintReport:
    """Run full Stage 2 deterministic structural, link, provenance, orphan, and immutability checks."""
    report = LintReport()
    config = load_config(root)
    limits = config["limits"]
    registered_domains = set(config["registered_domains"])

    # 1. Dual-harness & Engine checks
    agents_md = root / "AGENTS.md"
    if not agents_md.is_file():
        report.add_error("MISSING_AGENTS_MD", "AGENTS.md", "Root AGENTS.md is missing.")
    else:
        agents_lines = len(agents_md.read_text(encoding="utf-8").splitlines())
        if agents_lines > limits["agents_max_lines"]:
            report.add_error(
                "AGENTS_MD_TOO_LONG",
                "AGENTS.md",
                f"AGENTS.md has {agents_lines} lines (limit: {limits['agents_max_lines']}).",
            )

    claude_md = root / "CLAUDE.md"
    if not claude_md.is_symlink() or os.readlink(claude_md) != "AGENTS.md":
        report.add_error(
            "CLAUDE_MD_SYMLINK",
            "CLAUDE.md",
            "CLAUDE.md must be a relative symlink pointing to 'AGENTS.md'.",
        )

    claude_skills = root / ".claude" / "skills"
    if not claude_skills.is_symlink() or os.readlink(claude_skills) != "../.agents/skills":
        report.add_error(
            "CLAUDE_SKILLS_SYMLINK",
            ".claude/skills",
            ".claude/skills must be a relative symlink pointing to '../.agents/skills'.",
        )

    stale_cmd_dir = root / ".claude" / "commands"
    if stale_cmd_dir.is_dir():
        for stale_cmd in sorted(stale_cmd_dir.glob("wiki-*.md")):
            if stale_cmd.is_file():
                report.add_error(
                    "STALE_CLAUDE_COMMAND_WRAPPER",
                    stale_cmd.relative_to(root).as_posix(),
                    "Legacy .claude/commands/wiki-*.md wrapper conflicts with .claude/skills symlink; delete it.",
                )

    _check_git_sensitive_obsidian_files(root, report)

    # 2. System files checks
    wiki_dir = root / "wiki"
    if not wiki_dir.is_dir():
        report.add_error("MISSING_WIKI_DIR", "wiki", "wiki/ directory does not exist.")
        return report

    for item in sorted(wiki_dir.iterdir()):
        rel = item.relative_to(root).as_posix()
        if item.name.startswith("."):
            continue
        if item.is_file():
            if item.suffix == ".md" and item.stem not in SYSTEM_STEMS:
                report.add_error(
                    "STRAY_WIKI_ROOT_FILE",
                    rel,
                    f"Unexpected file in wiki/ root; move into one of {sorted(DIR_TO_TYPE.keys())}.",
                )
        elif item.is_dir():
            if item.name not in DIR_TO_TYPE:
                report.add_error(
                    "UNKNOWN_WIKI_SUBDIR",
                    rel,
                    f"Unknown wiki subdirectory '{item.name}'. Allowed: {sorted(DIR_TO_TYPE.keys())}.",
                )

    overview_md = wiki_dir / "overview.md"
    if not overview_md.is_file():
        report.add_error("MISSING_SYSTEM_FILE", "wiki/overview.md", "wiki/overview.md is missing.")

    hot_md = wiki_dir / "hot.md"
    if not hot_md.is_file():
        report.add_error("MISSING_SYSTEM_FILE", "wiki/hot.md", "wiki/hot.md is missing.")
    else:
        hot_text = hot_md.read_text(encoding="utf-8")
        hot_lines = len(hot_text.splitlines())
        hot_words = _count_bilingual_words(hot_text)
        if hot_lines > limits["hot_max_lines"]:
            report.add_error(
                "HOT_MD_TOO_MANY_LINES",
                "wiki/hot.md",
                f"wiki/hot.md has {hot_lines} lines (limit: {limits['hot_max_lines']}).",
            )
        if hot_words > limits["hot_max_words"]:
            report.add_error(
                "HOT_MD_TOO_MANY_WORDS",
                "wiki/hot.md",
                f"wiki/hot.md has {hot_words} word units (limit: {limits['hot_max_words']}).",
            )

    log_md = wiki_dir / "log.md"
    if not log_md.is_file():
        report.add_error("MISSING_SYSTEM_FILE", "wiki/log.md", "wiki/log.md is missing.")
    else:
        prev_ts: str | None = None
        for idx, line in enumerate(log_md.read_text(encoding="utf-8").splitlines(), start=1):
            if line.startswith("## "):
                m = LOG_HEADING_RE.match(line)
                if not m:
                    report.add_error(
                        "INVALID_LOG_HEADING",
                        f"wiki/log.md:{idx}",
                        f"Log heading does not match '## [YYYY-MM-DD HH:MM] <op> | <title>': {line}",
                    )
                else:
                    ts = m.group(1)
                    if prev_ts is not None and ts < prev_ts:
                        report.add_warn(
                            "NON_MONOTONIC_LOG",
                            f"wiki/log.md:{idx}",
                            f"Log timestamp '{ts}' is earlier than previous '{prev_ts}'.",
                        )
                    prev_ts = ts

    # 3. Wiki pages pass 1: schema, naming, routing, raw hash locks
    pages, parse_issues = load_wiki_pages(root)
    for issue in parse_issues:
        if issue.severity == "ERROR":
            report.errors.append(issue)
        else:
            report.warnings.append(issue)

    seen_stems: dict[str, WikiPage] = {}
    lower_stems: dict[str, str] = {}
    seen_raw_hashes: dict[str, str] = {}
    compiled_raw_paths: set[str] = set()
    compiled_raw_hashes: set[str] = set()
    domain_counts: dict[str, int] = {}
    moc_domains: set[str] = set()

    for page in pages:
        if page.has_bom:
            report.add_error("UTF8_BOM", page.rel_path, "File contains UTF-8 BOM; save as UTF-8 without BOM.")

        if not KEBAB_RE.match(page.stem):
            report.add_error(
                "INVALID_FILENAME",
                page.rel_path,
                f"Filename stem '{page.stem}' must be lowercase ASCII kebab-case.",
            )

        if page.stem in SYSTEM_STEMS:
            report.add_error(
                "RESERVED_STEM",
                page.rel_path,
                f"Filename stem '{page.stem}' collides with reserved system page name.",
            )

        if page.stem in seen_stems:
            report.add_error(
                "DUPLICATE_STEM",
                page.rel_path,
                f"Global stem collision: '{page.stem}' already used by '{seen_stems[page.stem].rel_path}'.",
            )
        else:
            seen_stems[page.stem] = page
            lower_stems[page.stem.lower()] = page.stem

        fm = page.frontmatter
        expected_type = DIR_TO_TYPE[page.subdir]

        title = fm.get("title")
        if not isinstance(title, str) or not title.strip():
            report.add_error("MISSING_TITLE", page.rel_path, "Required frontmatter 'title' must be a non-empty string.")

        aliases = fm.get("aliases")
        if not isinstance(aliases, list) or not aliases or not all(isinstance(a, str) and a.strip() for a in aliases):
            report.add_error(
                "INVALID_ALIASES",
                page.rel_path,
                "Required frontmatter 'aliases' must be a non-empty list of bilingual strings.",
            )

        page_type = fm.get("type")
        if page_type not in TYPE_TO_DIR:
            report.add_error(
                "INVALID_TYPE",
                page.rel_path,
                f"Frontmatter 'type' must be one of {sorted(TYPE_TO_DIR.keys())}, got {page_type!r}.",
            )
        elif page_type != expected_type:
            report.add_error(
                "TYPE_DIR_MISMATCH",
                page.rel_path,
                f"Frontmatter type '{page_type}' does not match directory 'wiki/{page.subdir}/' (expected '{expected_type}').",
            )

        summary = fm.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            report.add_error("MISSING_SUMMARY", page.rel_path, "Required frontmatter 'summary' must be non-empty.")
        elif len(summary.strip()) > limits["summary_max_chars"]:
            report.add_error(
                "SUMMARY_TOO_LONG",
                page.rel_path,
                f"Frontmatter 'summary' is {len(summary.strip())} chars (limit: {limits['summary_max_chars']}).",
            )

        domains = fm.get("domains")
        if not isinstance(domains, list) or not domains:
            report.add_error("MISSING_DOMAINS", page.rel_path, "Required frontmatter 'domains' must be a non-empty list.")
        else:
            for d in domains:
                if not isinstance(d, str) or not KEBAB_RE.match(d):
                    report.add_error(
                        "INVALID_DOMAIN",
                        page.rel_path,
                        f"Domain '{d}' must be lowercase kebab-case.",
                    )
                else:
                    if d not in registered_domains:
                        report.add_warn(
                            "UNREGISTERED_DOMAIN",
                            page.rel_path,
                            f"Domain '{d}' is not yet in .agents/wiki-config.json registered_domains (register to prevent synonym drift).",
                        )
                    if page_type == "moc":
                        moc_domains.add(d)
                    elif page_type in SOURCE_REQUIRED_TYPES:
                        domain_counts[d] = domain_counts.get(d, 0) + 1

        status = fm.get("status")
        if status not in VALID_STATUSES:
            report.add_error(
                "INVALID_STATUS",
                page.rel_path,
                f"Frontmatter 'status' must be one of {sorted(VALID_STATUSES)}, got {status!r}.",
            )

        created_dt = _validate_iso_date(fm.get("created"))
        updated_dt = _validate_iso_date(fm.get("updated"))
        if created_dt is None:
            report.add_error("INVALID_CREATED", page.rel_path, "Frontmatter 'created' must be YYYY-MM-DD.")
        if updated_dt is None:
            report.add_error("INVALID_UPDATED", page.rel_path, "Frontmatter 'updated' must be YYYY-MM-DD.")
        if created_dt and updated_dt and updated_dt < created_dt:
            report.add_error(
                "UPDATED_BEFORE_CREATED",
                page.rel_path,
                f"'updated' ({updated_dt}) cannot be earlier than 'created' ({created_dt}).",
            )

        if "review_needed" in fm and not isinstance(fm["review_needed"], bool):
            report.add_error(
                "INVALID_REVIEW_NEEDED",
                page.rel_path,
                "Optional frontmatter 'review_needed' must be a boolean (true/false).",
            )

        if status == "disputed":
            has_warning_callout = "[!warning]" in page.body.lower()
            if fm.get("review_needed") is not True and not has_warning_callout:
                report.add_warn(
                    "DISPUTED_MISSING_CALLOUT_OR_REVIEW",
                    page.rel_path,
                    "Page marked 'status: disputed' should include a '[!warning]' contradiction callout or 'review_needed: true'.",
                )

        if page_type in SOURCE_REQUIRED_TYPES:
            sources = fm.get("sources")
            if not isinstance(sources, list) or not sources:
                report.add_error(
                    "MISSING_SOURCES",
                    page.rel_path,
                    f"Pages of type '{page_type}' require at least one citation in frontmatter 'sources'.",
                )
            else:
                for s in sources:
                    if not isinstance(s, str) or not WIKILINK_EXACT_RE.match(s.strip()):
                        report.add_error(
                            "INVALID_SOURCE_LINK",
                            page.rel_path,
                            f"Frontmatter 'sources' entry must be a wikilink like '[[slug]]', got {s!r}.",
                        )
        elif "sources" in fm and fm["sources"] is not None:
            opt_sources = fm["sources"]
            if not isinstance(opt_sources, list):
                report.add_error(
                    "INVALID_SOURCE_LINK",
                    page.rel_path,
                    "Optional frontmatter 'sources' must be a YAML list of wikilinks.",
                )
            else:
                for s in opt_sources:
                    if not isinstance(s, str) or not WIKILINK_EXACT_RE.match(s.strip()):
                        report.add_error(
                            "INVALID_SOURCE_LINK",
                            page.rel_path,
                            f"Frontmatter 'sources' entry must be a wikilink like '[[slug]]', got {s!r}.",
                        )

        if page_type == "source":
            raw_path = fm.get("raw_path")
            raw_sha256 = fm.get("raw_sha256")
            if not isinstance(raw_path, str) or not raw_path.startswith("raw/sources/"):
                report.add_error(
                    "INVALID_RAW_PATH",
                    page.rel_path,
                    f"Source page 'raw_path' must start with 'raw/sources/', got {raw_path!r}.",
                )
                raw_file = None
            else:
                compiled_raw_paths.add(raw_path)
                raw_file = root / raw_path
                if not raw_file.is_file():
                    report.add_error(
                        "MISSING_RAW_FILE",
                        page.rel_path,
                        f"Referenced raw source file does not exist: '{raw_path}'.",
                    )
                    raw_file = None

            if not isinstance(raw_sha256, str) or not SHA256_RE.match(raw_sha256):
                report.add_error(
                    "INVALID_RAW_SHA256",
                    page.rel_path,
                    "Source page 'raw_sha256' must be a 64-character lowercase hex SHA-256.",
                )
            else:
                compiled_raw_hashes.add(raw_sha256)
                if raw_sha256 in seen_raw_hashes:
                    report.add_warn(
                        "DUPLICATE_SOURCE_HASH",
                        page.rel_path,
                        f"Same raw_sha256 already referenced by '{seen_raw_hashes[raw_sha256]}'.",
                    )
                else:
                    seen_raw_hashes[raw_sha256] = page.rel_path
                if raw_file is not None:
                    actual_hash = compute_sha256_file(raw_file)
                    if actual_hash != raw_sha256:
                        report.add_error(
                            "RAW_HASH_MISMATCH",
                            page.rel_path,
                            f"Immutable raw source modified! Expected {raw_sha256}, actual {actual_hash} for '{raw_path}'.",
                        )

    # 4. Wiki pages pass 2: deep link integrity, table pipes, bidirectional sources, orphan graph
    inbound_links: dict[str, set[str]] = {stem: set() for stem in seen_stems}
    referenced_assets: set[str] = set()

    def _register_asset_ref(rel_asset: str) -> None:
        if rel_asset.startswith("raw/assets/"):
            referenced_assets.add(rel_asset)

    # Scan overview.md for inbound links & asset refs
    if overview_md.is_file():
        for link in extract_wikilinks(overview_md.read_text(encoding="utf-8")):
            t = link.target_clean
            if t in inbound_links:
                inbound_links[t].add("wiki/overview.md")
            elif t.startswith("raw/assets/"):
                resolved = _resolve_raw_target_exists(root, t)
                if resolved:
                    _register_asset_ref(resolved)

    # Scan raw/sources/*.md for asset refs so assets embedded in raw sources aren't flagged orphan
    raw_sources_dir = root / "raw" / "sources"
    if raw_sources_dir.is_dir():
        for rf in sorted(raw_sources_dir.iterdir()):
            if rf.is_file() and rf.suffix.lower() == ".md":
                for link in extract_wikilinks(rf.read_text(encoding="utf-8", errors="replace")):
                    if link.target_clean.startswith("raw/assets/"):
                        resolved = _resolve_raw_target_exists(root, link.target_clean)
                        if resolved:
                            _register_asset_ref(resolved)

    for page in pages:
        fm = page.frontmatter
        fm_source_stems: set[str] = set()

        # Validate frontmatter sources links against existing wiki stems (forbid citing output pages)
        raw_fm_sources = fm.get("sources")
        has_raw_backed_source = False
        has_source_link_error = False
        if isinstance(raw_fm_sources, list):
            for s in raw_fm_sources:
                if not isinstance(s, str):
                    has_source_link_error = True
                    continue
                m = WIKILINK_EXACT_RE.match(s.strip())
                if not m:
                    has_source_link_error = True
                    continue
                target_stem = m.group(1).strip()
                if target_stem in seen_stems:
                    target_page = seen_stems[target_stem]
                    target_type = target_page.frontmatter.get("type")
                    if target_type == "output":
                        has_source_link_error = True
                        report.add_error(
                            "INVALID_SOURCE_TARGET_TYPE",
                            page.rel_path,
                            f"Frontmatter 'sources' cannot cite an 'output' page ('[[{target_stem}]]'); cite raw-backed 'source' pages instead.",
                        )
                    else:
                        fm_source_stems.add(target_stem)
                        if target_type == "source":
                            has_raw_backed_source = True
                        if target_stem != page.stem:
                            inbound_links[target_stem].add(page.rel_path)
                elif target_stem.lower() in lower_stems:
                    has_source_link_error = True
                    report.add_error(
                        "CASE_MISMATCH_LINK",
                        page.rel_path,
                        f"Frontmatter source '[[{target_stem}]]' has case mismatch; expected '[[{lower_stems[target_stem.lower()]}]]'.",
                    )
                else:
                    has_source_link_error = True
                    report.add_error(
                        "BROKEN_SOURCE_LINK",
                        page.rel_path,
                        f"Frontmatter source '[[{target_stem}]]' does not resolve to any page in wiki/.",
                    )
        if (
            fm.get("type") in SOURCE_REQUIRED_TYPES
            and isinstance(raw_fm_sources, list)
            and raw_fm_sources
            and not has_raw_backed_source
            and not has_source_link_error
        ):
            report.add_error(
                "MISSING_RAW_BACKED_SOURCE",
                page.rel_path,
                f"Pages of type '{fm.get('type')}' must cite at least one raw-backed 'source' page in frontmatter 'sources'.",
            )

        # Validate body wikilinks and embeds
        body_links = extract_wikilinks(page.body)
        for link in body_links:
            t = link.target_clean

            # Check table pipe escaping
            if link.in_table and link.has_alias and not link.escaped_pipe:
                report.add_error(
                    "UNESCAPED_TABLE_PIPE",
                    page.rel_path,
                    f"Wikilink {link.raw_match} inside a Markdown table must escape alias pipe as '[[target\\|alias]]'.",
                )

            if link.is_embed:
                if t.startswith("raw/assets/") or t.startswith("raw/sources/"):
                    resolved = _resolve_raw_target_exists(root, t)
                    if resolved is None:
                        report.add_error(
                            "BROKEN_ASSET_EMBED",
                            page.rel_path,
                            f"Embedded raw file does not exist: {link.raw_match}",
                        )
                    else:
                        _register_asset_ref(resolved)
                elif _resolve_visual_target_exists(root, t) is not None:
                    pass
                elif t in seen_stems:
                    if t != page.stem:
                        inbound_links[t].add(page.rel_path)
                else:
                    report.add_error(
                        "BROKEN_EMBED",
                        page.rel_path,
                        f"Embedded target does not resolve: {link.raw_match}",
                    )
                continue

            # Regular [[wikilink]]
            if t.startswith("raw/sources/") or t.startswith("raw/assets/"):
                resolved = _resolve_raw_target_exists(root, t)
                if resolved is None:
                    report.add_error(
                        "BROKEN_RAW_LINK",
                        page.rel_path,
                        f"Raw link target does not exist: {link.raw_match}",
                    )
                else:
                    _register_asset_ref(resolved)
                continue

            if _resolve_visual_target_exists(root, t) is not None:
                continue

            if t in SYSTEM_STEMS:
                continue

            if t in seen_stems:
                if t != page.stem:
                    inbound_links[t].add(page.rel_path)
                if not link.has_alias:
                    report.add_warn(
                        "UNPIPED_WIKILINK",
                        page.rel_path,
                        f"Prefer piped display link '[[{t}|中文或标准显示名]]' instead of bare {link.raw_match}.",
                    )
            elif t.lower() in lower_stems:
                report.add_error(
                    "CASE_MISMATCH_LINK",
                    page.rel_path,
                    f"Link {link.raw_match} has case mismatch; expected '[[{lower_stems[t.lower()]}|...]]'.",
                )
            else:
                report.add_error(
                    "BROKEN_WIKILINK",
                    page.rel_path,
                    f"Broken wikilink target: {link.raw_match}",
                )

        # Bidirectional check between YAML sources and '## 参考来源' section
        if fm_source_stems:
            sec_text = extract_sources_section(page.body)
            if sec_text is None:
                report.add_error(
                    "MISSING_SOURCES_SECTION",
                    page.rel_path,
                    "Page with frontmatter 'sources' must contain a '## 参考来源' section.",
                )
            else:
                sec_links = extract_wikilinks(sec_text)
                sec_stems = {l.target_clean for l in sec_links if l.target_clean in seen_stems}
                for missing in sorted(fm_source_stems - sec_stems):
                    report.add_error(
                        "SOURCES_SECTION_MISSING_ENTRY",
                        page.rel_path,
                        f"Frontmatter source '[[{missing}]]' is missing from '## 参考来源' section.",
                    )
                for extra in sorted(sec_stems - fm_source_stems):
                    if seen_stems[extra].frontmatter.get("type") == "source":
                        report.add_error(
                            "SOURCES_FM_MISSING_ENTRY",
                            page.rel_path,
                            f"Source '[[{extra}]]' cited in '## 参考来源' is missing from frontmatter 'sources'.",
                        )

    # Scan wiki/outputs/*.canvas for inbound file/text links and asset refs
    outputs_dir = wiki_dir / "outputs"
    if outputs_dir.is_dir():
        for canvas_file in sorted(outputs_dir.glob("*.canvas")):
            if not canvas_file.is_file():
                continue
            rel_canvas = canvas_file.relative_to(root).as_posix()
            try:
                cdata = json.loads(canvas_file.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            if not isinstance(cdata, dict) or not isinstance(cdata.get("nodes"), list):
                continue
            for cnode in cdata["nodes"]:
                if not isinstance(cnode, dict):
                    continue
                cntype = cnode.get("type")
                if cntype == "file":
                    cfpath = cnode.get("file")
                    if isinstance(cfpath, str) and cfpath.strip():
                        clean_cf = cfpath.strip().lstrip("./")
                        if clean_cf.startswith("raw/assets/"):
                            resolved = _resolve_raw_target_exists(root, clean_cf)
                            if resolved:
                                _register_asset_ref(resolved)
                        elif clean_cf.startswith("wiki/") and clean_cf.endswith(".md"):
                            cstem = Path(clean_cf).stem
                            if cstem in seen_stems and seen_stems[cstem].rel_path == clean_cf:
                                inbound_links[cstem].add(rel_canvas)
                elif cntype == "text" and isinstance(cnode.get("text"), str):
                    for clink in extract_wikilinks(cnode["text"]):
                        ct = clink.target_clean
                        if ct.startswith("raw/assets/") or ct.startswith("raw/sources/"):
                            resolved = _resolve_raw_target_exists(root, ct)
                            if resolved is None:
                                err_code = "BROKEN_ASSET_EMBED" if clink.is_embed else "BROKEN_RAW_LINK"
                                report.add_error(
                                    err_code,
                                    rel_canvas,
                                    f"Canvas text link target does not exist: {clink.raw_match}",
                                )
                            else:
                                _register_asset_ref(resolved)
                        elif _resolve_visual_target_exists(root, ct) is not None or ct in SYSTEM_STEMS:
                            continue
                        elif ct in seen_stems:
                            inbound_links[ct].add(rel_canvas)
                        elif ct.lower() in lower_stems:
                            report.add_error(
                                "CASE_MISMATCH_LINK",
                                rel_canvas,
                                f"Canvas link {clink.raw_match} has case mismatch; expected '[[{lower_stems[ct.lower()]}|...]]'.",
                            )
                        else:
                            report.add_error(
                                "BROKEN_WIKILINK",
                                rel_canvas,
                                f"Broken wikilink in canvas text node: {clink.raw_match}",
                            )

    # 5. Orphan pages & MOC emergence warnings
    for stem, page in sorted(seen_stems.items()):
        if page.frontmatter.get("type") == "moc":
            continue
        if not inbound_links[stem]:
            report.add_warn(
                "ORPHAN_PAGE",
                page.rel_path,
                f"Page '{stem}' has 0 inbound links from other wiki pages (excluding index/log/hot).",
            )

    moc_threshold = limits["moc_cluster_threshold"]
    for d, cnt in sorted(domain_counts.items()):
        if cnt >= moc_threshold and d not in moc_domains:
            report.add_warn(
                "MOC_CANDIDATE",
                "wiki/topics",
                f"Domain '{d}' has {cnt} compiled pages (>= {moc_threshold}) without a topic MOC in wiki/topics/.",
            )

    # 6. index.md exact sync check
    index_md = wiki_dir / "index.md"
    expected_index, _ = compile_index(root)
    if not index_md.is_file():
        report.add_error("MISSING_SYSTEM_FILE", "wiki/index.md", "wiki/index.md is missing; run 'wiki.py index'.")
    else:
        actual_index = index_md.read_text(encoding="utf-8").replace("\r\n", "\n")
        if actual_index != expected_index:
            report.add_error(
                "INDEX_OUT_OF_SYNC",
                "wiki/index.md",
                "wiki/index.md is out of sync with page frontmatters; run 'python3 scripts/wiki.py index'.",
            )

    # 7. Uncompiled raw/sources, orphan raw/assets, and binary size guardrail
    max_bytes = limits["binary_warn_mb"] * 1024 * 1024
    if raw_sources_dir.is_dir():
        for f in sorted(raw_sources_dir.iterdir()):
            if not f.is_file() or f.name.startswith("."):
                continue
            rel = f.relative_to(root).as_posix()
            sha = compute_sha256_file(f)
            if rel not in compiled_raw_paths and sha not in compiled_raw_hashes:
                report.add_warn(
                    "UNCOMPILED_RAW_SOURCE",
                    rel,
                    "Sealed raw source has no compiled wiki/sources/*.md page yet.",
                )
            size = f.stat().st_size
            if size > max_bytes:
                report.add_warn(
                    "LARGE_RAW_FILE",
                    rel,
                    f"File size {size / (1024 * 1024):.1f} MB exceeds guardrail ({limits['binary_warn_mb']} MB).",
                )

    raw_assets_dir = root / "raw" / "assets"
    if raw_assets_dir.is_dir():
        for f in sorted(raw_assets_dir.rglob("*")):
            if not f.is_file() or f.name.startswith("."):
                continue
            rel = f.relative_to(root).as_posix()
            if rel not in referenced_assets:
                report.add_warn(
                    "ORPHAN_ASSET",
                    rel,
                    "Asset file under raw/assets/ is not referenced by any raw source or wiki page.",
                )
            size = f.stat().st_size
            if size > max_bytes:
                report.add_warn(
                    "LARGE_RAW_FILE",
                    rel,
                    f"File size {size / (1024 * 1024):.1f} MB exceeds guardrail ({limits['binary_warn_mb']} MB).",
                )

    # 8. Stage 3 visual artifacts: views/*.base and *.canvas validation
    views_dir = root / "views"
    if views_dir.is_dir():
        for base_file in sorted(views_dir.glob("*.base")):
            if base_file.is_file():
                _validate_base_file(root, base_file, report)

    outputs_dir = wiki_dir / "outputs"
    if outputs_dir.is_dir():
        for canvas_file in sorted(outputs_dir.glob("*.canvas")):
            if canvas_file.is_file():
                _validate_canvas_file(root, canvas_file, report, check_file_refs=True)
                host_md = outputs_dir / f"{canvas_file.stem}.md"
                if not host_md.is_file():
                    report.add_error(
                        "CANVAS_MISSING_HOST_PAGE",
                        canvas_file.relative_to(root).as_posix(),
                        f"Canvas output '{canvas_file.name}' requires a companion 'wiki/outputs/{canvas_file.stem}.md' metadata host page.",
                    )

    tpl_dir = root / "_templates"
    if tpl_dir.is_dir():
        for tpl_canvas in sorted(tpl_dir.glob("*.canvas")):
            if tpl_canvas.is_file():
                _validate_canvas_file(root, tpl_canvas, report, check_file_refs=False)

    return report


def _find_defuddle_bin() -> str | None:
    found = shutil.which("defuddle")
    if found:
        return found
    home = Path.home()
    candidates = [
        Path("/opt/homebrew/bin/defuddle"),
        Path("/usr/local/bin/defuddle"),
    ]
    nvm_dir = home / ".nvm" / "versions" / "node"
    if nvm_dir.is_dir():
        for ver in sorted(nvm_dir.iterdir(), reverse=True):
            candidates.append(ver / "bin" / "defuddle")
    for cand in candidates:
        if cand.is_file() and os.access(cand, os.X_OK):
            return str(cand)
    return None


def _derive_slug_from_url_or_title(url: str, title: str) -> str:
    parsed = urllib.parse.urlparse(url)
    path_parts = [p for p in parsed.path.split("/") if p]
    raw_cand = path_parts[-1] if path_parts else ""
    raw_cand = re.sub(r"\.[a-zA-Z0-9]+$", "", raw_cand)
    ascii_cand = re.sub(r"[^a-z0-9]+", "-", raw_cand.lower()).strip("-")
    if not ascii_cand or len(ascii_cand) < 3:
        ascii_title = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
        ascii_cand = ascii_title or re.sub(r"[^a-z0-9]+", "-", parsed.netloc.lower()).strip("-")
    return ascii_cand[:60].strip("-") or "web-source"


def _fetch_url_with_defuddle(url: str) -> tuple[str, dict[str, str]]:
    """Fetch a web page as clean Markdown + metadata via defuddle CLI."""
    defuddle_bin = _find_defuddle_bin()
    if not defuddle_bin:
        raise WikiError(
            "defuddle CLI not found. Install it via: npm install -g defuddle"
        )
    proc = subprocess.run(
        [defuddle_bin, "parse", url, "--md", "--json"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise WikiError(
            f"defuddle failed (exit {proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}"
        )
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise WikiError(f"defuddle returned non-JSON output: {exc}") from exc

    title = str(data.get("title") or "").strip()
    author = str(data.get("author") or "").strip()
    published = str(data.get("published") or "").strip()
    content = str(data.get("content") or "").strip()
    if not content:
        raise WikiError(f"defuddle extracted empty content for URL: {url}")

    clipped_at = dt.date.today().isoformat()
    esc_title = title.replace('"', '\\"')
    esc_author = author.replace('"', '\\"')
    fm = (
        "---\n"
        f'title: "{esc_title}"\n'
        f'source_url: "{url}"\n'
        f'author: "{esc_author}"\n'
        f'published: "{published}"\n'
        f'clipped_at: "{clipped_at}"\n'
        "---\n\n"
    )
    heading = f"# {title}\n\n" if title and not content.lstrip().startswith("# ") else ""
    md = fm + heading + content + "\n"
    meta = {"title": title, "author": author, "published": published, "url": url}
    return md, meta


class _SafeHttpRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        scheme = urllib.parse.urlparse(newurl).scheme.lower()
        if scheme not in {"http", "https"}:
            raise WikiError(f"Blocked redirect to non-HTTP(S) URL scheme: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _download_remote_image(url: str) -> tuple[bytes, str]:
    """Download a remote HTTP(S) image safely using Python stdlib urllib."""
    scheme = urllib.parse.urlparse(url).scheme.lower()
    if scheme not in {"http", "https"}:
        raise WikiError(f"Unsupported remote image URL scheme: {url}")
    opener = urllib.request.build_opener(_SafeHttpRedirectHandler())
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with opener.open(req, timeout=REMOTE_IMAGE_TIMEOUT_SEC) as resp:
        ctype = (resp.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            total += len(chunk)
            if total > REMOTE_IMAGE_MAX_BYTES:
                raise WikiError(f"Remote image exceeds {REMOTE_IMAGE_MAX_BYTES // (1024 * 1024)} MB cap: {url}")
            chunks.append(chunk)
        data = b"".join(chunks)

    ext = CONTENT_TYPE_EXT.get(ctype)
    if not ext:
        url_path = urllib.parse.urlparse(url).path
        cand_ext = Path(url_path).suffix.lower()
        if cand_ext in IMAGE_EXTENSIONS:
            ext = cand_ext
        else:
            guessed = mimetypes.guess_extension(ctype) or ".png"
            ext = guessed if guessed in IMAGE_EXTENSIONS else ".png"
    return data, ext


def _plan_markdown_asset_relocations(
    root: Path,
    src_path: Path | None,
    md_text: str,
    sealed_stem: str,
    download_remote: bool,
) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Plan local & remote image localization into raw/assets/<sealed_stem>/ without touching disk."""
    planned_local_moves: list[dict[str, Any]] = []
    planned_remote_writes: list[dict[str, Any]] = []
    download_warnings: list[str] = []

    raw_assets_root = (root / "raw" / "assets").resolve()
    raw_inbox_root = (root / "raw" / "inbox").resolve()
    asset_dir = root / "raw" / "assets" / sealed_stem
    used_names: set[str] = set()
    if asset_dir.is_dir():
        used_names = {p.name for p in asset_dir.iterdir() if p.is_file()}

    def _is_already_sealed_asset(resolved: Path) -> bool:
        try:
            rel = resolved.relative_to(raw_assets_root)
        except ValueError:
            return False
        return len(rel.parts) >= 2

    def _resolve_local_image(target: str) -> Path | None:
        cleaned = target.split("|", 1)[0].split("#", 1)[0].strip()
        if not cleaned or re.match(r"^[a-zA-Z]+://", cleaned):
            return None
        candidates: list[Path] = []
        if src_path is not None:
            candidates.append(src_path.parent / cleaned)
        candidates.extend([root / cleaned, root / "raw" / "assets" / Path(cleaned).name])
        for cand in candidates:
            if cand.is_file() and cand.suffix.lower() in IMAGE_EXTENSIONS:
                resolved = cand.resolve()
                if _is_already_sealed_asset(resolved):
                    return None
                return resolved
        return None

    def _allocate_dest_name(orig_name: str) -> str:
        safe = re.sub(r"[^A-Za-z0-9._-]+", "-", orig_name).strip("-") or "asset.png"
        stem = Path(safe).stem
        ext = Path(safe).suffix.lower()
        candidate = f"{stem}{ext}"
        counter = 1
        while candidate in used_names:
            candidate = f"{stem}-{counter:02d}{ext}"
            counter += 1
        used_names.add(candidate)
        return candidate

    relocated_local: dict[Path, str] = {}
    relocated_remote: dict[str, str] = {}
    remote_counter = 0

    def _plan_local(resolved: Path) -> str:
        if resolved in relocated_local:
            return relocated_local[resolved]
        dest_name = _allocate_dest_name(resolved.name)
        dest_path = asset_dir / dest_name
        rel_dest = dest_path.relative_to(root).as_posix()
        relocated_local[resolved] = rel_dest
        in_managed_zone = (
            raw_inbox_root in resolved.parents or resolved.parent == raw_assets_root
        )
        planned_local_moves.append(
            {
                "from": str(resolved),
                "to": rel_dest,
                "dest_path": dest_path,
                "move": in_managed_zone,
            }
        )
        return rel_dest

    def _plan_remote(url: str) -> str | None:
        nonlocal remote_counter
        if url in relocated_remote:
            return relocated_remote[url]
        try:
            payload, ext = _download_remote_image(url)
        except (urllib.error.URLError, TimeoutError, OSError, WikiError) as exc:
            download_warnings.append(f"Failed to download image {url}: {exc}")
            return None
        remote_counter += 1
        dest_name = _allocate_dest_name(f"img-{remote_counter:02d}{ext}")
        dest_path = asset_dir / dest_name
        rel_dest = dest_path.relative_to(root).as_posix()
        relocated_remote[url] = rel_dest
        planned_remote_writes.append(
            {
                "from": url,
                "to": rel_dest,
                "dest_path": dest_path,
                "bytes": payload,
            }
        )
        return rel_dest

    # Process line-by-line skipping fenced code blocks so code examples aren't mutated
    out_lines: list[str] = []
    fence_char: str | None = None
    fence_len = 0

    for line in md_text.split("\n"):
        stripped = line.lstrip()
        m_fence = re.match(r"^(`{3,}|~{3,})", stripped)
        if fence_char is None and m_fence:
            fence_char = m_fence.group(1)[0]
            fence_len = len(m_fence.group(1))
            out_lines.append(line)
            continue
        if fence_char is not None:
            if m_fence and m_fence.group(1)[0] == fence_char and len(m_fence.group(1)) >= fence_len:
                if stripped[len(m_fence.group(1)) :].strip() == "":
                    fence_char = None
                    fence_len = 0
            out_lines.append(line)
            continue

        def _replace_obsidian_embed(match: re.Match[str]) -> str:
            raw_inner = match.group(1)
            parts = raw_inner.split("|", 1)
            resolved = _resolve_local_image(parts[0])
            if resolved is None:
                return match.group(0)
            rel_dest = _plan_local(resolved)
            if len(parts) == 2:
                return f"![[{rel_dest}|{parts[1]}]]"
            return f"![[{rel_dest}]]"

        line = re.sub(r"!\[\[([^\]]+)\]\]", _replace_obsidian_embed, line)

        def _replace_md_image(match: re.Match[str]) -> str:
            alt = match.group(1)
            target = match.group(2).strip()
            if re.match(r"^https?://", target, flags=re.IGNORECASE):
                if not download_remote:
                    return match.group(0)
                rel_dest = _plan_remote(target)
                if rel_dest is None:
                    return match.group(0)
                return f"![[{rel_dest}|{alt}]]" if alt else f"![[{rel_dest}]]"
            resolved = _resolve_local_image(target)
            if resolved is None:
                return match.group(0)
            rel_dest = _plan_local(resolved)
            return f"![[{rel_dest}|{alt}]]" if alt else f"![[{rel_dest}]]"

        line = MD_IMAGE_RE.sub(_replace_md_image, line)
        out_lines.append(line)

    return "\n".join(out_lines), planned_local_moves, planned_remote_writes, download_warnings


def _find_existing_raw_by_hash(root: Path, sha256: str) -> str | None:
    raw_sources_dir = root / "raw" / "sources"
    if not raw_sources_dir.is_dir():
        return None
    for existing in sorted(raw_sources_dir.iterdir()):
        if not existing.is_file() or existing.name.startswith("."):
            continue
        if compute_sha256_file(existing) == sha256:
            return existing.relative_to(root).as_posix()
    return None


_SEALED_ASSET_REF_RE = re.compile(
    r"(?<=\[\[)(raw/assets/[0-9]{4}-[0-9]{2}-[0-9]{2}-[a-z0-9-]+/([^\]|#\n]+))"
)


def _normalize_markdown_for_dedup(md_text: str) -> str:
    """Normalize date-volatile fields (clipped_at & sealed asset folder prefix) for idempotent dedup."""
    text = md_text.lstrip("\ufeff").replace("\r\n", "\n")
    lines = text.split("\n")
    if lines and lines[0].strip() == "---":
        out: list[str] = [lines[0]]
        closed = False
        for i in range(1, len(lines)):
            if not closed and lines[i].strip() == "---":
                closed = True
                out.append(lines[i])
            elif not closed and re.match(r"^clipped_at\s*:", lines[i]):
                continue
            else:
                out.append(lines[i])
        if closed:
            text = "\n".join(out)
    text = re.sub(
        r"(?<=\[\[)raw/assets/[0-9]{4}-[0-9]{2}-[0-9]{2}-[a-z0-9-]+/",
        "raw/assets/__SEALED__/",
        text,
    )
    return text


def _compute_markdown_bundle_sig(md_text: str, asset_hashes: dict[str, str]) -> str:
    norm = _normalize_markdown_for_dedup(md_text)
    manifest = "\n".join(f"{k}:{v}" for k, v in sorted(asset_hashes.items()))
    payload = f"{norm}\n--ASSET-MANIFEST--\n{manifest}".encode("utf-8")
    return compute_sha256_bytes(payload)


def _find_existing_markdown_bundle(root: Path, candidate_sig: str) -> tuple[str, str] | None:
    """Check if an equivalent Markdown + localized assets bundle already exists in raw/sources/."""
    raw_sources_dir = root / "raw" / "sources"
    if not raw_sources_dir.is_dir():
        return None
    for existing in sorted(raw_sources_dir.iterdir()):
        if not existing.is_file() or existing.name.startswith(".") or existing.suffix.lower() != ".md":
            continue
        txt = existing.read_text(encoding="utf-8", errors="replace")
        existing_assets: dict[str, str] = {}
        for m in _SEALED_ASSET_REF_RE.finditer(txt):
            rel_asset, fname = m.group(1), m.group(2).strip()
            asset_file = root / rel_asset
            if asset_file.is_file():
                existing_assets[fname] = compute_sha256_file(asset_file)
        if _compute_markdown_bundle_sig(txt, existing_assets) == candidate_sig:
            return existing.relative_to(root).as_posix(), compute_sha256_file(existing)
    return None


def cmd_intake(args: argparse.Namespace, root: Path) -> int:
    source_arg = args.source.strip()
    is_url = bool(re.match(r"^https?://", source_arg, flags=re.IGNORECASE))

    date_str = args.date or dt.date.today().isoformat()
    if _validate_iso_date(date_str) is None:
        print(f"Error: --date must be YYYY-MM-DD, got {date_str!r}", file=sys.stderr)
        return 2

    src_path: Path | None = None
    url_meta: dict[str, str] = {}

    if is_url:
        try:
            fetched_md, url_meta = _fetch_url_with_defuddle(source_arg)
        except WikiError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        slug = (args.slug or "").strip() or _derive_slug_from_url_or_title(
            source_arg, url_meta.get("title", "")
        )
        if not KEBAB_RE.match(slug):
            print(f"Error: --slug must be lowercase kebab-case, got {slug!r}", file=sys.stderr)
            return 2
        ext = ".md"
        is_markdown = True
        normalized_orig = fetched_md.replace("\r\n", "\n")
    else:
        if not args.slug:
            print("Error: --slug is required for local file intake.", file=sys.stderr)
            return 2
        slug = args.slug.strip()
        if not KEBAB_RE.match(slug):
            print(f"Error: --slug must be lowercase kebab-case, got {slug!r}", file=sys.stderr)
            return 2
        src_path = Path(source_arg)
        if not src_path.is_absolute():
            src_path = root / src_path
        if not src_path.is_file():
            print(f"Error: source file not found: {src_path}", file=sys.stderr)
            return 2
        ext = src_path.suffix.lower() or ".md"
        is_markdown = ext == ".md"
        normalized_orig = ""

    sealed_stem = f"{date_str}-{slug}"
    sealed_rel = f"raw/sources/{sealed_stem}{ext}"
    sealed_path = root / sealed_rel

    planned_local_moves: list[dict[str, Any]] = []
    planned_remote_writes: list[dict[str, Any]] = []
    download_warnings: list[str] = []

    if is_markdown:
        if not is_url:
            assert src_path is not None
            raw_text = src_path.read_text(encoding="utf-8")
            if raw_text.startswith("\ufeff"):
                raw_text = raw_text[1:]
            normalized_orig = raw_text.replace("\r\n", "\n")

        pre_sha = compute_sha256_bytes(normalized_orig.encode("utf-8"))
        dup_rel = _find_existing_raw_by_hash(root, pre_sha)
        if dup_rel is not None:
            payload = {
                "status": "duplicate",
                "duplicate": True,
                "raw_path": dup_rel,
                "raw_sha256": pre_sha,
                "assets_moved": [],
                "download_warnings": [],
            }
            if args.json:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(f"Duplicate detected (SHA-256 idempotent skip): {dup_rel} [{pre_sha}]")
            return 0

        download_remote = not args.no_download_images
        processed_text, planned_local_moves, planned_remote_writes, download_warnings = (
            _plan_markdown_asset_relocations(
                root=root,
                src_path=src_path,
                md_text=normalized_orig,
                sealed_stem=sealed_stem,
                download_remote=download_remote,
            )
        )
        content_bytes = processed_text.encode("utf-8")
    else:
        assert src_path is not None
        content_bytes = src_path.read_bytes()

    sha256 = compute_sha256_bytes(content_bytes)
    dup_rel = _find_existing_raw_by_hash(root, sha256)
    dup_sha = sha256
    if dup_rel is None and is_markdown:
        cand_assets: dict[str, str] = {}
        for m_ref in _SEALED_ASSET_REF_RE.finditer(processed_text):
            rel_asset, fname = m_ref.group(1), m_ref.group(2).strip()
            disk_cand = root / rel_asset
            if disk_cand.is_file():
                cand_assets[fname] = compute_sha256_file(disk_cand)
        for m_loc in planned_local_moves:
            cand_assets[m_loc["dest_path"].name] = compute_sha256_file(Path(m_loc["from"]))
        for w_rem in planned_remote_writes:
            cand_assets[w_rem["dest_path"].name] = compute_sha256_bytes(w_rem["bytes"])
        cand_sig = _compute_markdown_bundle_sig(processed_text, cand_assets)
        bundle_hit = _find_existing_markdown_bundle(root, cand_sig)
        if bundle_hit is not None:
            dup_rel, dup_sha = bundle_hit
    if dup_rel is not None:
        payload = {
            "status": "duplicate",
            "duplicate": True,
            "raw_path": dup_rel,
            "raw_sha256": dup_sha,
            "assets_moved": [],
            "download_warnings": download_warnings,
        }
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"Duplicate detected (SHA-256 idempotent skip): {dup_rel} [{dup_sha}]")
        return 0

    if sealed_path.exists():
        print(
            f"Error: target raw source already exists with different content: {sealed_rel}",
            file=sys.stderr,
        )
        return 1

    assets_summary = [{"from": m["from"], "to": m["to"]} for m in planned_local_moves] + [
        {"from": w["from"], "to": w["to"]} for w in planned_remote_writes
    ]

    if not args.dry_run:
        for m in planned_local_moves:
            dest_path: Path = m["dest_path"]
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            if m["move"]:
                shutil.move(m["from"], str(dest_path))
            else:
                shutil.copy2(m["from"], str(dest_path))
        for w in planned_remote_writes:
            atomic_write_bytes(w["dest_path"], w["bytes"])

        sealed_path.parent.mkdir(parents=True, exist_ok=True)
        if is_markdown:
            atomic_write_text(sealed_path, content_bytes.decode("utf-8"))
        else:
            atomic_write_bytes(sealed_path, content_bytes)

        if src_path is not None:
            inbox_dir = (root / "raw" / "inbox").resolve()
            resolved_src = src_path.resolve()
            if inbox_dir in resolved_src.parents:
                resolved_src.unlink()

    payload = {
        "status": "dry_run" if args.dry_run else "sealed",
        "duplicate": False,
        "raw_path": sealed_rel,
        "raw_sha256": sha256,
        "assets_moved": assets_summary,
        "download_warnings": download_warnings,
    }
    if url_meta:
        payload["metadata"] = url_meta
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        verb = "Would seal" if args.dry_run else "Sealed"
        print(f"{verb}: {sealed_rel}")
        print(f"SHA-256: {sha256}")
        if assets_summary:
            print(f"Assets localized: {len(assets_summary)}")
        for warn in download_warnings:
            print(f"[WARN] {warn}", file=sys.stderr)
    return 0


def _rewrite_wikilinks_in_text(text: str, old_slug: str, new_slug: str) -> tuple[str, int]:
    """Rewrite all wikilink occurrences of old_slug -> new_slug (frontmatter + prose, skipping code)."""
    count = 0
    escaped_old = re.escape(old_slug)
    # Match [[old_slug]], [[old_slug|...]], [[old_slug\|...]], [[old_slug#...]], ![[old_slug...]]
    link_re = re.compile(rf"(!?\[\[){escaped_old}(?=(?:\\?\|)|#|\])")

    lines = text.replace("\r\n", "\n").split("\n")
    out_lines: list[str] = []
    fence_char: str | None = None
    fence_len = 0

    for line in lines:
        stripped = line.lstrip()
        m_fence = re.match(r"^(`{3,}|~{3,})", stripped)
        if fence_char is None and m_fence:
            fence_char = m_fence.group(1)[0]
            fence_len = len(m_fence.group(1))
            out_lines.append(line)
            continue
        if fence_char is not None:
            if m_fence and m_fence.group(1)[0] == fence_char and len(m_fence.group(1)) >= fence_len:
                if stripped[len(m_fence.group(1)) :].strip() == "":
                    fence_char = None
                    fence_len = 0
            out_lines.append(line)
            continue

        new_line, n = link_re.subn(rf"\g<1>{new_slug}", line)
        count += n
        out_lines.append(new_line)

    return "\n".join(out_lines), count


def _replace_frontmatter_type(text: str, new_type: str) -> str:
    lines = text.replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        return text
    today_iso = dt.date.today().isoformat()
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            break
        if re.match(r"^type\s*:", lines[i]):
            lines[i] = f"type: {new_type}"
        elif re.match(r"^updated\s*:", lines[i]):
            cur_upd = _parse_yaml_scalar(lines[i].split(":", 1)[1])
            if isinstance(cur_upd, str) and DATE_RE.match(cur_upd) and today_iso > cur_upd:
                lines[i] = f"updated: {today_iso}"
    return "\n".join(lines)


def _rewrite_canvas_references(
    canvas_path: Path,
    old_rel: str,
    new_rel: str,
    old_slug: str,
    new_slug: str,
    dry_run: bool,
) -> int:
    """Rewrite file node paths and text node wikilinks inside a .canvas file."""
    try:
        data = json.loads(canvas_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError, OSError):
        return 0
    if not isinstance(data, dict) or not isinstance(data.get("nodes"), list):
        return 0
    replacements = 0
    for node in data["nodes"]:
        if not isinstance(node, dict):
            continue
        ntype = node.get("type")
        if ntype == "file" and node.get("file") == old_rel:
            node["file"] = new_rel
            replacements += 1
        elif ntype == "text" and old_slug != new_slug and isinstance(node.get("text"), str):
            new_txt, n = _rewrite_wikilinks_in_text(node["text"], old_slug, new_slug)
            if n > 0:
                node["text"] = new_txt
                replacements += n
    if replacements > 0 and not dry_run:
        atomic_write_text(canvas_path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    return replacements


def cmd_rename(args: argparse.Namespace, root: Path) -> int:
    old_slug = args.old_slug.strip()
    new_slug = args.new_slug.strip()
    move_type = args.move_type.strip() if args.move_type else None

    if not KEBAB_RE.match(new_slug):
        print(f"Error: new_slug must be lowercase kebab-case, got {new_slug!r}", file=sys.stderr)
        return 2
    if new_slug in SYSTEM_STEMS:
        print(f"Error: new_slug collides with reserved system stem: {new_slug}", file=sys.stderr)
        return 2
    if move_type and move_type not in TYPE_TO_DIR:
        print(f"Error: --move-type must be one of {sorted(TYPE_TO_DIR.keys())}", file=sys.stderr)
        return 2

    pages, parse_issues = load_wiki_pages(root)
    if parse_issues:
        for i in parse_issues:
            print(f"[ERROR] {i.path}: {i.message}", file=sys.stderr)
        return 1

    by_stem = {p.stem: p for p in pages}
    if old_slug not in by_stem:
        print(f"Error: page '{old_slug}' not found in wiki/.", file=sys.stderr)
        return 1
    if new_slug != old_slug and new_slug in by_stem:
        print(
            f"Error: target slug '{new_slug}' already exists at {by_stem[new_slug].rel_path}.",
            file=sys.stderr,
        )
        return 1

    page = by_stem[old_slug]
    if move_type in SOURCE_REQUIRED_TYPES:
        raw_sources_list = page.frontmatter.get("sources")
        has_valid_raw_source = False
        if isinstance(raw_sources_list, list):
            for s in raw_sources_list:
                if isinstance(s, str):
                    m = WIKILINK_EXACT_RE.match(s.strip())
                    if m:
                        t_stem = m.group(1).strip()
                        if t_stem in by_stem and by_stem[t_stem].frontmatter.get("type") == "source":
                            has_valid_raw_source = True
        if not has_valid_raw_source:
            print(
                f"Error: cannot move '{old_slug}' to type '{move_type}' without at least one raw-backed 'source' page in frontmatter 'sources'.",
                file=sys.stderr,
            )
            return 1
    elif move_type == "source":
        if not page.frontmatter.get("raw_path") or not page.frontmatter.get("raw_sha256"):
            print(
                f"Error: cannot move '{old_slug}' to type 'source' without 'raw_path' and 'raw_sha256'.",
                file=sys.stderr,
            )
            return 1

    target_subdir = TYPE_TO_DIR[move_type] if move_type else page.subdir
    old_rel = page.rel_path
    new_rel = f"wiki/{target_subdir}/{new_slug}.md"

    if old_rel == new_rel:
        print("No change needed: source and target paths are identical.")
        return 0

    companion_old_canvas = root / "wiki" / "outputs" / f"{old_slug}.canvas"
    has_companion_canvas = page.subdir == "outputs" and companion_old_canvas.is_file()
    companion_new_canvas = root / "wiki" / "outputs" / f"{new_slug}.canvas"

    if has_companion_canvas:
        if move_type and move_type != "output":
            print(
                f"Error: cannot move output page '{old_slug}' to type '{move_type}' while companion 'wiki/outputs/{old_slug}.canvas' exists.",
                file=sys.stderr,
            )
            return 1
        if old_slug != new_slug and companion_new_canvas.exists():
            print(
                f"Error: target companion canvas already exists at wiki/outputs/{new_slug}.canvas.",
                file=sys.stderr,
            )
            return 1

    def _rewrite_companion_canvas_links(text: str) -> tuple[str, int]:
        if not has_companion_canvas or old_slug == new_slug:
            return text, 0
        esc_old_c = re.escape(old_slug)
        c_re = re.compile(
            rf"(!?\[\[(?:wiki/outputs/)?){esc_old_c}(\.canvas(?=(?:\\?\|)|#|\])" + r")"
        )
        cnt_c = 0
        out_l: list[str] = []
        f_ch: str | None = None
        f_len = 0
        for ln in text.replace("\r\n", "\n").split("\n"):
            st = ln.lstrip()
            mf = re.match(r"^(`{3,}|~{3,})", st)
            if f_ch is None and mf:
                f_ch = mf.group(1)[0]
                f_len = len(mf.group(1))
                out_l.append(ln)
                continue
            if f_ch is not None:
                if mf and mf.group(1)[0] == f_ch and len(mf.group(1)) >= f_len:
                    if st[len(mf.group(1)) :].strip() == "":
                        f_ch = None
                        f_len = 0
                out_l.append(ln)
                continue
            nl, nc = c_re.subn(rf"\g<1>{new_slug}\g<2>", ln)
            cnt_c += nc
            out_l.append(nl)
        return "\n".join(out_l), cnt_c

    used_obsidian = False
    rewritten_files: list[dict[str, Any]] = []
    companion_canvas_renamed: dict[str, str] | None = None

    if args.prefer_obsidian and not args.dry_run and move_type is None and not has_companion_canvas:
        obs_bin = shutil.which("obsidian")
        if obs_bin:
            proc = subprocess.run(
                [obs_bin, "rename", f"path={old_rel}", f"name={new_slug}.md"],
                cwd=str(root),
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode == 0 and (root / new_rel).is_file() and not (root / old_rel).exists():
                used_obsidian = True

    if not used_obsidian:
        # Plan and apply deterministic atomic move + full-vault link rewrite
        old_path = root / old_rel
        new_path = root / new_rel
        target_content = old_path.read_text(encoding="utf-8")
        if move_type:
            target_content = _replace_frontmatter_type(target_content, move_type)
        if old_slug != new_slug:
            target_content, self_cnt = _rewrite_wikilinks_in_text(target_content, old_slug, new_slug)
            target_content, self_ccnt = _rewrite_companion_canvas_links(target_content)
            if self_cnt + self_ccnt:
                rewritten_files.append({"file": new_rel, "replacements": self_cnt + self_ccnt})

        if not args.dry_run:
            atomic_write_text(new_path, target_content)
            old_path.unlink()

        if has_companion_canvas and old_slug != new_slug:
            companion_canvas_renamed = {
                "from": f"wiki/outputs/{old_slug}.canvas",
                "to": f"wiki/outputs/{new_slug}.canvas",
            }
            if not args.dry_run:
                os.replace(companion_old_canvas, companion_new_canvas)

        if old_slug != new_slug:
            wiki_dir = root / "wiki"
            for md_file in sorted(wiki_dir.rglob("*.md")):
                rel = md_file.relative_to(root).as_posix()
                if rel in {old_rel, new_rel, "wiki/index.md"}:
                    continue
                orig = md_file.read_text(encoding="utf-8")
                updated, n1 = _rewrite_wikilinks_in_text(orig, old_slug, new_slug)
                updated, n2 = _rewrite_companion_canvas_links(updated)
                if n1 + n2 > 0:
                    rewritten_files.append({"file": rel, "replacements": n1 + n2})
                    if not args.dry_run:
                        atomic_write_text(md_file, updated)

    # Always synchronize wiki/outputs/*.canvas file nodes and text wikilinks
    outputs_dir = root / "wiki" / "outputs"
    if outputs_dir.is_dir():
        for canvas_file in sorted(outputs_dir.glob("*.canvas")):
            if not canvas_file.is_file():
                continue
            n_canvas = _rewrite_canvas_references(
                canvas_file, old_rel, new_rel, old_slug, new_slug, args.dry_run
            )
            if n_canvas > 0:
                rewritten_files.append(
                    {"file": canvas_file.relative_to(root).as_posix(), "replacements": n_canvas}
                )

    if not args.dry_run:
        compiled, _ = compile_index(root)
        atomic_write_text(root / "wiki" / "index.md", compiled)

    payload: dict[str, Any] = {
        "status": "dry_run" if args.dry_run else "renamed",
        "from": old_rel,
        "to": new_rel,
        "used_obsidian_cli": used_obsidian,
        "rewritten_files": rewritten_files,
    }
    if companion_canvas_renamed is not None:
        payload["companion_canvas_renamed"] = companion_canvas_renamed
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        verb = "Would rename" if args.dry_run else "Renamed"
        print(f"{verb}: {old_rel} -> {new_rel}")
        if used_obsidian:
            print("Executed via online obsidian-cli.")
        else:
            print(f"Rewrote wikilinks in {len(rewritten_files)} file(s) and updated wiki/index.md.")
    return 0


def cmd_export_template(args: argparse.Namespace, root: Path) -> int:
    target = Path(args.target).expanduser().resolve()
    if target.exists():
        if any(target.iterdir()) and not args.force:
            print(
                f"Error: target directory is not empty: {target} (use --force to overwrite)",
                file=sys.stderr,
            )
            return 1
        if args.force:
            shutil.rmtree(target)
    target.mkdir(parents=True, exist_ok=True)

    # 1. Copy Engine Layer files
    for single_file in ("AGENTS.md", "README.md", "MANUAL.md", ".gitignore"):
        src = root / single_file
        if src.is_file():
            shutil.copy2(src, target / single_file)

    # Relative symlink CLAUDE.md -> AGENTS.md
    os.symlink("AGENTS.md", target / "CLAUDE.md")

    # .obsidian whitelisted safe config
    obs_dst = target / ".obsidian"
    obs_dst.mkdir(parents=True, exist_ok=True)
    for safe_cfg in ("app.json", "appearance.json", "core-plugins.json", "community-plugins.json", "hotkeys.json"):
        src = root / ".obsidian" / safe_cfg
        if src.is_file():
            shutil.copy2(src, obs_dst / safe_cfg)

    # .agents/ (copy skills, reset registered_domains to [] for clean general template)
    if (root / ".agents" / "skills").is_dir():
        shutil.copytree(root / ".agents" / "skills", target / ".agents" / "skills")
    cfg = load_config(root)
    cfg["registered_domains"] = []
    atomic_write_text(target / ".agents" / "wiki-config.json", json.dumps(cfg, indent=2) + "\n")

    # .claude/skills relative symlink to ../.agents/skills (SSOT)
    (target / ".claude").mkdir(parents=True, exist_ok=True)
    os.symlink("../.agents/skills", target / ".claude" / "skills")

    # _templates/, views/, scripts/, tests/
    for folder in ("_templates", "views", "scripts", "tests"):
        src_dir = root / folder
        if src_dir.is_dir():
            shutil.copytree(
                src_dir,
                target / folder,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
            )

    # 2. Initialize clean Data Layer (zero personal data)
    for rel in (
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
        d = target / rel
        d.mkdir(parents=True, exist_ok=True)
        (d / ".gitkeep").write_text("", encoding="utf-8")

    today_ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    atomic_write_text(
        target / "wiki" / "overview.md",
        "# 知识库全景概览 (Wiki Overview)\n\n"
        "> [!info] 维护说明\n"
        "> 低频演进的全库宏观地图，随新领域或 MOC 涌现更新。\n\n"
        "## 导航入口\n\n"
        "- [[index|全局目录 (Index)]]\n"
        "- [[hot|热记忆缓存 (Hot Context)]]\n"
        "- [[log|操作日志 (Log)]]\n\n"
        "## 可视化仪表盘 (Obsidian Bases)\n\n"
        "- [[views/all-pages.base|全库知识总览 (All Pages)]]\n"
        "- [[views/review-queue.base|待审与冲突队列 (Review & Disputed)]]\n"
        "- [[views/domains.base|领域切片与 MOC 枢纽 (Domains & Hubs)]]\n"
        "- [[views/sources.base|原始文献溯源台账 (Sources Ledger)]]\n",
    )
    atomic_write_text(
        target / "wiki" / "hot.md",
        "# 热记忆缓存 (Hot Context)\n\n"
        "> 每次写操作后滚动覆写，硬性上限 ≤500 词且 ≤80 行。\n\n"
        "## 近期活跃线程 (Active Threads)\n"
        "- 空白通用框架初始化完成，等待投入首批原始资料。\n",
    )
    atomic_write_text(
        target / "wiki" / "log.md",
        "# 操作审计日志 (Wiki Log)\n\n"
        "> 只追加时间线记录，请通过 `python3 scripts/wiki.py log` 追加新条目。\n\n"
        f"## [{today_ts}] maintain | 初始化通用空白知识库模板\n"
        "- 由 `scripts/wiki.py export-template` 导出生成。\n",
    )

    compiled, _ = compile_index(target)
    atomic_write_text(target / "wiki" / "index.md", compiled)

    # Self-verify exported template via lint
    report = run_lint(target)
    if report.errors:
        for e in report.errors:
            print(f"[ERROR] {e.code} ({e.path}): {e.message}", file=sys.stderr)
        return 1

    print(f"Exported clean template successfully to: {target}")
    return 0


PRE_COMMIT_HOOK_SCRIPT = """#!/usr/bin/env bash
# Auto-installed by scripts/wiki.py install-hooks
set -euo pipefail

REPO_ROOT="$(git rev-parse --show-toplevel)"
cd "$REPO_ROOT"

# 1. Block sensitive/volatile Obsidian & Claudian files
STAGED_FILES="$(git diff --cached --name-only)"
SENSITIVE_RE='^(\\.obsidian/(plugins/|workspace.*\\.json$)|\\.claudian/|\\.claude/(settings\\.local\\.json$|sessions/))'
if echo "$STAGED_FILES" | grep -E "$SENSITIVE_RE" >/dev/null 2>&1; then
  echo "[pre-commit] ERROR: Refusing to commit sensitive/volatile .obsidian or .claudian files:" >&2
  echo "$STAGED_FILES" | grep -E "$SENSITIVE_RE" >&2
  exit 1
fi

# 2. Enforce immutability of already-committed raw/sources/* files
if [ "${WIKI_ALLOW_RAW_EDIT:-0}" != "1" ]; then
  RAW_MUTATIONS="$(git diff --cached --name-status --diff-filter=MDR -- raw/sources/ | grep -v '\\.gitkeep$' || true)"
  if [ -n "$RAW_MUTATIONS" ]; then
    echo "[pre-commit] ERROR: Refusing to modify/delete/rename immutable files under raw/sources/:" >&2
    echo "$RAW_MUTATIONS" >&2
    echo "Set WIKI_ALLOW_RAW_EDIT=1 ONLY if intentional human archive maintenance is required." >&2
    exit 1
  fi
fi

# 3. Run deterministic wiki structural lint
python3 scripts/wiki.py lint
"""


def cmd_install_hooks(args: argparse.Namespace, root: Path) -> int:
    git_dir = root / ".git"
    if not git_dir.is_dir():
        print(f"Error: not a git repository (missing .git/): {root}", file=sys.stderr)
        return 2
    hooks_dir = git_dir / "hooks"
    hooks_dir.mkdir(parents=True, exist_ok=True)
    hook_path = hooks_dir / "pre-commit"
    if hook_path.exists() and not args.force:
        existing = hook_path.read_text(encoding="utf-8", errors="replace")
        if "scripts/wiki.py install-hooks" not in existing:
            print(
                f"Error: custom pre-commit hook already exists at {hook_path} (use --force to overwrite).",
                file=sys.stderr,
            )
            return 1
    atomic_write_text(hook_path, PRE_COMMIT_HOOK_SCRIPT)
    hook_path.chmod(hook_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    print(f"Installed executable Git pre-commit hook at: {hook_path}")
    return 0


def cmd_status(args: argparse.Namespace, root: Path) -> int:
    config = load_config(root)
    registered_domains = set(config["registered_domains"])
    moc_threshold = config["limits"]["moc_cluster_threshold"]

    inbox_dir = root / "raw" / "inbox"
    inbox_files = (
        sorted(
            p.relative_to(root).as_posix()
            for p in inbox_dir.rglob("*")
            if p.is_file() and not p.name.startswith(".")
        )
        if inbox_dir.is_dir()
        else []
    )

    pages, parse_issues = load_wiki_pages(root)
    counts: dict[str, int] = {k: 0 for k in TYPE_TO_DIR.keys()}
    compiled_raw_hashes: set[str] = set()
    compiled_raw_paths: set[str] = set()
    review_needed: list[str] = []
    disputed: list[str] = []
    domain_counts: dict[str, int] = {}
    moc_domains: set[str] = set()

    for p in pages:
        t = str(p.frontmatter.get("type", ""))
        if t in counts:
            counts[t] += 1
        if t == "source":
            if isinstance(p.frontmatter.get("raw_sha256"), str):
                compiled_raw_hashes.add(p.frontmatter["raw_sha256"])
            if isinstance(p.frontmatter.get("raw_path"), str):
                compiled_raw_paths.add(p.frontmatter["raw_path"])
        if p.frontmatter.get("review_needed") is True:
            review_needed.append(p.rel_path)
        if p.frontmatter.get("status") == "disputed":
            disputed.append(p.rel_path)
        domains = p.frontmatter.get("domains", [])
        if isinstance(domains, list):
            for d in domains:
                if isinstance(d, str):
                    if t == "moc":
                        moc_domains.add(d)
                    elif t in SOURCE_REQUIRED_TYPES:
                        domain_counts[d] = domain_counts.get(d, 0) + 1

    raw_sources_dir = root / "raw" / "sources"
    uncompiled_raw: list[dict[str, str]] = []
    if raw_sources_dir.is_dir():
        for rf in sorted(raw_sources_dir.iterdir()):
            if not rf.is_file() or rf.name.startswith("."):
                continue
            rel = rf.relative_to(root).as_posix()
            sha = compute_sha256_file(rf)
            if sha not in compiled_raw_hashes and rel not in compiled_raw_paths:
                uncompiled_raw.append({"raw_path": rel, "raw_sha256": sha})

    moc_candidates = sorted(
        d for d, cnt in domain_counts.items() if cnt >= moc_threshold and d not in moc_domains
    )
    unregistered = sorted(d for d in domain_counts.keys() if d not in registered_domains)

    outputs_dir = root / "wiki" / "outputs"
    canvas_outputs = (
        sorted(p.relative_to(root).as_posix() for p in outputs_dir.glob("*.canvas") if p.is_file())
        if outputs_dir.is_dir()
        else []
    )

    data = {
        "inbox_pending": inbox_files,
        "raw_uncompiled": uncompiled_raw,
        "page_counts": counts,
        "total_pages": len(pages),
        "canvas_outputs": canvas_outputs,
        "review_needed": review_needed,
        "disputed": disputed,
        "domain_cluster_counts": domain_counts,
        "moc_candidates": moc_candidates,
        "unregistered_domains": unregistered,
        "parse_errors": [i.to_dict() for i in parse_issues],
    }

    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0

    print("=== LLM Wiki Status ===")
    print(f"Inbox pending ({len(inbox_files)}): {', '.join(inbox_files) if inbox_files else 'none'}")
    print(
        f"Sealed raw/sources pending compile ({len(uncompiled_raw)}): "
        f"{', '.join(x['raw_path'] for x in uncompiled_raw) if uncompiled_raw else 'none'}"
    )
    print(
        f"Wiki pages ({len(pages)} total): "
        + ", ".join(f"{k}={counts[k]}" for k in ("moc", "synthesis", "concept", "entity", "source", "output"))
    )
    print(f"Review needed ({len(review_needed)}): {', '.join(review_needed) if review_needed else 'none'}")
    print(f"Disputed ({len(disputed)}): {', '.join(disputed) if disputed else 'none'}")
    if moc_candidates:
        print(f"MOC candidates (>={moc_threshold} pages, no MOC yet): {', '.join(moc_candidates)}")
    if unregistered:
        print(f"Unregistered domains: {', '.join(unregistered)}")
    return 0


def cmd_index(args: argparse.Namespace, root: Path) -> int:
    compiled, parse_issues = compile_index(root)
    if parse_issues:
        for issue in parse_issues:
            print(f"[{issue.severity}] {issue.code} ({issue.path}): {issue.message}", file=sys.stderr)
        return 1

    index_path = root / "wiki" / "index.md"
    if args.check:
        if not index_path.is_file():
            print("wiki/index.md does not exist.", file=sys.stderr)
            return 1
        actual = index_path.read_text(encoding="utf-8").replace("\r\n", "\n")
        if actual != compiled:
            print("wiki/index.md is out of sync.", file=sys.stderr)
            return 1
        print("wiki/index.md is up to date.")
        return 0

    atomic_write_text(index_path, compiled)
    print(f"Compiled {index_path.relative_to(root).as_posix()} successfully.")
    return 0


def cmd_log(args: argparse.Namespace, root: Path) -> int:
    op = args.op.strip()
    if op not in VALID_LOG_OPS:
        print(f"Error: op must be one of {VALID_LOG_OPS}", file=sys.stderr)
        return 2
    title = args.title.strip()
    if not title:
        print("Error: title cannot be empty", file=sys.stderr)
        return 2

    ts = args.timestamp or dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    heading = f"## [{ts}] {op} | {title}"
    if not LOG_HEADING_RE.match(heading):
        print(f"Error: invalid timestamp format (expected YYYY-MM-DD HH:MM): {ts}", file=sys.stderr)
        return 2

    entry_lines = [heading]
    if args.summary:
        entry_lines.append(f"- 摘要：{args.summary.strip()}")
    if args.files:
        formatted_files = ", ".join(f"`{f}`" for f in args.files)
        entry_lines.append(f"- 涉及文件：{formatted_files}")
    entry_block = "\n".join(entry_lines) + "\n"

    log_path = root / "wiki" / "log.md"
    if log_path.is_file():
        existing = log_path.read_text(encoding="utf-8").replace("\r\n", "\n").rstrip("\n")
        updated = f"{existing}\n\n{entry_block}"
    else:
        header = (
            "# 操作审计日志 (Wiki Log)\n\n"
            "> 只追加（Append-Only）时间线记录，请通过 `python3 scripts/wiki.py log` 追加新条目。\n\n"
        )
        updated = header + entry_block

    atomic_write_text(log_path, updated)
    print(f"Appended log entry: {heading}")
    return 0


def cmd_list(args: argparse.Namespace, root: Path) -> int:
    pages, parse_issues = load_wiki_pages(root)
    if parse_issues:
        for issue in parse_issues:
            print(f"[{issue.severity}] {issue.code} ({issue.path}): {issue.message}", file=sys.stderr)
        return 1

    type_rank = {t: idx for idx, (t, _, _) in enumerate(INDEX_SECTIONS)}
    matched: list[WikiPage] = []
    for p in pages:
        fm = p.frontmatter
        ptype = str(fm.get("type", ""))
        pdomains = fm.get("domains", []) if isinstance(fm.get("domains"), list) else []
        pstatus = str(fm.get("status", ""))
        preview = fm.get("review_needed") is True

        if args.type and ptype != args.type:
            continue
        if args.domain and args.domain not in pdomains:
            continue
        if args.status and pstatus != args.status:
            continue
        if args.review_needed and not preview:
            continue
        matched.append(p)

    matched.sort(key=lambda p: (type_rank.get(str(p.frontmatter.get("type", "")), 99), p.stem))

    items: list[dict[str, Any]] = []
    for p in matched:
        fm = p.frontmatter
        entry: dict[str, Any] = {
            "slug": p.stem,
            "file": p.rel_path,
            "type": str(fm.get("type", "")),
            "title": str(fm.get("title", p.stem)),
            "domains": fm.get("domains", []) if isinstance(fm.get("domains"), list) else [],
            "status": str(fm.get("status", "")),
            "review_needed": bool(fm.get("review_needed") is True),
            "updated": str(fm.get("updated", "")),
        }
        if not args.compact:
            entry["summary"] = str(fm.get("summary", ""))
        items.append(entry)

    if args.json:
        payload = {
            "total_matched": len(items),
            "total_vault_pages": len(pages),
            "compact": bool(args.compact),
            "items": items,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print(f"Wiki pages matched: {len(items)} / {len(pages)}")
    for it in items:
        dom_str = ",".join(str(d) for d in it["domains"])
        flag = " ⚑" if it["review_needed"] else ""
        base_line = f"- [{it['type']}] {it['slug']} | {it['title']} | domains={dom_str} | status={it['status']}{flag}"
        if args.compact:
            print(base_line)
        else:
            print(f"{base_line} — {it.get('summary', '')}")
    return 0


def _find_qmd_bin() -> str | None:
    found = shutil.which("qmd")
    if found:
        return found
    home = Path.home()
    candidates = [
        Path("/opt/homebrew/bin/qmd"),
        Path("/usr/local/bin/qmd"),
    ]
    nvm_dir = home / ".nvm" / "versions" / "node"
    if nvm_dir.is_dir():
        for ver in sorted(nvm_dir.iterdir(), reverse=True):
            candidates.append(ver / "bin" / "qmd")
    for cand in candidates:
        if cand.is_file() and os.access(cand, os.X_OK):
            return str(cand)
    return None


def _tokenize_bilingual_query(query: str) -> list[str]:
    """Extract lowercase ASCII tokens and CJK phrases/bigrams for zero-dep fallback search."""
    tokens: list[str] = []
    for m in re.finditer(r"[A-Za-z0-9_-]+|[\u4e00-\u9fff]+", query):
        part = m.group(0).lower()
        if re.match(r"^[a-z0-9_-]+$", part):
            if len(part) >= 2:
                tokens.append(part)
        else:
            tokens.append(part)
            if len(part) >= 2:
                for i in range(len(part) - 1):
                    tokens.append(part[i : i + 2])
    # Deduplicate preserving order
    seen: set[str] = set()
    out: list[str] = []
    for t in tokens:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out


def _extract_best_snippet(
    body: str,
    summary: str,
    term_idfs: dict[str, float],
    max_chars: int = 160,
) -> str:
    """Extract the highest-IDF matching prose snippet from body, falling back to summary."""
    clean_body = strip_non_prose(body)
    best_line = ""
    best_line_score = 0.0
    best_first_pos = -1

    for raw_ln in clean_body.splitlines():
        ln = raw_ln.strip()
        if not ln or re.match(r"^\|?\s*:?-{3,}:?\s*\|", ln):
            continue
        ln_l = ln.lower()
        ln_score = 0.0
        first_pos = -1
        for term, idf in term_idfs.items():
            pos = ln_l.find(term)
            if pos != -1:
                ln_score += idf * (1.4 if len(term) >= 3 else 1.0)
                if first_pos == -1 or pos < first_pos:
                    first_pos = pos
        if ln_score > best_line_score:
            best_line_score = ln_score
            best_line = re.sub(r"\s+", " ", ln)
            best_first_pos = first_pos

    if not best_line:
        return summary or re.sub(r"\s+", " ", clean_body).strip()[:max_chars]

    if len(best_line) <= max_chars:
        return best_line
    start = max(0, best_first_pos - max_chars // 3)
    end = min(len(best_line), start + max_chars)
    if end - start < max_chars:
        start = max(0, end - max_chars)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(best_line) else ""
    return f"{prefix}{best_line[start:end].strip()}{suffix}"


def _fallback_search(root: Path, query: str, limit: int) -> list[dict[str, Any]]:
    """Zero-dependency bilingual Okapi BM25F search with contextual snippet extraction."""
    terms = _tokenize_bilingual_query(query)
    if not terms:
        return []

    pages, _ = load_wiki_pages(root)
    if not pages:
        return []

    n_docs = len(pages)
    doc_records: list[dict[str, Any]] = []
    df_counts: dict[str, int] = {t: 0 for t in terms}

    for page in pages:
        fm = page.frontmatter
        title = str(fm.get("title", page.stem))
        aliases_list = fm.get("aliases", [])
        aliases_str = " ".join(str(a) for a in aliases_list) if isinstance(aliases_list, list) else ""
        domains_list = fm.get("domains", [])
        tags_list = fm.get("tags", [])
        domains_str = " ".join(
            [str(d) for d in (domains_list if isinstance(domains_list, list) else [])]
            + [str(t) for t in (tags_list if isinstance(tags_list, list) else [])]
        )
        summary = str(fm.get("summary", ""))
        body = page.body

        title_l = f"{title} {page.stem}".lower()
        aliases_l = aliases_str.lower()
        domains_l = domains_str.lower()
        summary_l = summary.lower()
        body_l = body.lower()

        dl = max(1, _count_bilingual_words(f"{title} {aliases_str} {summary} {body}"))
        term_tf: dict[str, float] = {}
        for term in terms:
            tf_w = 0.0
            if term in title_l:
                tf_w += 5.0
            if term in aliases_l:
                tf_w += 4.0
            if term in domains_l:
                tf_w += 3.0
            if term in summary_l:
                tf_w += 2.5
            body_hits = body_l.count(term)
            if body_hits:
                tf_w += float(body_hits) * 1.0
            if tf_w > 0.0:
                term_tf[term] = tf_w
                df_counts[term] += 1

        doc_records.append(
            {
                "page": page,
                "title": title,
                "summary": summary,
                "body": body,
                "dl": dl,
                "term_tf": term_tf,
            }
        )

    avgdl = max(1.0, sum(r["dl"] for r in doc_records) / n_docs)
    # Lucene-style strictly positive smoothed BM25 IDF: ln(1 + (N - df + 0.5) / (df + 0.5))
    term_idfs: dict[str, float] = {}
    for term, df in df_counts.items():
        if df > 0:
            term_idfs[term] = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))

    if not term_idfs:
        return []

    k1 = 1.5
    b = 0.75
    scored: list[dict[str, Any]] = []

    for rec in doc_records:
        term_tf = rec["term_tf"]
        if not term_tf:
            continue
        dl_norm = 1.0 - b + b * (rec["dl"] / avgdl)
        score = 0.0
        matched_idfs: dict[str, float] = {}
        for term, tf_w in term_tf.items():
            idf = term_idfs.get(term, 0.0)
            if idf <= 0.0:
                continue
            matched_idfs[term] = idf
            # Boost multi-character exact CJK phrases / full ASCII words over 2-char CJK bigrams
            is_ascii = bool(re.match(r"^[a-z0-9_-]+$", term))
            q_boost = 1.35 if (len(term) >= 3 and not is_ascii) else (1.15 if is_ascii else 1.0)
            tf_sat = (tf_w * (k1 + 1.0)) / (tf_w + k1 * dl_norm)
            score += q_boost * idf * tf_sat

        if score > 0.0:
            page = rec["page"]
            snippet = _extract_best_snippet(rec["body"], rec["summary"], matched_idfs)
            scored.append(
                {
                    "file": page.rel_path,
                    "stem": page.stem,
                    "title": rec["title"],
                    "type": str(page.frontmatter.get("type", "")),
                    "score": round(score, 3),
                    "snippet": snippet,
                }
            )

    scored.sort(key=lambda item: (-item["score"], item["file"]))
    return scored[:limit]


def _run_qmd_search(
    root: Path,
    qmd_bin: str,
    query: str,
    collection: str,
    mode: str,
    limit: int,
) -> list[dict[str, Any]]:
    subcmd_map = {"bm25": "search", "vsearch": "vsearch", "hybrid": "query"}
    subcmd = subcmd_map[mode]
    proc = subprocess.run(
        [qmd_bin, subcmd, query, "-c", collection, "-n", str(limit), "--format", "json", "--full-path"],
        cwd=str(root),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise WikiError(proc.stderr.strip() or proc.stdout.strip() or f"qmd exited {proc.returncode}")
    raw_out = proc.stdout.strip()
    if not raw_out:
        return []
    parsed = json.loads(raw_out)
    if not isinstance(parsed, list):
        raise WikiError("Unexpected non-list JSON output from qmd.")
    return parsed


def cmd_search(args: argparse.Namespace, root: Path) -> int:
    config = load_config(root)
    search_cfg = config.get("search", {})
    collection = args.collection or search_cfg.get("qmd_collection", "llm-wiki")
    default_mode = search_cfg.get("qmd_default_mode", "bm25")
    requested_mode = args.mode
    limit = max(1, args.limit)

    engine = "fallback"
    used_mode = "fallback"
    fallback_reason = ""
    results: list[dict[str, Any]] = []

    if requested_mode != "fallback":
        qmd_bin = _find_qmd_bin()
        effective_mode = default_mode if requested_mode == "auto" else requested_mode
        if qmd_bin and ((root / ".qmd").is_dir() or requested_mode != "auto"):
            try:
                results = _run_qmd_search(root, qmd_bin, args.query, collection, effective_mode, limit)
                engine = "qmd"
                used_mode = effective_mode
            except (WikiError, json.JSONDecodeError, OSError) as exc:
                if requested_mode != "auto":
                    print(f"Error: qmd {effective_mode} search failed: {exc}", file=sys.stderr)
                    return 1
                fallback_reason = str(exc)
        else:
            if requested_mode != "auto":
                print(
                    "Error: qmd CLI not found or project index not initialized. "
                    "Install via 'npm install -g @tobilu/qmd' and run 'python3 scripts/wiki.py search-setup'.",
                    file=sys.stderr,
                )
                return 2
            fallback_reason = "qmd not installed or .qmd/ not initialized"

    if engine == "fallback":
        results = _fallback_search(root, args.query, limit)

    payload: dict[str, Any] = {
        "query": args.query,
        "engine": engine,
        "mode": used_mode,
        "collection": collection,
        "count": len(results),
        "results": results,
    }
    if fallback_reason:
        payload["fallback_reason"] = fallback_reason

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"Search ({engine}/{used_mode}) for {args.query!r}: {len(results)} result(s)")
        for idx, item in enumerate(results, start=1):
            title = item.get("title") or item.get("file", "")
            path_str = item.get("file", "")
            score = item.get("score", "")
            print(f"{idx}. [{score}] {title} ({path_str})")
    return 0


QMD_COLLECTION_MASK = "*/*.md"


def cmd_search_setup(args: argparse.Namespace, root: Path) -> int:
    qmd_bin = _find_qmd_bin()
    if not qmd_bin:
        print(
            "Error: qmd CLI not found. Install it via: npm install -g @tobilu/qmd",
            file=sys.stderr,
        )
        return 2
    config = load_config(root)
    collection = args.collection or config.get("search", {}).get("qmd_collection", "llm-wiki")

    qmd_dir = root / ".qmd"
    if not qmd_dir.is_dir():
        proc = subprocess.run([qmd_bin, "init"], cwd=str(root), capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            print(proc.stderr or proc.stdout, file=sys.stderr)
            return 1

    # Upgrade legacy '**/*.md' collection mask in-place so root system files are excluded
    collection_present = False
    for cfg_name in ("index.yml", "index.yaml"):
        cfg_file = qmd_dir / cfg_name
        if cfg_file.is_file():
            cfg_txt = cfg_file.read_text(encoding="utf-8", errors="replace")
            if f"{collection}:" in cfg_txt:
                collection_present = True
            if "**/*.md" in cfg_txt:
                atomic_write_text(cfg_file, cfg_txt.replace('"**/*.md"', f'"{QMD_COLLECTION_MASK}"').replace("'**/*.md'", f'"{QMD_COLLECTION_MASK}"'))
            break

    # Add collection restricted to wiki/<subdir>/*.md if not yet registered
    if not collection_present:
        p_add = subprocess.run(
            [qmd_bin, "collection", "add", (root / "wiki").as_posix(), "--name", collection, "--mask", QMD_COLLECTION_MASK],
            cwd=str(root),
            capture_output=True,
            text=True,
            check=False,
        )
        cfg_after = next((qmd_dir / n for n in ("index.yml", "index.yaml") if (qmd_dir / n).is_file()), None)
        wrote_collection = bool(cfg_after and f"{collection}:" in cfg_after.read_text(encoding="utf-8", errors="replace"))
        if p_add.returncode != 0 and "already exists" not in (p_add.stderr + p_add.stdout) and not wrote_collection:
            print(p_add.stderr or p_add.stdout, file=sys.stderr)
            return 1

    subprocess.run(
        [qmd_bin, "context", "add", f"qmd://{collection}", "Compiled bilingual personal LLM Wiki knowledge base"],
        cwd=str(root),
        capture_output=True,
        text=True,
        check=False,
    )

    p_upd = subprocess.run([qmd_bin, "update"], cwd=str(root), capture_output=True, text=True, check=False)
    if p_upd.returncode != 0:
        print(p_upd.stderr or p_upd.stdout, file=sys.stderr)
        return 1
    print(p_upd.stdout.strip())

    subprocess.run([qmd_bin, "cleanup"], cwd=str(root), capture_output=True, text=True, check=False)

    if args.embed:
        p_emb = subprocess.run(
            [qmd_bin, "embed", "-c", collection],
            cwd=str(root),
            capture_output=True,
            text=True,
            check=False,
        )
        if p_emb.returncode != 0:
            print(p_emb.stderr or p_emb.stdout, file=sys.stderr)
            return 1
        print(p_emb.stdout.strip())

    print(f"QMD search ready for collection '{collection}' (mask: {QMD_COLLECTION_MASK}) at {qmd_dir.as_posix()}.")
    return 0


def _qmd_has_vector_embeddings(qmd_dir: Path) -> bool:
    """Detect via read-only SQLite probe whether local vector embeddings have been activated."""
    db_path = qmd_dir / "index.sqlite"
    if not db_path.is_file():
        return False
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
        row = conn.execute("SELECT 1 FROM content_vectors LIMIT 1").fetchone()
        return row is not None
    except sqlite3.Error:
        return False
    finally:
        if conn is not None:
            conn.close()


def cmd_search_sync(args: argparse.Namespace, root: Path) -> int:
    qmd_bin = _find_qmd_bin()
    if not qmd_bin:
        if getattr(args, "if_enabled", False):
            print("Skipped qmd sync (qmd CLI not installed).")
            return 0
        print("Error: qmd CLI not found. Install via: npm install -g @tobilu/qmd", file=sys.stderr)
        return 2
    qmd_dir = root / ".qmd"
    if not qmd_dir.is_dir():
        if getattr(args, "if_enabled", False):
            print("Skipped qmd sync (.qmd/ not initialized).")
            return 0
        print("Error: project-local .qmd/ not initialized. Run 'python3 scripts/wiki.py search-setup'.", file=sys.stderr)
        return 2

    p_upd = subprocess.run([qmd_bin, "update"], cwd=str(root), capture_output=True, text=True, check=False)
    if p_upd.returncode != 0:
        print(p_upd.stderr or p_upd.stdout, file=sys.stderr)
        return 1
    print(p_upd.stdout.strip())

    auto_vectors = _qmd_has_vector_embeddings(qmd_dir)
    if args.embed or auto_vectors:
        config = load_config(root)
        collection = config.get("search", {}).get("qmd_collection", "llm-wiki")
        p_emb = subprocess.run(
            [qmd_bin, "embed", "-c", collection],
            cwd=str(root),
            capture_output=True,
            text=True,
            check=False,
        )
        if p_emb.returncode != 0:
            if args.embed:
                print(p_emb.stderr or p_emb.stdout, file=sys.stderr)
                return 1
            print(
                f"[WARN] Incremental qmd embed skipped/failed: {(p_emb.stderr or p_emb.stdout).strip()}",
                file=sys.stderr,
            )
        else:
            print(p_emb.stdout.strip())
    return 0


def cmd_lint(args: argparse.Namespace, root: Path) -> int:
    report = run_lint(root)
    if args.json:
        payload = {
            "ok": len(report.errors) == 0,
            "error_count": len(report.errors),
            "warning_count": len(report.warnings),
            "errors": [e.to_dict() for e in report.errors],
            "warnings": [w.to_dict() for w in report.warnings],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for e in report.errors:
            print(f"[ERROR] {e.code} ({e.path}): {e.message}")
        for w in report.warnings:
            print(f"[WARN]  {w.code} ({w.path}): {w.message}")
        print(
            f"Lint finished: {len(report.errors)} error(s), {len(report.warnings)} warning(s)."
        )
    return 0 if not report.errors else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wiki.py",
        description="Deterministic CLI engine for the LLM Wiki personal knowledge base.",
    )
    parser.add_argument(
        "--root",
        default=None,
        help="Path to wiki repository root (default: parent of scripts/).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="Show inbox, uncompiled raw sources, and wiki metrics.")
    p_status.add_argument("--json", action="store_true", help="Output JSON.")

    p_list = sub.add_parser(
        "list",
        help="List wiki pages filtered by type, domain, status, or review flag (supports --compact).",
    )
    p_list.add_argument("--type", default=None, choices=sorted(TYPE_TO_DIR.keys()), help="Filter by page type.")
    p_list.add_argument("--domain", default=None, help="Filter by registered/active domain.")
    p_list.add_argument("--status", default=None, choices=sorted(VALID_STATUSES), help="Filter by page status.")
    p_list.add_argument("--review-needed", action="store_true", help="Only pages with review_needed=true.")
    p_list.add_argument("--compact", action="store_true", help="Omit 120-char summary for low-token catalog scans.")
    p_list.add_argument("--json", action="store_true", help="Output JSON.")

    p_intake = sub.add_parser(
        "intake",
        help="Normalize, localize local/remote images, hash, and seal a local file or URL into raw/sources/.",
    )
    p_intake.add_argument("source", help="Path to local file (e.g. raw/inbox/...) OR an http(s):// URL.")
    p_intake.add_argument(
        "--slug",
        default=None,
        help="Canonical English kebab-case slug (required for local files; auto-derived if omitted for URLs).",
    )
    p_intake.add_argument("--date", default=None, help="Date prefix YYYY-MM-DD (default: today).")
    p_intake.add_argument(
        "--no-download-images",
        action="store_true",
        help="Skip downloading remote http(s) images during markdown intake.",
    )
    p_intake.add_argument("--dry-run", action="store_true", help="Preview without modifying disk.")
    p_intake.add_argument("--json", action="store_true", help="Output JSON.")

    p_index = sub.add_parser("index", help="Deterministically compile wiki/index.md from frontmatters.")
    p_index.add_argument("--check", action="store_true", help="Exit 1 if wiki/index.md is out of sync.")

    p_log = sub.add_parser("log", help="Append a formatted entry to wiki/log.md.")
    p_log.add_argument("op", choices=VALID_LOG_OPS, help="Operation type.")
    p_log.add_argument("title", help="Short entry title.")
    p_log.add_argument("--summary", default="", help="Optional summary bullet.")
    p_log.add_argument("--files", nargs="*", default=[], help="List of touched file paths.")
    p_log.add_argument("--timestamp", default=None, help="Override timestamp (YYYY-MM-DD HH:MM).")

    p_lint = sub.add_parser("lint", help="Run deep deterministic structural & link checks.")
    p_lint.add_argument("--json", action="store_true", help="Output JSON.")

    p_rename = sub.add_parser(
        "rename",
        help="Safely rename or re-categorize a wiki page and rewrite all vault wikilinks.",
    )
    p_rename.add_argument("old_slug", help="Existing page stem (without .md).")
    p_rename.add_argument("new_slug", help="New English kebab-case stem (without .md).")
    p_rename.add_argument(
        "--move-type",
        default=None,
        choices=sorted(TYPE_TO_DIR.keys()),
        help="Optionally change page type and move it to the corresponding wiki/ subdirectory.",
    )
    p_rename.add_argument(
        "--prefer-obsidian",
        action="store_true",
        help="Attempt online 'obsidian rename' first before offline Python rewrite fallback.",
    )
    p_rename.add_argument("--dry-run", action="store_true", help="Preview without modifying disk.")
    p_rename.add_argument("--json", action="store_true", help="Output JSON.")

    p_export = sub.add_parser(
        "export-template",
        help="Export a clean, zero-data reusable framework template to target_dir.",
    )
    p_export.add_argument("target", help="Destination directory for the exported blank template.")
    p_export.add_argument("--force", action="store_true", help="Overwrite non-empty target directory.")

    p_hooks = sub.add_parser(
        "install-hooks",
        help="Install executable Git pre-commit guardrails in .git/hooks/pre-commit.",
    )
    p_hooks.add_argument("--force", action="store_true", help="Overwrite an existing custom hook.")

    p_search = sub.add_parser(
        "search",
        help="Search the wiki using Tier 2 local qmd (BM25/vector/hybrid) with automatic Tier 1 fallback.",
    )
    p_search.add_argument("query", help="Search query string.")
    p_search.add_argument(
        "--mode",
        default="auto",
        choices=("auto", "bm25", "vsearch", "hybrid", "fallback"),
        help="Search backend mode (default: auto).",
    )
    p_search.add_argument("-n", "--limit", type=int, default=8, help="Max results (default: 8).")
    p_search.add_argument("-c", "--collection", default=None, help="Override qmd collection name.")
    p_search.add_argument("--json", action="store_true", help="Output JSON.")

    p_search_setup = sub.add_parser(
        "search-setup",
        help="Initialize project-local .qmd/ index, register wiki/ collection, and run initial BM25 index.",
    )
    p_search_setup.add_argument("-c", "--collection", default=None, help="Collection name (default from config).")
    p_search_setup.add_argument("--embed", action="store_true", help="Also generate local GGUF vector embeddings.")

    p_search_sync = sub.add_parser(
        "search-sync",
        help="Refresh project-local .qmd/ BM25 index (and optionally vector embeddings).",
    )
    p_search_sync.add_argument("--embed", action="store_true", help="Also refresh vector embeddings.")
    p_search_sync.add_argument(
        "--if-enabled",
        action="store_true",
        help="Exit 0 quietly if .qmd/ is not initialized or qmd CLI is unavailable.",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2

    if args.root:
        root = Path(args.root).expanduser().resolve()
    else:
        root = Path(__file__).resolve().parent.parent

    if not root.is_dir():
        print(f"Error: repository root does not exist: {root}", file=sys.stderr)
        return 2

    dispatch = {
        "status": cmd_status,
        "list": cmd_list,
        "intake": cmd_intake,
        "index": cmd_index,
        "log": cmd_log,
        "lint": cmd_lint,
        "rename": cmd_rename,
        "export-template": cmd_export_template,
        "install-hooks": cmd_install_hooks,
        "search": cmd_search,
        "search-setup": cmd_search_setup,
        "search-sync": cmd_search_sync,
    }
    return dispatch[args.command](args, root)


if __name__ == "__main__":
    raise SystemExit(main())
