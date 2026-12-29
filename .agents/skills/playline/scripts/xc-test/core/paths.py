# -*- coding: utf-8 -*-
"""唯一路径事实源。

设计人读 `blueprint/test/`：2-common / 3-req / 4-case / 5-plan / 6-stages/**/index.md / 7-check/PLAN.md（无 data.md、无 fixtures）。
设计机读 `blueprint/runtime/test/`：1-sources、各层镜像、7-check/{status,coverage}.json（无 fixtures）。序号与 test-design-skill 步骤一致。
验证 `replay-table/`：序号与 SKILL 步骤一致。
1-env / 2-so / 3-data（scenario.md + settlement.md）/ 4-fixtures / 5-run / 6-fixed / 7-kb-evolve。
SO 权威：`replay-table/2-so/` 下的 debug Logic `.so`（读时兼容旧 `1-so/`）；local-dev/so/compiled 仅编译缓存源。
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path


def _find_repo_root(start: Path) -> Path:
    anchors = [parent for parent in [start, *start.parents]
               if (parent / "SKILL.md").is_file() and (parent / "scripts").is_dir()]
    if not anchors:
        raise RuntimeError("无法定位技能包根（未找到 SKILL.md）: %s" % start)
    for parent in anchors:
        if (parent / "scripts" / "xc-test").is_dir():
            return parent
    return anchors[-1]


ROOT = _find_repo_root(Path(__file__).resolve())

XFLOW = ROOT
TOOL_ROOT = ROOT / "scripts" / "xc-test"


def _workspace_run():
    import sys
    common = Path(__file__).resolve().parents[2] / "common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from bootstrap import workspace_root
    return workspace_root() / "run"


def resolve_data(raw: str | Path) -> Path:
    import sys
    common = Path(__file__).resolve().parents[2] / "common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from bootstrap import resolve_workspace_path
    path = Path(raw)
    return path if path.is_absolute() else resolve_workspace_path(str(raw))


XTEMP = _workspace_run()
RUN = XTEMP
def _pack_common():
    import sys
    common = Path(__file__).resolve().parents[2] / "common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    import pack
    return pack


def _test_kb_root() -> Path:
    pack = _pack_common()
    profile = pack.active_profile() or "game-mahjong"
    return pack.knowledge_root(profile) / "frameworks" / "test"


KB_ROOT = _test_kb_root()
LADDER_COMMON = KB_ROOT / "_common" / "ladder"
PROFILES = _pack_common().packs_root()
CHANGE = XTEMP / "change.yaml"
FORMAT_CACHE = XTEMP / "cache" / "game_format"
LOCAL_DIR = TOOL_ROOT / "local"
ASSETS = TOOL_ROOT / "assets"
VENDORED_FORMAT = TOOL_ROOT / "vendor" / "game_format"
GLOBAL_FORMAT_CONFIG = Path.home() / ".config" / "playline" / "game_format.yaml"

DESIGN_TEST = "blueprint/test"
DESIGN_RUNTIME = "blueprint/runtime/test"
VERIFY_TEST = "replay-table"
VERIFY_RUNTIME = "replay-table/runtime"
VERIFY_SO = "replay-table/2-so"
VERIFY_SO_LEGACY = "replay-table/1-so"
VERIFY_ENV = "1-env"
VERIFY_ENV_LEGACY = "2-env"
LAYERS = ("2-common", "3-req", "4-case", "5-plan", "6-stages")


def output_root() -> Path:
    env = os.environ.get("OUTPUT_ROOT", "").strip()
    if env:
        return Path(env).expanduser()
    return _workspace_run() / "xspec" / "mahjong"


# ── 模块 / 知识库 / 外部源 ───────────────────────────────────────────────

def module_dir(module: str) -> Path:
    return XTEMP / str(module)


def module_test_config(module: str) -> Path:
    """模块测试开关：落在设计人读面 blueprint/test/（与 md 规格同目录）。"""
    return module_dir(module) / DESIGN_TEST / "test-config.yaml"


def module_test_config_legacy(module: str) -> Path:
    """旧落点 blueprint/test-config.yaml。现行只认 blueprint/test/test-config.yaml。"""
    return module_dir(module) / "blueprint" / "test-config.yaml"


def base_dir(base: str | int) -> Path:
    return KB_ROOT / str(base)


def base_test_config(base: str | int) -> Path:
    return base_dir(base) / "test-config.yaml"


def kb_scenario(base: str | int, feature: str, case_id: str) -> Path:
    return base_dir(base) / str(feature) / "data" / ("%s.md" % case_id)


def kb_settlement(base: str | int, feature: str, case_id: str) -> Path:
    """本基座原生结算样板（可选；禁止 promote）。"""
    return base_dir(base) / str(feature) / "settlement" / ("%s.md" % case_id)


def ladder_common_dir() -> Path:
    return LADDER_COMMON


def format_cache_dir(commit: str) -> Path:
    return FORMAT_CACHE / str(commit)


def local_format_config() -> Path:
    return LOCAL_DIR / "game_format.yaml"


def env_format_seed() -> Path | None:
    raw = os.environ.get("XC_TEST_FORMAT_SEED", "").strip()
    return Path(raw).expanduser().resolve() if raw else None


# ── 设计人读面 blueprint/test/ ────────────────────────────────────────────

def design_dir(module: str, *parts: str) -> Path:
    return module_dir(module).joinpath(DESIGN_TEST, *parts)


def common_md(module: str, name: str) -> Path:
    return design_dir(module, "2-common", "%s.md" % name)


def requirements_md(module: str) -> Path:
    return design_dir(module, "3-req", "requirements.md")


def cases_md(module: str) -> Path:
    """旧布局单文件。现行布局是 base-cases.md + derived-cases.md。"""
    return design_dir(module, "4-case", "cases.md")


def base_cases_md(module: str) -> Path:
    return design_dir(module, "4-case", "base-cases.md")


def derived_cases_md(module: str) -> Path:
    return design_dir(module, "4-case", "derived-cases.md")


def case_layout(module: str) -> str:
    """`split` | `legacy` | `missing` | `conflict`。"""
    base = base_cases_md(module).is_file()
    derived = derived_cases_md(module).is_file()
    legacy = cases_md(module).is_file()
    if (base or derived) and legacy:
        return "conflict"
    if base or derived:
        return "split"
    if legacy:
        return "legacy"
    return "missing"


def case_table_paths(module: str) -> list[Path]:
    """指纹 / inputs：按实际布局返回存在的用例表路径。"""
    layout = case_layout(module)
    if layout == "split":
        return [base_cases_md(module), derived_cases_md(module)]
    if layout == "legacy":
        return [cases_md(module)]
    if layout == "conflict":
        return [base_cases_md(module), derived_cases_md(module), cases_md(module)]
    return []


def order_md(module: str) -> Path:
    return design_dir(module, "5-plan", "order.md")


def plan_md(module: str) -> Path:
    return design_dir(module, "7-check", "PLAN.md")


def stage_dir(module: str, stage_id: str) -> Path:
    return design_dir(module, "6-stages", str(stage_id))


def stage_index(module: str, stage_id: str) -> Path:
    return stage_dir(module, stage_id) / "index.md"


def case_dir(module: str, stage_id: str, case_id: str) -> Path:
    """设计侧用例目录：只放 index.md（派生）。"""
    return stage_dir(module, stage_id) / str(case_id)


def case_index(module: str, stage_id: str, case_id: str) -> Path:
    return case_dir(module, stage_id, case_id) / "index.md"


# ── 验证人读：出稿 / fixtures ────────────────────────────────────────────

def data_human_dir(module: str, stage_id: str, case_id: str) -> Path:
    return verify_dir(module, "3-data", str(stage_id), str(case_id))


def case_scenario(module: str, stage_id: str, case_id: str) -> Path:
    return data_human_dir(module, stage_id, case_id) / "scenario.md"


def case_settlement(module: str, stage_id: str, case_id: str) -> Path:
    return data_human_dir(module, stage_id, case_id) / "settlement.md"


def fixtures_dir(module: str) -> Path:
    return verify_dir(module, "4-fixtures")


def fixtures_index(module: str) -> Path:
    return fixtures_dir(module) / "index.yaml"


def fixture_dir(module: str, case_id: str, players: int | str) -> Path:
    return fixtures_dir(module) / str(case_id) / ("%sp" % players)


# ── 设计机读面 blueprint/runtime/test/ ────────────────────────────────────

def design_runtime(module: str, *parts: str) -> Path:
    return module_dir(module).joinpath(DESIGN_RUNTIME, *parts)


def sources_dir(module: str) -> Path:
    return design_runtime(module, "1-sources")


def sources(module: str, *parts: str) -> Path:
    return sources_dir(module).joinpath(*parts)


def inputs_lock_path(module: str) -> Path:
    return sources(module, "inputs.lock.json")


def layer_check(module: str, layer: str) -> Path:
    return design_runtime(module, layer, "check.json")


def plan_lock_path(module: str) -> Path:
    return design_runtime(module, "5-plan", "plan.lock.json")


def runtime_stage(module: str, stage_id: str, *parts: str) -> Path:
    return design_runtime(module, "6-stages", str(stage_id), *parts)


def runtime_case(module: str, stage_id: str, case_id: str, *parts: str) -> Path:
    """规格机读（case.yaml 等），不含 data。"""
    return runtime_stage(module, stage_id, str(case_id), *parts)


def check_runtime(module: str, *parts: str) -> Path:
    return design_runtime(module, "7-check", *parts)


def status_path(module: str) -> Path:
    return check_runtime(module, "status.json")


def coverage_path(module: str) -> Path:
    return check_runtime(module, "coverage.json")


def diagnostics_dir(module: str) -> Path:
    return verify_runtime(module, "diagnostics")


# ── 验证机读：data / fixtures ────────────────────────────────────────────

def data_runtime(module: str, stage_id: str, case_id: str, *parts: str) -> Path:
    return verify_runtime(module, "3-data", str(stage_id), str(case_id), *parts)


def fixtures_runtime(module: str, *parts: str) -> Path:
    return verify_runtime(module, "4-fixtures", *parts)


# ── 验证面 replay-table/ ──────────────────────────────────────────────────

def verify_dir(module: str, *parts: str) -> Path:
    return module_dir(module).joinpath(VERIFY_TEST, *parts)


def verify_runtime(module: str, *parts: str) -> Path:
    return module_dir(module).joinpath(VERIFY_RUNTIME, *parts)


def verify_plan_md(module: str) -> Path:
    return verify_dir(module, "PLAN.md")


def progress_path(module: str) -> Path:
    return verify_dir(module, "progress.json")


def bind_path(module: str) -> Path:
    return verify_dir(module, "bind.json")


def generation_path(module: str) -> Path:
    return verify_dir(module, "generation.yaml")


def so_dir(module: str) -> Path:
    """验证面 SO 权威目录：replay-table/2-so/（写入始终落这里）。"""
    return module_dir(module).joinpath(VERIFY_SO)


def so_dir_legacy(module: str) -> Path:
    """旧权威目录 replay-table/1-so/（只读兼容）。"""
    return module_dir(module).joinpath(VERIFY_SO_LEGACY)


def _debug_so_in(directory: Path, game_id: str = "") -> Path | None:
    if not directory.is_dir():
        return None
    files = [
        path for path in directory.iterdir()
        if path.is_file() and path.suffix == ".so" and "debug-Logic" in path.name
    ]
    if game_id:
        named = [path for path in files if str(game_id) in path.name]
        if named:
            files = named
    if not files:
        return None
    files.sort(key=lambda path: (path.stat().st_mtime, path.name), reverse=True)
    return files[0]


def authority_debug_so(module: str, game_id: str = "") -> Path | None:
    """优先 replay-table/2-so/，否则回落旧 1-so/；多份时取最新。"""
    found = _debug_so_in(so_dir(module), game_id)
    if found is not None:
        return found
    return _debug_so_in(so_dir_legacy(module), game_id)


def migrate_legacy_so(module: str) -> Path | None:
    """若仅有旧 1-so SO，拷到 2-so（幂等）。返回权威路径。"""
    modern = _debug_so_in(so_dir(module))
    if modern is not None:
        return modern
    legacy = _debug_so_in(so_dir_legacy(module))
    if legacy is None:
        return None
    dest_dir = so_dir(module)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / legacy.name
    if not dest.is_file() or dest.stat().st_mtime < legacy.stat().st_mtime:
        shutil.copy2(legacy, dest)
    return dest


def so_publish_dir(game_id: str) -> Path:
    """OUTPUT_ROOT 持久化镜像：<game>/requirements/replay-table/2-so/。"""
    return output_root() / str(game_id) / "requirements" / "replay-table" / "2-so"


def env_dir(module: str) -> Path:
    """人读环境验收：replay-table/1-env/（写入始终落这里）。"""
    return verify_dir(module, VERIFY_ENV)


def env_status(module: str) -> Path:
    return verify_runtime(module, VERIFY_ENV, "status.json")


def env_dir_legacy(module: str) -> Path:
    return verify_dir(module, VERIFY_ENV_LEGACY)


def env_status_legacy(module: str) -> Path:
    return verify_runtime(module, VERIFY_ENV_LEGACY, "status.json")


def env_replay_defects(module: str) -> Path:
    return verify_runtime(module, VERIFY_ENV, "replay-defects.json")


def env_fingerprint(module: str) -> Path:
    return verify_runtime(module, VERIFY_ENV, "source_fingerprint.json")


def run_report(module: str) -> Path:
    return verify_dir(module, "5-run", "report.md")


def fixed_record(module: str) -> Path:
    return verify_dir(module, "6-fixed", "record.md")


def kb_evolve_record(module: str) -> Path:
    return verify_dir(module, "7-kb-evolve", "record.md")


def state_path(module: str) -> Path:
    return verify_runtime(module, "state.json")


def regression_path(module: str) -> Path:
    return verify_dir(module, "regression.yaml")


def regression_result(module: str) -> Path:
    return run_dir(module) / "regression-result.json"


def run_dir(module: str) -> Path:
    return verify_runtime(module, "5-run")


def run_result(module: str) -> Path:
    return run_dir(module) / "run-result.json"


def run_summary(module: str) -> Path:
    return run_dir(module) / "summary.json"


def run_replay(module: str, case_id: str) -> Path:
    return run_dir(module) / "replay" / str(case_id)


def fixed_dir(module: str) -> Path:
    return verify_runtime(module, "6-fixed")


def diagnosis_path(module: str) -> Path:
    return fixed_dir(module) / "diagnosis.json"


def rerun_dir(module: str, case_id: str) -> Path:
    return fixed_dir(module) / "replay-rerun" / str(case_id)


def promote_path(module: str) -> Path:
    return verify_runtime(module, "7-kb-evolve", "promote.json")


def stage_snapshot(module: str, stage_id: str) -> Path:
    return verify_runtime(module, "stages", str(stage_id))
