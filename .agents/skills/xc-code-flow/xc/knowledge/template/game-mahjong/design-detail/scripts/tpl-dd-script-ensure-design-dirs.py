# -*- coding: utf-8 -*-

# @xc.asset id: tpl-dd-script-ensure-design-dirs
# @layer: tpl
# @stage: dd
# @profile: game-mahjong
# @purpose: tpl-dd-script-ensure-design-dirs
# @owners: template/game-mahjong

"""Create design/server + design/client reserved layout under xtemp/<module>/.

麻将专属：README/`code_tree.md` 骨架文案里的模块名清单 + `mahjong_server`/`game_<series>` 目录布局。

Usage:
  py -3 .xflow/xc/tools/design-detail/tool-dd-ensure-design-dirs.py --module-dir .xflow/xc/xtemp/<module>
"""
from __future__ import annotations

import argparse
from pathlib import Path

SERVER_README = """# 逻辑侧详细设计（L1）

> 路径：`design/server/` · 方案 A 函数级蓝图
> L0 总表：`../../design_server.md`
> 客户端预留：`../client/README.md`（本目录只写逻辑）

## 模块文件

| ModuleId | 文件 | 说明 |
| --- | --- | --- |
| — | `code_tree.md` | 预期 code_root 源码目录树 |
| M-context | `M-context.md` | Context Send/Fill |
| M-flow | `M-flow.md` | Logic/Init/开局链 |
| M-step-* | `M-step-<key>.md` | 各 Step 关键函数 |
| M-algorithm | `M-algorithm.md` | Algorithm API |
| M-fantype | `M-fantype.md` | IsFanType* |
| M-data-config | `M-data-config.md` | Data/Config/LoadJson |
| M-settle | `M-settle.md` | 结算 |

阅读顺序建议（**仅供人读设计，≠ task 写码排期**）：
1. 各 `M-*.md` 的 **`## 0. 人读摘要`**（故事/差异优先）
2. `M-flow` 图 + Step 表 → `M-settle` 公式/数值例
3. 按需下钻该模块 `## 1. 清单` / `## 2. 函数蓝图`
写码先后见 `5-task` → `task_server.md`（P0-a…P0-g + depends）。

模块分层标题（强制）：`## 0. 人读摘要` → `## 1. 清单` → `## 2. 函数蓝图`（见通则 §15b / 模块模板）。
函数条目标题格式：`### FN-<module>-<nn> \\`Class::Method\\``（仅②/③）。

> 本 README / `code_tree.md` 骨架由 `ensure_design_dirs.py` **脚本创建**；
> 各 `M-*.md` 与 `design_server.md` 正文由 **design-detail Agent** 按 publish/rules 写盘，脚本不生成业务设计正文。
"""

CLIENT_README = """# 客户端详细设计（预留）

> 路径：`design/client/`
> **当前流水线以逻辑（`design/server/`）为准**；本目录仅占位。
> 后续启用：`4-design-detail --lane client` 时再写模块 FN / UI 落点。
> 禁止在本阶段把客户端实现路径抄进逻辑 L1。

## 预留结构（启用时再填）

```text
design/client/
  README.md          # 本文件
  M-ui-*.md          # 界面模块（待定）
  M-protocol.md      # 收发包对接（待定）
  code_tree.md       # 客户端工程目录树（待定）
```
"""

CODE_TREE = """# 预期源码目录树（逻辑 · code_root 相对）

> 相对 bundle `lanes.server.code_root`（通常
> `.xflow/xc/xcodeDev/game-mahjong/server/Logic/mahjong_server`）。
> **本文件是设计清单**，不在此节点写业务 cpp；路径须与 `design_server.md` L0 一致。

```text
src/game_<series>/
  common_game/
    protocol/
      <series>_protocol.proto
    com_game/
      game_com_*.h
      game_com_*.cpp
    …_algorithm.*
    …_fan_type.*
    …_server_data.*
    …_server_config.*
    …_context.*
    …_logic.*
    …_define.h
  <game>_server/
    protocol/
      <game>_protocol.proto   # 可空
    com_game/                 # 仅真差异
    game_context.*            # 玩法袋出口常见落点
    … stub（①空派生）
```

将上表替换为本次玩法真实 series/game 与增量文件列表。
"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    args = ap.parse_args(argv)
    root = Path(args.module_dir)
    if not root.is_dir():
        print("[ERR] module-dir not found: %s" % root, flush=True)
        return 2

    server = root / "design" / "server"
    client = root / "design" / "client"
    server.mkdir(parents=True, exist_ok=True)
    client.mkdir(parents=True, exist_ok=True)

    writes = [
        (server / "README.md", SERVER_README),
        (client / "README.md", CLIENT_README),
        (server / "code_tree.md", CODE_TREE),
    ]
    for path, text in writes:
        if not path.is_file():
            path.write_text(text, encoding="utf-8")
            print("[OK] created %s" % path.as_posix(), flush=True)
        else:
            print("[SKIP] exists %s" % path.as_posix(), flush=True)

    print("[OK] design dirs ready under %s/design/{server,client}" % root.as_posix(), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
