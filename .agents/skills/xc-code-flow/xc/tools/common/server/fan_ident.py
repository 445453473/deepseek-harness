# -*- coding: utf-8 -*-

# @xc.asset id: fan-ident
# @layer: tool
# @stage: -
# @profile: -
# @purpose: 番型 ident 家族配置唯一入口：按 project_profile 读知识库 base/algo/ref-fan-ident.yaml；
#           缺 profile / 缺文件 / 缺键一律抛 FanIdentConfigError（fail-closed），绝不回退麻将默认。
# @owners: sdd

"""番型 ident 家族配置 loader。

只做结构事实：读 profile 指向的知识库 yaml，返回前缀白名单与冻结表列/校验开关。
语义（哪些前缀算番型 ident）在家族 yaml，不在脚本。
"""

from __future__ import annotations

import re
import sys
from functools import lru_cache
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

_COMMON = Path(__file__).resolve().parent.parent
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

import profile_yaml  # noqa: E402

_KNOWLEDGE_SUBDIR = ("frameworks", "server")
_CONFIG_SUBDIR = ("base", "algo", "ref-fan-ident.yaml")
_DEFAULT_COLUMNS = ("番型名称", "枚举字段", "枚举值", "倍率", "落点")
_DEFAULT_MARKERS = ("①", "②", "③")


class FanIdentConfigError(RuntimeError):
    """番型 ident 家族配置缺失或非法。禁止静默回退。"""


def config_path(root: Path | None = None, profile: str = "") -> tuple[Path, str]:
    """返回 (配置文件绝对路径, 生效 profile)。缺 profile / knowledge_root 抛错。"""
    root = Path(root).resolve() if root else profile_yaml.repo_root()
    profile = profile or profile_yaml.project_profile(root)
    if not profile:
        raise FanIdentConfigError("缺 project_profile（doc/xc_spce_info.json）")
    data = profile_yaml.profile_data(root, profile)
    kb_rel = str(data.get("knowledge_root") or "").strip()
    if not kb_rel:
        raise FanIdentConfigError("profile %s 缺 common.knowledge_root" % profile)
    kb = Path(kb_rel)
    if not kb.is_absolute():
        kb = root / kb
    path = kb.joinpath(*_KNOWLEDGE_SUBDIR, profile, *_CONFIG_SUBDIR)
    return path, profile


def _normalize_prefixes(raw) -> tuple[str, ...]:
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, (list, tuple)):
        raise FanIdentConfigError("fan_ident_prefixes 必须是字符串列表")
    out: list[str] = []
    for item in raw:
        token = str(item or "").strip()
        if token and token not in out:
            out.append(token)
    if not out:
        raise FanIdentConfigError("fan_ident_prefixes 不得为空")
    return tuple(sorted(out, key=len, reverse=True))


def _normalize_columns(raw, profile: str) -> tuple[str, ...]:
    if raw is None:
        return _DEFAULT_COLUMNS
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, (list, tuple)):
        raise FanIdentConfigError("%s: fan_freeze_columns 必须是字符串列表" % profile)
    out = tuple(str(c).strip() for c in raw if str(c).strip())
    if not out:
        raise FanIdentConfigError("%s: fan_freeze_columns 不得为空" % profile)
    return out


def _normalize_markers(raw, profile: str) -> tuple[str, ...]:
    if raw is None:
        return _DEFAULT_MARKERS
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, (list, tuple)):
        raise FanIdentConfigError("%s: fan_freeze_landing_markers 必须是字符串列表" % profile)
    out = tuple(str(m).strip() for m in raw if str(m).strip())
    if not out:
        raise FanIdentConfigError("%s: fan_freeze_landing_markers 不得为空" % profile)
    return out


@lru_cache(maxsize=None)
def _load_cached(root_str: str, profile: str) -> dict:
    path, prof = config_path(Path(root_str) if root_str else None, profile)
    if not path.is_file():
        raise FanIdentConfigError(
            "缺番型 ident 家族配置：%s（profile=%s）；禁止回退麻将默认" % (path, prof)
        )
    if yaml is None:
        raise FanIdentConfigError("需要 PyYAML 才能读取番型 ident 配置")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise FanIdentConfigError("番型 ident 配置无法读取：%s: %s" % (path, exc))
    if not isinstance(data, dict) or "fan_ident_prefixes" not in data:
        raise FanIdentConfigError("%s 缺 fan_ident_prefixes" % path)
    contiguous = data.get("fan_freeze_enum_contiguous")
    return {
        "path": str(path),
        "profile": prof,
        "prefixes": _normalize_prefixes(data.get("fan_ident_prefixes")),
        "columns": _normalize_columns(data.get("fan_freeze_columns"), prof),
        "landing_markers": _normalize_markers(data.get("fan_freeze_landing_markers"), prof),
        "enum_contiguous": True if contiguous is None else bool(contiguous),
    }


def config(root=None, profile: str = "") -> dict:
    """读取当前（或指定）profile 的番型 ident 配置；缺失 fail-closed。"""
    base_root = Path(root).resolve() if root else profile_yaml.repo_root()
    return _load_cached(str(base_root), str(profile or ""))


def prefixes(root=None, profile: str = "") -> tuple[str, ...]:
    return config(root, profile)["prefixes"]


def alternation(select_prefixes=None, root=None, profile: str = "") -> str:
    """把前缀拼成正则分支（已转义，长的在前）。"""
    values = select_prefixes if select_prefixes is not None else prefixes(root, profile)
    return "|".join(re.escape(str(p)) for p in values)


def is_fan_ident(name, select_prefixes=None, root=None, profile: str = "") -> bool:
    text = str(name or "")
    values = select_prefixes if select_prefixes is not None else prefixes(root, profile)
    return any(text.startswith(p) for p in values)


def fan_stem(ident, select_prefixes=None, root=None, profile: str = "") -> str:
    text = str(ident or "")
    values = select_prefixes if select_prefixes is not None else prefixes(root, profile)
    for prefix in values:
        if text.startswith(prefix):
            return text[len(prefix):]
    return text


def clear_cache() -> None:
    """测试用：清掉按 root/profile 的缓存。"""
    _load_cached.cache_clear()


def ident_regex(right: str = r"[A-Z]\w*", flags: int = 0, root=None,
                profile: str = "", select_prefixes=None, tail: str = r"\b") -> re.Pattern:
    alt = alternation(select_prefixes, root, profile)
    return re.compile(r"\b(?:%s)%s%s" % (alt, right, tail), flags)


def heading_regex(flags: int = 0, root=None, profile: str = "",
                  select_prefixes=None) -> re.Pattern:
    alt = alternation(select_prefixes, root, profile)
    return re.compile(r"\b(?:IsFanType|%s)[A-Z][A-Za-z0-9]+\b" % alt, flags)


def star_regex(flags: int = 0, root=None, profile: str = "",
               select_prefixes=None) -> re.Pattern:
    alt = alternation(select_prefixes, root, profile)
    return re.compile(r"(?:%s)\*" % alt, flags)


def star_use_regex(flags: int = 0, root=None, profile: str = "",
                   select_prefixes=None) -> re.Pattern:
    """番型 ident `前缀*` 被当调用实参 / 反引号占位 / 标题占位时命中。"""
    alt = alternation(select_prefixes, root, profile)
    return re.compile(
        r"(?:SetFanMult|GetFanMult|AddFanType|AddFanFanRep|AddFanFanCon)\s*\(\s*(?:%s)\*"
        r"|`(?:%s)\*`"
        r"|###\s+.*(?:%s)\*" % (alt, alt, alt), flags)
