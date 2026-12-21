# -*- coding: utf-8 -*-

# @xc.asset id: tool-import-check
# @layer: tool
# @stage: code
# @profile: game-mahjong
# @purpose: 校验新增 TypeScript 文件中所有相对 import 是否可解析
# @consumers: 4-code-client-cmd-skill, code-skill

"""import 路径可解析性检查：逐文件解析相对 import，验证目标 .ts 存在。

规则：
  1. 只检查相对路径 import（以 ./ 或 ../ 开头）
  2. 裸模块名（如 "kiwi"、"gameBaseModule"）跳过，走 Cocos Creator 模块别名
  3. 目标路径自动补 .ts 扩展名
  4. 文件不存在则报错退出
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parents[4]
_COMMON = PROJECT_ROOT / "xc" / "tools" / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import workspace_root  # noqa: E402
WORKSPACE = workspace_root()
SPCE_INFO_JSON_REL = "doc/xc_spce_info.json"

IMPORT_RE = re.compile(
    r'''import\s+(?:(?:\{[^}]*\}|\*\s+as\s+\w+|\w+)\s*,?\s*)*\s*from\s+['"]([^'"]+)['"]'''
)
SINGLE_IMPORT_RE = re.compile(r'''import\s+(\w+)\s+from\s+['"]([^'"]+)['"]''')


def _load_spce_info(module_dir: Path | None = None) -> dict:
    """读模块级 change.yaml（优先）/ 全局 change.yaml / xc_spce_info.json。"""
    candidates = []
    if module_dir is not None:
        candidates.append(Path(module_dir) / "change.yaml")
    candidates.append(WORKSPACE / "xtemp/change.yaml")
    for change in candidates:
        if not change.is_file():
            continue
        data = yaml.safe_load(change.read_text(encoding="utf-8")) or {}
        if data.get("project_info"):
            return data
    p = WORKSPACE / SPCE_INFO_JSON_REL
    if not p.is_file():
        raise FileNotFoundError("找不到 xc_spce_info.json: %s" % p)
    with open(p, encoding="utf-8") as fh:
        data = json.load(fh)
    common = PROJECT_ROOT / "xc" / "tools" / "common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from game_identity import apply_game_config
    return apply_game_config(data, PROJECT_ROOT)


def _resolve_import(current_file: Path, import_spec: str) -> Path | None:
    """解析相对 import 的目标 .ts 路径。非相对路径返回 None。"""
    if not import_spec.startswith("./") and not import_spec.startswith("../"):
        return None

    resolved = (current_file.parent / import_spec).resolve()
    if resolved.suffix != ".ts":
        ts_path = resolved.with_suffix(".ts")
        dts_path = resolved.with_suffix(".d.ts")
        if not ts_path.is_file() and dts_path.is_file():
            return dts_path
        resolved = ts_path
    return resolved


def _parse_imports(content: str) -> list[tuple[int, str]]:
    """从文件内容中提取所有 import 来源路径，返回 (行号, 路径) 列表。"""
    imports: list[tuple[int, str]] = []
    for lineno, line in enumerate(content.splitlines(), 1):
        m = IMPORT_RE.search(line) or SINGLE_IMPORT_RE.search(line)
        if m:
            groups = m.groups()
            spec = groups[-1]  # from 后面的路径是最后一组
            imports.append((lineno, spec))
    return imports


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="import 路径可解析性检查")
    p.add_argument("--dir", default=None, help="要检查的目录，默认取 spce_info 中的 client_code_root/assets/<client_res_id>/script")
    p.add_argument("--module-dir", default=None, help="模块目录；优先读其 change.yaml")
    p.add_argument("--out", default=None, help="结果 JSON 输出路径")
    args = p.parse_args(argv)

    try:
        module_dir = Path(args.module_dir).resolve() if args.module_dir else None
        spce_info = _load_spce_info(module_dir)
        gi = spce_info["game_info"]
        client_res_id = str(gi.get("client_res_id") or gi["game_id"])
        client_code_root = (WORKSPACE / spce_info["project_info"]["client_code_root"]).resolve()
    except Exception as exc:
        print("[FAIL] 读 spce_info 失败: %s" % exc, flush=True)
        return 2

    if args.dir:
        scan_dir = Path(args.dir).resolve()
    else:
        scan_dir = (client_code_root / "assets" / client_res_id / "script").resolve()

    if not scan_dir.is_dir():
        print("[FAIL] 目录不存在: %s" % scan_dir, flush=True)
        return 2

    ts_files = sorted(scan_dir.rglob("*.ts"))
    if not ts_files:
        print("[WARN] 目录下无 .ts 文件: %s" % scan_dir, flush=True)
        return 0

    errors: list[dict] = []
    checked = 0
    skipped = 0

    for f in ts_files:
        content = f.read_text(encoding="utf-8")
        for lineno, spec in _parse_imports(content):
            target = _resolve_import(f, spec)
            if target is None:
                skipped += 1
                continue
            checked += 1
            if not target.is_file():
                errors.append({
                    "file": str(f.relative_to(PROJECT_ROOT)),
                    "line": lineno,
                    "import": spec,
                    "resolved": str(target),
                })

    result = {
        "scan_dir": str(scan_dir),
        "total_files": len(ts_files),
        "relative_imports_checked": checked,
        "module_imports_skipped": skipped,
        "errors": errors,
        "status": "PASS" if not errors else "FAIL",
    }

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    if errors:
        print("[FAIL] %d 个 import 解析失败:" % len(errors), flush=True)
        for e in errors:
            print("  %s:%d  import \"%s\" → 文件不存在: %s" % (
                e["file"], e["line"], e["import"], e["resolved"]
            ), flush=True)
        return 2

    print("[PASS] %d 个相对 import 全部可解析（跳过 %d 个模块 import）" % (checked, skipped), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())