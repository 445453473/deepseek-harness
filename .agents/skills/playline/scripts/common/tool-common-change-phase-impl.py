# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-change-phase-impl
# @layer: tool
# @stage: -
# @profile: -
# @purpose: tool-common-change-phase-impl
# @owners: tools/common
# @xc.role: generic-engine

"""
change.yaml.phase 字段写盘 helper（共用）。

阶段枚举:
  clarified     - brief 已产出规格草稿
  brief_locked  - brief 已完成规格检查，phase-gate 收口写入
  contract_frozen   - contract 已产出概要设计
  blueprint_ready      - blueprint 已产出详细设计，且测试设计到 specified
  tasked        - 旧 5-task 留下的值；现行链路不再写入
  source_landed   - land-source 约定范围完成，phase-gate 收口写入
  verifying     - accept-build 正在执行（进入即写，覆盖旧 verified/verify_failed）
  verified      - accept-build 已完成双端编译/预览并产出 test_verify_report.md
  verify_failed - accept-build 已执行但 FAIL / Hard Block

落点（change 级,本地持久化,gitignore):
  run/change.yaml        — 主落点（自 ready-host 阶段起权威）
  run/change.yaml.bak — 写盘前的备份（每次覆盖）

不再落 run/change.yaml（仓库根,gitignored,volatile）。如检测到旧路径仍存在,
发 deprecation 警告一次并优先使用新路径。

用法（推荐 py -3；Windows 上裸 python 常为 2.7）:
   # 写盘（写 run/change.yaml.phase = <value>，原文件备份到 change.yaml.bak）
  py -3 scripts/common/tool-common-change-phase.py --set <value> [--path <change.yaml>]

  # 阻塞 precheck（phase == <expected> 时退出码 0；其他退出码 2 + 提示）
  py -3 scripts/common/tool-common-change-phase.py --check <expected> [--path <change.yaml>]

退出码:
  0  - 写盘成功 / 校验通过
  1  - 写盘失败（参数错误 / 解析失败 / IO 异常）
  2  - 校验失败（phase 与预期不匹配）

不引入 PyYAML 等依赖；用 regex 行内匹配 `phase:\s*(\S+)`。
原文件写入前会覆盖同目录的 change.yaml.bak，失败也不留半截。
"""
import argparse
import os
import re
import sys

PHASE_VALUES = (
    "clarified",
    "brief_locked",
    "contract_frozen",
    "blueprint_ready",
    "tasked",
    "source_landed",
    "verifying",
    "build_accepted",
    "verify_failed",
)
PHASE_LINE_RE = re.compile(r"^(\s*phase\s*:\s*)(.+?)\s*$", re.M)

DEPRECATED_OLD_PATH = "run/change.yaml"
NEW_PATH_PARTS = ("run", "change.yaml")
_DEPRECATED_WARNED = False


def _here():
    return os.path.dirname(os.path.abspath(__file__))


def _default_path():
    """默认路径:从 cwd 向上找第一个匹配 `<dir>/run/change.yaml` 的位置（最多 8 层）。

    兜底:相对仓库根的 `run/change.yaml`（按脚本位置推导 REPO_ROOT）。
    """
    cwd = os.getcwd()
    for _ in range(8):
        cand = os.path.join(cwd, *NEW_PATH_PARTS)
        if os.path.isfile(cand):
            return cand
        parent = os.path.dirname(cwd)
        if parent == cwd:
            break
        cwd = parent
    # 兜底:工作区 run/change.yaml
    here = _here()  # scripts/common
    if here not in sys.path:
        sys.path.insert(0, here)
    from bootstrap import workspace_root
    return os.path.join(str(workspace_root()), *NEW_PATH_PARTS)


def _maybe_warn_deprecated(path):
    """如传入或探测到的 path 命中旧的仓库根 run/change.yaml,打一次 deprecation 警告。

    新主落点是 <repo_root>/run/change.yaml(本地,gitignore),本身也以
    "/run/change.yaml" 结尾,不算旧路径——只对绝对化后落在 `.xflow` 命名空间
    之外的 `run/change.yaml` 视为旧路径。
    """
    global _DEPRECATED_WARNED
    if _DEPRECATED_WARNED:
        return
    abs_path = os.path.abspath(path).replace("\\", "/")
    if "/.xflow/" in abs_path:
        # 新主落点在内的 .xflow 命名空间内,不算弃用
        return
    try:
        here = _here()
        if here not in sys.path:
            sys.path.insert(0, here)
        from bootstrap import workspace_root
        current = os.path.abspath(os.path.join(str(workspace_root()), *NEW_PATH_PARTS)).replace("\\", "/")
        if abs_path == current:
            return
    except Exception:
        pass
    if abs_path.endswith("/" + DEPRECATED_OLD_PATH):
        print(
            f"⚠️  旧路径已弃用:{path} → {abs_path} — 自 ready-host 阶段起,change.yaml 主落点是 "
            f"<repo_root>/run/change.yaml(本地,gitignore)。下次升级请迁移。",
            file=sys.stderr,
        )
        _DEPRECATED_WARNED = True


def _reconfigure_stdio():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")  # type: ignore[attr-only]
        except (AttributeError, ValueError):
            pass


def read_text(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def write_text(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def get_phase(text):
    """从 yaml 文本里读取 phase 行；缺失返回 None。带引号的 YAML 标量按裸值比较。"""
    m = PHASE_LINE_RE.search(text)
    if not m:
        return None
    value = m.group(2).strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        value = value[1:-1].strip()
    return value or None


def set_phase(text, value):
    """返回新文本：若原文件已有 phase 字段则替换行；否则在末尾追加。"""
    if PHASE_LINE_RE.search(text):
        return PHASE_LINE_RE.sub(r"\1" + value, text, count=1)
    sep = "\n" if text and not text.endswith("\n") else ""
    return text + sep + f"phase: {value}\n"


def do_set(path, value):
    if value not in PHASE_VALUES:
        print(f"⛔ phase 值非法：{value!r}（合法：{'/'.join(PHASE_VALUES)}）", file=sys.stderr)
        return 1
    _maybe_warn_deprecated(path)
    if not os.path.exists(path):
        print(f"⛔ 找不到 {path}（先跑对应阶段的命令节点）", file=sys.stderr)
        return 1

    original = read_text(path)
    old_phase = get_phase(original)

    # 备份原文件（写盘失败也不留半截）
    bak = path + ".bak"
    try:
        write_text(bak, original)
    except OSError as exc:
        print(f"⛔ 备份失败：{bak} ({exc})", file=sys.stderr)
        return 1

    new_text = set_phase(original, value)
    try:
        write_text(path, new_text)
    except OSError as exc:
        print(f"⛔ 写盘失败：{path} ({exc}); 备份保留在 {bak}", file=sys.stderr)
        return 1

    if old_phase == value:
        print(f"✅ phase 已为 {value}（unchanged）；备份 {bak}")
    else:
        print(f"✅ {path}")
        print(f"   phase: {old_phase!r} → {value!r}")
        if old_phase and value in ("brief_locked", "contract_frozen") and old_phase not in ("brief_locked", "contract_frozen"):
            print(f"   ⚠ 提示：phase 从 {old_phase!r} 推到 {value!r}，下游节点可能需要重跑")
        print(f"   备份: {bak}")
    _stamp_artifacts_best_effort(path, value)
    return 0


def _stamp_artifacts_best_effort(change_path, phase):
    """打上游产物戳；失败不影响 mark_phase。不回退 phase。"""
    try:
        from importlib.util import spec_from_file_location, module_from_spec

        stamp_py = os.path.join(_here(), "tool-common-artifact-freshness.py")
        if not os.path.isfile(stamp_py):
            return
        spec = spec_from_file_location("artifact_freshness", stamp_py)
        if spec is None or spec.loader is None:
            return
        mod = module_from_spec(spec)
        spec.loader.exec_module(mod)
        dest = mod.stamp_after_mark(__import__("pathlib").Path(change_path), phase)
        if dest is not None:
            print(f"   产物戳: {dest}")
    except Exception as exc:  # noqa: BLE001 — 打戳失败不得挡写 phase
        print(f"   ⚠ 产物戳跳过（{exc}）")


def do_check(path, expected):
    if expected not in PHASE_VALUES:
        print(f"⛔ expected phase 非法的：{expected!r}", file=sys.stderr)
        return 1
    _maybe_warn_deprecated(path)
    if not os.path.exists(path):
        print(f"⛔ phase: <unknown>（找不到 {path}，请先跑阶段 1）", file=sys.stderr)
        return 2
    text = read_text(path)
    actual = get_phase(text)
    if actual == expected:
        print(f"✅ phase: {actual!r} == {expected!r}（可进入下游）")
        return 0
    print(f"⛔ phase: {actual!r} != {expected!r}（需要先跑对应阶段）", file=sys.stderr)
    if actual is None:
        print("   原因：change.yaml 缺 phase 字段（最低需先跑 lock-brief）", file=sys.stderr)
    elif expected == "brief_locked" and actual == "clarified":
        print("   原因：brief 尚未收口；请先完成 brief 的 phase-gate（写入 phase=brief_locked）", file=sys.stderr)
    elif expected == "blueprint_ready" and actual == "contract_frozen":
        print("   原因：contract 已收口但 blueprint 未收口；请先跑 blueprint，测试设计到 specified 后再写 blueprint_ready", file=sys.stderr)
    elif expected == "tasked" and actual in ("contract_frozen", "blueprint_ready"):
        print("   原因：现行链路不再写 tasked；blueprint 收口后应跑 land-source，完成时写 source_landed", file=sys.stderr)
    elif expected == "source_landed" and actual == "tasked":
        print("   原因：change.yaml 仍停在旧 tasked；请跑 land-source，由 phase-gate 写 source_landed", file=sys.stderr)
    elif expected == "source_landed" and actual == "blueprint_ready":
        print("   原因：blueprint 已收口但 land-source 未完成；请先跑 land-source（其收尾会写 phase=source_landed）", file=sys.stderr)
    elif expected == "build_accepted" and actual == "source_landed":
        print("   原因：land-source 已写 source_landed；先完成 replay-table，再跑 accept-build 写 build_accepted", file=sys.stderr)
    return 2


def do_check_any(path, allowed):
    """phase 落在 allowed 任一值即通过（用于过渡闸门，如 land-source）。"""
    bad = [x for x in allowed if x not in PHASE_VALUES]
    if bad:
        print(f"⛔ expected phase 非法：{bad!r}", file=sys.stderr)
        return 1
    if not allowed:
        print("⛔ --check-any 需要至少一个 phase", file=sys.stderr)
        return 1
    _maybe_warn_deprecated(path)
    if not os.path.exists(path):
        print(f"⛔ phase: <unknown>（找不到 {path}，请先跑阶段 1）", file=sys.stderr)
        return 2
    text = read_text(path)
    actual = get_phase(text)
    if actual in allowed:
        print(f"✅ phase: {actual!r} ∈ {{{', '.join(allowed)}}}（可进入下游）")
        return 0
    print(
        f"⛔ phase: {actual!r} ∉ {{{', '.join(allowed)}}}（需要先满足过渡前置）",
        file=sys.stderr,
    )
    if actual is None:
        print("   原因：change.yaml 缺 phase 字段（最低需先跑 lock-brief）", file=sys.stderr)
    elif actual in ("clarified", "brief_locked"):
        print(
            "   原因：尚未跑完 contract；land-source 过渡闸门要求至少 contract_frozen",
            file=sys.stderr,
        )
    elif actual == "source_landed":
        print(
            "   原因：phase 已为 source_landed；如需重跑请先回退 phase 或明确续跑策略",
            file=sys.stderr,
        )
    return 2


def main(argv=None):
    _reconfigure_stdio()
    parser = argparse.ArgumentParser(description="change.yaml phase 字段写盘 / 校验")
    parser.add_argument("--path", default=None,
                        help="change.yaml 路径（默认智能搜索：cwd 下的 run/change.yaml，再向上查找 8 层）")
    grp = parser.add_mutually_exclusive_group(required=True)
    grp.add_argument("--set", metavar="VALUE", choices=PHASE_VALUES,
                     help=f"写 phase 字段，合法值：{'/'.join(PHASE_VALUES)}")
    grp.add_argument("--check", metavar="EXPECTED", choices=PHASE_VALUES,
                     help=f"校验 phase == EXPECTED；不等则退出码 2")
    grp.add_argument(
        "--check-any",
        metavar="A,B,C",
        help="校验 phase 属于逗号分隔列表中任一项；否则退出码 2",
    )
    args = parser.parse_args(argv)
    path = args.path or _default_path()

    if args.set is not None:
        return do_set(path, args.set)
    if args.check is not None:
        return do_check(path, args.check)
    if args.check_any is not None:
        allowed = [x.strip() for x in args.check_any.split(",") if x.strip()]
        return do_check_any(path, allowed)
    return 1


if __name__ == "__main__":
    sys.exit(main())
