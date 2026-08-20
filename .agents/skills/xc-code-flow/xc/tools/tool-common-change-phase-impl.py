# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-change-phase-impl
# @layer: tool
# @stage: -
# @profile: -
# @purpose: tool-common-change-phase-impl
# @owners: tools
# @xc.role: generic-engine

"""
change.yaml.phase 字段写盘 helper（共用）。

阶段枚举:
  clarified   - 1-spec-clarify 已产出 spec_*.md / spec_index.md / 澄清预览.html
  checked     - 2-spec-check 已完成四维校验 + 反问（mark_phase.py 触发）
  architected - 3-design-arch 已产出 hld.md
  detailed    - 4-design-detail 已产出单端详细设计
  tasked      - 5-task 已产出 task.md
  implemented - 6-code-implement 约定范围任务完成

落点（change 级,本地持久化,gitignore):
  .xflow/xc/xtemp/change.yaml        — 主落点（自 0-init-env 阶段起权威）
  .xflow/xc/xtemp/change.yaml.bak.<ts> — 写盘前的备份

不再落 xtemp/change.yaml（仓库根,gitignored,volatile）。如检测到旧路径仍存在,
发 deprecation 警告一次并优先使用新路径。

用法（推荐 py -3；Windows 上裸 python 常为 2.7）:
  # 写盘（写 .xflow/xc/xtemp/change.yaml.phase = <value>，原文件备份到 change.yaml.bak.<ts>）
  py -3 .xflow/xc/tools/tool-common-change-phase.py --set <value> [--path <change.yaml>]

  # 阻塞 precheck（phase == <expected> 时退出码 0；其他退出码 2 + 提示）
  py -3 .xflow/xc/tools/tool-common-change-phase.py --check <expected> [--path <change.yaml>]

退出码:
  0  - 写盘成功 / 校验通过
  1  - 写盘失败（参数错误 / 解析失败 / IO 异常）
  2  - 校验失败（phase 与预期不匹配）

不引入 PyYAML 等依赖；用 regex 行内匹配 `phase:\s*(\S+)`。
原文件写入前会写一份 backup 到同目录的 change.yaml.bak.<ts>，失败也不留半截。
"""
import argparse
import datetime
import os
import re
import sys

PHASE_VALUES = (
    "clarified",
    "checked",
    "architected",
    "detailed",
    "tasked",
    "implemented",
)
PHASE_LINE_RE = re.compile(r"^(\s*phase\s*:\s*)(.+?)\s*$", re.M)

DEPRECATED_OLD_PATH = "xtemp/change.yaml"
NEW_PATH_PARTS = (".xflow", "xc", "xtemp", "change.yaml")
DSH_PATH_PARTS = ("xc", "xtemp", "change.yaml")
_DEPRECATED_WARNED = False


def _here():
    return os.path.dirname(os.path.abspath(__file__))


def _is_canonical_change_yaml(abs_path):
    norm = abs_path.replace("\\", "/")
    return norm.endswith("/xc/xtemp/change.yaml")


def _default_path():
    """Default change.yaml: walk cwd for xc-flow or DSH skill layout, then script location."""
    cwd = os.getcwd()
    for _ in range(8):
        for parts in (NEW_PATH_PARTS, DSH_PATH_PARTS):
            cand = os.path.join(cwd, *parts)
            if os.path.isfile(cand):
                return cand
        parent = os.path.dirname(cwd)
        if parent == cwd:
            break
        cwd = parent
    common = os.path.join(_here(), "common")
    if common not in sys.path:
        sys.path.insert(0, common)
    from bootstrap import workspace_dir
    return str(workspace_dir("xtemp") / "change.yaml")


def _maybe_warn_deprecated(path):
    """如传入或探测到的 path 命中旧的仓库根 xtemp/change.yaml,打一次 deprecation 警告。

    新主落点是 <repo_root>/.xflow/xc/xtemp/change.yaml(本地,gitignore),本身也以
    "/xtemp/change.yaml" 结尾,不算旧路径——只对绝对化后落在 `.xflow` 命名空间
    之外的 `xtemp/change.yaml` 视为旧路径。
    """
    global _DEPRECATED_WARNED
    if _DEPRECATED_WARNED:
        return
    abs_path = os.path.abspath(path).replace("\\", "/")
    if _is_canonical_change_yaml(abs_path):
        return
    if abs_path.endswith("/" + DEPRECATED_OLD_PATH):
        print(
            f"⚠️  旧路径已弃用:{path} → {abs_path} — 自 0-init-env 阶段起,change.yaml 主落点是 "
            f"<repo_root>/.xflow/xc/xtemp/change.yaml(本地,gitignore)。下次升级请迁移。",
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
    """从 yaml 文本里读取 phase 行；缺失返回 None。"""
    m = PHASE_LINE_RE.search(text)
    return m.group(2).strip() if m else None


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
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    bak = path + f".bak.{ts}"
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
        if old_phase and value in ("checked", "architected") and old_phase not in ("checked", "architected"):
            print(f"   ⚠ 提示：phase 从 {old_phase!r} 推到 {value!r}，下游节点可能需要重跑")
        print(f"   备份: {bak}")
    _stamp_artifacts_best_effort(path, value)
    return 0


def _stamp_artifacts_best_effort(change_path, phase):
    """打上游产物戳；失败不影响 mark_phase。不回退 phase。"""
    try:
        from importlib.util import spec_from_file_location, module_from_spec

        stamp_py = os.path.join(_here(), "common", "tool-common-artifact-freshness.py")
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
        print("   原因：change.yaml 缺 phase 字段（最低需先跑 1-spec-clarify）", file=sys.stderr)
    elif expected == "checked" and actual == "clarified":
        print("   原因：1-spec-clarify 已跑但 2-spec-check 未跑；请先跑 2-spec-check（其收尾会写 phase=checked）", file=sys.stderr)
    elif expected == "detailed" and actual == "architected":
        print("   原因：3-design-arch 已跑但 4-design-detail 未跑；请先跑 4-design-detail", file=sys.stderr)
    elif expected == "tasked" and actual in ("architected", "detailed"):
        print("   原因：尚未跑完 5-task；请先跑 5-task（其收尾会写 phase=tasked）", file=sys.stderr)
    elif expected == "implemented" and actual == "tasked":
        print("   原因：5-task 已跑但 6-code-implement 未完成；请先跑 6-code-implement", file=sys.stderr)
    return 2


def do_check_any(path, allowed):
    """phase 落在 allowed 任一值即通过（用于过渡闸门，如 6-code-implement）。"""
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
        print("   原因：change.yaml 缺 phase 字段（最低需先跑 1-spec-clarify）", file=sys.stderr)
    elif actual in ("clarified", "checked"):
        print(
            "   原因：尚未跑完 3-design-arch；6-code-implement 过渡闸门要求至少 architected",
            file=sys.stderr,
        )
    elif actual == "implemented":
        print(
            "   原因：phase 已为 implemented；如需重跑请先回退 phase 或明确续跑策略",
            file=sys.stderr,
        )
    return 2


def main(argv=None):
    _reconfigure_stdio()
    parser = argparse.ArgumentParser(description="change.yaml phase 字段写盘 / 校验")
    parser.add_argument("--path", default=None,
                        help="change.yaml 路径（默认智能搜索：cwd 下的 .xflow/xc/xtemp/change.yaml，再向上查找 8 层）")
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
