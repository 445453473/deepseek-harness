import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


def load_module():
    path = Path(__file__).with_name("tool-common-analysis.py")
    spec = importlib.util.spec_from_file_location("analysis_evidence", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_list_evidence_preserves_locations_and_dependencies(tmp_path):
    module = load_module()
    paths = ["contract/hld_flow.md:4", "contract/hld_proto.md:7"]
    item = module.normalize_finding({"evidence": paths, "detail": "差异"}, "flow")
    assert item["evidence"] == paths[0]
    assert item["evidence_all"] == paths
    result = tmp_path / "flow.json"
    result.write_text(json.dumps({"findings": [{"evidence": paths}]}), encoding="utf-8")
    assert module.shard_dependencies(tmp_path, result, []) == ["contract/hld_flow.md", "contract/hld_proto.md"]


def test_prepare_uses_absolute_paths_and_rejects_missing_module(tmp_path, monkeypatch):
    import yaml
    module = load_module()
    project = tmp_path / "module"
    (project / "contract").mkdir(parents=True)
    (project / "contract" / "hld.md").write_text("# hld\n", encoding="utf-8")
    config = tmp_path / "stages.yaml"
    config.write_text(yaml.safe_dump({"stages": {"contract": {"stage_dir": "contract", "shards": {"kind": "modules", "modules": [{"id": "hld", "files": ["contract/hld.md"]}]}, "checklist": ["核对"]}}}), encoding="utf-8")
    monkeypatch.setattr(module, "change_data", lambda: {})
    args = SimpleNamespace(module_dir=str(project), stage="contract", config=str(config), layer_config="", code_root="", scope="full")
    assert module.prepare(args) == 0
    doc = yaml.safe_load((project / "contract/runtime/analysis/units.yaml").read_text(encoding="utf-8"))
    assert all(Path(path).is_absolute() for path in doc["shards"][0]["inputs"])
    assert Path(doc["shards"][0]["output"]).is_absolute()
    args.shard = "hld"
    assert module.check_shards(args) == 1
    out = Path(doc["shards"][0]["output"])
    out.write_text("{broken", encoding="utf-8")
    assert module.check_shards(args) == 1
    result = {"shard": "hld", "stage": "contract", "inputs_hash": doc["shards"][0]["inputs_hash"],
              "checked": ["核对"], "unknowns": [], "findings": []}
    out.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    assert module.check_shards(args) == 0
    result["dependency_files"] = [str(tmp_path / "missing.md")]
    out.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    assert module.check_shards(args) == 1
    args.module_dir = str(tmp_path / "missing")
    assert module.prepare(args) == 2


def test_arch_checked_files_must_be_within_inputs(tmp_path):
    module = load_module()
    project = tmp_path / "module"
    project.mkdir()
    allowed = project / "allowed.md"
    allowed.write_text("allowed", encoding="utf-8")
    folder = project / "protocol"
    folder.mkdir()
    nested = folder / "game.proto"
    nested.write_text("proto", encoding="utf-8")
    other = project / "outside.md"
    other.write_text("outside", encoding="utf-8")
    unit = {"id": "proto", "inputs": [str(allowed), str(folder)], "shard_inputs": [str(allowed)]}
    checklist = ["核对"]
    unit["inputs_hash"] = module.current_inputs_hash(project, unit, checklist)
    result = {"shard": "proto", "stage": "contract", "inputs_hash": unit["inputs_hash"],
              "checked": checklist, "checked_files": [str(allowed), str(nested)],
              "dependency_files": [], "unknowns": [], "findings": []}
    out = project / "proto.json"
    out.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    assert module.shard_structure_issues(project, out, unit, "contract", checklist)[1] == []
    result["checked_files"].append(str(other))
    out.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    assert any("checked_files" in x for x in module.shard_structure_issues(project, out, unit, "contract", checklist)[1])
    result["checked_files"] = "invalid"
    out.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    assert any("checked_files" in x for x in module.shard_structure_issues(project, out, unit, "contract", checklist)[1])


@pytest.mark.parametrize("key", ["context", "lookup_paths"])
def test_missing_context_or_lookup_stops_before_writing(tmp_path, monkeypatch, key):
    import yaml
    module = load_module()
    project = tmp_path / "module"
    (project / "contract").mkdir(parents=True)
    (project / "contract" / "flow.md").write_text("flow", encoding="utf-8")
    config = tmp_path / "stages.yaml"
    stage = {
        "stage_dir": "contract",
        "shards": {"kind": "modules", "modules": [
            {"id": "flow", "files": ["contract/flow.md", "contract/fan.md"]}]},
        "checklist": ["核对"],
        key: ["contract/fan.md"],
    }
    config.write_text(yaml.safe_dump({"stages": {"contract": stage}}), encoding="utf-8")
    monkeypatch.setattr(module, "change_data", lambda: {})
    args = SimpleNamespace(module_dir=str(project), stage="contract", config=str(config), layer_config="", code_root="", scope="full")
    assert module.prepare(args) != 0
    assert not (project / "contract/runtime/analysis").exists()


def test_catalog_shards_follow_family_outputs_without_fixed_business_names(tmp_path, monkeypatch):
    import yaml
    module = load_module()
    project = tmp_path / "module"
    stage = project / "contract"
    stage.mkdir(parents=True)
    skill = tmp_path / "skill"
    catalog = skill / "references/yaml/demo/catalog.yaml"
    catalog.parent.mkdir(parents=True)
    catalog.write_text(yaml.safe_dump({"modules": [
        {"type": "alpha", "output": "hld_alpha.md"},
        {"type": "beta", "output": "hld_beta.md"},
        {"type": "proto", "output": ["protocol/<game>_protocol.proto"]}]}), encoding="utf-8")
    (stage / "hld_alpha.md").write_text("a", encoding="utf-8")
    (stage / "hld_beta.md").write_text("b", encoding="utf-8")
    (stage / "protocol").mkdir()
    (stage / "protocol/game.proto").write_text("proto", encoding="utf-8")
    monkeypatch.setattr(module, "resolve_skill_yaml", lambda root, name: catalog)
    config = {"stage_dir": "contract", "shards": {"kind": "catalog", "sources": [{"skill_dir": str(skill), "yaml": "catalog.yaml"}]}}
    shards = module.build_shards(project, config)
    assert {x["id"] for x in shards} == {"alpha", "beta", "proto"}
    assert module.required_shard_issues(project, shards) == []
    (stage / "hld_beta.md").unlink()
    assert any("hld_beta.md" in issue for issue in module.required_shard_issues(project, shards))


def test_catalog_uses_both_family_configs_without_real_artifacts(tmp_path, monkeypatch):
    import profile_yaml
    module = load_module()
    config = module.load_stage("contract", module.DEFAULT_CONFIG)
    project = tmp_path / "module"
    project.mkdir()
    skill_root = module.ROOT
    info = tmp_path / "req/xc_spce_info.json"
    info.parent.mkdir(parents=True)
    for family in ("mahjong", "zipai"):
        info.write_text(json.dumps({"project_profile": "game-" + family}), encoding="utf-8")
        monkeypatch.setattr(module, "resolve_skill_yaml", lambda skill, name: profile_yaml.resolve_skill_yaml(skill, name, tmp_path))
        shards = module.build_shards(project, config)
        assert {item["id"] for item in shards} >= {"config", "flow", "fan", "define", "proto"}
        assert all(item["required"] for item in shards)
        assert all(str(skill_root) not in raw for item in shards for raw in item["required"])
        assert not any(raw.endswith("runtime/invariants.yaml") for item in shards for raw in item["required"])


def test_design_reads_profile_layer_config(tmp_path, monkeypatch):
    module = load_module()
    layer = tmp_path / "profiles/demo/analysis_layers.yaml"
    layer.parent.mkdir(parents=True)
    layer.write_text("layers: []", encoding="utf-8")
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "change_data", lambda: {"project_profile": "demo"})
    assert module.resolve_layer_config(SimpleNamespace(stage="blueprint", layer_config="")) == layer
def test_file_shards_reject_duplicate_stems(tmp_path):
    import importlib.util
    script = Path(__file__).with_name("tool-common-analysis.py")
    spec = importlib.util.spec_from_file_location("analysis_duplicate_shards", script)
    analysis = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(analysis)
    source = tmp_path / "brief" / "stages"
    (source / "a").mkdir(parents=True)
    (source / "b").mkdir()
    (source / "a" / "same.md").write_text("甲", encoding="utf-8")
    (source / "b" / "same.md").write_text("乙", encoding="utf-8")
    import pytest
    with pytest.raises(SystemExit, match="分片文件名重复"):
        analysis.build_shards(tmp_path, {"shards": {"kind": "files", "source": "brief/stages", "glob": "**/*.md"}})


def _identity_run(tmp_path, monkeypatch, identity, *, local=True):
    import yaml
    module = load_module()
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "SPCE", tmp_path / "req/xc_spce_info.json")
    project = tmp_path / "explicit-module"
    design = project / "blueprint/server/dd_data.md"
    design.parent.mkdir(parents=True)
    design.write_text("### Fixture\n", encoding="utf-8")
    (project / "blueprint/server/units.yaml").write_text("units: []\n", encoding="utf-8")
    bindings = project / "blueprint/runtime/bindings.yaml"
    bindings.parent.mkdir(parents=True)
    bindings.write_text("bindings: {}\n", encoding="utf-8")
    code = tmp_path / "code"
    source = code / "src/game_alpha/example.cpp"
    source.parent.mkdir(parents=True)
    source.write_text("source\n", encoding="utf-8")
    global_change = tmp_path / "global-change.yaml"
    monkeypatch.setattr(module, "CHANGE", global_change)
    monkeypatch.setattr(module, "layout_path", lambda *args, **kwargs: None)
    change = project / "change.yaml" if local else global_change
    change.write_text(yaml.safe_dump({"game_info": identity}), encoding="utf-8")
    args = SimpleNamespace(module_dir=str(project), stage="land-source", config=str(module.DEFAULT_CONFIG),
                           layer_config="", code_root=str(code), scope="full", gate=True,
                           allow_p0=False, strict_p0=True, shard="")
    assert module.prepare(args) == 0
    runtime = project / "land-source/runtime/analysis"
    units = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
    unit = units["shards"][0]
    (project / "land-source/runtime/source_slices.yaml").write_text(
        yaml.safe_dump({"slices": {unit["id"]: [str(source)]}}), encoding="utf-8")
    result = {"shard": unit["id"], "stage": "land-source", "inputs_hash": unit["inputs_hash"],
              "checked": units["checklist"], "unknowns": [], "findings": [],
              "checked_files": [str(source)], "source_map": [{"file": str(source),
              "status": "mapped", "dd_refs": ["blueprint/server/dd_data.md#Fixture"]}]}
    (runtime / "shards" / (unit["id"] + ".json")).write_text(json.dumps(result), encoding="utf-8")
    assert module.merge(args) == 0
    assert module.check(args) == 0
    return module, project, runtime, args, change


def test_first_formal_prepare_without_code_root_preserves_all_files(tmp_path, monkeypatch, capsys):
    import yaml

    for raw in ("", "  "):
        root = tmp_path / ("empty" if not raw else "blank")
        project = root / "module"
        design = project / "blueprint/server/dd_data.md"
        design.parent.mkdir(parents=True)
        design.write_text("### Fixture\n", encoding="utf-8")
        (project / "change.yaml").write_text(yaml.safe_dump({"game_info": {"logic_series": "alpha"},
            "project_info": {"server_code_root": ""}}), encoding="utf-8")
        saved = project / "land-source/runtime/analysis/check.md"
        saved.parent.mkdir(parents=True)
        saved.write_text("用户报告\n", encoding="utf-8")
        module = load_module()
        monkeypatch.setattr(module, "ROOT", root)
        monkeypatch.setattr(module, "CHANGE", root / "missing-change.yaml")
        monkeypatch.setattr(module, "SPCE", root / "missing-spce.json")
        args = SimpleNamespace(module_dir=str(project), stage="land-source", config=str(module.DEFAULT_CONFIG),
                               layer_config="", code_root=raw, scope="full")
        before_files = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
        before_dirs = {p for p in root.rglob("*") if p.is_dir()}
        capsys.readouterr()
        assert module.prepare(args) != 0
        message = capsys.readouterr().out
        assert "code_root" in message and "缺" in message
        assert {p: p.read_bytes() for p in root.rglob("*") if p.is_file()} == before_files
        assert {p for p in root.rglob("*") if p.is_dir()} == before_dirs
        assert not (saved.parent / "units.yaml").exists()
        code = root / "code"
        source = code / "src/game_alpha/example.cpp"
        source.parent.mkdir(parents=True)
        source.write_text("源码\n", encoding="utf-8")
        (project / "blueprint/server/units.yaml").write_text("units: []\n", encoding="utf-8")
        bindings = project / "blueprint/runtime/bindings.yaml"
        bindings.parent.mkdir(parents=True)
        bindings.write_text("bindings: {}\n", encoding="utf-8")
        (project / "change.yaml").write_text(yaml.safe_dump({"game_info": {"logic_series": "alpha"},
            "project_info": {"server_code_root": str(code)}}), encoding="utf-8")
        monkeypatch.setattr(module, "layout_path", lambda *args, **kwargs: None)
        assert module.prepare(args) == 0
        units = yaml.safe_load((saved.parent / "units.yaml").read_text(encoding="utf-8"))
        assert units["source_hash"] == module.source_hash([str(source.resolve())])
        assert saved.read_text(encoding="utf-8") == "用户报告\n"


def test_missing_source_snapshot_never_writes_check_report(tmp_path, monkeypatch, capsys):
    import yaml

    module, project, runtime, args, _ = _identity_run(tmp_path, monkeypatch,
        {"game_id": "123", "logic_series": "alpha", "logic_game": "example"})
    units_path = runtime / "units.yaml"
    units = yaml.safe_load(units_path.read_text(encoding="utf-8"))
    check = runtime / "check.md"
    for value in (None, "", "invalid"):
        if value is None:
            units.pop("source_hash", None)
        else:
            units["source_hash"] = value
        units_path.write_text(yaml.safe_dump(units, allow_unicode=True, sort_keys=False), encoding="utf-8")
        for exists in (True, False):
            if exists:
                check.write_text("用户保留的检查报告\n", encoding="utf-8")
            elif check.exists():
                check.unlink()
            before = {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}
            capsys.readouterr()
            for method in (module.prepare, module.merge, module.check, module.check_shards):
                assert method(args) != 0
                assert "source_hash" in capsys.readouterr().out
                assert {p: p.read_bytes() for p in project.rglob("*") if p.is_file()} == before
                assert check.exists() == exists


def test_units_top_level_changes_cannot_reuse_old_findings(tmp_path, monkeypatch, capsys):
    import yaml

    for mode in ("clear_source_hash", "refresh_source_hash", "high_risk_only"):
        root = tmp_path / mode
        root.mkdir()
        module, project, runtime, args, _ = _identity_run(root, monkeypatch,
            {"game_id": "123", "logic_series": "alpha", "logic_game": "example"})
        path = runtime / "units.yaml"
        units = yaml.safe_load(path.read_text(encoding="utf-8"))
        if mode == "high_risk_only":
            units[mode] = not units[mode]
        else:
            source = Path(units["source_files"][0])
            source.write_text("source changed\n", encoding="utf-8")
            units["source_hash"] = "" if mode == "clear_source_hash" else module.source_hash([str(source)])
        path.write_text(yaml.safe_dump(units, allow_unicode=True, sort_keys=False), encoding="utf-8")
        paths = module.stage_paths(project, module.load_stage(args.stage, Path(args.config)))
        before = {name: paths[name].read_bytes() for name in ("units", "findings", "report", "fix_plan")}
        prior_check = paths["check"].read_bytes()
        capsys.readouterr()
        assert module.check(args) != 0, mode
        if mode == "clear_source_hash":
            assert "source_hash" in capsys.readouterr().out
            assert paths["check"].read_bytes() == prior_check
        else:
            assert "同代摘要" in paths["check"].read_text(encoding="utf-8")
        assert {name: paths[name].read_bytes() for name in before} == before


def test_formal_code_requires_valid_source_snapshot_before_merge_or_check(tmp_path, monkeypatch, capsys):
    import yaml

    for name, value in (("missing", None), ("null", None), ("empty", ""), ("space", "  "),
                        ("nonhex", "g" * 16), ("short", "a" * 15),
                        ("long", "a" * 17), ("uppercase", "A" * 16),
                        ("number", 123), ("list", ["a" * 16]), ("object", {"hash": "a" * 16})):
        root = tmp_path / name
        root.mkdir()
        module, project, runtime, args, _ = _identity_run(root, monkeypatch,
            {"game_id": "123", "logic_series": "alpha", "logic_game": "example"})
        path = runtime / "units.yaml"
        units = yaml.safe_load(path.read_text(encoding="utf-8"))
        if name == "missing":
            units.pop("source_hash")
        else:
            units["source_hash"] = value
        path.write_text(yaml.safe_dump(units, allow_unicode=True, sort_keys=False), encoding="utf-8")
        source = Path(units["source_files"][0])
        paths = module.stage_paths(project, module.load_stage(args.stage, Path(args.config)))
        protected = [path, source, runtime / "shards/dd_data.json"] + [paths[key] for key in ("findings", "report", "fix_plan")]
        before = {p: p.read_bytes() for p in protected}
        capsys.readouterr()
        assert module.merge(args) != 0, name
        assert "source_hash" in capsys.readouterr().out
        assert module.check(args) != 0, name
        assert "source_hash" in capsys.readouterr().out
        assert {p: p.read_bytes() for p in protected} == before


def test_changed_source_and_cleared_snapshot_cannot_be_remerged(tmp_path, monkeypatch, capsys):
    import yaml

    module, project, runtime, args, _ = _identity_run(tmp_path, monkeypatch,
        {"game_id": "123", "logic_series": "alpha", "logic_game": "example"})
    path = runtime / "units.yaml"
    units = yaml.safe_load(path.read_text(encoding="utf-8"))
    source = Path(units["source_files"][0])
    source.write_text("source changed\n", encoding="utf-8")
    units["source_hash"] = ""
    path.write_text(yaml.safe_dump(units, allow_unicode=True, sort_keys=False), encoding="utf-8")
    paths = module.stage_paths(project, module.load_stage(args.stage, Path(args.config)))
    protected = [path, source, runtime / "shards/dd_data.json"] + [paths[key] for key in ("findings", "report", "fix_plan")]
    before = {p: p.read_bytes() for p in protected}
    capsys.readouterr()
    assert module.merge(args) != 0
    assert "source_hash" in capsys.readouterr().out
    assert module.check(args) != 0
    assert "source_hash" in capsys.readouterr().out
    assert {p: p.read_bytes() for p in protected} == before


def test_valid_but_outdated_source_snapshot_blocks_merge_and_check(tmp_path, monkeypatch):
    import yaml

    module, _, runtime, args, _ = _identity_run(tmp_path, monkeypatch,
        {"game_id": "123", "logic_series": "alpha", "logic_game": "example"})
    units = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
    source = Path(units["source_files"][0])
    source.write_text("source changed\n", encoding="utf-8")
    before = source.read_bytes()
    assert module.check(args) != 0
    assert "源码内容已变化" in (runtime / "check.md").read_text(encoding="utf-8")
    assert module.merge(args) != 0
    assert source.read_bytes() == before


def test_historical_missing_source_snapshot_cannot_be_refreshed_in_place(tmp_path, monkeypatch, capsys):
    import yaml

    module, project, runtime, args, _ = _identity_run(tmp_path, monkeypatch,
        {"game_id": "123", "logic_series": "alpha", "logic_game": "example"})
    path = runtime / "units.yaml"
    units = yaml.safe_load(path.read_text(encoding="utf-8"))
    units.pop("source_hash")
    path.write_text(yaml.safe_dump(units, allow_unicode=True, sort_keys=False), encoding="utf-8")
    paths = module.stage_paths(project, module.load_stage(args.stage, Path(args.config)))
    protected = [path, Path(units["source_files"][0]), runtime / "shards/dd_data.json"] + [paths[key] for key in ("findings", "report", "fix_plan")]
    before = {p: p.read_bytes() for p in protected}
    capsys.readouterr()
    assert module.prepare(args) != 0
    assert "source_hash" in capsys.readouterr().out
    assert {p: p.read_bytes() for p in protected} == before


def test_sample_diagnostics_are_not_a_formal_gate(tmp_path, monkeypatch):
    import yaml

    module, _, _, args, _ = _identity_run(tmp_path, monkeypatch,
        {"game_id": "123", "logic_series": "alpha", "logic_game": "example"})
    args.scope = "sample"
    args.analysis_dir = str(tmp_path / "sample-diagnostic")
    args.gate = False
    assert module.prepare(args) == 0
    runtime = Path(args.analysis_dir)
    units = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
    assert units["scope"] == "sample"
    unit = units["shards"][0]
    source = units["source_files"][0]
    result = {"shard": unit["id"], "stage": "land-source", "inputs_hash": unit["inputs_hash"],
              "checked": units["checklist"], "unknowns": [], "findings": [],
              "checked_files": [source], "source_map": [{"file": source, "status": "mapped",
              "dd_refs": ["blueprint/server/dd_data.md#Fixture"]}]}
    (runtime / "shards" / (unit["id"] + ".json")).write_text(json.dumps(result), encoding="utf-8")
    assert module.merge(args) == 0
    assert module.check(args) == 0
    args.gate = True
    assert module.check(args) != 0
    assert "sample" in (runtime / "check.md").read_text(encoding="utf-8")


def test_units_binding_missing_or_bytes_changed_blocks(tmp_path, monkeypatch):
    module, project, _, args, _ = _identity_run(tmp_path, monkeypatch,
        {"game_id": "123", "logic_series": "alpha", "logic_game": "example"})
    paths = module.stage_paths(project, module.load_stage(args.stage, Path(args.config)))
    original = paths["findings"].read_bytes()
    payload = json.loads(original)
    del payload["output_sha256"]["units"]
    paths["findings"].write_text(json.dumps(payload), encoding="utf-8")
    assert module.check(args) != 0
    assert "先备份" in paths["check"].read_text(encoding="utf-8")
    paths["findings"].write_bytes(original)
    assert module.check(args) == 0
    with paths["units"].open("ab") as stream:
        stream.write(b"\n")
    assert module.check(args) != 0
    assert "同代摘要" in paths["check"].read_text(encoding="utf-8")


def test_identity_drift_blocks_old_evidence_before_prepare_merge_and_check(tmp_path, monkeypatch):
    import yaml
    for local in (True, False):
        for field in ("game_id", "logic_series", "logic_game"):
            root = tmp_path / (str(local) + field)
            root.mkdir()
            identity = {"game_id": "123", "logic_series": "alpha", "logic_game": "example"}
            module, project, runtime, args, change = _identity_run(root, monkeypatch, identity, local=local)
            original_units = (runtime / "units.yaml").read_bytes()
            original_shard = (runtime / "shards/dd_data.json").read_bytes()
            identity[field] += "_changed"
            change.write_text(yaml.safe_dump({"game_info": identity}), encoding="utf-8")
            assert module.merge(args) != 0, field
            assert module.check(args) != 0, field
            assert module.prepare(args) != 0, field
            assert (runtime / "units.yaml").read_bytes() == original_units
            assert (runtime / "shards/dd_data.json").read_bytes() == original_shard


def test_identity_missing_blocks_but_client_only_and_identical_changes_do_not(tmp_path, monkeypatch):
    import yaml
    for field in ("game_id", "logic_series", "logic_game"):
        root = tmp_path / field
        root.mkdir()
        identity = {"game_id": "123", "logic_series": "alpha", "logic_game": "example"}
        module, _, runtime, args, change = _identity_run(root, monkeypatch, identity)
        change.write_text(yaml.safe_dump({"game_info": dict(identity, play_key="client_only")}), encoding="utf-8")
        assert module.merge(args) == 0
        assert module.check(args) == 0
        assert module.prepare(args) == 0
        original = (runtime / "units.yaml").read_bytes()
        del identity[field]
        change.write_text(yaml.safe_dump({"game_info": identity}), encoding="utf-8")
        assert module.merge(args) != 0
        assert module.check(args) != 0
        assert module.prepare(args) != 0
        assert (runtime / "units.yaml").read_bytes() == original


def test_module_local_global_identity_conflict_and_identity_free_diagnostics(tmp_path, monkeypatch):
    import yaml
    module, project, _, args, _ = _identity_run(tmp_path, monkeypatch,
        {"game_id": "123", "logic_series": "alpha", "logic_game": "example"})
    module.CHANGE.write_text(yaml.safe_dump({"game_info": {"game_id": "other", "logic_series": "other"}}), encoding="utf-8")
    assert module.merge(args) != 0
    assert module.check(args) != 0
    module.CHANGE.unlink()
    assert project.name == "explicit-module"

    stage = project / "brief/stages"
    stage.mkdir(parents=True)
    (stage / "card.md").write_text("依据\n", encoding="utf-8")
    (project / "brief/source_manifest.json").write_text("{}\n", encoding="utf-8")
    (project / "change.yaml").write_text("{}\n", encoding="utf-8")
    args.stage = "brief"
    assert module.prepare(args) == 0
    runtime = project / "brief/runtime/analysis"
    units = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
    unit = units["shards"][0]
    result = {"shard": unit["id"], "stage": args.stage, "inputs_hash": unit["inputs_hash"],
              "checked": units["checklist"], "unknowns": [], "findings": []}
    (runtime / "shards/card.json").write_text(json.dumps(result), encoding="utf-8")
    assert module.merge(args) == 0
    assert module.check(args) == 0
    bad = dict(result, findings=[{"atom_id": "R-1", "kind": "requirement", "severity": "P0",
                                  "evidence": "card.md:1 以及说明", "detail": "格式错误",
                                  "fixable": False, "suggest": "改成单行"}])
    (runtime / "shards/card.json").write_text(json.dumps(bad), encoding="utf-8")
    args.shard = ""
    assert module.check_shards(args) == 1
    good = dict(result, findings=[{"atom_id": "R-1", "kind": "requirement", "severity": "P0",
                                   "evidence": "brief/stages/card.md:1", "detail": "一句问题",
                                   "fixable": False, "suggest": "一句建议"}])
    (runtime / "shards/card.json").write_text(json.dumps(good), encoding="utf-8")
    assert module.check_shards(args) == 0


def test_old_units_and_identity_snapshot_are_not_silently_rebound(tmp_path, monkeypatch):
    import yaml
    for mode in ("legacy_missing", "legacy_mismatch", "snapshot_mismatch"):
        root = tmp_path / mode
        root.mkdir()
        identity = {"game_id": "123", "logic_series": "alpha", "logic_game": "example"}
        module, _, runtime, args, change = _identity_run(root, monkeypatch, identity)
        path = runtime / "units.yaml"
        units = yaml.safe_load(path.read_text(encoding="utf-8"))
        if mode.startswith("legacy"):
            units.pop("identity", None)
            if mode == "legacy_missing":
                units.pop("game")
            else:
                identity["logic_game"] = "changed"
                change.write_text(yaml.safe_dump({"game_info": identity}), encoding="utf-8")
        else:
            units["game"] = "other"
        path.write_text(yaml.safe_dump(units), encoding="utf-8")
        before = path.read_bytes()
        assert module.merge(args) != 0
        assert module.check(args) != 0
        assert module.prepare(args) != 0
        assert path.read_bytes() == before


def test_diagnostic_identity_cannot_be_added_using_directory_fallback(tmp_path, monkeypatch):
    import yaml
    module = load_module()
    monkeypatch.setattr(module, "CHANGE", tmp_path / "global.yaml")
    monkeypatch.setattr(module, "SPCE", tmp_path / "missing.json")
    project = tmp_path / "module"
    stage = project / "brief/stages"
    stage.mkdir(parents=True)
    (stage / "card.md").write_text("依据\n", encoding="utf-8")
    (project / "brief/source_manifest.json").write_text("{}\n", encoding="utf-8")
    change = project / "change.yaml"
    change.write_text("{}\n", encoding="utf-8")
    args = SimpleNamespace(module_dir=str(project), stage="brief", config=str(module.DEFAULT_CONFIG),
                           layer_config="", code_root="", scope="full", gate=True, shard="")
    assert module.prepare(args) == 0
    path = project / "brief/runtime/analysis/units.yaml"
    before = path.read_bytes()
    change.write_text(yaml.safe_dump({"game_info": {"game_id": "module"}}), encoding="utf-8")
    assert module.prepare(args) != 0
    assert module.merge(args) != 0
    assert module.check(args) != 0
    assert path.read_bytes() == before


def test_legacy_directory_fallback_retains_compatibility(tmp_path, monkeypatch):
    import yaml
    module, _, runtime, args, change = _identity_run(tmp_path, monkeypatch,
        {"game_id": "explicit-module", "logic_series": "alpha", "logic_game": "example"})
    path = runtime / "units.yaml"
    units = yaml.safe_load(path.read_text(encoding="utf-8"))
    units.pop("identity")
    path.write_text(yaml.safe_dump(units), encoding="utf-8")
    assert module.merge(args) == 0
    assert module.check(args) == 0
    assert module.prepare(args) == 0
    assert "identity" not in yaml.safe_load(path.read_text(encoding="utf-8"))


def test_unambiguous_legacy_identity_can_be_reused(tmp_path, monkeypatch):
    import yaml
    module, _, runtime, args, _ = _identity_run(tmp_path, monkeypatch,
        {"game_id": "123", "logic_series": "alpha", "logic_game": "example"})
    path = runtime / "units.yaml"
    units = yaml.safe_load(path.read_text(encoding="utf-8"))
    units.pop("identity")
    path.write_text(yaml.safe_dump(units), encoding="utf-8")
    assert module.merge(args) == 0
    assert module.check(args) == 0
    assert module.prepare(args) == 0
    assert "identity" not in yaml.safe_load(path.read_text(encoding="utf-8"))


def test_implicit_module_is_resolved_from_current_global_game_id(tmp_path, monkeypatch):
    import pytest
    import yaml
    module = load_module()
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "CHANGE", tmp_path / "change.yaml")
    module.CHANGE.write_text(yaml.safe_dump({"game_info": {"game_id": "123"}}), encoding="utf-8")
    assert module.resolve_module_dir("") == (tmp_path / "run/123").resolve()
    explicit = tmp_path / "explicit"
    assert module.resolve_module_dir(str(explicit)) == explicit
    module.CHANGE.write_text("{}\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="game_info.game_id"):
        module.resolve_module_dir("")


def test_numeric_default_game_id(tmp_path, monkeypatch):
    module = load_module()
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "CHANGE", tmp_path / "change.yaml")
    module.CHANGE.write_text("game_info:\n  game_id: 123\n", encoding="utf-8")
    assert module.resolve_module_dir("") == (tmp_path / "run/123").resolve()


def test_fixed_identity_conflicts_block_all_entrypoints(tmp_path, monkeypatch):
    import yaml
    identity = {"game_id": "123", "logic_series": "alpha", "logic_game": "example"}
    module, _, runtime, args, _ = _identity_run(tmp_path, monkeypatch, identity)
    fixed = tmp_path / "req/xc_spce_info.json"
    fixed.parent.mkdir(parents=True)
    for field in identity:
        fixed_data = {"game_id": "123", "server": {"logic_series": "alpha", "logic_game": "example"}}
        if field == "game_id":
            fixed_data[field] = "different"
        else:
            fixed_data["server"][field] = "different"
        fixed.write_text(json.dumps(fixed_data), encoding="utf-8")
        before = (runtime / "units.yaml").read_bytes()
        assert module.merge(args) != 0, field
        assert module.check(args) != 0, field
        assert module.prepare(args) != 0, field
        assert (runtime / "units.yaml").read_bytes() == before
    fixed.write_text(json.dumps({"game_id": "123", "server": {"logic_series": "alpha", "logic_game": "example"}}), encoding="utf-8")
    module.CHANGE.write_text(yaml.safe_dump({"game_info": identity}), encoding="utf-8")
    assert module.merge(args) == 0
    assert module.check(args) == 0


def test_fixed_identity_uses_pointed_game_config_and_missing_is_blocked(tmp_path, monkeypatch):
    identity = {"game_id": "123", "logic_series": "alpha", "logic_game": "example"}
    module, _, runtime, args, _ = _identity_run(tmp_path, monkeypatch, identity)
    fixed = tmp_path / "req/xc_spce_info.json"
    fixed.parent.mkdir(parents=True)
    fixed.write_text(json.dumps({"project_profile": "demo", "game_id": "123"}), encoding="utf-8")
    assert module.merge(args) != 0
    fixed.write_text(json.dumps({
        "project_profile": "demo",
        "game_id": "123",
        "server": {"logic_series": "alpha", "logic_game": "example"},
    }), encoding="utf-8")
    assert module.merge(args) == 0
    assert module.check(args) == 0
    fixed.write_text(json.dumps({
        "project_profile": "demo",
        "game_id": "123",
        "server": {"logic_series": "other", "logic_game": "example"},
    }), encoding="utf-8")
    before = (runtime / "units.yaml").read_bytes()
    assert module.merge(args) != 0
    assert module.check(args) != 0
    assert (runtime / "units.yaml").read_bytes() == before


def test_explicit_fresh_directory_rejects_existing_files_and_module_overlap(tmp_path, monkeypatch):
    import pytest
    identity = {"game_id": "123", "logic_series": "alpha", "logic_game": "example"}
    module, project, _, args, _ = _identity_run(tmp_path, monkeypatch, identity)
    args.analysis_dir = str(project / "land-source/runtime/other")
    with pytest.raises(SystemExit, match="重叠"):
        module.prepare(args)
    target = tmp_path / "occupied"
    target.mkdir()
    existing = target / "important.txt"
    existing.write_text("原始内容", encoding="utf-8")
    args.analysis_dir = str(target)
    with pytest.raises(SystemExit, match="非空"):
        module.prepare(args)
    with pytest.raises(SystemExit, match="非空"):
        module.check(args)
    assert existing.read_text(encoding="utf-8") == "原始内容"


def test_configured_code_root_change_blocks_without_explicit_override(tmp_path, monkeypatch):
    import yaml
    identity = {"game_id": "123", "logic_series": "alpha", "logic_game": "example"}
    module, project, runtime, args, change = _identity_run(tmp_path, monkeypatch, identity)
    before = (runtime / "units.yaml").read_bytes()
    args.code_root = ""
    change.write_text(yaml.safe_dump({"game_info": identity, "project_info": {
        "server_code_root": str(tmp_path / "new-code")}}), encoding="utf-8")
    for method in (module.prepare, module.merge, module.check):
        assert method(args) != 0
    assert (runtime / "units.yaml").read_bytes() == before


def test_independent_directory_cannot_be_rebound_to_another_module(tmp_path, monkeypatch):
    import yaml
    identity = {"game_id": "123", "logic_series": "alpha", "logic_game": "example"}
    module, _, _, args, _ = _identity_run(tmp_path, monkeypatch, identity)
    args.analysis_dir = str(tmp_path / "fresh")
    assert module.prepare(args) == 0
    path = Path(args.analysis_dir) / "units.yaml"
    units = yaml.safe_load(path.read_text(encoding="utf-8"))
    units.pop("module_dir")
    path.write_text(yaml.safe_dump(units), encoding="utf-8")
    before = {p: p.read_bytes() for p in path.parent.rglob("*") if p.is_file()}
    assert module.prepare(args) != 0
    assert module.merge(args) != 0
    assert module.check(args) != 0
    assert all(p.read_bytes() == content for p, content in before.items())


def test_explicit_code_root_and_scope_mismatch_do_not_mutate_old_units(tmp_path, monkeypatch):
    identity = {"game_id": "123", "logic_series": "alpha", "logic_game": "example"}
    module, _, runtime, args, _ = _identity_run(tmp_path, monkeypatch, identity)
    before = (runtime / "units.yaml").read_bytes()
    original_root = args.code_root
    args.code_root = str(tmp_path / "new-code")
    for method in (module.prepare, module.merge, module.check):
        assert method(args) != 0
    args.code_root = original_root
    args.scope = "sample"
    for method in (module.prepare, module.merge, module.check):
        assert method(args) != 0
    assert (runtime / "units.yaml").read_bytes() == before


def test_explicit_fresh_analysis_retains_old_identity_and_code_evidence(tmp_path, monkeypatch):
    import yaml
    identity = {"game_id": "explicit-module", "logic_series": "alpha", "logic_game": "example"}
    module, project, runtime, args, _ = _identity_run(tmp_path, monkeypatch, identity)
    units_path = runtime / "units.yaml"
    units = yaml.safe_load(units_path.read_text(encoding="utf-8"))
    units.pop("identity")
    units_path.write_text(yaml.safe_dump(units), encoding="utf-8")
    before = {path: path.read_bytes() for path in runtime.rglob("*") if path.is_file()}
    args.analysis_dir = str(tmp_path / "fresh-analysis")
    new_source = tmp_path / "new-code/src/game_alpha/new.cpp"
    new_source.parent.mkdir(parents=True)
    new_source.write_text("new source", encoding="utf-8")
    args.code_root = str(tmp_path / "new-code")
    assert module.prepare(args) == 0
    new_units = yaml.safe_load((Path(args.analysis_dir) / "units.yaml").read_text(encoding="utf-8"))
    assert new_units["stale"] == ["dd_data"]
    assert new_units["source_files"] == [str(new_source.resolve())]
    assert not (Path(args.analysis_dir) / "shards/dd_data.json").exists()
    assert all(path.read_bytes() == content for path, content in before.items())
    assert module.prepare(args) == 0
    assert all(path.read_bytes() == content for path, content in before.items())
    unit = new_units["shards"][0]
    fresh = Path(args.analysis_dir)
    (fresh / "source_slices.yaml").write_text(yaml.safe_dump({"slices": {unit["id"]: [str(new_source)]}}), encoding="utf-8")
    result = {"shard": unit["id"], "stage": "land-source", "inputs_hash": unit["inputs_hash"],
              "checked": new_units["checklist"], "unknowns": [], "findings": [],
              "checked_files": [str(new_source)], "source_map": [{"file": str(new_source),
              "status": "mapped", "dd_refs": ["blueprint/server/dd_data.md#Fixture"]}]}
    (fresh / "shards/dd_data.json").write_text(json.dumps(result), encoding="utf-8")
    assert module.merge(args) == 0
    assert module.check(args) == 0
    assert all(path.read_bytes() == content for path, content in before.items())
