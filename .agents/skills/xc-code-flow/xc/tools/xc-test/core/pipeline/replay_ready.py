# -*- coding: utf-8 -*-
"""回放通道静态检查：只扫指定系列根，不锁定具体 Step 类名。"""
from __future__ import annotations

import re
from pathlib import Path

from core.pipeline import so_prep

_SRC = {".cpp", ".h", ".hpp"}
_SKIP_SUFFIX = (".pb.cc", ".pb.h")
_CTRL = {"if", "for", "while", "switch", "catch", "else"}
_SPECS = ("const", "override", "final", "noexcept", "volatile")
_TREE = (
    ("common_ai_model", "scenario"),
    ("common_ai_model", "replay"),
    ("ai_model_game", "scenario"),
    ("ai_model_game", "replay"),
)
_GETTERS = ("GetAIModelLogic", "GetScenarioLogic")
_TRACE_ON = re.compile(
    r"(?:\bSetOperationTraceEnabled\s*\(\s*true\s*\)|\boperation_trace_enabled_\s*=\s*true\b)"
)
_AI_GATE = re.compile(r"\b(?:GetIsAIModel|IsEnabled)\s*\(")


def resolve_scan_roots(module: str) -> dict:
    """身份 → code_root 系列根；框架以 authored 为权威，build_context 为副本。"""
    ident = so_prep.resolve_identity(module)
    code_root = Path(ident["code_root"])
    series_root = so_prep.code_root_series(code_root, ident["series_dir"])
    primary: Path | None = None
    extras: list[Path] = []
    authored = so_prep.code_root_ai_model(code_root)
    if authored.is_dir():
        primary = authored
    logic = so_prep.build_context_root(module) / "server" / "Logic"
    if logic.is_dir():
        for child in sorted(p for p in logic.iterdir() if p.is_dir()):
            ai = child / "src" / "ai_model"
            if not ai.is_dir():
                continue
            if primary is None:
                primary = ai
            elif ai.resolve() != primary.resolve():
                extras.append(ai)
    roots = ([primary] if primary is not None else []) + extras
    return {
        "code_root": code_root,
        "series_root": series_root,
        "series_dir": ident["series_dir"],
        "framework_root": primary,
        "framework_roots": _dedupe(roots),
        "framework_extras": _dedupe(extras),
    }


def scan_replay_ready(
    module: str,
    series_root: Path | None = None,
    code_root: Path | None = None,
    framework_roots: list[Path] | None = None,
    series_dir: str | None = None,
) -> dict:
    """返回 {status, items, defects}。series 检查只读 series_root；soft 不计 fail。"""
    resolved = None
    if series_root is None or series_dir is None or (framework_roots is None and code_root is None):
        try:
            resolved = resolve_scan_roots(module)
        except Exception:  # noqa: BLE001
            resolved = None
    if series_root is None:
        if resolved is None:
            raise RuntimeError("无法解析 series_root")
        series_root = resolved["series_root"]
        if code_root is None:
            code_root = resolved["code_root"]
        if framework_roots is None:
            framework_roots = resolved["framework_roots"]
        if series_dir is None:
            series_dir = resolved.get("series_dir")
    series_root = Path(series_root)
    if code_root is not None:
        code_root = Path(code_root)
    if series_dir is None and code_root is not None:
        series_dir = series_root.name
    if framework_roots is None:
        framework_roots = []
        if code_root is not None:
            ai = so_prep.code_root_ai_model(code_root)
            if ai.is_dir():
                framework_roots.append(ai)
    else:
        framework_roots = [Path(p) for p in framework_roots if Path(p).is_dir()]

    sources = _sources(series_root)
    items = [
        _l0(series_root, sources),
        _l1(series_root, sources),
        _l2(series_root, sources),
        _l3(series_root, sources),
        _l4(series_root, sources),
        _l5(series_root, sources),
        _l6(series_root, sources),
        _l7(series_root, sources, framework_roots),
        _l8(series_root, sources),
        _l9(code_root, series_dir),
    ]
    defects = [
        {k: item[k] for k in ("id", "note", "file") if k in item}
        for item in items if item["status"] == "fail"
    ]
    return {
        "status": "fail" if defects else "pass",
        "items": items,
        "defects": defects,
    }


def _l0(root: Path, sources: list[tuple[Path, str]]) -> dict:
    if not root.is_dir():
        return _item("L0", "fail", "系列根不存在：%s（确认主线/分支是否含该系列）" % root)
    missing = ["%s/%s" % pair for pair in _TREE if not _has_tree(root, *pair)]
    for name in _GETTERS:
        if not any(_has_override(text, name) for _path, text in sources):
            missing.append(name)
    if missing:
        return _item("L0", "fail", "系列树缺少：" + "、".join(missing) + "；修：补 common_ai_model/ai_model_game 目录与 getter 覆写")
    return _item("L0", "pass", "系列树含 scenario/replay 目录，且已覆写 GetAIModelLogic / GetScenarioLogic")


def _l1(root: Path, sources: list[tuple[Path, str]]) -> dict:
    missing = []
    hit: Path | None = None
    for name in _GETTERS:
        found = next((path for path, text in sources if _welded(text, name)), None)
        if found is None:
            missing.append(name)
        elif hit is None:
            hit = found
    if missing:
        return _item("L1", "fail", "未焊 SetGameInterface：" + "、".join(missing) + "；修：InitBase 里 getter→SetGameInterface")
    return _item("L1", "pass", "GetAIModelLogic 与 GetScenarioLogic 均焊了 SetGameInterface", _show(hit, root))


def _l2(root: Path, sources: list[tuple[Path, str]]) -> dict:
    bodies: list[tuple[Path, str]] = []
    for path, text in sources:
        bodies.extend((path, body) for name, body in _functions(text) if name == "InitStep")
    if not bodies:
        return _item("L2", "fail", "未找到 InitStep；修：系列 InitStep 按 GetIsAIModel 换开局步")
    used = [(path, body) for path, body in bodies if _aimodel_used(body)]
    if not used:
        if not any("GetIsAIModel" in body for _path, body in bodies):
            return _item("L2", "fail", "InitStep 内未见 GetIsAIModel；修：读 GetIsAIModel 并分支换步", _show(bodies[0][0], root))
        return _item("L2", "fail", "InitStep 里 GetIsAIModel 的结果未被使用；修：赋值 / if / ?: 使用结果", _show(bodies[0][0], root))
    path, body = used[0]
    if not _createstep_in_ai_branch(body):
        return _item(
            "L2",
            "soft",
            "GetIsAIModel 已用，但 AI 分支未见 CreateStep；建议在分支内换定庄/骰/发牌步（不锁类名）",
            _show(path, root),
        )
    return _item("L2", "pass", "InitStep 使用了 GetIsAIModel 且 AI 分支含 CreateStep", _show(path, root))


def _l3(root: Path, sources: list[tuple[Path, str]]) -> dict:
    for path, text in sources:
        for name, body in _functions(text):
            if "SetIsAIModel" not in body or not re.search(r"\bIsEnabled\s*\(", body):
                continue
            if name == "OnGameStart" or _near(body, r"\bSetIsAIModel\s*\(", r"\bIsEnabled\s*\(", window=400):
                note = "OnGameStart 内 SetIsAIModel 与 IsEnabled 同体" if name == "OnGameStart" else (
                    "函数 %s 内 SetIsAIModel 与 IsEnabled 同体" % name
                )
                return _item("L3", "pass", note, _show(path, root))
    for path, text in sources:
        if _near(text, r"\bSetIsAIModel\s*\(", r"\bIsEnabled\s*\(", window=400):
            return _item("L3", "soft", "SetIsAIModel 与 IsEnabled 相近，但不在同一函数体；建议写进 OnGameStart", _show(path, root))
    return _item("L3", "fail", "系列源码未见 SetIsAIModel 与 IsEnabled 同函数；修：OnGameStart 按 IsEnabled 写 SetIsAIModel")


def _l4(root: Path, sources: list[tuple[Path, str]]) -> dict:
    divert = next((path for path, text in sources if _divert(text)), None)
    defined = next((path for path, text in sources if _in_scenario(path, root) and _defines_onhandle(text)), None)
    missing = []
    if divert is None:
        missing.append("GetIsAIModel 分支未把 OnHandleServerMessage 分到场景")
    if defined is None:
        missing.append("scenario 未见 OnHandleServerMessage")
    if missing:
        return _item("L4", "fail", "；".join(missing) + "；修：SendMessage 先 scenario 再 replay", _show(divert or defined, root))
    return _item("L4", "pass", "GetIsAIModel 分支把 OnHandleServerMessage 分到场景", _show(divert, root))


def _l5(root: Path, sources: list[tuple[Path, str]]) -> dict:
    """轨迹打开可在系列 logic / scenario；构造写死仍 fail。"""
    gated: list[Path] = []
    ctor: list[Path] = []
    bare: list[Path] = []
    for path, text in sources:
        for kind, _at in _trace_sites(text):
            if kind == "ctor":
                ctor.append(path)
            elif kind == "gated":
                gated.append(path)
            else:
                bare.append(path)
    if gated and not ctor:
        return _item("L5", "pass", "系列在 AI/IsEnabled 门控下打开操作轨迹", _show(gated[0], root))
    if gated and ctor:
        return _item(
            "L5",
            "soft",
            "已有门控打开，但构造函数也写死打开；修：删构造里的 SetOperationTraceEnabled(true)",
            _show(ctor[0], root),
        )
    if ctor:
        return _item(
            "L5",
            "fail",
            "操作轨迹在构造函数写死打开；修：仅 AI 开且快速结束已绑时再 SetOperationTraceEnabled(true)",
            _show(ctor[0], root),
        )
    if bare:
        return _item(
            "L5",
            "fail",
            "打开了操作轨迹但未见 GetIsAIModel/IsEnabled 门控；修：跟 AI 开关同开同关",
            _show(bare[0], root),
        )
    return _item(
        "L5",
        "fail",
        "系列未见 SetOperationTraceEnabled(true) / operation_trace_enabled_=true；修：AI 开时打开轨迹",
    )


def _l6(root: Path, sources: list[tuple[Path, str]]) -> dict:
    has_cb = any("SetQuickEndCallback" in text for _path, text in sources)
    has_k = any(re.search(r"\bkQuick\b", text) for _path, text in sources)
    if not has_cb or not has_k:
        miss = []
        if not has_cb:
            miss.append("SetQuickEndCallback")
        if not has_k:
            miss.append("kQuick")
        return _item("L6", "fail", "系列未见 " + "、".join(miss) + "；修：AI 开时绑回调 OnGameEnd(..., kQuick)")
    gated = None
    ungated = None
    for path, text in sources:
        if "SetQuickEndCallback" not in text:
            continue
        for name, body in _functions(text):
            if "SetQuickEndCallback" not in body:
                continue
            if _AI_GATE.search(body) or re.search(r"\benabled\b", body):
                gated = (path, name)
                break
            ungated = (path, name)
        if gated:
            break
    if gated:
        return _item(
            "L6",
            "pass",
            "SetQuickEndCallback 与 kQuick 在门控函数 %s 内" % gated[1],
            _show(gated[0], root),
        )
    if ungated:
        return _item(
            "L6",
            "fail",
            "SetQuickEndCallback 在 %s 无 AI/IsEnabled 门控；修：仅开关为真时绑定，勿在 Init/构造无条件绑"
            % ungated[1],
            _show(ungated[0], root),
        )
    hit = next(path for path, text in sources if "SetQuickEndCallback" in text)
    return _item("L6", "soft", "见 SetQuickEndCallback 与 kQuick，但未能解析门控函数体", _show(hit, root))


def _l7(root: Path, sources: list[tuple[Path, str]], framework_roots: list[Path]) -> dict:
    anti = next(
        (
            path for path, text in sources
            for name, body in _functions(text)
            if name in ("EndGame", "OnGameEnd") and "FinalizeAndReport" in body
        ),
        None,
    )
    if anti is not None:
        return _item(
            "L7",
            "fail",
            "系列 EndGame/OnGameEnd 调用了 FinalizeAndReport；修：只挂 MsgEndGame 后上报",
            _show(anti, root),
        )
    checked = [path for path in framework_roots if path.is_dir()]
    if not checked:
        return _item("L7", "skip", "未找到框架 ai_model，跳过 MsgEndGame → FinalizeAndReport")
    primary, *extras = checked
    primary_hit = next((path for path, text in _sources(primary) if _msg_end_reports(text)), None)
    if primary_hit is None:
        return _item(
            "L7",
            "fail",
            "权威框架 ai_model 未见 MsgEndGame → FinalizeAndReport；修：框架 MsgEndGame 路径上报",
            _show(primary, primary.parent),
        )
    bad_extras = [
        fw for fw in extras
        if not any(_msg_end_reports(text) for _path, text in _sources(fw))
    ]
    if bad_extras:
        return _item(
            "L7",
            "soft",
            "权威框架已通，但 build_context 副本缺 MsgEndGame → FinalizeAndReport",
            _show(primary_hit, primary),
        )
    return _item("L7", "pass", "框架 MsgEndGame 走到 FinalizeAndReport", _show(primary_hit, primary))


def _l8(root: Path, sources: list[tuple[Path, str]]) -> dict:
    hit = next((path for path, text in sources if re.search(r"\bRecordHuSettlement\s*\(", text)), None)
    if hit is None:
        return _item("L8", "fail", "系列未见 RecordHuSettlement；修：系列结算消息里记一次")
    return _item("L8", "pass", "系列调用了 RecordHuSettlement", _show(hit, root))


def _l9(code_root: Path | None, series_dir: str | None) -> dict:
    if code_root is None or not series_dir:
        return _item("L9", "skip", "无 code_root/series_dir，跳过 CMake 系列注册检查")
    cmake = Path(code_root) / "CMakeLists.txt"
    if not cmake.is_file():
        return _item("L9", "soft", "缺 CMakeLists.txt，无法确认系列注册：%s" % cmake)
    text = cmake.read_text(encoding="utf-8", errors="ignore")
    token = series_dir
    if series_dir not in text:
        return _item("L9", "soft", "CMakeLists.txt 未见系列 %s；建议按 how-cmake 补 GLOB/elseif" % token, "CMakeLists.txt")
    return _item("L9", "pass", "CMakeLists.txt 已登记系列 %s" % token, "CMakeLists.txt")


def _has_tree(root: Path, parent: str, child: str) -> bool:
    if not root.is_dir():
        return False
    for folder in root.rglob(parent):
        if folder.is_dir() and folder.name == parent and (folder / child).is_dir():
            return True
    return False


def _has_override(text: str, name: str) -> bool:
    pat = re.compile(
        rf"(?:(?P<qual>[\w:~]+)::\s*)?{name}\s*\((?:[^()]|\([^()]*\))*\)\s*"
        rf"(?:const\s*)?(?:(?P<spec>override|final)\b\s*)?(?P<end>[{{;])"
    )
    return any(m.group("spec") or m.group("qual") or m.group("end") == "{" for m in pat.finditer(text))


def _welded(text: str, getter: str) -> bool:
    if re.search(rf"\b{getter}\s*\(\s*\)\s*(?:->|\.)\s*SetGameInterface\s*\(", text):
        return True
    assign = re.compile(
        rf"\b(?P<var>[A-Za-z_]\w*)\s*=\s*[^;{{}}]*?\b{getter}\s*\(\s*\)"
    )
    for m in assign.finditer(text):
        tail = text[m.end():m.end() + 1200]
        if re.search(rf"\b{re.escape(m.group('var'))}\s*(?:->|\.)\s*SetGameInterface\s*\(", tail):
            return True
    return False


def _aimodel_used(body: str) -> bool:
    if not re.search(r"\bGetIsAIModel\s*\(", body):
        return False
    for m in re.finditer(r"\bif\s*\(", body):
        end = _close_paren(body, m.end() - 1)
        if "GetIsAIModel" in body[m.start():end]:
            return True
    if re.search(r"\bGetIsAIModel\s*\([^;]*\)\s*\?", body):
        return True
    return re.search(r"(?<![=!<>])=\s*[^;]{0,400}\bGetIsAIModel\s*\(", body) is not None


def _createstep_in_ai_branch(body: str) -> bool:
    if re.search(r"\bGetIsAIModel\s*\([^;]*\)\s*\?[^;]*\bCreateStep\b", body):
        return True
    ai_vars = {"is_ai_model"}
    for m in re.finditer(
        r"\b(?:auto|bool|int)\s+(?P<var>[A-Za-z_]\w*)\s*=\s*[^;]{0,400}\bGetIsAIModel\s*\(",
        body,
    ):
        ai_vars.add(m.group("var"))
    for m in re.finditer(
        r"\b(?P<var>[A-Za-z_]\w*)\s*=\s*[^;]{0,400}\bGetIsAIModel\s*\(",
        body,
    ):
        ai_vars.add(m.group("var"))
    var_pat = re.compile(r"\b(?:%s)\b" % "|".join(re.escape(v) for v in sorted(ai_vars)))
    for m in re.finditer(r"\bif\s*\(", body):
        end = _close_paren(body, m.end() - 1)
        cond = body[m.start():end]
        if "GetIsAIModel" not in cond and not var_pat.search(cond):
            continue
        if "CreateStep" in _branch_text(body, end):
            return True
    for var in ai_vars:
        if re.search(rf"\b{re.escape(var)}\s*\?[^;]*\bCreateStep\b", body):
            return True
    return False


def _near(text: str, left: str, right: str, window: int = 400) -> bool:
    for m in re.finditer(left, text):
        chunk = text[max(0, m.start() - window):m.end() + window]
        if re.search(right, chunk):
            return True
    return False


def _divert(text: str) -> bool:
    for m in re.finditer(r"\bif\s*\(", text):
        end = _close_paren(text, m.end() - 1)
        if "GetIsAIModel" not in text[m.start():end]:
            continue
        if _scenario_target(_branch_text(text, end)):
            return True
    return False


def _scenario_target(span: str) -> bool:
    if not re.search(r"\bOnHandleServerMessage\s*\(", span):
        return False
    if re.search(r"\bGetScenarioLogic\s*\(", span):
        return True
    return re.search(r"\b\w*[Ss]cenario\w*\s*(?:->|\.)\s*OnHandleServerMessage\s*\(", span) is not None


def _defines_onhandle(text: str) -> bool:
    if any(name == "OnHandleServerMessage" for name, _body in _functions(text)):
        return True
    return re.search(
        r"\bOnHandleServerMessage\s*\((?:[^()]|\([^()]*\))*\)\s*(?:const\s*)?(?:override|final)\b",
        text,
    ) is not None


def _msg_end_reports(text: str) -> bool:
    for name, body in _functions(text):
        if name in ("EndGame", "OnGameEnd"):
            continue
        if "FinalizeAndReport" in body and "MsgEndGame" in body:
            return True
        if name in ("OnMsgEndGame",) and "FinalizeAndReport" in body:
            return True
    # 行内：MsgEndGame … FinalizeAndReport（不一定同函数解析）
    if re.search(r"MsgEndGame[\s\S]{0,200}FinalizeAndReport", text):
        return True
    return False


def _trace_sites(text: str) -> list[tuple[str, int]]:
    """返回 (kind, offset)：ctor|gated|bare。"""
    out: list[tuple[str, int]] = []
    for m in _TRACE_ON.finditer(text):
        kind = "bare"
        for name, body, start, end in _function_spans(text):
            if not (start <= m.start() < end):
                continue
            brace = start - 1
            if _is_ctor(name, text, brace) or _looks_like_ctor_sig(name, text, brace):
                kind = "ctor"
            elif _AI_GATE.search(body) or re.search(r"\benabled\b", body):
                kind = "gated"
            else:
                kind = "bare"
            break
        else:
            if _in_inline_ctor(text, m.start()):
                kind = "ctor"
        out.append((kind, m.start()))
    return out


def _is_ctor(name: str, text: str, brace_start: int) -> bool:
    head = text[max(0, brace_start - 240):brace_start + 1]
    if re.search(rf"\b{re.escape(name)}\s*::\s*{re.escape(name)}\s*\(", head):
        return True
    return _looks_like_ctor_sig(name, text, brace_start)


def _looks_like_ctor_sig(name: str, text: str, brace_start: int) -> bool:
    """brace_start 指向 `{`：`TypeName(...) {` 且位于 class 体 / access 后。"""
    head = text[max(0, brace_start - 400):brace_start]
    m = re.search(
        r"(?P<name>%s)\s*\((?:[^()]|\([^()]*\))*\)\s*(?::[^{]*)?\s*$" % re.escape(name),
        head,
        re.S,
    )
    if not m:
        return False
    prefix = head[:m.start()].rstrip()
    if re.search(rf"\b{re.escape(name)}\s*::\s*$", prefix):
        return True
    if re.search(r"(?:^|[;{}\n])\s*(?:public|protected|private)\s*:\s*$", prefix):
        return True
    if re.search(r"(?:void|bool|int|auto|[\w:<>,\s\*\&]+)\s*$", prefix):
        return False
    return bool(re.search(rf"\b(?:class|struct)\s+{re.escape(name)}\b", text[max(0, brace_start - 2000):brace_start]))


def _in_inline_ctor(text: str, pos: int) -> bool:
    """pos 可在 `{` 上或函数体内：找最近的 `TypeName(...) {`。"""
    brace = text.rfind("{", max(0, pos - 500), pos + 1)
    if brace < 0:
        return False
    name = _func_name(text, brace)
    if not name or name in _CTRL:
        return False
    return _looks_like_ctor_sig(name, text, brace)


def _function_spans(text: str) -> list[tuple[str, str, int, int]]:
    """(name, body, body_start, body_end_exclusive_of_close)。body 不含花括号。"""
    found: list[tuple[str, str, int, int]] = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c in "\"'":
            i = _skip_string(text, i)
            continue
        if c != "{":
            i += 1
            continue
        name = _func_name(text, i)
        if not name:
            i += 1
            continue
        body = _brace_body(text, i)
        start = i + 1
        end = start + len(body)
        found.append((name, body, start, end))
        i = end + 1
    return found


def _in_scenario(path: Path, root: Path) -> bool:
    try:
        parts = path.relative_to(root).parts
    except ValueError:
        parts = path.parts
    return "scenario" in parts[:-1]


def _functions(text: str) -> list[tuple[str, str]]:
    return [(name, body) for name, body, _s, _e in _function_spans(text)]


def _func_name(text: str, brace: int) -> str | None:
    k = brace - 1
    while k >= 0 and text[k] in " \t\r\n":
        k -= 1
    while k >= 0:
        moved = False
        for word in _SPECS:
            start = k - len(word) + 1
            if start < 0 or text[start:k + 1] != word:
                continue
            if start > 0 and (text[start - 1].isalnum() or text[start - 1] == "_"):
                continue
            k = start - 1
            while k >= 0 and text[k] in " \t\r\n":
                k -= 1
            moved = True
            break
        if moved:
            continue
        if text[k] == "&":
            while k >= 0 and text[k] == "&":
                k -= 1
            while k >= 0 and text[k] in " \t\r\n":
                k -= 1
            continue
        break
    if k < 0 or text[k] != ")":
        return None
    open_paren = _match_paren_back(text, k)
    if open_paren is None:
        return None
    k = open_paren - 1
    while k >= 0 and text[k] in " \t\r\n":
        k -= 1
    if k < 0 or not (text[k].isalnum() or text[k] == "_"):
        return None
    end = k + 1
    while k >= 0 and (text[k].isalnum() or text[k] == "_"):
        k -= 1
    if k >= 0 and text[k] == "~":
        return None
    name = text[k + 1:end]
    if name in _CTRL:
        return None
    return name


def _branch_text(text: str, cond_end: int) -> str:
    i = cond_end
    n = len(text)
    while i < n and text[i] in " \t\r\n":
        i += 1
    if i >= n:
        return ""
    if text[i] == "{":
        return _brace_body(text, i)
    j = i
    depth = 0
    while j < n:
        c = text[j]
        if c in "\"'":
            j = _skip_string(text, j)
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth = max(0, depth - 1)
        elif c == "{" and depth == 0:
            return text[i:j] + _brace_body(text, j)
        elif c == ";" and depth == 0:
            return text[i:j]
        j += 1
    return text[i:j]


def _brace_body(text: str, open_idx: int) -> str:
    depth = 0
    i = open_idx
    n = len(text)
    while i < n:
        c = text[i]
        if c in "\"'":
            i = _skip_string(text, i)
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return text[open_idx + 1:i]
        i += 1
    return text[open_idx + 1:]


def _close_paren(text: str, open_idx: int) -> int:
    depth = 0
    i = open_idx
    n = len(text)
    while i < n:
        c = text[i]
        if c in "\"'":
            i = _skip_string(text, i)
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return n


def _match_paren_back(text: str, close_idx: int) -> int | None:
    depth = 0
    i = close_idx
    while i >= 0:
        c = text[i]
        if c == ")":
            depth += 1
        elif c == "(":
            depth -= 1
            if depth == 0:
                return i
        i -= 1
    return None


def _skip_string(text: str, i: int) -> int:
    quote = text[i]
    i += 1
    n = len(text)
    while i < n:
        if text[i] == "\\":
            i += 2
            continue
        if text[i] == quote:
            return i + 1
        i += 1
    return n


def _sources(root: Path) -> list[tuple[Path, str]]:
    if not root.is_dir():
        return []
    out = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        name = path.name
        if name.endswith(_SKIP_SUFFIX):
            continue
        if path.suffix.lower() not in _SRC:
            continue
        out.append((path, _strip(path.read_text(encoding="utf-8", errors="ignore"))))
    return out


def _strip(text: str) -> str:
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        if text.startswith("//", i):
            nxt = text.find("\n", i)
            i = n if nxt < 0 else nxt
            continue
        if text.startswith("/*", i):
            nxt = text.find("*/", i + 2)
            i = n if nxt < 0 else nxt + 2
            continue
        if text[i] in "\"'":
            nxt = _skip_string(text, i)
            out.append(text[i:nxt])
            i = nxt
            continue
        out.append(text[i])
        i += 1
    return "".join(out)


def _show(path: Path | None, root: Path) -> str | None:
    if path is None:
        return None
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _item(id_: str, status: str, note: str, file: str | None = None) -> dict:
    item = {"id": id_, "status": status, "note": note}
    if file:
        item["file"] = file
    return item


def _dedupe(paths: list[Path]) -> list[Path]:
    seen: set[str] = set()
    out: list[Path] = []
    for path in paths:
        key = str(path.resolve()) if path.exists() else str(path)
        if key in seen:
            continue
        seen.add(key)
        out.append(path)
    return out
