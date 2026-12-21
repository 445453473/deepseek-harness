# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-check-doc-depends-on
# @layer: tool
# @stage: -
# @profile: -
# @purpose: verify a bundle doc's declared depends_on outputs exist on disk before a downstream gate passes
# @owners: tools/common

"""Depends_on 存在性闸门：确保声明了 depends_on 的产物在校验时真的已落盘。

背景：`bundle.yaml` 的 `docs[].depends_on` 目前只被 `bundle_loader.py` 用来计算并行/串行
执行顺序，从不校验依赖产物是否真的存在——执行 Agent 若跳过某个 parallel phase 直接产出
下游文档（如 2-arch 的 `delta-analyze` → `hld-assemble`），现有闸门（如 profile 的
`check_hld_md`）只检查下游文档自身的结构，查不出上游 phase 被跳过。本工具补上这道机械检查：
读 bundle.yaml，取目标 doc 的 `depends_on`，逐一核实每个依赖 doc 的 `output` 文件在
`--module-dir` 下存在且非空。

只读 bundle.yaml 自身声明的结构（doc_id / depends_on / output / role），不含任何 profile
业务字面量，可被任意 profile 的任意 stage 通过 `bundle.yaml.validation.tools` 声明启用
（治理约束见 AGENTS.md §3.8：tools/ 禁止出现游戏/活动专属字面量）。

Usage:
  py -3 xc/tools/common/tool-common-check-doc-depends-on.py \
      --profile game-mahjong --stage design-arch \
      --module-dir xtemp/<module>
      [--doc-id framework-arch]   # 缺省：bundle main_artifact 对应的 doc（role: main 或 output == main_artifact）
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

from bootstrap import repo_root, resolve_workspace_path, template_dir  # noqa: E402


class CheckError(RuntimeError):
    pass


def load_bundle(profile: str, stage: str, root: Path | None = None) -> dict:
    if yaml is None:
        raise CheckError("PyYAML 未安装，无法解析 bundle.yaml")
    bundle_path = template_dir(profile, stage, root) / "bundle.yaml"
    if not bundle_path.is_file():
        raise CheckError("bundle.yaml 不存在: %s" % bundle_path.as_posix())
    try:
        data = yaml.safe_load(bundle_path.read_text(encoding="utf-8")) or {}
    except Exception as e:  # noqa: BLE001
        raise CheckError("bundle.yaml 解析失败 %s: %s" % (bundle_path.as_posix(), e))
    if not isinstance(data, dict):
        raise CheckError("bundle.yaml 顶层必须是 mapping: %s" % bundle_path.as_posix())
    return data


def _docs_by_id(bundle: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for d in bundle.get("docs") or []:
        if isinstance(d, dict) and d.get("doc_id"):
            out[str(d["doc_id"])] = d
    return out


def find_target_doc(bundle: dict, doc_id: str | None) -> dict:
    docs = _docs_by_id(bundle)
    if doc_id:
        doc = docs.get(doc_id)
        if doc is None:
            raise CheckError("bundle 中找不到 doc_id=%s" % doc_id)
        return doc
    main_artifact = bundle.get("main_artifact")
    for d in docs.values():
        if d.get("role") == "main":
            return d
    for d in docs.values():
        if main_artifact and d.get("output") == main_artifact:
            return d
    raise CheckError("bundle 未声明 role: main 或匹配 main_artifact 的 doc，需显式传 --doc-id")


def missing_depends_on(bundle: dict, target: dict, module_dir: Path) -> list[tuple[str, str, str]]:
    """Return (dep_doc_id, output_rel, reason) for each unmet dependency."""
    docs = _docs_by_id(bundle)
    problems: list[tuple[str, str, str]] = []
    for dep_id in target.get("depends_on") or []:
        dep = docs.get(str(dep_id))
        if dep is None:
            problems.append((str(dep_id), "?", "bundle 中未声明该 doc_id"))
            continue
        output = dep.get("output")
        if not output:
            problems.append((str(dep_id), "?", "该 doc 未声明 output"))
            continue
        path = module_dir / output
        if not path.is_file():
            problems.append((str(dep_id), str(output), "文件不存在"))
            continue
        if not path.read_text(encoding="utf-8", errors="replace").strip():
            problems.append((str(dep_id), str(output), "文件为空"))
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--stage", required=True)
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--doc-id", default=None, help="缺省取 bundle main_artifact 对应的 doc")
    ap.add_argument("--repo-root", default=None)
    args = ap.parse_args(list(sys.argv[1:] if argv is None else argv))

    root = Path(args.repo_root).resolve() if args.repo_root else repo_root()
    module_dir = Path(args.module_dir)
    if not module_dir.is_absolute():
        module_dir = resolve_workspace_path(str(module_dir)).resolve()

    try:
        bundle = load_bundle(args.profile, args.stage, root)
        target = find_target_doc(bundle, args.doc_id)
    except CheckError as e:
        print("[depends-on-check] %s" % e, file=sys.stderr)
        return 2

    depends_on = target.get("depends_on") or []
    if not depends_on:
        print(
            "[depends-on-check] %s/%s doc=%s 未声明 depends_on，跳过"
            % (args.profile, args.stage, target.get("doc_id")),
            flush=True,
        )
        return 0

    if not module_dir.is_dir():
        print("[depends-on-check] module-dir 不存在: %s" % module_dir.as_posix(), file=sys.stderr)
        return 2

    problems = missing_depends_on(bundle, target, module_dir)
    if problems:
        print(
            "[depends-on-check] [FAIL] doc=%s 的 depends_on 未全部满足（Phase A 疑似被跳过）："
            % target.get("doc_id"),
            file=sys.stderr,
        )
        for dep_id, output_rel, reason in problems:
            print("  - %s -> %s (%s)" % (dep_id, output_rel, reason), file=sys.stderr)
        return 3

    print(
        "[depends-on-check] [OK] doc=%s 的 %d 个 depends_on 均已落盘且非空"
        % (target.get("doc_id"), len(depends_on)),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
