# -*- coding: utf-8 -*-
"""SpecAdapter：1-spec 原卡交付 → Requirement / SettlementDef。

只接受 main_v5 交付：source_manifest.json（version=2）+ stages/**/*.md。
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import Any

from core import artifacts, paths, registry
from core.model import Requirement, SettlementDef

PARSER_VERSION = "3"
SCHEMA = "xflow-source-spec"
FORMULA_MARKERS = ("=", "＝", "×", "＋")
SETTLEMENT_STAGES = ("ST-008", "ST-009", "ST-012", "ST-013")
SETTLEMENT_KEYWORDS = ("结算", "赔付", "净得分")  # 另加插件 feature.yaml `settlement_keywords`
STAGE_TITLE = re.compile(r"^#\s+(ST-\d+)\s+(.+?)\s*$")
CARD_ACCEPTANCE_SLOTS = {
    "R": ("验收", "结果", "条件"),
    "T": ("结束", "步骤"),
    "N": ("读取", "加一"),
    "M": ("生效", "写入"),
    "F": ("公式", "输入"),
    "K": ("取档键", "表"),
    "P": ("入账时点", "分配顺序"),
    "V": ("出现条件", "文案格式"),
    "I": ("触发", "控件"),
    "A": ("起播", "画面"),
}

_CARDS_MODULE: Any = None


def _is_settlement(stage: str, title: str) -> bool:
    keywords = SETTLEMENT_KEYWORDS + tuple(registry.collect("settlement_keywords"))
    return stage in SETTLEMENT_STAGES or any(k in title for k in keywords)


def _formula_text(text: str) -> str:
    for line in str(text).replace("；", "\n").splitlines():
        if any(marker in line for marker in FORMULA_MARKERS):
            return line.strip()[:300]
    return ""


def _absent(reason: str = "no 1-spec for this module") -> dict[str, Any]:
    return {
        "schema_version": SCHEMA,
        "status": "absent",
        "source_format": "absent",
        "reason": reason,
        "requirements": [],
        "settlement_defs": [],
    }


def _error(reason: str) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA,
        "status": "error",
        "source_format": "error",
        "reason": reason,
        "requirements": [],
        "settlement_defs": [],
    }


def _manifest_version(path: Path) -> int:
    try:
        return int((artifacts.read_json(path) or {}).get("version") or 0)
    except (OSError, TypeError, ValueError):
        return 0


def _cards_module() -> Any:
    """延迟加载 main_v5 的公共原卡解析器。"""
    global _CARDS_MODULE
    if _CARDS_MODULE is None:
        path = paths.ROOT / "xc" / "tools" / "common" / "requirement_cards.py"
        if not path.is_file():
            raise RuntimeError("缺少原卡解析器: %s" % path)
        spec = importlib.util.spec_from_file_location("xc_requirement_cards", path)
        if spec is None or spec.loader is None:
            raise RuntimeError("无法加载原卡解析器: %s" % path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _CARDS_MODULE = module
    return _CARDS_MODULE


def _card_acceptance(card: dict[str, Any]) -> str:
    fields = card.get("original_fields") or {}
    kind = str(card.get("id") or "").split("-", 1)[0]
    for name in CARD_ACCEPTANCE_SLOTS.get(kind, ("验收", "结果")):
        value = str(fields.get(name) or "").strip()
        if value:
            return value
    return ""


def _card_change_kind(card: dict[str, Any]) -> str:
    raw = str((card.get("original_fields") or {}).get("差异") or "").strip()
    return {
        "新增": "new",
        "修改": "adjust",
        "变更": "adjust",
        "不变": "reuse",
        "复用": "reuse",
    }.get(raw, "")


def _stage_names(spec_dir: Path, documents: list[dict[str, Any]]) -> dict[str, str]:
    names: dict[str, str] = {}
    for doc in documents:
        rel = str(doc.get("path") or "")
        path = spec_dir / "stages" / rel
        if not path.is_file():
            continue
        for line in artifacts.read_text(path).splitlines():
            match = STAGE_TITLE.match(line.strip())
            if match:
                names[match.group(1)] = match.group(2)
                break
    return names


def _fallback_stage_name(doc: dict[str, Any]) -> str:
    stem = Path(str(doc.get("path") or "")).stem
    return stem.split("-", 1)[1] if "-" in stem else ""


def _parse_v5(spec_dir: Path) -> dict[str, Any]:
    documents = _cards_module().read_delivery(spec_dir)
    stage_names = _stage_names(spec_dir, documents)
    requirements: list[Requirement] = []
    settlement_defs: list[SettlementDef] = []

    for doc in documents:
        sid = str(doc.get("stage") or "")
        stage_name = stage_names.get(sid) or _fallback_stage_name(doc)
        for card in doc.get("cards") or []:
            cid = str(card.get("id") or "")
            if not cid:
                continue
            title = str(card.get("title") or "")
            requirements.append(Requirement(
                id=cid,
                stage=sid,
                name=title,
                acceptance=_card_acceptance(card),
                source="1-spec/stages/%s#L%s" % (doc.get("path") or "", card.get("line") or ""),
                stage_name=stage_name,
                change_kind=_card_change_kind(card),
            ))
            if _is_settlement(sid, title):
                fields = card.get("original_fields") or {}
                text = " ".join(str(fields.get(k) or "") for k in
                                ("公式", "输入", "入账时点", "分配顺序", "例子"))
                source_text = "\n".join(
                    "%s: %s" % (key, value) for key, value in fields.items()
                    if str(value or "").strip())
                settlement_defs.append(SettlementDef(
                    id="SET-%s" % cid,
                    stage=sid,
                    name=title or "结算公式",
                    formula_text=_formula_text(text) or title or "未提供公式",
                    source_text=source_text,
                    source_cards=[cid],
                    normalization="review_required",
                ))

    return {
        "schema_version": SCHEMA,
        "status": "ok",
        "source_format": "cards-v5",
        "requirements": [r.__dict__ for r in requirements],
        "settlement_defs": [s.__dict__ for s in settlement_defs],
    }


def parse(module: str) -> dict[str, Any]:
    spec_dir = paths.module_dir(module) / "1-spec"
    manifest_path = spec_dir / "source_manifest.json"
    if not manifest_path.is_file():
        return _absent()
    if _manifest_version(manifest_path) != 2:
        return _error("source_manifest.json 不是 v5 交付（version=2）")
    try:
        return _parse_v5(spec_dir)
    except (OSError, TypeError, ValueError, KeyError) as exc:
        return _error("v5 需求交付解析失败: %s" % exc)


def to_model(doc: dict[str, Any]) -> tuple[list[Requirement], list[SettlementDef]]:
    if doc.get("status") != "ok":
        return [], []
    requirements = [Requirement(**r) for r in doc.get("requirements") or []]
    settlement_defs = [SettlementDef(**s) for s in doc.get("settlement_defs") or []]
    return requirements, settlement_defs


def input_files(module: str) -> list[Path]:
    spec_dir = paths.module_dir(module) / "1-spec"
    manifest = spec_dir / "source_manifest.json"
    if not manifest.is_file() or _manifest_version(manifest) != 2:
        return []
    files = [manifest]
    stages = spec_dir / "stages"
    if stages.is_dir():
        files.extend(sorted(stages.rglob("*.md")))
    return [f for f in files if f.is_file()]
