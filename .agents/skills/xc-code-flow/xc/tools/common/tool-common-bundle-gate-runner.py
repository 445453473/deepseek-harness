# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-bundle-gate-runner
# @layer: tool
# @stage: -
# @profile: -
# @purpose: tool-common-bundle-gate-runner
# @owners: tools

"""共享闸门运行器：驱动各 stage `bundle.yaml.validation.tools` 声明的闸门。

设计目标（治理约束，见 AGENTS.md §3.8）：`mark_phase.py` 不应硬编码具体检查脚本路径
或默认 code_root/series/game——那些是"业务判断"，必须来自 profile 的 `bundle.yaml`。
本文件只做：读 bundle.yaml → 按 `when` 过滤 → 占位符替换 → subprocess 依次执行。

`bundle.yaml` 里的声明形态：

```yaml
validation:
  tools:
    - entry: .xflow/xc/tools/design-arch/tool-da-check-hld-md.py
      args: ["--module-dir", ".xflow/xc/xtemp/<module>"]
      when: after_hld
    - entry: .xflow/xc/tools/design-arch/tool-da-validate-proto-artifacts.py
      args: ["--module-dir", ".xflow/xc/xtemp/<module>", "--code-root", "<code-root?>", "--series", "<series?>"]
      when: after_proto
```

占位符规则：
  - 嵌在字符串内的 `<key>`（如 `.xflow/xc/xtemp/<module>`）：必须有对应变量，否则报错退出
    （这类占位符总是"结构性必需"，缺变量说明调用方没传对，不该静默跳过）。
  - 独占一个 token 的 `<key?>`（如单独的 `"<series?>"`）：可选——变量缺失/空时，
    丢弃这个 token；若它的前一个 token 是 `--flag` 形式的 flag，一并丢弃（保持 argv 合法）。

用法（作为库）：
    from bundle_gate_runner import run_bundle_gates
    rc = run_bundle_gates(
        profile="game-mahjong", stage="design-arch",
        when={"after_proto", "after_hld"},
        variables={"module": "foo", "module-dir": "...", "code-root": None},
    )

用法（作为 CLI，便于手测/回归 diff）：
    py -3 tools/common/tool-common-bundle-gate-runner.py \
        --profile game-mahjong --stage design-arch \
        --when after_proto --when after_hld \
        --var module=foo --var module-dir=.xflow/xc/xtemp/foo
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

from bootstrap import repo_root, resolve_layout_path, template_dir  # noqa: E402

_EXACT_PLACEHOLDER_RE = re.compile(r"^<([a-zA-Z0-9_-]+)(\?)?>$")
_EMBEDDED_PLACEHOLDER_RE = re.compile(r"<([a-zA-Z0-9_-]+)>")


class GateRunnerError(RuntimeError):
    pass


def _python_launcher() -> list[str]:
    return ["py", "-3"] if shutil.which("py") else ["python3"]


def load_bundle(profile: str, stage: str, root: Path | None = None) -> dict:
    if yaml is None:
        raise GateRunnerError("PyYAML 未安装，无法解析 bundle.yaml")
    bundle_path = template_dir(profile, stage, root) / "bundle.yaml"
    if not bundle_path.is_file():
        raise GateRunnerError("bundle.yaml 不存在: %s" % bundle_path.as_posix())
    try:
        data = yaml.safe_load(bundle_path.read_text(encoding="utf-8")) or {}
    except Exception as e:  # noqa: BLE001
        raise GateRunnerError("bundle.yaml 解析失败 %s: %s" % (bundle_path.as_posix(), e))
    if not isinstance(data, dict):
        raise GateRunnerError("bundle.yaml 顶层必须是 mapping: %s" % bundle_path.as_posix())
    return data


def iter_validation_tools(bundle: dict, when: set[str] | None = None):
    tools = ((bundle.get("validation") or {}).get("tools")) or []
    for t in tools:
        if not isinstance(t, dict) or not t.get("entry"):
            continue
        w = t.get("when")
        if when is not None and w not in when:
            continue
        yield t


def substitute_args(args: list[str], variables: dict[str, str | None]) -> list[str]:
    """替换占位符；嵌入式占位符缺变量报错，独占 token 的 `<key?>` 缺变量则整对丢弃。"""
    out: list[str] = []
    for tok in args:
        m = _EXACT_PLACEHOLDER_RE.match(tok)
        if m:
            key, optional = m.group(1), bool(m.group(2))
            val = variables.get(key)
            if val:
                out.append(val)
                continue
            if optional:
                if out and out[-1].startswith("-"):
                    out.pop()
                continue
            raise GateRunnerError(
                "占位符 <%s> 缺变量（必需，非 <%s?> 形式），无法拼装 argv" % (key, key)
            )
        missing: list[str] = []

        def _sub(mm: "re.Match[str]") -> str:
            key = mm.group(1)
            val = variables.get(key)
            if not val:
                missing.append(key)
                return mm.group(0)
            return val

        new_tok = _EMBEDDED_PLACEHOLDER_RE.sub(_sub, tok)
        if missing:
            raise GateRunnerError(
                "参数 %r 里的占位符 %s 缺变量，无法拼装 argv" % (tok, missing)
            )
        out.append(new_tok)
    return out


def run_bundle_gates(
    profile: str,
    stage: str,
    when: set[str] | None = None,
    variables: dict[str, str | None] | None = None,
    root: Path | None = None,
    verbose: bool = True,
    dry_run: bool = False,
) -> int:
    """依次跑 bundle.yaml.validation.tools（按 when 过滤）；任一非 0 立即返回该退出码。

    `dry_run=True` 只打印将要执行的命令，不真正 subprocess.call（用于自检/回归对比）。
    """
    variables = variables or {}
    root = root or repo_root()
    bundle = load_bundle(profile, stage, root)
    tools = list(iter_validation_tools(bundle, when))
    if not tools:
        if verbose:
            print(
                "[gate-runner] %s/%s 没有匹配 when=%s 的 validation.tools，跳过"
                % (profile, stage, sorted(when) if when else "ALL"),
                flush=True,
            )
        return 0
    launcher = _python_launcher()
    for t in tools:
        raw_entry = str(t["entry"]).replace("\\", "/")
        if raw_entry.startswith(".xflow/xc/") or raw_entry.startswith("xc/"):
            entry = resolve_layout_path(raw_entry, root)
        else:
            entry = Path(t["entry"])
            if not entry.is_absolute():
                entry = root / entry
        if not entry.is_file():
            print("[gate-runner] 找不到闸门脚本: %s" % entry.as_posix(), file=sys.stderr)
            return 2
        try:
            args = substitute_args([str(a) for a in (t.get("args") or [])], variables)
            rewritten: list[str] = []
            for tok in args:
                norm = tok.replace("\\", "/")
                if norm.startswith(".xflow/xc/") or norm.startswith("xc/"):
                    rewritten.append(str(resolve_layout_path(tok, root)))
                else:
                    rewritten.append(tok)
            args = rewritten
        except GateRunnerError as e:
            print("[gate-runner] %s" % e, file=sys.stderr)
            return 2
        cmd = launcher + [str(entry)] + args
        if verbose:
            print("[gate-runner] when=%s :: %s" % (t.get("when"), " ".join(cmd)), flush=True)
        if dry_run:
            continue
        rc = subprocess.call(cmd)
        if rc != 0:
            if verbose:
                print(
                    "[gate-runner] FAIL (exit=%d): %s" % (rc, entry.as_posix()),
                    file=sys.stderr,
                )
            return rc
    return 0


def _parse_cli(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile", required=True)
    p.add_argument("--stage", required=True)
    p.add_argument("--when", action="append", default=None, help="可重复；不传则跑该 stage 全部 validation.tools")
    p.add_argument(
        "--var",
        action="append",
        default=[],
        metavar="key=value",
        help="占位符变量，可重复；如 --var module=foo --var module-dir=.xflow/xc/xtemp/foo",
    )
    p.add_argument("--repo-root", default=None)
    p.add_argument("--dry-run", action="store_true", help="只打印命令，不执行")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_cli(list(sys.argv[1:] if argv is None else argv))
    variables: dict[str, str | None] = {}
    for kv in args.var:
        if "=" not in kv:
            print("[gate-runner] --var 需要 key=value 形式，收到: %s" % kv, file=sys.stderr)
            return 2
        k, v = kv.split("=", 1)
        variables[k] = v or None
    when = set(args.when) if args.when else None
    root = Path(args.repo_root).resolve() if args.repo_root else None
    try:
        return run_bundle_gates(
            args.profile, args.stage, when=when, variables=variables, root=root, dry_run=args.dry_run
        )
    except GateRunnerError as e:
        print("[gate-runner] %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
