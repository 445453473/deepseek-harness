#!/usr/bin/env python3
"""结算消息结构重叠检查。

只做结构事实：发现同义字段组重叠，并读取契约声明决定严重度。
- 家族口径：知识库 `base/protocol/ref-protocol-render.yaml` 的 `settle_shape`
  （按 project_profile 解析，与 step-chain / validate 同口径）：
    overlap_message_patterns: [正则...]        # 命中的结算消息名
    overlap_groups: [{label, flat: [...], nested?: [...]}]
  `settle_shape.enabled: false` 表示该族显式无此检查（跳过，非静默）。
  缺 profile / 缺文件 / 缺 settle_shape 键一律 fail-closed，禁止回退麻将。
- 本模块契约 `contract/runtime/settle_shape.yaml`：
    settle_shape: nested | compat | unknown
    allow_flat: [字段名...]        # compat 时允许保留的平铺字段
  `--gate` 仅在 nested 且出现未允许的平铺时报错；默认 unknown 只提示。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml

_DA_COMMON_DIR = next(
    (p / "scripts" / "common" for p in Path(__file__).resolve().parents
     if (p / "scripts" / "common").is_dir()),
    None,
)
if _DA_COMMON_DIR and str(_DA_COMMON_DIR) not in sys.path:
    sys.path.insert(0, str(_DA_COMMON_DIR))
from profile_yaml import repo_root as _py_repo_root, project_profile as _py_project_profile  # noqa: E402

MSG_RE = re.compile(r"message\s+(\w+)\s*\{")
FIELD_RE = re.compile(r"^\s*(?:repeated\s+)?[\w.]+\s+(\w+)\s*=\s*\d+\s*;", re.M)


def _messages(text: str) -> dict[str, str]:
    out = {}
    for m in MSG_RE.finditer(text):
        depth, i = 1, m.end()
        while i < len(text) and depth:
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
            i += 1
        out[m.group(1)] = text[m.end():i - 1]
    return out


def _load_contract(module_dir: Path) -> tuple[str, set[str]]:
    path = module_dir / "runtime" / "settle_shape.yaml"
    if not path.is_file():
        return "unknown", set()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    shape = str(data.get("settle_shape") or "unknown")
    allow = {str(x) for x in (data.get("allow_flat") or [])}
    return shape, allow


def _policy_path(repo: Path, profile: str) -> Path:
    from pack import knowledge_root

    return knowledge_root(profile) / "frameworks" / "server" / "base/protocol/ref-protocol-render.yaml"


def _load_family(repo: Path, profile: str) -> tuple[dict | None, list[str]]:
    """返回 settle_shape 块；缺 profile/文件/键 fail-closed。enabled:false 由调用方识别。"""
    if not profile:
        return None, ["缺 project_profile（xc_spce_info.json 或 --profile），"
                      "无法定位家族 ref-protocol-render.yaml（fail-closed）"]
    path = _policy_path(repo, profile)
    if not path.is_file():
        return None, ["缺家族知识库文件：%s（fail-closed）" % path]
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError, UnicodeError) as exc:
        return None, ["家族知识库解析失败：%s（%s，fail-closed）" % (path, exc)]
    if not isinstance(data, dict):
        return None, ["家族知识库格式非法（应为映射）：%s" % path]
    if "settle_shape" not in data:
        return None, ["缺家族 settle_shape 配置（%s）；禁止回退麻将默认，"
                      "请在家族 ref-protocol-render.yaml 声明（无此能力用 enabled: false）" % path]
    cfg = data.get("settle_shape")
    if cfg is None or not isinstance(cfg, dict):
        return None, ["家族 settle_shape 必须是映射或 {enabled: false}：%s" % path]
    return cfg, []


def _match_any(patterns, text: str) -> bool:
    """逐条 compile 后 search，兼容模式串自带 (?i) 等内联标志。"""
    for p in (patterns or []):
        p = str(p)
        if not p:
            continue
        try:
            if re.search(p, text):
                return True
        except re.error:
            continue
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--gate", action="store_true")
    ap.add_argument("--repo-root", default="", help="仓库根覆盖（排障/契约测试）；默认取脚本所在仓库")
    ap.add_argument("--profile", default="", help="家族 profile 覆盖（排障/契约测试）；默认读 xc_spce_info.json")
    args = ap.parse_args()
    module = Path(args.module_dir)
    module = module if module.name == "contract" else module / "contract"
    report = module / "runtime" / "settle_shape_check.md"
    report.parent.mkdir(parents=True, exist_ok=True)

    repo = Path(args.repo_root).resolve() if args.repo_root else _py_repo_root()
    profile = args.profile.strip() or (_py_project_profile(repo) or "").strip()
    cfg, cfg_errors = _load_family(repo, profile)
    if cfg_errors:
        _write_report(report, "", [], cfg_errors, enabled=None)
        print("FAIL settle-shape config errors=%d report=%s" % (len(cfg_errors), report))
        for e in cfg_errors:
            print("- %s" % e)
        return 1
    if cfg.get("enabled") is False:
        _write_report(report, "enabled: false", [], [], enabled=False)
        print("OK settle-shape skipped (family declares not applicable) report=%s" % report)
        return 0

    name_patterns = [str(p) for p in (cfg.get("overlap_message_patterns") or []) if str(p)]
    groups = cfg.get("overlap_groups") or []
    if not name_patterns or not isinstance(groups, list) or not groups:
        errs = ["家族 settle_shape 缺 overlap_message_patterns 或 overlap_groups（fail-closed）"]
        _write_report(report, "invalid", [], errs, enabled=None)
        print("FAIL settle-shape config errors=%d report=%s" % (len(errs), report))
        for e in errs:
            print("- %s" % e)
        return 1

    proto_dir = module / "protocol"
    shape, allow_flat = _load_contract(module)
    rows: list[dict] = []
    for p in sorted(proto_dir.glob("*.proto")):
        text = p.read_text(encoding="utf-8", errors="replace")
        for name, body in _messages(text).items():
            if not _match_any(name_patterns, name):
                continue
            fields = set(FIELD_RE.findall(body))
            for group in groups:
                label = str(group.get("label") or "")
                flat = {str(x) for x in (group.get("flat") or [])}
                present = sorted(fields & flat)
                if len(present) <= 1:
                    continue
                nested = group.get("nested")
                nested_also = bool(fields & {str(x) for x in nested}) if nested is not None else None
                unexpected = [f for f in present if f not in allow_flat]
                if nested is not None and shape == "nested" and unexpected:
                    level = "ERROR"
                else:
                    level = "WARN"
                rows.append({"file": p.name, "label": label, "fields": present,
                             "nested": nested_also, "level": level})
    errors = [r for r in rows if r["level"] == "ERROR"]
    _write_report(report, shape, rows, [], enabled=True)
    if errors and args.gate:
        print("FAIL settle-shape errors=%d report=%s" % (len(errors), report))
        return 1
    print("OK settle-shape rows=%d errors=%d report=%s" % (len(rows), len(errors), report))
    return 0


def _write_report(report: Path, shape: str, rows: list[dict], errors: list[str],
                  enabled: bool | None) -> None:
    if enabled is False:
        lines = ["# 结算消息结构重叠检查", "",
                 "- 家族声明：`settle_shape.enabled: false`（本族无此检查，显式跳过）", "",
                 "- 结论：跳过"]
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return
    lines = [
        "# 结算消息结构重叠检查",
        "",
        "- 契约：`settle_shape=%s`" % (shape or "—"),
        "- 结论：%s" % ("配置失败" if errors else ("提示" if rows else "通过")),
        "",
    ]
    if errors:
        lines += ["## 配置错误", ""]
        lines += ["- %s" % e for e in errors]
        lines.append("")
    lines += [
        "| 文件 | 语义组 | 重叠字段 | 同时有嵌套 | 级别 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        lines.append("| %s | %s | %s | %s | %s |" % (
            r["file"], r["label"], ",".join(r["fields"]),
            "是" if r["nested"] else ("否" if r["nested"] is False else "—"), r["level"]))
    if not rows:
        lines.append("| — | — | — | — | — |")
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
