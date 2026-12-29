#!/usr/bin/env python3
"""按计划连续播放 xflow-test-scenario fixture 到 local-dev mock-server。"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def sha256_case(case_dir: Path) -> str:
    h = hashlib.sha256()
    for name in ("scenario.json", "expect.json"):
        data = (case_dir / "4p" / name).read_bytes()
        h.update(name.encode())
        h.update(b"\0")
        h.update(data)
    return h.hexdigest()


def load_case(case_dir: Path) -> dict:
    scenario = json.loads((case_dir / "4p" / "scenario.json").read_text(encoding="utf-8-sig"))
    expect = json.loads((case_dir / "4p" / "expect.json").read_text(encoding="utf-8-sig"))
    if scenario.get("schema_version") != "xflow-test-scenario":
        raise ValueError(f"{case_dir.name}: scenario schema 不支持")
    if expect.get("schema_version") != "xflow-test-expect":
        raise ValueError(f"{case_dir.name}: expect schema 不支持")
    settlement = expect.get("settlement")
    if not settlement or not settlement.get("success") or settlement.get("end_type") != 1:
        raise ValueError(f"{case_dir.name}: 不是成功胡牌结算用例")
    scenario["settlement"] = settlement
    scenario["assertion_profile"] = expect.get("assertion_profile", scenario.get("assertion_profile"))
    return scenario


def post_json(url: str, body: dict, timeout: int) -> tuple[int, dict]:
    req = Request(url, data=json.dumps(body, ensure_ascii=False).encode(), headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(req, timeout=timeout) as res:
        return res.status, json.loads(res.read().decode())


def select_cases(plan: dict, root: Path) -> list[Path]:
    explicit = plan.get("cases") or []
    sel = plan.get("selection") or {}
    if explicit:
        dirs = [root / x for x in explicit]
    else:
        prefix = sel.get("prefix", "NJ-FAN-")
        dirs = sorted(p for p in root.iterdir() if p.is_dir() and p.name.startswith(prefix))
    result = []
    for p in dirs:
        if (p / "4p" / "scenario.json").is_file() and (p / "4p" / "expect.json").is_file():
            result.append(p)
    limit = int(sel.get("limit", 1))
    if limit < 1:
        raise ValueError("selection.limit 必须大于 0")
    return result[:limit]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--mock-url", required=True, help="例如 http://127.0.0.1:4105")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8-sig"))
    root = Path(plan["fixture_root"])
    if not root.is_absolute():
        root = Path.cwd() / root
    cases = select_cases(plan, root)
    if not cases:
        raise SystemExit("没有找到符合条件的 fixture")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    timeout = int((plan.get("execution") or {}).get("case_timeout_seconds", 300))
    for case_dir in cases:
        started = time.time()
        row = {"case_id": case_dir.name, "fixture_sha256": sha256_case(case_dir), "status": "failed"}
        try:
            scenario = load_case(case_dir)
            code, result = post_json(f"{args.mock_url.rstrip('/')}/scenario/run", {"case": scenario, "pace": "auto"}, timeout)
            row["http_status"] = code
            row["scenario_result"] = result
            row["status"] = "passed" if code == 200 and result.get("ok") and (result.get("compare") or {}).get("ok") else "failed"
        except (ValueError, HTTPError, URLError, TimeoutError, OSError) as exc:
            row["error"] = str(exc)
        row["duration_seconds"] = round(time.time() - started, 3)
        rows.append(row)
        out.with_suffix(".jsonl").open("a", encoding="utf-8").write(json.dumps(row, ensure_ascii=False) + "\n")
    summary = {"schema_version": "xflow-client-scenario-result", "selected": len(rows), "passed": sum(r["status"] == "passed" for r in rows), "failed": sum(r["status"] == "failed" for r in rows), "cases": rows}
    summary["status"] = "pass" if summary["failed"] == 0 else "fail"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if summary["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
