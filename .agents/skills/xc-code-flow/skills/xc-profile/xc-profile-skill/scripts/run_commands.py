# -*- coding: utf-8 -*-
"""按命令文件顺序执行。控制台默认从 0-init-env 到 6-test-verify，一条命令一个 OpenCode。"""

from __future__ import annotations

import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402

import json
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

_BJT = timezone(timedelta(hours=8))


def command_plan(stage_from: int, stage_to: int, lane: str) -> list[dict]:
    steps = []
    number = 1
    for index, name, rel in COMMANDS:
        if index < stage_from or index > stage_to:
            continue
        steps.append(
            {
                "number": number,
                "stage": name,
                "lane": lane,
                "skill": name,
                "mark": "命令",
                "key": "%s/%s/%s" % (name, lane, name),
                "file": rel,
            }
        )
        number += 1
    return steps


COMMANDS = (
    (0, "0-init-env", "commands/0-init-env.md"),
    (1, "1-spec-clarify", "commands/1-spec-clarify.md"),
    (2, "2-design-arch", "commands/2-design-arch.md"),
    (3, "3-design-detail", "commands/3-design-detail.md"),
    (4, "4-code", "commands/4-code.md"),
    (5, "5-test-rule", "commands/5-test-rule.md"),
    (6, "6-test-verify", "commands/6-test-verify.md"),
)

# 写码、规则测试、验收验证各自通过后提交并推到 origin。本地 worktree 仍是 run/<任务号>。
PUBLISH_REPOS = (
    Path("xcodeDev/game/client"),
    Path("xcodeDev/game/server/Logic/mahjong_server"),
)
PUBLISH_MESSAGES = {
    "4-code": "写入本轮 xc-flow 写码结果。",
    "5-test-rule": "写入本轮 xc-flow 规则测试结果。",
    "6-test-verify": "写入本轮 xc-flow 验收验证结果。",
}


class PublishError(Exception):
    pass


def code_branch(job_id: str) -> str:
    return "dev_xcflow_%s" % job_id


def _now() -> str:
    return datetime.now(tz=_BJT).isoformat(timespec="seconds")


def _read_json(path: Path):
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _receipt_path(job_dir: Path, step: dict) -> Path:
    return job_dir / "receipts" / step["stage"] / step["lane"] / ("%s.json" % step["skill"])


def _log_path(job_dir: Path, step: dict) -> Path:
    return job_dir / "logs" / ("%s-%s-%s.log" % (step["stage"], step["lane"], step["skill"]))


def fixes_path(repo: Path, module: str) -> Path:
    return repo / workspace_root() / "xtemp" / module / "reports" / "auto_fixes.md"


def _prompt(repo: Path, module: str, lane: str, command_path: Path, receipt_path: Path) -> str:
    report = fixes_path(repo, module)
    return """你是 xc-flow 的命令执行器。本进程只执行下面这一份命令，做完写回执并退出。

- 仓库：%s
- 模块：%s
- 端：%s
- 命令文件：%s

规则：

1. 只 Read 并执行这一份命令文件里写明的步骤。不读取下一份命令，不启动 `/xc-flow`。
2. 不调用 question。模块和端已经给出。命令里的 `py -3` 在本机改为 `python3`。
3. 不手改 `change.yaml` 的 `phase`。只有命令文件自己要求运行 `tool-common-phase-gate.py --set-phase` 时才执行该命令。
4. 结束时把回执写到绝对路径 `%s`。内容是一个 JSON 对象，字段如下：
   - `status`：`pass` 或 `stop`
   - `blocker`：`none`、`spec_unanswered`、`upstream_blocked`、`gate_fail`、`fixable`、`agent_error` 之一
   - `type`：合同违规类型；没有则 `""`
   - `questions`：待确认条目 id 的数组；没有则 `[]`
   - `evidence`：本步写出的文件路径数组
   - `reason`：一行原因
5. 本进程没有人工可问。技能里「反问、未得到选择就停止、不写澄清」不适用。不要为了等人把 `status` 写成 `stop`。
6. 待确认或检查给出了修复建议时，按建议写入产物再复检。建议的优先级：标为推荐的选项，其次原卡已经写明的事实，再次更近的基线原句。原卡写了「原文未写」且基线也没有时，澄清槽写「原文未写，本轮不新增规则」，不要编造倍数、次数或超时。
7. 每一条这样处理的问题追加到 `%s`。文件不存在就先写标题 `# 自动采纳`。每条包含：阶段、条目 id、原问题、采纳内容、依据（推荐 / 原卡 / 基线 / 原文未写）。同时在本阶段收口报告末尾加「自动采纳」一节，内容与该文件一致。
8. 本阶段能改的，按建议写入并复检。复检通过才写 `status=pass`、`blocker=none`。
9. 发现上游产物有问题（本阶段禁止回改的 1-spec / 2-arch / 已冻结 hld，或闸门写明上游）：不要写 pass，不要继续本命令后面的步骤。回执写 `status=stop`、`blocker=upstream_blocked`，并加 `upstream` 字段，填要重跑的命令阶段名（`0-init-env`、`1-spec-clarify`、`2-design-arch`、`3-design-detail`、`4-code`、`5-test-rule` 之一）。`reason` 写清缺口。
10. 本阶段自己的检查复检仍失败：写 `status=stop`、`blocker=gate_fail`。不要把仍失败写成 pass。身份文件缺失或仓库路径不对时写 `status=stop`、`blocker=agent_error`。
""" % (repo, module, lane, command_path, receipt_path, report)


def _record(state: dict, step: dict, action: str, reason: str) -> None:
    history = state.setdefault("history", [])
    if not isinstance(history, list):
        history = []
        state["history"] = history
    history.append({"at": _now(), "step": step["key"], "action": action, "reason": reason})


def _park(job_dir: Path, state: dict, step: dict, reason: str) -> None:
    state["status"] = "parked"
    state["parked"] = {"step": step["key"], "reason": reason}
    _record(state, step, "park", reason)
    _write_json(job_dir / "state.json", state)
    inbox = job_dir / "inbox.md"
    line = "- %s parked %s %s\n" % (_now(), step["key"], reason)
    previous = inbox.read_text(encoding="utf-8") if inbox.is_file() else "# 收件箱\n\n"
    inbox.write_text(previous + line, encoding="utf-8")


def _run_opencode(binary: str, repo: Path, model: str, title: str, prompt: str, log_path: Path) -> int:
    driver = Path(__file__).resolve().parents[4] / "xc-flow-driver"
    if str(driver) not in sys.path:
        sys.path.insert(0, str(driver))
    from opencode_run import run_opencode

    return run_opencode(
        repo=repo,
        opencode_bin=binary,
        model=model,
        title=title,
        prompt=prompt,
        log_path=log_path,
    )


def run_job(job_dir: Path) -> int:
    job_dir = Path(job_dir)
    console = _read_json(job_dir / "console.json")
    plan = _read_json(job_dir / "plan.json")
    if not isinstance(plan, list) or not plan:
        return 2
    repo = Path(str(console.get("repo") or ""))
    module = str(console.get("module") or "")
    lane = str(console.get("lane") or "three")
    model = str(console.get("model") or "")
    binary = str(console.get("opencode_bin") or "") or (shutil.which("opencode") or "")
    if not binary:
        state = _read_json(job_dir / "state.json")
        if not isinstance(state, dict):
            state = {}
        _park(job_dir, state, plan[0], "找不到 OpenCode")
        return 1
    state = _read_json(job_dir / "state.json")
    if not isinstance(state, dict):
        state = {}
    state["status"] = "running"
    state["parked"] = None
    rewinds: dict[str, int] = {}
    index = 0
    while index < len(plan):
        step = plan[index]
        index += 1
        if not isinstance(step, dict):
            continue
        receipt = _read_json(_receipt_path(job_dir, step))
        if isinstance(receipt, dict) and receipt.get("status") == "pass":
            if not _maybe_publish(job_dir, state, step, repo):
                return 1
            continue
        command_path = repo / str(step.get("file") or "")
        if not command_path.is_file():
            _park(job_dir, state, step, "找不到命令文件：%s" % command_path)
            return 1
        _record(state, step, "run", "启动本命令")
        _write_json(job_dir / "state.json", state)
        receipt_path = _receipt_path(job_dir, step)
        prompt = _prompt(repo, module, lane, command_path, receipt_path)
        log_path = _log_path(job_dir, step)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.with_suffix(".prompt.md").write_text(prompt, encoding="utf-8")
        code = _run_opencode(binary, repo, model, str(step.get("key") or step["skill"]), prompt, log_path)
        receipt = _read_json(receipt_path)
        if not isinstance(receipt, dict) or not receipt:
            _park(job_dir, state, step, "没有回执" if code == 0 else "OpenCode 退出码 %s" % code)
            return 1
        if receipt.get("status") != "pass" and _can_adopt(receipt):
            _record(state, step, "run", "按推荐补写后继续")
            _write_json(job_dir / "state.json", state)
            adopt = _adopt_prompt(repo, module, command_path, receipt_path, receipt)
            log_path.with_suffix(".adopt-prompt.md").write_text(adopt, encoding="utf-8")
            _run_opencode(binary, repo, model, str(step.get("key") or step["skill"]), adopt, log_path)
            adopted = _read_json(receipt_path)
            if isinstance(adopted, dict) and adopted:
                receipt = adopted
        if receipt.get("status") != "pass":
            reason = str(receipt.get("reason") or receipt.get("blocker") or "命令停下")
            target = _rewind_target(plan, step, receipt) if _should_rewind(receipt) else None
            if target is None:
                _park(job_dir, state, step, reason)
                return 1
            mark = "%s→%s" % (step["key"], target["key"])
            used = int(rewinds.get(mark) or 0) + 1
            rewinds[mark] = used
            if used > 1:
                _park(job_dir, state, step, "回上游重新生成后仍然失败：" + reason)
                return 1
            _clear_from(job_dir, plan, target)
            _record(state, step, "rewind", "回到 %s 重新生成：%s" % (target["key"], reason))
            _write_json(job_dir / "state.json", state)
            index = plan.index(target)
            continue
        _record(state, step, "pass", str(receipt.get("reason") or "通过"))
        _write_json(job_dir / "state.json", state)
        if not _maybe_publish(job_dir, state, step, repo):
            return 1
    state["status"] = "passed"
    state["parked"] = None
    _write_json(job_dir / "state.json", state)
    _publish_final(job_dir, repo, module)
    return 0


def _can_adopt(receipt: dict) -> bool:
    blocker = str(receipt.get("blocker") or "")
    if blocker in ("agent_error", "upstream_blocked"):
        return False
    if blocker in ("spec_unanswered", "fixable", "gate_fail"):
        return True
    return bool(receipt.get("questions"))


def _should_rewind(receipt: dict) -> bool:
    """上游缺口，或本阶段补写后仍失败，都回上一阶段重新生成。"""
    if receipt.get("status") == "pass":
        return False
    return str(receipt.get("blocker") or "") != "agent_error"


def _rewind_target(plan: list, step: dict, receipt: dict) -> dict | None:
    stages = [item for item in plan if isinstance(item, dict)]
    current = next((i for i, item in enumerate(stages) if item.get("key") == step.get("key")), -1)
    if current < 0:
        return None
    named = str(receipt.get("upstream") or "").strip()
    if named:
        found = next((item for item in stages[:current] if item.get("stage") == named), None)
        if found is not None:
            return found
    if current == 0:
        return None
    return stages[current - 1]


def _clear_from(job_dir: Path, plan: list, target: dict) -> None:
    """从上游阶段起清掉回执，后面的阶段一并重跑。"""
    started = False
    for item in plan:
        if not isinstance(item, dict):
            continue
        if item.get("key") == target.get("key"):
            started = True
        if not started:
            continue
        path = _receipt_path(job_dir, item)
        if path.is_file():
            path.unlink()


def _adopt_prompt(repo: Path, module: str, command_path: Path, receipt_path: Path, receipt: dict) -> str:
    report = fixes_path(repo, module)
    ids = "、".join(str(item) for item in (receipt.get("questions") or [])) or "回执里列出的问题"
    return """上一轮执行 %s 停下了，原因：%s。本进程没有人工可问，不要再停。

对 %s：标为推荐的选项直接写入产物；没有推荐时用原卡已经写明的事实；原卡写了「原文未写」且基线也没有时，澄清槽写「原文未写，本轮不新增规则」。不要编造倍数、次数或超时。

每一条追加到 %s，并在本阶段收口报告末尾写「自动采纳」。然后复检。复检通过后把回执写到 %s，status=pass，blocker=none。仍是上游问题就写 status=stop、blocker=upstream_blocked，并填写 upstream。本阶段复检仍失败就写 status=stop、blocker=gate_fail。不要把仍失败写成 pass。
""" % (command_path, receipt.get("reason") or receipt.get("blocker") or "待确认", ids, report, receipt_path)


def _append_fix(repo: Path, module: str, step: dict, reason: str) -> None:
    path = fixes_path(repo, module)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file():
        path.write_text("# 自动采纳\n\n", encoding="utf-8")
    line = "- %s `%s`：%s\n" % (_now(), step.get("skill") or step.get("stage") or "", reason)
    path.write_text(path.read_text(encoding="utf-8") + line, encoding="utf-8")


def _published_stages(state: dict) -> list[str]:
    raw = state.get("code_pushed_stages")
    if not isinstance(raw, list):
        return []
    return [str(item) for item in raw]


def _maybe_publish(job_dir: Path, state: dict, step: dict, repo: Path) -> bool:
    stage = str(step.get("stage") or "")
    message = PUBLISH_MESSAGES.get(stage)
    if not message:
        return True
    branch = code_branch(job_dir.name)
    published = _published_stages(state)
    if stage in published or (stage == "4-code" and state.get("code_pushed") == branch):
        return True
    try:
        publish_code(repo, job_dir.name, message)
    except PublishError as exc:
        _park(job_dir, state, step, str(exc))
        return False
    if stage not in published:
        published.append(stage)
    state["code_pushed_stages"] = published
    if stage == "4-code":
        state["code_pushed"] = branch
    _record(state, step, "push", "已推送到 %s" % branch)
    _write_json(job_dir / "state.json", state)
    return True


def publish_code(repo: Path, job_id: str, message: str = PUBLISH_MESSAGES["4-code"]) -> str:
    """提交 client 与 mahjong_server 的未提交改动，并推到 dev_xcflow_<任务号>。"""
    branch = code_branch(job_id)
    for rel in PUBLISH_REPOS:
        path = repo / rel
        if not (path / ".git").exists():
            raise PublishError("找不到要上传的仓库：%s" % path)
        if _git(path, ["status", "--porcelain"]).stdout.strip():
            _git(path, ["add", "-A"])
            staged = _git(path, ["diff", "--cached", "--name-only"]).stdout.strip()
            # 子模块内部的未跟踪或未提交内容（如 dts/protobuf-global.d.ts）
            # 不会进入父仓库暂存区。没有可提交文件时直接推已有提交。
            if staged:
                _git(path, ["commit", "-m", message])
        print("[push] %s -> %s" % (rel.as_posix(), branch), flush=True)
        _git(path, ["push", "-u", "origin", "HEAD:refs/heads/%s" % branch])
    return branch


def _git(repo: Path, args: list[str]) -> subprocess.CompletedProcess:
    completed = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "git 失败").strip()
        raise PublishError("%s：%s" % (repo, detail))
    return completed


def _publish_final(job_dir: Path, repo: Path, module: str) -> None:
    source = fixes_path(repo, module)
    body = source.read_text(encoding="utf-8") if source.is_file() else "# 自动采纳\n\n本轮没有需要自动采纳的问题。\n"
    out = job_dir / "reports" / "final.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(body, encoding="utf-8")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("用法: run_commands.py <任务目录>", file=sys.stderr)
        return 2
    return run_job(Path(argv[1]))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
