# @xc.asset id: gate-g3-context-shape
# @layer: gate
# @stage: ci
# @profile: game-mahjong
# @purpose: gate-g3-context-shape
# @owners: template/game-mahjong

# -*- coding: utf-8 -*-
"""G3 Context shape：禁止「仅牌墙/座位/骰子缓存袋」形态的 Context。

对照 context-short：须有协议出口 API（Send*/Fill*/Relink）与 pb.h，
不得只有 wall/seat/dice getter/setter。

另：所有协议出口 Send/Fill/Relink 落点必须与 message 所在 proto 层一致
（common_game/protocol → CommonGameContext；*_server/protocol → GameContext）。
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

HERE = Path(__file__).resolve().parent


def _load_proto_outlet_layer():
    path = HERE / "_proto_outlet_layer.py"
    spec = importlib.util.spec_from_file_location("_proto_outlet_layer", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod

CACHE_API_RE = re.compile(
    r"\b(SetWall|GetWall|GetWallHead|GetWallRemain|ResetWall|"
    r"GetDealerSeat|SetDealerSeat|GetDicePoints|SetDicePoints|ResetDice|"
    r"ResetContext)\b"
)
EXPORT_API_RE = re.compile(
    r"\b(SendSceneOnRelink|SendNotify|SendDeal|SendHu|SendSettle|SendFinal|"
    r"SendAction|FillMsg|GetSvrData|GetSvrCfg)\w*\b"
)
PB_INCLUDE_RE = re.compile(r'#\s*include\s+"[^"]*protocol\.pb\.h"')
CACHE_COMMENT_RE = re.compile(
    r"仅运行时上下文容器|牌墙引用、座位轮次、骰子缓存|不含状态机判定"
)


def _norm(p: str) -> str:
    # 禁 lstrip("./")：会误剥 ".xflow" → "xflow"
    n = p.replace("\\", "/").lstrip("\ufeff")
    while n.startswith("./"):
        n = n[2:]
    return n


def is_context_path(path: str) -> bool:
    n = _norm(path).lower()
    return n.endswith("context.h") or n.endswith("context.cpp")


def check_context_file(path: Path) -> list[str]:
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    errs: list[str] = []
    cache_hits = len(CACHE_API_RE.findall(text))
    export_hits = len(EXPORT_API_RE.findall(text))
    has_pb = bool(PB_INCLUDE_RE.search(text))
    bad_comment = bool(CACHE_COMMENT_RE.search(text))

    if cache_hits >= 3 and export_hits == 0:
        errs.append(
            "CONTEXT_CACHE_BAG: %s has wall/seat/dice APIs (%d) but no Send*/Fill*/Relink "
            "(context-short protocol-outlet required)" % (_norm(str(path)), cache_hits)
        )
    if path.suffix == ".h" and export_hits == 0 and (
        "class" in text and "Context" in text
    ):
        if cache_hits >= 2 or bad_comment:
            errs.append(
                "CONTEXT_NOT_OUTLET: %s missing GetSvrData/Send*/Fill*/Relink "
                "(see fw-mah-context-short.md)" % _norm(str(path))
            )
    if path.suffix == ".h" and not has_pb and export_hits > 0:
        # soft: some stubs may forward; only warn via error if also no GetSvrData
        if "GetSvrData" not in text:
            errs.append(
                "CONTEXT_NO_PB: %s should #include *_protocol.pb.h" % _norm(str(path))
            )
    if bad_comment and export_hits == 0:
        errs.append(
            "CONTEXT_BAD_COMMENT: %s still documents cache-only role" % _norm(str(path))
        )
    return errs


def check_task(task: dict, touched: list[str], repo_root: Path) -> list[str]:
    errors: list[str] = []
    paths = list(touched or [])
    for p in task.get("may_edit") or []:
        if p not in paths:
            paths.append(p)
    context_touched = False
    for rel in paths:
        if not is_context_path(rel):
            continue
        context_touched = True
        fp = Path(rel)
        if not fp.is_absolute():
            fp = repo_root / rel
        errors.extend(check_context_file(fp))

    # 协议出口落点 ↔ proto 层（触及 context / protocol / result 时启用）
    proto_touch = any(
        re.search(
            r"context\.(h|cpp)$|com_result\.(h|cpp)$|protocol/.*\.proto$",
            _norm(p),
            re.I,
        )
        for p in paths
    )
    if context_touched or proto_touch:
        layer = _load_proto_outlet_layer()
        root = layer.series_root_from_paths(paths, repo_root)
        if root is not None:
            errors.extend(layer.check_proto_outlet_layer(root, repo_root))
    return errors


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--task-card", required=True)
    p.add_argument("--touched", required=True)
    p.add_argument("--repo-root", default=".")
    p.add_argument("--out", default=None)
    args = p.parse_args(argv)
    if yaml is None:
        print("ERROR: PyYAML required", file=sys.stderr)
        return 1
    data = yaml.safe_load(Path(args.task_card).read_text(encoding="utf-8")) or {}
    task = data["tasks"][0] if "tasks" in data else data
    touched = [
        ln.strip()
        for ln in Path(args.touched).read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    repo = Path(args.repo_root)
    errors = check_task(task, touched, repo)
    result = {
        "gate_id": "G3",
        "status": "FAIL" if errors else "PASS",
        "task_id": task.get("task_id"),
        "errors": [{"code": "G3", "message": e} for e in errors],
        "next_action": "rewrite_task" if errors else "continue",
    }
    if args.out:
        Path(args.out).write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    if errors:
        print("FAIL G3:\n- " + "\n- ".join(errors), file=sys.stderr)
        return 2
    print("OK G3")
    return 0


if __name__ == "__main__":
    sys.exit(main())
