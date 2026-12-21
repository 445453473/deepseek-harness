#!/usr/bin/env python3
# @xc.asset id: tool-sc-cards
# @purpose: 按指定范围复制需求卡并核对源文件与交付格式。
# 用法: tool-sc-cards.py inventory --source DIR --output DIR | copy --source DIR --output DIR --plan FILE | check --output DIR [--scope full|source|duty]

import argparse
import json
import sys
from pathlib import Path
import yaml

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "xc/tools/common").is_dir())
sys.path.insert(0, str(ROOT / "xc/tools/common"))
import requirement_cards as cards


def baseline_roots():
    change_path = ROOT / "xtemp/change.yaml"
    if not change_path.is_file():
        return []
    change = yaml.safe_load(change_path.read_text(encoding="utf-8-sig")) or {}
    profile = str(change.get("project_profile") or "")
    game_id = str((change.get("game_info") or {}).get("game_id") or "")
    if not profile or not game_id:
        return []
    game_file = ROOT / "xc/profiles" / profile / "games" / f"{game_id}.yaml"
    if not game_file.is_file():
        return []
    data = yaml.safe_load(game_file.read_text(encoding="utf-8-sig")) or {}
    specs = ((data.get("project_info") or {}).get("baseline_specs")) or []
    roots = []
    for item in specs:
        if not isinstance(item, dict):
            continue
        raw = str(item.get("path") or "")
        if not raw:
            continue
        path = Path(raw)
        if not path.is_absolute():
            path = ROOT / path
        if path.is_dir():
            roots.append((str(item.get("name") or path.name), path))
    return roots


def parent_card_index(roots):
    found = {}
    for name, root in roots:
        for path in cards.source_files(Path(root)):
            text = path.read_bytes().decode("utf-8-sig")
            document = cards.parse_document(text, path.as_posix())
            for card in document["cards"]:
                found.setdefault(card["id"], name)
            for row in document["config"]:
                raw = str(row["row"].get("ID") or "").strip()
                if raw:
                    found.setdefault(raw, name)
    return found


def config_item_ids(text):
    """房规表里出现过的配置编号。"""
    found = set()
    for row in cards.parse_document(text, "")["config"]:
        raw = str(row["row"].get("ID") or "").strip()
        if raw:
            found.add(raw)
        found.update(row["references"])
    return found


def missing_declared_ids(text, known_cards, declared):
    """本文档没有的编号：卡号不在各阶段卡里，配置号不在房规表里。"""
    return {ref for ref in cards.REFERENCE.findall(text)
            if ref not in known_cards and ref not in declared}


def reference_error(ref, known, parents, where, declared_items=None):
    kind = ref.split("-", 1)[0]
    if ref in known:
        return None
    if kind not in cards.ORIGINAL_SLOTS:
        if declared_items and ref in declared_items:
            return None
        if declared_items is None:
            return None
        return f"应改为按照父类实现: {where} -> {ref}（本文档未声明，沿用基类）"
    parent = parents.get(ref)
    if parent:
        return f"应改为按照父类实现: {where} -> {ref}（{parent}已有，本文档未声明）"
    return f"应改为按照父类实现: {where} -> {ref}（未找到，沿用基类）"


def rewrite_copied_parent_refs(output, parents):
    """复制结果里本文档没有的编号都换成「按照父类实现」。不改源需求。"""
    changes = []
    stages = output / "stages"
    if stages.is_dir():
        paths = sorted(p for p in stages.rglob("*.md") if p.is_file())
        texts = {path: path.read_bytes().decode("utf-8-sig") for path in paths}
        known_cards, declared = set(), set()
        for text in texts.values():
            known_cards |= {card["id"] for card in cards.parse_document(text, "")["cards"]}
            declared |= config_item_ids(text)
        for path in paths:
            text = texts[path]
            rel = path.relative_to(stages).as_posix()
            local_ids = {card["id"] for card in cards.parse_document(text, rel)["cards"]} | declared
            missing = missing_declared_ids(text, known_cards, declared)
            rewrite_ids = (set(parents) - local_ids) | missing
            hits = cards.parent_ref_hits(text, rewrite_ids)
            rewritten = cards.normalize_parent_refs(text, rewrite_ids)
            if rewritten != text:
                path.write_bytes(rewritten.encode("utf-8"))
            for line, ref in hits:
                changes.append({"path": rel, "line": line, "id": ref,
                                "parent": parents.get(ref) or "未找到",
                                "replacement": "按照父类实现"})
    report = output / "runtime" / "parent_ref_rewrites.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# 父类编号转换", ""]
    if not changes:
        lines.append("无")
    else:
        lines += ["| 文件 | 行 | 原编号 | 父库 | 现文案 |", "| --- | --- | --- | --- | --- |"]
        for row in changes:
            lines.append("| %s | %s | %s | %s | %s |" % (
                row["path"], row["line"], row["id"], row["parent"], row["replacement"]))
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return changes


def check(output, parent_roots=None, scope="full"):
    if scope not in ("full", "source", "duty"):
        raise ValueError(f"未知检查范围: {scope}")
    manifest = json.loads((output / "source_manifest.json").read_text(encoding="utf-8"))
    source = Path(manifest["source_dir"])
    errors = []
    if scope != "duty":
        errors.extend(f"源文件变化: {p}" for p in cards.verify_sources(source, manifest))
        errors.extend(f"交付文件集合变化: {p}" for p in cards.verify_copies(output, manifest))
    parents = parent_card_index(baseline_roots() if parent_roots is None else parent_roots)
    declared_items, known_cards = set(), set()
    for row in manifest["files"]:
        rel = Path(row["path"])
        src = source / rel
        if not src.is_file() or rel.suffix.lower() != ".md":
            continue
        before = src.read_bytes().decode("utf-8-sig")
        if manifest.get("selection") == "explicit-ranges" and row.get("cards"):
            try:
                before = cards.selected_text(before, row)
            except (ValueError, KeyError, TypeError):
                continue
        declared_items |= config_item_ids(before)
        known_cards |= {card["id"] for card in cards.parse_document(before, rel.as_posix())["cards"]}
    docs = []
    for row in manifest["files"]:
        rel = Path(row["path"])
        src, dst = source / rel, output / "stages" / rel
        selected = manifest.get("selection") == "explicit-ranges"
        if selected and src.is_file():
            try:
                selected_before = cards.selected_text(src.read_bytes().decode("utf-8-sig"), row)
            except (ValueError, KeyError, TypeError) as exc:
                errors.append(f"卡片范围无效: {rel.as_posix()} {exc}")
                continue
        if selected and not row.get("cards"):
            continue
        if not src.is_file() or not dst.is_file():
            errors.append(f"文件缺失: {rel.as_posix()}")
            continue
        if rel.suffix.lower() != ".md" or rel.name.lower() == "index.md":
            errors.append(f"输入清单包含非需求 Markdown: {rel.as_posix()}")
            continue
        before, after = src.read_bytes().decode("utf-8-sig"), dst.read_bytes().decode("utf-8-sig")
        if selected:
            before = selected_before
        original = cards.parse_document(before, rel.as_posix())
        local_ids = {card["id"] for card in original["cards"]} | declared_items
        rewrite_ids = (set(parents) - local_ids) | missing_declared_ids(before, known_cards, declared_items)
        if not cards.original_preserved(
                cards.normalize_parent_refs(before, rewrite_ids),
                cards.normalize_parent_refs(after, rewrite_ids)):
            errors.append(f"原文未保真: {rel.as_posix()}")
        updated = cards.parse_document(after, rel.as_posix())
        docs.append(updated)
        source_ids = [card["id"] for card in original["cards"]]
        updated_ids = [card["id"] for card in updated["cards"]]
        if source_ids != updated_ids:
            errors.append(f"交付卡 ID 或顺序变化: {rel.as_posix()}")
        if scope != "duty":
            for card in original["cards"]:
                names = [name for name, _ in card["slots"]]
                kind = card["id"].split("-", 1)[0]
                if kind not in cards.ORIGINAL_SLOTS:
                    errors.append(f"未知卡型: {rel.as_posix()}:{card['line']} {card['id']}")
                    continue
                if names != cards.expected_original_names(kind, names):
                    errors.append(f"原槽缺失或顺序错误: {rel.as_posix()}:{card['line']} {card['id']}")
        if scope != "source":
            for card in updated["cards"]:
                names = [name for name, _ in card["slots"] if name in cards.EXTENSIONS]
                tail = list(cards.DELIVERY_EXTENSIONS)
                if names == tail + [cards.CLARIFICATION]:
                    tail = names
                elif names != tail:
                    errors.append(f"分析槽缺失或顺序错误: {rel.as_posix()}:{card['line']} {card['id']}")
                original_card = next((c for c in original["cards"] if c["id"] == card["id"]), None)
                if original_card and [name for name, _ in card["slots"]] != [name for name, _ in original_card["slots"]] + tail:
                    errors.append(f"分析槽未追加在原槽之后: {rel.as_posix()}:{card['line']} {card['id']}")
            for card in updated["cards"]:
                for name in list(cards.DELIVERY_EXTENSIONS) + [cards.CLARIFICATION]:
                    if name in card["analysis_fields"] and not card["analysis_fields"][name].strip():
                        errors.append(f"分析槽内容为空: {rel.as_posix()}:{card['line']} {card['id']} {name}")
    if scope == "duty":
        return errors
    errors.extend("重复卡 ID: " + value for value in cards.duplicate_ids(docs))
    # 本文档没声明的编号换成「按照父类实现」后不再报。
    known = {card["id"] for doc in docs for card in doc["cards"]}
    for doc in docs:
        for ref in doc["references"]:
            error = reference_error(ref, known, parents, doc["path"], declared_items)
            if error:
                errors.append(error)
        for card in doc["cards"]:
            where = f"{doc['path']}:{card['line']} {card['id']}"
            for ref in card["references"]:
                error = reference_error(ref, known, parents, where, declared_items)
                if error:
                    errors.append(error)
    return errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("inventory", "copy", "check"))
    parser.add_argument("--source")
    parser.add_argument("--output")
    parser.add_argument("--module")
    parser.add_argument("--plan")
    parser.add_argument("--scope", choices=("full", "source", "duty"), default="full")
    args = parser.parse_args()
    try:
        change_path = ROOT / "xtemp/change.yaml"
        change = yaml.safe_load(change_path.read_text(encoding="utf-8-sig")) if change_path.is_file() else {}
        module = args.module or str((change.get("game_info") or {}).get("game_id") or "")
        if not args.output and not module:
            raise ValueError("缺少 --output 或 module")
        output = Path(args.output) if args.output else ROOT / "xtemp" / module / "1-spec"
        if args.action in ("inventory", "copy"):
            source = args.source or str((change.get("spec_info") or {}).get("spec_path") or "")
            if not source:
                raise ValueError("缺少需求目录")
            source_path = Path(source)
            if not source_path.is_absolute():
                source_path = ROOT / source_path
                if not source_path.is_dir():
                    source_path = ROOT / ".xflow" / source
            if args.action == "inventory":
                print(json.dumps(cards.source_inventory(source_path), ensure_ascii=False, indent=2))
                return 0
            if not args.plan:
                raise ValueError("缺少已确定的编号卡范围 --plan")
            plan = json.loads(Path(args.plan).read_text(encoding="utf-8-sig"))
            result = cards.copy_selected_source(source_path, output, plan)
            changes = rewrite_copied_parent_refs(output, parent_card_index(baseline_roots()))
            count = sum(bool(row["cards"]) for row in result["files"])
            print(f"复制完成: {count} 个文件")
            print(f"父类编号转换: {len(changes)} 处，报告 {output / 'runtime' / 'parent_ref_rewrites.md'}")
            return 0
        errors = check(output, baseline_roots(), args.scope)
    except (ValueError, OSError, KeyError, json.JSONDecodeError, yaml.YAMLError) as exc:
        print(f"失败: {exc}")
        return 1
    for error in errors:
        print(error)
    print(f"结构检查({args.scope}): {'失败' if errors else '通过'}，问题 {len(errors)} 条")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
