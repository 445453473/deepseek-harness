#!/usr/bin/env python3
"""Build learn/index.html from the module Markdown files. No third-party deps."""

from __future__ import annotations

import html
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "index.html"

CHAPTERS = [
    ("readme", "路径总览", "README.md"),
    ("m00", "m00 · 定位与产品形态", "m00-overview.md"),
    ("m01", "m01 · 仓库、构建、运行", "m01-repo-build-run.md"),
    ("m02", "m02 · Home、密钥、设置", "m02-home-config.md"),
    ("m03", "m03 · Cordis 与一切皆插件", "m03-cordis-plugins.md"),
    ("m04", "m04 · Profile / Bundle / 启动", "m04-profile-bundle.md"),
    ("m05", "m05 · 核心循环", "m05-core-loop.md"),
    ("m06", "m06 · 能力缝", "m06-capability-seams.md"),
    ("m07", "m07 · Skill 与插件", "m07-skill-vs-plugin.md"),
    ("m08", "m08 · 本机社区插件", "m08-local-plugins.md"),
    ("m09", "m09 · 产物、SDK、ACP", "m09-artifacts-sdk.md"),
    ("m10", "m10 · 进阶能力缝", "m10-advanced-capabilities.md"),
    ("m11", "m11 · 测试与贡献纪律", "m11-testing-and-contribution.md"),
    ("m12", "m12 · 动手验收", "m12-checklist.md"),
]


def slugify(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"[^\w\u4e00-\u9fff\- ]+", "", text, flags=re.UNICODE)
    text = re.sub(r"\s+", "-", text.strip())
    return text.lower() or "section"


def inline(text: str) -> str:
    parts: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        if text.startswith("`", i):
            end = text.find("`", i + 1)
            if end != -1:
                parts.append(f"<code>{html.escape(text[i + 1:end])}</code>")
                i = end + 1
                continue
        if text.startswith("**", i):
            end = text.find("**", i + 2)
            if end != -1:
                parts.append(f"<strong>{inline(text[i + 2:end])}</strong>")
                i = end + 2
                continue
        if text.startswith("[", i):
            m = re.match(r"\[([^\]]+)\]\(([^)]+)\)", text[i:])
            if m:
                label, href = m.group(1), m.group(2)
                if href.endswith(".md") or ".md#" in href:
                    target = href.split("#", 1)
                    name = Path(target[0]).name
                    mapped = next((cid for cid, _, fn in CHAPTERS if fn == name), None)
                    if mapped:
                        href = f"#{mapped}" if len(target) == 1 else f"#{mapped}"
                cls = ' class="ext"' if href.startswith(("http://", "https://")) else ""
                parts.append(f'<a href="{html.escape(href, quote=True)}"{cls}>{inline(label)}</a>')
                i += m.end()
                continue
        if text[i] == "<" and re.match(r"<a |<br\s*/?>|</", text[i:]):
            end = text.find(">", i)
            if end != -1:
                parts.append(text[i : end + 1])
                i = end + 1
                continue
        if text[i] == "&" and re.match(r"&[a-zA-Z#0-9]+;", text[i:]):
            m = re.match(r"&[a-zA-Z#0-9]+;", text[i:])
            assert m
            parts.append(m.group(0))
            i += m.end()
            continue
        parts.append(html.escape(text[i]))
        i += 1
    return "".join(parts)


def convert_table(rows: list[str]) -> str:
    parsed: list[list[str]] = []
    for row in rows:
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        parsed.append(cells)
    if len(parsed) < 2:
        return "<p>" + inline(" ".join(rows)) + "</p>"
    head, body = parsed[0], parsed[2:] if re.match(r"^[\s:\-|]+$", "".join(parsed[1])) else parsed[1:]
    th = "".join(f"<th>{inline(c)}</th>" for c in head)
    trs = []
    for row in body:
        td = "".join(f"<td>{inline(c)}</td>" for c in row)
        trs.append(f"<tr>{td}</tr>")
    return f'<div class="table-wrap"><table><thead><tr>{th}</tr></thead><tbody>{"".join(trs)}</tbody></table></div>'


def convert_md(src: str, chapter_id: str) -> tuple[str, list[tuple[int, str, str]]]:
    lines = src.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    toc: list[tuple[int, str, str]] = []
    i = 0
    used_ids: dict[str, int] = {}

    def heading_id(level: int, title: str) -> str:
        base = f"{chapter_id}-{slugify(title)}" if level > 1 else chapter_id
        n = used_ids.get(base, 0) + 1
        used_ids[base] = n
        return base if n == 1 else f"{base}-{n}"

    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            lang = line[3:].strip() or "text"
            buf: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1
            code = "\n".join(buf)
            if lang == "mermaid":
                out.append(f'<pre class="mermaid">{html.escape(code)}</pre>')
            else:
                out.append(
                    f'<pre><code class="language-{html.escape(lang)}">{html.escape(code)}</code></pre>'
                )
            continue
        if line.startswith("|") and i + 1 < len(lines) and lines[i + 1].startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(lines[i])
                i += 1
            out.append(convert_table(rows))
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            level = len(m.group(1))
            title = m.group(2).strip()
            hid = heading_id(level, title)
            toc.append((level, hid, title))
            out.append(f'<h{level} id="{hid}">{inline(title)}</h{level}>')
            i += 1
            continue
        if re.match(r"^---+\s*$", line):
            out.append("<hr>")
            i += 1
            continue
        if line.startswith("> "):
            quotes = []
            while i < len(lines) and (lines[i].startswith("> ") or lines[i] == ">"):
                quotes.append(re.sub(r"^>\s?", "", lines[i]))
                i += 1
            out.append("<blockquote>" + "<br>".join(inline(q) for q in quotes) + "</blockquote>")
            continue
        if re.match(r"^(\s*)[-*]\s+", line) or re.match(r"^(\s*)\d+\.\s+", line):
            items: list[tuple[int, bool, bool, str]] = []
            while i < len(lines):
                um = re.match(r"^(\s*)[-*]\s+(.*)$", lines[i])
                om = re.match(r"^(\s*)\d+\.\s+(.*)$", lines[i])
                if not um and not om:
                    break
                indent = len((um or om).group(1))
                body = (um or om).group(2)
                ordered = bool(om)
                checked = None
                cm = re.match(r"^\[([ xX])\]\s+(.*)$", body)
                if cm:
                    checked = cm.group(1).lower() == "x"
                    body = cm.group(2)
                items.append((indent, ordered, checked is not None, body if checked is None else ("1" if checked else "0") + body))
                if checked is not None:
                    items[-1] = (indent, ordered, True, ("x|" if checked else " |") + body)
                i += 1
            lis = []
            for indent, ordered, is_task, body in items:
                if is_task:
                    done = body.startswith("x|")
                    text = body[2:]
                    mark = "checked " if done else ""
                    lis.append(
                        f'<li class="task{" done" if done else ""}">'
                        f'<input type="checkbox" disabled {mark}/> {inline(text)}</li>'
                    )
                else:
                    lis.append(f"<li>{inline(body)}</li>")
            tag = "ol" if items and items[0][1] else "ul"
            out.append(f"<{tag}>{''.join(lis)}</{tag}>")
            continue
        if not line.strip():
            i += 1
            continue
        para = [line]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(
            r"^(#{1,6}\s+|```|\||>\s|---+\s*$|\s*[-*]\s+|\s*\d+\.\s+)",
            lines[i],
        ):
            para.append(lines[i])
            i += 1
        out.append("<p>" + inline(" ".join(para)) + "</p>")
    return "\n".join(out), toc


CSS = """
:root {
  --bg: #f6f3ee;
  --paper: #fffdf8;
  --ink: #1c1917;
  --muted: #57534e;
  --line: #e7e0d6;
  --accent: #b45309;
  --code-bg: #1c1917;
  --code-ink: #f5f0e8;
  --link: #9a3412;
  --sidebar: #221f1b;
  --sidebar-ink: #e7e0d6;
  --ok: #166534;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  font: 16px/1.7 "Iowan Old Style", "Palatino Linotype", "Songti SC", "Source Han Serif SC", serif;
  color: var(--ink);
  background: var(--bg);
}
a { color: var(--link); text-decoration-thickness: 1px; text-underline-offset: 3px; }
a.ext::after { content: " ↗"; font-size: 0.75em; }
.layout { display: grid; grid-template-columns: 280px 1fr; min-height: 100vh; }
nav {
  position: sticky; top: 0; height: 100vh; overflow: auto;
  background: var(--sidebar); color: var(--sidebar-ink);
  padding: 1.25rem 1rem 2rem;
}
nav h1 { font-size: 0.95rem; margin: 0 0 0.25rem; color: #fbbf24; letter-spacing: 0.02em; }
nav .sub { font-size: 0.75rem; color: #a8a29e; margin-bottom: 1rem; }
nav a { color: var(--sidebar-ink); text-decoration: none; display: block; padding: 0.2rem 0.4rem; border-radius: 4px; }
nav a:hover, nav a.active { background: #3f3a33; color: #fde68a; }
nav .l1 { font-weight: 600; margin-top: 0.7rem; }
nav .l2 { padding-left: 0.8rem; font-size: 0.88rem; color: #d6d3d1; }
nav .l3 { padding-left: 1.5rem; font-size: 0.8rem; color: #a8a29e; }
main { max-width: 52rem; padding: 2rem 2.4rem 6rem; }
article {
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 1.6rem 2rem 2.2rem;
  margin-bottom: 1.6rem;
  box-shadow: 0 8px 24px rgba(28,25,23,0.04);
}
h1 { font-size: 1.7rem; margin: 0 0 0.8rem; }
h2 { font-size: 1.28rem; margin: 1.8rem 0 0.6rem; border-bottom: 1px solid var(--line); padding-bottom: 0.25rem; }
h3 { font-size: 1.08rem; margin: 1.3rem 0 0.4rem; }
h4 { font-size: 1rem; margin: 1rem 0 0.3rem; }
p, li { color: var(--ink); }
.muted, blockquote { color: var(--muted); }
blockquote {
  margin: 0.8rem 0;
  padding: 0.4rem 0.9rem;
  border-left: 3px solid var(--accent);
  background: #fff7ed;
}
code {
  font-family: "Cascadia Code", "Sarasa Mono SC", "JetBrains Mono", ui-monospace, monospace;
  font-size: 0.86em;
  background: #f5efe6;
  padding: 0.08em 0.35em;
  border-radius: 4px;
}
pre {
  background: var(--code-bg);
  color: var(--code-ink);
  padding: 0.9rem 1rem;
  border-radius: 8px;
  overflow: auto;
  font-size: 0.82rem;
  line-height: 1.55;
}
pre code { background: none; color: inherit; padding: 0; font-size: inherit; }
pre.mermaid { background: #fff; color: var(--ink); border: 1px solid var(--line); }
.table-wrap { overflow: auto; margin: 0.8rem 0; }
table { border-collapse: collapse; width: 100%; font-size: 0.92rem; }
th, td { border: 1px solid var(--line); padding: 0.4rem 0.55rem; text-align: left; vertical-align: top; }
th { background: #f3eee6; }
hr { border: 0; border-top: 1px solid var(--line); margin: 1.6rem 0; }
.task { list-style: none; margin-left: -0.4rem; }
.task input { margin-right: 0.4rem; }
.task.done { color: var(--ok); }
.banner {
  background: #221f1b; color: #f5f0e8; padding: 1.4rem 2.4rem;
  grid-column: 1 / -1;
}
.banner h1 { margin: 0; color: #fbbf24; font-size: 1.4rem; }
.banner p { margin: 0.35rem 0 0; color: #d6d3d1; font-size: 0.92rem; }
.toolbar { display: flex; gap: 0.6rem; margin-top: 0.8rem; flex-wrap: wrap; }
.toolbar button {
  background: #44403c; color: #fef3c7; border: 0; border-radius: 6px;
  padding: 0.25rem 0.7rem; cursor: pointer; font: inherit; font-size: 0.85rem;
}
@media (max-width: 960px) {
  .layout { grid-template-columns: 1fr; }
  nav { position: relative; height: auto; max-height: 40vh; }
  main { padding: 1rem 1rem 4rem; }
  article { padding: 1.1rem 1rem 1.4rem; }
}
@media print {
  nav, .banner .toolbar { display: none; }
  .layout { display: block; }
  article { break-inside: avoid; box-shadow: none; }
}
"""

JS = """
document.querySelectorAll('nav a').forEach(a => {
  a.addEventListener('click', () => {
    document.querySelectorAll('nav a').forEach(x => x.classList.remove('active'));
    a.classList.add('active');
  });
});
const io = new IntersectionObserver(entries => {
  const vis = entries.filter(e => e.isIntersecting).sort((a,b) => b.intersectionRatio - a.intersectionRatio)[0];
  if (!vis) return;
  const id = vis.target.id;
  document.querySelectorAll('nav a').forEach(a => {
    a.classList.toggle('active', a.getAttribute('href') === '#' + id);
  });
}, { rootMargin: '-20% 0px -70% 0px', threshold: [0, 0.2, 0.6] });
document.querySelectorAll('article h1, article h2').forEach(h => io.observe(h));
function expandAll(open) {
  document.querySelectorAll('details').forEach(d => { d.open = open; });
}
"""


def build() -> None:
    nav_bits: list[str] = []
    articles: list[str] = []
    for cid, title, filename in CHAPTERS:
        text = (ROOT / filename).read_text(encoding="utf-8")
        body, toc = convert_md(text, cid)
        nav_bits.append(f'<a class="l1" href="#{cid}">{html.escape(title)}</a>')
        for level, hid, ht in toc:
            if level == 1:
                continue
            if level > 3:
                continue
            nav_bits.append(f'<a class="l{level}" href="#{hid}">{inline(ht)}</a>')
        articles.append(f'<article id="art-{cid}">\n{body}\n</article>')

    page = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>DeepSeek Harness 学习路径</title>
<style>{CSS}</style>
</head>
<body>
<div class="banner">
  <h1>DeepSeek Harness 学习路径</h1>
  <p>个人笔记合订本 · 权威事实以仓库 <code>docs/</code> 与源码为准 · 打开本文件即可离线阅读（图需联网渲染 mermaid）</p>
  <div class="toolbar">
    <button type="button" onclick="window.print()">打印 / 另存 PDF</button>
  </div>
</div>
<div class="layout">
<nav>
  <h1>目录</h1>
  <div class="sub">对照源码的代码块与逻辑图已嵌在各章</div>
  {"".join(nav_bits)}
</nav>
<main>
{"".join(articles)}
</main>
</div>
<script>{JS}</script>
<script type="module">
  import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";
  mermaid.initialize({{ startOnLoad: true, theme: "neutral", securityLevel: "loose" }});
</script>
</body>
</html>
"""
    OUT.write_text(page, encoding="utf-8", newline="\n")
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    build()
