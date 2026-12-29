#!/usr/bin/env python3
# @xc.asset governance-svr
# @purpose 知识库语义过期检测（RC 唯一 / 声明源码路径存活 / 抽检符号存活）
"""知识库语义过期检测。

用法：
  py -3 tool-gr-check-kb-staleness.py --kb <kb_root> --src <src_root> [--json]

机械可靠项（默认报，不阻断）：
  1. RC 唯一：同一 `一类：RC-*` 只能在一份卡出现。
  2. 路径存活：卡里相对 src 的源码路径必须在仓库里存在。
  3. 符号存活（近似）：卡里被点名的 `XxxStep` 类必须在 src 里出现。
  4. X 锚调用存活：含「仍调用」的行里点名的 `Xxx(` 必须在 src 出现。
  5. 号段近似：卡里点名的冻结枚举 ident（`kGftid*` / `kGameState*` 等）必须在 src 出现。

号段数值一致（XYID / 番 id 号段区间对源码 define）为后续项，脚本暂不判。
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

RC_DEF_RE = re.compile(r"一类：`?(RC-[A-Z0-9-]+)`?")
PATH_RE = re.compile(
    r"`((?:\w+_frame|game_[a-z0-9_]+)/[A-Za-z0-9_./-]+\.(?:h|cpp|proto))`"
)
STEP_RE = re.compile(r"`([A-Z][A-Za-z0-9]*Step)`")


def load_cards(kb: Path) -> list[Path]:
    base = kb / "base"
    if not base.is_dir():
        return []
    return sorted(base.rglob("*.md"))


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def duplicate_rc(cards: list[Path]) -> dict[str, list[str]]:
    seen: dict[str, list[str]] = {}
    for path in cards:
        for rc in RC_DEF_RE.findall(_text(path)):
            seen.setdefault(rc, []).append(path.name)
    return {rc: files for rc, files in seen.items() if len(files) > 1}


def missing_paths(cards: list[Path], src: Path) -> list[dict[str, str]]:
    miss: list[dict[str, str]] = []
    for path in cards:
        for rel in sorted(set(PATH_RE.findall(_text(path)))):
            if "..." in rel:
                continue
            if not (src / rel).exists():
                miss.append({"card": path.name, "path": rel})
    return miss


def _src_text(src: Path) -> str:
    parts: list[str] = []
    if not src.is_dir():
        return ""
    for path in src.rglob("*"):
        if path.suffix in {".h", ".hpp", ".cpp", ".cc", ".proto"}:
            parts.append(path.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(parts)


def missing_symbols(cards: list[Path], src: Path) -> list[dict[str, str]]:
    miss: list[dict[str, str]] = []
    text = _src_text(src)
    if not text:
        return miss
    for path in cards:
        for line in _text(path).splitlines():
            if any(tag in line for tag in ("≠", "→", "别名", "示例", "举例")):
                continue
            for ident in set(STEP_RE.findall(line)):
                if "Xxx" in ident:
                    continue
                if not re.search(r"\b%s\b" % re.escape(ident), text):
                    miss.append({"card": path.name, "symbol": ident})
    return miss


_CALL_IDENT_RE = re.compile(r"`([A-Za-z_][A-Za-z0-9_]*)\(")
ENUM_IDENT_RE = re.compile(
    r"`((?:kGftid|kFT|kGameExState|kEt|kGameState|kSettleItem|kLT|kPowerId|kMahState|kGameMode|kTplimt|kMS|kAF)[A-Za-z0-9_]*)`"
)


def missing_anchor_calls(cards: list[Path], src: Path) -> list[dict[str, str]]:
    """X 锚（§7.3）：含「仍调用」的行里点名的 `Xxx(` 必须在 src 出现。"""
    miss: list[dict[str, str]] = []
    text = _src_text(src)
    if not text:
        return miss
    for path in cards:
        for line in _text(path).splitlines():
            if "仍调用" not in line:
                continue
            for ident in set(_CALL_IDENT_RE.findall(line)):
                if not re.search(r"\b%s\b" % re.escape(ident), text):
                    miss.append({"card": path.name, "symbol": ident})
    return miss


_BARE_PREFIXES = frozenset(
    {
        "kGameExState",
        "kGftid",
        "kFT",
        "kSettleItem",
        "kLT",
        "kPowerId",
        "kMS",
        "kAF",
        "kGameState",
        "kMahState",
        "kGameMode",
        "kTplimt",
        "kEt",
    }
)


def missing_enum_idents(cards: list[Path], src: Path) -> list[dict[str, str]]:
    """号段近似（§7.3）：卡里点名的冻结枚举 ident（`kGftid*` / `kGameState*` 等）须在 src 出现。

    跳过负例拼写行（含 `≠`）与裸前缀（`kGameExState` 这类）。
    """
    miss: list[dict[str, str]] = []
    text = _src_text(src)
    if not text:
        return miss
    for path in cards:
        for line in _text(path).splitlines():
            if any(tag in line for tag in ("≠", "→", "别名", "示例", "举例")):
                continue
            for ident in set(ENUM_IDENT_RE.findall(line)):
                if "Xxx" in ident or ident in _BARE_PREFIXES:
                    continue
                if not re.search(r"\b%s\b" % re.escape(ident), text):
                    miss.append({"card": path.name, "symbol": ident})
    return miss


def run(kb: Path, src: Path) -> dict[str, object]:
    cards = load_cards(kb)
    return {
        "cards": len(cards),
        "duplicate_rc": duplicate_rc(cards),
        "missing_paths": missing_paths(cards, src),
        "missing_symbols": missing_symbols(cards, src),
        "missing_anchor_calls": missing_anchor_calls(cards, src),
        "missing_enum_idents": missing_enum_idents(cards, src),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kb", required=True)
    ap.add_argument("--src", required=True)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    result = run(Path(args.kb), Path(args.src))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("cards: %d" % result["cards"])
        for rc, files in result["duplicate_rc"].items():
            print("RC 重复: %s -> %s" % (rc, ", ".join(files)))
        for item in result["missing_paths"]:
            print("路径缺失: %s : %s" % (item["card"], item["path"]))
        for item in result["missing_symbols"]:
            print("符号缺失: %s : %s" % (item["card"], item["symbol"]))
        for item in result["missing_anchor_calls"]:
            print("锚调用缺失: %s : %s" % (item["card"], item["symbol"]))
        for item in result["missing_enum_idents"]:
            print("枚举缺失: %s : %s" % (item["card"], item["symbol"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
