# -*- coding: utf-8 -*-

# @xc.asset id: common-asserts
# @layer: tool
# @stage: -
# @profile: -
# @purpose: 家族通用断言配置唯一入口：按 project_profile 读知识库 base/frame/ref-common-asserts.yaml；
#           缺 profile / 缺文件 / 缺断言键 / 无断言未声明一律抛 CommonAssertConfigError（fail-closed）。
# @owners: sdd

"""家族通用断言配置 loader。

只做结构事实：读 profile 指向的知识库 yaml，返回断言 / 豁免清单。
语义（断言哪些文件、什么正则、present/absent）在家族 yaml，不在脚本。

无断言必须在家族 yaml 显式写 `declared_empty: true`；缺配置绝不隐式当 N/A。
"""

from __future__ import annotations

import re
import sys
from functools import lru_cache
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover - PyYAML is a project dependency
    yaml = None

_COMMON = Path(__file__).resolve().parent.parent
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

import profile_yaml  # noqa: E402

_KNOWLEDGE_SUBDIR = ("frameworks", "server")
_CONFIG_SUBDIR = ("base", "frame", "ref-common-asserts.yaml")
_EXPECT = {"present", "absent"}


class CommonAssertConfigError(RuntimeError):
    """家族通用断言配置缺失或非法。禁止静默当 N/A。"""


def config_path(root: Path | None = None, profile: str = "") -> tuple[Path, str]:
    """返回 (配置文件绝对路径, 生效 profile)。缺 profile / knowledge_root 抛错。"""
    root = Path(root).resolve() if root else profile_yaml.repo_root()
    profile = profile or profile_yaml.project_profile(root)
    if not profile:
        raise CommonAssertConfigError("缺 project_profile（doc/xc_spce_info.json）")
    data = profile_yaml.profile_data(root, profile)
    kb_rel = str(data.get("knowledge_root") or "").strip()
    if not kb_rel:
        raise CommonAssertConfigError("profile %s 缺 common.knowledge_root" % profile)
    kb = Path(kb_rel)
    if not kb.is_absolute():
        kb = root / kb
    path = kb.joinpath(*_KNOWLEDGE_SUBDIR, profile, *_CONFIG_SUBDIR)
    return path, profile


def _asserts(raw, profile: str, path: Path) -> list[dict]:
    if raw is None:
        raise CommonAssertConfigError("%s 缺 asserts 键；无断言须显式 declared_empty: true" % path)
    if not isinstance(raw, list):
        raise CommonAssertConfigError("%s asserts 必须是列表" % path)
    out: list[dict] = []
    for idx, row in enumerate(raw, 1):
        if not isinstance(row, dict):
            raise CommonAssertConfigError("%s asserts[%d] 必须是映射" % (path, idx))
        aid = str(row.get("id") or "").strip()
        rel = str(row.get("file") or "").strip()
        pattern = str(row.get("pattern") or "")
        expect = str(row.get("expect") or "present").strip()
        if not aid or not rel or not pattern:
            raise CommonAssertConfigError("%s asserts[%d] 缺 id/file/pattern" % (path, idx))
        if expect not in _EXPECT:
            raise CommonAssertConfigError("%s %s expect 只取 present/absent" % (path, aid))
        try:
            re.compile(pattern)
        except re.error as exc:
            raise CommonAssertConfigError("%s %s pattern 非正则：%s" % (path, aid, exc))
        out.append(row)
    return out


def _waivers(raw, path: Path) -> list[dict]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise CommonAssertConfigError("%s waivers 必须是列表" % path)
    out: list[dict] = []
    for idx, row in enumerate(raw, 1):
        if not isinstance(row, dict) or not str(row.get("id") or "").strip():
            raise CommonAssertConfigError("%s waivers[%d] 必须含 id" % (path, idx))
        out.append(row)
    return out


@lru_cache(maxsize=None)
def _load_cached(root_str: str, profile: str) -> dict:
    path, prof = config_path(Path(root_str) if root_str else None, profile)
    if not path.is_file():
        raise CommonAssertConfigError(
            "缺家族通用断言配置：%s（profile=%s）；缺配置 fail-closed，"
            "无断言须显式 declared_empty: true" % (path, prof)
        )
    if yaml is None:
        raise CommonAssertConfigError("需要 PyYAML 才能读取通用断言配置")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise CommonAssertConfigError("通用断言配置无法读取：%s: %s" % (path, exc))
    if not isinstance(data, dict):
        raise CommonAssertConfigError("%s 顶层必须是映射" % path)
    declared_empty = data.get("declared_empty") is True
    asserts = _asserts(data.get("asserts"), prof, path)
    if not asserts and not declared_empty:
        raise CommonAssertConfigError(
            "%s asserts 为空但未声明 declared_empty: true（禁止隐式无断言）" % path
        )
    if asserts and declared_empty:
        raise CommonAssertConfigError("%s 同时声明 declared_empty 与断言，语义矛盾" % path)
    return {
        "path": str(path),
        "profile": prof,
        "asserts": asserts,
        "waivers": _waivers(data.get("waivers"), path),
        "declared_empty": declared_empty,
    }


def load(root=None, profile: str = "") -> dict:
    """读取当前（或指定）profile 的家族通用断言配置；缺失 fail-closed。"""
    base_root = Path(root).resolve() if root else profile_yaml.repo_root()
    return _load_cached(str(base_root), str(profile or ""))


def clear_cache() -> None:
    """测试用：清掉按 root/profile 的缓存。"""
    _load_cached.cache_clear()
