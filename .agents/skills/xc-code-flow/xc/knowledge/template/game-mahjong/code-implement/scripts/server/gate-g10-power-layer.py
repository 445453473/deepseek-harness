# @xc.asset id: gate-g10-power-layer
# @layer: gate
# @stage: ci
# @profile: game-mahjong
# @purpose: gate-g10-power-layer
# @owners: template/game-mahjong

# -*- coding: utf-8 -*-
"""G10 权限分层（系列无关）：单动作/胡权进各 Step::Judge，禁止 Action 再裁 kPowerId*。

规则见 step-types-short §3.1。模式检测：
  - power &= ~kPowerId*
  - 常见 Judge 钩子误进 Action
  - 自造 FilterCombos/CollectActions/BuildPower/DispatchActions/OnNoResponse
  - Action 内 GetSuitCount/IsWan（缺一色误滤；应 InitSuits）
  - GetPowerAndCombs 仅 just_play 窗口守卫 + 排除出牌座 + Parent（无跨动作差异）
扫描 --touched 及兄弟 action 文件；FAIL → rewrite_task。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

# Action 内禁止用 &= ~ 裁掉单动作/胡权
POWER_STRIP = re.compile(
    r"power\s*&=\s*~?\s*(?:"
    r"kPowerIdHu\b|"
    r"kPowerIdChow\b|"
    r"kPowerIdPung\b|"
    r"kPowerIdKong\b|"
    r"\([^)]*\b(?:kPowerIdHu|kPowerIdChow|kPowerIdPung|kPowerIdKong)\b[^)]*\))"
)

# Action 内禁止出现应落在各 Judge / HuStep 的规则钩子
ACTION_FORBIDDEN_HOOK = re.compile(
    r"\b(?:"
    r"IsFangChongOpen|"
    r"YouCaiBiKaoXiang|"
    r"GetYouCaiBiKaoXiang|"
    r"ZhiPengBuChi|"
    r"GetZhiPengBuChi|"
    r"IsShouZhuangBlock|"
    r"GetShouZhuang|"
    r"IsPiaoBlockOther|"
    r"GetPiaoSeat|"
    r"kMahStateCKong"  # 暗杠不可抢属胡权
    r")\b"
)

# 框架 ActionStep 无此 API；自造后无人调用（design 曾诱发出）
INVENTED_ACTION_API = re.compile(
    r"\b(?:FilterCombos|CollectActions|BuildPower|DispatchActions|OnNoResponse)\s*\("
)

# 缺一色应在 InitSuits 去墙；Action 再 IsWan/GetSuitCount 剔花色无效且误分层
QUE_YI_SE_IN_ACTION = re.compile(
    r"\bGetSuitCount\s*\(|\bIsWan\s*\("
)

# DealTimeOutAction：非 trust/bot 早退 return，却无 MsgCancel/代打 → 真人超时卡桌
DEAL_TIMEOUT_FN = re.compile(
    r"bool\s+(?P<cls>\w+)::DealTimeOutAction\s*\((?P<args>[^)]*)\)\s*"
    r"(?:override\s*)?\{(?P<body>.*?)^\}",
    re.S | re.M,
)
TIMEOUT_HUMAN_EARLY = re.compile(
    r"(?:!GetSvrData\(\)->GetTrust\s*\(|GetTrust\s*\([^)]*\)\s*==\s*false|"
    r"!GetTrust\s*\()"
    r"[^;]{0,200}?"
    r"(?:!GetSvrData\(\)->GetIsBotAuto\s*\(|GetIsBotAuto\s*\([^)]*\)\s*==\s*false|"
    r"!GetIsBotAuto\s*\()?"
    r"[^;]{0,200}?return\s+true\s*;",
    re.S,
)
TIMEOUT_CANCEL_OR_PLAY = re.compile(
    r"\bMsgCancel\b|\bMsgPlayC\b|\bHandleMessage\s*\(",
    re.I,
)

# 冗余窗口守卫：仅 just_play 校验 + 排除出牌座 + 父类聚合（无跨动作差异）
GET_POWER_FN = re.compile(
    r"bool\s+(?P<cls>\w+)::GetPowerAndCombs\s*\((?P<args>[^)]*)\)\s*"
    r"(?:override\s*)?\{(?P<body>.*?)^\}",
    re.S | re.M,
)
WINDOW_GUARD = re.compile(
    r"\bGetJustPlay(?:Seat)?\s*\(|\bjust_play_(?:seat|mah)\b",
    re.I,
)
EXCLUDE_PLAY_SEAT = re.compile(
    r"\bseat\s*==\s*\w*just_play\w*|\b\w*just_play\w*\s*==\s*seat",
    re.I,
)
PARENT_GET_POWER = re.compile(
    r"\b(?:ActionStep|\w+ActionStep|\w+)::GetPowerAndCombs\s*\(",
)
# 真跨动作差异标记（有则不算冗余窗口守卫；排除 power=kPowerIdNone 初始化）
CROSS_POWER_MARK = re.compile(
    r"power\s*&=\s*|"
    r"power\s*=\s*kPowerId(?!None)\w*|"
    r"\bMUST_HU\b|\bHouSiZhang\b|\bBiHu\b|"
    r"\bGetIsHou|\bkNIFEx|"
    r"\bForceHu\b|\ball\s*jokers\b|"
    r"\bFilterCombos\b|\bCollectActions\b",
    re.I,
)

ACTION_FILE = re.compile(
    r"(?:common_game_com_action|game_com_action|"
    r"common_game_action_step|game_action_step)\.(cpp|h)$",
    re.I,
)
SENSITIVE = re.compile(
    r"(?:com_action|com_hu|com_chow|com_pung|com_kong|"
    r"action_step|hu_step|chow_step|pung_step|kong_step|"
    r"m_kong|c_kong|t_kong)\.(h|cpp)$",
    re.I,
)


def _norm(p: str) -> str:
    n = p.replace("\\", "/").lstrip("\ufeff")
    while n.startswith("./"):
        n = n[2:]
    return n


def _read(fp: Path) -> str:
    if not fp.is_file():
        return ""
    return fp.read_text(encoding="utf-8", errors="replace")


def _touched_list(path: Path) -> List[str]:
    return [
        _norm(ln)
        for ln in path.read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]


def _resolve(repo: Path, rel: str) -> Path:
    fp = Path(rel)
    return fp if fp.is_absolute() else repo / rel


def _find_action_siblings(touched: List[str], repo: Path) -> Dict[str, Path]:
    out: Dict[str, Path] = {}
    dirs: Set[Path] = set()
    for rel in touched:
        fp = _resolve(repo, rel)
        if fp.is_file():
            dirs.add(fp.parent)
        # walk up to common_game/com_game
        parts = Path(_norm(rel)).parts
        for name in ("com_game", "common_game"):
            if name in parts:
                idx = parts.index(name)
                # prefer …/common_game/com_game
                if name == "common_game" and idx + 1 < len(parts) and parts[idx + 1] == "com_game":
                    dirs.add(repo.joinpath(*parts[: idx + 2]))
                dirs.add(repo.joinpath(*parts[: idx + 1]))
    names = (
        "common_game_com_action.cpp",
        "common_game_com_action.h",
        "game_com_action.cpp",
        "game_com_action.h",
        # 遗留旧名（迁移期仍扫）
        "common_game_action_step.cpp",
        "common_game_action_step.h",
        "game_action_step.cpp",
        "game_action_step.h",
    )
    for d in dirs:
        for name in names:
            cand = d / name
            if cand.is_file():
                try:
                    key = _norm(str(cand.relative_to(repo)))
                except ValueError:
                    key = _norm(str(cand))
                out[key] = cand
            # parent com_game from nested
            if d.name != "com_game" and (d / "com_game").is_dir():
                cand2 = d / "com_game" / name
                if cand2.is_file():
                    try:
                        key = _norm(str(cand2.relative_to(repo)))
                    except ValueError:
                        key = _norm(str(cand2))
                    out[key] = cand2
    return out


def _line_is_comment(text: str, pos: int) -> bool:
    line_start = text.rfind("\n", 0, pos) + 1
    line_end = text.find("\n", pos)
    if line_end < 0:
        line_end = len(text)
    line = text[line_start:line_end].strip()
    return line.startswith("//") or line.startswith("/*") or line.startswith("*")


def check_thin_window_get_power(text: str, rel: str, errs: List[str]) -> None:
    """GetPowerAndCombs 仅窗口守卫 + Parent → FAIL（应删 override）。"""
    if not rel.endswith(".cpp"):
        return
    if not re.search(r"action", Path(rel).name, re.I):
        return
    for m in GET_POWER_FN.finditer(text):
        body = m.group("body")
        if not PARENT_GET_POWER.search(body):
            continue
        if CROSS_POWER_MARK.search(body):
            continue
        has_window = bool(WINDOW_GUARD.search(body))
        has_exclude = bool(EXCLUDE_PLAY_SEAT.search(body))
        if not (has_window or has_exclude):
            continue
        errs.append(
            "G10_ACTION_THIN_WINDOW_GET_POWER: %s %s::GetPowerAndCombs only "
            "guards just_play / excludes play seat then calls parent; delete "
            "override — per-power limits belong in Judge "
            "(step-types-short §3 / §3.1)"
            % (rel, m.group("cls"))
        )


def check_action_text(text: str, rel: str, errs: List[str]) -> None:
    if not text or not ACTION_FILE.search(rel.replace("\\", "/")):
        # still allow check if filename matches loosely
        if not re.search(r"action", rel, re.I):
            return
    if not rel.endswith(".cpp") and not rel.endswith(".h"):
        return
    # 只严扫 .cpp 实现（头文件声明 IsFangChongOpen 也禁）
    for m in POWER_STRIP.finditer(text):
        errs.append(
            "G10_ACTION_POWER_STRIP: %s masks %s in Action; put rule in "
            "Chow/Pung/MKong/HuStep::Judge instead (step-types-short §3.1)"
            % (rel, m.group(0).replace("\n", " ")[:80])
        )
    if re.search(r"action", Path(rel).name, re.I):
        for m in ACTION_FORBIDDEN_HOOK.finditer(text):
            if _line_is_comment(text, m.start()):
                continue
            errs.append(
                "G10_ACTION_JUDGE_HOOK: %s uses %s in Action; move to "
                "corresponding Step::Judge / HuStep (step-types-short §3.1)"
                % (rel, m.group(0))
            )
        for m in INVENTED_ACTION_API.finditer(text):
            if _line_is_comment(text, m.start()):
                continue
            errs.append(
                "G10_ACTION_INVENTED_API: %s defines/calls %s; framework has no "
                "such hook — override GetPowerAndCombs / DealTimeOutAction / "
                "DoActionEnd instead (step-types-short §3.1)"
                % (rel, m.group(0).rstrip("("))
            )
        # 缺一色误滤：仅扫 .cpp 实现
        if rel.endswith(".cpp"):
            for m in QUE_YI_SE_IN_ACTION.finditer(text):
                if _line_is_comment(text, m.start()):
                    continue
                errs.append(
                    "G10_ACTION_QUE_YI_SE: %s uses %s in Action; missing-suit "
                    "belongs to InitSuits wall — do not re-filter suits here "
                    "(step-types-short §3.1)"
                    % (rel, m.group(0).rstrip("("))
                )
            check_thin_window_get_power(text, rel, errs)
            check_timeout_human_early_return(text, rel, errs)


def check_timeout_human_early_return(text: str, rel: str, errs: List[str]) -> None:
    """真人超时必须 MsgCancel/代打；禁止 !trust && !bot 分支直接 return true。"""
    if not rel.endswith(".cpp"):
        return
    for m in DEAL_TIMEOUT_FN.finditer(text):
        body = m.group("body")
        # 典型坏分支：if (!GetTrust && !GetIsBotAuto) { ... return true; } 且分支内无发包
        for bm in re.finditer(
            r"if\s*\(\s*!GetSvrData\(\)->GetTrust\s*\([^)]*\)\s*&&\s*"
            r"!GetSvrData\(\)->GetIsBotAuto\s*\([^)]*\)\s*\)\s*\{(?P<br>[^}]{0,500})\}",
            body,
            re.S,
        ):
            br = bm.group("br")
            if re.search(r"\breturn\s+true\s*;", br) and not TIMEOUT_CANCEL_OR_PLAY.search(
                br
            ):
                errs.append(
                    "G10_TIMEOUT_HUMAN_EARLY_RETURN: %s %s::DealTimeOutAction "
                    "non-trust/non-bot branch returns true without MsgCancel/MsgPlayC — "
                    "human timeout stalls (step-types-short §3.1 / FLOW timeout=pass)"
                    % (rel, m.group("cls"))
                )
                break


def check(touched: List[str], repo: Path) -> List[str]:
    errs: List[str] = []
    if not touched:
        return []
    sensitive = [p for p in touched if SENSITIVE.search(p)]
    if not sensitive:
        return []

    targets: Dict[str, Path] = {}
    for rel in touched:
        if ACTION_FILE.search(rel) or re.search(r"action_step\.(cpp|h)$", rel, re.I):
            targets[rel] = _resolve(repo, rel)
    targets.update(_find_action_siblings(touched, repo))

    for rel, fp in targets.items():
        check_action_text(_read(fp), rel, errs)

    seen: Set[str] = set()
    uniq: List[str] = []
    for e in errs:
        if e not in seen:
            seen.add(e)
            uniq.append(e)
    return uniq


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="gate-g10-power-layer")
    p.add_argument("--task-card", required=True)
    p.add_argument("--touched", required=True)
    p.add_argument("--repo-root", default=".")
    p.add_argument("--out", default=None)
    args = p.parse_args(argv)

    task_id = None
    if yaml is not None and Path(args.task_card).is_file():
        try:
            data = yaml.safe_load(Path(args.task_card).read_text(encoding="utf-8")) or {}
            task = data["tasks"][0] if "tasks" in data else data
            task_id = task.get("task_id") or task.get("id")
        except Exception:
            pass

    touched = _touched_list(Path(args.touched))
    repo = Path(args.repo_root)
    errors = check(touched, repo)
    result = {
        "gate_id": "G10",
        "status": "FAIL" if errors else "PASS",
        "task_id": task_id,
        "errors": [{"code": "G10", "message": e} for e in errors],
        "next_action": "rewrite_task" if errors else "continue",
    }
    if args.out:
        Path(args.out).write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    for e in errors:
        print("[FAIL] %s" % e, flush=True)
    if errors:
        print("FAIL G10_POWER_LAYER (%d)" % len(errors), flush=True)
        return 1
    print("OK G10_POWER_LAYER", flush=True)
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.exit(main())
    # no-arg：自检
    bad = """
bool A::GetPowerAndCombs(int16_t seat, int16_t& power, TCombs& combs) {
  if (GetSvrCfg()->GetZhiPengBuChi()) { power &= ~kPowerIdChow; }
  if (!IsFangChongOpen(seat)) { power &= ~kPowerIdHu; }
  return power > 0;
}
"""
    e: List[str] = []
    check_action_text(bad, "common_game/com_game/common_game_com_action.cpp", e)
    assert any("G10_ACTION_POWER_STRIP" in x for x in e), e
    assert any("G10_ACTION_JUDGE_HOOK" in x for x in e), e
    good = """
bool A::GetPowerAndCombs(int16_t seat, int16_t& power, TCombs& combs) {
  if (!ActionStep::GetPowerAndCombs(seat, power, combs)) { return false; }
  // 跨动作：后四张必胡
  if (GetSvrCfg()->GetIsHouSiZhangBiHu() && (power & kPowerIdHu) && CountWalls() < MUST_HU_WALL_COUNT) {
    power = kPowerIdHu;
  }
  return power > 0;
}
"""
    e2: List[str] = []
    check_action_text(good, "common_game/com_game/common_game_com_action.cpp", e2)
    assert not e2, e2
    invented = """
void A::FilterCombos(int16_t seat, TCombs& c) { if (GetSuitCount()==2) IsWan(1); }
void A::OnNoResponse() {}
"""
    e3: List[str] = []
    check_action_text(invented, "common_game/com_game/common_game_com_action.cpp", e3)
    assert any("G10_ACTION_INVENTED_API" in x for x in e3), e3
    assert any("G10_ACTION_QUE_YI_SE" in x for x in e3), e3
    thin = """
bool CommonGameActionStep::GetPowerAndCombs(int16_t seat, int16_t& power, TCombs& combs) {
  TMah just_play_mah = GetSvrData()->GetJustPlay();
  int16_t just_play_seat = GetSvrData()->GetJustPlaySeat();
  if (just_play_mah == MV_NONE || just_play_seat < 0) { return false; }
  if (seat == just_play_seat) { return false; }
  return ActionStep::GetPowerAndCombs(seat, power, combs);
}
"""
    e4: List[str] = []
    check_action_text(thin, "common_game/com_game/common_game_com_action.cpp", e4)
    assert any("G10_ACTION_THIN_WINDOW_GET_POWER" in x for x in e4), e4
    timeout_bad = """
bool CommonGameActionStep::DealTimeOutAction(int16_t seat) {
    if (Step::DealTimeOutAction(seat)) { return true; }
    if (!GetSvrData()->GetTrust(seat) && !GetSvrData()->GetIsBotAuto(seat)) {
        LOGD("skip");
        return true;
    }
    return true;
}
"""
    e5: List[str] = []
    check_action_text(timeout_bad, "common_game/com_game/common_game_com_action.cpp", e5)
    assert any("G10_TIMEOUT_HUMAN_EARLY_RETURN" in x for x in e5), e5
    timeout_ok = """
bool CommonGameActionStep::DealTimeOutAction(int16_t seat) {
    if (!GetSvrData()->GetTrust(seat) && !GetSvrData()->GetIsBotAuto(seat)) {
        lml_protocol::MsgCancel req;
        HandleMessage(seat, lml_protocol::MsgCancel::ID, req.SerializeAsString(), 0);
        return true;
    }
    return ActionStep::DealTimeOutAction(seat);
}
"""
    e6: List[str] = []
    check_action_text(timeout_ok, "common_game/com_game/common_game_com_action.cpp", e6)
    assert not any("G10_TIMEOUT_HUMAN_EARLY_RETURN" in x for x in e6), e6
    print("self-check OK", flush=True)
    sys.exit(0)
