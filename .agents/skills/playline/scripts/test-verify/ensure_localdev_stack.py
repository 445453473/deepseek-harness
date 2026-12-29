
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
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
accept-build Step 2a.0 工具：确保 game_name 有独立 local-dev stack。

读 xc_spce_info.json 的 game_id + logic_game，拼 game_name = logic_game + "_server"。
查 _common.py 的 GAME_NAME_STACK：在则 reuse 不改文件；不在则登记新独立 stack
（改 STACKS + GAME_NAME_STACK + 写 game.env.<stack>.example + .gitignore，
端口取下一空闲对，ui 取 client_res_id）。
输出 stack-registration.json 供 Agent 读结果。

P1-6 事务安全：六步事务 Recover/Prepare/Validate/Stage/Backup/Commit。
backup = copy（不 rename），原文件保留；crash 时从 .bak 恢复。
transaction.json 记录 state + manifest（每个文件的 existed_before + hash + bak 路径）。

流程:
  main()
    ├─ StackTransaction.recover()  ← 检测未完成事务，崩溃恢复
    ├─ import _common.py 拿 STACKS + GAME_NAME_STACK
    ├─ game_name 在 GAME_NAME_STACK → reuse，输出 action=reuse
    └─ 不在 → register_stack（六步事务）:
         ├─ Prepare:  计算 stack 名 + 端口 + 条目文本（不改文件）
         ├─ Validate: 预检（stack 名不冲突 + _common.py 可解析）
         ├─ Begin + Backup: copy 原文件到 .bak（existed_before=true）
         ├─ Stage + Commit: 生成新内容 → 写目标文件 → 记 hash
         ├─ Commit:  state=committed + 删 .bak
         └─ Rollback（失败时）: 从 .bak 恢复 + 删新建文件

输出 stack-registration.json:
  {action, stack, mock_port, logic_port, ui, env_file, created_files[]}

返回码:
  0 - ok（reuse 或 created）
  1 - error（import 失败 / 事务失败 / 改文件失败）
  2 - arg 错 / 目录不存在

用法:
  py -3 ensure_localdev_stack.py --game-id 42272 --game-name xzmj_server --client-res-id 10001
  py -3 ensure_localdev_stack.py --game-id 42272 --game-name xzmj_server --client-res-id 10001 --series scmj
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
DEFAULT_LOCAL_DEV = os.path.join(
    str(workspace_root()), "xcodeDev", "game", "local-dev"
)


def _reconfigure_stdio():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def _sha256(path):
    """计算文件 sha256，用于 manifest 完整性校验。"""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


class StackTransaction:
    """六步事务：Recover/Prepare/Validate/Stage/Backup/Commit。

    backup = copy（不 rename），原文件保留；crash 时从 .bak 恢复。
    transaction.json 记录 state + manifest。

    state 机:
      init → committing → committed（成功，删 .bak + 删 transaction.json）
      init → committing → rolled_back（失败，从 .bak 恢复 + 删新建）
      committing（crash）→ recover() 时检测，逐文件 verify/restore
    """

    def __init__(self, local_dev_dir):
        self.local_dev_dir = local_dev_dir
        self.tx_path = os.path.join(local_dev_dir, ".stack-transaction.json")
        self.manifest = {"state": "init", "files": []}

    def recover(self):
        """启动时调：如有未完成事务，跑崩溃恢复。返回 (recovered, restored_list)。"""
        if not os.path.isfile(self.tx_path):
            return False, []
        with open(self.tx_path, "r", encoding="utf-8") as f:
            tx = json.load(f)
        if tx.get("state") != "committing":
            # committed 但没删（异常）或 rolled_back → 清理
            os.remove(self.tx_path)
            return False, []
        # 崩溃恢复：state=committing，逐文件 verify/restore
        restored = []
        for entry in tx.get("files", []):
            path = os.path.join(self.local_dev_dir, entry["path"])
            bak_rel = entry.get("bak")
            bak = os.path.join(self.local_dev_dir, bak_rel) if bak_rel else None
            existed = entry.get("existed_before", False)
            # 检查目标文件是否已 commit（hash 匹配）
            if os.path.isfile(path) and entry.get("hash"):
                if _sha256(path) == entry["hash"]:
                    continue  # 已 commit，跳过
            # 未 commit → 从 .bak 恢复
            if existed and bak and os.path.isfile(bak):
                shutil.copy2(bak, path)
                restored.append(entry["path"])
            elif not existed:
                # 新建文件未 commit → 删除
                if os.path.isfile(path):
                    os.remove(path)
                restored.append(entry["path"])
        # 清理 .bak
        for entry in tx.get("files", []):
            bak_rel = entry.get("bak")
            bak = os.path.join(self.local_dev_dir, bak_rel) if bak_rel else None
            if bak and os.path.isfile(bak):
                os.remove(bak)
        os.remove(self.tx_path)
        return True, restored

    def begin(self):
        """开始事务：写 transaction.json state=committing（manifest 先空）。"""
        self.manifest = {"state": "committing", "files": []}
        self._write_tx()

    def backup(self, rel_path):
        """copy 原文件到 .bak，记录 existed_before。新文件 existed_before=false。"""
        path = os.path.join(self.local_dev_dir, rel_path)
        existed = os.path.isfile(path)
        bak_rel = rel_path + ".bak" if existed else None
        if existed:
            bak_path = os.path.join(self.local_dev_dir, bak_rel)
            shutil.copy2(path, bak_path)
        self.manifest["files"].append({
            "path": rel_path,
            "existed_before": existed,
            "bak": bak_rel,
            "hash": None,
        })

    def commit_file(self, rel_path, new_content):
        """写目标文件 + 记录 hash + 更新 transaction.json。"""
        path = os.path.join(self.local_dev_dir, rel_path)
        with open(path, "w", encoding="utf-8") as f:
            f.write(new_content)
        for entry in self.manifest["files"]:
            if entry["path"] == rel_path:
                entry["hash"] = _sha256(path)
                break
        self._write_tx()

    def commit(self):
        """提交：state=committed + 删 .bak + 删 transaction.json。"""
        self.manifest["state"] = "committed"
        self._write_tx()
        for entry in self.manifest["files"]:
            bak_rel = entry.get("bak")
            bak = os.path.join(self.local_dev_dir, bak_rel) if bak_rel else None
            if bak and os.path.isfile(bak):
                os.remove(bak)
        if os.path.isfile(self.tx_path):
            os.remove(self.tx_path)

    def rollback(self):
        """回滚：从 .bak 恢复 + 删新建文件 + 删 .bak + 删 transaction.json。"""
        for entry in self.manifest["files"]:
            path = os.path.join(self.local_dev_dir, entry["path"])
            bak_rel = entry.get("bak")
            bak = os.path.join(self.local_dev_dir, bak_rel) if bak_rel else None
            if entry.get("existed_before") and bak and os.path.isfile(bak):
                shutil.copy2(bak, path)
            elif not entry.get("existed_before"):
                if os.path.isfile(path):
                    os.remove(path)
        for entry in self.manifest["files"]:
            bak_rel = entry.get("bak")
            bak = os.path.join(self.local_dev_dir, bak_rel) if bak_rel else None
            if bak and os.path.isfile(bak):
                os.remove(bak)
        self.manifest["state"] = "rolled_back"
        self._write_tx()
        if os.path.isfile(self.tx_path):
            os.remove(self.tx_path)

    def _write_tx(self):
        with open(self.tx_path, "w", encoding="utf-8") as f:
            json.dump(self.manifest, f, ensure_ascii=False, indent=2)


def load_common(local_dev_dir):
    """import _common.py，返回 (STACKS, GAME_NAME_STACK, error)。

    _common.py 无 module-level 副作用（仅常量 + 函数定义），exec 安全。
    """
    scripts_dir = os.path.join(local_dev_dir, "scripts")
    common_path = os.path.join(scripts_dir, "_common.py")
    if not os.path.isfile(common_path):
        return None, None, "找不到 _common.py: %s" % common_path
    import importlib.util
    spec = importlib.util.spec_from_file_location("_common_tmp", common_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.STACKS, mod.GAME_NAME_STACK, None


def next_ports(stacks):
    """取当前最大 mock_port/logic_port 的下一对。"""
    max_mock = max(s["mock_port"] for s in stacks.values())
    max_logic = max(s["logic_port"] for s in stacks.values())
    return max_mock + 1, max_logic + 1


def derive_stack_name(game_name):
    """game_name → stack 名（去 _server 后缀）。如 xzmj_server → xzmj。"""
    name = game_name
    if name.endswith("_server"):
        name = name[: -len("_server")]
    return name


def _insert_into_dict(content, dict_var, entry_block):
    """在 Python 源码的某顶层 dict 字面量闭合 } 前插入 entry_block。

    匹配 `dict_var = {` 后第一个行首顶层 `}`（_common.py 的 dict 是平铺结构）。
    返回 (new_content, ok)。
    """
    pattern = re.compile(r'(\b' + re.escape(dict_var) + r'\s*=\s*\{)', re.M)
    m = pattern.search(content)
    if not m:
        return content, False
    start = m.end()
    close_re = re.compile(r'^\}', re.M)
    cm = close_re.search(content, start)
    if not cm:
        return content, False
    insert_pos = cm.start()
    before = content[:insert_pos]
    lines_before = before.rstrip().splitlines()
    if lines_before:
        last = lines_before[-1].rstrip()
        if last and not last.endswith(","):
            lines_before[-1] = last + ","
            before = "\n".join(lines_before) + "\n"
        else:
            before = before if before.endswith("\n") else before + "\n"
    new = before + entry_block + content[insert_pos:]
    return new, True


def register_stack(local_dev_dir, game_id, game_name, series, client_res_id):
    """登记新独立 stack（六步事务）。返回 (detail, error)。"""
    stacks, name_stack, err = load_common(local_dev_dir)
    if err:
        return None, err
    if game_name in name_stack:
        return None, "game_name 已在 GAME_NAME_STACK（应走 reuse 分支）"

    tx = StackTransaction(local_dev_dir)

    # 1. Prepare：计算变更（不改文件）
    stack = derive_stack_name(game_name)
    base = stack
    n = 2
    while stack in stacks:
        stack = "%s%d" % (base, n)
        n += 1
    mock_port, logic_port = next_ports(stacks)
    ui = str(client_res_id)

    # 2. Validate：预检（stack 名不冲突已在 while 保证；_common.py 可解析已由 load_common 保证）

    try:
        # 3. Begin + Backup：copy 原文件到 .bak
        tx.begin()
        tx.backup("scripts/_common.py")
        env_rel = "game.env.%s.example" % stack
        tx.backup(env_rel)
        tx.backup(".gitignore")

        # 4. Stage + 5. Commit：生成新内容 → 写目标文件 → 记 hash
        # _common.py
        common_path = os.path.join(local_dev_dir, "scripts", "_common.py")
        with open(common_path, "r", encoding="utf-8") as f:
            content = f.read()
        stacks_entry = (
            '    "%s": {\n' % stack
            + '        "label": "%s",\n' % stack
            + '        "project": "%s",\n' % stack
            + '        "env_file": ".env.%s",\n' % stack
            + '        "mock_port": %d,\n' % mock_port
            + '        "logic_port": %d,\n' % logic_port
            + '        "ui": "%s",\n' % ui
            + '    },\n'
        )
        content, ok1 = _insert_into_dict(content, "STACKS", stacks_entry)
        name_entry = '    "%s": "%s",\n' % (game_name, stack)
        content, ok2 = _insert_into_dict(content, "GAME_NAME_STACK", name_entry)
        if not (ok1 and ok2):
            raise RuntimeError(
                "改 _common.py 失败：STACKS ok=%s GAME_NAME_STACK ok=%s" % (ok1, ok2))
        tx.commit_file("scripts/_common.py", content)

        # game.env.<stack>.example
        target = "%s_%s_debug_Logic" % (game_name, game_id)
        env_lines = [
            "# %s 独立环境（generated by ensure_localdev_stack.py）" % stack,
            "GAME_ID=%s" % game_id,
            "GAME_NAME=%s" % game_name,
            "GAME_SERIES=%s" % series,
            "GAME_TARGET=%s" % target,
            "APP_ID=%s" % game_id,
            "ROOM_ID=%s" % game_id,
            "MOCK_PUBLISH_PORT=%d" % mock_port,
            "LOGIC_HOST_PUBLISH_PORT=%d" % logic_port,
            "COMPOSE_PROJECT_NAME=%s" % stack,
            "SCENARIO_MODE=0",
            "",
        ]
        tx.commit_file(env_rel, "\n".join(env_lines))

        # .gitignore（append 模式 → 读原内容 + append + 全量写，保证幂等）
        gi_path = os.path.join(local_dev_dir, ".gitignore")
        gi = ""
        if os.path.isfile(gi_path):
            with open(gi_path, "r", encoding="utf-8") as f:
                gi = f.read()
        entry = ".env.%s" % stack
        if entry not in gi:
            if gi and not gi.endswith("\n"):
                gi += "\n"
            gi += entry + "\n"
        tx.commit_file(".gitignore", gi)

        # 6. Commit：state=committed + 删 .bak + 删 transaction.json
        tx.commit()

        print("[created] 改 scripts/_common.py + 写 %s + 追加 .gitignore（事务提交）" % env_rel)
        return {
            "action": "created",
            "stack": stack,
            "mock_port": mock_port,
            "logic_port": logic_port,
            "ui": ui,
            "env_file": ".env.%s" % stack,
            "created_files": [
                "scripts/_common.py",
                env_rel,
                ".gitignore",
            ],
        }, None
    except Exception as e:
        tx.rollback()
        return None, "事务回滚: %s" % str(e)


def main():
    _reconfigure_stdio()
    parser = argparse.ArgumentParser(
        description="accept-build Step 2a.0: 确保 game_name 有独立 local-dev stack"
    )
    parser.add_argument("--game-id", required=True, help="游戏 ID")
    parser.add_argument("--game-name", required=True, help="玩法目录名（如 xzmj_server）")
    parser.add_argument("--client-res-id", required=True, help="ui 值（client_res_id）")
    parser.add_argument("--series", default="", help="logic_series（缺则空）")
    parser.add_argument("--local-dev-dir", default=DEFAULT_LOCAL_DEV, help="local-dev 目录")
    parser.add_argument("--out", default="", help="stack-registration.json 输出路径")
    args = parser.parse_args()

    if not os.path.isdir(args.local_dev_dir):
        print("[失败] local-dev 目录不存在: %s" % args.local_dev_dir, file=sys.stderr)
        return 2

    # 0. Recover：崩溃恢复（检测未完成事务）
    tx = StackTransaction(args.local_dev_dir)
    recovered, restored = tx.recover()
    if recovered:
        print("[recover] 检测到未完成事务，已恢复: %s" % ", ".join(restored))

    stacks, name_stack, err = load_common(args.local_dev_dir)
    if err:
        print("[失败] %s" % err, file=sys.stderr)
        return 1

    game_name = args.game_name
    if game_name in name_stack:
        # reuse：不改文件
        stack = name_stack[game_name]
        cfg = stacks[stack]
        result = {
            "action": "reuse",
            "stack": stack,
            "mock_port": cfg["mock_port"],
            "logic_port": cfg["logic_port"],
            "ui": cfg.get("ui", ""),
            "env_file": cfg["env_file"],
            "created_files": [],
        }
        print("[reuse] game_name=%s 已映射 stack=%s（mock=:%s logic=:%s）" % (
            game_name, stack, cfg["mock_port"], cfg["logic_port"]))
    else:
        # register：六步事务登记新独立 stack
        detail, rerr = register_stack(
            args.local_dev_dir, args.game_id, game_name, args.series, args.client_res_id)
        if rerr:
            print("[失败] %s" % rerr, file=sys.stderr)
            return 1
        result = detail
        print("[created] stack=%s mock=:%s logic=:%s ui=%s" % (
            result["stack"], result["mock_port"], result["logic_port"], result["ui"]))

    # 输出 stack-registration.json
    out_path = args.out or os.path.join(HERE, "stack-registration.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("[输出] %s" % out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
