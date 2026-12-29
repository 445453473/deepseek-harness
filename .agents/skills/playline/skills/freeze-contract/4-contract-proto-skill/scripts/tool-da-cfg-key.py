# -*- coding: utf-8 -*-
"""配置 key 确定性推导：同一中文名永远得到同一个 key（不做人工取舍）。"""
import argparse
import re

from pypinyin import lazy_pinyin


def derive(name: str) -> str:
    raw = str(name or "").strip()
    if " - " in raw:
        raw = raw.split(" - ")[-1]
    raw = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]+", "", raw)
    syl = [s for s in lazy_pinyin(raw) if s.isalpha()]
    key = "_".join(syl[:4])
    return key[:24]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    print(derive(ap.parse_args().name))


if __name__ == "__main__":
    main()
