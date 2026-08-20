# -*- coding: utf-8 -*-

# @xc.asset id: tpl-pc-script-run
# @layer: tpl
# @stage: common/pc
# @profile: game-mahjong
# @purpose: principle-check probes (class rules live in rules/*.md)
# @owners: template/game-mahjong

"""principle-check probes for game-mahjong.

Read-only on spec/hld/task/code. Write only runtime/principle_check/.
Does not call or modify G1–G10.

Usage:
  py -3 .xflow/xc/tools/common/tool-common-principle-run.py --module xuezhanMahjong
  py -3 …/common/principle-check/scripts/tpl-pc-script-run.py --module-dir .xflow/xc/xtemp/<module>
"""
from __future__ import annotations

import argparse
import datetime as _dt
import importlib.util
import re
import sys
from pathlib import Path

def _bootstrap():
    p = Path(__file__).resolve()
    for parent in p.parents:
        cand = parent / "tools" / "common"
        if (cand / "bootstrap.py").is_file():
            if str(cand) not in sys.path:
                sys.path.insert(0, str(cand))
            import bootstrap as b

            return b
    return None

REQ_RE = re.compile(r"\b((?:CFG|BASE|FLOW|OP|FAN|HU|SETTLE)-\d{3})\b")
PHASE_RE = re.compile(r"^phase:\s*(\S+)", re.M)
COV_LINE_RE = re.compile(r"^\s*覆盖\s*[:：]\s*(.+)$", re.M)
SPEC_ROW_RE = re.compile(
    r"^\|\s*`((?:CFG|BASE|FLOW|OP|FAN|HU|SETTLE)-\d{3})`\s*\|\s*([^|\n]+)\|",
    re.M,
)
# Logic 边界外：按 spec_index「实现功能」语义，禁止写死 FLOW-001~003。
LOGIC_OUT_FLOW_RE = re.compile(r"入座|码牌|准备开始")
TASK_COV_PREFIXES = ("BASE", "FLOW", "OP", "HU", "SETTLE")
MSG_RE = re.compile(r"^message\s+(\w+)", re.M)
IMPORT_RE = re.compile(r"^\s*import\s+", re.M)
FREEZE_MSG = re.compile(r"消息冻结|4\.1\s*协议|协议清单", re.I)
FREEZE_CFG = re.compile(r"配置\s*key\s*冻结|3\.1\s*字段", re.I)
MERMAID = re.compile(r"```\s*mermaid", re.I)
UNFROZEN_CLAIM = re.compile(r"未进\s*HLD|HLD key 待冻")

PREFIXES = ("CFG", "BASE", "FLOW", "OP", "FAN", "HU", "SETTLE")
SPEC_FILES = (
    "spec_config.md",
    "spec_basic.md",
    "spec_flow.md",
    "spec_play.md",
    "spec_fan.md",
    "spec_hu.md",
    "spec_settle.md",
)
DRIFT_PHRASES = ("8 类 spec", "REQ→8 类")
DRIFT_SCAN = (
    "xc/AGENTS.md",
    "skills/spec-clarify-skill/SKILL.md",
    "skills/spec-check-skill/SKILL.md",
    "agents/xc_reviewer.md",
)


def _read(path: Path) -> str:
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def _ids(text: str) -> set[str]:
    return set(REQ_RE.findall(text or ""))


def logic_out_flow_ids(index_text: str) -> set[str]:
    """FLOW 实现功能含入座/码牌/准备开始 → Logic 边界外，可免「覆盖:」。"""
    out: set[str] = set()
    for m in SPEC_ROW_RE.finditer(index_text or ""):
        sid, func = m.group(1), m.group(2)
        if sid.startswith("FLOW-") and LOGIC_OUT_FLOW_RE.search(func):
            out.add(sid)
    return out


def coverage_field_ids(text: str) -> set[str]:
    """只统计任务卡「覆盖:」字段，不含完成标准正文顺带提及。"""
    ids: set[str] = set()
    for m in COV_LINE_RE.finditer(text or ""):
        ids.update(REQ_RE.findall(m.group(1)))
    return ids


def _repo_from_here() -> Path:
    p = Path(__file__).resolve()
    for parent in p.parents:
        if (parent / "SKILL.md").is_file() and (parent / "xc" / "knowledge").is_dir():
            return parent
        if (parent / ".xflow" / "xc" / "knowledge").is_dir():
            return parent
    return p.parents[7]


def _xc_knowledge(repo: Path) -> Path:
    dsh = repo / "xc" / "knowledge"
    if dsh.is_dir():
        return dsh
    return repo / ".xflow" / "xc" / "knowledge"


def _xc_tools(repo: Path) -> Path:
    """DSH skill layout: ``<skill>/xc/tools``. xc-flow layout: ``<repo>/.xflow/xc/tools``."""
    dsh = repo / "xc" / "tools"
    if dsh.is_dir():
        return dsh
    return repo / ".xflow" / "xc" / "tools"


def _line_count(path: Path) -> int:
    text = _read(path)
    if not text:
        return 0
    return len(text.splitlines())


def _finding(
    code: str,
    level: str,
    face: str,
    principle: str,
    where: str,
    msg: str,
) -> dict:
    return {
        "code": code,
        "level": level,
        "face": face,
        "principle": principle,
        "where": where,
        "msg": msg,
    }


def probe_pipe_02(repo: Path, summary: dict | None = None) -> list[dict]:
    """Call existing profile-boundary; record LEAK into this report only."""
    import subprocess

    if summary is None:
        tools = _xc_tools(repo)
        script = tools / "tool-common-check-profile-boundary.py"
        if not script.is_file():
            return [
                _finding(
                    "PC-PIPE-02",
                    "P2",
                    "pipeline",
                    "P-02",
                    "tools/",
                    "profile-boundary 脚本不存在，跳过",
                )
            ]
        proc = subprocess.run(
            [sys.executable, str(script), "--tools-dir", str(tools)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        blob = (proc.stdout or "") + (proc.stderr or "")
        m = re.search(
            r"LEAK=(\d+)\s+LEAK_LEGACY=(\d+)\s+SUSPECT_FULL_IMPL=(\d+)", blob
        )
        if not m:
            return [
                _finding(
                    "PC-PIPE-02",
                    "P2",
                    "pipeline",
                    "P-02",
                    script.as_posix(),
                    "profile-boundary 输出无法解析",
                )
            ]
        summary = {
            "leak": int(m.group(1)),
            "leak_legacy": int(m.group(2)),
            "suspect": int(m.group(3)),
        }
    out: list[dict] = []
    leak = int(summary.get("leak", 0))
    legacy = int(summary.get("leak_legacy", 0))
    suspect = int(summary.get("suspect", 0))
    if leak:
        out.append(
            _finding(
                "PC-PIPE-02",
                "P1",
                "pipeline",
                "P-02",
                "tools/",
                "profile-boundary LEAK=%d（写入本报告，不改 boundary / 不进 G 闸门）" % leak,
            )
        )
    if legacy or suspect:
        out.append(
            _finding(
                "PC-PIPE-02",
                "P2",
                "pipeline",
                "P-02",
                "tools/",
                "profile-boundary LEAK_LEGACY=%d SUSPECT_FULL_IMPL=%d" % (legacy, suspect),
            )
        )
    return out


def _rel(repo: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def probe_pipe_03(repo: Path) -> list[dict]:
    """Hot-path size: *-short.md P1 >100; SKILL P2 >400; stage rules P2 >350."""
    out: list[dict] = []
    mahs = (
        _xc_knowledge(repo)
        / "frameworks"
        / "server"
        / "game-mahjong"
        / "base"
        / "mahs"
    )
    if mahs.is_dir():
        for path in sorted(mahs.glob("*-short.md")):
            n = _line_count(path)
            if n > 100:
                out.append(
                    _finding(
                        "PC-PIPE-03",
                        "P1",
                        "pipeline",
                        "P-06",
                        _rel(repo, path),
                        "写码短卡 %d 行 > 100（核心规则 HC-G5；细则须进 *-full，热路径只留禁令）"
                        % n,
                    )
                )
    skill_files = list((repo / "skills").glob("*/SKILL.md"))
    root_skill = repo / "SKILL.md"
    if root_skill.is_file():
        skill_files.append(root_skill)
    for path in sorted(skill_files):
        n = _line_count(path)
        if n > 400:
            out.append(
                _finding(
                    "PC-PIPE-03",
                    "P2",
                    "pipeline",
                    "P-06",
                    _rel(repo, path),
                    "SKILL.md %d 行 > 400（编排壳超限，拆到 profile rules/）" % n,
                )
            )
    tpl = _xc_knowledge(repo) / "template" / "game-mahjong"
    if tpl.is_dir():
        for path in sorted(tpl.glob("**/rules/**/*.md")):
            n = _line_count(path)
            if n > 350:
                out.append(
                    _finding(
                        "PC-PIPE-03",
                        "P2",
                        "pipeline",
                        "P-06",
                        _rel(repo, path),
                        "stage rules %d 行 > 350（按主题拆文件）" % n,
                    )
                )
    return out[:12]


def probe_pipe_04(repo: Path, profile: str) -> list[dict]:
    bundle = (
        _xc_knowledge(repo)
        / "template"
        / profile
        / "spec-check"
        / "bundle.yaml"
    )
    if bundle.is_file():
        return []
    return [
        _finding(
            "PC-PIPE-04",
            "P1",
            "pipeline",
            "P-07",
            "template/%s/spec-check/bundle.yaml" % profile,
            "spec-check 尚无 bundle.yaml（波次 2 落地后应消失）",
        )
    ]


_N_PENDING = re.compile(r"待确认\s*🔴\s*数\s*\|\s*(\d+)")
_REPLY_CELL = re.compile(r"待答复编号/定位\s*\|\s*(.+)")


def probe_art_04(
    phase: str, index_ids: set, union: set, exempt: set | None = None
) -> list[dict]:
    """编号并集：clarified/checked 不检；architected/detailed=P1；tasked/implemented=P0。"""
    if not index_ids:
        return []
    miss = sorted(index_ids - union - (exempt or set()))
    if not miss:
        return []
    if phase in {"tasked", "implemented"}:
        level = "P0"
    elif phase in {"architected", "detailed"}:
        level = "P1"
    else:
        return []
    shown = ", ".join(miss[:12]) + ("…" if len(miss) > 12 else "")
    return [
        _finding(
            "PC-ART-04",
            level,
            "artifact",
            "P-04",
            "spec_index.md",
            "编号并集未覆盖 %d 条：%s" % (len(miss), shown),
        )
    ]


def probe_art_08_design(
    phase: str, index_ids: set, design_ids: set, exempt: set | None = None
) -> list[dict]:
    """design 单层缺口：detailed 起 P1；不升 P0；禁止为凑号新开 M 文件。"""
    if phase not in {"detailed", "tasked", "implemented"}:
        return []
    miss = sorted(index_ids - design_ids - (exempt or set()))
    if not miss:
        return []
    shown = ", ".join(miss[:12]) + ("…" if len(miss) > 12 else "")
    return [
        _finding(
            "PC-ART-08",
            "P1",
            "artifact",
            "P-04",
            "design/server",
            "design 单层未挂 %d 条（P1，名词/已有 Step 指向即可，禁为凑号新开 M 文件）：%s"
            % (len(miss), shown),
        )
    ]


def probe_art_09_task_cov(
    phase: str, index_ids: set, task_cov_ids: set, exempt: set | None = None
) -> list[dict]:
    """task「覆盖:」字段：与 check_task_md 对齐；tasked/implemented=P0。"""
    if phase not in {"tasked", "implemented"}:
        return []
    required = {
        s for s in index_ids if s.split("-", 1)[0] in TASK_COV_PREFIXES
    }
    miss = sorted(required - task_cov_ids - (exempt or set()))
    if not miss:
        return []
    shown = ", ".join(miss[:12]) + ("…" if len(miss) > 12 else "")
    return [
        _finding(
            "PC-ART-09",
            "P0",
            "artifact",
            "P-04",
            "task_server.md",
            "task「覆盖:」缺 %d 条（语义豁免入座/码牌/准备开始；挂已有卡 ≤5/卡）：%s"
            % (len(miss), shown),
        )
    ]


def probe_art_10_freshness(mod: Path) -> list[dict]:
    """上次 mark_phase 戳 vs 当前产物；P1 WARN，不升 P0、不回退 phase。"""
    try:
        af = _load_artifact_freshness()
    except Exception:
        return []
    if af is None:
        return []
    warns = af.freshness_warnings(mod)
    if not warns:
        return []
    return [
        _finding(
            "PC-ART-10",
            "P1",
            "artifact",
            "P-03",
            "runtime/artifact_stamps.json",
            warns[0],
        )
    ]


def _load_artifact_freshness():
    root = _repo_from_here()
    path = _xc_tools(root) / "common" / "tool-common-artifact-freshness.py"
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("artifact_freshness", path)
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def probe_art_06(report: str, hld: str) -> list[dict]:
    """报告写「未进 HLD」，但窗口内编号已出现在 hld → 报告过期。不写死某条 CFG/FAN。"""
    if not report or not hld or not UNFROZEN_CLAIM.search(report):
        return []
    stale: list[str] = []
    seen: set[str] = set()
    for m in UNFROZEN_CLAIM.finditer(report):
        window = report[max(0, m.start() - 240) : m.end() + 240]
        for sid in REQ_RE.findall(window):
            if sid in hld and sid not in seen:
                seen.add(sid)
                stale.append(sid)
    if not stale:
        return []
    return [
        _finding(
            "PC-ART-06",
            "P1",
            "artifact",
            "P-07",
            "spec_check_report.md",
            "报告仍写「未进 HLD」，但 hld 已引用 %s（报告过期）"
            % ", ".join(stale[:8]),
        )
    ]


def probe_art_07(index: str, report: str) -> list[dict]:
    """对账报告头部 N 与「待答复」列；index 里金币场条文「待确认」不算 spec-check 待答复。"""
    del index  # 条文里的「待确认」不是校验待答复
    if not report:
        return []
    n_m = _N_PENDING.search(report)
    n = int(n_m.group(1)) if n_m else None
    r_m = _REPLY_CELL.search(report)
    reply = (r_m.group(1).strip() if r_m else "")
    reply_norm = reply.strip("`").strip()
    unanswered = bool(reply_norm) and not reply_norm.startswith("无")
    if n == 0 and unanswered:
        return [
            _finding(
                "PC-ART-07",
                "P1",
                "artifact",
                "P-07",
                "spec_check_report.md",
                "报告待确认 🔴 数为 0，但待答复编号仍有内容：%s" % reply_norm[:80],
            )
        ]
    return []


def _findings_pipeline(repo: Path) -> list[dict]:
    out: list[dict] = []
    for rel in DRIFT_SCAN:
        path = repo / rel
        text = _read(path)
        if not text:
            out.append(
                {
                    "code": "PC-PIPE-01",
                    "level": "P2",
                    "face": "pipeline",
                    "principle": "P-06",
                    "where": rel,
                    "msg": "文件不存在，跳过口径扫描",
                }
            )
            continue
        for phrase in DRIFT_PHRASES:
            if phrase in text:
                out.append(
                    {
                        "code": "PC-PIPE-01",
                        "level": "P1",
                        "face": "pipeline",
                        "principle": "P-04",
                        "where": rel,
                        "msg": "麻将热路径写死「%s」；类数应以 profile bundle 为准（麻将 7 类）"
                        % phrase,
                    }
                )
    out.extend(probe_pipe_02(repo))
    out.extend(probe_pipe_03(repo))
    out.extend(probe_pipe_04(repo, "game-mahjong"))
    return out


def _findings_artifact(mod: Path, expect_phase: str = "") -> list[dict]:
    out: list[dict] = []
    if not mod.is_dir():
        out.append(
            {
                "code": "PC-ART-01",
                "level": "P0",
                "face": "artifact",
                "principle": "P-03",
                "where": str(mod),
                "msg": "module 目录不存在",
            }
        )
        return out

    change = mod.parent / "change.yaml"
    phase = (expect_phase or "").strip()
    if not phase:
        m = PHASE_RE.search(_read(change))
        if m:
            phase = m.group(1).strip().strip("'\"")

    has_hld = (mod / "hld.md").is_file()
    has_task = (mod / "task_server.md").is_file() or (mod / "task.md").is_file()
    if phase in {"architected", "detailed", "tasked", "implemented"} and not has_hld:
        out.append(
            {
                "code": "PC-ART-01",
                "level": "P0",
                "face": "artifact",
                "principle": "P-03",
                "where": "hld.md",
                "msg": "phase=%s 但缺少 hld.md" % phase,
            }
        )
    if phase in {"tasked", "implemented"} and not has_task:
        out.append(
            {
                "code": "PC-ART-01",
                "level": "P0",
                "face": "artifact",
                "principle": "P-08",
                "where": "task_server.md",
                "msg": "phase=%s 但缺少 task_server.md/task.md" % phase,
            }
        )

    hld = _read(mod / "hld.md")
    if hld:
        if not FREEZE_MSG.search(hld):
            out.append(
                {
                    "code": "PC-ART-02",
                    "level": "P0",
                    "face": "artifact",
                    "principle": "P-03",
                    "where": "hld.md",
                    "msg": "未找到消息冻结表标题",
                }
            )
        if not FREEZE_CFG.search(hld):
            out.append(
                {
                    "code": "PC-ART-02",
                    "level": "P0",
                    "face": "artifact",
                    "principle": "P-03",
                    "where": "hld.md",
                    "msg": "未找到配置 key 冻结表标题",
                }
            )
        if not MERMAID.search(hld):
            out.append(
                {
                    "code": "PC-ART-02",
                    "level": "P1",
                    "face": "artifact",
                    "principle": "P-03",
                    "where": "hld.md",
                    "msg": "§5 未见 mermaid",
                }
            )

    proto_dir = mod / "protocol"
    if proto_dir.is_dir():
        for proto in proto_dir.glob("*_protocol.proto"):
            body = _read(proto)
            msgs = MSG_RE.findall(body)
            # 空壳：无 message 却 import 父协议
            if len(msgs) == 0 and IMPORT_RE.search(body):
                out.append(
                    {
                        "code": "PC-ART-03",
                        "level": "P0",
                        "face": "artifact",
                        "principle": "P-01",
                        "where": proto.name,
                        "msg": "玩法空壳 proto 禁止 import 父协议",
                    }
                )

    index = _read(mod / "spec_index.md")
    index_ids = _ids(index)
    exempt = logic_out_flow_ids(index)
    design_text = _read(mod / "design_server.md")
    ddir = mod / "design" / "server"
    if ddir.is_dir():
        for f in ddir.glob("*.md"):
            design_text += "\n" + _read(f)
    task_text = _read(mod / "task_server.md") + "\n" + _read(mod / "task.md")
    hld_ids = _ids(hld)
    des_ids = _ids(design_text)
    task_ids = _ids(task_text)
    task_cov_ids = coverage_field_ids(task_text)
    union = (hld_ids | des_ids | task_ids) & index_ids
    out.extend(probe_art_04(phase, index_ids, union, exempt))
    out.extend(probe_art_08_design(phase, index_ids, des_ids & index_ids, exempt))
    if has_task:
        out.extend(
            probe_art_09_task_cov(
                phase, index_ids, task_cov_ids & index_ids, exempt
            )
        )
    if hld and index_ids:
        ratio = len(hld_ids & index_ids) / float(len(index_ids))
        if ratio < 0.80 and "SPEC 追溯" not in hld:
            out.append(
                {
                    "code": "PC-ART-05",
                    "level": "P1",
                    "face": "artifact",
                    "principle": "P-04",
                    "where": "hld.md",
                    "msg": "HLD 单层引用率 %.0f%% < 80%% 且无 SPEC 追溯附录"
                    % (ratio * 100),
                }
            )

    report = _read(mod / "spec_check_report.md")
    out.extend(probe_art_06(report, hld))
    out.extend(probe_art_07(index, report))
    out.extend(probe_art_10_freshness(mod))

    # attach stats on a synthetic info row via extra dict keys for the report footer
    out.append(
        {
            "code": "PC-ART-STAT",
            "level": "INFO",
            "face": "artifact",
            "principle": "P-04",
            "where": "spec_index.md",
            "msg": (
                "index=%d hld=%d design=%d task_cov=%d union=%d; "
                "design_miss=%d task_cov_miss=%d exempt=%d"
                % (
                    len(index_ids),
                    len(hld_ids & index_ids),
                    len(des_ids & index_ids),
                    len(task_cov_ids & index_ids),
                    len(union),
                    len(index_ids - des_ids - exempt),
                    len(
                        {
                            s
                            for s in index_ids
                            if s.split("-", 1)[0] in TASK_COV_PREFIXES
                        }
                        - task_cov_ids
                        - exempt
                    ),
                    len(exempt),
                )
            ),
            "stat": True,
        }
    )
    return out


def _write_report(
    dest: Path,
    module: str,
    profile: str,
    mode: str,
    block: bool,
    findings: list[dict],
) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    real = [f for f in findings if not f.get("stat")]
    stats = [f for f in findings if f.get("stat")]
    p0 = sum(1 for f in real if f["level"] == "P0")
    p1 = sum(1 for f in real if f["level"] == "P1")
    p2 = sum(1 for f in real if f["level"] == "P2")
    now = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        "# %s 原则校验报告（principle-check）" % module,
        "",
        "> 横切（common）：不替代 G1–G10。默认不阻断 mark_phase。规则见 `common/principle-check/rules/`。",
        "",
        "## 0. 元信息",
        "",
        "| 项 | 值 |",
        "| --- | --- |",
        "| module | `%s` |" % module,
        "| profile | `%s` |" % profile,
        "| mode | `%s` |" % mode,
        "| 时间 | `%s` |" % now,
        "| block-on-p0 | `%s` |" % ("yes" if block else "no"),
        "",
        "## 1. 总览",
        "",
        "| 级 | 条数 |",
        "| --- | --- |",
        "| P0 | %d |" % p0,
        "| P1 | %d |" % p1,
        "| P2 | %d |" % p2,
        "| 合计 | %d |" % (p0 + p1 + p2),
        "",
        "## 2. 问题清单",
        "",
        "| 序号 | 码 | 级 | 面 | 原则 | 定位 | 问题 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    if not real:
        lines.append("| — | — | — | — | — | — | 无 |")
    else:
        for i, f in enumerate(real, 1):
            lines.append(
                "| %d | `%s` | %s | %s | %s | `%s` | %s |"
                % (i, f["code"], f["level"], f["face"], f["principle"], f["where"], f["msg"])
            )
    lines.extend(["", "## 3. Artifact 摘要", ""])
    if stats:
        lines.append("- %s" % stats[0]["msg"])
    else:
        lines.append("- （本 mode 未扫产物）")
    lines.append("")
    dest.write_text("\n".join(lines), encoding="utf-8")
    score = dest.with_name("score.yaml")
    score.write_text(
        "p0: %d\np1: %d\np2: %d\nmodule: %s\nmode: %s\n" % (p0, p1, p2, module, mode),
        encoding="utf-8",
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="game-mahjong principle-check")
    ap.add_argument("--module", default="")
    ap.add_argument("--module-dir", default="")
    ap.add_argument("--profile", default="game-mahjong")
    ap.add_argument("--mode", choices=["pipeline", "artifact", "all"], default="all")
    ap.add_argument("--block-on-p0", action="store_true")
    ap.add_argument(
        "--expect-phase",
        default="",
        help="按即将写入的 phase 评产物 P0（写 phase 前硬拦用）",
    )
    ap.add_argument("--repo", default="")
    args = ap.parse_args(argv)

    repo = Path(args.repo).resolve() if args.repo else _repo_from_here()
    b = _bootstrap()
    if args.module_dir:
        mod = b.layout_path(args.module_dir) if b is not None else Path(args.module_dir)
        if not mod.is_absolute():
            mod = repo / mod
    elif args.module:
        if b is not None:
            mod = b.workspace_dir("xtemp") / args.module
        else:
            mod = repo / ".xflow" / "xc" / "xtemp" / args.module
    else:
        print("[ERR] need --module or --module-dir", flush=True)
        return 2
    module = args.module or mod.name

    findings: list[dict] = []
    if args.mode in ("pipeline", "all"):
        findings.extend(_findings_pipeline(repo))
    if args.mode in ("artifact", "all"):
        findings.extend(_findings_artifact(mod, args.expect_phase))

    dest = mod / "runtime" / "principle_check" / "report.md"
    _write_report(dest, module, args.profile, args.mode, args.block_on_p0, findings)
    real = [f for f in findings if not f.get("stat")]
    p0 = sum(1 for f in real if f["level"] == "P0")
    p1 = sum(1 for f in real if f["level"] == "P1")
    p2 = sum(1 for f in real if f["level"] == "P2")
    print(
        "[principle-check] %s mode=%s P0=%d P1=%d P2=%d report=%s"
        % (module, args.mode, p0, p1, p2, dest.as_posix()),
        flush=True,
    )
    if args.block_on_p0 and p0:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
