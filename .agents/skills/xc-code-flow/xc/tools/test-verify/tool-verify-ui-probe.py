# -*- coding: utf-8 -*-
"""
6-test-verify client lane: UI 探针采集工具 (tool-verify-ui-probe.py)

用途:
  把场景卡里所有 kind=ui_probe 的 selector 对到预览页真实 UI 状态,
  产出 runtime/gates/atom-runtime/ui-probe.json, 供原子需求运行时审计
  (tool-verify-atom-runtime-audit.py) 的 ui_probe 证据使用。
  没有本工具时 ui_probe 证据永远"不可得"(inconclusive)。

页面侧前置约定:
  预览页需实现探针入口: window.__uiProbe(name) 返回任意 JSON 值
  (真值=探针命中, 假值=未命中)。入口缺失时本工具记 missing 并给指引。

流程:
  main()
    ├─ 读场景卡, 汇总全部 kind=ui_probe 的 selector (去重保序)
    ├─ 定位 client 根: --client-dir > verify_plan.json > 缺省
    ├─ 复用 run_browserlogs 预检: preview_page.json + cdp-cli tabs
    ├─ 逐 selector: cdp-cli eval <pageId> 取探针值
    ├─ 双层 JSON 解析 (外层 success/value + 内层 stringify 结果)
    ├─ 按点路径嵌套写入 probes, 失败项记 missing
    └─ 写 ui-probe.json (北京时间 generated_at)

用法:
  py -3 xc/tools/test-verify/tool-verify-ui-probe.py \
    --module-dir xtemp/<module> [--cards <path>] [--client-dir <path>]
    [--probe-fn __uiProbe] [--eval-timeout 15]

输出:
  <module-dir>/runtime/gates/atom-runtime/ui-probe.json
退出码:
  0 = 采集完成 (探针值真假均算采集到, 命中与否由审计判定)
  1 = 预览页不可用 / 探针入口缺失 / 全部 eval 失败
  2 = 参数错误 (缺 module-dir / 场景卡无 ui_probe 项 / 找不到 cdp-cli)
"""
import argparse
import datetime
import json
import os
import subprocess
import sys

_BJT = datetime.timezone(datetime.timedelta(hours=8))

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import yaml  # noqa: E402
import run_browserlogs as rb  # noqa: E402  复用 cdp-cli 定位/预览页预检

# 页面探针入口缺失时的哨兵值（经 JSON.stringify 往返，不会与真实值混淆）
MISSING_SENTINEL = "__PROBE_FN_MISSING__"
# selector 前缀：ever:xxx 取"本轮是否曾经为真"（瞬时动画/飘分专用）
EVER_PREFIX = "ever:"

OUT_REL = os.path.join("runtime", "gates", "atom-runtime", "ui-probe.json")
CARDS_REL = os.path.join("3-design", "runtime", "atom_runtime_cards.yaml")
PLAN_REL = os.path.join("6-test-verify", "runtime", "verify_plan.json")


def _reconfigure_stdio():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def now_bjt():
    return datetime.datetime.now(tz=_BJT).strftime("%Y-%m-%d %H:%M:%S CST")


def collect_selectors(cards_path):
    """从场景卡汇总全部 ui_probe selector（prerequisites/expected/negative 都收，去重保序）。

    返回 (selectors, error)。
    """
    if not os.path.isfile(cards_path):
        return [], "场景卡不存在: %s" % cards_path
    try:
        with open(cards_path, "r", encoding="utf-8-sig") as f:
            cards = yaml.safe_load(f) or {}
    except (OSError, yaml.YAMLError) as e:
        return [], "场景卡解析失败: %s" % e
    atoms = cards.get("atoms") or {}
    if not isinstance(atoms, dict):
        return [], "场景卡 atoms 必须是映射"
    selectors = []
    for atom_id, card in atoms.items():
        if not isinstance(card, dict):
            continue
        for group in (card.get("prerequisites") or {}).get("all") or [], \
                     (card.get("expected") or {}).get("all") or [], \
                     (card.get("negative") or {}).get("any") or []:
            for spec in group:
                if isinstance(spec, dict) and str(spec.get("kind") or "") == "ui_probe":
                    sel = str(spec.get("selector") or "").strip()
                    if sel and sel not in selectors:
                        selectors.append(sel)
    return selectors, None


def build_nested(probes, selector, value):
    """按点路径把 value 写进 probes 嵌套结构（selector 规划时避免前缀冲突）。"""
    parts = [p for p in selector.split(".") if p]
    cur = probes
    for p in parts[:-1]:
        nxt = cur.get(p)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[p] = nxt
        cur = nxt
    cur[parts[-1]] = value


def is_truthy(value):
    """审计同口径的真值判定：None/False/0/空串/空容器为假，其余为真。"""
    if value is None or value is False:
        return False
    if isinstance(value, (int, float)) and value == 0:
        return False
    if isinstance(value, str) and not value.strip():
        return False
    if isinstance(value, (list, dict)) and not value:
        return False
    return True


def parse_eval_output(stdout):
    """解析 cdp-cli eval 输出，返回 (value, error)。

    外层: {"success":true,"value":"<JSON 字符串>"} 或 {"error":true,"message":...}。
    value 再 json.loads 一次得实际探针值；非 JSON 字符串按原文返回。
    """
    text = (stdout or "").strip()
    if not text:
        return None, "eval 无输出"
    try:
        outer = json.loads(text)
    except ValueError:
        return None, "eval 输出非 JSON: %s" % text[:120]
    if not isinstance(outer, dict):
        return None, "eval 输出结构异常: %s" % text[:120]
    if outer.get("error"):
        return None, str(outer.get("message") or "eval 失败")[:160]
    if not outer.get("success"):
        return None, "eval 未成功: %s" % text[:120]
    raw = outer.get("value")
    if isinstance(raw, str):
        try:
            return json.loads(raw), None
        except ValueError:
            return raw, None
    return raw, None


def _tabs_full(cdp_path):
    """cdp-cli tabs 完整页面列表（id/title/url）。

    输出格式兼容三种：JSON Lines（多页时每行一个对象，实测主格式）、
    JSON 数组、单个 JSON 对象。失败返回空列表。"""
    try:
        r = subprocess.run(
            ["node", cdp_path, "tabs"],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=30,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return []
    out = (r.stdout or "").strip()
    if not out:
        return []
    pages = []
    try:
        data = json.loads(out)
        if isinstance(data, list):
            return [t for t in data if isinstance(t, dict)]
        if isinstance(data, dict):
            return [data]
    except ValueError:
        pass
    # JSON Lines：逐行解析（cdp-cli 多页面时的实际输出）
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            pages.append(item)
    return pages


def resolve_preview_page(cdp_path, client_dir):
    """预览页定位：preview_page.json 的 pageId 在线则用之；
    陈旧/缺失时按 URL 含 Cocos 预览端口 7456 兜底（唯一命中才用，多候选报错）。
    返回 (page_id, error)。"""
    page_id, _raw, err = rb.read_preview_page_id(client_dir)
    pages = _tabs_full(cdp_path)
    online = {str(t.get("id") or "") for t in pages}
    if page_id and str(page_id) in online:
        return str(page_id), None
    stale = ("preview_page.json 的 pageId %s 不在线" % page_id) if page_id else str(err or "preview_page.json 缺失")
    previews = [t for t in pages if "7456" in str(t.get("url") or "")]
    if len(previews) == 1:
        found = str(previews[0].get("id") or "")
        print("[提示] %s，按 URL 匹配到预览页 %s（title=%s）"
              % (stale, found, previews[0].get("title") or ""))
        return found, None
    if len(previews) > 1:
        return "", "%s，且发现 %d 个预览页候选，无法唯一匹配" % (stale, len(previews))
    return "", "%s，且 tabs 无 Cocos 预览页（7456）；先跑 run_preview_and_auto.py" % stale


def cdp_eval(cdp_path, page_id, expression, timeout):
    """执行一次 cdp-cli eval，返回 (value, error)。"""
    try:
        r = subprocess.run(
            ["node", cdp_path, "eval", page_id, expression],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return None, "eval 超时(%ss)" % timeout
    except FileNotFoundError:
        return None, "node 不可用"
    if r.returncode != 0 and not (r.stdout or "").strip():
        return None, "eval 退出码 %d: %s" % (r.returncode, (r.stderr or "")[:120])
    return parse_eval_output(r.stdout)


def resolve_client_dir(module_dir, client_dir_override):
    """client 根: --client-dir > verify_plan.json paths.client_project_root > 缺省。"""
    if client_dir_override:
        return client_dir_override, None
    plan_path = os.path.join(module_dir, PLAN_REL)
    if os.path.isfile(plan_path):
        try:
            with open(plan_path, "r", encoding="utf-8") as f:
                plan = json.load(f)
            root = str((plan.get("paths") or {}).get("client_project_root") or "").strip()
            if root:
                return root, None
        except (OSError, ValueError):
            pass
    default = os.path.join(os.path.dirname(HERE), "..", "xcodeDev", "game", "client")
    return os.path.normpath(default), None


def main(argv=None):
    _reconfigure_stdio()
    parser = argparse.ArgumentParser(description="6-test-verify UI 探针采集（写 ui-probe.json）")
    parser.add_argument("--module-dir", required=True, help="模块目录 xtemp/<module>")
    parser.add_argument("--cards", default="", help="场景卡路径（缺省模块目录下 atom_runtime_cards.yaml）")
    parser.add_argument("--client-dir", default="", help="Cocos 工程根（缺省 verify_plan.json 解析）")
    parser.add_argument("--probe-fn", default="__uiProbe", help="页面探针入口函数名（缺省 __uiProbe）")
    parser.add_argument("--eval-timeout", type=int, default=15, help="单条 eval 超时秒数")
    args = parser.parse_args(argv)

    module_dir = os.path.abspath(args.module_dir)
    if not os.path.isdir(module_dir):
        print("[失败] 模块目录不存在: %s" % module_dir, file=sys.stderr)
        return 2

    # 1. 场景卡汇总探针清单
    cards_path = args.cards or os.path.join(module_dir, CARDS_REL)
    selectors, err = collect_selectors(cards_path)
    if err:
        print("[失败] %s" % err, file=sys.stderr)
        return 2
    if not selectors:
        print("[跳过] 场景卡无 kind=ui_probe 探针项，无需产出 ui-probe.json: %s" % cards_path)
        return 2
    print("[探针] 共 %d 个 selector: %s" % (len(selectors), ", ".join(selectors)))

    # 2. 定位 client 根与 cdp-cli
    client_dir, err = resolve_client_dir(module_dir, args.client_dir)
    if err:
        print("[失败] %s" % err, file=sys.stderr)
        return 2
    print("[client] %s" % client_dir)
    cdp_path = rb._find_cdp_cli(client_dir)
    if not cdp_path:
        print("[失败] 找不到 cdp-cli(build/index.js)，先跑 install_cocoscli.py", file=sys.stderr)
        return 2

    # 3. 预览页存活预检（preview_page.json 优先，URL 匹配兜底）
    page_id, err = resolve_preview_page(cdp_path, client_dir)
    if err:
        print("[失败] %s" % err, file=sys.stderr)
        return 1
    print("[页面] pageId=%s" % page_id)

    # 4. 逐 selector 采集
    probes = {}
    missing = []
    fn_missing = False
    for sel in selectors:
        ever = sel.startswith(EVER_PREFIX)
        probe_name = sel[len(EVER_PREFIX):] if ever else sel
        fn = "__uiProbeEver" if ever else args.probe_fn
        expr = 'JSON.stringify(window.%s ? window.%s(%s) : "%s")' % (
            fn, fn, json.dumps(probe_name), MISSING_SENTINEL)
        value, err = cdp_eval(cdp_path, page_id, expr, args.eval_timeout)
        if err:
            missing.append({"selector": sel, "reason": err})
            print("[miss] %s: %s" % (sel, err))
            continue
        if value == MISSING_SENTINEL:
            fn_missing = True
            missing.append({"selector": sel, "reason": "页面未实现 window.%s" % fn})
            print("[miss] %s: 页面未实现 %s" % (sel, fn))
            continue
        if value is None:
            # JSON null：探针未注册或明确不可得 → 记 missing（审计判证据冲突），
            # 不与 false（页面明确回答“不成立”→ 需求缺失）混淆
            missing.append({"selector": sel, "reason": "页面探针返回 null（未注册或不可得）"})
            print("[miss] %s: 探针返回 null（未注册或不可得）" % sel)
            continue
        if is_truthy(value):
            # 标量/字符串保留原值（番型 skin 名等供 equals 断言）；仅对象/数组压成 True
            probes_value = value if isinstance(value, (bool, int, float, str)) else True
            build_nested(probes, probe_name if ever else sel, probes_value)
            print("[hit] %s = %r%s" % (sel, value, "（历史）" if ever else ""))
        else:
            build_nested(probes, probe_name if ever else sel, False)
            print("[no ] %s = %r（假值，审计判不命中）%s" % (sel, value, "（历史）" if ever else ""))

    # 5. 写 ui-probe.json
    out_path = os.path.join(module_dir, OUT_REL)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    doc = {
        "version": 1,
        "module": os.path.basename(module_dir),
        "source": "cdp-eval",
        "page_id": page_id,
        "probe_fn": args.probe_fn,
        "generated_at": now_bjt(),
        "probe_fn_missing": fn_missing,
        "probes": probes,
        "missing": missing,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print("[完成] ui-probe.json: %s（probes=%d, missing=%d）"
          % (out_path, len(probes), len(missing)))

    # 6. 退出码：入口缺失/全 missing = 1（系统性问题）；部分 missing = 0（审计按不可得处理）
    if fn_missing or len(missing) == len(selectors):
        print("[指引] 在客户端自动测试基座实现 window.%s(name)：真值=命中，假值=未命中" % args.probe_fn)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
