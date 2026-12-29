#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按剩余子 Agent 容量切出本波任务。满员时只返回空波，由调用方等本波结束再切。"""
from __future__ import annotations

import argparse
import json
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="slice the next subagent wave")
    parser.add_argument("--capacity", type=int, required=True, help="remaining subagent slots")
    parser.add_argument("--items", required=True, help="comma-separated pending leaf ids")
    args = parser.parse_args(argv)
    items = [item.strip() for item in str(args.items).split(",") if item.strip()]
    capacity = max(0, int(args.capacity))
    wave = items[:capacity]
    rest = items[capacity:]
    json.dump({"wave": wave, "rest": rest, "capacity": capacity}, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
