# @xc.asset id: tpl-da-script-scaffold-client
# @layer: tpl
# @stage: da
# @profile: -
# @purpose: tpl-da-script-scaffold-client
# @owners: template

# -*- coding: utf-8 -*-
"""<profile> 客户端脚手架（拷贝 FGUI 工程 + assets 代码模板，替换 token）。

规则：
  - 读 xc_spce_info.json → game_id；客户端类名 token 取 play_key，缺省才 PascalCase(game_key)
  - 服务端身份仍用 game_key，本脚本不改服务端
  - 读 change.yaml → project_info.baseline_game_id（客户端模板 ID；缺失/空 → 10001）
  - 源模板：assets/<template_id>、<template_id>.meta、fgui_game_<template_id>；
    对应资源不存在时各自降级到 10001
  - 派生替换 token：<source_template_id>→gameId, Xxx→客户端 PlayKey, xxx→PlayKey 小写
  - 拷贝 fgui_game_<source_template_id> → fgui_game_<client_res_id>
  - 拷贝 assets/<source_template_id> → assets/<client_res_id>（play_mode 变体不新建 assets/<game_id>）
  - 拷贝 <source_template_id>.meta → assets/<client_res_id>.meta，并重生成 uuid（保留 isBundle）
  - 文件名 + 文本内容均做 token 替换
  - 二进制文件（.png/.bin/.mp3 等）只拷贝不替换内容
  - 覆盖模式：目标已存在则先删除

由 freeze-contract-scaffold-skill 调用：
   py -3 skills/freeze-contract/freeze-contract-scaffold-skill/scripts/tpl-da-script-scaffold-client.py \
    --spce-info req/xc_spce_info.json \
    --code-root xcodeDev/game/client

直接调用时可加 --template-id 覆盖 change.yaml 的模板 ID。
"""

from __future__ import annotations

import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402

import json
import shutil
import sys
import uuid
from pathlib import Path
from typing import Dict, Tuple

DEFAULT_TEMPLATE_ID = "10001"
DEFAULT_CHANGE = workspace_root() / "run" / "change.yaml"

# ── binary file extensions: skip content replacement ──────────────
_BINARY_EXTENSIONS: set[str] = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".svg",
    ".psd",
    ".mp3",
    ".wav",
    ".ogg",
    ".bin",
    ".atlas",
    ".bytes",
    ".fairy",
    ".cache",
    ".zip",
    ".exe",
    ".ttf",
    ".plist",
    ".pkm",
    ".webp",
    ".dds",
}


def _client_play_key(game_info: dict) -> str:
    """客户端类名前缀：play_key 原值，缺省则 game_key 首字母大写。"""
    play_key = str(game_info.get("play_key") or "").strip()
    if play_key:
        return play_key
    game_key = str(game_info.get("game_key") or "").strip()
    return (game_key[:1].upper() + game_key[1:]) if game_key else ""


def _read_spce_info(spce_info_path: Path) -> Tuple[int, str]:
    """从 xc_spce_info.json 读 game_id + 客户端 PlayKey。

    返回 (game_id, play_key)。
    """
    with open(spce_info_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    resolved = Path(spce_info_path).resolve()
    repo = next((parent for parent in [resolved, *resolved.parents] if ((parent / "SKILL.md").is_file() and (parent / "scripts").is_dir())), None)
    if repo is not None:
        common = repo / "scripts" / "common"
        if str(common) not in sys.path:
            sys.path.insert(0, str(common))
        from game_identity import apply_game_config
        data = apply_game_config(data, repo)

    game_info = data.get("game_info", {})
    game_id = game_info.get("game_id")
    play_key = _client_play_key(game_info)

    if not game_id or not play_key:
        raise ValueError("missing game_info.game_id or client play_key/game_key in %s" % spce_info_path)

    return int(game_id), play_key


def _read_template_id(change_path: Path) -> str:
    """读 change.yaml → project_info.baseline_game_id；旧文件的 template_id 仍可用；缺失/空 → 10001。"""
    if not change_path.is_file():
        return DEFAULT_TEMPLATE_ID
    try:
        import yaml

        data = yaml.safe_load(change_path.read_text(encoding="utf-8-sig")) or {}
    except Exception:  # noqa: BLE001 - 无 PyYAML / 格式异常时按默认模板
        data = {}
    if not isinstance(data, dict):
        return DEFAULT_TEMPLATE_ID
    project = data.get("project_info") or {}
    if not isinstance(project, dict):
        return DEFAULT_TEMPLATE_ID
    value = str(project.get("baseline_game_id") or project.get("template_id") or "").strip()
    return value or DEFAULT_TEMPLATE_ID


def _resolve_source_id(code_root: Path, kind: str, template_id: str) -> str:
    """按 template_id 找资源；不存在时降级 10001。"""
    if kind == "assets":
        probe = lambda tid: code_root / "assets" / tid  # noqa: E731
    elif kind == "assets_meta":
        probe = lambda tid: code_root / "assets" / (tid + ".meta")  # noqa: E731
    elif kind == "fgui":
        probe = lambda tid: code_root / "fgui_game" / ("fgui_game_" + tid)  # noqa: E731
    else:
        raise ValueError("unknown source kind: %s" % kind)
    for candidate in (template_id, DEFAULT_TEMPLATE_ID):
        if candidate and probe(candidate).exists():
            return candidate
    return ""


def _derive_tokens(target_id: int, game_name: str, source_template_id: str) -> Dict[str, str]:
    # game_name 已是 PascalCase（如 XueZhan）
    # Xxx → PascalCase（首字母大写），xxx → 全小写
    tokens: Dict[str, str] = {}
    if source_template_id:
        tokens[source_template_id] = str(target_id)
    # 历史模板均派生自 10001；保留 10001 的 token 兼容
    if DEFAULT_TEMPLATE_ID != str(target_id):
        tokens.setdefault(DEFAULT_TEMPLATE_ID, str(target_id))
    tokens["Xxx"] = game_name
    tokens["xxx"] = game_name.lower()
    return tokens


def _is_binary(path: Path) -> bool:
    return path.suffix.lower() in _BINARY_EXTENSIONS


def _fn_replace(name: str, tokens: Dict[str, str]) -> str:
    result = name
    for old, new in tokens.items():
        result = result.replace(old, new)
    return result


def _content_replace(text: str, tokens: Dict[str, str]) -> str:
    result = text
    for old, new in tokens.items():
        result = result.replace(old, new)
    return result


def _clear_tree(path: Path) -> None:
    """Recursively delete contents of path, ignoring locked files."""
    for child in sorted(path.iterdir(), key=lambda p: p.is_dir(), reverse=True):
        try:
            if child.is_dir():
                _clear_tree(child)
                child.rmdir()
            else:
                child.unlink()
        except PermissionError:
            print("  [skip-locked] %s" % child, flush=True)


def _copy_tree(src: Path, dst: Path, tokens: Dict[str, str]) -> None:
    if dst.exists():
        try:
            shutil.rmtree(dst)
        except PermissionError:
            print("  [clear-tree] rmtree locked, falling back to per-file clear", flush=True)
            _clear_tree(dst)

    for item in src.rglob("*"):
        rel = item.relative_to(src)
        new_parts = [_fn_replace(p, tokens) for p in rel.parts]

        if item.is_dir():
            new_dir = dst.joinpath(*new_parts)
            new_dir.mkdir(parents=True, exist_ok=True)
        else:
            new_file = dst.joinpath(*new_parts)
            new_file.parent.mkdir(parents=True, exist_ok=True)

            if _is_binary(item):
                shutil.copy2(item, new_file)
            else:
                raw = item.read_text(encoding="utf-8", errors="replace")
                cooked = _content_replace(raw, tokens)
                new_file.write_text(cooked, encoding="utf-8")


def _regenerate_meta_uuids(node) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "uuid" and isinstance(value, str):
                node[key] = str(uuid.uuid4())
            else:
                _regenerate_meta_uuids(value)
    elif isinstance(node, list):
        for item in node:
            _regenerate_meta_uuids(item)


def _copy_asset_meta(src: Path, dst: Path) -> None:
    """复制 assets/<template_id>.meta → assets/<client_res_id>.meta，重生成 uuid。"""
    if not src.is_file():
        print("  [WARN] asset meta missing, skip: %s" % src, flush=True)
        return
    try:
        data = json.loads(src.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("invalid asset meta %s: %s" % (src, exc))
    if isinstance(data, dict):
        _regenerate_meta_uuids(data)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("  meta:   %s → %s (uuid regenerated)" % (src, dst), flush=True)


def scaffold(code_root: Path, bundle_id: int, game_name: str, template_id: str) -> None:
    asset_src_id = _resolve_source_id(code_root, "assets", template_id)
    meta_src_id = _resolve_source_id(code_root, "assets_meta", asset_src_id or template_id)
    fgui_src_id = _resolve_source_id(code_root, "fgui", template_id)

    if not asset_src_id:
        raise FileNotFoundError(
            "assets template missing: %s"
            % (code_root / "assets" / (template_id or DEFAULT_TEMPLATE_ID))
        )
    if not fgui_src_id:
        raise FileNotFoundError(
            "FGUI template missing: %s"
            % (code_root / "fgui_game" / ("fgui_game_" + (template_id or DEFAULT_TEMPLATE_ID)))
        )

    assets_src = code_root / "assets" / asset_src_id
    fgui_src = code_root / "fgui_game" / ("fgui_game_" + fgui_src_id)

    assets_tokens = _derive_tokens(bundle_id, game_name, asset_src_id)
    fgui_tokens = _derive_tokens(bundle_id, game_name, fgui_src_id)

    fgui_dst = code_root / "fgui_game" / ("fgui_game_%d" % bundle_id)
    assets_dst = code_root / "assets" / str(bundle_id)
    assets_meta_dst = code_root / "assets" / ("%d.meta" % bundle_id)

    print(
        "[scaffold-client] bundleId=%d  gameName=%s  templateId=%s"
        % (bundle_id, game_name, template_id or DEFAULT_TEMPLATE_ID)
    )
    print("  assets source: %s (meta=%s)" % (asset_src_id, meta_src_id or "missing"))
    print("  FGUI source:   %s" % fgui_src_id)
    print("  FGUI:   %s → %s" % (fgui_src, fgui_dst))
    print("  assets: %s → %s" % (assets_src, assets_dst))

    if fgui_src.resolve() == fgui_dst.resolve():
        print("  [SKIP] FGUI source == target, keep existing")
    else:
        _copy_tree(fgui_src, fgui_dst, fgui_tokens)
    if assets_src.resolve() == assets_dst.resolve():
        print("  [SKIP] assets source == target, keep existing")
    else:
        _copy_tree(assets_src, assets_dst, assets_tokens)
    if meta_src_id:
        meta_src = code_root / "assets" / (meta_src_id + ".meta")
        if meta_src.resolve() == assets_meta_dst.resolve():
            print("  [SKIP] asset meta source == target, keep existing")
        else:
            _copy_asset_meta(meta_src, assets_meta_dst)

    print("[scaffold-client] done.")


# ── CLI ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="scaffold mahjong client from template")
    parser.add_argument("--spce-info", required=True,
                        help="path to xc_spce_info.json (e.g. req/xc_spce_info.json)")
    parser.add_argument("--code-root", required=True,
                        help="client root (e.g. xcodeDev/game/client)")
    parser.add_argument("--change", default=str(DEFAULT_CHANGE),
                        help="path to change.yaml (default: run/change.yaml)")
    parser.add_argument("--template-id", default="",
                        help="override client template id; default from change.yaml project_info.baseline_game_id")
    parser.add_argument("--client-res-id", default="",
                        help="client bundle id (client_res_id); default game_id")
    args = parser.parse_args()

    spce_info_path = Path(args.spce_info).resolve()
    code_root = Path(args.code_root).resolve()
    change_path = Path(args.change)
    if not change_path.is_absolute():
        change_path = (Path.cwd() / change_path).resolve()

    bundle_id, gname = _read_spce_info(spce_info_path)
    if args.client_res_id.strip():
        bundle_id = int(args.client_res_id.strip())
    tid = args.template_id.strip() or _read_template_id(change_path)
    scaffold(code_root, bundle_id, gname, tid)
