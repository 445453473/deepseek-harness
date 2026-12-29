# -*- coding: utf-8 -*-
"""自动阶段禁止自动回跑上游：命令 / 闸门 hint 的文本 lint。

只断言已约定的具体文件与关键短语；不新增流程闸门、不参与 phase gate。
判据来源：服务端自动阶段（1～4）只向下游写，上游缺口登记 blockers 并停，
回修仅在人工阶段从缺口所在阶段重新交卷。客户端侧按用户要求暂维持既有逻辑，
不在本 lint 判定范围内（client 专属 hint 与 land-source/client/** 一律排除）。
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

import yaml

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

# scripts/ → review-svr → playline → skills → playline pack
REPO_ROOT = Path(__file__).resolve().parents[4]

XC_FLOW = REPO_ROOT / "skills" / "playline" / "SKILL.md"
CODE_4 = REPO_ROOT / "skills" / "land-source" / "SKILL.md"
DESIGN_3 = REPO_ROOT / "skills" / "write-blueprint" / "SKILL.md"
GATE_4 = REPO_ROOT / "scripts" / "common" / "phase_gates" / "land-source.yaml"

AUTO_FILES = [XC_FLOW, CODE_4, DESIGN_3, GATE_4]

# 服务端“自动回跑上游”的非否定变体（回 blueprint / 回跑 contract / 补跑上一阶段 等）。
UPSTREAM_RERUN_RE = re.compile(
    r"回\s*[23]\s*-\s*(?:design|arch)"
    r"|回跑\s*[23]\s*-\s*(?:design|arch)"
    r"|重跑\s*[23]\s*-\s*(?:design|arch)"
    r"|补跑\s*[23]\s*-\s*(?:design|arch)"
    r"|回\s*(?:blueprint|contract|write-blueprint|freeze-contract|lock-brief)"
    r"|回跑\s*(?:blueprint|contract|write-blueprint|freeze-contract|lock-brief)"
    r"|重跑\s*(?:blueprint|contract|write-blueprint|freeze-contract|lock-brief)"
    r"|补跑\s*(?:blueprint|contract|write-blueprint|freeze-contract|lock-brief)"
    r"|补跑上一阶段"
)

# 否定 / 禁止 / 合规同阶段补跑的上下文标记（同一子句内即视为放行）。
NEGATION_TOKENS = (
    "禁止", "严禁", "勿",
    "不回跑", "不自动回跑", "不回头", "不回修", "不重跑", "不补跑",
    "并停", "同阶段",
)

CLAUSE_SPLIT_RE = re.compile(r"[，。；、！？\n\r]+")

_SQUASH_DROP = {"`", "*", " ", "\t", "\r", "\n", "\u3000", "\u00a0"}


def _squash(text: str) -> str:
    return "".join(ch for ch in text if ch not in _SQUASH_DROP)


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def find_upstream_reruns(text: str) -> list[str]:
    """返回文本中“未被否定 / 禁止 / 同阶段豁免”的上游回跑子句。"""
    hits: list[str] = []
    for clause in CLAUSE_SPLIT_RE.split(text or ""):
        clause = _norm_ws(clause)
        if not clause or not UPSTREAM_RERUN_RE.search(clause):
            continue
        if any(tok in clause for tok in NEGATION_TOKENS):
            continue
        hits.append(clause)
    return hits


def server_hints_from_yaml(text: str) -> str:
    """只取服务端相关 hint；跳过纯 client 的 check，避免误伤 client 话术。"""
    data = yaml.safe_load(text) or {}
    parts: list[str] = []
    for check in data.get("checks", []) or []:
        lanes = check.get("lanes")
        if lanes and all(str(x).strip() == "client" for x in lanes):
            continue
        hint = check.get("hint")
        if hint:
            parts.append(str(hint))
    return "\n".join(parts)


def server_scope_text(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in (".yaml", ".yml"):
        return server_hints_from_yaml(text)
    return text


class DetectorTests(unittest.TestCase):
    """检测器自测：正向变体拦住、否定/同阶段放行、client 行不误伤。"""

    def test_positive_variants_are_caught(self):
        for bad in [
            "自动阶段输入不足，回 blueprint 后重跑",
            "缺口回 contract 重新交卷",
            "直接补跑上一阶段",
            "发现缺口回跑 blueprint",
            "回 blueprint 补齐后重跑",
        ]:
            with self.subTest(bad=bad):
                self.assertTrue(find_upstream_reruns(bad), bad)

    def test_negative_and_same_stage_are_allowed(self):
        for ok in [
            "禁止回跑 blueprint",
            "不回跑 contract，同阶段内补跑",
            "服务端自动阶段不自动回跑 contract/blueprint",
            "同阶段补跑失败阶段，回 6-code-analyze-compile",
            "发现上游缺口只登记 blockers.md 并停",
        ]:
            with self.subTest(ok=ok):
                self.assertEqual(find_upstream_reruns(ok), [], ok)

    def test_client_hint_is_excluded(self):
        sample = (
            "checks:\n"
            "  - id: client-input\n"
            "    lanes: [client]\n"
            "    hint: 先按 client_input_check.md 回 blueprint 补客户端交卷\n"
            "  - id: input-check\n"
            "    lanes: [server]\n"
            "    hint: 输入缺口写 land-source/runtime/blockers.md 后停，不回跑 blueprint/contract\n"
        )
        scope = server_hints_from_yaml(sample)
        self.assertNotIn("回 blueprint 补客户端交卷", scope)
        self.assertEqual(find_upstream_reruns(scope), [])


class RepoFileTests(unittest.TestCase):
    def test_files_exist(self):
        for path in AUTO_FILES:
            self.assertTrue(path.is_file(), f"缺少待检文件：{path}")

    def test_no_positive_upstream_rerun_in_server_scope(self):
        for path in AUTO_FILES:
            hits = find_upstream_reruns(server_scope_text(path))
            self.assertEqual(
                hits, [], f"{path.name} 出现服务端自动回跑上游正向指引：{hits}"
            )

    def test_xc_flow_server_scope_and_client_exemption(self):
        norm = _squash(XC_FLOW.read_text(encoding="utf-8"))
        self.assertIn("服务端自动阶段", norm)
        self.assertIn("不自动回跑", norm)
        self.assertIn("登记blockers", norm)
        self.assertIn("客户端侧暂维持既有逻辑", norm)
        self.assertIn("不在本规则内", norm)

    def test_4code_input_gap_blocks_not_rerun(self):
        norm = _squash(CODE_4.read_text(encoding="utf-8"))
        self.assertIn("blockers.md", norm)
        self.assertIn("不自动回跑上游", norm)
        self.assertIn("回修blueprint/contract", norm)

    def test_3design_no_auto_rerun_2arch(self):
        self.assertIn("禁止自动回跑contract", _squash(DESIGN_3.read_text(encoding="utf-8")))

    def test_4code_gate_input_hint_registers_blockers(self):
        norm = _squash(GATE_4.read_text(encoding="utf-8"))
        self.assertIn("blockers.md", norm)
        self.assertIn("不回跑blueprint/contract", norm)
        self.assertNotIn("修输入边界", norm)


if __name__ == "__main__":
    unittest.main()
