# -*- coding: utf-8 -*-

# @xc.asset id: tool-dd-run-client-skill
# @layer: tool
# @stage: dd
# @profile: -
# @purpose: 运行客户端详细设计子 skill 的启动器
# @owners: tools

"""客户端详细设计子 skill 启动器。

按输入类型打印对应 skill 的调用信息：
  0 — 0-design-detail-client-stage-skill（原子链路，1–6 的共用主源）
  1 — 1-design-detail-client-define-skill（枚举/常量/番型/事件）
  2 — 2-design-detail-client-game-data-skill（GameData 数据模型）
  3 — 3-design-detail-client-protocol-skill（协议号注册/消息映射/Cmd 清单）
  5 — 5-design-detail-client-cmd-skill（5 步全链路 cmd 收口）
  6 — 6-design-detail-client-interaction-skill（按 1-spec FGUI交付写交互步骤）

Usage:
  py -3 xc/tools/client/tool-dd-run-client-skill.py <0|1|2|3|5|6> --module <module> [--profile <profile>]
"""
from __future__ import annotations

import sys

SKILLS = {
    "0": {
        "name": "0-design-detail-client-stage-skill",
        "desc": "按 1-spec stages 生成原子链路，作为 1–6 的共用主源",
        "output": "stages/spec_stage_ST-*.md",
        "depends": "1-spec stages + code_orientation.json",
    },
    "1": {
        "name": "1-design-detail-client-define-skill",
        "desc": "提取 {PlayKey}GameDefine.ts 所需全部业务枚举、常量、番型映射、事件定义",
        "output": "M-client-define.md",
        "depends": "hld.md + spec_*.md + protocol/*.proto",
    },
    "2": {
        "name": "2-design-detail-client-game-data-skill",
        "desc": "提取 {PlayKey}GameData.ts 所需全部玩法数据模型（字段、重写方法、辅助类型）",
        "output": "M-client-game-data.md",
        "depends": "hld.md + spec_*.md + protocol/*.proto + fw-data-model.md",
    },
    "3": {
        "name": "3-design-detail-client-protocol-skill",
        "desc": "协议号注册、SIMPLE_XYID 枚举、消息 ID 映射、proto 文件注册链、gameCmd 目录 Cmd 文件清单",
        "output": "M-client-protocol.md",
        "depends": "hld.md + protocol/*.proto",
    },
    "6": {
        "name": "6-design-detail-client-interaction-skill",
        "desc": "和界面有关的都写交互步骤：有可赋值 FGUI交付 的按原子写 §1，没有交付的可见界面写 §2",
        "output": "M-client-interaction.md",
        "depends": "1-spec FGUI交付 + stages 客户端交互 + M-client-protocol.md",
    },
    "5": {
        "name": "5-design-detail-client-cmd-skill",
        "desc": "遍历 gameCmd/ 下所有 Cmd 文件，解析 5 步全链路，每个消息独立写入 cmd/{MsgName}.md，汇总写入 M-client-cmd.md",
        "output": "cmd/{MsgName}.md + M-client-cmd.md",
        "depends": "M-client-define.md + M-client-protocol.md + M-client-interaction.md + gameCmd/",
    },
}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)

    if not argv:
        print("=" * 60, flush=True)
        print("客户端详细设计子 skill 启动器", flush=True)
        print("=" * 60, flush=True)
        for k, v in SKILLS.items():
            print(f"\n  [{k}] {v['name']}", flush=True)
            print(f"      描述: {v['desc']}", flush=True)
            print(f"      产物: {v['output']}", flush=True)
            print(f"      前置: {v['depends']}", flush=True)
        print("\n用法: py -3 tool-dd-run-client-skill.py <0|1|2|3|5|6> --module <module> [--profile <profile>]", flush=True)
        return 0

    type_arg = argv[0]
    if type_arg not in SKILLS:
        print("[ERR] 类型参数必须为 0/1/2/3/5/6，当前: %s" % type_arg, flush=True)
        return 2

    module = None
    profile = None
    i = 1
    while i < len(argv):
        if argv[i] == "--module" and i + 1 < len(argv):
            module = argv[i + 1]
            i += 2
        elif argv[i] == "--profile" and i + 1 < len(argv):
            profile = argv[i + 1]
            i += 2
        else:
            i += 1

    if module is None:
        print("[ERR] 缺少 --module 参数", flush=True)
        return 2

    skill = SKILLS[type_arg]

    print("=" * 60, flush=True)
    print(f"  Skill [{type_arg}]: {skill['name']}", flush=True)
    print("=" * 60, flush=True)
    print(f"  描述: {skill['desc']}", flush=True)
    print(f"  产物: {skill['output']}", flush=True)
    print(f"  前置: {skill['depends']}", flush=True)
    print(f"  模块: {module}", flush=True)
    if profile:
        print(f"  profile: {profile}", flush=True)
    print("=" * 60, flush=True)

    profile_arg = f" --profile {profile}" if profile else ""
    print("\n调用命令:", flush=True)
    print(f"  {skill['name']} --module {module}{profile_arg}", flush=True)

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise