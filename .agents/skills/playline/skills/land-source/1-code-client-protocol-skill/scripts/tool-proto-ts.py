# -*- coding: utf-8 -*-

# @xc.asset id: tool-proto-ts
# @layer: tool
# @stage: code
# @profile: -
# @purpose: tool-proto-ts
# @owners: tools

"""客户端 proto→ts 编译：编译 `contract/protocol/` 下多个 .proto → `assets/<client_res_id>/script/protocol/*.ts`。

真相源为多个 .proto 文件（框架层 / 系列层 / 玩法层），非单一文件：
  - <series>_protocol.proto → <series>_protocol.ts（业务消息 {SERIES}_XYID 段）
  - <game>_protocol.proto → <game>_protocol.ts（玩法私有 {GAME}_XYID 段，条件层）
  - lml_protocol.proto 为 import 依赖，客户端已存在 `base_mahjong/protocol/lml_protocol.ts`，不重复落盘。

工具链：protoc（服务端 lib/tools3rd）+ protoc-gen-ts_proto 插件（client/dts/protoc node_modules，通过 npm install 安装 ts-proto 包自动生成）。
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile

import yaml
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parents[4]  # skills/land-source/1-code-client-protocol-skill/scripts → 技能包
_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import resolve_workspace_path, workspace_root  # noqa: E402
WORKSPACE = workspace_root()
SPCE_INFO_JSON_REL = "req/xc_spce_info.json"

GATE_ID = "CLIENT_GEN_PROTO"

# 对齐 client/dts/protoc/proto2ts.bat 的 ts-proto 编译选项
TS_PROTO_OPTS = [
    "--ts_proto_opt=esModuleInterop=true",
    "--ts_proto_opt=forceLong=number",
    "--ts_proto_opt=snakeToCamel=false",
    "--ts_proto_opt=outputJsonMethods=false",
    "--ts_proto_opt=outputClientImpl=false",
    "--ts_proto_opt=outputPartialMethods=false",
]

# 麻将工程运行时头部约定（对齐 base_mahjong/protocol/lml_protocol.ts）：
#   不用 import "protobufjs/minimal" / import "long"，改用全局 protobuf + type Long = number
HEADER_FROM = 'import Long from "long";\nimport _m0 from "protobufjs/minimal";'
HEADER_TO = "type Long = number;\n\nconst _m0 = protobuf\n"

# 兜底：新版 ts-proto（v1.181+）不再生成 import Long，只有 import _m0
HEADER_FROM_MINIMAL = 'import _m0 from "protobufjs/minimal";'
HEADER_TO_MINIMAL = "const _m0 = protobuf"

# ts-proto 的 int64 解码会生成 longToNumber + _m0.util.Long 绑定，依赖运行时 Long 库；
# 麻将工程用全局 protobuf + type Long = number，必须替换成纯 number 实现。
LONG_HELPER_RE = re.compile(
    r"function longToNumber\(long: Long\): number \{.*?\n\}\n\nif \(_m0\.util\.Long !== Long\) \{.*?\n\}\n",
    re.S,
)
LONG_HELPER_TO = 'function longToNumber(long: Long): number {\n  return Number(long);\n}\n'

# <series>_protocol.proto import lml_protocol，客户端真实落点在 base_mahjong/protocol/
IMPORT_FROM = 'from "./mah_frame/protocol/lml_protocol";'
IMPORT_TO = 'from "../../base_mahjong/protocol/lml_protocol";'


def _module_from_scope(scope: str) -> Path | None:
    """`<module>/blueprint/runtime/client_scope.yaml` → `<module>`。"""
    if not scope:
        return None
    path = Path(scope).resolve()
    if path.name != "client_scope.yaml" or len(path.parents) < 3:
        return None
    return path.parents[2]


def _load_spce_info(module_dir: Path | None = None) -> dict:
    """读模块级 change.yaml（优先）/ 全局 change.yaml / xc_spce_info.json。"""
    candidates = []
    if module_dir is not None:
        candidates.append(Path(module_dir) / "change.yaml")
    candidates.append(WORKSPACE / "run/change.yaml")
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
    common = PROJECT_ROOT / "scripts" / "common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from game_identity import apply_game_config
    return apply_game_config(data, PROJECT_ROOT)


def _import_rewrite() -> tuple[str, str]:
    """从 profile contract 读 proto import 重写规则；缺失回退现有常量。"""
    common = PROJECT_ROOT / "scripts" / "common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    try:
        import profile_yaml
        contract = profile_yaml.contract_section("client", root=PROJECT_ROOT)
        proto = ((contract.get("codegen") or {}).get("proto_ts") or {})
        return (
            str(proto.get("import_from") or IMPORT_FROM),
            str(proto.get("import_to") or IMPORT_TO),
        )
    except Exception:  # noqa: BLE001
        return IMPORT_FROM, IMPORT_TO


def _resolve_plugin(client_code_root: Path) -> Path:
    base = client_code_root / "dts/protoc/node_modules/.bin/protoc-gen-ts_proto"
    if sys.platform == "win32":
        return (client_code_root / "dts/protoc/node_modules/.bin/protoc-gen-ts_proto.cmd").resolve()
    return base.resolve()


def _run_compile(protoc: Path, plugin: Path, proto_files: list[Path], server_src: Path, out_dir: Path, timeout: int) -> tuple[int, str]:
    cmd = [str(protoc)]
    cmd += TS_PROTO_OPTS
    cmd += ["--plugin=protoc-gen-ts_proto=%s" % plugin]
    cmd += ["--ts_proto_out=%s" % out_dir]
    cmd += ["--proto_path=%s" % proto_files[0].parent, "--proto_path=%s" % server_src]
    cmd += [str(f) for f in proto_files]

    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return proc.returncode, ((proc.stdout or "") + (proc.stderr or "")).strip()


def _postprocess(ts_path: Path, sibling_stems: set[str], client_code_root: Path) -> None:
    """把 ts-proto 标准头部改成麻将工程运行时格式，并把 lml / 同目录协议 import 指向真实落点。"""
    content = ts_path.read_text(encoding="utf-8")
    # 标准头部（含 import Long）
    content = content.replace(HEADER_FROM, HEADER_TO)
    # 兜底：新版 ts-proto 不再生成 import Long，单独替换
    content = content.replace(HEADER_FROM_MINIMAL, HEADER_TO_MINIMAL)
    # lml import 路径修正（profile contract 可覆盖）
    import_from, import_to = _import_rewrite()
    content = content.replace(import_from, import_to)
    # int64 解码 helper 去 Long 运行时依赖
    content = LONG_HELPER_RE.sub(LONG_HELPER_TO, content)
    # 同批编译的兄弟协议：ts-proto 按 proto 包路径生成相对路径，
    # 客户端实际与产物同目录平铺（如 ./game_<key>/common_game/protocol/<series>_protocol → ./<series>_protocol）
    content = re.sub(
        r'from "\./(?:[^"\n]+/)?([A-Za-z0-9_]+)";',
        lambda m: ('from "./%s";' % m.group(1)) if m.group(1) in sibling_stems else m.group(0),
        content,
    )
    ts_path.write_text(content, encoding="utf-8")


PROTOBUF_GLOBAL_SHIM = """// Type-only global for generated protocol TS. The runtime provides `protobuf`
// via the game framework global; do not add a runtime import (Cocos rejects
// directory imports such as ../../dts/protoc/node_modules/protobufjs).
import type * as protobufTypes from "./protoc/node_modules/protobufjs";

declare global {
  const protobuf: typeof protobufTypes;
}
"""


def _series_token(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "", name).upper()


def _render_token(value: str, ctx: dict) -> str:
    out = str(value)
    for key, val in ctx.items():
        out = out.replace("{%s}" % key, val)
    return out


def baseline_protocol_retires(rename_cfg: dict, series: str, game: str) -> list[dict]:
    """脚手架把模板协议改名后的替换计划。

    series_proto（麻将 common_protocol）→ {series}_protocol。
    game_proto（simple_protocol）→ {game}_protocol。
    文本对只取带对应占位符的标识符替换，避免把中文说明扫进另一层。
    """
    cfg = rename_cfg or {}
    ctx = {
        "series": series,
        "game": game,
        "SERIES": _series_token(series),
        "GAME": _series_token(game),
    }

    def pairs_for(*markers: str) -> list[tuple[str, str]]:
        found = []
        for raw in cfg.get("text") or []:
            if not (isinstance(raw, (list, tuple)) and len(raw) == 2):
                continue
            old, new = str(raw[0]), str(raw[1])
            blob = old + new
            if not any(marker in blob for marker in markers):
                continue
            left, right = _render_token(old, ctx), _render_token(new, ctx)
            if left and left != right:
                found.append((left, right))
        found.sort(key=lambda item: len(item[0]), reverse=True)
        return found

    plans = []
    series_stem = str(cfg.get("series_proto") or "").strip()
    game_stem = str(cfg.get("game_proto") or "").strip()
    if series_stem and series:
        new_stem = "%s_protocol" % series
        if series_stem != new_stem:
            plans.append({
                "old": series_stem,
                "new": new_stem,
                "pairs": pairs_for("{SERIES}", "{series}"),
            })
    if game_stem and game:
        new_stem = "%s_protocol" % game
        if game_stem != new_stem:
            plans.append({
                "old": game_stem,
                "new": new_stem,
                "pairs": pairs_for("{GAME}", "{game}"),
            })
    return plans


class TemplateWriteForbidden(RuntimeError):
    """写盘路径落在基线模板，或扫描根不是本玩法 bundle。失败前不改任何文件。"""


def client_bundle_root(output_dir: Path) -> Path:
    """协议目录 `assets/<client_res_id>/script/protocol` 对应的当前玩法包。"""
    return output_dir.parents[1]


def template_roots(client_code_root: Path, project_info: dict | None) -> list[Path]:
    """基线模板目录。baseline_game_id / template_client_code 缺失时仍保护 assets/10001。"""
    project = project_info or {}
    found: list[Path] = []
    template_code = str(project.get("template_client_code") or "").strip()
    if template_code:
        path = Path(template_code)
        if not path.is_absolute():
            path = resolve_workspace_path(str(path))
        found.append(path)
    baseline_id = str(project.get("baseline_game_id") or project.get("template_id") or "10001").strip() or "10001"
    found.append(client_code_root / "assets" / baseline_id)
    unique: list[Path] = []
    seen: set[str] = set()
    for root in found:
        key = str(root.resolve())
        if key not in seen:
            seen.add(key)
            unique.append(root)
    return unique


def _contains(root: Path, path: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def assert_play_write(path: Path, play_root: Path, baseline_roots: list[Path] | None = None) -> None:
    """落点必须在本玩法 bundle 内，且不能落在任一模板目录内。"""
    if not _contains(play_root, path):
        raise TemplateWriteForbidden("只允许改本玩法 bundle %s，拒绝 %s" % (play_root, path))
    for root in baseline_roots or []:
        if _contains(root, path):
            raise TemplateWriteForbidden("禁止修改模板 %s" % path)


def assert_scan_root(bundle_root: Path, play_root: Path, baseline_roots: list[Path] | None = None) -> None:
    """扫描根必须正好是本玩法 bundle。与模板相同、包含模板或被模板包含时直接拒绝。"""
    if bundle_root.resolve() != play_root.resolve():
        raise TemplateWriteForbidden("协议替换只能扫本玩法 bundle %s，拒绝 %s" % (play_root, bundle_root))
    for root in baseline_roots or []:
        if bundle_root.resolve() == root.resolve() or _contains(bundle_root, root) or _contains(root, bundle_root):
            raise TemplateWriteForbidden("扫描根与模板重叠，拒绝改写: %s" % bundle_root)


def apply_baseline_protocol_retire(
    output_dir: Path,
    bundle_root: Path,
    plans: list[dict],
    compiled_stems: set[str],
    baseline_roots: list[Path] | None = None,
) -> list[str]:
    """新协议 ts 已落盘时，只在当前玩法包内删掉拷贝来的模板协议，并把仍引用旧模块的脚本改到新文件。

    bundle_root 必须正好是 assets/<client_res_id>。扫到模板、或落点不在本玩法 bundle 内，
    直接失败且不改文件。本批 proto 自己就叫这个旧文件名时不删。替换文件还不在时不删。
    """
    play_root = client_bundle_root(output_dir)
    assert_scan_root(bundle_root, play_root, baseline_roots)
    notes: list[str] = []
    for plan in plans:
        old = plan["old"]
        new = plan["new"]
        if old in compiled_stems:
            continue
        if not (output_dir / ("%s.ts" % new)).is_file():
            continue
        if bundle_root.is_dir():
            for ts in sorted(bundle_root.rglob("*.ts")):
                if ts.name in ("%s.ts" % new, "%s.ts" % old):
                    continue
                try:
                    text = ts.read_text(encoding="utf-8")
                except OSError:
                    continue
                if old not in text:
                    continue
                updated = text.replace(old, new)
                for left, right in plan.get("pairs") or []:
                    updated = updated.replace(left, right)
                if updated != text:
                    assert_play_write(ts, play_root, baseline_roots)
                    ts.write_text(updated, encoding="utf-8")
                    notes.append("rewrite %s" % ts)
        for name in ("%s.ts" % old, "%s.ts.meta" % old):
            path = output_dir / name
            if path.is_file():
                assert_play_write(path, play_root, baseline_roots)
                path.unlink()
                notes.append("delete %s" % name)
    return notes


def _scaffold_rename() -> dict:
    common = PROJECT_ROOT / "scripts" / "common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    try:
        import profile_yaml
        profile = profile_yaml.project_profile(PROJECT_ROOT)
    except Exception:  # noqa: BLE001
        return {}
    if not profile or not re.fullmatch(r"[A-Za-z0-9_-]+", profile):
        return {}
    try:
        path = profile_yaml.resolve_skill_yaml(
            PROJECT_ROOT / "skills/freeze-contract/freeze-contract-scaffold-skill",
            "scaffold.yaml",
            PROJECT_ROOT,
        )
    except FileNotFoundError:
        return {}
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return ((data.get("scaffold") or {}).get("rename") or {})


def rebase_prewrite_snapshot(module_dir: Path) -> str:
    """import 改写落盘后重拍写前快照，并重建 plan。

    第 0 步的快照早于这次改写。不重拍的话，后续 prewrite 会整批
    file_changed_since_snapshot。回归步不得调用。
    """
    tool = PROJECT_ROOT / "scripts/client/tool-client-action.py"
    if not tool.is_file():
        return "缺 %s" % tool
    runtime = module_dir / "land-source" / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    snap = subprocess.run(
        [sys.executable, str(tool), "snapshot", "--module-dir", str(module_dir),
         "--reset", "--reason", "proto import 改写落盘后重拍写前快照"],
        cwd=str(PROJECT_ROOT),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    snap_out = (snap.stdout or snap.stderr or "").strip()
    print(snap_out, flush=True)
    if snap.returncode != 0:
        return "写前快照重拍失败: %s" % snap_out[-300:]
    log = runtime / "client_prewrite_log.json"
    log.write_text('{"version": 1, "records": []}\n', encoding="utf-8")
    for pattern in ("client_action_plan*.json", "client_action_plan*.md"):
        for stale in runtime.glob(pattern):
            stale.unlink()
    plan = subprocess.run(
        [sys.executable, str(tool), "plan", "--module-dir", str(module_dir)],
        cwd=str(PROJECT_ROOT),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    plan_out = (plan.stdout or plan.stderr or "").strip()
    print(plan_out, flush=True)
    plan_path = runtime / "client_action_plan.json"
    if not plan_path.is_file():
        return "动作计划未生成: %s" % plan_out[-300:]
    if plan.returncode not in (0, 1):
        return "动作计划重建失败: %s" % plan_out[-300:]
    return ""


def protocol_write_decision(action: str | None, exists: bool) -> str:
    """create/regenerate 覆盖写出。已声明的其它动作不覆盖。

    变更集没声明、目标文件也不存在时必须写出：协议 ts 只能由 proto 编译得到，
    不能因为原子链路没写 create 就把本玩法 proto 跳过，再以「未生成任何产物」失败。
    未声明但文件已在盘上时不覆盖基线。
    """
    if action in ("create", "regenerate"):
        return "write"
    if action:
        return "skip"
    return "skip" if exists else "write"


def _ensure_protobuf_global(client_code_root: Path) -> None:
    """生成物使用全局 protobuf；确保项目有 type-only 全局声明。"""
    path = client_code_root / "dts/protobuf-global.d.ts"
    if path.is_file():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(PROTOBUF_GLOBAL_SHIM, encoding="utf-8", newline="\n")
    print("[client-gen-proto] 已补类型 shim: %s" % path, flush=True)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="客户端 proto→ts 编译：contract/protocol/*.proto → script/protocol/*.ts"
    )
    p.add_argument("--timeout", type=int, default=180)
    p.add_argument("--out", default=None)
    p.add_argument("--module-dir", default="",
                   help="模块目录；优先读其 change.yaml，缺省从 --scope 推导")
    p.add_argument("--scope", default="",
                   help="client_scope.yaml；只写 create/regenerate 的 *_protocol.ts")
    args = p.parse_args(argv)

    errors: list[str] = []
    generated: list[str] = []

    def _fail(msg: str) -> int:
        errors.append(msg)
        print(msg, flush=True)
        result = {
            "gate_id": GATE_ID,
            "status": "FAIL",
            "errors": errors,
            "next_action": "fix_task",
        }
        if args.out:
            out = Path(args.out)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 2

    try:
        module_dir = Path(args.module_dir).resolve() if args.module_dir else _module_from_scope(args.scope)
        spce_info = _load_spce_info(module_dir)
        gi = spce_info["game_info"]
        game_id = gi["game_id"]
        client_res_id = str(gi.get("client_res_id") or game_id)
        client_code_root = (WORKSPACE / spce_info["project_info"]["client_code_root"]).resolve()
        server_code_root = (WORKSPACE / spce_info["project_info"]["server_code_root"]).resolve()
        _ensure_protobuf_global(client_code_root)
    except Exception as exc:
        return _fail("[FAIL] 读 xc_spce_info.json 失败: %s" % exc)

    try:
        import shutil
        name = "protoc.exe" if sys.platform == "win32" else "protoc"
        candidates = [
            server_code_root.parents[1] / "lib" / "tools3rd" / name,
            WORKSPACE / "xcodeDev/game/server/lib/tools3rd" / name,
            client_code_root / "dts/protoc/node_modules/protoc/bin" / name,
        ]
        found = shutil.which("protoc")
        if found:
            candidates.insert(0, Path(found))
        protoc = next((Path(c).resolve() for c in candidates if Path(c).is_file()),
                      Path(candidates[0]).resolve())
        plugin = _resolve_plugin(client_code_root)
    except Exception as exc:
        return _fail("[FAIL] 解析 code_root 失败: %s" % exc)

    proto_dir = (WORKSPACE / "run" / game_id / "contract/protocol").resolve()
    server_src = (server_code_root / "src").resolve()
    output_dir = (client_code_root / "assets" / client_res_id / "script/protocol").resolve()
    baselines = template_roots(client_code_root, spce_info.get("project_info"))
    play_root = client_bundle_root(output_dir)
    try:
        assert_scan_root(play_root, play_root, baselines)
        assert_play_write(output_dir, play_root, baselines)
    except TemplateWriteForbidden as exc:
        return _fail("[FAIL] %s" % exc)

    if not protoc.is_file():
        return _fail("[FAIL] 找不到 protoc: %s" % protoc)
    if not plugin.is_file():
        return _fail(
            "[FAIL] 找不到 protoc-gen-ts_proto 插件: %s\n"
            "   请先在 client/dts/protoc 执行 npm install（--ignore-scripts）安装 ts-proto" % plugin
        )
    if not proto_dir.is_dir():
        return _fail("[FAIL] 找不到 proto 源目录: %s" % proto_dir)

    all_proto_files = sorted(proto_dir.glob("*.proto"))
    if not all_proto_files:
        return _fail("[FAIL] proto 源目录为空: %s" % proto_dir)

    # 被同目录其它 proto 显式 import 的文件（如玩法 proto import 系列 proto）由 server_src 提供，
    # 不能与本批产物重复编译，否则同包同名 message 会冲突。
    imported_stems: set[str] = set()
    for f in all_proto_files:
        try:
            text = f.read_text(encoding="utf-8")
        except OSError:
            continue
        for imp in re.findall(r'import\s+"([^"]+\.proto)"', text):
            imported_stems.add(Path(imp).stem)
    proto_files = [f for f in all_proto_files if f.stem not in imported_stems]
    if not proto_files:
        return _fail("[FAIL] 所有 proto 均被他文件 import，无可编译产物: %s" % proto_dir)

    scope_actions: dict[str, str] = {}
    if args.scope:
        scope_path = Path(args.scope)
        if not scope_path.is_file():
            return _fail("[FAIL] --scope 文件不存在: %s" % scope_path)
        try:
            scope_data = yaml.safe_load(scope_path.read_text(encoding="utf-8")) or {}
            for rows in (scope_data.get("modules") or {}).values():
                for row in rows or []:
                    action = str(row.get("代码动作") or "").strip()
                    for key in ("基座落点", "新玩法落点"):
                        for part in str(row.get(key) or "").split(","):
                            m = re.search(r"([A-Za-z0-9_./-]+\.ts)", part)
                            if m:
                                scope_actions[Path(m.group(1)).name] = action
        except Exception as exc:
            return _fail("[FAIL] 解析 --scope 失败: %s" % exc)

    print("[client-gen-proto] protoc=%s" % protoc, flush=True)
    print("[client-gen-proto] plugin=%s" % plugin, flush=True)
    print("[client-gen-proto] proto_dir=%s" % proto_dir, flush=True)
    print("[client-gen-proto] compile=%s" % ", ".join(f.name for f in proto_files), flush=True)
    print("[client-gen-proto] output=%s" % output_dir, flush=True)

    sibling_stems = {f.stem for f in all_proto_files}
    if output_dir.is_dir():
        sibling_stems |= {p.stem for p in output_dir.glob("*.ts")}

    with tempfile.TemporaryDirectory() as tmp:
        tmp_out = Path(tmp) / "out"
        tmp_out.mkdir(parents=True, exist_ok=True)

        try:
            rc, extra = _run_compile(protoc, plugin, proto_files, server_src, tmp_out, args.timeout)
        except subprocess.TimeoutExpired:
            return _fail("[FAIL] proto 编译超时 (%ss)" % args.timeout)
        except OSError as exc:
            return _fail("[FAIL] proto 编译无法执行: %s" % exc)

        if extra:
            print(extra, flush=True)
        if rc != 0:
            return _fail("[FAIL] proto 编译失败 (rc=%s)\n%s" % (rc, extra[-800:] if extra else "(无输出)"))

        output_dir.mkdir(parents=True, exist_ok=True)
        for f in proto_files:
            ts_name = f.stem + ".ts"
            src = tmp_out / ts_name
            if not src.is_file():
                errors.append("[WARN] 未生成 %s（跳过）" % ts_name)
                continue
            # 对所有产物统一后处理（头部改写 + lml / 兄弟协议 import 路径修正；无匹配时为空操作）
            _postprocess(src, sibling_stems, client_code_root)
            dst = output_dir / ts_name
            try:
                assert_play_write(dst, play_root, baselines)
            except TemplateWriteForbidden as exc:
                return _fail("[FAIL] %s" % exc)
            if args.scope:
                action = scope_actions.get(ts_name)
                if protocol_write_decision(action, dst.is_file()) != "write":
                    print("[client-gen-proto] 跳过 %s（%s）" % (ts_name, action or "未声明"), flush=True)
                    if action and not dst.is_file():
                        errors.append("[FAIL] %s 已声明为 %s，但文件不存在且该动作不允许编译落盘" % (ts_name, action))
                    continue
                if not action:
                    print("[client-gen-proto] %s 未在变更集声明且目标不存在，按 proto 编译落盘" % ts_name, flush=True)
            dst.write_bytes(src.read_bytes())
            generated.append(str(dst))
            print("[client-gen-proto] 生成 %s → %s" % (ts_name, dst), flush=True)

    missing = [f.stem + ".ts" for f in proto_files if not (output_dir / (f.stem + ".ts")).is_file()]
    if missing:
        return _fail("[FAIL] 协议 ts 未落盘: %s" % ", ".join(missing))
    retired: list[str] = []
    if not errors:
        gi_series = str(gi.get("logic_series") or "").strip()
        gi_game = str(gi.get("logic_game") or "").strip()
        try:
            retired = apply_baseline_protocol_retire(
                output_dir,
                play_root,
                baseline_protocol_retires(_scaffold_rename(), gi_series, gi_game),
                {f.stem for f in proto_files},
                baselines,
            )
        except TemplateWriteForbidden as exc:
            return _fail("[FAIL] %s" % exc)
        for note in retired:
            print("[client-gen-proto] %s" % note, flush=True)
    if not generated:
        print("[client-gen-proto] 没有需要覆盖的协议文件", flush=True)

    if not errors and module_dir is not None:
        rebase_error = rebase_prewrite_snapshot(module_dir)
        if rebase_error:
            errors.append("[FAIL] %s" % rebase_error)
            print("[FAIL] %s" % rebase_error, flush=True)

    result = {
        "gate_id": GATE_ID,
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "generated": generated,
        "retired": retired,
        "output_dir": str(output_dir),
        "next_action": "continue" if not errors else "fix_task",
    }
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
