# -*- coding: utf-8 -*-

# @xc.asset id: tool-da-scaffold-client
# @layer: tool
# @stage: da
# @profile: -
# @purpose: 客户端空工程脚手架（零参数：身份读 xc_spce_info.json，客户端模板读 change.yaml，路径读 bundle.yaml）
# @owners: tools

"""客户端骨架 CLI。profile 来自 xc_spce_info.json；template_id/code_root 优先读 change.yaml，bundle.scaffold_client 兜底。"""
from __future__ import annotations

import runpy
import sys

from pathlib import Path

from _identity import bundle_block, identity, resolve_repo_path  # noqa: E402
from bootstrap import workspace_root,  repo_root  # noqa: E402
from knowledge_paths import client_code_root, client_template_id  # noqa: E402

_SCRIPTS = Path(__file__).resolve().parent


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if argv:
        print("[ERR] scaffold_client 不接受参数，身份与路径由 json/yaml 解析", flush=True)
        return 2

    try:
        ident = identity()
        block = bundle_block(ident["profile"], "scaffold_client")
    except SystemExit as e:
        print(e, flush=True)
        return 2

    if block.get("enabled") is False:
        print("[SKIP] scaffold_client.enabled != true", flush=True)
        return 0

    raw_entry = block.get("entry")
    entry = (
        resolve_repo_path(str(raw_entry))
        if raw_entry
        else _SCRIPTS / "tpl-da-script-scaffold-client.py"
    )
    if not entry.is_file():
        print("[ERR] profile client scaffold missing: %s" % entry.as_posix(), flush=True)
        return 2

    # code_root 优先读 change.yaml（project_info.client_code_root），bundle 只做兜底
    try:
        code_root = client_code_root()
    except Exception:  # noqa: BLE001
        code_root = None
    if not code_root or not code_root.is_dir():
        if not block.get("code_root"):
            print("[ERR] change.yaml project_info.client_code_root 与 scaffold_client.code_root 均未声明", flush=True)
            return 2
        code_root = resolve_repo_path(str(block["code_root"]))
    template_id = client_template_id()
    change_path = repo_root() / workspace_root() / "xtemp" / "change.yaml"

    print(
        "[scaffold-client] profile=%s module=%s"
        % (ident["profile"], ident["module"]),
        flush=True,
    )
    print(
        "[scaffold-client] rules=%s code_root=%s template_id=%s"
        % (entry.as_posix(), code_root.as_posix(), template_id),
        flush=True,
    )

    game_id = ident["module"]
    # 客户端 bundle 目录按 client_res_id；play_mode 变体不得新建 assets/<game_id>
    bundle_id = ident.get("client_res_id") or game_id
    fgui_dst = code_root / "fgui_game" / ("fgui_game_%s" % bundle_id)
    assets_dst = code_root / "assets" / str(bundle_id)
    if (
        fgui_dst.is_dir()
        and any(fgui_dst.iterdir())
        and assets_dst.is_dir()
        and any(assets_dst.iterdir())
    ):
        print(
            "[SKIP] scaffold-client already exists: %s ; %s"
            % (fgui_dst.as_posix(), assets_dst.as_posix()),
            flush=True,
        )
        print("[OK] scaffold-client skipped module=%s bundle=%s" % (game_id, bundle_id), flush=True)
        return 0

    sys.argv = [
        str(entry),
        "--code-root",
        str(code_root),
        "--spce-info",
        str(repo_root() / workspace_root() / "doc" / "xc_spce_info.json"),
        "--change",
        str(change_path),
        "--template-id",
        template_id,
        "--client-res-id",
        str(bundle_id),
    ]
    runpy.run_path(str(entry), run_name="__main__")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
