# -*- coding: utf-8 -*-
# @xc.asset id: requirement-cards
# @purpose: 解析结构化需求原文及其位置，不裁定业务语义。

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

CARD = re.compile(r"^####\s+([A-Z][A-Z0-9]*-[A-Z0-9]+(?:-[A-Z0-9]+)*-\d+)\s+(.+?)\s*$")
REFERENCE = re.compile(r"(?<![A-Z0-9-])([A-Z][A-Z0-9]*-[A-Z0-9]+(?:-[A-Z0-9]+)*-\d+)(?![A-Z0-9-])")
STAGE = re.compile(r"^#\s+(ST-\d+)\s+(.+?)\s*$")
SLOT = re.compile(r"^-\s+\*\*([^*]+)\*\*\s*[：:]")
EXTENSIONS = ("来源依据", "基线与差异分析", "职责域", "服务端职责", "客户端职责", "协作边界", "状态与恢复", "待确认", "澄清")
DELIVERY_EXTENSIONS = ("服务端职责", "客户端职责", "协作边界", "状态与恢复")
CLARIFICATION = "澄清"
ORIGINAL_SLOTS = {
    "R": ("触发", "条件", "否则", "结果", "验收"),
    "T": ("起点", "步骤", "中断", "结束"),
    "N": ("键", "初值", "加一", "重置", "读取"),
    "M": ("键", "写入", "生效", "清除", "小局开始"),
    "F": ("输入", "公式", "不计入", "例子"),
    "K": ("取档键", "表", "表里没有的档", "多档同时"),
    "P": ("入账时点", "分配顺序", "一笔怎么分", "余额用尽", "展示用哪一份数", "例子"),
    "V": ("挂", "出现条件", "位置", "文案格式", "不出现", "保持到"),
    "I": ("挂", "触发", "控件", "允许", "禁止", "同次其余操作", "反馈文案"),
    "A": ("挂", "起播", "位置", "画面", "顺序", "结束", "播完进入"),
}
FGUI_SLOT = "FGUI交付"
FGUI_KINDS = ("V", "I", "A")
ACCEPTANCE_SLOT = "验收"
ACCEPTANCE_KINDS = ("T", "K")


def expected_original_names(kind: str, names: list[str]) -> list[str]:
    expected = list(ORIGINAL_SLOTS[kind])
    if names[:2] == ["差异", "基座"]:
        expected = ["差异", "基座"] + expected
    if kind in FGUI_KINDS and names[-1:] == [FGUI_SLOT]:
        expected = expected + [FGUI_SLOT]
    if kind in ACCEPTANCE_KINDS and names[-1:] == [ACCEPTANCE_SLOT]:
        expected = expected + [ACCEPTANCE_SLOT]
    return expected


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _config_fingerprint(row: dict) -> str:
    text = json.dumps([row["table_title"], row["row"]], ensure_ascii=False, sort_keys=True)
    return _hash(text.encode("utf-8"))


def _cells(line: str) -> list[str]:
    return [v.strip() for v in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def source_files(source: Path) -> list[Path]:
    return sorted(p for p in source.rglob("*") if p.is_file() and p.suffix.lower() == ".md" and p.name.lower() != "index.md")


def parse_document(text: str, path: str) -> dict:
    lines = text.splitlines(keepends=True)
    headers = []
    fence = None
    for i, line in enumerate(lines):
        marker = re.match(r"^\s*(`{3,}|~{3,})", line)
        if marker:
            token = marker.group(1)
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
            continue
        if fence is None and (match := CARD.match(line.strip())):
            headers.append((i, match))
    result = {"path": path, "stage": None, "cards": [], "config": [], "config_analysis": [], "references": []}
    for line in lines:
        match = STAGE.match(line.strip())
        if match:
            result["stage"] = match.group(1)
            break
    for n, (i, match) in enumerate(headers):
        end = headers[n + 1][0] if n + 1 < len(headers) else len(lines)
        boundary_fence = None
        for k in range(i + 1, end):
            marker = re.match(r"^\s*(`{3,}|~{3,})", lines[k])
            if marker:
                token = marker.group(1)
                if boundary_fence is None:
                    boundary_fence = token
                elif token[0] == boundary_fence[0] and len(token) >= len(boundary_fence):
                    boundary_fence = None
                continue
            if boundary_fence:
                continue
            if re.match(r"^#{1,4}\s+", lines[k]):
                end = k
                break
        content = "".join(lines[i:end])
        slots = []
        card_fence = None
        for offset, line in enumerate(lines[i:end]):
            marker = re.match(r"^\s*(`{3,}|~{3,})", line)
            if marker:
                token = marker.group(1)
                if card_fence is None:
                    card_fence = token
                elif token[0] == card_fence[0] and len(token) >= len(card_fence):
                    card_fence = None
                continue
            if card_fence is None and not line[:1].isspace() and (slot_match := SLOT.match(line.strip())):
                slots.append((slot_match.group(1), i + offset + 1))
        refs = sorted(set(REFERENCE.findall("".join(lines[i + 1:end]))))
        original_fields, analysis_fields = {}, {}
        for pos, (name, line_no) in enumerate(slots):
            start = line_no - 1
            stop = slots[pos + 1][1] - 1 if pos + 1 < len(slots) else end
            match_slot = SLOT.match(lines[start].strip())
            first = lines[start].strip()[match_slot.end():].strip()
            value = "\n".join([first, *[line.rstrip("\r\n") for line in lines[start + 1:stop]]]).strip()
            (analysis_fields if name in EXTENSIONS else original_fields)[name] = value
        result["cards"].append({"id": match.group(1), "title": match.group(2), "path": path, "stage": result["stage"], "line": i + 1, "original": content, "slots": slots, "original_fields": original_fields, "analysis_fields": analysis_fields, "references": refs})
    # 只识别显式配置表，不把卡内验收表当配置。
    heading = ""
    fence = None
    for i in range(len(lines) - 1):
        marker = re.match(r"^\s*(`{3,}|~{3,})", lines[i])
        if marker:
            token = marker.group(1)
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
            continue
        if fence:
            continue
        if (heading_match := re.match(r"^#{1,6}\s+(.+?)\s*$", lines[i].strip())):
            heading = heading_match.group(1)
        header = _cells(lines[i]) if lines[i].lstrip().startswith("|") else []
        if not {"项", "作用域", "何时生效"}.issubset(header):
            continue
        if not re.match(r"^\s*\|[\s:|\-]+\|\s*$", lines[i + 1]):
            continue
        j = i + 2
        while j < len(lines) and lines[j].lstrip().startswith("|"):
            values = _cells(lines[j])
            if len(values) == len(header):
                row = dict(zip(header, values))
                result["config"].append({"path": path, "table_line": i + 1, "table_title": heading, "line": j + 1, "item": row["项"], "scope": row["作用域"], "row": row, "references": sorted(set(REFERENCE.findall(lines[j])))})
            j += 1
    marker = re.search(r"(?m)^(?:#{1,6}\s+)?配置分析\s*$", text)
    if marker:
        content = text[marker.end():]
        blocks = list(re.finditer(r"(?m)^####\s+配置[：:]\s*(.+?)\s*$", content))
        for pos, block in enumerate(blocks):
            end = blocks[pos + 1].start() if pos + 1 < len(blocks) else len(content)
            section = content[block.end():end].splitlines()
            fields = {}
            current = None
            for line in section:
                if re.match(r"^#{1,4}\s+", line.strip()):
                    break
                slot = SLOT.match(line.strip())
                if slot:
                    current = slot.group(1)
                    fields[current] = line.strip()[slot.end():].strip()
                elif current and (line.startswith(" ") or line.startswith("\t")):
                    fields[current] += "\n" + line.rstrip()
            try:
                source = fields.pop("来源文件").replace("\\", "/")
                table_line = int(fields.pop("原表行"))
                line = int(fields.pop("原行"))
                scope = fields.pop("作用域")
                if not source or not scope or table_line < 1 or line < 1:
                    raise ValueError
            except (KeyError, ValueError) as exc:
                raise ValueError(f"配置分析来源定位无效: {path} {block.group(1)}") from exc
            result["config_analysis"].append({
                "path": source, "table_line": table_line, "line": line,
                "item": block.group(1), "scope": scope,
                "analysis_line": text.count("\n", 0, marker.end() + block.start()) + 1,
                "analysis_fields": fields,
            })
    return result


def duplicate_ids(documents: list[dict]) -> list[str]:
    seen, duplicates = set(), set()
    for document in documents:
        for card in document["cards"]:
            (duplicates if card["id"] in seen else seen).add(card["id"])
    return sorted(duplicates)


def read_library(root: Path) -> list[dict]:
    if not root.is_dir():
        raise ValueError(f"需求目录不存在: {root}")
    documents = [parse_document(path.read_bytes().decode("utf-8-sig"), path.relative_to(root).as_posix())
                 for path in sorted(root.rglob("*.md")) if path.is_file() and path.name.lower() != "index.md"]
    duplicates = duplicate_ids(documents)
    if duplicates:
        raise ValueError("重复卡 ID: " + ", ".join(duplicates))
    return documents


def read_delivery(spec_dir: Path) -> list[dict]:
    """只读取需求分析交付与其清单，不读取原需求目录。"""
    manifest = json.loads((spec_dir / "source_manifest.json").read_text(encoding="utf-8-sig"))
    if not isinstance(manifest, dict) or manifest.get("version") != 2:
        raise ValueError("需求清单版本不是 2")
    files = manifest.get("files")
    if not isinstance(files, list) or not files or any(not isinstance(row, dict) or not row.get("path") for row in files):
        raise ValueError("需求清单缺少文件")
    if verify_copies(spec_dir, manifest):
        raise ValueError("需求交付文件集合变化")
    documents = read_library(spec_dir / "stages")
    declared = {row["path"]: row for row in files}
    for doc in documents:
        row = declared[doc["path"]]
        if manifest.get("selection") == "explicit-ranges":
            expected = [item.get("id") for item in row.get("cards", [])]
            if [card["id"] for card in doc["cards"]] != expected:
                raise ValueError(f"交付卡片与清单不一致: {doc['path']}")
            # 旧选区契约只交付编号卡，不能把未选入的表当作来源。
            doc["config"] = []
            doc["config_analysis"] = []
        elif "config" in row:
            original = row["config"]
            actual = doc["config"]
            if len(original) != len(actual) or any(
                old.get("sha256") != _config_fingerprint(current)
                for old, current in zip(original, actual)
            ):
                raise ValueError(f"交付配置原行变化: {doc['path']}")
            for old, current in zip(original, actual):
                current["delivery_line"] = current["line"]
                current["delivery_table_line"] = current["table_line"]
                current["line"] = old["line"]
                current["table_line"] = old["table_line"]
    return documents


def find_card(libraries: list[list[dict]], card_id: str) -> dict | None:
    for documents in libraries:
        for document in documents:
            for card in document["cards"]:
                if card["id"] == card_id:
                    return card
    return None


def find_config(documents: list[dict], path: str, table_line: int,
                item: str, scope: str, line: int | None = None) -> dict | None:
    matches = [row for doc in documents for row in doc["config"]
               if row["path"] == path.replace("\\", "/") and row["table_line"] == table_line
               and row["item"] == item and row["scope"] == scope
               and (line is None or row["line"] == line)]
    if len(matches) > 1:
        raise ValueError("配置来源定位歧义，必须提供原行位置")
    return matches[0] if matches else None


def duplicate_config_locations(rows: list[dict]) -> list[tuple]:
    seen, duplicates = set(), set()
    for row in rows:
        key = (row["path"], row["table_line"], row["item"], row["scope"])
        (duplicates if key in seen else seen).add(key)
    return sorted(duplicates)


def _parent_ref_pattern(parent_ids: set[str]) -> re.Pattern[str] | None:
    if not parent_ids:
        return None
    ids = "|".join(re.escape(item) for item in sorted(parent_ids, key=len, reverse=True))
    return re.compile(r"(?<![A-Z0-9-])(?:见[ \t]*)?`?(%s)`?(?![A-Z0-9-])" % ids)


def parent_ref_hits(text: str, parent_ids: set[str]) -> list[tuple[int, str]]:
    """返回被替换编号的 (行号, 编号)。"""
    pattern = _parent_ref_pattern(parent_ids)
    if not text or pattern is None:
        return []
    return [(text.count("\n", 0, match.start()) + 1, match.group(1)) for match in pattern.finditer(text)]


def normalize_parent_refs(text: str, parent_ids: set[str]) -> str:
    """父库已有、本文档未声明的编号，允许写成「按照父类实现」。"""
    pattern = _parent_ref_pattern(parent_ids)
    if not text or pattern is None:
        return text
    return pattern.sub("按照父类实现", text)


def original_preserved(original: str, extended: str) -> bool:
    # 在原文逐行保留的前提下，仅允许插入原卡分析槽。
    source = original.splitlines(keepends=True)
    target = extended.splitlines(keepends=True)
    i, j = 0, 0
    in_extension = False
    while j < len(target):
        line = target[j]
        if i < len(source) and line == source[i]:
            i += 1
            j += 1
            in_extension = False
            continue
        if i == len(source) - 1 and not source[i].endswith(("\n", "\r")) and line.rstrip("\r\n") == source[i]:
            i += 1
            j += 1
            continue
        s = line.strip()
        if (match := SLOT.match(s)) and match.group(1) in EXTENSIONS:
            in_extension = True
        elif in_extension and (line.startswith(" ") or line.startswith("\t")):
            pass
        elif not s:
            pass
        else:
            return False
        j += 1
    return i == len(source)


def copy_source(source: Path, output: Path) -> dict:
    source, output = source.resolve(), output.resolve()
    if not source.is_dir() or source == output or source in output.parents or output in source.parents:
        raise ValueError("输入目录不存在或输出位于输入目录内")
    if (output / "stages").exists() or (output / "source_manifest.json").exists():
        raise ValueError("输出目录已存在，不能覆盖")
    files = source_files(source)
    if not files:
        raise ValueError("缺少结构化需求文件")
    docs = [parse_document(p.read_text(encoding="utf-8-sig"), p.relative_to(source).as_posix()) for p in files]
    if not any(d["stage"] for d in docs):
        raise ValueError("不是结构化阶段需求")
    duplicates = duplicate_ids(docs)
    if duplicates:
        raise ValueError("重复卡 ID: " + ", ".join(duplicates))
    manifest = {"version": 2, "source_dir": str(source), "files": []}
    for p, doc in zip(files, docs):
        raw = p.read_bytes()
        rel = p.relative_to(source)
        dest = output / "stages" / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
        manifest["files"].append({"path": rel.as_posix(), "sha256": _hash(raw),
                                  "cards": [{"id": card["id"], "start": card["line"]} for card in doc["cards"]],
                                  "config": [{"table_line": row["table_line"], "line": row["line"],
                                              "sha256": _config_fingerprint(row)} for row in doc["config"]]})
    (output / "source_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def source_inventory(source: Path) -> dict:
    source = source.resolve()
    if not source.is_dir():
        raise ValueError("需求目录不存在")
    files = source_files(source)
    if not files:
        raise ValueError("缺少结构化需求文件")
    return {"source_dir": str(source), "files": [
        {"path": p.relative_to(source).as_posix(), "sha256": _hash(p.read_bytes()),
         "stage_line": None, "cards": []} for p in files]}


def selected_text(text: str, row: dict) -> str:
    lines = text.splitlines(keepends=True)
    document = parse_document(text, row["path"])
    ranges = row["cards"]
    if not isinstance(ranges, list):
        raise ValueError(f"卡片范围无效: {row['path']}")
    if [(item.get("id"), item.get("start")) for item in ranges] != [
            (card["id"], card["line"]) for card in document["cards"]]:
        raise ValueError(f"编号卡片清单不完整或顺序错误: {row['path']}")
    if not ranges:
        if row.get("stage_line") is not None:
            raise ValueError(f"无编号卡片的文件不应复制: {row['path']}")
        return ""
    stage_line = row.get("stage_line")
    if (not isinstance(stage_line, int) or isinstance(stage_line, bool)
            or not 1 <= stage_line <= len(lines) or not STAGE.match(lines[stage_line - 1].strip())
            or stage_line >= ranges[0]["start"]):
        raise ValueError(f"阶段标题位置无效: {row['path']}")
    pieces = [lines[stage_line - 1].rstrip("\r\n")]
    for i, item in enumerate(ranges):
        start, end = item.get("start"), item.get("end")
        next_start = ranges[i + 1]["start"] if i + 1 < len(ranges) else len(lines) + 1
        if (not isinstance(end, int) or isinstance(end, bool) or not start <= end < next_start
                or end > len(lines)):
            raise ValueError(f"卡片行范围无效: {row['path']} {item.get('id')}")
        pieces.append("".join(lines[start - 1:end]).rstrip("\r\n"))
    newline = "\r\n" if lines[stage_line - 1].endswith("\r\n") else "\n"
    return (newline * 2).join(pieces) + newline


def copy_selected_source(source: Path, output: Path, plan: dict) -> dict:
    source, output = source.resolve(), output.resolve()
    if not source.is_dir() or source == output or source in output.parents or output in source.parents:
        raise ValueError("输入目录不存在或输出位于输入目录内")
    if (output / "stages").exists() or (output / "source_manifest.json").exists():
        raise ValueError("输出目录已存在，不能覆盖")
    inventory = source_inventory(source)
    rows = plan.get("files") if isinstance(plan, dict) else None
    if (not isinstance(rows, list) or plan.get("source_dir") != inventory["source_dir"]
            or [(r.get("path"), r.get("sha256")) for r in rows] != [
                (r["path"], r["sha256"]) for r in inventory["files"]]):
        raise ValueError("来源清单或哈希变化，请重新确定范围")
    docs, prepared = [], []
    for row in rows:
        text = (source / row["path"]).read_bytes().decode("utf-8-sig")
        docs.append(parse_document(text, row["path"]))
        prepared.append((row, selected_text(text, row)))
    duplicates = duplicate_ids(docs)
    if duplicates:
        raise ValueError("重复卡 ID: " + ", ".join(duplicates))
    if not any(text for _, text in prepared):
        raise ValueError("没有编号需求卡")
    manifest = {"version": 2, "source_dir": str(source), "selection": "explicit-ranges", "files": rows}
    for row, text in prepared:
        if text:
            dest = output / "stages" / row["path"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(text.encode("utf-8"))
    (output / "source_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def verify_sources(source: Path, manifest: dict) -> list[str]:
    expected = {row["path"]: row["sha256"] for row in manifest["files"]}
    actual = {p.relative_to(source).as_posix(): _hash(p.read_bytes()) for p in source_files(source)}
    return sorted(path for path in expected.keys() | actual.keys() if expected.get(path) != actual.get(path))


def verify_copies(output: Path, manifest: dict) -> list[str]:
    expected = {row["path"] for row in manifest["files"]
                if manifest.get("selection") != "explicit-ranges" or row.get("cards")}
    root = output / "stages"
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    return sorted(expected ^ actual)
