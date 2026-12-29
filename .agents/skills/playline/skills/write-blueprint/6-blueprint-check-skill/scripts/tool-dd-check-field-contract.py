#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""详设「字段契约」动态对账（秒级，通用，不绑玩法）。

回答两个问题，只做机械可判的部分：
  C1 字段存在性：dd 里出现的 set_/add_/mutable_ 字段名，必须在冻结协议里存在。
  C2 字段来源：同一蓝图小节里，填充字段的语句附近必须出现取值口
     （GetSvrData()-> / GetSvrCfg()-> / GetAlgorithm()-> / GetContext()-> / GetGameInterface()->）
     或可识别常量（k* / INVALID_* / MV_* / 枚举名）。
  C3 字段语义（warn）：协议字段注释要有实际含义，不能为空或与字段名同形。

判定口径只看「有没有」，不看业务对错；warn 不阻断。
退出码：0 通过（可有 warn），1 有阻断项，2 缺输入。
"""

from __future__ import annotations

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
from bootstrap import resolve_workspace_path, skill_root, workspace_root  # noqa: E402

import argparse
import re
import sys
from pathlib import Path

_COMMON = next((p / "scripts" / "common" for p in Path(__file__).resolve().parents
                if (p / "scripts" / "common").is_dir()), None)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from server import hld_proto_contract  # noqa: E402

try:
    import yaml
except ImportError:  # pragma: no cover
    print("[ERR] need PyYAML", file=sys.stderr)
    raise SystemExit(2)

FIELD_RE = re.compile(r"\b(?:set_|add_|mutable_)([a-z][a-z0-9_]*)\b")
SOURCE_RE = re.compile(
    r"Get(?:SvrData|SvrCfg|Algorithm|Context|GameInterface)\(\)|"
    r"\bFill\w+\(|\bSend\w+\(|\bSet[A-Z]\w*\(|"
    r"\bk[A-Z]\w+|INVALID_\w+|MV_\w+|kSettle\w+|\bget_[a-z_]+\b"
)
NEG_RE = re.compile(r"禁止|禁|不得|勿|别用|不要|不写|不造|不复写|不另开|不调|本只无|无此字段")
MSG_RE = re.compile(r"\bmessage\s+(\w+)\s*\{")
FIELD_DECL_RE = re.compile(r"^\s*(?:repeated\s+)?[\w.]+\s+(\w+)\s*=\s*\d+\s*;(?:\s*//\s*(.*))?$", re.M)


def _repo_root(module: Path) -> Path:
    del module
    return skill_root()


def _defaults(module: Path) -> tuple[Path | None, str]:
    root = _repo_root(module).resolve()
    change_path = workspace_root() / "run" / "change.yaml"
    if not change_path.is_file():
        return None, ""
    try:
        change = yaml.safe_load(change_path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return None, ""
    info = change.get("project_info") or {}
    game = change.get("game_info") or {}
    raw = str(info.get("server_code_root") or "").strip()
    code = Path(raw) if raw else None
    if code is not None and not code.is_absolute():
        code = resolve_workspace_path(str(code))
    return code, str(game.get("logic_series") or "").strip()


def read(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def proto_fields(proto_text: str) -> dict[str, str]:
    """返回 field -> 注释（只按消息体逐段扫，够用）。"""
    out: dict[str, str] = {}
    for m in MSG_RE.finditer(proto_text):
        start = m.end()
        depth = 1
        i = start
        while i < len(proto_text) and depth:
            if proto_text[i] == "{":
                depth += 1
            elif proto_text[i] == "}":
                depth -= 1
            i += 1
        body = proto_text[start : i - 1]
        body = re.sub(r"enum\s+\w+\s*\{[^}]*\}", "", body, flags=re.S)
        body = re.sub(r"message\s+\w+\s*\{(?:[^{}]|\{[^{}]*\})*\}", "", body, flags=re.S)
        for fm in FIELD_DECL_RE.finditer(body):
            name, comment = fm.group(1), (fm.group(2) or "").strip()
            out.setdefault(name, comment)
    return out


def chain_proto_fields(module: Path) -> dict[str, str]:
    """系列 proto 与基类 lml proto 的字段名。嵌套 message、嵌入的 RelinkSceneBase 都算。

    冻结表只列顶层字段时，dd 写 settle.fans / base.player_mah 仍能对上。
    """
    code, series = _defaults(module)
    if code is None or not series:
        return {}
    src = code / "src"
    if not src.is_dir():
        return {}
    out: dict[str, str] = {}
    for proto in src.rglob("*.proto"):
        rel = str(proto).replace("\\", "/")
        if series not in rel and proto.name != "lml_protocol.proto":
            continue
        for name, comment in proto_fields(read(proto)).items():
            out.setdefault(name, comment)
    return out


def hld_fields(text: str) -> dict[str, str]:
    fields = {}
    found = False
    for header, rows in hld_proto_contract.tables(text):
        if not {"消息", "层", "字段", "类型"}.issubset(header):
            continue
        found = True
        for row in rows:
            name = row["字段"].strip().strip("`")
            if name and name not in {"—", "-"}:
                comment = next((value for key, value in row.items() if key.startswith("含义")), "")
                fields.setdefault(name, comment)
    if not found or not fields:
        raise ValueError("协议概要缺字段字典或字段为空")
    return fields


def sections(text: str) -> list[tuple[str, str]]:
    parts = re.split(r"(?m)^###\s+", text)
    out = [("(head)", parts[0])]
    for p in parts[1:]:
        title, _, rest = p.partition("\n")
        out.append((title.strip(), rest))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--code-root", default="")
    ap.add_argument("--series", default="")
    args = ap.parse_args()

    module = Path(args.module_dir)
    design = module / "blueprint" / "server"
    hld = module / "contract" / "hld_proto.md"
    if not design.is_dir():
        print("[ERR] 缺 %s" % design, file=sys.stderr)
        return 2

    try:
        fields = hld_fields(read(hld))
    except (OSError, ValueError) as exc:
        print("[ERR] 协议概要不可读取：%s" % exc, file=sys.stderr)
        return 2
    for name, comment in chain_proto_fields(module).items():
        fields.setdefault(name, comment)
    blockers: list[str] = []
    warns: list[str] = []
    dd_files = sorted(design.glob("dd_*.md"))
    mentions = 0

    for p in dd_files:
        text = read(p)
        for title, body in sections(text):
            # 禁令句里提到的字段是"不该填"，不算填充声明
            positive = "\n".join(l for l in body.splitlines() if not NEG_RE.search(l))
            names = FIELD_RE.findall(positive)
            if not names:
                continue
            for name in sorted(set(names)):
                mentions += 1
                if (name not in fields and ("add_" + name) not in fields
                        and ("set_" + name) not in fields and ("mutable_" + name) not in fields):
                    blockers.append("%s「%s」字段 `%s` 不在冻结协议里" % (p.name, title, name))
            if not SOURCE_RE.search(positive):
                blockers.append(
                    "%s「%s」填充了字段 %s，但本节没有任何取值口（GetSvrData/GetSvrCfg/GetAlgorithm/Fill*）"
                    % (p.name, title, ",".join(sorted(set(names))))
                )

    for name, comment in sorted(fields.items()):
        if name in ("ID",):
            continue
        if not comment or comment == name or len(comment) < 3:
            warns.append("协议字段 `%s` 注释过弱（当前：%r）" % (name, comment))

    out = module / "blueprint" / "runtime" / "field_contract_check.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# 字段契约动态对账",
        "",
        "结果：%s" % ("通过" if not blockers else "失败"),
        "",
        "| 指标 | 数量 |",
        "| --- | --- |",
        "| dd_files | %d |" % len(dd_files),
        "| proto_fields | %d |" % len(fields),
        "| 字段引用 | %d |" % mentions,
        "| 阻断 | %d |" % len(blockers),
        "| 提醒 | %d |" % len(warns),
        "",
        "## 阻断",
        "",
    ]
    lines += ["- %s" % b for b in blockers] if blockers else ["- 无"]
    if warns:
        lines += ["", "## 提醒（不阻断）", ""] + ["- %s" % w for w in warns]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")

    if blockers:
        print("FAIL %d blocker(s) warn=%d report=%s" % (len(blockers), len(warns), out))
        for b in blockers[:20]:
            print("- " + b)
        return 1
    print("OK dd=%d fields=%d mentions=%d warn=%d report=%s"
          % (len(dd_files), len(fields), mentions, len(warns), out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
