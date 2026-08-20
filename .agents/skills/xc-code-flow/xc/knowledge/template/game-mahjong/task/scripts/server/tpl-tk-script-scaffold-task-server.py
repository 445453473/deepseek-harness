# -*- coding: utf-8 -*-

# @xc.asset id: tpl-tk-script-scaffold-task-server
# @layer: tpl
# @stage: tk
# @profile: game-mahjong
# @purpose: tpl-tk-script-scaffold-task-server
# @owners: template/game-mahjong

"""生成 task_server.md 阶段骨架 + 默认 depends（P0-a…固定卡），供 5-task Agent 填零件/Step。

麻将专属：任务骨架文案（阶段/卡片/完成标准）+ `game_<series>/<game>_server` 路径布局。
`_guess_series_game` 猜不出时不再兜底默认 `hzmj/hmj`——要求显式传 `--series/--game`。

默认写：
  .xflow/xc/xtemp/<module>/runtime/scaffold/task_server.skeleton.md
可选：
  --apply → 仅当 task_server.md 不存在时落盘为 task_server.md
  --force → 覆盖已有 task_server.md（危险；已有正式卡时慎用）

Usage:
  py -3 .xflow/xc/tools/task/tool-tk-scaffold-task-server.py \\
    --module-dir .xflow/xc/xtemp/<module>
  py -3 …/scaffold_task_server.py --module-dir … --apply

Exit: 0 ok; 2 missing dir / refuse.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


def _guess_series_game(module_dir: Path, hld_text: str) -> tuple[str | None, str | None]:
    """Best-effort <series>/<game> for path placeholders.

    猜不出时返回 (None, None)——**不再**兜底任何具体系列名；调用方须显式传
    `--series/--game`（治理约束见 AGENTS.md §3.8：禁止系列默认值写死在 tools/profile 通用代码里）。
    """
    series: str | None = None
    game: str | None = None
    # protocol folder
    proto = module_dir / "protocol"
    if proto.is_dir():
        stems = [p.name.replace("_protocol.proto", "") for p in proto.glob("*_protocol.proto")]
        if len(stems) >= 2:
            # shorter public series often <= 4-5 chars; longer/game-specific stem is game
            stems_sorted = sorted(stems, key=len)
            series = stems_sorted[0]
            game = stems_sorted[-1]
        elif len(stems) == 1:
            series = stems[0]
    m = re.search(r"`([a-z0-9]+)_protocol\.Msg", hld_text)
    if m and m.group(1) not in ("lml",):
        series = m.group(1)
    m2 = re.search(r"`([a-z0-9]+)_protocol`（空壳）", hld_text)
    if m2:
        game = m2.group(1)
    return series, game


def render_skeleton(module: str, series: str, game: str) -> str:
    common = f"src/game_{series}/common_game"
    server = f"src/game_{series}/{game}_server"
    return f"""# {module} 服务端任务清单（lane=server）

> 产出：`task_server.md`。供 `6-code-implement --lane server` 消费。
> **本文件 = 写码/交付排期唯一权威**（阶段序 + P0/P1 + depends）；design 阅读顺序不算排期。
> 主行格式：`- [ ] T001 P0 … \\`path\\``；路径相对服务端 `code_root`。
> **顺序**：P0-a 确认 proto → define/data/config → Context → common 零件 → Step → 焊装 → **CMake(新系列)** → 冒烟/收尾。
> **总则**：①用父类 → ②继承重写 → ③最后自建（全模块，见 `rules/01` §0）。
> **协议作者态**：`.proto` / ID 登记已在 `3-design-arch` 完成；本清单 T000–T002 只做确认与同步。
> **禁止**：本清单内 depends 指向 `@client`；联调 `I*` 只写 `integration.md`。
> **分层 / 细拆**：见 `rules/01` + `rules/02`；交付跑 `check_task_md.py --lane server`。
>
> **骨架说明**：本文件由 `tools/task/tool-tk-scaffold-task-server.py` 生成固定阶段卡 + 默认 depends；
> Agent 填卡写入 `runtime/tasks/server/shards/<shard>.md`，W2 用 `merge_task_shards.py`
> 焊入下方 `<!-- BEGIN FILL:… -->` 区块；不得改 T000–T002 / T010–T012 / T020 的 depends 方向。

## 阶段 0：确认 design-arch 协议产物（最先，P0-a）

- [ ] T000 P0 确认新系列正式接入基线（design-arch 已跑；本卡只校验） `id_registry.yaml`
  完成标准: ① `ensure_id_registry.py --series {series} --repo-root <code_root>` 退出 0（四表 fantype/state/liushui/proto 含该 series）；② code_root `tool/active_games.json` 已含本玩法 `version/{game}.cpp` 对应 id；③（若仓库使用 glg skill）存在 `series/{series}/index.md`。缺任一项退回 3-design-arch，禁止本阶段从零登记冒充作者态
  约束: **禁止**手改已生成 proto/define 注释冒充登记；缺登记不得开 T001；规则对任意 `<series>` 生效，勿写死某一玩法名

- [ ] T001 P0 同步/确认系列公共协议 proto `{common}/protocol/{series}_protocol.proto`
  depends: T000
  完成标准: 内容与 design-arch 产物 `.xflow/xc/xtemp/{module}/protocol/{series}_protocol.proto` 一致（可用 sync_proto_to_code_root.py）；validate_proto_artifacts 通过；符合 proto-short（import lml + 复用 lml_protocol.*；仅框架没有的系列增量）
  约束: **禁止从零编写**系列 proto；作者态在 design-arch；禁平行全家桶/空 import；禁「段位待登记」

- [ ] T002 P0 同步/确认玩法专属协议 proto `{server}/protocol/{game}_protocol.proto`
  depends: T001
  完成标准: 与 design-arch `protocol/{game}_protocol.proto` 一致并已同步进 code_root；可空 FIRST/LAST；符合 proto-short
  约束: **禁止从零编写**玩法 proto；禁自建 Enter/Op/Hu/Settle 替代 MLXY_*；hld 平行表须纠偏

## 阶段 1：定义 / 数据 / 配置零件（P0-b）

- [ ] T010 P0 落地公共 define `{common}/common_game_define.h`
  depends: T001
  完成标准: 先复用框架/base_define 已有枚举；系列 GameMode/状态/权限位/财神/番型等进本文件；proto 字段用 int32 对齐
  约束: 枚举只放 define.h（禁塞进 .proto）；禁止把 CmdId/XYID 抄进 logic.h；XYID 真相源在 .proto

- [ ] T011 P0 落地 CommonGameServerData（AutoProperty） `{common}/common_game_server_data.h`
  depends: T010
  完成标准: 继承 BaseData；业务字段 AutoProperty/AutoPropertyBySeat；Reset/ResetRound；禁止裸成员+成对手写 Get/Set 袋
  约束: 符合 data-config-short

- [ ] T012 P0 落地 CommonGameServerConfig（AutoProperty） `{common}/common_game_server_config.h`
  depends: T010
  完成标准: 继承 BaseConfig；仅父类没有的 CFG 用 AutoProperty；人数走 BaseData::PlayerCount；底分等走 BaseConfig SetXxx；InitConfigByBox(int16_t)/ByGold 只设默认（无 JSON 入参）；番型倍数 SetFanMult/GetFanMult；禁止 Config 再声明 player_count/base_score 等父层字段；禁止 InitConfigByBox 内解析创房 JSON；禁止内嵌表行 kFanId 真相源
  约束: 符合 data-config-short

<!-- BEGIN FILL:M-data-config -->
<!-- shard: M-data-config / P0-b · 补 T011b/T012b、覆盖 CFG、设计锚点；勿改上方 T010–T012 depends 方向 -->
<!-- END FILL:M-data-config -->

## 阶段 2：Context 协议出口（P0-c · 依赖 proto）

- [ ] T020 P0 落地系列 CommonGameContext `{common}/common_game_context.h`
  depends: T001, T011
  完成标准: 继承 BaseContext；include *.pb.h；GetSvrData/GetSvrCfg；SendSceneOnRelink*；SendXxx/FillMsgXxx（设计所列）；非仅缓存字段
  约束: 符合 context-short（含 §7 发包增量规范）；禁止「仅运行时容器」交差

<!-- BEGIN FILL:M-context -->
<!-- shard: M-context / P0-c · T020a/b/c、Send*/Fill*/Relink；挂齐 M-context FN -->
<!-- END FILL:M-context -->

## 阶段 3：common_game 实装零件（P0-d · Logic / Init / Algorithm / Fan）

<!-- BEGIN FILL:P0-d -->
<!-- shards: M-flow / M-algorithm / M-fantype / P0-d
默认 depends：T030→T031；T028→T029/T029b；T032→T033a…（每组≤5 IsFanType*）
禁止：首款大量 IsFanType* 挂到 {game}_server；server FanType 仅 stub。
-->

- [ ] T030 P0 落地 CommonGameLogic 签名 `{common}/common_game_logic.h`
  完成标准: 继承 ILogic/IGameInterface；OnGameStart/HandleMessage 声明；无内嵌 CmdId 枚举
  约束: 符合 logic-short

- [ ] T031 P0 落地 CommonGameLogic 实现 `{common}/common_game_logic.cpp`
  depends: T030, T012
  完成标准: OnGameStart→InitConfigByBox|Gold→LoadBoxJsonConfig/LoadGoldJsonConfig→SetPlayerCount→InitStep→Start；HandleMessage 按 lml+增量 XYID 段转 Context
  约束: 符合 logic-short

<!-- END FILL:P0-d -->

## 阶段 4：common Step 零件（P0-e）

<!-- BEGIN FILL:P0-e -->
<!-- shards: M-step-* / P0-e · 契约 depends: T020；分支标 P1；同 .cpp ≤6 -->

- [ ] T040 P0 契约 Box* Step 签名占位 `{common}/com_game/`
  depends: T020
  完成标准: 类声明与空实现可编译（Agent 按 design 拆成多卡并改 path）

<!-- END FILL:P0-e -->

<!-- BEGIN FILL:M-settle -->
<!-- shards: M-settle / M-step-result / P0-settle · CalcWinLost/Result/FillMsgSettleEx -->
<!-- END FILL:M-settle -->

## 阶段 5：`{game}_server` stub（六类必出，默认空派生）

- [ ] T050 P0 stub GameAlgorithm `{server}/game_algorithm.h`
  完成标准: `class GameAlgorithm : public CommonGameAlgorithm {{}};`；禁止再写一套算法逻辑
  约束: 对照空 stub；标注 stub

- [ ] T051 P0 stub GameContext `{server}/game_context.h`
  完成标准: `class GameContext : public CommonGameContext {{}};`

- [ ] T052 P0 stub GameInit 头 `{server}/game_init.h`
  完成标准: `class GameInit : public CommonGameInit {{}};`；首款焊装在 common_game_init.cpp；本头空派生

- [ ] T053 P0 stub GameFanType `{server}/game_fan_type.h`
  完成标准: `class GameFanType : public CommonGameFanType {{}};`；首款无大量 IsFanType* 实装卡

- [ ] T054 P0 stub ServerData `{server}/server_data.h`
  完成标准: `class ServerData : public CommonGameServerData {{}};`

- [ ] T055 P0 stub ServerConfig `{server}/server_config.h`
  完成标准: `class ServerConfig : public CommonGameServerConfig {{}};`

- [ ] T056 P0 玩法 GameLogic + DYNAMICCREATE `{server}/game_logic.*`
  完成标准: 持有派生子系统；DYNAMICCREATE；无差异业务不复制 common

<!-- BEGIN FILL:stub-extra -->
<!-- 仅当 design 标明玩法独有覆写时追加 T057… -->
<!-- END FILL:stub-extra -->

## 阶段 6：服务端焊装（P0-f）

<!-- BEGIN FILL:weld -->
- [ ] T070a P0 焊装 InitStep CreateStep 挂接 `{server}/game_init.cpp`
  depends: T056
  完成标准: 若 common_game_init 已焊 InitStep → 本卡转父类、禁止再 CreateStep；否则才在本文件开局链+行牌 CreateStep（优先框架/common Box*）；禁止只挂到 TakeFirst
  约束: 本卡不写 AddFanType 全表；同文件增量；**直依≤10**；首款双焊装禁止

- [ ] T070b P0 焊装 InitStep SetFirst+SetResult `{server}/game_init.cpp`
  depends: T070a
  完成标准: 若 common 已焊 SetFirst/SetResult → 转父类；否则 SetFirstStep/SetResultStep；环可核对
  约束: 同文件增量；禁整文件 rewrite

- [ ] T071 P0 焊装番型注册 `{server}/game_init.cpp`
  depends: T070b
  完成标准: 若 common 已 AddFanType → 转父类、禁止再注册一套；否则 AddFanType→AddFan；SetBasic/Addon+Sort；番 ID 本系列登记段
  约束: 番 ID 用本系列 id_registry 登记段；禁抄他系列段；禁直依每一张 IsFanType* 卡

- [ ] T072 P0 焊装 Start/Op 闭环 `{server}/game_init.cpp`
  depends: T070b, T071
  完成标准: HandleStart；HandleOp 按 proto opType
  约束: 同文件增量
<!-- END FILL:weld -->

## 阶段 7：CMake 工程接入（新建系列强制 · P0-g）

- [ ] T079 P0 接入 CMake 使本系列可注册目标 `CMakeLists.txt`
  depends: T000
  完成标准: 系列目录扫描含 game_{series}；common_game 源码收集；add_game_targets（或等价）注册 {game}_server；配置后 REGISTERED_GAMES 非空
  约束: 符合 cmake-short；scaffold≠可编译；禁止只改注释；已有系列只加玩法时通常只补 add_game_targets

## 阶段 8：服务端收尾（非跨端联调）

- [ ] T080 P0 服务端冒烟：开局链+行牌骨架可走通 `{server}/game_logic.cpp`
  depends: T056, T072, T079
  完成标准: OnGameStart→InitStep→Start；HandleMessage 按 lml+增量 XYID 转 Context；无崩溃路径
  约束: path 必须是具体 `.cpp`；双端联调属 integration.md I*；新系列须 depends CMake 卡

---

## 统计

| 优先级 | 数量 |
| --- | --- |
| P0 | （Agent 填：= 上方可解析 P0 行数） |
| P1 | （Agent 填） |
| P2 | 0 |
| **合计** | **必须等于上方可解析任务行数** |

## 自检

- [ ] proto 在最前且被 Context/Step 依赖
- [ ] Context 含发包/重连，非仅缓存
- [ ] 无 common+server 双实装；**首款 FanType 在 common**；server **六类 stub** 已出
- [ ] InitStep 焊装卡齐全且直依≤10（超限再拆）
- [ ] FAN/CFG/OP/HU/SETTLE「覆盖:」对齐 `spec_index`（闸门豁免项除外）
- [ ] 无跨端 `@client` depends；无联调 I*
- [ ] 统计合计 = 实际任务行数
- [ ] `check_task_md.py --lane server` 退出码 0
"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--hld", default="hld.md")
    ap.add_argument("--series", default=None, help="覆盖/兜底自动猜测")
    ap.add_argument("--game", default=None, help="覆盖/兜底自动猜测")
    ap.add_argument(
        "--apply",
        action="store_true",
        help="also write task_server.md if missing (or with --force)",
    )
    ap.add_argument(
        "--force",
        action="store_true",
        help="overwrite existing task_server.md when used with --apply",
    )
    args = ap.parse_args(argv)

    root = Path(args.module_dir)
    if not root.is_dir():
        print("[ERR] module-dir missing: %s" % root.as_posix(), flush=True)
        return 2

    hld_path = root / args.hld
    hld_text = ""
    if hld_path.is_file():
        hld_text = hld_path.read_text(encoding="utf-8", errors="replace")
    series, game = _guess_series_game(root, hld_text)
    series = args.series or series
    game = args.game or game
    if not series or not game:
        print(
            "[ERR] 无法从 protocol/*.proto 或 hld.md 猜出 series/game；"
            "请显式传 --series <series> --game <game>",
            flush=True,
        )
        return 2
    module = root.name
    body = render_skeleton(module, series, game)

    out_dir = root / "runtime" / "scaffold"
    out_dir.mkdir(parents=True, exist_ok=True)
    sk = out_dir / "task_server.skeleton.md"
    sk.write_text(body, encoding="utf-8")
    print(
        "[OK] wrote %s (series=%s game=%s)"
        % (sk.as_posix(), series, game),
        flush=True,
    )

    if args.apply:
        target = root / "task_server.md"
        if target.is_file() and not args.force:
            print(
                "[SKIP] task_server.md exists; use --force to overwrite",
                flush=True,
            )
        else:
            target.write_text(body, encoding="utf-8")
            print("[OK] applied %s" % target.as_posix(), flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
