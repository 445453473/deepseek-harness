#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-client-stage
# @layer: tool
# @stage: dd
# @profile: -
# @purpose: blueprint 客户端 0-stage 需求阶段设计层：索引构建 / 映射 / 校验 / 接收
# @owners: tools

"""blueprint 客户端 0-stage 工具。

用法：
  py -3 scripts/client/tool-client-stage.py check    --module-dir ... [--strict]
  py -3 ... accept   --module-dir ...
  py -3 ... verify-done --module-dir ...
  py -3 ... module-check --module-dir ... [--module define|game-data|protocol|ui|cmd|interaction|all]
  py -3 ... change-check --module-dir ...
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
import client_scope_lib as L
import client_stage_lib as S


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")


CLIENT_SKILL_DIR = Path("skills/write-blueprint/0-blueprint-client-stage-skill")
# 0-stage 明确不需要读的重输入；写进 packet，避免 agent 再按老清单全量读
HEAVY_INPUTS = (
    "brief/runtime/spec_items.json",
    "brief/feature_index.json",
    "blueprint/runtime/client_baseline_index.json",
    "blueprint/runtime/client_scope.yaml",
)


STAGE_CACHE_VERSION = 3
_HLD_INPUTS = ("contract/hld_config.md", "contract/hld_flow.md",
               "contract/hld_fan.md", "contract/hld_define.md", "contract/hld_proto.md")
# 代码仓事实变了，stage 的落点/符号判断就可能失效；orientation 由 baseline index
# 派生（比索引小得多），用它当代码侧输入指纹，避免 1.9MB 索引整体入哈希。
_CODE_INPUTS = ("blueprint/runtime/code_orientation.json",)
_STAGE_TEMPLATES = (
    "references/publish/blueprint-pub-client-stage.md",
    "references/rules/tpl-dd-rule-stage.md",
    "references/agents/stage-designer.md",
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _stage_dir(mod: Path, stage_id: str) -> Path:
    """stage 运行目录：仅大 stage 的需求点片段会用到；小 stage 不再建目录。"""
    return mod / "blueprint/runtime/stages" / stage_id


def _stage_cache_path(mod: Path) -> Path:
    return mod / "blueprint/runtime/stages" / ".stage-cache.json"


def _read_stage_cache(mod: Path) -> dict:
    path = _stage_cache_path(mod)
    if not path.is_file():
        return {"version": 2, "stages": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"version": 2, "stages": {}}
    if not isinstance(data, dict):
        return {"version": 2, "stages": {}}
    data.setdefault("version", 2)
    data.setdefault("stages", {})
    return data


def _write_stage_cache(mod: Path, data: dict) -> None:
    path = _stage_cache_path(mod)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")


def _read_stage_done(mod: Path, stage_id: str) -> dict:
    entry = (_read_stage_cache(mod).get("stages") or {}).get(stage_id)
    if isinstance(entry, dict):
        return entry
    # 兼容旧版 runtime/stages/<ST>/.done；首次 mark-done 后迁移到统一缓存。
    legacy = _stage_dir(mod, stage_id) / ".done"
    if not legacy.is_file():
        return {}
    try:
        data = json.loads(legacy.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    return data if isinstance(data, dict) else {}


def _template_digests() -> dict:
    skill = _repo_root() / CLIENT_SKILL_DIR
    out = {}
    for rel in _STAGE_TEMPLATES:
        path = skill / rel
        out[rel] = _sha(path.read_bytes()) if path.is_file() else ""
    return out


def _stage_input_hash(mod: Path, stage: dict, ident: dict, templates: dict) -> str:
    """决定 stage 内容的输入指纹：spec 原文 + FP/AT + hld + 代码定向 + 模板 + 身份。"""
    h = hashlib.sha256()
    h.update(("v%d" % STAGE_CACHE_VERSION).encode())
    for key in ("game_id", "client_res_id", "game_key", "play_key"):
        h.update(str(ident.get(key) or "").encode())
    src = mod / str(stage.get("source_file") or "")
    h.update(src.read_bytes() if src.is_file() else b"")
    h.update(json.dumps({"features": stage.get("features") or [],
                         "atom_count": stage.get("atom_count")},
                        sort_keys=True, ensure_ascii=False).encode())
    for rel in _HLD_INPUTS:
        path = mod / rel
        if path.is_file():
            h.update(rel.encode())
            h.update(path.read_bytes())
    if int(stage.get("client_atom_count") or 0) > 0:
        for rel in _CODE_INPUTS:
            path = mod / rel
            if path.is_file():
                h.update(rel.encode())
                h.update(path.read_bytes())
    for rel, digest in templates.items():
        h.update(rel.encode())
        h.update(str(digest).encode())
    return h.hexdigest()[:16]


def _packet_input_hash(mod: Path, stage_id: str) -> str:
    """取派发前 packet 记录的指纹：accept 时不得用「当前」输入覆盖它。"""
    path = mod / "blueprint/runtime/stages/packets" / ("%s.json" % stage_id)
    if not path.is_file():
        return ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return ""
    return str((data.get("cache") or {}).get("input_hash") or "")


def cmd_mark_done(mod: Path, stage_id: str, all_stages: bool) -> int:
    """把已生成且通过校验的 stage 记入增量缓存。"""
    stages = [s for s in (S.build_stage_index(mod).get("stages") or []) if isinstance(s, dict)]
    picked = stages if (all_stages or not stage_id) else [
        s for s in stages if str(s.get("id")) == stage_id]
    if not picked:
        print("FAIL 未知 stage=%s" % stage_id)
        return 2
    ident = L.identity(mod)
    templates = _template_digests()
    written = 0
    cache = _read_stage_cache(mod)
    entries = cache.setdefault("stages", {})
    for stage in picked:
        sid = str(stage.get("id"))
        out = mod / str(stage.get("output_file") or "")
        if not out.is_file():
            print("  SKIP %s（缺输出）" % sid)
            continue
        entries[sid] = {
            "version": 1,
            "stage": sid,
            # 优先用派发前 packet 的指纹：spec/模板在派发后改过时，accept 不能把新指纹写进来
            "input_hash": (_packet_input_hash(mod, sid)
                           or _stage_input_hash(mod, stage, ident, templates)),
            "output_hash": _sha(out.read_bytes()),
        }
        written += 1
    if written:
        _write_stage_cache(mod, cache)
        # 旧版每 stage 一个 .done：迁移后清理；有 FP 片段的目录会保留。
        for stage in picked:
            legacy = _stage_dir(mod, str(stage.get("id"))) / ".done"
            if not legacy.is_file():
                continue
            legacy.unlink()
            try:
                legacy.parent.rmdir()
            except OSError:
                pass
    print("mark-done: %d/%d stages" % (written, len(picked)))
    return 0


def _repo_root() -> Path:
    for parent in [Path(__file__).resolve(), *Path(__file__).resolve().parents]:
        if ((parent / "SKILL.md").is_file() and (parent / "scripts").is_dir()):
            return parent
    return Path(__file__).resolve().parents[2]


def _atom_titles(mod: Path) -> dict:
    out = {}
    for stage in S.build_stage_index(mod).get("stages") or []:
        for atom in stage.get("atoms") or []:
            if atom.get("id"):
                out[str(atom["id"])] = str(atom.get("name") or "")
    return out


def _fragment_dir(mod: Path, stage_id: str) -> Path:
    return _stage_dir(mod, stage_id)


# 与 requirement_cards.CARD 同一套：`#### R-CHI-01 吃牌`；反引号可有可无。
_SPEC_CARD_HEAD = re.compile(r"(?m)^####\s+`?(" + L.CARD_ID + r")`?\s+\S.*$")
FRAGMENT_SLICE_BYTES = 40 * 1024


def _split_spec_cards(text: str) -> tuple[str, dict[str, str]]:
    """按 brief 的 `#` 阶段标题和 `####` 需求点切开。"""
    text = text.lstrip("\ufeff")
    matches = list(_SPEC_CARD_HEAD.finditer(text))
    if not matches:
        return text.rstrip() + "\n", {}
    header = text[:matches[0].start()].rstrip() + "\n\n"
    blocks: dict[str, str] = {}
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        blocks[match.group(1)] = text[match.start():end].rstrip() + "\n"
    return header, blocks


def _extract_card_section(spec_path: Path, atom_ids: list[str]) -> str:
    """从 brief 原文裁出指定 `####` 需求点，供片段 Agent 只读本段。"""
    if not spec_path.is_file() or not atom_ids:
        return ""
    header, blocks = _split_spec_cards(spec_path.read_text(encoding="utf-8", errors="replace"))
    parts = [blocks[atom_id] for atom_id in atom_ids if atom_id in blocks]
    if not parts:
        return ""
    return header + "".join(parts)


def _design_atom_ids(stage: dict) -> list[str]:
    return [str(a.get("id")) for a in (stage.get("atoms") or []) if a.get("design") and a.get("id")]


def _card_chunks(mod: Path, stage: dict) -> list[list[str]]:
    """大 stage 按 `####` 需求点顺序切块。每块最多 20 张，切片尽量不超过 40KB。"""
    atom_ids = _design_atom_ids(stage)
    if not atom_ids:
        return []
    spec_path = mod / str(stage.get("source_file") or "")
    _header, blocks = _split_spec_cards(
        spec_path.read_text(encoding="utf-8", errors="replace") if spec_path.is_file() else "")
    chunks: list[list[str]] = []
    current: list[str] = []
    current_bytes = 0
    for atom_id in atom_ids:
        card_bytes = len((blocks.get(atom_id) or "").encode())
        if current and (len(current) >= FRAGMENT_MIN_ATOMS
                        or current_bytes + card_bytes > FRAGMENT_SLICE_BYTES):
            chunks.append(current)
            current = []
            current_bytes = 0
        current.append(atom_id)
        current_bytes += card_bytes
    if current:
        chunks.append(current)
    return chunks


def _packet_for(mod: Path, stage: dict, titles: dict, fp_id: str = "",
                ident: dict | None = None, templates: dict | None = None,
                atom_ids: list[str] | None = None) -> dict:
    runtime = mod / "blueprint/runtime"
    skill = _repo_root() / CLIENT_SKILL_DIR
    atom_meta = {str(a.get("id")): a for a in (stage.get("atoms") or [])}
    features = []
    for feature in stage.get("features") or []:
        design_ids = [a for a in (feature.get("atoms") or [])
                      if (atom_meta.get(str(a)) or {}).get("design")]
        features.append({
            "id": feature.get("id"),
            "name": feature.get("name"),
            "line": feature.get("line"),
            "atoms": design_ids,
            "atom_count": len(design_ids),
            "design_atom_count": len(design_ids),
            "server_atom_count": int(feature.get("server_atom_count") or 0),
        })
    if atom_ids is not None:
        atoms = [atom_id for atom_id in atom_ids if (atom_meta.get(atom_id) or {}).get("design")]
    else:
        atoms = [a for fp in features for a in (fp.get("atoms") or [])]
        if not atoms:
            atoms = _design_atom_ids(stage)
    stage_out = stage.get("output_file")
    output = (str(_fragment_dir(mod, str(stage.get("id"))) / ("%s.md" % fp_id))
              if fp_id else stage_out)
    packet = {
        "version": 1,
        "stage": {
            "id": stage.get("id"),
            "name": stage.get("name"),
            "source_file": stage.get("source_file"),
            "output_file": stage_out,
            "fp_count": len(features),
            "atom_count": len(atoms),
            "spec_atom_count": int(stage.get("atom_count") or 0),
            "server_atom_count": int(stage.get("server_atom_count") or 0),
            "client_atom_count": len(atoms),
            "features": features,
        },
        "paths": {
            # 全部仓库相对路径：子 Agent 在仓库根执行，直接 Read 即可
            "spec": stage.get("source_file"),
            "output": output,
            "publish": _rel(skill / "references/publish/blueprint-pub-client-stage.md"),
            "rule": _rel(skill / "references/rules/tpl-dd-rule-stage.md"),
            "agent": _rel(skill / "references/agents/stage-designer.md"),
            "hld": [_rel(mod / rel) for rel in _HLD_INPUTS if (mod / rel).is_file()],
        },
        "atom_titles": {a: titles.get(a, "") for a in atoms},
        "write_scope": [output],
        # 这些文件对本步没有增量信息；禁止再按旧清单全量读
        "do_not_read": list(HEAVY_INPUTS),
        "lookup": ("需要真实代码符号时跑 "
                   "`py -3 scripts/client/tool-client-scope.py find "
                   "--module-dir %s --pattern <关键字>`，不要读全量 baseline index" % mod),
    }
    needs_orientation = len(atoms) > 0
    if needs_orientation:
        packet["paths"]["orientation"] = _rel(runtime / "code_orientation.json")
    packet["orientation_required"] = needs_orientation
    # 增量缓存：输入未变且输出仍在 → 不派发
    ident = ident or L.identity(mod)
    templates = templates if templates is not None else _template_digests()
    input_hash = _stage_input_hash(mod, stage, ident, templates)
    out_abs = mod / str(stage_out)
    output_hash = _sha(out_abs.read_bytes()) if out_abs.is_file() else ""
    done = _read_stage_done(mod, str(stage.get("id")))
    if not done:
        stale, reason = True, "no_baseline"
    elif str(done.get("input_hash") or "") != input_hash:
        stale, reason = True, "input_changed"
    elif not out_abs.is_file():
        stale, reason = True, "output_missing"
    else:
        stale, reason = False, ""
    sid = str(stage.get("id"))
    atoms_n = len(atoms)
    packet["timeout_ms"] = max(600000, atoms_n * 60000)
    orient_part = " / code_orientation" if needs_orientation else ""
    packet["prompt"] = (
        "按 {agent} 执行本 stage。先读 {packet}，再按它的 paths 读 spec{orient} / "
        "publish / rule，并读 paths.hld 中的 hld_proto.md「协议冻结」和「协议字段字典」。"
        "链路里的协议字段以该文件为准，逐字抄写，禁止改名。"
        "只写 {output}。原子以 atom_titles 为准，来源用 paths.spec。"
        "需要代码符号时用 packet.lookup 里的 find 命令。"
        "完成后只打印 ✅ {sid} stage 已完成。"
    ).format(agent=packet["paths"]["agent"], packet="<本 packet 路径>",
             output=output, sid=sid, orient=orient_part)
    packet["cache"] = {
        "input_hash": input_hash,
        "stale": stale,
        "reason": reason,
        # 输出被手工改过：仍按 fresh 处理，避免重跑覆盖人工修正
        "output_edited": bool(done and output_hash
                              and done.get("output_hash")
                              and str(done.get("output_hash")) != output_hash),
    }

    if fp_id:
        spec_path = mod / str(stage.get("source_file") or "")
        section = _extract_card_section(spec_path, atoms)
        if section:
            frag_spec = _fragment_dir(mod, str(stage.get("id"))) / ("%s.spec.md" % fp_id)
            frag_spec.parent.mkdir(parents=True, exist_ok=True)
            frag_spec.write_text(section, encoding="utf-8", newline="\n")
            packet["paths"]["spec_full"] = packet["paths"]["spec"]
            packet["paths"]["spec"] = _rel(frag_spec)
            packet["spec_bytes"] = len(section.encode())
        packet["fragment"] = {"id": fp_id, "atoms": atoms, "final_output": stage_out,
                              "merge": ("py -3 scripts/client/tool-client-stage.py "
                                        "merge-fragments --module-dir %s --stage %s"
                                        % (mod, stage.get("id")))}
        packet["note"] = ("这是需求点片段：只写 atom_titles 里的设计原子，标题用 "
                          "`### \\`原卡 ID\\` 卡名〔无改动|有改动：N〕`，不写文件头，也不写 `##` 分组。"
                          "文件头由 merge-fragments 生成")
    return packet


def _packet_path(mod: Path, base: Path, stage_id: str, fp_id: str = "") -> Path:
    name = "%s.%s.json" % (stage_id, fp_id) if fp_id else "%s.json" % stage_id
    return base / name


def _rel(path: Path) -> str:
    """尽量输出仓库相对路径，便于 agent 直接 Read。"""
    try:
        return path.resolve().relative_to(_repo_root().resolve()).as_posix()
    except Exception:  # noqa: BLE001
        return path.as_posix()


# 大 stage 的片段化阈值：原子数或源文件字节任一超限即按 `####` 需求点拆。
FRAGMENT_MIN_ATOMS = 20
FRAGMENT_MIN_BYTES = 80 * 1024


def _needs_fragment(mod: Path, stage: dict) -> bool:
    design_atoms = int(stage.get("design_atom_count") or stage.get("client_atom_count") or 0)
    if design_atoms > FRAGMENT_MIN_ATOMS:
        return True
    if design_atoms <= 0:
        return False
    src = mod / str(stage.get("source_file") or "")
    return src.is_file() and src.stat().st_size > FRAGMENT_MIN_BYTES


def _fragment_packet(mod: Path, base: Path, stage: dict, frag_id: str, atom_ids: list[str],
                     titles: dict, ident: dict, templates: dict) -> tuple[dict, Path]:
    sid = str(stage.get("id"))
    path = _packet_path(mod, base, sid, frag_id)
    packet = _packet_for(mod, stage, titles, frag_id, ident, templates, atom_ids)
    packet["prompt"] = (packet["prompt"].replace("<本 packet 路径>", _rel(path))
                        + " 这是需求点片段：只写本片段的原子，写完由主流程 merge-fragments 合并。")
    _write_json(path, packet)
    return packet, path


def cmd_packet(mod: Path, stage_id: str, out_dir: str, all_stages: bool, fp_id: str = "") -> int:
    if all_stages and fp_id:
        print("FAIL --all-stages 与 --fp 不能同时用；片段包请按 stage 逐个生成")
        return 2
    index = S.build_stage_index(mod)
    stages = [s for s in (index.get("stages") or []) if isinstance(s, dict)]
    if all_stages:
        picked = stages
    else:
        sid = str(stage_id or "").strip()
        picked = [s for s in stages if str(s.get("id")) == sid]
        if not picked:
            print("FAIL 未知 stage=%r；可选：%s"
                  % (sid, ", ".join(str(s.get("id")) for s in stages)))
            return 2
    if fp_id:
        known = []
        for stage in picked:
            known.extend(chunk[0] for chunk in _card_chunks(mod, stage) if chunk)
        if fp_id not in known:
            print("FAIL 未知片段=%r；可选：%s" % (fp_id, ", ".join(known) or "无"))
            return 2
    titles = _atom_titles(mod)
    ident = L.identity(mod)
    templates = _template_digests()
    base = Path(out_dir) if out_dir else mod / "blueprint/runtime/stages/packets"
    if not base.is_absolute():
        from bootstrap import resolve_workspace_path
        base = resolve_workspace_path(str(base))

    built = []
    dispatch = []
    split_ids = set()
    for stage in picked:
        sid = str(stage.get("id"))
        # 父包始终生成：mark-done 用它记录的 input_hash 判新鲜度
        parent_path = _packet_path(mod, base, sid)
        parent = _packet_for(mod, stage, titles, "", ident, templates)
        parent["prompt"] = parent["prompt"].replace("<本 packet 路径>", _rel(parent_path))
        _write_json(parent_path, parent)
        built.append((stage, parent, parent_path))
        chunks = _card_chunks(mod, stage) if _needs_fragment(mod, stage) else []
        if fp_id:
            chunk = next((item for item in chunks if item and item[0] == fp_id), [])
            if not chunk:
                print("FAIL 片段=%r 不在 stage=%s 的拆分结果里" % (fp_id, sid))
                return 2
            frag, frag_path = _fragment_packet(mod, base, stage, fp_id, chunk, titles, ident, templates)
            built.append((stage, frag, frag_path))
            dispatch.append((stage, frag, frag_path))
            split_ids.add(sid)
            continue
        if chunks:
            for chunk in chunks:
                frag_id = chunk[0]
                frag, frag_path = _fragment_packet(
                    mod, base, stage, frag_id, chunk, titles, ident, templates)
                built.append((stage, frag, frag_path))
                dispatch.append((stage, frag, frag_path))
                split_ids.add(sid)
            continue
        dispatch.append((stage, parent, parent_path))

    # 清理过期片段包：只保留当前 split stage 的需求点片段
    if all_stages and not fp_id:
        keep = set()
        for stage in picked:
            sid = str(stage.get("id"))
            if sid in split_ids:
                for chunk in _card_chunks(mod, stage):
                    if chunk:
                        keep.add("%s.%s" % (sid, chunk[0]))
        for old in base.glob("ST-*.json"):
            if "." in old.stem and old.stem not in keep:
                old.unlink()

    # pool 清单：编排者读一份即可调 sdd_pool，不必自己拼 16 段 prompt
    items = []
    for stage, packet, path in dispatch:
        cache = packet.get("cache") or {}
        items.append({
            "key": path.stem,
            "stage": str(stage.get("id")),
            "files": list(packet.get("write_scope") or []),
            "prompt": packet["prompt"],
            "timeoutMs": packet.get("timeout_ms"),
            "packet": _rel(path),
            "atoms": packet["stage"].get("atom_count") or 0,
            "stale": bool(cache.get("stale")),
            "reason": cache.get("reason") or "",
        })
    items.sort(key=lambda x: (-int(x["atoms"] or 0), x["key"]))
    stale_items = [i for i in items if i["stale"]]
    fresh_keys = [i["key"] for i in items if not i["stale"]]
    merge_after = []
    for sid in sorted(split_ids):
        if any(i["stage"] == sid and i["stale"] for i in items):
            merge_after.append({
                "stage": sid,
                "command": ("py -3 scripts/client/tool-client-stage.py merge-fragments "
                            "--module-dir %s --stage %s --write" % (_rel(mod), sid)),
            })
    pool_path = base / "pool.json"
    _write_json(pool_path, {
        "version": 1,
        "phase": "client-stage",
        "concurrency": 6,
        # items 只含待派发项：fresh 已在脚本侧剔除，避免误派
        "items": stale_items,
        "skipped_fresh": fresh_keys,
        "merge_after": merge_after,
    })

    print("packet: %s（%d 份，pool=%s）" % (base, len(built), pool_path.name))
    for stage, packet, _path in built:
        cache = packet.get("cache") or {}
        label = "STALE:%s" % cache.get("reason") if cache.get("stale") else "fresh"
        print("  %-16s atoms=%-3d %s" % (_path.stem, packet["stage"].get("atom_count") or 0, label))
    if stale_items:
        print("  待派发 %d 个（pool.json 已按原子数降序）：%s"
              % (len(stale_items), ", ".join(i["key"] for i in stale_items)))
    else:
        print("  全部 fresh：跳过派发，仍要跑 check/accept 收口")
    return 0


_SPEC_ATOM = re.compile(r"(?m)^####\s+`?(" + L.CARD_ID + r")`?")
_SPEC_DUTY = re.compile(r"(?m)^-\s+\*\*职责域\*\*：\s*(\S+)")
_SPEC_CLIENT_DUTY = re.compile(r"(?m)^-\s+\*\*客户端职责\*\*[：:]\s*(.+)$")
_SPEC_SERVER_DUTY = re.compile(r"(?m)^-\s+\*\*服务端职责\*\*[：:]\s*(.+)$")
_SPEC_INTER = re.compile(r"(?m)^-\s+\*\*客户端交互\*\*：\s*(.+)$")
_SPEC_ACCEPT = re.compile(r"(?m)^-\s+\*\*验收\*\*：\s*(.+)$")
_CLIENT_DUTIES = ("client", "both")
# 纯服务端占位行：duty=client/both 的原子只用这一行说明客户端没做事
_SERVER_ONLY_ROW = "无（纯服务端，无客户端链路）"
# 职责域复核启发式：server 原子若描述客户端主动动作，通常是 duty 判错（应升级 both）。
_DUTY_REVIEW_PATTERNS = (
    re.compile(r"(?<![不无])(?<!对应)(?:上送|采集)"),
    re.compile(r"可点击|点击入口|按钮入口|交互入口|由客户端(?:发起|判定|计算)"),
)


def _spec_atoms(mod: Path) -> dict:
    """brief 的 原子 -> {duty, interaction, accept, stage}。"""
    out = {}
    for path in sorted((mod / "brief/stages").glob("*.md")):
        text = path.read_text(encoding="utf-8", errors="replace")
        parts = _SPEC_ATOM.split(text)
        named = re.fullmatch(r"spec_stage_(ST-\d+)", path.stem)
        stage_m = re.search(r"(?m)^#\s+(ST-\d+)\b", text)
        stage = named.group(1) if named else (stage_m.group(1) if stage_m else "")
        for i in range(1, len(parts), 2):
            aid, body = parts[i], parts[i + 1]
            duty_m = _SPEC_DUTY.search(body)
            client_m = _SPEC_CLIENT_DUTY.search(body)
            server_m = _SPEC_SERVER_DUTY.search(body)
            inter_m = _SPEC_INTER.search(body)
            accept_m = _SPEC_ACCEPT.search(body)
            duty = L.resolve_card_duty(
                duty_m.group(1).strip() if duty_m else "",
                client_m.group(1).strip() if client_m else "",
                server_m.group(1).strip() if server_m else "",
            )
            interaction = inter_m.group(1).strip() if inter_m else ""
            if not interaction and client_m:
                interaction = client_m.group(1).strip()
            out[aid] = {
                "stage": stage,
                "duty": duty,
                "interaction": interaction,
                "accept": (accept_m.group(1).strip() if accept_m else ""),
            }
    return out


def _duty_review(atom: dict) -> bool:
    text = " ".join([str(atom.get("interaction") or ""), str(atom.get("accept") or "")])
    return any(p.search(text) for p in _DUTY_REVIEW_PATTERNS)


_ATOM_HEAD = re.compile(r"(?m)^###\s+`(" + L.CARD_ID + r")`")
_ATOM_NEXT = re.compile(r"(?m)^###\s+`|^##\s+")
_RE_SOURCE_ID_LINE = re.compile(r"(?m)^[ \t]*-[ \t]*原文id[：:]\s*(.*)$")
# 写码 Agent 从 symbol_plans 拿机器契约；原子摘录里的 yaml 契约是重复投影，删掉省一半输入。
_CONTRACT_SECTION = re.compile(r"(?ms)^#### 机器契约\s*\n.*?(?=^#### |\Z)")


def _strip_contract(block: str) -> str:
    return _CONTRACT_SECTION.sub("", block).rstrip() + "\n"


def _atom_blocks(mod: Path) -> dict:
    """从 blueprint/client/stages 里取出每个原子的完整段落。"""
    out = {}
    for path in sorted(S.stage_dir(mod).glob("spec_stage_*.md")):
        text = path.read_text(encoding="utf-8", errors="replace")
        for m in _ATOM_HEAD.finditer(text):
            nxt = _ATOM_NEXT.search(text, m.end())
            end = nxt.start() if nxt else len(text)
            out[m.group(1)] = text[m.start():end]
    return out


def _interaction_source_ids(mod: Path) -> list:
    """交互步骤上的原文id。写码按这个 id 取 brief 原卡。"""
    path = mod / "blueprint/client/M-client-interaction.md"
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    found: list = []
    for match in _RE_SOURCE_ID_LINE.finditer(text):
        for atom in re.findall(L.CARD_ID, match.group(1)):
            if atom not in found:
                found.append(atom)
    return found


def cmd_atoms(mod: Path, skill: str, out: str) -> int:
    """按写码 skill 导出它涉及的原子段落：替代读全量 stage 语料。"""
    skill = str(skill or "").strip()
    if skill not in ("define", "game-data", "protocol", "cmd", "interaction"):
        print("FAIL --for-skill 只能是 define/game-data/protocol/cmd/interaction")
        return 2
    plan_path = mod / "land-source/runtime" / ("client_action_plan.%s.json" % skill)
    if not plan_path.is_file():
        print("FAIL 缺 %s；先跑\n"
              "  py -3 scripts/client/tool-client-action.py plan "
              "--module-dir %s --for-skill %s --slice-only --brief" % (plan_path, mod, skill))
        return 2
    plan = L.read_json(plan_path)
    atoms = []
    for entry in plan.get("entries") or []:
        for sp in (entry.get("symbol_plans") or {}).values():
            for atom in sp.get("atoms") or []:
                if atom not in atoms:
                    atoms.append(atom)
    blocks = _atom_blocks(mod)
    missing = [a for a in atoms if a not in blocks]
    found = [a for a in atoms if a in blocks]
    lines = [
        "# 本步涉及的原子摘录（%s）" % skill,
        "",
        "> 来源：`blueprint/client/stages/*.md` ｜ 共 %d 个原子%s"
        % (len(found), "；缺 %s" % missing if missing else ""),
        "> 只读本文件即可，**不要再读全量 `blueprint/client/stages/*.md`**；"
        "需要别的原子用 `tool-client-stage.py show-atom --atom <ID>`。",
        "> 机器契约已由 action_plan 的 `symbol_plans` 提供，本文件不再重复。",
    ]
    if skill == "interaction":
        lines.append("> 同一批原子的 brief 原卡在 `client_spec.interaction.md`。写码按步骤 `原文id` 取卡。不要读整份 `brief/stages/`。")
    lines.append("")
    for atom in found:
        lines.append(_strip_contract(blocks[atom]).rstrip())
        lines.append("")
    out_path = Path(out) if out else mod / "land-source/runtime" / ("client_atoms.%s.md" % skill)
    if not out_path.is_absolute():
        from bootstrap import resolve_workspace_path
        out_path = resolve_workspace_path(str(out_path))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    spec_missing: list[str] = []
    if skill == "interaction":
        spec_atoms = list(atoms)
        for atom in _interaction_source_ids(mod):
            if atom not in spec_atoms:
                spec_atoms.append(atom)
        spec_lines = [
            "# 本步涉及的 brief 原卡（interaction）",
            "",
            "> 含 `symbol_plans` 的原子，以及交互步骤 `原文id` 点到的原卡。",
            "> 写码按每步 `原文id` 取对应原卡。文件里没有这张卡时用 `tool-client-stage.py show-spec --atom <ID>`。",
            "> 不要读整份 `brief/stages/`。",
            "",
        ]
        for atom in spec_atoms:
            card = S.show_spec_card(mod, atom)
            if not card:
                spec_missing.append(atom)
                continue
            spec_lines.append(card.rstrip())
            spec_lines.append("")
        spec_path = out_path.with_name("client_spec.interaction.md")
        spec_path.write_text("\n".join(spec_lines) + "\n", encoding="utf-8")
        print("spec[%s]: %s（%d 原卡%s）"
              % (skill, spec_path, len(spec_atoms) - len(spec_missing),
                 "，缺 %s" % spec_missing if spec_missing else ""))
    print("atoms[%s]: %s（%d 原子，%dB%s）"
          % (skill, out_path, len(found), out_path.stat().st_size,
             "，缺 %s" % missing if missing else ""))
    return 0 if not missing and not spec_missing else 1


def cmd_coverage(mod: Path, out: str, strict: bool) -> int:
    """0-stage 覆盖度报告：客户端原子是否落到客户端链路、链路是否过薄。

    设计范围 = brief 职责域 client/both；server 原子只做排除统计与 duty 复核。
    """
    spec = _spec_atoms(mod)
    if not spec:
        print("FAIL 缺 brief/stages/spec_stage_*.md")
        return 2
    titles = _atom_titles(mod)
    design_ids = [aid for aid, info in spec.items() if info.get("duty") in _CLIENT_DUTIES]
    excluded_ids = [aid for aid in spec if spec[aid].get("duty") == "server"]
    stage_seen: set[str] = set()
    stage_rows = {}
    atoms = []
    for path in sorted(S.stage_dir(mod).glob("spec_stage_*.md")):
        parsed = S.parse_stage_file(path)
        stage_id = str(parsed.get("stage_id") or path.stem.replace("spec_stage_", ""))
        rows = []
        for aid, atom in (parsed.get("atoms") or {}).items():
            stage_seen.add(aid)
            chain = atom.get("chain") or []
            new_rows = [c for c in chain if c.get("attr") == "新增"]
            none_rows = [c for c in chain if _SERVER_ONLY_ROW in str(c.get("program") or "")]
            info = spec.get(aid) or {}
            duty = info.get("duty") or ""
            interaction = info.get("interaction") or ""
            changed = atom.get("change_flag") != "无改动" if atom.get("change_flag") else False
            flags = []
            # server 原子本不应出现在客户端 stage；出现即提示，由 check 阻断。
            if duty == "server":
                flags.append("server_atom_in_client_stage")
            if duty in _CLIENT_DUTIES and interaction and "无独立客户端交互" not in interaction:
                if changed and not new_rows:
                    flags.append("client_atom_no_new_row")
                if chain and len(none_rows) == len(chain):
                    flags.append("client_atom_only_server_row")
            if duty in _CLIENT_DUTIES and changed and 0 < len(chain) < 2:
                flags.append("client_atom_thin_chain")
            # duty=server 却有“无消息/事件来源”的客户端实现行：通常是职责域判错了（应升级为 both）
            if duty == "server" and new_rows:
                triggers = " ".join(str(c.get("trigger") or "") for c in new_rows)
                impl_modules = {"ui", "interaction", "view", "fgui", "layer"}
                has_impl = any(str(c.get("modules") or "").split("/")[0] in impl_modules
                               for c in new_rows)
                downstream = any(k in triggers for k in ("Msg", "Event", "事件", "初始化"))
                if has_impl and not downstream:
                    flags.append("server_atom_with_new_row")
            row = {
                "atom": aid,
                "stage": stage_id,
                "duty": duty,
                "new_rows": len(new_rows),
                "chain_rows": len(chain),
                "changed": changed,
                "flags": flags,
            }
            atoms.append(row)
            rows.append(row)
        avg_chain = round(sum(r["chain_rows"] for r in rows) / len(rows), 2) if rows else 0.0
        client_n = sum(1 for r in rows if r["duty"] in _CLIENT_DUTIES)
        stage_rows[stage_id] = {
            "atoms": len(rows),
            "changed": sum(1 for r in rows if r["changed"]),
            "new_rows": sum(r["new_rows"] for r in rows),
            "chain_rows": sum(r["chain_rows"] for r in rows),
            "avg_chain": avg_chain,
            "client_atoms": client_n,
            # 有客户端原子的 stage，平均链路 < 3 视为文档过薄（基线链路/落点参考不足）
            "thin_documentation": bool(rows and client_n and avg_chain < 3.0),
        }
    client_atoms = [r for r in atoms if r["duty"] in _CLIENT_DUTIES]
    flagged = [r for r in atoms if r["flags"]]
    missing_client = sorted(set(design_ids) - stage_seen)
    extra_atoms = sorted(stage_seen - set(spec))
    excluded_in_stage = sorted(stage_seen & set(excluded_ids))
    duty_review = [
        {"atom": aid, "stage": spec[aid].get("stage") or "",
         "title": titles.get(aid, ""), "interaction": spec[aid].get("interaction") or ""}
        for aid in excluded_ids if _duty_review(spec[aid])
    ]
    payload = {
        "version": 1,
        "module": mod.name,
        "summary": {
            "spec_atoms": len(spec),
            "design_atoms": len(design_ids),
            "server_atoms_excluded": len(excluded_ids),
            "atoms": len(atoms),
            "client_atoms": len(design_ids),
            "client_atoms_with_new_row": sum(1 for r in client_atoms if r["new_rows"] > 0),
            "changed_atoms": sum(1 for r in atoms if r["changed"]),
            "new_rows": sum(r["new_rows"] for r in atoms),
            "chain_rows": sum(r["chain_rows"] for r in atoms),
            "avg_chain": round(sum(r["chain_rows"] for r in atoms) / len(atoms), 2) if atoms else 0.0,
            "flagged_atoms": len(flagged),
            "thin_stages": sum(1 for s in stage_rows.values() if s["thin_documentation"]),
            "missing_client_atoms": len(missing_client),
            "server_atoms_in_stage": len(excluded_in_stage),
            "duty_review": len(duty_review),
        },
        "stages": stage_rows,
        "flagged": flagged,
        "excluded_atoms": [
            {"atom": aid, "stage": spec[aid].get("stage") or "",
             "title": titles.get(aid, "")}
            for aid in excluded_ids
        ],
        "duty_review": duty_review,
        "integrity": {
            "missing_client_atoms": missing_client,
            "extra_atoms": extra_atoms,
            "server_atoms_in_stage": excluded_in_stage,
        },
    }
    out_path = Path(out) if out else mod / "blueprint/runtime/client_stage_coverage.json"
    if not out_path.is_absolute():
        from bootstrap import resolve_workspace_path
        out_path = resolve_workspace_path(str(out_path))
    _write_json(out_path, payload)
    summary = payload["summary"]
    md = [
        "# 0-stage 覆盖度报告（只度量，不阻断）",
        "",
        "- 原子: %d（client/both %d；排除 server %d）"
        % (summary["atoms"], summary["client_atoms"], summary["server_atoms_excluded"]),
        "- 有客户端新增链路的 client/both 原子: %d/%d"
        % (summary["client_atoms_with_new_row"], summary["client_atoms"]),
        "- 有改动原子: %d；新增链路行: %d；链路行: %d（平均 %.2f/原子）"
        % (summary["changed_atoms"], summary["new_rows"], summary["chain_rows"], summary["avg_chain"]),
        "- 一致性: 缺客户端原子 %d ｜ 多出原子 %d ｜ server 原子误入 stage %d"
        % (summary["missing_client_atoms"], len(extra_atoms), summary["server_atoms_in_stage"]),
        "- 待复核项: %d（其中 duty 复核 %d）"
        % (summary["flagged_atoms"], summary["duty_review"]),
        "",
        "## 按 stage",
        "",
        "| stage | 原子 | 有改动 | 新增行 | 链路行 | 平均链路 | client/both |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for sid, s in stage_rows.items():
        md.append("| %s | %d | %d | %d | %d | %.2f | %d |"
                  % (sid, s["atoms"], s["changed"], s["new_rows"], s["chain_rows"],
                     s["avg_chain"], s["client_atoms"]))
    if flagged:
        md += ["", "## 待复核原子", "",
               "| atom | stage | duty | 新增行 | 链路行 | 标记 |", "| --- | --- | --- | --- | --- | --- |"]
        for r in flagged:
            md.append("| %s | %s | %s | %d | %d | %s |"
                      % (r["atom"], r["stage"], r["duty"], r["new_rows"], r["chain_rows"],
                         ", ".join(r["flags"])))
    if missing_client or extra_atoms or excluded_in_stage:
        md += ["", "## 一致性明细", ""]
        if missing_client:
            md.append("- 缺客户端原子: %s" % "、".join(missing_client))
        if extra_atoms:
            md.append("- brief 中不存在: %s" % "、".join(extra_atoms))
        if excluded_in_stage:
            md.append("- server 原子误入 stage: %s" % "、".join(excluded_in_stage))
    if duty_review:
        md += ["", "## duty 复核（server 但描述客户端动作，建议回 brief 确认是否 both）", "",
               "| atom | stage | 标题 | 客户端交互 |", "| --- | --- | --- | --- |"]
        for r in duty_review:
            md.append("| %s | %s | %s | %s |"
                      % (r["atom"], r["stage"], r["title"], r["interaction"]))
    out_path.with_suffix(".md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("coverage: %s" % out_path)
    print("  client/both 原子有新增链路: %d/%d ｜ 排除 server %d ｜ 有改动原子: %d ｜ 平均链路 %.2f ｜ 待复核: %d ｜ duty 复核: %d"
          % (summary["client_atoms_with_new_row"], summary["client_atoms"],
             summary["server_atoms_excluded"], summary["changed_atoms"], summary["avg_chain"],
             summary["flagged_atoms"], summary["duty_review"]))
    blocking = [r for r in flagged if "client_atom_only_server_row" in r["flags"]]
    if strict and blocking:
        print("  BLOCK client 原子只写了纯服务端占位行: %s"
              % ", ".join(r["atom"] for r in blocking))
        return 1
    return 0


def _split_atom_blocks(text: str) -> tuple[str, dict[str, str]]:
    r"""按设计产物的 `### \`需求点\`` 切分；返回 (header, {atom_id: block})。"""
    text = text.lstrip("\ufeff")
    matches = list(re.finditer(r"(?m)^###\s+`(" + L.CARD_ID + r")`", text))
    if not matches:
        return text.rstrip() + "\n", {}
    header = text[:matches[0].start()].rstrip() + "\n\n"
    blocks: dict[str, str] = {}
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        blocks[match.group(1)] = text[match.start():end].rstrip() + "\n"
    return header, blocks


def _fragment_outputs(frag_dir: Path) -> list[Path]:
    return sorted(
        p for p in frag_dir.glob("*.md")
        if not p.name.endswith(".spec.md") and p.name != "_probe.md"
    )


def cmd_merge_fragments(mod: Path, stage_id: str, write: bool, fragments_dir: str = "") -> int:
    """把需求点片段按 index 顺序合并成 stage 文件，并重算文件头/标记。

    - 全部需求点都有片段：整份重建；
    - 只有部分需求点有片段：以现有 stage 为底，按需求点覆盖（定向重跑）。
    """
    stages = [s for s in (S.build_stage_index(mod).get("stages") or []) if isinstance(s, dict)]
    stage = next((s for s in stages if str(s.get("id")) == stage_id), None)
    if stage is None:
        print("FAIL 未知 stage=%s" % stage_id)
        return 2
    frag_dir = Path(fragments_dir) if fragments_dir else _fragment_dir(mod, stage_id)
    if not frag_dir.is_absolute():
        from bootstrap import resolve_workspace_path
        frag_dir = resolve_workspace_path(str(frag_dir))
    frags = _fragment_outputs(frag_dir)
    if not frags:
        print("FAIL 没有片段：%s" % frag_dir)
        return 2
    expected = _design_atom_ids(stage)
    excluded = int(stage.get("server_atom_count") or 0)
    out = mod / str(stage.get("output_file"))
    existing = L.read_text(out) if out.is_file() else ""
    frag_blocks: dict[str, str] = {}
    for path in frags:
        _header, blocks = _split_atom_blocks(L.read_text(path))
        if path.stem in expected and path.stem not in blocks:
            print("FAIL 片段文件名与内容需求点不一致：%s -> %s" % (path.stem, sorted(blocks)))
            return 2
        for key, block in blocks.items():
            if key not in expected:
                print("FAIL 片段与 index 不一致：多=[%s]" % key)
                return 2
            if key in frag_blocks:
                print("FAIL 多个片段重复需求点：%s（%s）" % (key, path.name))
                return 2
            frag_blocks[key] = block
    if existing:
        header, blocks = _split_atom_blocks(existing)
        blocks.update(frag_blocks)
    else:
        header, blocks = "", dict(frag_blocks)
    missing = [f for f in expected if f not in blocks]
    if missing:
        print("FAIL 片段与 index 不一致：缺=%s" % missing)
        return 2
    body = "\n".join(blocks[f] for f in expected if f in blocks)
    parsed = {"stage_id": stage_id, "atoms": {}}
    tmp_probe = "\n".join([body]) + "\n"
    # 用 parse 从 body 里取 atoms（标题与链路都在片段里）
    probe_path = frag_dir / "_probe.md"
    probe_path.write_text(tmp_probe, encoding="utf-8")
    try:
        parsed = S.parse_stage_file(probe_path)
    finally:
        probe_path.unlink(missing_ok=True)
    parsed["stage_id"] = stage_id
    total_atoms = int(stage.get("design_atom_count") or 0)
    if not header.strip():
        header = "\n".join(_render_header(stage_id, str(stage.get("name") or ""),
                                          [a for a, atom in (parsed.get("atoms") or {}).items()
                                           if any(c.get("attr") == "新增" for c in (atom.get("chain") or []))],
                                          total_atoms, excluded,
                                          str(stage.get("source_file") or ""))) + "\n\n"
    text = "\ufeff" + header + body
    requirements = {aid: S.requirement_fields_from_card(card)
                    for aid, card in S.load_spec_cards(mod).items()}
    text = _normalize_text(text, parsed, excluded, str(stage.get("source_file") or ""),
                           requirements)
    print("merge: %d 片段 -> %s（%d 原子）" % (len(frags), out,
                                               len(parsed.get("atoms") or {})))
    if write:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8", newline="\n")
        print("WROTE %s" % out)
    return 0


def _write_md(path: Path, title: str, gaps: list[dict], extra: list[str] | None = None) -> None:
    lines = ["# " + title, "", "- 结论: " + ("存在缺口" if gaps else "无缺口"),
             "- 缺口数: %d" % len(gaps), ""]
    if extra:
        lines += extra + [""]
    lines += ["## 缺口", ""]
    if gaps:
        for g in gaps:
            lines.append("- (%s) %s" % (g["kind"], g["detail"]))
    else:
        lines.append("无")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def _check(mod: Path) -> tuple[list[dict], dict]:
    return S.check_stages(mod)


def cmd_check(mod: Path, strict: bool) -> int:
    gaps, stats = _check(mod)
    out = mod / "blueprint/runtime/client_stage_check.json"
    _write_json(out, {"version": 1, "module": mod.name, "stats": stats, "gaps": gaps})
    _write_md(out.with_suffix(".md"), "客户端 0-stage 检查", gaps,
              ["- stage: %d" % stats["stages"], "- 原子: %d" % stats["atoms"],
               "- 客户端原子: %d" % stats["client_atoms"],
               "- 排除服务端原子: %d" % stats.get("server_atoms_excluded", 0),
               "- 需求流程变更: %d" % stats["delta_steps"], "- 变更实现: %d" % stats.get("how_flows", 0),
               "- 链路行: %d" % stats.get("chain_rows", 0), "- 新增行: %d" % stats.get("new_rows", 0)])
    for g in gaps:
        print("  GAP %s  %s" % (g["kind"], g["detail"]))
    print("结论：%s（gaps=%d）" % ("通过" if not gaps else "存在缺口", len(gaps)))
    print("READ %s" % out)
    return 1 if (strict and gaps) else 0


def cmd_accept(mod: Path) -> int:
    pending = S.unmerged_fragments(mod)
    if pending:
        for item in pending:
            print("BLOCK 未合并片段 stage=%s：%s" % (item["stage"], "、".join(item["files"])))
        print("先跑 pool.merge_after 里的 merge-fragments，再 accept")
        return 1
    gaps, stats = _check(mod)
    if gaps:
        print("BLOCK stage check gaps=%d，先修再 accept" % len(gaps))
        return 1
    data = S.accept_stage(mod)
    try:
        filters = S.write_all_module_filters(mod)
    except Exception as exc:
        print("FAIL filter generation: %s" % exc)
        return 1
    # 过滤产物成功后才记增量缓存，避免 accept 半途失败却把 stage 标成 fresh
    cmd_mark_done(mod, "", True)
    print("OK stage-done %s" % data)
    print("READ %s" % S.stage_done_path(mod))
    print("READ %s" % (S.filter_dir(mod) / ".filter-done"))
    for name, item in filters["modules"].items():
        print("READ %s" % (mod / item["md"]))
    return 0


def cmd_verify_done(mod: Path, strict: bool) -> int:
    ok, detail = S.verify_stage_done(mod)
    out = mod / "blueprint/runtime/client_stage_done_check.json"
    _write_json(out, {"version": 1, "ok": bool(ok), "detail": detail})
    print(("OK " if ok else "FAIL ") + detail)
    print("READ %s" % out)
    return 0 if ok or not strict else 1


def cmd_module_check(mod: Path, module: str, strict: bool) -> int:
    gaps, stats = S.check_modules(mod, None if module in ("all", "") else module)
    out = mod / "blueprint/runtime/client_stage_module_check.json"
    _write_json(out, {"version": 1, "module": mod.name, "target": module,
                      "stats": stats, "gaps": gaps})
    _write_md(out.with_suffix(".md"), "客户端模块文档覆盖检查", gaps,
              ["- 模块: %s" % module, "- 覆盖行: %d" % stats["coverage"],
               "- 变更行: %d" % stats["changes"]])
    for g in gaps:
        print("  GAP %s  %s" % (g["kind"], g["detail"]))
    print("结论：%s（gaps=%d）" % ("通过" if not gaps else "存在缺口", len(gaps)))
    print("READ %s" % out)
    return 1 if (strict and gaps) else 0


def cmd_change_check(mod: Path, strict: bool) -> int:
    path = mod / "blueprint/runtime/client_change_set.yaml"
    if not path.is_file():
        gaps = [{"kind": "change_set_missing", "detail": str(path)}]
        changes = []
    else:
        data = L.read_yaml(path)
        changes = data.get("changes") or []
        index = S.build_stage_index(mod)
        atom_meta = {a["id"]: a for s in index["stages"] for a in s["atoms"]}
        gaps = []
        seen: set[str] = set()
        for c in changes:
            atom = str(c.get("atom") or "")
            if atom:
                seen.add(atom)
                meta = atom_meta.get(atom)
                if not meta:
                    gaps.append({"kind": "change_atom_unknown", "detail": "%s 不在 stage 索引" % atom})
                    continue
                # 阶段以原卡所在 ST 为准。A-FOLLOW-01 这种编号拆不出阶段号。
                expected_stage = S._stage_of(atom, index)
                if (c.get("stage") or "") != expected_stage:
                    gaps.append({"kind": "change_stage_mismatch",
                                 "detail": "%s stage=%s，期望 %s" % (atom, c.get("stage") or "空", expected_stage or "空")})
                # 原卡没有 ### FP 时索引和变更行都是空，空对空不是缺口。
                if (c.get("fp") or "") != (meta.get("fp") or ""):
                    gaps.append({"kind": "change_fp_mismatch",
                                 "detail": "%s fp=%s，期望 %s" % (atom, c.get("fp") or "空", meta.get("fp") or "空")})
            elif not c.get("shared"):
                gaps.append({"kind": "change_atom_missing",
                             "detail": "%s/%s 缺 atom 且未标 shared" % (c.get("doc"), c.get("row"))})
        for atom in sorted(S.changed_atoms(mod)):
            if atom not in seen:
                gaps.append({"kind": "change_atom_missing",
                             "detail": "%s 有新增/修改/删除步骤，但无 change set 行" % atom})
    out = mod / "blueprint/runtime/client_stage_change_check.json"
    _write_json(out, {"version": 1, "module": mod.name, "changes": len(changes), "gaps": gaps})
    _write_md(out.with_suffix(".md"), "客户端 change set 原子覆盖检查", gaps,
              ["- change 行: %d" % len(changes)])
    for g in gaps:
        print("  GAP %s  %s" % (g["kind"], g["detail"]))
    print("结论：%s（gaps=%d）" % ("通过" if not gaps else "存在缺口", len(gaps)))
    print("READ %s" % out)
    return 1 if (strict and gaps) else 0


def cmd_verify_filter(mod: Path, module: str, strict: bool) -> int:
    target = None if module in ("all", "") else module
    ok, detail = S.verify_module_filters(mod, target)
    print(("OK " if ok else "FAIL ") + detail)
    return 0 if ok or not strict else 1


def _render_header(stage_id: str, title: str, changed: list[str], total: int,
                   excluded: int = 0, source: str = "") -> list[str]:
    """按 publish 模板重算文件头（断言版本 + 有改动原子汇总 + 服务端排除统计）。"""
    if not source:
        source = "brief/stages/spec_stage_%s.md" % stage_id
    lines = [
        "# %s（客户端设计）" % title if title else "# 客户端设计",
        "",
        "> 阶段 ID：`%s` ｜ 来源：`%s`" % (stage_id, source),
        "> 断言版本：2",
    ]
    if total == 0:
        if excluded:
            lines.append("> 本阶段无客户端原子项（排除服务端原子 %d 个，需求见 brief）。" % excluded)
        else:
            lines.append("> 本阶段无原子项。")
    elif changed:
        listed = "、".join("`%s`" % a for a in changed)
        lines.append("> 有改动原子：%s（共 %d 个）；其余 %d 个为无改动。"
                     % (listed, len(changed), max(0, total - len(changed))))
    else:
        lines.append("> 本阶段 %d 个原子均无改动。" % total)
    if excluded and total > 0:
        lines.append("> 排除服务端原子：%d 个（不在客户端设计范围，需求见 brief）。" % excluded)
    lines.append("> 结构：无改动原子 = 原子需求 + 实现方式 + 链路；有改动原子 = 原子需求 + 实现方式 + "
                 "断言与依赖 + 链路 + 机器契约。`归属`：`新增` = 本次要改这个方法的方法体；"
                 "`基座` = 这一行的行为该方法已经会做。整张原子标无改动仅当原卡差异为「无」"
                 "且验收与基座方法现有表现一致。")
    lines.append("> 每个原子标题带变更标记：`〔无改动〕` / `〔有改动：N〕`；"
                 "`变更` 行与链路 `归属=新增` 行数一致。下游先读标记，`无改动` 直接跳过。")
    lines.append("> 同一原子内的重复链路按首个 `类/方法` 合并；"
                 "`实现方式` 汇总客户端职责、相关链路、本次改动与本地落点。")
    lines.append("> 分类口径：cmd/define/game-data/protocol 为数据与协议；ui 为 FGUI 资源/交付；"
                 "interaction 为实际交互代码；none 为纯服务端。")
    return lines


def _source_in_text(lines: list[str]) -> str:
    for line in lines:
        match = re.search(r"来源：`([^`]+)`", line)
        if match:
            return match.group(1)
    return ""


_REQ_ROW = re.compile(
    r"^\|\s*(触发条件|客户端交互|限制禁止|异常重连|职责域|验收)\s*\|")


def _normalize_text(text: str, parsed: dict, excluded: int = 0, source: str = "",
                    requirements: dict | None = None) -> str:
    """重算文件头、变更标记，并按 brief 转写原子需求六格。"""
    atoms = parsed.get("atoms") or {}
    if not atoms:
        return text
    bom = "\ufeff" if text.startswith("\ufeff") else ""
    if bom:
        text = text[1:]
    flags: dict[str, int] = {}
    for atom_id, atom in atoms.items():
        flags[atom_id] = sum(1 for c in (atom.get("chain") or []) if c.get("attr") == "新增")
    changed = [a for a in atoms if flags.get(a, 0) > 0]
    lines = text.splitlines()

    # 1) 文件头：删掉旧的三行汇总，重新插在标题后
    drop_prefixes = ("> 阶段 ID：", "> 断言版本", "> 有改动原子：", "> 本阶段",
                     "> 排除服务端原子：",
                     "> 结构：", "> 每个原子标题带变更标记", "> 同一原子内的重复链路", "> 分类口径：")
    body = [ln for ln in lines if not ln.startswith(drop_prefixes)]
    title = ""
    for ln in body:
        if ln.startswith("# "):
            title = ln[2:].replace("（客户端设计）", "").strip()
            break
    header = _render_header(str(parsed.get("stage_id") or ""), title, changed, len(atoms),
                            excluded, source or _source_in_text(lines))
    insert_at = 0
    for i, ln in enumerate(body):
        if ln.startswith("# "):
            insert_at = i + 1
            break
    while insert_at < len(body) and body[insert_at].strip() == "":
        insert_at += 1
    body[insert_at:insert_at] = header[1:] + [""]
    lines = body

    # 头部区域只留一个空行，避免插入后出现连续空行（不影响正文/代码块）
    first_section = next((i for i, ln in enumerate(lines) if ln.startswith("## ")), len(lines))
    head, rest = lines[:first_section], lines[first_section:]
    collapsed: list[str] = []
    for ln in head:
        if ln.strip() == "" and collapsed and collapsed[-1].strip() == "":
            continue
        collapsed.append(ln)
    lines = collapsed + rest

    # 2) 原子标题标记 + 变更行
    current = ""
    for i, ln in enumerate(lines):
        if ln.startswith("### ") and "`" in ln:
            m = re.search(r"`(" + L.CARD_ID + r")`", ln)
            current = m.group(1) if m else ""
            n = flags.get(current, 0)
            head, sep, tail = ln.partition("`")
            rest = tail
            _id, sep2, after = rest.partition("`")
            after = re.sub(r"〔[^〕]*〕\s*$", "", after).rstrip()
            lines[i] = "%s%s%s%s%s〔%s〕" % (head, sep, _id, sep2, after,
                                            "无改动" if n == 0 else "有改动：%d" % n)
            continue
        if current and ln.strip().startswith("| 变更 |"):
            n = flags.get(current, 0)
            value = ("无（全部为基座，可跳过）" if n == 0
                     else "有：%d 条新增/修改链路（见链路 `归属=新增` 行）" % n)
            lines[i] = "| 变更 | %s |" % value
            continue
        row = _REQ_ROW.match(ln.strip())
        if current and row and requirements and current in requirements:
            value = (requirements.get(current) or {}).get(row.group(1)) or ""
            if value:
                lines[i] = "| %s | %s |" % (row.group(1), value)
    return bom + "\n".join(lines) + "\n"


def cmd_normalize(mod: Path, stage_id: str, write: bool) -> int:
    stage_files = sorted(S.stage_dir(mod).glob("spec_stage_*.md"))
    if stage_id:
        stage_files = [p for p in stage_files if stage_id in p.stem]
        if not stage_files:
            print("FAIL 未找到 stage=%s" % stage_id)
            return 2
    changed_files, total_atoms, total_changed = [], 0, 0
    index = S.build_stage_index(mod)
    excluded_by_stage = {str(s.get("id")): int(s.get("server_atom_count") or 0)
                         for s in (index.get("stages") or [])}
    source_by_stage = {str(s.get("id")): str(s.get("source_file") or "")
                       for s in (index.get("stages") or [])}
    requirements = {aid: S.requirement_fields_from_card(card)
                    for aid, card in S.load_spec_cards(mod).items()}
    for path in stage_files:
        parsed = S.parse_stage_file(path)
        if parsed.get("format") != "atom":
            continue
        text = L.read_text(path)
        stage_key = str(parsed.get("stage_id") or "")
        excluded = excluded_by_stage.get(stage_key, 0)
        new = _normalize_text(text, parsed, excluded, source_by_stage.get(stage_key, ""),
                              requirements)
        changed = [a for a, atom in (parsed.get("atoms") or {}).items()
                   if sum(1 for c in (atom.get("chain") or []) if c.get("attr") == "新增") > 0]
        total_atoms += len(parsed.get("atoms") or {})
        total_changed += len(changed)
        if new != text:
            changed_files.append(path.name)
            if write:
                path.write_text(new, encoding="utf-8", newline="\n")
    print("normalize: stage=%d 原子=%d 有改动=%d 变化=%d write=%s"
          % (len(stage_files), total_atoms, total_changed, len(changed_files), write))
    for name in changed_files:
        print("  %s" % name)
    return 0


_PRUNE_ATOM_HEAD = re.compile(r"(?m)^###\s+`(" + L.CARD_ID + r")`")
_PRUNE_FP_HEAD = re.compile(r"(?m)^##\s+`(FP-ST-[A-Za-z0-9-]+)`")


def _drop_server_atoms(lines: list[str], server_atoms: set[str]) -> list[str]:
    """丢掉 `### AT-*` 中职责域=server 的整个原子块。"""
    out: list[str] = []
    skipping = False
    for line in lines:
        if line.startswith("### "):
            match = _PRUNE_ATOM_HEAD.match(line)
            skipping = bool(match and match.group(1) in server_atoms)
        elif line.startswith("## ") and not line.startswith("### "):
            skipping = False
        if not skipping:
            out.append(line)
    return out


def _prune_stage_text(text: str, server_atoms: set[str],
                      all_fps: set[str], design_fps: set[str]) -> str:
    """剔除 server 原子块与不含 client/both 原子的 FP 分组（确定性，不做内容判断）。"""
    lines = text.lstrip("\ufeff").splitlines()
    sections: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        if _PRUNE_FP_HEAD.match(line):
            if current:
                sections.append(current)
            current = [line]
        else:
            current.append(line)
    if current:
        sections.append(current)
    out: list[str] = []
    for section in sections:
        head = section[0] if section else ""
        match = _PRUNE_FP_HEAD.match(head)
        # 只丢弃本 stage 已知且没有 client/both 原子的 FP；未知 FP 留给 check 报。
        if match and match.group(1) in all_fps and match.group(1) not in design_fps:
            continue
        out.extend(_drop_server_atoms(section, server_atoms))
    return "\n".join(out).strip("\n") + "\n"


def cmd_prune_server(mod: Path, stage_id: str, write: bool) -> int:
    """按 brief duty 把 server 原子从客户端 stage 正文中剔除（存量迁移）。"""
    index = S.build_stage_index(mod)
    stages = [s for s in (index.get("stages") or [])
              if not stage_id or str(s.get("id")) == stage_id]
    if not stages:
        print("FAIL 未找到 stage=%s" % stage_id)
        return 2
    touched = 0
    runtime = mod / "blueprint/runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    for stage in stages:
        sid = str(stage.get("id"))
        path = S.stage_dir(mod) / Path(str(stage.get("output_file"))).name
        if not path.is_file():
            continue
        parsed = S.parse_stage_file(path)
        if parsed.get("format") != "atom":
            continue
        server_atoms = {a["id"] for a in (stage.get("atoms") or []) if not a.get("design")}
        all_fps = {str(f.get("id")) for f in (stage.get("features") or [])}
        design_fps = {str(f.get("id")) for f in (stage.get("features") or [])
                      if int(f.get("design_atom_count") or 0) > 0}
        excluded = int(stage.get("server_atom_count") or 0)
        text = L.read_text(path)
        pruned = _prune_stage_text(text, server_atoms, all_fps, design_fps)
        probe = runtime / "_prune_probe.md"
        probe.write_text(pruned, encoding="utf-8")
        try:
            reparsed = S.parse_stage_file(probe)
        finally:
            probe.unlink(missing_ok=True)
        if reparsed.get("atoms"):
            requirements = {aid: S.requirement_fields_from_card(card)
                            for aid, card in S.load_spec_cards(mod).items()}
            new = _normalize_text(pruned, reparsed, excluded, str(stage.get("source_file") or ""),
                                  requirements)
        else:
            title = ""
            for line in pruned.splitlines():
                if line.startswith("# "):
                    title = line[2:].replace("（客户端设计）", "").strip()
                    break
            header = _render_header(sid, title, [], 0, excluded, str(stage.get("source_file") or ""))
            new = "\ufeff" + "\n".join(header) + "\n"
        before = len(parsed.get("atoms") or {})
        after = len(reparsed.get("atoms") or {})
        if new != text:
            touched += 1
            print("  %s atoms %d -> %d（排除 server %d）" % (path.name, before, after, excluded))
            if write:
                path.write_text(new, encoding="utf-8", newline="\n")
    print("prune-server: stage=%d 变化=%d write=%s" % (len(stages), touched, write))
    return 0


def cmd_show_atom(mod: Path, atom_id: str) -> int:
    text = S.show_atom(mod, atom_id)
    if not text:
        print("FAIL atom %s not found" % atom_id)
        return 1
    print(text)
    return 0


def cmd_show_spec(mod: Path, atom_id: str) -> int:
    text = S.show_spec_card(mod, atom_id)
    if not text:
        print("FAIL spec card %s not found" % atom_id)
        return 1
    print(text)
    return 0


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="blueprint 客户端 0-stage 工具")
    p.add_argument("command", choices=("check", "accept", "verify-done",
                                       "module-check", "change-check",
                                       "verify-filter", "show-atom", "show-spec", "packet",
                                       "normalize", "merge-fragments", "mark-done", "coverage",
                                       "atoms", "prune-server"))
    p.add_argument("--module-dir", required=True)
    p.add_argument("--module", default="all")
    p.add_argument("--atom", default="")
    p.add_argument("--stage", default="")
    p.add_argument("--out-dir", default="")
    p.add_argument("--all-stages", action="store_true")
    p.add_argument("--fp", default="", help="只导出该需求点片段包，值为该片段第一张 `####` 卡号")
    p.add_argument("--fragments-dir", default="", help="合并时的片段目录（缺省 runtime/stages/<ST>）")
    p.add_argument("--out", default="", help="coverage/atoms 报告输出路径")
    p.add_argument("--for-skill", default="", help="atoms 用：写码 skill 名")
    p.add_argument("--strict", action="store_true")
    p.add_argument("--write", action="store_true")
    args = p.parse_args(argv)
    mod = L.module_dir(args.module_dir)
    if args.command == "packet":
        return cmd_packet(mod, args.stage, args.out_dir, args.all_stages, args.fp)
    if args.command == "merge-fragments":
        return cmd_merge_fragments(mod, args.stage, args.write, args.fragments_dir)
    if args.command == "mark-done":
        return cmd_mark_done(mod, args.stage, args.all_stages)
    if args.command == "coverage":
        return cmd_coverage(mod, args.out, args.strict)
    if args.command == "atoms":
        return cmd_atoms(mod, args.for_skill, args.out)
    if args.command == "normalize":
        return cmd_normalize(mod, args.stage, args.write)
    if args.command == "prune-server":
        return cmd_prune_server(mod, args.stage, args.write)
    if args.command == "check":
        return cmd_check(mod, args.strict)
    if args.command == "accept":
        return cmd_accept(mod)
    if args.command == "verify-done":
        return cmd_verify_done(mod, args.strict)
    if args.command == "module-check":
        return cmd_module_check(mod, args.module, args.strict)
    if args.command == "verify-filter":
        return cmd_verify_filter(mod, args.module, args.strict)
    if args.command == "show-atom":
        return cmd_show_atom(mod, args.atom)
    if args.command == "show-spec":
        return cmd_show_spec(mod, args.atom)
    return cmd_change_check(mod, args.strict)


if __name__ == "__main__":
    sys.exit(main())
