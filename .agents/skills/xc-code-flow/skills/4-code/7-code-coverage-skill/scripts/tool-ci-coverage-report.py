# -*- coding: utf-8 -*-

# @xc.asset id: tool-ci-coverage-report
# @layer: skill
# @stage: code
# @profile: -
# @purpose: 按功能点出覆盖与质量；未点名只留编号+原文；不改产物
# @owners: 7-code-coverage-skill

"""写码收口覆盖报告。用法：

  py -3 tool-ci-coverage-report.py --module-dir <xtemp/module> --report <out.md>
"""
from __future__ import annotations

import argparse
import sys
import importlib.util
import re
import sys
from collections import defaultdict
from pathlib import Path

_COMMON = next(
    (x / 'xc' / 'tools' / 'common' for x in Path(__file__).resolve().parents
     if (x / 'xc' / 'tools' / 'common').is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from profile_yaml import layout_path  # noqa: E402

_QUOTE_LIMIT = 160
_STATUS_ORDER = ("整块未点名", "半漏", "已点名", "纯UI")
_HUMAN_SECTIONS = ("## 产物质量", "## 结论", "## 未点名归类")
_PLACEHOLDER_MARKS = ("脚本占位", "人工说明")


def _section_body(text: str, head: str) -> str:
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.strip() == head:
            start = i + 1
            break
    if start is None:
        return ""
    end = len(lines)
    for i in range(start, len(lines)):
        if lines[i].startswith("## "):
            end = i
            break
    return "\n".join(lines[start:end]).strip()


def _replace_section(text: str, head: str, body: str) -> str:
    lines = text.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        if lines[i].strip() == head:
            out.extend([lines[i], "", body, ""])
            i += 1
            while i < len(lines) and not lines[i].startswith("## "):
                i += 1
            continue
        out.append(lines[i])
        i += 1
    return "\n".join(out)


def _audit_basis(module_dir: Path, metrics_path: Path, analyze_path: Path, code_root: str, series: str, game: str) -> str:
    import hashlib

    h = hashlib.sha256()

    def add(path: Path) -> None:
        if path.is_file():
            h.update(str(path).encode("utf-8"))
            h.update(path.read_bytes())

    # metrics / analyze 报告由每轮检查重生成，不能进人工审核指纹；否则人工段每次被重置。
    for raw in (
        module_dir / "1-spec" / "runtime" / "spec_items.json",
        module_dir / "1-spec" / "feature_index.json",
        module_dir / "3-design" / "server" / "units.yaml",
        module_dir / "3-design" / "runtime" / "bindings.yaml",
    ):
        add(raw)
    for pattern in ("1-spec/stages/**/*.md", "2-arch/hld_*.md", "3-design/server/dd_*.md"):
        for path in sorted(module_dir.glob(pattern)):
            add(path)
    return h.hexdigest()[:16]


def _preserve_human(new_text: str, old_text: str, basis: str) -> str:
    """仅在人工审核依据未变时保留已审核人工段；占位段不保留。"""
    if not old_text:
        return new_text
    match = re.search(r"<!-- HUMAN_AUDIT_HASH: ([0-9a-fA-F]{8,64}) -->", old_text)
    if not match or match.group(1).lower() != basis.lower():
        return new_text
    for head in _HUMAN_SECTIONS:
        body = _section_body(old_text, head)
        if not body:
            continue
        if any(mark in body for mark in _PLACEHOLDER_MARKS):
            continue
        new_text = _replace_section(new_text, head, body)
    return new_text


def _ensure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if reconf is None:
            continue
        try:
            reconf(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[4]


def _series_dir(code_root: Path, series: str) -> Path:
    return layout_path(code_root, "series_dir", series=series) or (code_root / "src")


def _game_dir(code_root: Path, series: str, game: str) -> Path:
    return layout_path(code_root, "game_dir", series=series, game=game) or (code_root / "src")


def load_dd_check():
    path = (
        _repo_root()
        / ".opencode"
        / "skills"
        / "sdd"
        / "3-design"
        / "server"
        / "6-design-detail-check-skill"
        / "scripts"
        / "tool-dd-check-blueprint.py"
    )
    if path.parent.as_posix() not in sys.path:
        sys.path.insert(0, path.parent.as_posix())
    spec = importlib.util.spec_from_file_location("dd_check_blueprint", path)
    if spec is None or spec.loader is None:
        raise FileNotFoundError(path.as_posix())
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _read_text(path: Path) -> str:
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def _clip(text: str, limit: int = _QUOTE_LIMIT) -> str:
    compact = " ".join((text or "").split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 1] + "…"


def _item_quote(item: dict) -> str:
    quote = _clip(item.get("quote") or "")
    if quote:
        return quote
    return _clip(item.get("summary") or item.get("title") or "")


def _id_line(item: dict) -> str:
    quote = _item_quote(item)
    if quote:
        return "- `%s` %s" % (item["id"], quote)
    return "- `%s`" % item["id"]


def _fp_status(server_n: int, routed_n: int) -> str:
    if server_n <= 0:
        return "纯UI"
    if routed_n <= 0:
        return "整块未点名"
    if routed_n >= server_n:
        return "已点名"
    return "半漏"


def _analyze_digest(text: str) -> str:
    if not text.strip():
        return "无写码分析报告。"
    verdict = ""
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.startswith("## 总判"):
            start = i + 1
            break
    if start is not None:
        buf: list[str] = []
        for line in lines[start:]:
            if line.startswith("## "):
                break
            if line.strip():
                buf.append(line.strip())
        verdict = " ".join(buf)
    phases: list[str] = []
    for label in ("一", "二", "三"):
        if re.search(r"^## %s · 缺" % label, text, re.M):
            phases.append("%s缺" % label)
        elif re.search(r"^## %s · 过" % label, text, re.M):
            phases.append("%s过" % label)
        else:
            phases.append("%s无节" % label)
    bits = [verdict] if verdict else []
    bits.append("写码第五步：" + "、".join(phases) + "（焊环 / 空体 / 符号）。")
    bits.append("第五步全过不等于细则都对，也不覆盖未点名需求。")
    if re.search(r"^无。?$", text, re.M) or "未派" in text or "补跑\n\n无" in text.replace("\r\n", "\n"):
        bits.append("本轮未派补跑。")
    return "\n".join(bits)


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def _assertion_counts(path: Path) -> tuple[int, int, int, int, int]:
    text = _read_text(path)
    if not text:
        return (0, 0, 0, 0, 1)
    def num(label: str) -> int:
        m = re.search(r"\|\s*%s\s*\|\s*(\d+)\s*\|" % label, text)
        return int(m.group(1)) if m else 0
    total, failed, skipped = num("断言"), num("问题"), num("跳过")
    if total <= 0:
        return (0, 0, 0, 0, 1)
    executed = max(0, total - skipped)
    passed = max(0, executed - failed)
    return (executed, passed, failed, skipped, 0)


def _report_status(path: Path) -> tuple[int, int, int, int, int]:
    """静态报告：执行/通过/失败/跳过/未验证；只认显式结果行。"""
    if not path.is_file():
        return (0, 0, 0, 0, 1)
    text = _read_text(path)
    match = re.search(r"结果[:：]\s*([^\n]+)", text)
    if match:
        verdict = match.group(1)
        if re.search(r"失败|有缺口|未通过|不通过", verdict):
            return (1, 0, 1, 0, 0)
        if "通过" in verdict:
            return (1, 1, 0, 0, 0)
        return (1, 0, 0, 0, 1)
    hit = re.search(r"命中\s*(\d+)\s*处", text)
    if hit:
        return (1, 1, 0, 0, 0) if int(hit.group(1)) == 0 else (1, 0, 1, 0, 0)
    if re.search(r"(?m)^OK\b", text):
        return (1, 1, 0, 0, 0)
    return (1, 0, 0, 0, 1)


def _verification_lines(module_dir: Path) -> list[str]:
    runtime = module_dir / "4-code" / "runtime"
    rows = [
        ("静态", "断言（assertions_check）", _assertion_counts(runtime / "assertions_check.md")),
        ("静态", "行为审校（代码静态）", _report_status(runtime / "behavior_check.md")),
        ("静态", "配置接线", _report_status(runtime / "config_wiring_check.md")),
        ("静态", "JSON API", _report_status(runtime / "json_api_check.md")),
        ("静态", "字段契约", _report_status(module_dir / "3-design" / "runtime" / "field_contract_check.md")),
        ("行为", "运行时独立测试", (0, 0, 0, 0, 1)),
    ]
    lines = [
        "## 验证分类",
        "",
        "> 静态检查只证明结构与代码事实，不等于运行结果正确。",
        "",
        "| 类别 | 检查项 | 执行 | 通过 | 失败 | 跳过 | 未验证 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for kind, name, counts in rows:
        lines.append("| %s | %s | %d | %d | %d | %d | %d |" % (kind, name, *counts))
    lines += ["", "- 行为运行时：未提供独立执行环境（6-test-verify 未纳入本轮），计为未验证。", ""]
    return lines


def _fp_rows(
    spec_items: list,
    server_ids: set[str],
    routed: set[str],
    duties: dict[str, dict[str, str]],
) -> list[dict]:
    grouped: dict[str, list] = defaultdict(list)
    for item in spec_items:
        fp_id = item.get("fp_id") or "无功能点"
        grouped[fp_id].append(item)
    rows: list[dict] = []
    for fp_id, items in grouped.items():
        server_items = [i for i in items if i["id"] in server_ids]
        routed_n = sum(1 for i in server_items if i["id"] in routed)
        server_n = len(server_items)
        meta = duties.get(fp_id) or {}
        name = (meta.get("name") or "").strip() or fp_id
        rows.append(
            {
                "fp_id": fp_id,
                "name": name,
                "server_n": server_n,
                "routed_n": routed_n,
                "unrouted_n": max(0, server_n - routed_n),
                "status": _fp_status(server_n, routed_n),
                "items": items,
                "server_items": server_items,
            }
        )
    rows.sort(
        key=lambda r: (
            _STATUS_ORDER.index(r["status"]) if r["status"] in _STATUS_ORDER else 9,
            r["fp_id"],
        )
    )
    return rows


def _fp_table(rows: list[dict]) -> str:
    lines = [
        "| 功能点 | 名称 | 服务端原子 | 点名 | 未点名 | 状态 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        lines.append(
            "| `%s` | %s | %d | %d | %d | %s |"
            % (
                row["fp_id"],
                row["name"].replace("|", "\\|"),
                row["server_n"],
                row["routed_n"],
                row["unrouted_n"],
                row["status"],
            )
        )
    return "\n".join(lines)


def _status_names(rows: list[dict], status: str) -> str:
    hits = [r for r in rows if r["status"] == status]
    if not hits:
        return "无。"
    return "\n".join("- `%s` %s（服务端 %d / 点名 %d）" % (
        r["fp_id"], r["name"], r["server_n"], r["routed_n"]
    ) for r in hits)


def _unrouted_by_fp(rows: list[dict], routed: set[str]) -> str:
    blocks: list[str] = []
    for row in rows:
        if row["status"] in ("已点名", "纯UI"):
            continue
        miss = [i for i in row["server_items"] if i["id"] not in routed]
        if not miss:
            continue
        blocks.append("### `%s` %s · %s" % (row["fp_id"], row["name"], row["status"]))
        blocks.append("")
        blocks.extend(_id_line(item) for item in miss)
        blocks.append("")
    return "\n".join(blocks).rstrip() or "无。"


def _count_file_ids(text: str, spec_id_re: re.Pattern[str]) -> int:
    if not text.strip():
        return 0
    return len(set(spec_id_re.findall(text)))


def _src_file_count(code_root: str, series: str, game: str) -> int:
    if not code_root or not series:
        return 0
    base = _series_dir(Path(code_root), series)
    trees = [base / "common_game"]
    if game:
        trees.append(_game_dir(Path(code_root), series, game))
    total = 0
    for tree in trees:
        if tree.is_dir():
            total += sum(1 for p in tree.rglob("*") if p.suffix in (".h", ".cpp"))
    return total


def _steps_section(module_dir: Path) -> str:
    path = module_dir / "runtime" / "step_timings.md"
    text = _read_text(path)
    if not text.strip():
        return "无计时记录（本轮未埋点）。"
    lines = [ln for ln in text.splitlines() if ln.startswith("|") or ln.startswith("#")]
    body = [ln for ln in lines if ln.startswith("|")]
    return "\n".join(body) if body else "无计时记录（本轮未埋点）。"


def _metrics_table(rows: list[tuple[str, str]]) -> str:
    out = ["| 指标 | 数值 |", "| --- | --- |"]
    out.extend("| %s | %s |" % (k, v) for k, v in rows)
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8()
    parser = argparse.ArgumentParser()
    parser.add_argument("--module-dir", required=True)
    parser.add_argument("--code-root", default="")
    parser.add_argument("--series", default="")
    parser.add_argument("--game", default="")
    parser.add_argument("--module", default="")
    parser.add_argument("--analyze-report", default="")
    parser.add_argument("--design-gaps", default="")
    parser.add_argument("--design-unrouted", default="")
    parser.add_argument("--report", required=True)
    args = parser.parse_args(argv)

    module_dir = Path(args.module_dir).resolve()
    if not module_dir.is_dir():
        print("ERROR: missing module-dir %s" % module_dir.as_posix(), file=sys.stderr)
        return 2

    check = load_dd_check()
    spec_dir = check.resolve_spec_dir(module_dir)
    server_dir = check.resolve_server_dir(module_dir)
    spec_items = check.collect_spec_items(spec_dir)
    dd_ids = check.collect_dd_ids(server_dir)
    duties = check.collect_fp_duties(spec_dir)
    server_items = [i for i in spec_items if check.spec_item_is_server(i)]
    client_items = [i for i in spec_items if check.spec_item_is_client(i)]
    server_ids = {i["id"] for i in server_items}
    unrouted_items = [i for i in server_items if i["id"] not in dd_ids]
    routed_n = len(server_items) - len(unrouted_items)
    pct = (100.0 * routed_n / len(server_items)) if server_items else 0.0

    fp_rows = _fp_rows(spec_items, server_ids, dd_ids, duties)
    status_n = {key: sum(1 for r in fp_rows if r["status"] == key) for key in _STATUS_ORDER}
    server_fp_n = sum(1 for r in fp_rows if r["status"] != "纯UI")

    unrouted_path = Path(args.design_unrouted) if args.design_unrouted else Path()
    gaps_path = Path(args.design_gaps) if args.design_gaps else Path()
    analyze_path = Path(args.analyze_report) if args.analyze_report else Path()
    unrouted_file = _read_text(unrouted_path) if args.design_unrouted else ""
    gaps_file = _read_text(gaps_path) if args.design_gaps else ""
    analyze_text = _read_text(analyze_path) if args.analyze_report else ""
    ledger_n = _count_file_ids(unrouted_file, check.SPEC_ID_RE)
    gaps_n = _count_file_ids(gaps_file, check.SPEC_ID_RE)
    ledger_note = "详设未点名账 %d 条、交卷 gaps %d 条；当前重算 %d 条。不回写详设 runtime。" % (
        ledger_n, gaps_n, len(unrouted_items)
    )

    version_path = ""
    version_ok = False
    if args.code_root and args.series and args.game and args.module:
        version_path = (
            _game_dir(Path(args.code_root), args.series, args.game)
            / "version"
            / ("%s.cpp" % args.module)
        ).as_posix()
        version_ok = Path(version_path).is_file()

    src_n = _src_file_count(args.code_root, args.series, args.game)
    dd_files = sorted(server_dir.glob("dd_*.md")) if server_dir.is_dir() else []
    routed_pct = "%.1f%%" % pct
    metrics = _metrics_table(
        [
            ("原子项总数", str(len(spec_items))),
            ("服务端原子项", str(len(server_items))),
            ("已点名原子项", str(routed_n)),
            ("未点名原子项", str(len(unrouted_items))),
            ("点名率", routed_pct),
            ("功能点总数", str(server_fp_n)),
            ("已点名功能点", str(status_n["已点名"])),
            ("半漏功能点", str(status_n["半漏"])),
            ("整块漏功能点", str(status_n["整块未点名"])),
            ("纯UI功能点（不记账）", str(status_n["纯UI"])),
            ("详设文件 dd_*.md", str(len(dd_files))),
            ("源码文件 .h/.cpp", str(src_n)),
            ("编译目标", "存在" if version_ok else "不存在"),
        ]
    )

    report = "\n".join(
        [
            "# 写码收口覆盖与质量",
            "",
            "## 总判",
            "",
            "服务端功能点 %d 个（另有纯 UI %d 个不进账）。"
            % (server_fp_n, status_n["纯UI"]),
            "整块未点名 %d 个，半漏 %d 个，已点名 %d 个。"
            % (status_n["整块未点名"], status_n["半漏"], status_n["已点名"]),
            "服务端原子 %d 条，详设点名 %d（%.1f%%），未点名 %d。"
            % (len(server_items), routed_n, pct, len(unrouted_items)),
            _analyze_digest(analyze_text).split("\n")[0] if analyze_text.strip() else "无写码分析报告。",
            "未点名不进本步补跑，不改详设、不改代码。",
            "",
            "## 数据总览",
            "",
            metrics,
            "",
            "## 步骤耗时",
            "",
            _steps_section(module_dir),
            "",
            "## 按功能点",
            "",
            "全库原子 %d，客户端词头 %d。" % (len(spec_items), len(client_items)),
            "",
            _fp_table(fp_rows),
            "",
            "### 整块未点名",
            "",
            _status_names(fp_rows, "整块未点名"),
            "",
            "### 半漏",
            "",
            _status_names(fp_rows, "半漏"),
            "",
            "## 未点名编号",
            "",
            ledger_note,
            "",
            _unrouted_by_fp(fp_rows, dd_ids),
            "",
            "## 未点名归类",
            "",
            "（人工说明：有未点名时主 Agent 必须逐条归类：客户端 / 房间层 / 框架已承接 / 真漏，并给知识库或 `文件:行` 依据。）"
            if unrouted_items
            else "无未点名。",
            "",
            "## 质量",
            "",
            _analyze_digest(analyze_text),
            "",
            *_verification_lines(module_dir),
            "## 产物质量",
            "",
            "（人工说明：主 Agent 必须按 rules 全量核对后改写本节。只留这句话视为本步失败。）",
            "",
            "## 结论",
            "",
            "（人工说明：主 Agent 必须写 ≥3 条带数字的判定，每条给指标或 `文件:行` 证据。）",
            "",
            "## 编译相",
            "",
            ("`%s` 在。" % version_path) if version_ok else ("`%s` 不在。" % (version_path or "version/<module>.cpp")),
            "本步不宣称实际编过。",
            "",
            "## 说明",
            "",
            "未点名禁止当本步补代码清单。代码是否符合需求在第 6 步对照原卡时已经落到代码。",
            "本报告不另建账本。只有概要真有差异时才有 arch_delta.md，没有就不补。",
            "",
        ]
    )

    out = Path(args.report)
    out.parent.mkdir(parents=True, exist_ok=True)
    analyze_path = Path(args.analyze_report) if args.analyze_report else Path()
    basis = _audit_basis(module_dir, analyze_path, analyze_path, args.code_root, args.series, args.game)
    old_text = out.read_text(encoding="utf-8", errors="replace") if out.is_file() else ""
    text = _preserve_human(report.replace("\r\n", "\n"), old_text, basis)
    header = "<!-- HUMAN_AUDIT_HASH: %s -->\n\n" % basis
    text = header + text
    if not text.endswith("\n"):
        text += "\n"
    out.write_text(text, encoding="utf-8", newline="\n")
    print("NEED_LLM report=%s server=%d routed=%d unrouted=%d fp_miss=%d fp_partial=%d" % (
        out.as_posix(),
        len(server_items),
        routed_n,
        len(unrouted_items),
        status_n["整块未点名"],
        status_n["半漏"],
    ))
    print("NEXT rewrite ## 产物质量 then run tool-ci-coverage-gate.py --report %s" % out.as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
