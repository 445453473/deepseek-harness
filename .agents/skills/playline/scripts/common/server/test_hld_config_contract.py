import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import hld_config_contract


HEADER = ("| 原卡 ID | JSON 字段名 | 类型 | 合法取值 | 默认 | 说明 | 配置来源 | 作用域 | 配置类别 | key 来源 | key 依据 | 代码字段 |\n"
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n")
TAIL = ("\n| 名称 | 原卡 ID | 配置来源 | 排除原因 |\n| --- | --- | --- | --- |\n"
        "| 旧项 | R-X-01 | 代码:旧 | 沿用 |\n"
        "\n| 项 | 内容 |\n| --- | --- |\n| 未传兜底 | 原值 |\n")


def test_parse_sources_default_and_exclusions():
    text = HEADER + ("| R-X-01 | enabled | bool | 0=关 / 1=开 | false | 开关 | 子/阶段.md:表3:行5:开关:本局；代码:位置 | both | 规则 | code | Game::SetX | enabled |\n") + TAIL
    data = hld_config_contract.parse(text)
    assert data["items"][0]["source_rows"][0]["line"] == 5
    assert data["items"][0]["baseline_evidence"] == "代码:位置"
    assert data["items"][0]["default"] is False
    assert data["items"][0]["key_ref"] == "Game::SetX"
    assert data["excluded"][0]["reason"] == "沿用"
    assert data["self_check"]["未传兜底"] == "原值"


def test_disposition_exclude_is_not_a_frozen_key():
    header = ("| 原卡 ID | JSON 字段名 | 类型 | 合法取值 | 默认 | 说明 | 配置来源 | 作用域 | 配置类别 | key 来源 | key 依据 | 代码字段 | 处置 |\n"
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n")
    text = header + (
        "| K-ROOM-01 | player_count | int32 | 2 / 4 | 4 | 人数 | 平台受理 | both | 数值 | code | player_count | player_count | 排除 |\n"
        "| F-SCORE-01 | base_score | int64 | 1 | 1 | 底分 | 复用（BaseConfig::SetBaseScore） | both | 数值 | code | SetBaseScore | base_score | 复用基类 |\n"
        "| K-ROOM-01 | que_yi_men | bool | true / false | false | 缺一门 | 差异（新增） | both | 开关 | pinyin | 缺一门 | que_yi_men | 新增 |\n"
    ) + TAIL
    data = hld_config_contract.parse(text)
    assert [item["key"] for item in data["items"]] == ["base_score", "que_yi_men"]


def test_atoms_split_ideographic_comma_and_backticks():
    text = HEADER + (
        "| `K-ROOM-01`、`K-FAN-01` | enabled | bool | 0=关 / 1=开 | false | 开关 | 基线 | both | 规则 | code | Game::SetX | enabled |\n"
    ) + TAIL
    data = hld_config_contract.parse(text)
    assert data["items"][0]["atoms"] == ["K-ROOM-01", "K-FAN-01"]


def test_missing_or_malformed_tables_fail():
    with pytest.raises(ValueError):
        hld_config_contract.parse("# 缺表")
    with pytest.raises(ValueError):
        hld_config_contract.parse(HEADER + "| 行列数错误 |\n" + TAIL)
    with pytest.raises(ValueError):
        hld_config_contract.parse(HEADER + "| — | — | bool | — | false | X | 基线 | both | — | code | X | X |\n" + TAIL)
