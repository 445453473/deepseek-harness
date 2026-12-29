# -*- coding: utf-8 -*-

# @xc.asset id: tool-ci-backup-codegen-artifacts
# @layer: tool
# @stage: ci
# @profile: -
# @purpose: tool-ci-backup-codegen-artifacts
# @owners: tools
# @xc.role: generic-engine

"""备份写码生成产物，并追加模块级临时错误录（不进 git、默认不清）。

Usage:
  py -3 backup_codegen_artifacts.py \\
    --module-dir run/<module> \\
    --series-dir …/src/game_<series> \\
    --tag round1 --append-errors errors.md

路径约定：
  备份：仓库外 archive_root/<module>/land-source/YYYYMMDD-HHMMSS/{src,MANIFEST,ERRORS}
  错误录（按模块；**不在 runtime/**，避免被 brief 全清 runtime 删掉）：
    <module>/_meta/codegen_error_log.md
    - gitignore（随 run/）
    - 默认只追加；**仅** `--reset-log` 才清空后重写（须用户主动）
    - 写码 Agent 热路径不读；给人蒸馏 skill/短卡用
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import shutil
import sys
from pathlib import Path

_COMMON = Path(__file__).resolve().parents[1] / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import resolve_workspace_path  # noqa: E402


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def backup_root(module: str, stamp: str, override: str = "") -> Path:
    root = _repo_root()
    script = root / "scripts/common/tool-common-reset-run.py"
    spec = importlib.util.spec_from_file_location("common_clean_stage", script)
    module_impl = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module_impl
    spec.loader.exec_module(module_impl)
    raw = override or module_impl.default_backup_root()
    if not raw:
        raise ValueError("未配置仓库外备份根目录")
    archive = Path(raw)
    if not archive.is_absolute():
        archive = root / archive
    archive = archive.resolve()
    if archive == root.resolve() or root.resolve() in archive.parents:
        raise ValueError("禁止备份到当前仓库内")
    return archive / module / "land-source" / stamp


def _count_files(root: Path) -> int:
    return sum(1 for p in root.rglob("*") if p.is_file())


def _module_error_log(module_dir: Path) -> Path:
    return module_dir / "_meta" / "codegen_error_log.md"


def _header(module_name: str) -> str:
    return (
        "# Codegen 错误录（模块临时 · %s）\n\n"
        "> 按模块区分；落在 `_meta/`（**不进 git**；**不在 runtime/**，避免被产物全清删掉）。\n"
        "> 默认只追加；清空须显式 `--reset-log`。\n"
        "> **写码热路径不读**；结论蒸馏进 frameworks 短卡 / template rules。\n"
        % module_name
    )


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        description="Backup codegen series tree + append module-local error log"
    )
    p.add_argument("--module-dir", required=True, help="run/<module>")
    p.add_argument(
        "--series-dir",
        required=True,
        help="code_root 下系列目录，如 …/src/game_<series>",
    )
    p.add_argument("--tag", default="", help="短标签（如 round1）")
    p.add_argument("--append-errors", default="", help="本轮错误 markdown 文件")
    p.add_argument(
        "--error",
        action="append",
        default=[],
        help="单条错误（可重复）",
    )
    p.add_argument(
        "--no-module-log",
        action="store_true",
        help="不追加 _meta/codegen_error_log.md",
    )
    p.add_argument(
        "--reset-log",
        action="store_true",
        help="清空模块错误录后再写入本轮（须主动指定；默认永不自动清空）",
    )
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--backup-dir", default="", help="仓库外备份根目录")
    args = p.parse_args(argv)

    module_dir = Path(args.module_dir)
    if not module_dir.is_absolute():
        module_dir = resolve_workspace_path(str(module_dir)).resolve()
    series_dir = Path(args.series_dir)
    if not series_dir.is_absolute():
        series_dir = resolve_workspace_path(str(series_dir)).resolve()

    if not series_dir.is_dir():
        print("[ERR] series-dir missing: %s" % series_dir, flush=True)
        return 2

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    series_name = series_dir.name
    try:
        backup_dir = backup_root(module_dir.name, stamp, args.backup_dir)
    except ValueError as exc:
        print("[ERR] %s" % exc, flush=True)
        return 2
    src_dst = backup_dir / "src"

    print("[backup] %s -> %s" % (series_dir, src_dst), flush=True)
    if not args.dry_run:
        backup_dir.mkdir(parents=True, exist_ok=True)
        shutil.copytree(series_dir, src_dst)

    n_files = _count_files(src_dst) if not args.dry_run else _count_files(series_dir)
    errors_body_parts = []
    if args.append_errors:
        ep = Path(args.append_errors)
        if not ep.is_absolute():
            ep = resolve_workspace_path(str(ep)).resolve()
        if ep.is_file():
            errors_body_parts.append(ep.read_text(encoding="utf-8").rstrip() + "\n")
        else:
            print("[WARN] --append-errors missing: %s" % ep, flush=True)
    for e in args.error:
        errors_body_parts.append("- %s\n" % e.strip())

    tag = (args.tag or "").strip()
    manifest = [
        "# Codegen backup MANIFEST\n\n",
        "| 项 | 值 |\n| --- | --- |\n",
        "| time | %s |\n" % stamp,
        "| tag | %s |\n" % (tag or "(none)"),
        "| series | `%s` |\n" % series_name,
        "| source | `%s` |\n" % series_dir.as_posix(),
        "| files | %d |\n" % n_files,
        "| module | `%s` |\n" % module_dir.as_posix(),
        "| error_log | `%s` |\n" % _module_error_log(module_dir).as_posix(),
        "\n> 本目录为写码生成快照；对比重生时以此为 baseline。\n",
    ]
    errors_md = [
        "# Codegen errors — %s %s\n\n" % (series_name, stamp),
        "tag: `%s`\n\n" % (tag or "(none)"),
    ]
    if errors_body_parts:
        errors_md.append("## 本轮问题\n\n")
        errors_md.extend(errors_body_parts)
    else:
        errors_md.append("_（备份时未附带错误条目；可后补 ERRORS.md）_\n")

    if not args.dry_run:
        (backup_dir / "MANIFEST.md").write_text("".join(manifest), encoding="utf-8")
        (backup_dir / "ERRORS.md").write_text("".join(errors_md), encoding="utf-8")

    if errors_body_parts and not args.no_module_log:
        log_path = _module_error_log(module_dir)
        block = [
            "\n## %s — `%s` — tag `%s`\n\n" % (stamp, series_name, tag or "-"),
            "- backup: `%s`\n\n" % backup_dir.as_posix(),
        ]
        block.extend(errors_body_parts)
        block.append("\n")
        print(
            "[log] %s %s"
            % ("reset+write" if args.reset_log else "append", log_path),
            flush=True,
        )
        if not args.dry_run:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            if args.reset_log or not log_path.is_file():
                log_path.write_text(_header(module_dir.name), encoding="utf-8")
            with log_path.open("a", encoding="utf-8") as f:
                f.write("".join(block))

    # 兼容：若旧 runtime/codegen_error_log.md 存在且 _meta 尚无内容，提示迁移（不自动删）
    legacy = module_dir / "runtime" / "codegen_error_log.md"
    if legacy.is_file() and not args.dry_run:
        print(
            "[hint] legacy %s still exists; canonical path is %s "
            "(not under runtime/; not auto-deleted)"
            % (legacy, _module_error_log(module_dir)),
            flush=True,
        )

    print("[OK] backup=%s files=%d" % (backup_dir, n_files), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
