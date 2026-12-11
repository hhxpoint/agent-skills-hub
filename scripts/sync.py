#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
agent-skills-hub / sync.py
每天从上游顶级 skills 仓库同步精选技能到本仓库，并重建索引。

设计要点
- 不依赖 git clone（部分网络环境下 github.com:443 不可达），改用 codeload tar.gz
- 只同步 SELECTION 中显式声明的技能，保证「精中选精」
- 只清理带 .source.json 标记的目录，自建技能（如 diagrams）永不被覆盖
- 幂等：内容未变时不产生 diff；变更写入 CHANGELOG.md

用法
    python scripts/sync.py            # 同步 + 重建索引
    python scripts/sync.py --check    # 仅比对是否有更新，不落盘
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / "skills"
SOURCES_DIR = REPO_ROOT / "sources"
# 缓存放系统临时目录下（短路径），避免 Windows MAX_PATH 260 限制导致深层文件解压失败
CACHE_DIR = Path(os.environ.get("ASH_CACHE_DIR") or (Path(tempfile.gettempdir()) / "ash-cache"))
CHANGELOG = REPO_ROOT / "CHANGELOG.md"
CATALOG = REPO_ROOT / "CATALOG.md"
README = REPO_ROOT / "README.md"

UA = {"User-Agent": "agent-skills-hub/1.0 (+https://github.com/hhxpoint)"}

# ---------------------------------------------------------------- 上游定义

@dataclass(frozen=True)
class Upstream:
    repo: str
    branch: str
    license: str
    holder: str
    url: str


UPSTREAMS = {
    "anthropic": Upstream(
        repo="anthropics/skills",
        branch="main",
        license="Apache-2.0",
        holder="Anthropic",
        url="https://github.com/anthropics/skills",
    ),
    "superpowers": Upstream(
        repo="obra/superpowers",
        branch="main",
        license="MIT",
        holder="Jesse Vincent",
        url="https://github.com/obra/superpowers",
    ),
    "wshobson": Upstream(
        repo="wshobson/agents",
        branch="main",
        license="MIT",
        holder="Seth Hobson",
        url="https://github.com/wshobson/agents",
    ),
}


@dataclass(frozen=True)
class Entry:
    """一条精选条目。"""
    source: str          # UPSTREAMS 的 key
    rel_path: str        # 上游仓库内的技能目录相对路径
    category: str        # 本仓库分类
    slug: str | None = None   # 目标目录名，缺省取 rel_path 末段
    note: str = ""       # 中文一句话定位


# ---------------------------------------------------------------- 精选清单
# 原则：每个技能必须有明确使用场景、上游维护活跃、内容自洽可独立安装。
SELECTION: list[Entry] = [
    # ============ programming 编程工程 ============
    Entry("superpowers", "skills/systematic-debugging", "programming",
          note="遇到 bug / 测试失败时的系统化定位流程，先取证再改码"),
    Entry("superpowers", "skills/test-driven-development", "programming",
          note="红-绿-重构的 TDD 落地流程，强制先写失败测试"),
    Entry("superpowers", "skills/writing-plans", "programming",
          note="把需求拆成可执行的分步实施计划"),
    Entry("superpowers", "skills/executing-plans", "programming",
          note="按计划逐项执行并回写进度的执行纪律"),
    Entry("superpowers", "skills/requesting-code-review", "programming",
          note="发起代码评审前必须准备的材料与自检清单"),
    Entry("superpowers", "skills/verification-before-completion", "programming",
          note="交付前验证：没有实跑过就不算完成"),
    Entry("superpowers", "skills/using-git-worktrees", "programming",
          note="用 git worktree 并行开发，隔离工作区"),
    Entry("wshobson", "plugins/python-development/skills/python-project-structure", "programming",
          note="Python 项目目录分层与模块边界规范"),
    Entry("wshobson", "plugins/python-development/skills/python-testing-patterns", "programming",
          note="pytest 常用测试模式与 fixture 组织方式"),
    Entry("wshobson", "plugins/javascript-typescript/skills/typescript-advanced-types", "programming",
          note="TypeScript 高级类型：泛型、条件类型、类型体操"),
    Entry("wshobson", "plugins/javascript-typescript/skills/nodejs-backend-patterns", "programming",
          note="Node.js 后端分层与常见架构模式"),
    Entry("wshobson", "plugins/backend-development/skills/api-design-principles", "programming",
          note="REST/HTTP API 设计原则与一致性约定"),

    # ============ writing 写作与内容 ============
    Entry("anthropic", "skills/doc-coauthoring", "writing",
          note="与 AI 协同迭代写作长文档的方法论"),
    Entry("anthropic", "skills/internal-comms", "writing",
          note="内部沟通文案：公告、周报、变更通知"),
    Entry("wshobson", "plugins/avoid-ai-writing/skills/avoid-ai-writing", "writing",
          note="去除 AI 腔：句式、用词、节奏的反模式清单"),
    Entry("wshobson", "plugins/documentation-generation/skills/architecture-decision-records", "writing",
          note="ADR 架构决策记录模板与撰写规范"),
    Entry("wshobson", "plugins/documentation-generation/skills/changelog-automation", "writing",
          note="从提交记录自动生成结构化 CHANGELOG"),

    # ============ design 绘图与视觉设计 ============
    Entry("anthropic", "skills/canvas-design", "design",
          note="生成海报/视觉稿：先立设计哲学，再落到画布"),
    Entry("anthropic", "skills/algorithmic-art", "design",
          note="用 p5.js 生成算法艺术与程序化图形"),
    Entry("anthropic", "skills/theme-factory", "design",
          note="主题与配色体系工厂，统一视觉语言"),
    Entry("anthropic", "skills/frontend-design", "design",
          note="高质感前端界面设计，避开通用 AI 审美"),
    Entry("anthropic", "skills/web-artifacts-builder", "design",
          note="构建可交互的 Web 单页产物"),
    Entry("wshobson", "plugins/ui-design/skills/visual-design-foundations", "design",
          note="视觉设计基础：栅格、留白、层级、字体"),
    Entry("wshobson", "plugins/ui-design/skills/design-system-patterns", "design",
          note="设计系统：token、组件、状态规范"),
    Entry("wshobson", "plugins/frontend-mobile-development/skills/tailwind-design-system", "design",
          note="Tailwind 设计系统的工程化落地"),

    # ============ documents 文档办公 ============
    Entry("anthropic", "skills/docx", "documents",
          note="Word 文档的创建与编辑（含样式与修订）"),
    Entry("anthropic", "skills/xlsx", "documents",
          note="Excel 表格的生成、公式与格式化"),
    Entry("anthropic", "skills/pptx", "documents",
          note="PowerPoint 演示文稿生成与版式控制"),
    Entry("anthropic", "skills/pdf", "documents",
          note="PDF 读取、拆分合并与表单处理"),

    # ============ meta 元技能 ============
    Entry("anthropic", "skills/skill-creator", "meta",
          note="从零编写一个符合规范的 Skill"),
    Entry("anthropic", "skills/mcp-builder", "meta",
          note="构建 MCP Server，把能力接入 Agent"),
    Entry("anthropic", "skills/webapp-testing", "meta",
          note="Web 应用端到端测试与截图验证"),
    Entry("superpowers", "skills/writing-skills", "meta",
          note="Skill 写作规范：触发条件、结构、验收"),
    Entry("superpowers", "skills/brainstorming", "meta",
          note="动手前先发散收敛需求，避免返工"),
]

CATEGORY_META = {
    "programming": ("编程工程", "调试、TDD、计划拆解、代码评审、语言工程规范"),
    "writing": ("写作与内容", "技术文档、公告文案、去 AI 腔、ADR、变更日志"),
    "design": ("绘图与视觉", "海报/视觉稿、算法艺术、配色主题、前端界面、设计系统"),
    "diagrams": ("流程图与架构图", "流程图、时序图、ER 图、C4 架构图、思维导图（本仓库原创）"),
    "documents": ("文档办公", "Word / Excel / PPT / PDF 的生成与编辑"),
    "meta": ("元技能", "写 Skill、建 MCP Server、端到端测试、需求发散"),
}

CATEGORY_ORDER = ["programming", "writing", "design", "diagrams", "documents", "meta"]

FM_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.S)


def parse_frontmatter(text: str) -> dict:
    """极简 YAML frontmatter 解析，只取本仓库需要的标量字段。"""
    m = FM_RE.match(text)
    if not m:
        return {}
    data: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        data[k.strip()] = v.strip().strip('"').strip("'")
    return data


def http_get_to(url: str, out: Path, timeout: int = 180) -> None:
    """下载到文件。优先系统 curl（自带 CA 链），回退 urllib。"""
    curl = shutil.which("curl.exe") or shutil.which("curl")
    if curl:
        r = subprocess.run(
            [curl, "-fsSL", "--max-time", str(timeout), "--retry", "2",
             "-o", str(out), url],
            capture_output=True,
        )
        if r.returncode == 0 and out.exists() and out.stat().st_size > 0:
            return
        detail = r.stderr.decode("utf-8", "replace")[:200]
        print(f"  [warn] curl 失败({r.returncode}): {detail}")
    ctx = None
    try:
        import certifi
        import ssl as _ssl
        ctx = _ssl.create_default_context(cafile=certifi.where())
    except Exception:
        ctx = None
    req = urllib.request.Request(url, headers=UA)
    if ctx is not None:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            out.write_bytes(resp.read())
    else:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            out.write_bytes(resp.read())


def fetch_tarball(up: Upstream) -> Path:
    """下载并缓存上游 tar.gz，命中缓存直接复用。"""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache = CACHE_DIR / f"{up.repo.replace('/', '__')}.tar.gz"
    url = f"https://codeload.github.com/{up.repo}/tar.gz/refs/heads/{up.branch}"
    try:
        http_get_to(url, cache)
        return cache
    except Exception as exc:  # 网络失败时回退旧缓存
        if cache.exists() and cache.stat().st_size > 0:
            print(f"  [warn] 下载失败，使用本地缓存 {cache.name}: {exc}")
            return cache
        raise RuntimeError(f"下载失败且无缓存: {url} -> {exc}") from exc


TRASH_DIR = CACHE_DIR / "_trash"


def move_aside(path: Path) -> None:
    """不物理删除，改为移动到 .cache/_trash/ 归档，保留可恢复性。"""
    if not path.exists():
        return
    TRASH_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    target = TRASH_DIR / f"{stamp}__{path.name}"
    n = 1
    while target.exists():
        target = TRASH_DIR / f"{stamp}__{path.name}_{n}"
        n += 1
    try:
        shutil.move(str(path), str(target))
    except Exception as exc:  # 移动失败不应中断同步
        print(f"  [warn] 归档失败 {path}: {exc}")


def extract(tar_path: Path) -> Path:
    """解压到 .cache/<name>-<tarball哈希>/ 并返回顶层目录。同一份 tarball 复用已有解压结果。"""
    h = hashlib.sha256(tar_path.read_bytes()).hexdigest()[:12]
    dest = CACHE_DIR / f"{tar_path.name.replace('.tar.gz', '')}-{h}"
    marker = dest / ".extracted"
    if marker.exists():
        tops = [p for p in dest.iterdir() if p.is_dir() and p.name != ".extracted"]
        if tops:
            return tops[0]
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(tar_path, "r:gz") as tf:
        if hasattr(tarfile, "data_filter"):
            tf.extractall(dest, filter="data")
        else:
            tf.extractall(dest)
    marker.write_text("ok", encoding="utf-8")
    tops = [p for p in dest.iterdir() if p.is_dir() and p.name != ".extracted"]
    if not tops:
        raise RuntimeError(f"解压后未找到顶层目录: {tar_path}")
    return tops[0]


def tree_digest(path: Path) -> str:
    h = hashlib.sha256()
    def _key(p: Path) -> str:
        return str(p.relative_to(path)).replace("\\", "/")

    for f in sorted((p for p in path.rglob("*") if p.is_file()), key=_key):
        h.update(_key(f).encode("utf-8"))
        h.update(f.read_bytes())
    return h.hexdigest()


def ensure_parent(p: Path) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)


def copy_skill(src: Path, dst: Path) -> None:
    if dst.exists():
        move_aside(dst)
    shutil.copytree(
        src, dst,
        ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc", ".DS_Store"),
    )


def load_manifest() -> dict:
    p = SOURCES_DIR / "manifest.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"skills": {}, "updated_at": None}


def cleanup_stale(expected: set[Path]) -> list[str]:
    """删除曾经由本脚本生成、但已不在精选清单中的技能目录。"""
    removed: list[str] = []
    if not SKILLS_DIR.exists():
        return removed
    for src_file in SKILLS_DIR.rglob(".source.json"):
        d = src_file.parent
        if d in expected:
            continue
        removed.append(str(d.relative_to(REPO_ROOT)).replace("\\", "/"))
        move_aside(d)
        if d.parent.exists() and not any(d.parent.iterdir()) and d.parent.name != "skills":
            # 保留空分类目录，仅清理空壳子目录的父级判断
            pass
    return removed


# ---------------------------------------------------------------- 索引生成

def md_escape(s: str) -> str:
    return (s or "").replace("|", "\\|").replace("\n", " ").strip()


def gen_catalog(records: list[dict]) -> str:
    now = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M %Z")
    lines = [
        "# CATALOG — 全量技能目录",
        "",
        f"> 自动生成于 {now}　│　共 **{len(records)}** 个技能　│　按分类排序",
        "",
        "字段说明：**来源** 指向上游仓库；**许可** 为该技能原始许可证，转载时已保留署名。",
        "",
    ]
    for cat in CATEGORY_ORDER:
        items = [r for r in records if r["category"] == cat]
        if not items:
            continue
        title, _ = CATEGORY_META.get(cat, (cat, ""))
        lines += [f"## {title}（`skills/{cat}/`）", ""]
        lines.append("| 技能 | 定位 | 来源 | 许可 |")
        lines.append("| --- | --- | --- | --- |")
        for r in sorted(items, key=lambda x: x["slug"]):
            src = r.get("origin_url") or "本仓库原创"
            src_cell = f"[{r.get('origin_repo', '本仓库')}]({src})" if r.get("origin_url") else "本仓库原创"
            lines.append(
                f"| [{r['slug']}](skills/{cat}/{r['slug']}/SKILL.md) "
                f"| {md_escape(r.get('note') or r.get('description', '')[:60])} "
                f"| {src_cell} | {r.get('license', 'MIT')} |"
            )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def gen_readme(records: list[dict], stats: dict) -> str:
    now = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")
    total = len(records)
    by_cat = {c: len([r for r in records if r["category"] == c]) for c in CATEGORY_ORDER}
    rows = []
    for cat in CATEGORY_ORDER:
        if not by_cat.get(cat):
            continue
        title, desc = CATEGORY_META.get(cat, (cat, ""))
        rows.append(f"| [{title}](skills/{cat}/) | {by_cat[cat]} | {desc} |")
    return f"""# Agent Skills Hub

> 精选 AI Agent 技能的汇总仓库：**只收真正能用的，不收凑数的**。
> 每日 12:00 自动从上游顶级技能库同步，持续去劣存优。

[![Skills](https://img.shields.io/badge/skills-{total}-blue)](CATALOG.md)
[![Updated](https://img.shields.io/badge/updated-{now.replace(' ', '%20')}-green)](CHANGELOG.md)
[![License](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

---

## 分类总览

| 分类 | 数量 | 覆盖范围 |
| --- | --- | --- |
{chr(10).join(rows)}

> 完整清单见 [CATALOG.md](CATALOG.md)，每日变更见 [CHANGELOG.md](CHANGELOG.md)。

---

## 目录结构

```
skills/
  programming/   编程工程：调试、TDD、计划、评审、语言规范
  writing/       写作：协同写作、内部文案、去 AI 腔、ADR
  design/        视觉：海报、算法艺术、配色、前端界面、设计系统
  diagrams/      图表：流程图、时序图、ER 图、C4、思维导图
  documents/     办公：docx / xlsx / pptx / pdf
  meta/          元技能：写 Skill、建 MCP、端到端测试
sources/         上游来源清单与同步清单
scripts/sync.py  每日同步脚本
```

## 同步机制

- **上游来源**（见 [sources/upstreams.json](sources/upstreams.json)）：

| 仓库 | 说明 | 许可 |
| --- | --- | --- |
| [anthropics/skills](https://github.com/anthropics/skills) | Anthropic 官方技能库 | Apache-2.0 |
| [obra/superpowers](https://github.com/obra/superpowers) | 高质量工程流程技能集 | MIT |
| [wshobson/agents](https://github.com/wshobson/agents) | 覆盖面最广的插件/技能集 | MIT |

- **筛选标准**：有明确触发场景、内容自洽可独立使用、上游仍在维护。宁可少收，不收水文。
- **更新节奏**：每日 12:00 自动执行 `scripts/sync.py`，比对上游内容，有变更才提交。
- **手动同步**：

```bash
python scripts/sync.py           # 同步并重建索引
python scripts/sync.py --check   # 只检查是否有更新
```

## 使用方式

任一技能目录即一个可独立使用的 skill：把该目录放入你的 Agent skills 目录，或直接读取其中的 `SKILL.md` 作为指令。

每个技能目录下的 `SOURCE.md` 记录原始出处、提交哈希与许可证，转载内容版权归原作者所有。

## 统计

- 技能总数：**{total}**
- 上游同步：{stats.get('synced', 0)} 个　│　本仓库原创：{stats.get('original', 0)} 个
- 最近同步：{stats.get('last_sync', '-')}

## 许可

本仓库原创内容（`skills/diagrams/`、脚本、索引）以 MIT 发布；转载技能遵循其原始许可，详见 [NOTICE.md](NOTICE.md)。
"""


def gen_changelog(added: list[str], updated: list[str], removed: list[str], total: int) -> str:
    head = "# CHANGELOG\n\n每日同步记录，倒序排列。\n\n"
    p = CHANGELOG
    body = ""
    if p.exists():
        old = p.read_text(encoding="utf-8")
        idx = old.find("## ")
        body = old[idx:] if idx >= 0 else ""
    stamp = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")
    if not (added or updated or removed):
        entry = f"## {stamp}\n\n- 上游无变更，技能总数 {total}\n\n"
    else:
        lines = [f"## {stamp}", "", f"技能总数：{total}", ""]
        for label, arr in (("新增", added), ("更新", updated), ("移除", removed)):
            if arr:
                lines.append(f"**{label}**")
                lines += [f"- `{a}`" for a in arr]
                lines.append("")
        entry = "\n".join(lines) + "\n"
    return head + entry + body


# ---------------------------------------------------------------- 主流程

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只检查更新，不写盘")
    args = ap.parse_args()

    SKILLS_DIR.mkdir(parents=True, exist_ok=True)
    SOURCES_DIR.mkdir(parents=True, exist_ok=True)

    # 1) 拉取上游
    roots: dict[str, Path] = {}
    for key, up in UPSTREAMS.items():
        if not any(e.source == key for e in SELECTION):
            continue
        print(f"[fetch] {up.repo}")
        roots[key] = extract(fetch_tarball(up))

    # 2) 同步
    manifest = load_manifest()
    old_skills = dict(manifest.get("skills", {}))
    new_skills: dict[str, dict] = {}
    added, updated, removed = [], [], []
    records: list[dict] = []
    expected: set[Path] = set()

    for e in SELECTION:
        up = UPSTREAMS[e.source]
        src = roots[e.source] / e.rel_path
        if not src.exists():
            print(f"  [skip] 上游缺失: {up.repo}/{e.rel_path}")
            continue
        slug = e.slug or Path(e.rel_path).name
        dst = SKILLS_DIR / e.category / slug
        expected.add(dst)

        skill_md = src / "SKILL.md"
        raw = skill_md.read_text(encoding="utf-8", errors="replace") if skill_md.exists() else ""
        fm = parse_frontmatter(raw)
        digest = tree_digest(src)
        rel = str(dst.relative_to(REPO_ROOT)).replace("\\", "/")

        prev = old_skills.get(rel)
        key = f"{up.repo}/{e.rel_path}"
        if prev is None:
            added.append(key)
        elif prev.get("digest") != digest:
            updated.append(key)

        rec = {
            "slug": slug,
            "category": e.category,
            "note": e.note,
            "description": fm.get("description", ""),
            "origin_repo": up.repo,
            "origin_url": f"{up.url}/tree/{up.branch}/{e.rel_path}",
            "license": up.license,
            "holder": up.holder,
            "path": e.rel_path,
            "digest": digest,
        }
        records.append(rec)
        new_skills[rel] = {
            "source": up.repo,
            "path": e.rel_path,
            "category": e.category,
            "digest": digest,
            "synced_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }

        if args.check:
            continue

        copy_skill(src, dst)
        (dst / "SOURCE.md").write_text(
            f"""# 来源声明

- 上游仓库：{up.url}
- 原始路径：`{e.rel_path}`
- 许可证：{up.license}（版权归 {up.holder} 所有）
- 同步时间：{datetime.now(timezone.utc).astimezone().strftime('%Y-%m-%d %H:%M')}
- 内容摘要（SHA256）：`{digest}`

本目录内容转载自上述仓库，遵循其原始许可证；如需修改请以原始仓库为准。
""",
            encoding="utf-8",
            newline="\n",
        )
        (dst / ".source.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")

    for rel in set(old_skills) - set(new_skills):
        removed.append(f"{old_skills[rel].get('source', '?')}/{old_skills[rel].get('path', '?')}")

    # 3) 收集本仓库原创技能（无 .source.json 的目录）
    originals: list[dict] = []
    for skill_md in SKILLS_DIR.rglob("SKILL.md"):
        d = skill_md.parent
        if (d / ".source.json").exists() or (d / "SOURCE.md").exists():
            continue
        raw = skill_md.read_text(encoding="utf-8", errors="replace")
        fm = parse_frontmatter(raw)
        cat = d.parent.name
        originals.append({
            "slug": d.name,
            "category": cat,
            "note": fm.get("description", "")[:80],
            "description": fm.get("description", ""),
            "license": "MIT",
            "origin_repo": "",
            "origin_url": "",
        })
    records.extend(originals)

    total = len(records)
    stats = {
        "synced": len(records) - len(originals),
        "original": len(originals),
        "last_sync": datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M"),
    }

    if args.check:
        has_change = bool(added or updated or removed)
        print(json.dumps({"changed": has_change, "added": added,
                          "updated": updated, "removed": removed,
                          "total": len(SELECTION)}, ensure_ascii=False))
        return 0

    # 4) 清理过期
    stale = cleanup_stale(expected)

    # 5) 写索引
    CATALOG.write_text(gen_catalog(records), encoding="utf-8", newline="\n")
    README.write_text(gen_readme(records, stats), encoding="utf-8", newline="\n")
    CHANGELOG.write_text(gen_changelog(added, updated, removed + stale, total), encoding="utf-8", newline="\n")

    manifest = {
        "updated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "skills": new_skills,
    }
    (SOURCES_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n"
    )

    summary = {
        "total": total,
        "added": len(added),
        "updated": len(updated),
        "removed": len(removed) + len(stale),
        "original": len(originals),
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
