#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-migrate-wave
# @layer: tool
# @stage: -
# @profile: -
# @purpose: 内容未变且结果成功时把旧 run 的 wave 证据机械迁移到当前 run（重算哈希 + 校验 result）
# @owners: tools/common

"""Wave 证据迁移。

只迁移“结果成功且内容未变”的条目：先看 `result`（成功只认 `pass` / `passed` / `ok`，其余及缺失一律不迁），
再对每个 type 重算 `dd_sha256` 与 `files` 的真实磁盘哈希，全部匹配才把该 type 迁到新 run
（写入新 `run_id`、`migrated_from=<旧run>`）。不通过或缺失 `result`、任一哈希不匹配、字段缺失的
type 一律不迁移，记入 `redo` 交回重派，不猜。原地迁移写前把当前文件按代备份为
`<stem>.pre_migrate.<old_run_id>.yaml`（用旧 run_id，同名已存在不覆盖），连续多批各留其写入前
那一代；备份后可据 run_id 用 `--restore <old_run_id>` 恢复。不判定业务是否受影响，迁移不替代人工复核。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

import yaml

_COMMON = Path(__file__).resolve().parent
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from path_guard import assert_under_run  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
WAVE_FILES = {"data": "code_wave_data.yaml", "core": "code_wave_core.yaml"}
START_RECORDS = ("land-source.start.json", "land-source.client.start.json")
# 迁移只接受明确成功的 result 取值；大小写不敏感登记为小写。
SUCCESS_RESULTS = frozenset({"pass", "passed", "ok"})
BACKUP_SUFFIX = ".pre_migrate"
TMP_SUFFIX = ".tmp_migrate"
# 备份文件名里的 run_id 只保留文件系统安全字符，其余替换为下划线。
UNSAFE_TOKEN = re.compile(r"[^0-9A-Za-z._-]+")


def run_token(run_id: str) -> str:
    """把 run_id 规整成文件名 token；空值退化 unknown，避免拼出坏路径。"""
    token = UNSAFE_TOKEN.sub("_", str(run_id or "").strip())
    return token or "unknown"


def read_yaml(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, yaml.YAMLError):
        return {}
    return data if isinstance(data, dict) else {}


def content_hash(path: Path) -> str:
    data = path.read_bytes()
    if path.suffix.lower() == ".md":
        data = data.removeprefix(b"\xef\xbb\xbf")
    return hashlib.sha256(data).hexdigest()


def resolve(raw: object, module_dir: Path) -> Path | None:
    """把录制路径解析成磁盘文件：绝对 / 相对模块目录 / 相对仓库根。"""
    text = str(raw or "").strip()
    if not text:
        return None
    path = Path(text)
    if path.is_absolute():
        return path
    for base in (module_dir, ROOT):
        candidate = base / path
        if candidate.is_file():
            return candidate
    return module_dir / path


def dd_digest(dd: object, module_dir: Path) -> str | None:
    """详设内容摘要：单文件为内容 sha256；多文件按内容哈希换行拼接后再 sha256。"""
    entries = [dd] if isinstance(dd, (str, Path)) else list(dd or [])
    hashes: list[str] = []
    for raw in entries:
        path = resolve(raw, module_dir)
        if path is None or not path.is_file():
            return None
        hashes.append(content_hash(path))
    if not hashes:
        return None
    if len(hashes) == 1:
        return hashes[0]
    digest = hashlib.sha256()
    for value in hashes:
        digest.update(value.encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def verify_type(entry: object, module_dir: Path) -> tuple[bool, str]:
    """核对单个 type 的 result 是否成功，以及 dd_sha256 与 files 是否与磁盘一致。"""
    if not isinstance(entry, dict):
        return False, "条目不是映射"
    result = str(entry.get("result") or "").strip().lower()
    if not result:
        return False, "缺 result"
    if result not in SUCCESS_RESULTS:
        return False, "result 非成功（%s），交回重派" % result
    dd = entry.get("dd") or entry.get("dd_files")
    if not dd:
        return False, "缺 dd / dd_files，无法重算 dd_sha256"
    recorded_dd = str(entry.get("dd_sha256") or "").strip()
    if not recorded_dd:
        return False, "缺 dd_sha256"
    actual_dd = dd_digest(dd, module_dir)
    if actual_dd is None:
        return False, "dd 文件缺失，无法重算"
    if actual_dd != recorded_dd:
        return False, "dd_sha256 不一致（详设已变）"
    files = entry.get("files")
    if not isinstance(files, dict) or not files:
        return False, "缺 files"
    for raw, expected in files.items():
        path = resolve(raw, module_dir)
        if path is None or not path.is_file():
            return False, "目标文件缺失：%s" % raw
        if content_hash(path) != str(expected).strip():
            return False, "目标文件哈希不一致：%s" % raw
    return True, "ok"


def start_run_id(module_dir: Path) -> str:
    for name in START_RECORDS:
        path = module_dir / "runtime" / "stage_runs" / name
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        run_id = str(data.get("run_id") or "").strip()
        if run_id:
            return run_id
    return ""


def check_output(source: Path, output: Path, old_run: str, new_run: str) -> str:
    """写入前校验归属/冲突；返回空串表示可写，否则返回拒绝原因。"""
    if output.resolve() == source.resolve():
        existing = read_yaml(output)
        ex_run = str(existing.get("run_id") or "").strip()
        if ex_run and ex_run != old_run:
            return "源文件 run_id 已被改写（%s），拒绝原地迁移" % ex_run
        return ""
    # 非原地：目标已存在一律拒绝，保留已有文件（需人工确认后再清理）。
    if output.exists():
        return "目标文件已存在，拒绝覆盖（非原地迁移需空目标）：%s" % output
    return ""


def backup_path(source: Path, old_run: str) -> Path:
    """按代备份路径：<stem>.pre_migrate.<old_run_id><后缀>。"""
    return source.with_name(source.stem + BACKUP_SUFFIX + "." + run_token(old_run) + source.suffix)


def ensure_backup(source: Path, old_run: str) -> Path:
    """写前保存当前文件；同名备份必须与当前内容一致。"""
    backup = backup_path(source, old_run)
    data = source.read_bytes()
    try:
        with backup.open("xb") as stream:
            stream.write(data)
    except FileExistsError:
        if backup.read_bytes() != data:
            raise ValueError("已有同代备份与当前文件不一致：%s" % backup)
    if source.read_bytes() != data or backup.read_bytes() != data:
        raise ValueError("备份期间文件变化：%s" % source)
    return backup


def atomic_write(path: Path, data: str | bytes, expected: bytes | None = None, create_only: bool = False) -> None:
    """先写临时文件再原子替换，写失败不破坏原文件。"""
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name + TMP_SUFFIX, delete=False) as stream:
            tmp = Path(stream.name)
            stream.write(data if isinstance(data, bytes) else data.encode("utf-8"))
        if create_only:
            os.link(tmp, path)
        else:
            if expected is not None and (not path.is_file() or path.read_bytes() != expected):
                raise ValueError("提交前文件已变化：%s" % path)
            os.replace(tmp, path)
    finally:
        if tmp and tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def do_restore(source: Path, run_id: str, dry_run: bool) -> int:
    """按 run_id 从按代备份恢复：把 <stem>.pre_migrate.<run_id><后缀> 写回源 wave。"""
    if not run_id:
        print("FAIL --restore 需要 run_id")
        return 2
    backup = backup_path(source, run_id)
    if not backup.is_file():
        print("FAIL 找不到 run=%s 的按代备份：%s" % (run_id, backup.as_posix()))
        return 2
    if str(read_yaml(backup).get("run_id") or "").strip() != run_id:
        print("FAIL 备份 run_id 与请求不一致：%s" % backup.as_posix())
        return 2
    if dry_run:
        print("DRY-RUN 未恢复：%s <- %s" % (source.as_posix(), backup.as_posix()))
        return 0
    current = str(read_yaml(source).get("run_id") or "").strip() if source.is_file() else ""
    if source.exists() and not current:
        print("FAIL 当前 wave 无法确认 run_id，保留文件：%s" % source.as_posix())
        return 2
    if current == run_id:
        if source.read_bytes() == backup.read_bytes():
            print("OK 当前已是 run=%s，无需恢复" % run_id)
            return 0
        print("FAIL 当前 wave 与同代备份内容不一致，保留文件：%s" % source.as_posix())
        return 2
    before = source.read_bytes() if source.is_file() else None
    if current:
        try:
            ensure_backup(source, current)
        except (OSError, ValueError) as exc:
            print("FAIL 备份当前 wave：%s" % exc)
            return 2
    source.parent.mkdir(parents=True, exist_ok=True)
    try:
        atomic_write(source, backup.read_bytes(), expected=before, create_only=before is None)
    except ValueError as exc:
        print("FAIL 恢复 wave：%s" % exc)
        return 2
    print("OK wave-restore %s <- %s（run=%s）" % (source.as_posix(), backup.as_posix(), run_id))
    return 0


def build_plan(source: Path, module_dir: Path, new_run: str) -> tuple[int, dict, dict, dict]:
    """返回 (退出码, 迁移映射, 重派映射, 源数据)。退出码非 0 表示硬错误。"""
    data = read_yaml(source)
    if not data:
        return 2, {}, {}, {"error": "源 wave 文件不存在或为空：%s" % source.as_posix()}
    old_run = str(data.get("run_id") or "").strip()
    if not old_run:
        return 2, {}, {}, {"error": "源 wave 缺 run_id：%s" % source.as_posix()}
    if not new_run:
        return 2, {}, {}, {"error": "无法确定目标 run_id（缺 --run-id 且无 land-source.start.json）"}
    if old_run == new_run:
        return 2, {}, {}, {"error": "源 run_id 与目标一致，无需迁移：%s" % old_run}
    types = data.get("types")
    if not isinstance(types, dict) or not types:
        return 2, {}, {}, {"error": "源 wave 缺 types：%s" % source.as_posix()}
    migrated: dict = {}
    redo: dict = {}
    for name, entry in types.items():
        ok, why = verify_type(entry, module_dir)
        if ok:
            migrated[name] = entry
        else:
            redo[name] = why
    return 0, migrated, redo, {"old_run": old_run, "types": types}


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description="Wave 证据机械迁移（不判业务受影响）")
    parser.add_argument("--module-dir", required=True, help="模块目录（run 下）")
    parser.add_argument("--wave", choices=tuple(WAVE_FILES), help="data / core，决定默认源文件名")
    parser.add_argument("--source", default="", help="旧 wave 文件；缺省取模块内 code_wave_<wave>.yaml")
    parser.add_argument("--output", default="", help="迁移后 wave 文件；缺省与源相同（原地迁移）")
    parser.add_argument("--run-id", default="", help="目标 run_id；缺省取 land-source.start.json")
    parser.add_argument("--restore", default="", metavar="RUN_ID",
                        help="按 run_id 从按代备份恢复源 wave（与迁移互斥，--dry-run 只报）")
    parser.add_argument("--dry-run", action="store_true", help="只报不改")
    args = parser.parse_args(argv)

    module_dir = assert_under_run(args.module_dir, "--module-dir")
    if args.source:
        source = resolve(args.source, module_dir)
    elif args.wave:
        source = module_dir / "land-source" / "runtime" / WAVE_FILES[args.wave]
    else:
        print("FAIL 需给 --wave 或 --source")
        return 2
    if source is None:
        print("FAIL 无法解析源 wave 路径")
        return 2
    if args.restore:
        return do_restore(source, args.restore.strip(), args.dry_run)
    output = resolve(args.output, module_dir) if args.output else source
    new_run = args.run_id.strip() or start_run_id(module_dir)

    try:
        source_before = source.read_bytes()
    except OSError as exc:
        print("FAIL 读取源 wave：%s" % exc)
        return 2
    code, migrated, redo, meta = build_plan(source, module_dir, new_run)
    if code != 0:
        print("FAIL %s" % meta.get("error", ""))
        return code

    old_run = meta["old_run"]
    redo_names = sorted(redo)
    payload = {
        "run_id": new_run,
        "migrated_from": old_run,
        "types": migrated,
        "redo": redo_names,
    }

    conflict = check_output(source, output, old_run, new_run)
    print("wave 迁移：源 run=%s -> 目标 run=%s（源 %s）" % (old_run, new_run, source.as_posix()))
    for name in migrated:
        print("  [迁移] %s" % name)
    for name in redo_names:
        print("  [重派] %s：%s" % (name, redo[name]))
    if not migrated:
        print("  无可迁移 type：全部交回重派")
    if conflict:
        print("  [冲突] %s" % conflict)

    if args.dry_run:
        print("DRY-RUN 未写入：%s（迁移 %d，重派 %d）"
              % (output.as_posix(), len(migrated), len(redo_names)))
        return 0
    if conflict:
        print("FAIL %s" % conflict)
        return 2
    in_place = output.resolve() == source.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    if in_place:
        try:
            backup = ensure_backup(source, old_run)
        except (OSError, ValueError) as exc:
            print("FAIL 备份当前 wave：%s" % exc)
            return 2
        print("原地迁移：旧证据(run=%s)已按代备份为 %s" % (old_run, backup.as_posix()))
    try:
        if source.read_bytes() != source_before:
            raise ValueError("源 wave 在迁移期间变化：%s" % source)
        for name, entry in migrated.items():
            valid, reason = verify_type(entry, module_dir)
            if not valid:
                raise ValueError("迁移证据在提交前失效：%s：%s" % (name, reason))
        atomic_write(
            output,
            yaml.safe_dump(payload, allow_unicode=True, sort_keys=False, default_flow_style=False),
            expected=source_before if in_place else None, create_only=not in_place,
        )
    except ValueError as exc:
        print("FAIL 迁移 wave：%s" % exc)
        return 2
    print("OK wave-migrate -> %s（迁移 %d，重派 %d）"
          % (output.as_posix(), len(migrated), len(redo_names)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
