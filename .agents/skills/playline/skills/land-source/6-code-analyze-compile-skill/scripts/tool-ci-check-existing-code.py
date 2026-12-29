#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""存量代码只读：snapshot 记录现有源码哈希；check 发现修改/删除即失败。"""
from __future__ import annotations
import argparse
import re, hashlib, json, sys

import yaml
from pathlib import Path


def digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()



AUTH_FILE = "code_auth_allow.yaml"


def current_run_id(module: Path) -> str:
    path = module / "runtime" / "stage_runs" / "land-source.json"
    if not path.is_file():
        return ""
    try:
        return str(json.loads(path.read_text(encoding="utf-8")).get("run_id") or "")
    except ValueError:
        return ""


def load_auth(module: Path) -> list[dict]:
    path = module / "land-source" / "runtime" / AUTH_FILE
    if not path.is_file():
        return []
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
    except yaml.YAMLError:
        return []
    rows = doc.get("allows") or []
    return [r for r in rows if isinstance(r, dict)]


def load_ownership(module: Path) -> dict:
    for rel in ("land-source/runtime/code_ownership.yaml", "contract/runtime/code_ownership.yaml"):
        path = module / rel
        if not path.is_file():
            continue
        try:
            return yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
        except yaml.YAMLError:
            continue
    return {}


def owner_of(rel_src: str, own: dict) -> str:
    rel_src = rel_src.replace("\\", "/")
    for kind in ("writable", "readonly"):
        for prefix in own.get(kind) or []:
            prefix = str(prefix).strip().rstrip("/")
            if prefix and (rel_src == prefix or rel_src.startswith(prefix + "/")):
                return kind
    return "unknown"


def authorized(rel: str, action: str, rows: list[dict], module_name: str, run_id: str) -> bool:
    for row in rows:
        if str(row.get("path") or "").strip() != rel:
            continue
        if str(row.get("action") or "").strip() not in (action, "any"):
            continue
        if not str(row.get("evidence") or "").strip():
            continue
        if row.get("module") and str(row.get("module")) != module_name:
            continue
        if row.get("run_id") and run_id and str(row.get("run_id")) != run_id:
            continue
        return True
    return False


def check_one(module: Path, code_root: Path, series: str, game: str, raw_file: str, action: str) -> int:
    """写前单文件归属校验：readonly 直接拒；writable 必须有 auth；新增只允许 writable。"""
    change = module / "change.yaml"
    if change.is_file():
        try:
            info = (yaml.safe_load(change.read_text(encoding="utf-8-sig")) or {}).get("game_info") or {}
            mid = str(info.get("game_id") or "").strip()
            if mid and (module / mid).is_dir():
                module = module / mid
        except yaml.YAMLError:
            pass
    src_root = code_root / "src"
    root = src_root / ("game_%s" % series)
    s = str(raw_file).replace("\\", "/")
    raw = Path(raw_file)
    if raw.is_absolute():
        target = raw
    elif s.startswith("src/"):
        target = code_root / raw
    elif s.startswith("game_"):
        target = src_root / raw
    else:
        target = root / raw
    try:
        rel = target.resolve().relative_to(root.resolve())
    except ValueError:
        print("FAIL file=%s reason=not-under-series-root root=%s" % (target, root))
        return 1
    rel_str = rel.as_posix()
    rel_src = "game_%s/%s" % (series, rel_str)
    own = load_ownership(module)
    rows = load_auth(module)
    run_id = current_run_id(module)
    module_name = module.name

    if not own:
        if authorized(rel_str, action, rows, module_name, run_id):
            print("OK file=%s owner=unknown auth=yes" % rel_str)
            return 0
        print("FAIL file=%s reason=missing-ownership" % rel_str)
        return 1

    owner = owner_of(rel_src, own)
    if not target.exists():
        if owner == "writable":
            print("OK file=%s owner=writable new=1" % rel_str)
            return 0
        print("FAIL file=%s owner=%s reason=new-not-writable" % (rel_str, owner))
        return 1
    if owner == "readonly":
        print("FAIL file=%s owner=readonly reason=upstream_blocked" % rel_str)
        return 1
    if owner == "unknown":
        print("FAIL file=%s owner=unknown reason=out-of-scope" % rel_str)
        return 1
    if authorized(rel_str, action, rows, module_name, run_id):
        print("OK file=%s owner=writable auth=yes" % rel_str)
        return 0
    print("FAIL file=%s owner=writable reason=missing-code_auth_allow" % rel_str)
    return 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--code-root", required=True)
    ap.add_argument("--series", required=True)
    ap.add_argument("--game", required=True)
    ap.add_argument("--snapshot", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-file", default="", help="写前单文件归属校验")
    ap.add_argument("--action", choices=("modify", "delete"), default="modify")
    ap.add_argument("--gate", action="store_true")
    ap.add_argument("--force", action="store_true", help="允许覆盖已有快照后重新冻结")
    ap.add_argument("--reason", default="", help="重新冻结原因，写入快照")
    a = ap.parse_args()
    module_dir = Path(a.module_dir)
    if module_dir.name == "run":
        print("FAIL module-dir 必须是 run/<module>，不能是 run 根")
        return 1
    if a.check_file:
        return check_one(Path(a.module_dir), Path(a.code_root), a.series, a.game, a.check_file, a.action)
    root = Path(a.code_root) / "src" / ("game_%s" % a.series)
    targets = [root / "common_game", root / ("%s_server" % a.game)]
    files = sorted(p for t in targets if t.is_dir() for p in t.rglob("*") if p.suffix in (".h", ".cpp"))
    state = Path(a.module_dir) / "land-source" / "runtime" / "existing_code_hashes.json"
    if a.snapshot:
        state.parent.mkdir(parents=True, exist_ok=True)
        run_id = current_run_id(Path(a.module_dir))
        cur = {str(p.relative_to(root)).replace(chr(92), "/"): digest(p) for p in files}
        if state.is_file() and not a.force:
            try:
                prev = json.loads(state.read_text(encoding="utf-8"))
            except ValueError:
                prev = None
            if isinstance(prev, dict):
                prev_files = prev.get("files") if "files" in prev else prev
                if isinstance(prev_files, dict):
                    changed = [k for k in prev_files if k in cur and prev_files[k] != cur[k]]
                    deleted = [k for k in prev_files if k not in cur]
                    same_run = bool(run_id and prev.get("run_id") == run_id)
                    if changed or deleted or same_run:
                        print("FAIL 拒绝重新冻结：已有快照且源码已变更或同一 stage-run（changed=%d deleted=%d same_run=%s）；"
                              "如确需重建基线，加 --force --reason <依据>" % (len(changed), len(deleted), same_run))
                        return 2
        payload = {
            "version": 1,
            "module": str(a.module_dir),
            "code_root": str(root),
            "series": a.series,
            "game": a.game,
            "run_id": run_id,
            "reason": str(a.reason or ""),
            "files": cur,
        }
        state.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print("OK snapshot files=%d -> %s" % (len(files), state)); return 0
    if a.check:
        snapshot_state = "ok"
        old: dict = {}
        if not state.is_file():
            snapshot_state = "缺快照"
        else:
            try:
                data = json.loads(state.read_text(encoding="utf-8"))
            except ValueError:
                snapshot_state = "快照损坏"
                data = None
            if isinstance(data, dict) and "files" in data:
                if (data.get("series") not in (None, a.series)
                        or data.get("game") not in (None, a.game)):
                    snapshot_state = "快照身份不匹配"
                old = data.get("files") or {}
            elif isinstance(data, dict):
                old = data
                if not old:
                    snapshot_state = "旧格式空快照无法证明"
            elif data is not None:
                snapshot_state = "快照格式非法"
        cur = {str(p.relative_to(root)).replace(chr(92), "/"): digest(p) for p in files}
        old = {str(k).replace(chr(92), "/"): v for k, v in old.items()}
        rows = load_auth(Path(a.module_dir))
        run_id = current_run_id(Path(a.module_dir))
        module_name = Path(a.module_dir).name
        own = load_ownership(Path(a.module_dir))
        src_root = Path(a.code_root) / "src"
        try:
            series_prefix = str(root.resolve().relative_to(src_root.resolve())).replace("\\", "/")
        except ValueError:
            series_prefix = ""
        series_prefix = (series_prefix + "/") if series_prefix else ""

        def outside_scope(k: str) -> bool:
            if not own:
                return False
            return owner_of(series_prefix + k, own) != "writable"

        changed = sorted(k for k in old if k in cur and old[k] != cur[k]
                         and not authorized(k, "modify", rows, module_name, run_id)
                         and not outside_scope(k))
        deleted = sorted(k for k in old if k not in cur
                         and not authorized(k, "delete", rows, module_name, run_id)
                         and not outside_scope(k))
        out_of_scope = sorted(k for k in old if (k not in cur or old[k] != cur[k]) and outside_scope(k))
        bad_snapshot = snapshot_state != "ok"
        report = Path(a.module_dir) / "land-source" / "runtime" / "existing_code_check.md"
        lines = ["# 存量代码只读校验", "", "结果：%s" % ("失败" if (bad_snapshot or changed or deleted or out_of_scope) else "通过"), ""]
        lines += ["- 快照：%s" % snapshot_state]
        lines += ["- 修改：%s" % k for k in changed]
        lines += ["- 删除：%s" % k for k in deleted]
        if out_of_scope:
            lines += ["", "## 越权修改（不在 code_ownership.writable）"] + ["- %s" % k for k in out_of_scope]
        # 未接线提示（仅提示，不改退出码）：本玩法 .cpp 里定义但无其它调用点的方法
        game_dir = root / ("%s_server" % a.game)
        defs: dict[str, str] = {}
        if game_dir.is_dir():
            src_texts = {}
            for f in files:
                try:
                    src_texts[f] = f.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
            for f in game_dir.rglob("*.cpp"):
                text = src_texts.get(f)
                if not text:
                    continue
                for m in re.finditer(r"(?m)^[\w:<>,&*\s]+?\b(\w+)::(\w+)\s*\(", text):
                    cls, method = m.group(1), m.group(2)
                    if method in ("~" + cls,) or method.startswith("~") or method == cls:
                        continue
                    defs.setdefault("%s::%s" % (cls, method), str(f))
            hints = []
            for sig, path in sorted(defs.items()):
                hits = sum(txt.count(sig.split("::")[1] + "(") for txt in src_texts.values())
                if hits <= 1:
                    hints.append("- %s（仅定义，未发现调用点；若是虚函数重写请忽略）" % sig)
            if hints:
                lines += ["", "## 未接线提示（仅提示，不计入结果）"] + hints[:30]

        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        ok = not bad_snapshot and not changed and not deleted and not out_of_scope
        print("existing_code: %s snapshot=%s changed=%d deleted=%d out_of_scope=%d report=%s"
              % ("OK" if ok else "FAIL", snapshot_state, len(changed), len(deleted), len(out_of_scope), report))
        return 1 if ((bad_snapshot or changed or deleted or out_of_scope) and a.gate) else 0
    print("FAIL need --snapshot or --check", file=sys.stderr); return 2


if __name__ == "__main__":
    raise SystemExit(main())
