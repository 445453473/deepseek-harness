# -*- coding: utf-8 -*-
"""组合谓词：解析、逐字写法、蕴含规范化、比较、家族判别、候选、建议、多卡交集、牌面检查。

键 / 域 / 蕴含 / 家族 / 关系 / 牌面记号全部读知识库组合词表（D36）；
本模块只做机械比较，不替 Agent 决策。"""
from __future__ import annotations

import itertools
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from core import artifacts, kbmd, markdown, paths

VOCAB_NAME = "composition-vocab.md"
TABLE_NAME = "composition.md"
TABLE_SECTION = "组合"
IGN = "IGN"
OR = " 或 "
SEP = "; "
SUGGESTIONS = ("exact", "new")
_STD_GROUPS = 4  # 3n+2 牌型的 n（面子组数），与人数无关
TABLE_COLUMNS = ("semantic_key", "fan_id", "fan_name", "family", "composition", "relation", "desc", "cards",
                 "source", "status")
_PART_RE = re.compile(r"^([a-z_]+)(>=|<=|=)(.+)$")
_KEY_RE = re.compile(r"^[a-z0-9_-]+(?:@[A-Za-z0-9_-]+=[A-Za-z0-9_-]+)?$")
_CARD_ID_RE = re.compile(r"\b[A-Z]{2}-FAN-[A-Z0-9_]+(?:-[A-Z0-9]+)*\b")


class Vocab:
    def __init__(self, path: Path):
        self.path = path
        doc = kbmd.parse(artifacts.read_text(path))
        self.keys: list[str] = []
        self.domain: dict[str, list[Any]] = {}
        self.numeric: set[str] = set()
        for row in kbmd.table(doc, "键", columns=("key", "type", "domain")):
            key, dom = row["key"], row["domain"]
            self.keys.append(key)
            if row["type"] == "整数":
                lo, hi = (int(x) for x in dom.split("-"))
                self.domain[key] = list(range(lo, hi + 1))
                self.numeric.add(key)
            else:
                self.domain[key] = kbmd.multi(dom)
        self.implications: list[tuple[dict[str, set], str, Any]] = []
        for row in kbmd.table(doc, "蕴含", columns=("premise", "type", "implies")):
            premise = self._atoms(row["premise"])
            if row["type"] == "不适用":
                self.implications.append((premise, "ign", kbmd.multi(row["implies"])))
            else:
                self.implications.append((premise, "narrow", self._atoms(row["implies"])))
        self.families: list[dict[str, Any]] = []
        for row in kbmd.table(doc, "家族", columns=("priority", "family_id", "predicate")):
            pred = row["predicate"]
            self.families.append({
                "id": row["family_id"], "name": row.get("family", ""),
                "priority": int(row["priority"]), "predicate": pred,
                "example": row.get("example", "") or "",
                "clauses": [c.split(SEP) for c in pred.split(OR)],
            })
        self.family_ids = [f["id"] for f in self.families]
        rel = kbmd.table(doc, "关系", columns=("form", "key"))
        self.relations = tuple(r["form"] for r in rel)
        self.relation_form = {r["key"]: r["form"] for r in rel}
        self.relation_targets = {
            r["target"] for r in kbmd.table(doc, "关系靶", columns=("target", "meaning"), required=False)
            if r.get("target")
        }
        self.face = kbmd.kv(doc, "牌面记号")
        self.number_whitelist = [r["value"] for r in kbmd.table(doc, "数字白名单", required=False)]

    # ── 原子 ────────────────────────────────────────────────────────────
    def values(self, key: str, op: str, raw: str) -> list[Any]:
        dom = self.domain[key]
        if raw.startswith("{") and raw.endswith("}"):
            vals: list[Any] = raw[1:-1].split(",")
        elif key in self.numeric and re.fullmatch(r"\d+-\d+", raw):
            a, b = (int(x) for x in raw.split("-"))
            vals = list(range(a, b + 1))
        else:
            vals = [raw]
        if key in self.numeric:
            vals = [int(v) for v in vals]
            if op == ">=":
                vals = [d for d in dom if d >= vals[0]]
            elif op == "<=":
                vals = [d for d in dom if d <= vals[0]]
        elif op != "=":
            raise ValueError("非数值键不可用 %s: %s" % (op, key))
        bad = [v for v in vals if v not in dom]
        if bad:
            raise ValueError("词表外值 %s=%s" % (key, ",".join(str(b) for b in bad)))
        return vals

    def _atoms(self, text: str) -> dict[str, set]:
        out: dict[str, set] = {}
        for part in text.split(SEP):
            m = _PART_RE.match(part)
            if not m or m.group(1) not in self.domain:
                raise ValueError("词表内部写法非法: %s" % part)
            out[m.group(1)] = set(self.values(*m.groups()))
        return out

    def full(self, key: str) -> set:
        return set(self.domain[key])


def vocab_path() -> Path | None:
    """组合词表路径（与 sources lock 同源）。"""
    from core import type_plugins

    p = paths.KB_ROOT / "_common" / type_plugins.fan_name() / VOCAB_NAME
    return p if p.is_file() else None


def feature_dir() -> str:
    from core import type_plugins

    return type_plugins.fan_name()


@lru_cache(maxsize=4)
def _vocab(path: str, mtime: float) -> Vocab:
    return Vocab(Path(path))


def vocab() -> Vocab:
    p = vocab_path()
    if p is None:
        raise FileNotFoundError("知识库缺组合词表 %s" % VOCAB_NAME)
    return _vocab(str(p), p.stat().st_mtime)


# ── 解析 / 规范化 / 渲染 ─────────────────────────────────────────────────

def parse(text: str, v: Vocab | None = None) -> tuple[dict[str, set], list[str]]:
    """→ (写出的键 → 取值集合, 问题)。"""
    v = v or vocab()
    out: dict[str, set] = {}
    probs: list[str] = []
    text = str(text or "")
    if text != text.strip() or "；" in text:
        probs.append("首尾空格或全角分号")
    last = -1
    for part in text.split(SEP) if text else []:
        m = _PART_RE.match(part)
        if not m:
            probs.append("组合写法非法: %s" % part)
            continue
        key, op, raw = m.groups()
        if key not in v.domain:
            probs.append("组合键不在词表: %s" % key)
            continue
        pos = v.keys.index(key)
        if pos <= last:
            probs.append("组合键须按词表顺序且不重复: %s" % key)
        last = max(last, pos)
        if raw == "*":
            probs.append("禁止 %s=*" % key)
            continue
        try:
            out[key] = set(v.values(key, op, raw))
        except ValueError as e:
            probs.append(str(e))
    return out, probs


def normalize(raw: dict[str, set], v: Vocab | None = None, *, no_cai: bool = False) -> dict[str, Any]:
    """全键 → 取值集合或 IGN（不适用）；蕴含补全到不动点。"""
    v = v or vocab()
    c: dict[str, Any] = {k: v.full(k) for k in v.keys}
    c.update({k: set(s) for k, s in raw.items()})
    if no_cai and "cai" in c:
        c["cai"] = c["cai"] & {0}
    for _ in range(len(v.implications) + 1):
        changed = False
        for premise, kind, implied in v.implications:
            if not all(c[k] != IGN and c[k] <= s for k, s in premise.items()):
                continue
            if kind == "ign":
                for k in implied:
                    if c[k] != IGN:
                        c[k], changed = IGN, True
            else:
                for k, s in implied.items():
                    if c[k] != IGN and not c[k] <= s:
                        c[k], changed = c[k] & s, True
        if not changed:
            break
    return c


def _fmt(v: Vocab, key: str, s: set) -> str:
    vals = [d for d in v.domain[key] if d in s]
    if key in v.numeric:
        dom = v.domain[key]
        if len(vals) == 1:
            return "=%d" % vals[0]
        if vals == list(range(vals[0], vals[-1] + 1)):
            if vals[-1] == dom[-1]:
                return ">=%d" % vals[0]
            if vals[0] == dom[0]:
                return "<=%d" % vals[-1]
            return "=%d-%d" % (vals[0], vals[-1])
        return "={%s}" % ",".join(str(x) for x in vals)
    return "=%s" % vals[0] if len(vals) == 1 else "={%s}" % ",".join(vals)


def render(c: dict[str, Any], v: Vocab | None = None) -> str:
    """规范串：省略全域、不适用与被前面键蕴含的值。"""
    v = v or vocab()
    parts: list[str] = []
    done: dict[str, set] = {}
    for key in v.keys:
        cur = c[key]
        if cur == IGN or cur == v.full(key) or cur == normalize(done, v)[key]:
            continue
        parts.append(key + _fmt(v, key, cur))
        done[key] = cur
    return SEP.join(parts)


def form_problems(text: str, v: Vocab | None = None) -> list[str]:
    """逐字写法：解析 → 规范化 → 重渲染须与原文相同。"""
    v = v or vocab()
    raw, probs = parse(text, v)
    if probs:
        return probs
    want = render(normalize(raw, v), v)
    return [] if want == text else ["组合非规范，应为 `%s`" % want]


def relation_problems(text: str, v: Vocab | None = None) -> list[str]:
    """关系写法 + 靶：须以登记关系形开头；`:` 后每项 ∈ 关系靶 或 语义键形 `[a-z0-9_-]+`。"""
    v = v or vocab()
    probs: list[str] = []
    for p in str(text or "").split(SEP):
        if not p:
            continue
        if not p.startswith(v.relations):
            probs.append("关系须以 %s 开头: %s" % ("/".join(v.relations), p))
            continue
        _, sep, rest = p.partition(":")
        if not sep:
            continue
        for ref in (x for x in re.split(r"[,+]", rest) if x):
            if ref in v.relation_targets or _KEY_RE.match(ref):
                continue
            probs.append("关系靶未登记或非语义键: %s" % ref)
    return probs


def relation_refs(text: str) -> list[str]:
    out: list[str] = []
    for part in str(text or "").split(SEP):
        _, sep, rest = part.partition(":")
        if sep:
            out += [x for x in re.split(r"[,+]", rest) if x]
    return out


# 加成阶语义键 → 禁止出现在关系靶中的方法键（见 ladder fan-stages）
STAGE_RELATION_FORBIDDEN: dict[str, frozenset[str]] = {
    "qianggang-bonus": frozenset({"qianggang"}),
}


def stage_relation_key_problems(hung_semantic_keys: set[str] | list[str],
                                relation: str) -> list[str]:
    """挂加成阶时，关系不得引用对应方法键（须用 `主型` 或其他语义键）。"""
    refs = set(relation_refs(relation))
    keys = set(hung_semantic_keys)
    out: list[str] = []
    for stage_key, forbidden in STAGE_RELATION_FORBIDDEN.items():
        hit = sorted(refs & forbidden)
        if stage_key in keys and hit:
            out.append("挂阶语义键 %s 时关系禁止引用方法键 %s（用 主型 或其他语义键）"
                       % (stage_key, "、".join(hit)))
    return out


# ── 家族 ─────────────────────────────────────────────────────────────────

def _atom(v: Vocab, atom: str, raw: dict[str, set], c: dict[str, Any], seen: tuple[str, ...]) -> bool:
    if atom.startswith("!@"):
        return not judge(atom[2:], raw, v, c, seen)
    if atom.startswith("@"):
        return judge(atom[1:], raw, v, c, seen)
    key, _, val = atom.partition("=")
    if key == "only":
        allowed = set(val.strip("{}").split(","))
        return bool(raw) and set(raw) <= allowed
    m = _PART_RE.match(atom)
    k, op, val = m.groups()
    cur = c[k]
    return cur != IGN and cur != v.full(k) and cur <= set(v.values(k, op, val))


def judge(fid: str, raw: dict[str, set], v: Vocab | None = None, c: dict[str, Any] | None = None,
          seen: tuple[str, ...] = ()) -> bool:
    """家族 fid 的判别对组合是否成立。"""
    v = v or vocab()
    c = c if c is not None else normalize(raw, v)
    fam = next((f for f in v.families if f["id"] == fid), None)
    if fam is None or fid in seen:
        return False
    return any(all(_atom(v, a, raw, c, seen + (fid,)) for a in clause) for clause in fam["clauses"])


def families_of(raw: dict[str, set], v: Vocab | None = None) -> list[str]:
    v = v or vocab()
    c = normalize(raw, v)
    return [f["id"] for f in v.families if judge(f["id"], raw, v, c)]


def family_of(raw: dict[str, set], v: Vocab | None = None) -> str:
    fams = families_of(raw, v)
    return fams[0] if fams else ""


# ── 比较 ─────────────────────────────────────────────────────────────────

def show(v: Vocab, key: str, s: Any) -> str:
    if s == IGN:
        return "—"
    if s == v.full(key):
        return "*"
    return _fmt(v, key, s).lstrip("=")


def compare(req: dict[str, Any], kb: dict[str, Any], v: Vocab | None = None) -> list[dict[str, str]]:
    """逐键集合比较（KB → 需求）：相等不列；收紧 / 放宽 / 冲突 / 交叉。"""
    v = v or vocab()
    out = []
    for k in v.keys:
        a, b = req[k], kb[k]
        if IGN in (a, b) or a == b:
            continue
        kind = "收紧" if a < b else "放宽" if a > b else "冲突" if not (a & b) else "交叉"
        out.append({"key": k, "kb": show(v, k, b), "req": show(v, k, a), "kind": kind})
    return out


def entails(specific: dict[str, Any], general: dict[str, Any], v: Vocab | None = None) -> bool:
    """specific 蕴含 general：general 每个约束键上 specific 取值 ⊆ general。"""
    v = v or vocab()
    for k in v.keys:
        g = general[k]
        if g == IGN or g == v.full(k):
            continue
        s = specific[k]
        if s == IGN or not s <= g:
            return False
    return True


def strictly_tighter(a: dict[str, Any], b: dict[str, Any], v: Vocab | None = None) -> bool:
    """a 比 b 更具体（a 蕴含 b，且 b 不蕴含 a）。"""
    v = v or vocab()
    return entails(a, b, v) and not entails(b, a, v)


def signature_fit_problems(req_composition: str, stage_id: str, sig_composition: str,
                           *, covering: list[tuple[str, str]] | None = None,
                           v: Vocab | None = None) -> list[str]:
    """挂阶签名 ⊆ 需求：需求须蕴含签名；且所挂须为覆盖阶中最具体者之一。

    covering: 可选 [(stage_id, sig_composition), ...]；缺省只检本阶 ⊆。
    """
    v = v or vocab()
    raw, probs = parse(req_composition, v)
    if probs:
        return []
    req_n = normalize(raw, v)
    sig_raw, sig_probs = parse(sig_composition, v)
    if sig_probs:
        return ["%s 组合签名非法: %s" % (stage_id, "；".join(sig_probs))]
    sig_n = normalize(sig_raw, v)
    out: list[str] = []
    if not entails(req_n, sig_n, v):
        out.append("%s 组合签名 ⊈ 需求组合（签名 `%s`）" % (stage_id, sig_composition))
        return out
    for oid, ocomp in covering or []:
        if oid == stage_id:
            continue
        oraw, oprobs = parse(ocomp, v)
        if oprobs:
            continue
        other_n = normalize(oraw, v)
        if entails(req_n, other_n, v) and strictly_tighter(other_n, sig_n, v):
            out.append("%s 非最具体覆盖阶（更具体: %s）" % (stage_id, oid))
            break
    return out


def diff_text(diffs: list[dict[str, str]]) -> str:
    return "；".join("%s: %s→%s（%s）" % (d["key"], d["kb"], d["req"], d["kind"]) for d in diffs) or "—"


def intersect(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    return {k: (IGN if IGN in (a[k], b[k]) else a[k] & b[k]) for k in a}


def empty(c: dict[str, Any]) -> bool:
    return any(s != IGN and not s for s in c.values())


# ── 基座组合表 ───────────────────────────────────────────────────────────

def table_path(base: str) -> Path:
    return paths.base_dir(base) / feature_dir() / TABLE_NAME


def bases() -> list[str]:
    fdir = feature_dir()
    if not fdir or not paths.KB_ROOT.is_dir():
        return []
    return [p.name for p in sorted(paths.KB_ROOT.iterdir())
            if p.is_dir() and not p.name.startswith("_") and (p / fdir / TABLE_NAME).is_file()]


def load_table(base: str, v: Vocab | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    """{base}/…/composition.md → 行（含 raw / norm / cards）+ 问题。"""
    v = v or vocab()
    path = table_path(base)
    try:
        rows = kbmd.table(artifacts.read_text(path), TABLE_SECTION, columns=TABLE_COLUMNS[:5])
    except kbmd.KbmdError as e:
        return [], ["%s: %s" % (base, e)]
    out, probs = [], []
    for r in rows:
        key = r.get("semantic_key", "")
        raw, p = parse(r.get("composition", ""), v)
        cards = kbmd.multi(r.get("cards"))
        if not cards:
            # 基座部分行「案例」为 —，卡 ID 写在「来源」
            cards = _CARD_ID_RE.findall("%s %s" % (r.get("source") or "", r.get("desc") or ""))
        row = {**r, "base": base, "raw": raw, "norm": normalize(raw, v) if not p else None,
               "cards": cards, "parse_problems": p}
        out.append(row)
        probs += ["%s/%s: %s" % (base, key, x) for x in p]
    return out, probs


def all_rows(v: Vocab | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    v = v or vocab()
    rows, probs = [], []
    for b in bases():
        r, p = load_table(b, v)
        rows += r
        probs += p
    return rows, probs


def fan_entries(v: Vocab | None = None) -> list[dict[str, Any]]:
    """kb-catalog `fans[]`。"""
    v = v or vocab()
    rows, _ = all_rows(v)
    out = []
    for r in rows:
        if r["norm"] is None:
            continue
        canon = render(r["norm"], v)
        out.append({"base": r["base"], "semantic_key": r.get("semantic_key", ""), "fan_id": r.get("fan_id", ""),
                    "fan_name": r.get("fan_name", ""), "family": r.get("family", ""), "composition": canon,
                    "composition_sha": artifacts.sha256_text(canon), "relations": r.get("relation", ""),
                    "cards": r["cards"], "status": r.get("status", "")})
    return out


# ── 牌面 ─────────────────────────────────────────────────────────────────

def _tiles() -> tuple[set[str], set[str]]:
    """(数牌花色字, 字牌名)：取 game_format tiles.yaml；数牌 = 每门 9 张的花色。"""
    doc = artifacts.read_yaml(paths.TOOL_ROOT / "vendor" / "game_format" / "mahjong" / "tiles.yaml") or {}
    count: dict[str, int] = {}
    for t in doc.get("tiles") or []:
        count[t["suit"]] = count.get(t["suit"], 0) + 1
    numbered = {s["cn"] for s in doc.get("suits") or [] if count.get(s["id"]) == 9}
    by_id = {s["id"]: s["cn"] for s in doc.get("suits") or []}
    honors = {t["id"] for t in doc.get("tiles") or [] if by_id.get(t["suit"]) not in numbered}
    return numbered, honors


def face_of(line: str, v: Vocab | None = None) -> dict[str, Any] | None:
    """`### 组成` 一行 → 牌面推出的组合取值；不认识的记号返回 None。"""
    v = v or vocab()
    f = v.face
    numbered, honors = _tiles()
    line = line.replace(f.get("win_prefix", ""), "").strip()
    hand, _, meld = line.partition(f.get("meld_sep", "|"))
    split = lambda s: [t.strip() for t in s.split(f.get("group_sep", "+")) if t.strip()]  # noqa: E731
    toks, mt = split(hand), split(meld)
    joker, times = f.get("joker", ""), f.get("times", "")
    cai = sum(1 for t in toks if joker and t.startswith(joker))
    seq_re = re.compile(r"^\d{3}(%s)$" % "|".join(map(re.escape, numbered)))
    one_re = re.compile(r"^(\d)?(%s)(?:%s(\d))?$" % ("|".join(map(re.escape, sorted(numbered | honors, key=len,
                                                                                         reverse=True))),
                                                     re.escape(times)))
    shun = ke = pairs = quads = singles = 0
    suits: set[str] = set()
    honor = False
    for group, is_meld in [(t, False) for t in toks] + [(t, True) for t in mt]:
        if joker and group.startswith(joker):
            continue
        m = seq_re.match(group)
        if m:
            suits.add(m.group(1))
            shun += 1
            continue
        m = one_re.match(group)
        if not m:
            return None
        if m.group(2) in numbered:
            suits.add(m.group(2))
        else:
            honor = True
        n = int(m.group(3) or 1)
        if is_meld or n == 3:
            ke += 1
        elif n > 3:
            quads += 1
        elif n == 2:
            pairs += 1
        else:
            singles += 1
    seven = not mt and shun == 0 and ke == 0 and pairs + 2 * quads + min(singles, cai) == 7
    std = shun + ke == _STD_GROUPS and pairs + min(singles, cai) == 1 and quads == 0
    return {"shape": "7pair" if seven else "3n2" if std else "other", "shun": shun, "ke": ke,
            "quad": quads if seven else None, "suit": len(suits),
            "honor": "none" if not honor else ("all" if not suits else "some"), "meld": len(mt), "cai": cai}


def card_face_line(card: Path) -> str:
    """取组成一行：优先 `### 终局` 的 `组成：`；兼容旧 `### 组成`。"""
    text = artifacts.read_text(card)
    four = markdown.section_text(text, "4 人") or text
    final = markdown.sub_section(four, "终局")
    for ln in final.splitlines():
        m = re.match(r"^组成\s*[:：]\s*(.+)$", ln.strip())
        if m:
            return m.group(1).strip()
    body = markdown.sub_section(four, "组成")
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    return lines[0] if lines else ""


def face_problems(card: Path, c: dict[str, Any], v: Vocab | None = None) -> list[str]:
    """卡牌面是否满足组合；返回不满足的键。"""
    v = v or vocab()
    line = card_face_line(card) if card.is_file() else ""
    face = face_of(line, v) if line else None
    if face is None:
        return ["牌面无法解析: %s" % (line or "缺 ### 终局/组成")]
    return ["%s=%s" % (k, val) for k, val in face.items()
            if val is not None and k in c and c[k] != IGN and val not in c[k]]


def card_path(base: str, card_id: str) -> Path:
    return paths.base_dir(base) / feature_dir() / "data" / ("%s.md" % card_id)


def live_cards(base: str, cards: list[str] | None) -> list[str]:
    """composition 点名且磁盘上仍有 data 卡的 ID；清洁跑清掉 overlay 卡后不得当可复用 kb_ref。"""
    return [cid for cid in (cards or []) if cid and card_path(base, cid).is_file()]


# ── 匹配 ─────────────────────────────────────────────────────────────────

def _fid(row: dict[str, Any]) -> int:
    s = str(row.get("fan_id") or "")
    return int(s) if s.isdigit() else 1 << 30


def candidates(req_raw: dict[str, set], req_family: str, kb_rows: list[dict[str, Any]], *, own_base: str,
               no_cai: bool, composite: bool, v: Vocab | None = None) -> list[dict[str, Any]]:
    """候选池 = 判别需求家族成立（或标签相同）的知识库行；关系含合成时加两行交集（空集剔除）。"""
    v = v or vocab()
    rc = normalize(req_raw, v, no_cai=no_cai)
    out = []
    usable = []
    for r in kb_rows:
        if r["norm"] is None:
            continue
        live = live_cards(r["base"], r.get("cards") or [])
        if not live:
            continue
        usable.append({**r, "cards": live})
    for r in usable:
        kc = normalize(r["raw"], v, no_cai=no_cai)
        if empty(kc):
            continue
        fam = req_family if r.get("family") == req_family or judge(req_family, r["raw"], v) else r.get("family", "")
        out.append({"family": fam, "rows": [r], "diff": compare(rc, kc, v)})
    if composite:
        mark = v.relation_form.get("mark", "")
        plain = [r for r in usable if not (mark and mark in str(r.get("relation") or ""))]
        for a, b in itertools.combinations(plain, 2):
            if a["base"] != b["base"] or req_family not in (a.get("family"), b.get("family")):
                continue
            ic = intersect(normalize(a["raw"], v, no_cai=no_cai), normalize(b["raw"], v, no_cai=no_cai))
            if empty(ic):
                continue
            out.append({"family": req_family, "rows": [a, b], "diff": compare(rc, ic, v)})
    out.sort(key=lambda c: (sum(d["kind"] == "冲突" for d in c["diff"]), len(c["diff"]), len(c["rows"]),
                            c["rows"][0]["base"] != own_base, _fid(c["rows"][0]), c["rows"][0]["base"]))
    return out


def suggest(req_raw: dict[str, set], req_family: str, req_name: str, req_relation: str,
            kb_rows: list[dict[str, Any]], *, own_base: str, no_cai: bool, v: Vocab | None = None) -> dict[str, Any]:
    """建议：仅 exact|new。

    真源：同名同功能 → exact；功能不同/异名近邻/无卡 → new（近邻只进 notes/candidates 供 based_on）。
    """
    v = v or vocab()
    cands = candidates(req_raw, req_family, kb_rows, own_base=own_base, no_cai=no_cai,
                       composite=bool(v.relation_form.get("compose")) and v.relation_form["compose"] in str(req_relation or ""), v=v)
    same = [c for c in cands if c["family"] == req_family]
    notes: list[str] = []
    carded = [c for c in same if all(r["cards"] for r in c["rows"])]
    best = carded[0] if carded else (same[0] if same else None)
    if same and best is not same[0]:
        notes.append("首候选无卡，取有卡候选")
    name = str(req_name or "").split("@")[0]
    same_name = [c for c in cands if len(c["rows"]) == 1 and c["rows"][0].get("fan_name") == name]
    if best is not None and not best["diff"] and name:
        named = [c for c in carded if not c["diff"] and len(c["rows"]) == 1
                 and c["rows"][0].get("fan_name") == name]
        if named and named[0] is not best:
            best = named[0]
            notes.append("同构候选取同名卡")
    if best is None:
        sug = "new"
        notes.append("无同家族")
    elif any(d["key"] == "src" and d["kind"] == "冲突" for d in best["diff"]):
        sug = "new"
        notes.append("src 冲突→new")
    elif best["diff"]:
        sug = "new"
        notes.append("组合有差→功能不同→new")
        if same_name:
            notes.append("同名异构（%d 项）；可 based_on 同名卡" % len(same_name[0]["diff"]))
    elif len(best["rows"]) > 1:
        sug = "new"
        notes.append("组合同构→new（多卡交不算同名同功能 exact）")
    elif name and best["rows"][0].get("fan_name") != name:
        sug = "new"
        notes.append("异名同构→new（禁止当 exact）")
    else:
        sug = "exact"
    if same_name and same_name[0]["diff"] and "同名异构" not in "".join(notes):
        notes.append("同名异构（%d 项）" % len(same_name[0]["diff"]))
    cross = [c for c in cands if not c["diff"] and c["family"] != req_family]
    if cross:
        notes.append("跨家族同构:" + ",".join("+".join(r["semantic_key"] for r in c["rows"]) for c in cross))
    if sug == "new" and best and best.get("rows"):
        near = ",".join(r["cards"][0] for r in best["rows"] if r.get("cards"))
        if near:
            notes.append("近邻可 based_on:" + near)
    face = "—"
    if sug == "exact" and best:
        if len(best["rows"]) > 1:
            face = "无"
        else:
            r = best["rows"][0]
            rc = normalize(req_raw, v, no_cai=no_cai)
            ok = [cid for cid in r["cards"] if not face_problems(card_path(r["base"], cid), rc, v)]
            face = "有" if ok else "无"
    refs = [{"base": r["base"], "semantic_key": r["semantic_key"], "fan_id": r.get("fan_id", ""),
             "cards": r["cards"]} for r in (best["rows"] if best and sug == "exact" else [])]
    return {"suggestion": sug, "family": req_family, "refs": refs,
            "kb_ref": "+".join(r["cards"][0] for r in refs if r["cards"]) or "",
            "diff": best["diff"] if best else [], "diff_text": diff_text(best["diff"]) if best else "—",
            "face": face, "notes": notes,
            "candidates": [{"family": c["family"], "refs": ["%s/%s" % (r["base"], r["semantic_key"]) for r in c["rows"]],
                            "cards": [x for r in c["rows"] for x in r["cards"]], "diff": diff_text(c["diff"])}
                           for c in (same + [c for c in cands if c["family"] != req_family])[:5]]}


def match_row(req: dict[str, Any], kb_rows: list[dict[str, Any]], *, own_base: str, no_cai: bool,
              v: Vocab | None = None) -> dict[str, Any]:
    """单条需求行（requirements.md）→ fan-match 条目；写法问题时只报问题。"""
    v = v or vocab()
    raw, probs = parse(req.get("composition", ""), v)
    out: dict[str, Any] = {"req_id": req.get("req_id", ""), "name": req.get("name", ""),
                           "family": req.get("family", ""), "composition": req.get("composition", ""),
                           "agent_match": req.get("match", "")}
    probs += form_problems(req.get("composition", ""), v) if not probs else []
    if probs:
        return {**out, "problems": probs}
    judged = family_of(raw, v)
    if req.get("family") and req["family"] != judged:
        out["problems"] = ["家族应为判别最高优先家族 %s" % (judged or "—")]
    out.update(suggest(raw, req.get("family") or judged, req.get("name", ""), req.get("relation", ""), kb_rows,
                       own_base=own_base, no_cai=no_cai, v=v))
    return out
