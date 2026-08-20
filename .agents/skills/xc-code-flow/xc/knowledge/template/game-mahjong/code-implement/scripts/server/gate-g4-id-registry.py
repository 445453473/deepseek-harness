# @xc.asset id: gate-g4-id-registry
# @layer: gate
# @stage: ci
# @profile: game-mahjong
# @purpose: gate-g4-id-registry
# @owners: template/game-mahjong

# -*- coding: utf-8 -*-
"""G4 ID registry：新系列 proto/define 不得带「段位待登记」；系列须已在 id_registry.yaml。

禁止手改生成文件「补登记注释」交差——应回 design-arch 跑 ensure_id_registry.py --apply 并重落盘协议。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

def _find_common(start: Path) -> Path:
    for p in [start, *start.parents]:
        cand = p / "tools" / "common"
        if (cand / "bootstrap.py").is_file():
            return cand
    raise FileNotFoundError("tools/common not found from %s" % start)


_COMMON = _find_common(Path(__file__).resolve())
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import repo_root as _repo_root  # noqa: E402
from knowledge_paths import id_registry_path  # noqa: E402

_REPO = _repo_root()

YAML_PATH = id_registry_path()

PENDING_RE = re.compile(r"段位待登记|待\s*id-registry")
SERIES_PATH_RE = re.compile(r"(?:^|/)game_([a-z0-9]+)/", re.I)
ID_SENSITIVE_RE = re.compile(
    r"(_protocol\.proto$|common_game_define\.h$|game_define\.h$|fan_type\.h$)",
    re.I,
)


def _norm(p: str) -> str:
    # 禁 lstrip("./")：会误剥 ".xflow" → "xflow"
    n = p.replace("\\", "/").lstrip("\ufeff")
    while n.startswith("./"):
        n = n[2:]
    return n


def _load_task(path: Path) -> dict:
    if not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8")
    if yaml is not None and (
        path.suffix in (".yaml", ".yml") or text.lstrip().startswith(("id:", "task_id:"))
    ):
        try:
            data = yaml.safe_load(text)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"raw": text}


def _touched_list(path: Path) -> List[str]:
    lines = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        s = ln.strip()
        if s and not s.startswith("#"):
            lines.append(_norm(s))
    return lines


def _series_from_paths(paths: List[str]) -> Optional[str]:
    for p in paths:
        m = SERIES_PATH_RE.search(p)
        if m:
            return m.group(1).lower()
    return None


def _series_registered(series: str) -> bool:
    if yaml is None or not YAML_PATH.is_file():
        return False
    data = yaml.safe_load(YAML_PATH.read_text(encoding="utf-8")) or {}
    proto = (data.get("proto") or {}).get(series)
    fan = (data.get("fantype") or {}).get(series)
    state = (data.get("gamestate_ex") or {}).get(series)
    liushui = (data.get("liushui") or {}).get(series)
    if not all(isinstance(x, list) and x for x in (proto, fan, state, liushui)):
        return False
    return True


def check(touched: List[str], repo_root: Path) -> List[str]:
    errs: List[str] = []
    sensitive = [p for p in touched if ID_SENSITIVE_RE.search(p)]
    if not sensitive:
        return []

    series = _series_from_paths(sensitive)
    if series and not _series_registered(series):
        errs.append(
            "ID_REGISTRY_MISSING: series=%s not in code-implement/series/server/id_registry.yaml; "
            "run .xflow/xc/tools/design-arch/tool-da-ensure-id-registry.py --series %s --repo-root <code_root> --apply "
            "--apply (skill-side yaml only; do not patch code_root/.cursor or hand-edit generated files)"
            % (series, series)
        )

    for rel in sensitive:
        fp = repo_root / rel
        if not fp.is_file():
            continue
        text = fp.read_text(encoding="utf-8", errors="replace")
        if PENDING_RE.search(text):
            errs.append(
                "ID_REGISTRY_PENDING_MARK: %s still says 段位待登记; "
                "register via ensure_id_registry.py then regenerate (forbid comment-only patch)"
                % rel
            )
    return errs


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--task-card", required=True)
    p.add_argument("--touched", required=True)
    p.add_argument("--repo-root", default=".")
    p.add_argument("--out", default=None)
    args = p.parse_args(argv)

    repo_root = Path(args.repo_root).resolve()
    touched = _touched_list(Path(args.touched))
    # task card reserved for future acceptance-aware checks
    _ = _load_task(Path(args.task_card))
    errs = check(touched, repo_root)
    payload: Dict[str, Any] = {
        "gate_id": "G4_ID_REGISTRY",
        "status": "FAIL" if errs else "PASS",
        "errors": errs,
        "next_action": "ensure_id_registry+regen" if errs else "continue",
    }
    line = json.dumps(payload, ensure_ascii=False)
    print(line, flush=True)
    if args.out:
        Path(args.out).write_text(line + "\n", encoding="utf-8")
    return 3 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
