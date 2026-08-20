# @xc.asset id: _proto_outlet_layer
# @layer: gate
# @stage: ci
# @profile: game-mahjong
# @purpose: Context Send/Fill layer must match proto message ownership
# @owners: template/game-mahjong

# -*- coding: utf-8 -*-
"""协议出口落点必须与 message 所在 proto 层一致（全量，不限结算）。

规则（fw-mah-context-short §7 proto-layer）：
- `message MsgXxx` 定义在 `common_game/protocol/*.proto`
  → **默认** `Send*` / `FillMsg*` / `SendSceneOnRelink*` 实装在 `CommonGameContext`
    （Fill+Send 真组包；禁 LOG-only /「实装见 GameContext」虚桥交差）
  → **允许**玩法 `GameContext` 对上述虚方法 **② override**（特殊玩法改组包/发送）；
    前提是 common 已有真实装，且 common 声明为 `virtual`（或 `=0` 逼 override）
  → **禁止**玩法成为该系列 Msg 的**唯一**真实装
- 仅定义在 `*_server/protocol/*.proto`
  → 实装在玩法 `GameContext`；common 宜 `=0`，禁 LOG-only 虚桥独扛

仅检查「至少一侧 Context 已出现对应 Send/Fill」的 message（避免对嵌套结构体误报）。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

MSG_DEF = re.compile(r"\bmessage\s+(Msg\w+)\b")
# Context 协议出口方法
OUTLET_FN = re.compile(
    r"(?:void|bool)\s+(?P<cls>\w+)::"
    r"(?P<meth>(?:SendSceneOnRelink\w+|Send\w+|FillMsg\w+))\s*"
    r"\((?P<args>[^)]*)\)\s*(?:override\s*)?\{(?P<body>.*?)^\}",
    re.S | re.M,
)
OUTLET_DECL = re.compile(
    r"\b(?P<virt>virtual\s+)?(?:void|bool)\s+"
    r"(?P<meth>(?:SendSceneOnRelink\w+|Send\w+|FillMsg\w+))\s*\([^;]*\)\s*"
    r"(?P<suffix>(?:override\s*)?(?:=\s*0\s*)?)\s*;",
)
REAL_MARK = re.compile(
    r"\b(?:FillMsg\w*|SendMessage|SendScene)\s*\(",
    re.I,
)
LOG_ONLY_BODY = re.compile(
    r"^(?:(?://[^\n]*\n)|(?:/\*.*?\*/)|(?:\(void\)\s*\w+\s*;)|"
    r"(?:LOG[DIWE]\s*\([\s\S]*?\)\s*;)|\s)*$",
    re.S,
)
# 跳过明显非 S→C 主袋 / 嵌套件（无独立 Send 出口）
SKIP_MSG = re.compile(
    r"^Msg(?:None|Empty)|Item$|Info$|Entry$|Pair$|Count$|Level$",
    re.I,
)


def _norm(p: str) -> str:
    n = p.replace("\\", "/").lstrip("\ufeff")
    while n.startswith("./"):
        n = n[2:]
    return n


def series_root_from_paths(paths: List[str], repo: Path) -> Optional[Path]:
    for rel in paths:
        parts = Path(_norm(rel)).parts
        for i, part in enumerate(parts):
            if part.startswith("game_") and part != "game-mahjong":
                cand = repo.joinpath(*parts[: i + 1])
                if cand.is_dir():
                    return cand
    return None


def msg_candidate_methods(msg: str) -> Set[str]:
    """MsgGameConfig → SendGameConfig/FillMsgGameConfig；MsgRelinkOnAction → SendSceneOnRelinkAction。"""
    if not msg.startswith("Msg"):
        return set()
    rest = msg[3:]
    out = {f"Send{rest}", f"FillMsg{rest}"}
    m = re.match(r"RelinkOn(.+)$", rest)
    if m:
        out.add(f"SendSceneOnRelink{m.group(1)}")
        out.add(f"FillMsgRelinkOn{m.group(1)}")
    return out


def collect_msg_owners(series_root: Path) -> Dict[str, str]:
    """msg_name → 'common'|'game'（两侧都有定义时 common 优先）。"""
    owners: Dict[str, str] = {}
    proto_dirs: List[Tuple[str, Path]] = []
    cg = series_root / "common_game" / "protocol"
    if cg.is_dir():
        proto_dirs.append(("common", cg))
    for d in sorted(series_root.glob("*_server")):
        pd = d / "protocol"
        if pd.is_dir():
            proto_dirs.append(("game", pd))
    for layer, pd in proto_dirs:
        for proto in sorted(pd.glob("*.proto")):
            try:
                text = proto.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for m in MSG_DEF.finditer(text):
                name = m.group(1)
                if SKIP_MSG.search(name):
                    continue
                if name not in owners or layer == "common":
                    owners[name] = layer
    return owners


def _is_real_body(body: str) -> bool:
    if not body or LOG_ONLY_BODY.match(body.strip()):
        return False
    return bool(REAL_MARK.search(body))


def _is_log_only_body(body: str) -> bool:
    if not body:
        return True
    if REAL_MARK.search(body):
        return False
    return bool(LOG_ONLY_BODY.match(body.strip()) or re.search(r"\bLOG[DIWE]\s*\(", body))


def scan_outlet_impls(cpp_text: str, h_text: str = "") -> Dict[str, Dict[str, object]]:
    """meth → {real, log_only, pure, virt, cls}。"""
    out: Dict[str, Dict[str, object]] = {}
    for m in OUTLET_FN.finditer(cpp_text or ""):
        meth = m.group("meth")
        body = m.group("body")
        real = _is_real_body(body)
        log_only = _is_log_only_body(body) and not real
        prev = out.get(meth)
        if prev and prev.get("real"):
            continue
        out[meth] = {
            "real": real,
            "log_only": log_only,
            "pure": False,
            "virt": False,
            "cls": m.group("cls"),
        }
    for m in OUTLET_DECL.finditer(h_text or ""):
        meth = m.group("meth")
        suffix = m.group("suffix") or ""
        pure = bool(re.search(r"=\s*0", suffix))
        virt = bool(m.group("virt")) or pure or ("override" in suffix)
        if meth not in out:
            out[meth] = {
                "real": False,
                "log_only": False,
                "pure": pure,
                "virt": virt,
                "cls": "",
            }
        else:
            if pure:
                out[meth]["pure"] = True
            if virt:
                out[meth]["virt"] = True
    return out


def find_context_files(series_root: Path) -> Dict[str, Path]:
    out: Dict[str, Path] = {}
    for name, key in (
        ("common_game/common_game_context.cpp", "common_cpp"),
        ("common_game/common_game_context.h", "common_h"),
    ):
        cand = series_root / name
        if cand.is_file():
            out[key] = cand
    for d in sorted(series_root.glob("*_server")):
        for name, key in (("game_context.cpp", "game_cpp"), ("game_context.h", "game_h")):
            cand = d / name
            if cand.is_file():
                out[key] = cand
    return out


def check_proto_outlet_layer(series_root: Path, repo: Path) -> List[str]:
    """全量：各 Msg* 的 Send/Fill 实装层必须等于 proto 定义层。"""
    errs: List[str] = []
    owners = collect_msg_owners(series_root)
    if not owners:
        return errs

    files = find_context_files(series_root)
    common_cpp = (
        files["common_cpp"].read_text(encoding="utf-8", errors="replace")
        if "common_cpp" in files
        else ""
    )
    common_h = (
        files["common_h"].read_text(encoding="utf-8", errors="replace")
        if "common_h" in files
        else ""
    )
    game_cpp = (
        files["game_cpp"].read_text(encoding="utf-8", errors="replace")
        if "game_cpp" in files
        else ""
    )
    game_h = (
        files["game_h"].read_text(encoding="utf-8", errors="replace")
        if "game_h" in files
        else ""
    )

    common_impl = scan_outlet_impls(common_cpp, common_h)
    game_impl = scan_outlet_impls(game_cpp, game_h)

    try:
        series_rel = str(series_root.relative_to(repo)).replace("\\", "/")
    except ValueError:
        series_rel = str(series_root).replace("\\", "/")

    # 也抓「虚桥/实装应在 GameContext」类注释，用于 common LOG stub 佐证
    bridge_comment = bool(
        re.search(r"虚桥|实装应在|实装在\s*T0\d+\s*GameContext", common_cpp)
    )

    for msg, owner in sorted(owners.items()):
        cands = msg_candidate_methods(msg)
        # 仅当至少一侧出现候选方法时才检查
        present = [m for m in cands if m in common_impl or m in game_impl]
        if not present:
            continue

        def _layer_state(impl: Dict[str, Dict[str, object]]) -> Tuple[bool, bool, bool]:
            real = any(impl[m].get("real") for m in present if m in impl)
            log_only = any(
                impl[m].get("log_only") for m in present if m in impl
            ) and not real
            pure = any(impl[m].get("pure") for m in present if m in impl)
            return real, log_only, pure

        c_real, c_log, c_pure = _layer_state(common_impl)
        g_real, g_log, _g_pure = _layer_state(game_impl)
        meth_note = ",".join(sorted(present)[:4])

        if owner == "common":
            if g_real and not c_real:
                errs.append(
                    "G3_PROTO_OUTLET_LAYER: %s owned by common_game/protocol but "
                    "only GameContext has real Send/Fill (%s); implement default "
                    "Fill+Send on CommonGameContext first — play may then "
                    "virtual-override (series_root=%s; fw-mah-context-short §7)"
                    % (msg, meth_note, series_rel)
                )
            if c_log or (bridge_comment and not c_real and g_real):
                errs.append(
                    "G3_PROTO_OUTLET_LAYER: %s is series proto but "
                    "CommonGameContext outlet is LOG-only / bridge stub (%s) — "
                    "Fill+Send must live with common_game/protocol; "
                    "GameContext override is only for play delta after common default "
                    "(fw-mah-context-short §7)"
                    % (msg, meth_note)
                )
            # common 声明了 Send 却既无实装也无 =0，且 game 有实装
            declared = any(m in common_impl for m in present)
            if declared and not c_real and not c_pure and g_real:
                errs.append(
                    "G3_PROTO_OUTLET_LAYER: %s — CommonGameContext declares %s "
                    "but real impl only on GameContext; move Fill+Send to common "
                    "(play override allowed only after common has real default)"
                    % (msg, meth_note)
                )
            # 玩法已 override：common 对应声明须 virtual / =0，否则多态接不住
            if g_real and c_real:
                for m in present:
                    ci = common_impl.get(m) or {}
                    if not ci:
                        continue
                    if ci.get("real") and game_impl.get(m, {}).get("real"):
                        if not ci.get("virt") and not ci.get("pure"):
                            errs.append(
                                "G3_PROTO_OUTLET_NOT_VIRTUAL: %s — GameContext "
                                "overrides %s but CommonGameContext declaration "
                                "is not virtual/=0 (fw-mah-context-short §7 allow "
                                "play override only via virtual)"
                                % (msg, m)
                            )
        else:  # owner == game
            if c_real and not g_real:
                errs.append(
                    "G3_PROTO_OUTLET_LAYER: %s owned by *_server/protocol but "
                    "CommonGameContext has real Send/Fill (%s); implement on "
                    "GameContext (series_root=%s; fw-mah-context-short §7)"
                    % (msg, meth_note, series_rel)
                )
            if c_log and not c_pure:
                errs.append(
                    "G3_PROTO_OUTLET_LAYER: %s is play proto — common outlet "
                    "should be pure virtual (=0), not LOG-only stub (%s)"
                    % (msg, meth_note)
                )
            if not g_real and any(m in game_impl or m in common_impl for m in present):
                # 有声明/方法痕迹但玩法层无真实装
                if any(m in game_impl for m in present) or c_real or c_log:
                    errs.append(
                        "G3_PROTO_OUTLET_LAYER: %s owned by *_server/protocol but "
                        "GameContext missing real Fill+Send (%s) "
                        "(series_root=%s)"
                        % (msg, meth_note, series_rel)
                    )

    # de-dupe
    seen: Set[str] = set()
    uniq: List[str] = []
    for e in errs:
        if e not in seen:
            seen.add(e)
            uniq.append(e)
    return uniq


# 兼容旧名
def check_settle_proto_layer(series_root: Path, repo: Path) -> List[str]:
    return check_proto_outlet_layer(series_root, repo)
