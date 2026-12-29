#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-gen-flow-manual
# @layer: tool
# @stage: -
# @profile: -
# @purpose: 从脚本 / YAML / 命令 / SKILL / profile 生成执行手册 AUTO 章节与源码指纹
# @owners: tools/common

"""XFlow 执行手册自动同步器。

只生成 docs/XFlow新流程执行手册.md 中带 AUTO 标记的章节，不动人工正文。
任何脚本、YAML、命令、SKILL、profile 变化都会改变指纹；--check 因此变红，
提醒重新 --write，避免手册与源码漂移。

用法：
  py -3 scripts/common/tool-common-gen-flow-manual.py --write
  py -3 scripts/common/tool-common-gen-flow-manual.py --check
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import html as htmllib
import re
import sys
import warnings
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    raise SystemExit("[ERR] need PyYAML")

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs" / "XFlow新流程执行手册.md"
HTML_DOC = ROOT / "docs" / "XFlow新流程执行手册.html"

HERO = """  <!-- HERO:BEGIN -->
  <div class="hero">
    <h1>XFlow 新流程执行手册</h1>
    <p>按步骤说明每一阶段的来源、动作、脚本、产物格式与闸门。文档以 <code>docs/XFlow新流程执行手册.md</code> 为详细底稿，本页由同一份 md 自动生成。</p>
    <div class="chips">
      <span class="chip">主链 0 → 5</span>
      <span class="chip">phase 驱动</span>
      <span class="chip">脚本只转写，决策由 Agent / 人做</span>
      <span class="chip">产物只认 run/&lt;module&gt;/</span>
      <span class="chip">知识库只读</span>
    </div>
  </div>
  <!-- HERO:END -->"""

GATE_DIR = ROOT / "scripts" / "common" / "phase_gates"
SUB_GATES = [
    ROOT / "skills/freeze-contract/4-contract-proto-skill/references/yaml/gate.yaml",
    ROOT / "skills/write-blueprint/6-blueprint-check-skill/references/yaml/gate.yaml",
    ROOT / "skills/land-source/0-code-input-check-skill/references/yaml/gate.yaml",
]
ANALYSIS_CONFIG = ROOT / "scripts" / "common" / "analysis" / "stages.yaml"
FLOW_FILES = sorted((ROOT / "skills").rglob("references/yaml/flow*.yaml"))
try:
    from bootstrap import workspace_root as _ws_root

    PROFILE_FILES = sorted((_ws_root() / "packs").glob("*/profile.yaml"))
except Exception:
    PROFILE_FILES = []
COMMAND_FILES = sorted((ROOT / "commands").glob("*.md"))
SKILL_FILES = sorted((ROOT / "skills").rglob("SKILL.md"))

SCAN_GLOBS = [
    "scripts/*.py",
    "scripts/common/*.py",
    "scripts/brief/*.py",
    "scripts/test-verify/*.py",
    "scripts/profiler-usage/*.py",
    "skills/**/scripts/*.py",
]
EXCLUDE_NAMES = {"__init__.py"}
SKIP_PREFIX = ("test_",)
SKIP_SUFFIX = ("Example.py",)

BLOCK_NAMES = ("GATE-MATRIX", "SUB-GATES", "FLOW-PHASES", "SCRIPT-CATALOG")
BEGIN = "<!-- AUTO:%s:BEGIN -->"
END = "<!-- AUTO:%s:END -->"
FP_RE = re.compile(r"<!-- AUTO:FINGERPRINT sha256=([0-9a-f]{64}) -->")
FP_ANCHOR = "<!-- AUTO:FINGERPRINT:ANCHOR -->"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def code(text: str) -> str:
    return "`%s`" % str(text).replace("`", "'").replace("|", "\\|")


def cell(text: str) -> str:
    return str(text).replace("|", "\\|")


def collect_scripts() -> list[Path]:
    seen: dict[str, Path] = {}
    for pattern in SCAN_GLOBS:
        for p in sorted(ROOT.glob(pattern)):
            if not p.is_file() or p.name in EXCLUDE_NAMES:
                continue
            if p.name.startswith(SKIP_PREFIX) or p.name.endswith(SKIP_SUFFIX):
                continue
            seen[rel(p)] = p
    return [seen[k] for k in sorted(seen)]


def fingerprint() -> str:
    files = collect_scripts() + FLOW_FILES + PROFILE_FILES + COMMAND_FILES + SKILL_FILES
    files += [GATE_DIR / n for n in ("brief.yaml", "contract.yaml", "blueprint.yaml", "land-source.yaml")]
    files += SUB_GATES
    files.append(ANALYSIS_CONFIG)
    h = hashlib.sha256()
    for p in sorted({x.resolve() for x in files if x.is_file()}, key=lambda x: rel(x)):
        h.update(rel(p).encode("utf-8"))
        h.update(b"\0")
        h.update(p.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def literal(node: ast.AST):
    try:
        return ast.literal_eval(node)
    except Exception:  # noqa: BLE001
        return None


def parse_script(path: Path) -> dict:
    text = read(path)
    purpose = ""
    m = re.search(r"@purpose\s*:?\s*(.+)", text)
    if m:
        purpose = re.sub(r"^@purpose\s*:?\s*", "", m.group(1).strip())
    args: list[dict] = []
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            warnings.simplefilter("ignore", DeprecationWarning)
            tree = ast.parse(text)
    except SyntaxError:
        tree = None
    if tree is not None:
        if not purpose:
            doc = ast.get_docstring(tree) or ""
            for line in doc.splitlines():
                line = line.strip()
                if line and not line.startswith(("用法", "Usage", "py -3")):
                    purpose = line
                    break
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "add_argument":
                names = [literal(a) for a in node.args if isinstance(a, ast.Constant)]
                names = [n for n in names if isinstance(n, str)]
                kw = {}
                for k in node.keywords:
                    v = literal(k.value)
                    if isinstance(v, (str, int, float, bool, list, type(None))):
                        kw[k.arg] = v
                if names:
                    args.append({"names": names, "kw": kw})
    paths: set[str] = set()
    for s in re.findall(r'"([^"\n]{3,140}\.(?:md|json|yaml|yml|jsonl|proto|txt|tsv|ts|h|cpp))"', text):
        if "/" in s or s.startswith(("brief/", "contract/", "blueprint/", "land-source/", "replay-table/", "accept-build/")):
            paths.add(s)
    return {"path": rel(path), "purpose": purpose or path.stem, "args": args, "paths": sorted(paths)}


def fmt_arg(arg: dict) -> str:
    names = arg["names"]
    kw = arg["kw"]
    name = names[-1] if names[-1].startswith("-") else names[0]
    if not name.startswith("-"):
        name = arg["names"][0]
    mark = "*" if kw.get("required") else ""
    extra = ""
    t = kw.get("type")
    if isinstance(t, str):
        extra = t
    elif kw.get("choices"):
        extra = " / ".join(str(x) for x in kw["choices"])
    action = kw.get("action")
    if action in ("store_true", "store_false"):
        extra = ""
    if "default" in kw and kw["default"] not in ("", None, False) and extra == "":
        extra = "默认 %s" % kw["default"]
    return "%s%s%s" % (name, mark, ("(" + extra + ")") if extra else "")


def fmt_args(args: list[dict], limit: int = 6) -> str:
    parts = [fmt_arg(a) for a in args]
    if len(parts) > limit:
        parts = parts[:limit] + ["…"]
    return " ".join(code(p) for p in parts) if parts else "—"


def group_of(path: str) -> str:
    if path.startswith("scripts/common/"):
        return "通用引擎（tools/common）"
    if path.startswith("scripts/test-verify/"):
        return "accept-build（tools/test-verify）"
    if path.startswith("scripts/"):
        return "通用/阶段工具（tools/*）"
    for key, title in (
        ("/sdd/brief/", "brief"),
        ("/sdd/contract/", "contract"),
        ("/sdd/blueprint/server/", "blueprint（server）"),
        ("/sdd/blueprint/client/", "blueprint（client）"),
        ("/sdd/land-source/server/", "land-source（server）"),
        ("/sdd/land-source/client/", "land-source（client）"),
        ("/sdd/replay-table/", "replay-table"),
        ("/sdd/accept-build/", "accept-build"),
    ):
        if key in path:
            return title
    return "其他"


GROUP_ORDER = [
    "通用引擎（tools/common）",
    "通用/阶段工具（tools/*）",
    "brief",
    "contract",
    "blueprint（server）",
    "blueprint（client）",
    "land-source（server）",
    "land-source（client）",
    "replay-table",
    "accept-build",
    "accept-build（tools/test-verify）",
    "其他",
]


def render_gate_matrix() -> str:
    lines = [
        "> 源码：`phase_gates/<stage>.yaml`。",
        "",
        "| 阶段 | # | 检查 id | 命令 | 报告 | 新鲜度输入 | 失败提示 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    files = [GATE_DIR / n for n in ("brief.yaml", "contract.yaml", "blueprint.yaml", "land-source.yaml")]
    for p in files:
        if not p.is_file():
            continue
        doc = yaml.safe_load(read(p)) or {}
        stage = doc.get("stage") or p.stem
        for idx, item in enumerate(doc.get("checks") or [], 1):
            cmd = " ".join(str(x) for x in (item.get("cmd") or []))
            lines.append(
                "| %s | %d | %s | %s | %s | %s | %s |"
                % (
                    stage,
                    idx,
                    code(item.get("id") or ""),
                    code(cmd),
                    code(item.get("report") or "—"),
                    code(" / ".join(item.get("inputs") or []) or "—"),
                    cell(item.get("hint") or ""),
                )
            )
    lines += ["", "`require_files`（缺文件或空文件直接红）：", "", "| 阶段 | 必需产物 |", "| --- | --- |"]
    for p in files:
        if not p.is_file():
            continue
        doc = yaml.safe_load(read(p)) or {}
        for raw in doc.get("require_files") or []:
            lines.append("| %s | %s |" % (doc.get("stage") or p.stem, code(raw)))
    return "\n".join(lines)


def render_sub_gates() -> str:
    lines = [
        "> 源码：各阶段 `references/yaml/gate.yaml`。",
        "",
        "| 清单 | 组 | # | 子闸门 | 脚本 | 固定参数 | 必需参数 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for p in SUB_GATES:
        if not p.is_file():
            continue
        doc = yaml.safe_load(read(p)) or {}
        for group, rows in (doc.get("groups") or {}).items():
            for idx, row in enumerate(rows or [], 1):
                raw_args = row.get("args") or []
                if isinstance(raw_args, dict):
                    raw_args = [x for kv in raw_args.items() for x in kv]
                lines.append(
                    "| %s | %s | %d | %s | %s | %s | %s |"
                    % (
                        code(rel(p)),
                        group,
                        idx,
                        code(row.get("name") or ""),
                        code(row.get("script") or ""),
                        code(" ".join(str(x) for x in raw_args) or "—"),
                        code(", ".join(row.get("requires") or []) or "—"),
                    )
                )
    return "\n".join(lines)


def render_flows() -> str:
    lines = [
        "> 源码：`flow*.yaml`（profile 只声明 `common.lanes`，不复制阶段清单）。",
        "",
        "| 来源 | 分组 | # | skill | mode | runner | model |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for p in FLOW_FILES:
        doc = yaml.safe_load(read(p)) or {}
        for idx, row in enumerate(doc.get("phases") or [], 1):
            lines.append(
                "| %s | %s | %d | %s | %s | %s | %s |"
                % (
                    code(rel(p)),
                    "phases",
                    idx,
                    code(row.get("skill") or ""),
                    row.get("mode") or "",
                    row.get("runner") or "",
                    code(row.get("model") or "—"),
                )
            )
    for p in PROFILE_FILES:
        doc = yaml.safe_load(read(p)) or {}
        for key, rows in (doc.get("flows") or {}).items():
            for idx, row in enumerate(rows or [], 1):
                lines.append(
                    "| %s | %s | %d | %s | %s | %s | %s |"
                    % (
                        code("%s#flows.%s" % (rel(p), key)),
                        key,
                        idx,
                        code(row.get("skill") or ""),
                        row.get("mode") or "",
                        row.get("runner") or "",
                        code(row.get("model") or "—"),
                    )
                )
    return "\n".join(lines)


def render_catalog() -> str:
    groups: dict[str, list[dict]] = {}
    for p in collect_scripts():
        info = parse_script(p)
        groups.setdefault(group_of(info["path"]), []).append(info)
    lines = [
        "> 扫描范围：`scripts/**/*.py` 与 `skills/**/scripts/*.py`（排除 `test_*` / `*Example.py`）。",
        "> 参数列 `*` = 必填；`(… )` = 类型 / 取值；路径字面量只作输入输出线索，实际落点以运行时参数为准。",
    ]
    for group in GROUP_ORDER:
        rows = groups.get(group)
        if not rows:
            continue
        lines += ["", "#### %s（%d）" % (group, len(rows)), "", "| 脚本 | 作用 | 参数 | 源码路径字面量（输入/输出线索） |", "| --- | --- | --- | --- |"]
        for info in rows:
            paths = [p for p in info["paths"] if len(p) <= 90][:6]
            lines.append(
                "| %s | %s | %s | %s |"
                % (
                    code(info["path"]),
                    cell(info["purpose"]),
                    fmt_args(info["args"]),
                    " ".join(code(x) for x in paths) if paths else "—",
                )
            )
    return "\n".join(lines)


def render_block(name: str) -> str:
    body = {
        "GATE-MATRIX": render_gate_matrix,
        "SUB-GATES": render_sub_gates,
        "FLOW-PHASES": render_flows,
        "SCRIPT-CATALOG": render_catalog,
    }[name]()
    return "%s\n%s\n%s" % (BEGIN % name, body, END % name)


def replace_block(text: str, name: str, body: str) -> str:
    begin, end = BEGIN % name, END % name
    pattern = re.compile(re.escape(begin) + r".*?" + re.escape(end), re.S)
    if pattern.search(text):
        return pattern.sub(lambda _m: body, text, count=1)
    return text.rstrip() + "\n\n" + body + "\n"


def esc(text: str) -> str:
    return htmllib.escape(str(text), quote=False)


def inline_md(text: str) -> str:
    text = str(text).replace("\\|", "|")
    codes: list[str] = []

    def stash(match: re.Match) -> str:
        codes.append(match.group(1))
        return "\x00%d\x00" % (len(codes) - 1)

    text = re.sub(r"`([^`]*)`", stash, text)
    text = esc(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(
        r"\[([^\]]+)\]\((https?://[^)]+|#[^)]+|/[^)]*)\)",
        r'<a href="\2">\1</a>',
        text,
    )

    def unstash(match: re.Match) -> str:
        return "<code>%s</code>" % esc(codes[int(match.group(1))])

    return re.sub(r"\x00(\d+)\x00", unstash, text)


def split_row(line: str) -> list[str]:
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|"):
        body = body[:-1]
    cells, buf, esc_on = [], [], False
    for ch in body:
        if esc_on:
            buf.append(ch)
            esc_on = False
        elif ch == "\\":
            buf.append(ch)
            esc_on = True
        elif ch == "|":
            cells.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    cells.append("".join(buf))
    return [c.strip() for c in cells]


def md_to_html(md: str) -> tuple[str, list[tuple[str, str, int]]]:
    lines = md.splitlines()
    out: list[str] = []
    toc: list[tuple[str, str, int]] = []
    in_section = False
    section_idx = -1
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("<!-- AUTO:"):
            i += 1
            continue
        if line.strip().startswith("```"):
            lang = line.strip()[3:].strip()
            i += 1
            buf: list[str] = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1
            cls = (' class="language-%s"' % esc(lang)) if lang else ""
            out.append("<pre><code%s>%s</code></pre>" % (cls, esc("\n".join(buf))))
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            level, text = len(m.group(1)), m.group(2).strip()
            if level == 1:
                i += 1
                continue
            if level == 2:
                if in_section:
                    out.append("</div></section>")
                section_idx += 1
                mm = re.match(r"^(\d+)\.\s*(.*)$", text)
                num, title = (mm.group(1), mm.group(2)) if mm else ("", text)
                sec_id = "sec-%d" % section_idx
                toc.append((sec_id, text, section_idx))
                num_span = ('<span class="num">%s</span>' % num) if num else ""
                out.append('<section class="section" id="%s">' % sec_id)
                out.append("<h2>%s%s</h2>" % (num_span, inline_md(title)))
                out.append('<div class="card">')
                in_section = True
            else:
                out.append("<h%d>%s</h%d>" % (level, inline_md(text), level))
            i += 1
            continue
        if line.strip() == "---":
            out.append("<hr>")
            i += 1
            continue
        if line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(lines[i])
                i += 1
            out.append('<div style="overflow-x:auto"><table>')
            header = split_row(rows[0])
            out.append("<thead><tr>" + "".join("<th>%s</th>" % inline_md(c) for c in header) + "</tr></thead>")
            out.append("<tbody>")
            for r in rows[2:]:
                out.append("<tr>" + "".join("<td>%s</td>" % inline_md(c) for c in split_row(r)) + "</tr>")
            out.append("</tbody></table></div>")
            continue
        if line.startswith(">"):
            buf = []
            while i < len(lines) and lines[i].startswith(">"):
                buf.append(lines[i].lstrip(">").strip())
                i += 1
            out.append('<div class="callout">%s</div>' % "<br>".join(inline_md(x) for x in buf))
            continue
        if re.match(r"^\s*[-*+]\s+", line):
            out.append("<ul>")
            while i < len(lines) and re.match(r"^\s*[-*+]\s+", lines[i]):
                out.append("<li>%s</li>" % inline_md(re.sub(r"^\s*[-*+]\s+", "", lines[i])))
                i += 1
            out.append("</ul>")
            continue
        if re.match(r"^\s*\d+[.)]\s+", line):
            out.append("<ol>")
            while i < len(lines) and re.match(r"^\s*\d+[.)]\s+", lines[i]):
                out.append("<li>%s</li>" % inline_md(re.sub(r"^\s*\d+[.)]\s+", "", lines[i])))
                i += 1
            out.append("</ol>")
            continue
        if not line.strip():
            i += 1
            continue
        buf = []
        while i < len(lines):
            cur = lines[i]
            if not cur.strip():
                break
            if cur.startswith(("|", ">", "```", "#")) or cur.strip() == "---":
                break
            if re.match(r"^\s*[-*+]\s+", cur) or re.match(r"^\s*\d+[.)]\s+", cur):
                break
            buf.append(cur.strip())
            i += 1
        if buf:
            out.append("<p>%s</p>" % "<br>".join(inline_md(x) for x in buf))
    if in_section:
        out.append("</div></section>")
    return "\n".join(out), toc


def render_toc(toc: list[tuple[str, str, int]]) -> str:
    groups = (
        ("开始", lambda idx: idx <= 1),
        ("阶段", lambda idx: 2 <= idx <= 7),
        ("参考", lambda idx: idx >= 8),
    )
    lines: list[str] = []
    for name, pred in groups:
        items = [(sid, text) for sid, text, idx in toc if pred(idx)]
        if not items:
            continue
        lines.append('    <div class="group">%s</div>' % name)
        for sid, text in items:
            lines.append('    <a href="#%s">%s</a>' % (sid, inline_md(text)))
    return "\n".join(lines)


def render_html(md_text: str, fp: str) -> str:
    template = HTML_DOC.read_text(encoding="utf-8-sig")
    body, toc = md_to_html(md_text)
    toc_html = render_toc(toc)

    nav_open = template.find('<nav id="toc">')
    nav_close = template.find("</nav>", nav_open)
    if nav_open < 0 or nav_close < 0:
        raise SystemExit("[ERR] HTML 模板缺 <nav id=\"toc\">")
    template = template[:nav_open] + '<nav id="toc">\n' + toc_html + "\n  " + template[nav_close:]

    main_open = template.find("<main>")
    main_close = template.find("</main>")
    if main_open < 0 or main_close < 0:
        raise SystemExit("[ERR] HTML 模板缺 <main>")

    rows = re.findall(r"(?m)^\| (\d{4}-\d{2}-\d{2}) \| (v[\d.]+) \|", md_text)
    date, version = rows[-1] if rows else ("", "v2.0")
    footer = (
        '<div class="footer">\n'
        "    <p>详细底稿：<code>docs/XFlow新流程执行手册.md</code>。本页由 "
        "<code>tool-common-gen-flow-manual.py</code> 自动生成，禁止手改。</p>\n"
        "    <p>版本 %s · %s · 源码指纹 <code>%s</code>。</p>\n"
        "  </div>" % (version, date, fp[:16])
    )
    main_html = "<main>\n" + HERO + "\n" + body + "\n\n  " + footer + "\n</main>"
    template = template[:main_open] + main_html + template[main_close + len("</main>"):]
    return template


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="重写自动章节与指纹")
    ap.add_argument("--check", action="store_true", help="校验手册是否与源码同步")
    args = ap.parse_args(argv)
    if not args.write and not args.check:
        ap.print_help()
        return 2
    if not DOC.is_file():
        print("FAIL 缺手册：%s" % DOC)
        return 2
    if not HTML_DOC.is_file():
        print("FAIL 缺 HTML 模板：%s（需保留 CSS / 搜索外壳）" % HTML_DOC)
        return 2

    text = read(DOC)
    fp = fingerprint()
    stale: list[str] = []

    for name in BLOCK_NAMES:
        body = render_block(name)
        begin, end = BEGIN % name, END % name
        pattern = re.compile(re.escape(begin) + r".*?" + re.escape(end), re.S)
        if args.check:
            m = pattern.search(text)
            if not m or m.group(0) != body:
                stale.append(name)
        else:
            text = replace_block(text, name, body)

    fp_line = "<!-- AUTO:FINGERPRINT sha256=%s -->" % fp
    if args.check:
        m = FP_RE.search(text)
        if not m or m.group(1) != fp:
            stale.append("FINGERPRINT")
        if not stale and render_html(text, fp) != HTML_DOC.read_text(encoding="utf-8-sig"):
            stale.append("HTML")
        if stale:
            print("FAIL 手册已过期：%s" % ", ".join(stale))
            print("修复：py -3 scripts/common/tool-common-gen-flow-manual.py --write")
            return 2
        print("OK 手册与源码同步 fingerprint=%s" % fp[:16])
        return 0

    text = re.sub(r"(?m)^<!-- AUTO:FINGERPRINT sha256=[0-9a-f]{64} -->\n?", "", text)
    if FP_ANCHOR in text:
        text = text.replace(FP_ANCHOR, FP_ANCHOR + "\n" + fp_line, 1)
    else:
        text = text.rstrip() + "\n\n" + fp_line + "\n"
    DOC.write_text(text, encoding="utf-8", newline="\n")
    HTML_DOC.write_text(render_html(text, fp), encoding="utf-8", newline="\n")
    print("OK 手册已同步 fingerprint=%s blocks=%s" % (fp[:16], ",".join(BLOCK_NAMES)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
