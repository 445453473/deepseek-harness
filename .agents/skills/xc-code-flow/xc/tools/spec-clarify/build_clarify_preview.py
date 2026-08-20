# -*- coding: utf-8 -*-
"""
澄清阶段只读预览：把总流程图（实现思路脑图 mindmap_*.png）和 spec_index.md
的编号清单合成一个自包含、**只读**的 HTML，给策划在 1-spec-clarify 后先看一轮。

- 只读：无确认下拉、无裁决、无导出/反写。正式校验与反问在 2-spec-check（软模式，只产校验报告）。
- 自包含：图片 base64 内嵌，双击浏览器即见，不依赖联网/外部图片。
- 不再嵌入「前后端交付流程图」delivery_*.png（该产物已停用）。

用法:
  py -3 build_clarify_preview.py <module目录>
  # 例: py -3 build_clarify_preview.py .xflow/xc/xtemp/xuezhanMahjong

输入（module 目录内）:
  - spec_index.md        必需（在主目录），全局编号清单（取条目）
  - mindmap_*.png        可选，自动发现 <module>/ 与 <module>/runtime/ 两处（去重）
输出:
  - 澄清预览.html
"""
import base64
import glob
import os
import re
import sys
from pathlib import Path

_COMMON = Path(__file__).resolve().parents[1] / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import layout_path  # noqa: E402

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        pass


def read_text(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def img_data_uri(path):
    with open(path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    return "data:image/png;base64," + b64


def esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;"))


def cell_md(s):
    s = esc(s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", s)
    return s


def parse_sections(md):
    """返回 [(title, [rows...])]，rows[0] 为表头。只保留含「编号」「实现功能」的表。"""
    lines = md.splitlines()
    sections = []
    cur_title = None
    tbl = []

    def flush():
        if cur_title is not None and tbl:
            head = tbl[0]
            if "编号" in head and "实现功能" in head:
                sections.append((cur_title, tbl[:]))

    for ln in lines:
        m = re.match(r"^##\s+(.*)$", ln)
        if m:
            flush()
            cur_title = m.group(1).strip()
            tbl[:] = []
            continue
        if cur_title is None:
            continue
        if ln.strip().startswith("|"):
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c or "-") for c in cells):
                continue
            tbl.append(cells)
    flush()
    return sections


def build_items_table(title, rows):
    head = rows[0]
    idx = {h: i for i, h in enumerate(head)}
    i_code = idx.get("编号", 0)
    i_fn = idx.get("实现功能", 1)
    i_chg = idx.get("变更类型", None)
    out = ['<h3>%s</h3>' % esc(title)]
    out.append('<table class="items"><thead><tr>'
               '<th>编号</th><th>实现功能</th><th>变更类型</th></tr></thead><tbody>')
    for r in rows[1:]:
        code = r[i_code] if i_code < len(r) else ""
        fn = r[i_fn] if i_fn < len(r) else ""
        chg = r[i_chg] if (i_chg is not None and i_chg < len(r)) else ""
        out.append("<tr><td>%s</td><td>%s</td><td>%s</td></tr>"
                   % (cell_md(code), cell_md(fn), cell_md(chg)))
    out.append("</tbody></table>")
    return "\n".join(out)


def main():
    if len(sys.argv) < 2:
        print("用法: py -3 build_clarify_preview.py <module目录>")
        sys.exit(2)
    d = str(layout_path(sys.argv[1]))
    index = os.path.join(d, "spec_index.md")
    if not os.path.exists(index):
        print("找不到 %s" % index)
        sys.exit(1)
    md = read_text(index)
    title = "需求澄清预览"
    m = re.match(r"^#\s+(.*)$", md.splitlines()[0])
    if m:
        title = m.group(1).strip().replace("（spec_index.md）", "").strip() + " 澄清预览"

    CAP = {"mindmap_runtime.png": "对局/活动运行时主链路（flowchart TD）"}

    def collect(pattern):
        # 只嵌入总流程图（mindmap_runtime.png）；忽略历史 mindmap_struct_*.png
        seen = set()
        out = []
        for base in (d, os.path.join(d, "runtime")):
            if not os.path.isdir(base):
                continue
            for p in sorted(glob.glob(os.path.join(base, pattern))):
                name = os.path.basename(p)
                if name != "mindmap_runtime.png":
                    continue
                if name in seen:
                    continue
                seen.add(name)
                out.append((CAP.get(name, os.path.splitext(name)[0]), img_data_uri(p)))
        return out

    mind_figs = collect("mindmap_*.png")

    def fig_section(sec_title, sec_note, figs):
        if not figs:
            return ""
        items = "".join(
            '<figure><figcaption>%s</figcaption>'
            '<img src="%s" alt="%s"></figure>' % (esc(c), uri, esc(c))
            for c, uri in figs)
        return ('<section class="figs"><h2>%s</h2>'
                '<p class="note">%s</p>%s</section>'
                % (esc(sec_title), esc(sec_note), items))

    fig_html = fig_section(
        "总流程图（对局/活动时序 · flowchart TD）",
        "从上到下看阶段怎么流转；不是分类脑图。点击图片可放大。",
        mind_figs)

    sections = parse_sections(md)
    body = "".join(build_items_table(t, rows) for t, rows in sections)

    html = (HTML_TPL
            .replace("__TITLE__", esc(title))
            .replace("__FIGS__", fig_html)
            .replace("__BODY__", body))
    out = os.path.join(d, "澄清预览.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)
    print("✅ 生成 %s（%d 类条目、总流程图 %d 张）"
          % (out, len(sections), len(mind_figs)))


CSS = """
:root{--bg:#f6f7f9;--card:#fff;--line:#e3e6ea;--ink:#1f2329;--sub:#646a73;--brand:#2456ff;}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.6 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;}
.wrap{max-width:1080px;margin:0 auto;padding:24px 20px 60px;}
h1{font-size:24px;margin:8px 0 4px;}
h2{font-size:19px;margin:28px 0 10px;padding-left:10px;border-left:4px solid var(--brand);}
h3{font-size:15px;margin:18px 0 6px;color:var(--sub);}
.sub{color:var(--sub);margin:0 0 16px;}
.banner{background:#eef3ff;border:1px solid #c9d8ff;color:#243; padding:10px 14px;border-radius:8px;margin:0 0 16px;font-size:14px;}
.note{color:var(--sub);font-size:13px;background:#fff8e6;border:1px solid #ffe9a8;padding:6px 10px;border-radius:6px;}
section{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin:16px 0;}
table{border-collapse:collapse;width:100%;margin:6px 0;font-size:14px;}
th,td{border:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top;}
thead th{background:#f0f3f7;}
code{background:#eef1f5;border-radius:4px;padding:1px 5px;font-family:Consolas,monospace;font-size:13px;}
.figs figure{margin:0 0 18px;}
.figs figcaption{font-weight:600;margin-bottom:6px;}
.figs img{max-width:100%;border:1px solid var(--line);border-radius:8px;cursor:zoom-in;background:#fff;}
.lb{position:fixed;inset:0;background:rgba(0,0,0,.8);display:none;align-items:center;justify-content:center;z-index:40;}
.lb.open{display:flex;}
.lb img{max-width:94vw;max-height:94vh;}
"""

JS = r"""
document.addEventListener('click',function(e){
  if(e.target.tagName==='IMG'&&e.target.closest('.figs')){
    document.getElementById('lbimg').src=e.target.src;
    document.getElementById('lb').classList.add('open');
  }
  if(e.target.id==='lb'){document.getElementById('lb').classList.remove('open');}
});
"""

HTML_TPL = (
    "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
    "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
    "<title>__TITLE__</title><style>" + CSS + "</style></head><body><div class=\"wrap\">"
    "<h1>__TITLE__</h1>"
    "<div class=\"banner\">📖 这是<b>澄清阶段只读预览</b>：先过一遍总流程图与需求条目清单。"
    "正式质量校验与不合理项反问在下一步 <b>2-spec-check</b> 进行（软模式，只产校验报告）。</div>"
    "__FIGS__"
    "<section><h2>需求条目清单（按类）</h2>"
    "<p class=\"note\">编号为全流程统一方言，下游只引用不改号。</p>__BODY__</section>"
    "</div>"
    "<div class=\"lb\" id=\"lb\"><img id=\"lbimg\" src=\"\"></div>"
    "<script>" + JS + "</script></body></html>"
)


if __name__ == "__main__":
    main()
