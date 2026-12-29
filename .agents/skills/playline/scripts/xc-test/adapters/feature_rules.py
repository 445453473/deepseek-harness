# -*- coding: utf-8 -*-
"""Feature rule pack adapter: KB config.yaml + knowledge.md + docs -> 1-sources/feature-rules/<feature>.yaml.

分层口径：公共标准在 `_common/<feature>/rules/`，游戏层通过 `extends: _common` 继承，
只声明游戏差异。每层 = `config.yaml`（键白名单 CONFIG_KEYS）+ 可选 `knowledge.md`（节/列定义取
继承链 config 的 `knowledge`），层内两者键不得重叠。父层缺失、文档键重复、继承成环/过深全部 fail-loud。
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any

import yaml

from core import artifacts, kbmd, paths

PARSER_VERSION = "3"
CONFIG = "config.yaml"
KNOWLEDGE = "knowledge.md"
CONFIG_KEYS = frozenset({
    "schema_version", "feature", "base", "extends", "display_name", "docs", "actions", "constraints",
    "quality", "case_id", "assertion", "modes", "mode_map", "filters", "conflicts", "schema", "dsl",
    "methods", "planner", "knowledge",
})
SCHEMA = "xflow-source-feature-rules"
RULES_SCHEMA = "xflow-feature-rules"
_APPEND_KEYS = ("conflicts", "filters")
MAX_DEPTH = 8
_OWNER_SAFE = re.compile(r"[^A-Za-z0-9_.-]+")


class _UniqueKeyLoader(yaml.SafeLoader):
    """YAML 加载器：重复键直接报错（safe_load 会静默覆盖）。"""


def _construct_unique_mapping(loader: yaml.Loader, node: yaml.Node, deep: bool = False) -> dict:
    seen: set[Any] = set()
    for key_node, _value in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in seen:
            raise ValueError("规则文件重复键: %r（%s 行 %d）"
                             % (key, loader.name, key_node.start_mark.line + 1))
        seen.add(key)
    return yaml.SafeLoader.construct_mapping(loader, node, deep)


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping)


COMMON = "_common"


def _rules_path(owner: str, feature: str) -> Path:
    return paths.base_dir(owner) / feature / "rules" / CONFIG


def _typed(value: str, typ: str, where: str) -> Any:
    if typ == "list":
        return kbmd.multi(value)
    if typ == "bool":
        if value not in ("是", "否"):
            raise ValueError("%s 须为 是/否: %s" % (where, value))
        return value == "是"
    if typ == "int":
        try:
            return int(value)
        except ValueError:
            raise ValueError("%s 须为整数: %s" % (where, value)) from None
    return value.replace("\\|", "|")


def _put(out: dict[str, Any], dotted: str, value: Any) -> None:
    *heads, last = str(dotted).split(".")
    node = out
    for h in heads:
        node = node.setdefault(h, {})
    node[last] = value


def _bucket(out: dict[str, Any], dotted: str, empty: Any) -> Any:
    *heads, last = str(dotted).split(".")
    node = out
    for h in heads:
        node = node.setdefault(h, {})
    return node.setdefault(last, empty)


def _raw_rows(doc: dict[str, Any], title: str, where: str) -> list[dict[str, str]]:
    tables = doc["sections"][title]["tables"]
    if len(tables) != 1:
        raise ValueError("%s: 一节须恰一张表（现 %d 张）" % (where, len(tables)))
    return tables[0]


def knowledge_rules(path: Path, spec: dict[str, Any]) -> dict[str, Any]:
    """knowledge.md → 规则键；节/列/类型全部由 spec（继承链 config 的 `knowledge`）给出，未登记即失败。"""
    doc = kbmd.parse(path.read_text(encoding="utf-8"))
    out: dict[str, Any] = {}
    for title in doc["sections"]:
        where = "%s ## %s" % (path, title)
        sec = spec.get(title)
        if not isinstance(sec, dict):
            raise ValueError("%s: 未登记的知识节（登记到 config.yaml knowledge）" % where)
        rows = _raw_rows(doc, title, where)
        kind = str(sec.get("kind") or "")
        cols = dict(sec.get("columns") or {})
        if kind == "rows":
            _put(out, sec["path"], [{k: v.replace("\\|", "|") for k, v in r.items()} for r in rows])
            continue
        if kind == "kv":
            rec: dict[str, Any] = {}
            for r in rows:
                key, value = r.get("键", ""), r.get("值", "")
                if key not in cols:
                    raise ValueError("%s: 未登记的键 %s" % (where, key))
                if not kbmd.is_empty(value):
                    rec[cols[key][0]] = _typed(value, cols[key][1], "%s %s" % (where, key))
            _put(out, sec["path"], rec)
            continue
        key_col = sec.get("key")
        key_name, key_type = (key_col if isinstance(key_col, list) else [key_col, "str"])
        for r in rows:
            unknown = [h for h in r if h != key_name and h not in cols]
            if unknown:
                raise ValueError("%s: 未登记的列 %s" % (where, "、".join(unknown)))
            key = _typed(r.get(key_name, ""), key_type, "%s %s" % (where, key_name))
            if kind == "records":
                rec = {}
                for h, (field, typ) in cols.items():
                    if h in r and not kbmd.is_empty(r[h]):
                        rec[field] = _typed(r[h], typ, "%s %s=%s" % (where, h, key))
                bucket = _bucket(out, sec["path"], {})
                if key in bucket:
                    raise ValueError("%s: 重复键 %s" % (where, key))
                bucket[key] = rec
                continue
            if kind != "index":
                raise ValueError("%s: 未知 kind %r" % (where, kind))
            for h, col in cols.items():
                value = r.get(h, "")
                if kbmd.is_empty(value):
                    continue
                mode, typ = col.get("mode", "map"), col.get("type", "str")
                cw = "%s %s=%s" % (where, h, key)
                if mode == "map":
                    _bucket(out, col["path"], {})[key] = _typed(value, typ, cw)
                elif mode == "invert":
                    _bucket(out, col["path"], {})[_typed(value, typ, cw)] = str(key)
                elif mode == "flag":
                    if _typed(value, "bool", cw):
                        _bucket(out, col["path"], []).append(r.get(col["item"], ""))
                elif mode == "by":
                    _bucket(out, col["path"], {})[r.get(col["item"], "")] = _typed(value, typ, cw)
                else:
                    raise ValueError("%s: 未知列 mode %r" % (cw, mode))
    return out


def _disjoint(config: dict[str, Any], knowledge: dict[str, Any], where: str, prefix: str = "") -> None:
    for k, v in knowledge.items():
        if k not in config:
            continue
        if isinstance(v, dict) and isinstance(config[k], dict):
            _disjoint(config[k], v, where, "%s%s." % (prefix, k))
        else:
            raise ValueError("%s: config.yaml 与 knowledge.md 重复定义 %s%s" % (where, prefix, k))


def rules_owner(base: str, feature: str) -> str:
    """基座无该 feature 游戏层时直接用 `_common` 标准层；不换到其他游戏基座。"""
    return str(base) if _rules_path(str(base), feature).is_file() else COMMON


def _load_chain(owner: str, feature: str, seen: set[str] | None = None,
                depth: int = 0) -> list[tuple[str, Path, dict[str, Any]]]:
    """解析 extends 链，返回 [父, ..., 子]；缺失/成环/过深即失败。"""
    owner = str(owner)
    seen = set() if seen is None else seen
    if owner in seen:
        raise ValueError("feature rules extends 成环: %s" % owner)
    if depth >= MAX_DEPTH:
        raise ValueError("feature rules extends 过深（>%d 层）: %s" % (MAX_DEPTH, owner))
    seen.add(owner)
    path = _rules_path(owner, feature)
    if not path.is_file():
        raise FileNotFoundError("feature rules 缺失: %s（%s 层 %s）" % (path, feature, owner))
    with path.open(encoding="utf-8") as handle:
        doc = yaml.load(handle, Loader=_UniqueKeyLoader) or {}
    version = str(doc.get("schema_version") or "")
    if version != RULES_SCHEMA:
        raise ValueError("%s schema_version=%r，期望 %s" % (path, version, RULES_SCHEMA))
    if str(doc.get("feature") or "") != feature:
        raise ValueError("%s feature 与 %s 不一致" % (path, feature))
    unknown = sorted(set(doc) - CONFIG_KEYS)
    if unknown:
        raise ValueError("%s 未知配置键: %s（业务知识写 knowledge.md）" % (path, "、".join(map(str, unknown))))
    parent = doc.get("extends")
    chain: list[tuple[str, Path, dict[str, Any]]] = []
    if parent not in (None, "", "null"):
        chain.extend(_load_chain(str(parent), feature, seen, depth + 1))
    kpath = path.with_name(KNOWLEDGE)
    if kpath.is_file():
        spec: dict[str, Any] = {}
        for _o, _p, d in chain + [(owner, path, doc)]:
            spec.update(d.get("knowledge") or {})
        derived = knowledge_rules(kpath, spec)
        _disjoint(doc, derived, str(path.parent))
        doc = _merge(doc, derived)
    chain.append((owner, path, doc))
    return chain


def _merge(base: Any, overlay: Any, key: str = "") -> Any:
    if isinstance(base, dict) and isinstance(overlay, dict):
        out = dict(base)
        for k, v in overlay.items():
            if k in ("extends", "base"):
                continue
            out[k] = _merge(out.get(k), v, str(k))
        return out
    if isinstance(base, list) and isinstance(overlay, list):
        if key in _APPEND_KEYS:
            return list(base) + [x for x in overlay if x not in base]
        return list(overlay)
    return overlay


def _source_docs(chain: list[tuple[str, Path, dict[str, Any]]], feature: str) -> dict[str, dict[str, str]]:
    """文档物化：按层命名空间化；同一 doc key 只允许定义一次。"""
    out: dict[str, dict[str, str]] = {}
    owners: dict[str, str] = {}
    for owner, path, doc in chain:
        docs = doc.get("docs") or {}
        if not isinstance(docs, dict):
            continue
        for key, rel in docs.items():
            key = str(key)
            rel = str(rel or "")
            if not rel:
                continue
            if key in owners:
                raise ValueError("feature rules docs.%s 重复定义：%s 与 %s"
                                 % (key, owners[key], owner))
            doc_path = path.parent / rel
            if not doc_path.is_file():
                raise FileNotFoundError("%s docs.%s 缺失: %s" % (path, key, doc_path))
            layer = _OWNER_SAFE.sub("_", owner)
            # tmp KB（pytest）可能在 ROOT 外：相对 ROOT → KB_ROOT → 绝对路径
            src = doc_path.resolve()
            source_path = str(src)
            for root in (paths.ROOT, paths.KB_ROOT):
                try:
                    source_path = str(src.relative_to(Path(root).resolve()))
                    break
                except ValueError:
                    continue
            out[key] = {
                # 按 feature + 层命名空间，避免父子同名文档互相覆盖
                "path": "feature-rules/%s/%s/%s" % (feature, layer, doc_path.name),
                "source_path": source_path,
                "sha256": artifacts.sha256_file(doc_path),
            }
            owners[key] = owner
    return out


def load(base: str, feature: str, module: str | None = None) -> dict[str, Any]:
    """Load the base rule pack and materialize docs. Module deltas live in 3-req, not KB."""
    chain = _load_chain(rules_owner(base, feature), feature)
    merged: dict[str, Any] = {}
    for _owner, _path, doc in chain:
        merged = _merge(merged, doc)
    merged.pop("extends", None)
    merged.pop("knowledge", None)
    merged["base"] = str(base)
    merged["feature"] = feature
    docs = _source_docs(chain, feature)
    merged["docs"] = {k: v["path"] for k, v in docs.items()}
    return {
        "schema_version": SCHEMA,
        "module": str(module or base),
        "base": str(base),
        "feature": feature,
        "extends_chain": [owner for owner, _path, _doc in chain],
        "parser_version": PARSER_VERSION,
        "rules": merged,
        "docs": docs,
    }


def input_files(base: str, feature: str, module: str | None = None) -> list[Path]:
    """extends 链上的全部 rules/docs 都进入 inputs.lock。"""
    files: list[Path] = []
    seen: set[Path] = set()

    def add(path: Path) -> None:
        if path.is_file() and path not in seen:
            seen.add(path)
            files.append(path)

    for _owner, path, doc in _load_chain(rules_owner(base, feature), feature):
        add(path)
        add(path.with_name(KNOWLEDGE))
        for _key, rel in (doc.get("docs") or {}).items():
            add(path.parent / str(rel))
    return files


def write(module: str, doc: dict[str, Any]) -> None:
    """canonical 落盘：1-sources/feature-rules/<feature>.yaml + 分层文档副本。"""
    feature = str(doc.get("feature") or "")
    if not feature:
        raise ValueError("feature rules 缺 feature 字段，无法按 feature 落盘")
    out = paths.sources_dir(module)
    feature_dir = out / "feature-rules" / feature
    if feature_dir.exists():
        shutil.rmtree(feature_dir)
    artifacts.write_yaml(out / "feature-rules" / ("%s.yaml" % feature), doc)
    for _filename, meta in (doc.get("docs") or {}).items():
        src = paths.ROOT / str(meta.get("source_path") or "")
        if not src.is_file():
            raise FileNotFoundError("feature rules doc 缺失: %s" % src)
        dst = out / str(meta.get("path") or "")
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
