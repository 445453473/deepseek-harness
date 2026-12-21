# 基线增量工具（P0）

只读试点用；不改现有派发与闸门。

## 1. 生成基线清单

```bash
py -3 <技能包根>/xc/tools/common/tool-common-baseline-scan.py --module <module>
py -3 <技能包根>/xc/tools/common/tool-common-baseline-scan.py --module <module> --check
```

- 2-arch 生成：`--out xtemp/<module>/2-arch/runtime/baseline_manifest.yaml`
- 稳定归档：`xtemp/stable/<series>/<module>/baseline_manifest.yaml`
- `baseline-accept` 读清单时：先取 `<module>/2-arch/runtime/baseline_manifest.yaml`，缺则回落稳定位，再缺回落 `<module>/1-spec/runtime/baseline_manifest.yaml`。
- 确定性：能力按 id 排序；`--check` 有差异 exit 1。
- `coverage.unscanned` 必须显式；索引只作召回与证据入口。

## 2. 运行清单

```bash
py -3 <技能包根>/xc/tools/common/tool-common-run-manifest.py create  --module-dir xtemp/<module> --stage <stage>
py -3 <技能包根>/xc/tools/common/tool-common-run-manifest.py link    --module-dir xtemp/<module> --stage <stage> --artifact <path>
py -3 <技能包根>/xc/tools/common/tool-common-run-manifest.py verify  --module-dir xtemp/<module> --stage <stage>
py -3 <技能包根>/xc/tools/common/tool-common-run-manifest.py summary --module-dir xtemp/<module> --stage <stage>
```

- `stage-run` 固定文件名会覆盖，`summary` 明确标注“精确 / 仅最新”。
- 只做记录与对账，不建新运行系统。

## 3. 验收冻结

```bash
py -3 <技能包根>/xc/tools/common/tool-common-baseline-accept.py \
  --module-dir xtemp/<module> --reviewer <name>
```

- 工作区必须干净；`--allow-dirty` 只用于试点，写入 `identity_status: unverified`。
- 写 `xtemp/stable/<series>/<module>/baseline_ref.yaml`；下一次对表据此判 `verified`。

## 5. 阶段接线

- 1-spec：不做增量匹配，同基线需求在功能点抽取时省略；对基线实现放到详细设计。
- 2-arch：第一步生成 `2-arch/runtime/baseline_manifest.yaml`；配置 / 流程 / 协议按全量收口。
- 3-design：`prepare_unit_input.py` 全量收录原子，不做 `reuse_only` 跳过。
- 4-code：增量以 `patch_plan` / units 为准。
- 开关：`profile.baseline_delta.{enabled,enforce}`；`enforce: warn|strict`。

## 6. 边界

- 不做语义判定；判断由 Agent / 人完成，脚本只校验结构与证据。
- 试点期不阻断派发；验证期告警；正式期再接聚合闸门。
- 改流程 / yaml / 脚本前走 governance-svr。
