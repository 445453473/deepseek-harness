#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-client-compile-ready
# @layer: tool
# @stage: code
# @profile: -
# @purpose: land-source 写码前的客户端编译就绪检查（compile.config / bundle.meta / protobuf type shim / splash）
# @owners: tools

"""客户端编译就绪检查。

在 land-source 0 和 blueprint 7-check 提前检查，避免写完代码才发现：
  - .cocoscli/compile.config.json 的 includePath 没包含 assets/<client_res_id>
  - assets/<client_res_id>.meta 不是 isBundle
  - 生成协议 TS 依赖 protobuf 全局，但缺 dts/protobuf-global.d.ts
  - 生成协议 TS 写了运行时 protobuf import（Cocos 运行时不支持目录导入）
  - tsconfig 没包含 dts/*.d.ts
  - 预览 splash 配置为空（warning，accept-build 预览前置用）

用法：
  py -3 scripts/client/tool-client-compile-ready.py --module-dir run/42332
  ... --strict
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import client_scope_lib as L

SHIM_REL = "dts/protobuf-global.d.ts"


def _client_root(ident: dict) -> Path:
    root = Path(ident.get("client_code_root") or "xcodeDev/game/client")
    if not root.is_absolute():
        root = Path(ident.get("client_code_root") or root)
    return root


def _load_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig", errors="replace"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _gap(kind: str, detail: str) -> dict:
    return {"kind": kind, "detail": detail}


def check(mod: Path) -> tuple[list[dict], list[dict], dict]:
    ident = L.identity(mod)
    client_root = _client_root(ident)
    res_id = str(ident.get("client_res_id") or ident.get("game_id"))
    bundle = "assets/%s" % res_id
    blocking: list[dict] = []
    warnings: list[dict] = []

    # 1. compile.config includePath
    compile_cfg_path = client_root / ".cocoscli/compile.config.json"
    cfg = _load_json(compile_cfg_path)
    if not cfg:
        blocking.append(_gap("compile_config_missing", str(compile_cfg_path)))
    else:
        include = [str(x).strip() for x in (cfg.get("includePath") or [])]
        if bundle not in include:
            blocking.append(_gap("compile_include_missing",
                                 "%s 的 includePath 不含 %s（当前：%s）"
                                 % (compile_cfg_path, bundle, ", ".join(include) or "空")))
        exclude = [str(x).strip() for x in (cfg.get("excludePath") or [])]
        if "assets/biz_modules" not in exclude and (client_root / "assets/biz_modules").is_dir():
            warnings.append(_gap("compile_exclude_biz_modules",
                                 "建议 excludePath 加 assets/biz_modules，避免脏 submodule 进入编译"))

    # 2. bundle meta isBundle
    meta_path = client_root / ("assets/%s.meta" % res_id)
    meta = _load_json(meta_path)
    if not meta:
        blocking.append(_gap("bundle_meta_missing", str(meta_path)))
    elif not bool((meta.get("userData") or {}).get("isBundle")):
        blocking.append(_gap("bundle_not_bundle",
                             "%s userData.isBundle 不是 true" % meta_path))

    # 3. protobuf type shim / runtime import
    shim_path = client_root / SHIM_REL
    shim_text = L.read_text(shim_path) if shim_path.is_file() else ""
    shim_ok = "declare global" in shim_text and "const protobuf" in shim_text
    proto_files = []
    for sub in ("script/protocol", "base_mahjong/protocol"):
        base = client_root / bundle / sub
        if base.is_dir():
            proto_files.extend(sorted(base.glob("*.ts")))
    generated = [p for p in proto_files if "const _m0 = protobuf" in L.read_text(p)]
    if generated and not shim_ok:
        blocking.append(_gap("protobuf_type_missing",
                             "生成协议依赖全局 protobuf，但缺 %s（type-only 全局声明）" % shim_path))
    for path in generated:
        text = L.read_text(path)
        if re.search(r"import\s+\*\s+as\s+protobuf\s+from\s+[\"'][^\"']*protobufjs", text) or \
           re.search(r"from\s+[\"']protobufjs[\"']", text):
            blocking.append(_gap("protobuf_runtime_import",
                                 "%s 写了运行时 protobuf import；Cocos 运行时不支持目录导入，删除并保留 type shim" % path))

    # 4. tsconfig 包含 dts/*.d.ts
    tsconfig = client_root / "tsconfig.json"
    if generated and tsconfig.is_file():
        ts_text = L.read_text(tsconfig)
        if "./dts/*.d.ts" not in ts_text and "./dts/**/*.d.ts" not in ts_text and "dts/*.d.ts" not in ts_text:
            blocking.append(_gap("tsconfig_dts_missing",
                                 "%s 的 include 未包含 dts/*.d.ts，protobuf type shim 不会进入编译" % tsconfig))

    # 5. splash（预览 warning，不阻断编译）
    builder_path = client_root / "settings/v2/packages/builder.json"
    builder = _load_json(builder_path)
    splash = (builder.get("splash-setting") or {}) if builder else {}
    url = str(splash.get("url") or "").strip()
    if builder and not url:
        warnings.append(_gap("splash_config_missing",
                             "%s splash-setting.url 为空；预览构建会报插屏图片拷贝失败" % builder_path))
    elif url.startswith("db://"):
        warnings.append(_gap("splash_url_db_scheme",
                             "splash-setting.url 用 db:// 时 formatSplashScreen 会 ENOENT；改用相对路径"))
    elif url and not (client_root / url).is_file():
        warnings.append(_gap("splash_file_missing",
                             "splash-setting.url 指向的文件不存在：%s" % (client_root / url)))

    meta_out = {
        "client_res_id": res_id,
        "bundle": bundle,
        "compile_config": str(compile_cfg_path),
        "generated_protocol_files": [str(p) for p in generated],
        "type_shim": str(shim_path),
    }
    return blocking, warnings, meta_out


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="客户端编译就绪检查")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--strict", action="store_true")
    p.add_argument("--out", default=None)
    args = p.parse_args(argv)

    mod = L.module_dir(args.module_dir)
    blocking, warnings, meta = check(mod)
    out = Path(args.out) if args.out else mod / "land-source/runtime/client_compile_ready.json"
    L.write_json(out, {"version": 1, "meta": meta, "blocking": blocking, "warnings": warnings})
    md = out.with_suffix(".md")
    lines = ["# 客户端编译就绪检查", "",
             "- client_res_id: `%s`" % meta["client_res_id"],
             "- 结论: " + ("通过" if not blocking else "存在阻断项"),
             "- 阻断: %d" % len(blocking),
             "- 警告: %d" % len(warnings), "", "## 阻断项", ""]
    lines += ["- `%s` %s" % (g["kind"], g["detail"]) for g in blocking] or ["无"]
    lines += ["", "## 警告", ""]
    lines += ["- `%s` %s" % (g["kind"], g["detail"]) for g in warnings] or ["无"]
    L.write_text(md, "\n".join(lines) + "\n")
    for g in blocking:
        print("  BLOCK %s  %s" % (g["kind"], g["detail"]))
    for g in warnings:
        print("  WARN  %s  %s" % (g["kind"], g["detail"]))
    print("结论：%s（blocking=%d, warnings=%d）"
          % ("通过" if not blocking else "存在阻断项", len(blocking), len(warnings)))
    print("READ report=%s" % out)
    return 1 if (args.strict and blocking) else 0


if __name__ == "__main__":
    sys.exit(main())
