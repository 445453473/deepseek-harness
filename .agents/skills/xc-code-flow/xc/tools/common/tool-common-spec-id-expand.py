# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-spec-id-expand
# @layer: tool
# @stage: -
# @profile: -
# @purpose: shared SPEC id 前缀继承展开器（§A），跨 profile 共用，不含任何具体域前缀知识
# @owners: tools

"""SPEC id 前缀继承展开器（§A，详见 docs/3至6阶段效率提升方案-v4-输出侧重构.md 附录）。

引擎层通用工具：不认识任何具体前缀字面量（`CFG`/`BASE`/`FLOW`/... 由调用方传入），
不属于某一个 profile。当前消费者都在 `game-mahjong`，动态按路径加载本文件：

  - template/game-mahjong/design-arch/scripts/tpl-da-script-check-hld-md.py（hld 覆盖判断）
  - template/game-mahjong/common/principle-check/scripts/tpl-pc-script-run.py（编号并集/漏项统计）
  - template/game-mahjong/common/completeness-check/scripts/tpl-cc-score.py（落点覆盖 expand_spec_expr）
  - template/game-mahjong/design-detail/scripts/tpl-dd-script-check-design-md.py（闸门 A：SPEC 认领完备性）
  - template/game-mahjong/task/scripts/server/tpl-tk-script-check-shard-coverage.py（L1：shard 交卷即查）
  - template/game-mahjong/code-implement/scripts/server/tpl-ci-script-export-task-cards.py（L3：ctx.md 注入 spec_values，server-only；
    2026-08-24 起该目录按 lane 拆分，本文件路径已从扁平 scripts/ 移到 scripts/server/）

其它 profile（如 `activity-go`，同样是 `PREFIX-NNN` 编号约定：`CFG-`/`SETTLE-`/`UI-`/
`TRACK-`/`REWARD-`/`RULE-`/`ENTER-` 等）若以后需要同样的区间/续写展开，直接复用本文件，
不应该在各自的 `template/<profile>/` 下再维护一份。

支持：
  - 单条 `PREFIX-NNN`；区间 `PREFIX-a~b` / `PREFIX-a~PREFIX-b`（前后缀须一致，
    不一致时不展开为区间，两端各自保留独立编号并打 `[WARN]` 供人工复核）
  - 锚点之后以 `,`、`、`、`/`、空白续写的裸数字/裸区间，继承锚点前缀
  - 续写数字的位宽必须与锚点数字位宽一致（如锚点 `010` 是 3 位，`/` 后面的
    `2024` 是 4 位就不会被当成续写）——防止把「FLOW-010 / 2024」这类
    「/」表示"或/年份/路径"而不是编号续写的场景误展成 `FLOW-2024`
  - 遇换行、句末标点（`。`/`；`/`;`/`.`）、或下一个显式 `PREFIX-` 时终止续写，
    防止跨句/跨块误继承前缀
  - 区间跨度 > 200 视为荒谬区间，只保留两端点、不逐一展开——这是额外的保守
    防御（防超大区间拖垮性能/产出无意义的海量编号），不是 §A 正文的硬性
    要求，调用方不应依赖它展开出完整区间
"""
from __future__ import annotations

import re
import sys
from typing import Set, Tuple

_RANGE_SEP = r"[~～\-–—…]"
_CONT_SEP = r"[,，、/\s]"
_STOP_CHARS = "\n。；;."
_ABSURD_RANGE_GUARD = 200


def expand_spec_ids(text: str, prefixes: Tuple[str, ...]) -> Set[str]:
    """按前缀继承规则展开 `text` 中出现的 SPEC id 引用。

    `prefixes` 必须由调用方显式传入（如 `("CFG", "BASE", "FLOW", ...)`）；
    本函数本身不内置任何具体前缀字面量。
    """
    out: Set[str] = set()
    if not text or not prefixes:
        return out
    prefix_alt = "|".join(re.escape(p) for p in prefixes)
    anchor_re = re.compile(
        r"\b(%s)-(\d{3,4})(?!\d)(?:\s*%s\s*(?:(%s)-)?(\d{3,4})(?!\d))?"
        % (prefix_alt, _RANGE_SEP, prefix_alt)
    )

    def add_range(pref: str, a: int, b: int, width: int) -> None:
        lo, hi = (a, b) if a <= b else (b, a)
        if hi - lo > _ABSURD_RANGE_GUARD:
            out.add("%s-%s" % (pref, str(a).zfill(width)))
            out.add("%s-%s" % (pref, str(b).zfill(width)))
            return
        for n in range(lo, hi + 1):
            out.add("%s-%s" % (pref, str(n).zfill(width)))

    pos = 0
    n = len(text)
    while pos < n:
        m = anchor_re.search(text, pos)
        if not m:
            break
        pref, num, pref2, num2 = m.group(1), m.group(2), m.group(3), m.group(4)
        width = len(num)
        cur_prefix = pref
        if num2 is None:
            out.add("%s-%s" % (pref, num))
        elif pref2 is None or pref2 == pref:
            add_range(pref, int(num), int(num2), width)
        else:
            # 前后缀不一致：解析异常，两端各自保留，不猜测展开
            out.add("%s-%s" % (pref, num))
            out.add("%s-%s" % (pref2, num2))
            print(
                "[WARN] spec-id-expander: prefix mismatch in %r "
                "(kept %s-%s / %s-%s as standalone, not expanded as range)"
                % (m.group(0), pref, num, pref2, num2),
                file=sys.stderr,
            )

        # 续写数字位宽须与锚点一致（见模块 docstring），逐锚点重编一次续写正则
        cont_re = re.compile(
            r"\s*%s\s*(\d{%d})(?!\d)(?:\s*%s\s*(\d{%d})(?!\d))?"
            % (_CONT_SEP, width, _RANGE_SEP, width)
        )
        cursor = m.end()
        while cursor < n:
            if text[cursor] in _STOP_CHARS:
                break
            cm = cont_re.match(text, cursor)
            if not cm:
                break
            a, b = cm.group(1), cm.group(2)
            if b is None:
                out.add("%s-%s" % (cur_prefix, a))
            else:
                add_range(cur_prefix, int(a), int(b), width)
            cursor = cm.end()
        pos = max(m.end(), cursor)
    return out
