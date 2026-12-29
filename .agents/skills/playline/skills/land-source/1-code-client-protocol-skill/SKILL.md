---
name: 1-code-client-protocol-skill
description: >
  用 tool-proto-ts.py（protoc + ts-proto）将 contract 的 .proto 编译为 .ts。
  用于 land-source 客户端第 1 步：编译协议并重拍写前快照，在写码 prewrite 之前。
  触发：客户端协议 / client-protocol-code。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# code-client-protocol-skill

运行 `scripts/tool-proto-ts.py`（protoc + ts-proto）编译 `contract/protocol/*.proto`。本步不读设计知识卡，只读 proto、`client_scope.yaml` 与 `proto_parse_result.json`。

前置：`contract/protocol/*.proto` 已存在。

## 变更集前置（强制）

> 通用前置规则：`../code-skill/references/change-set-rules.md`。

- `create` / `regenerate` 覆盖写出。`edit` / `no-change` 不覆盖已有文件。
- 变更集没声明、工作区也没有该 `*_protocol.ts` 时，脚本按 proto 编译落盘。协议 ts 没有第二条生成路径，不能因原子链路没写 create 就跳过再判「未生成任何产物」。
- 未声明但文件已在盘上时不覆盖基线。本步一个文件都没写、目标却都在盘上，返回 0。

## 调用

`--module-dir` 必填，如 `run/<module>`。

## 执行

1. 确认参数；硬阻断：`contract/protocol/` 目录无 `.proto` 文件则停。读 `references/yaml/bundle.yaml` 的 `input_files` 确认输入。
2. 执行脚本：
   ```bash
   py -3 <技能包根>/skills/land-source/1-code-client-protocol-skill/scripts/tool-proto-ts.py \
     --module-dir run/<module> \
     --scope run/<module>/blueprint/runtime/client_scope.yaml
   ```
   `create` / `regenerate` 覆盖写出；未声明且目标不存在的协议文件按 proto 编译落盘；已存在且未要求覆盖的不改。
   基线拷贝进本玩法 bundle 的模板协议，在对应 `{series}_protocol.ts` / `{game}_protocol.ts` 已落盘、且本批 proto 不再编译这个旧文件名时删除（含 `.ts.meta`）。只改本玩法 bundle 里仍 import 旧模块的脚本，枚举名按脚手架替换表改。写盘前核对落点：扫描根必须正好是 `assets/<client_res_id>`，路径落在 `assets/<baseline>`（或 `template_client_code`）时脚本失败，且失败前不改文件。
2.1 生成物类型：脚本会确保 `dts/protobuf-global.d.ts`（type-only 全局 `protobuf`）。禁止给 `*_protocol.ts` 加 `import * as protobuf from ".../protobufjs"`；Cocos 运行时会报「不支持目录导入」。编译出现 `TS2304/TS2686 protobuf` 时先查该 shim。
3. 校验：脚本返回 0 + 每个非 import-only 的 `.proto` 对应 `.ts` 存在；`lml_protocol.proto` 只作依赖，不重复落盘。
4. 脚本在成功落盘后 `--reset` 重拍 `client_pre_code_snapshot.json`，清空 `client_prewrite_log.json`，并重建 `client_action_plan.json`。`--reset` 只更新这张字节底片，不覆盖 `client_input_snapshot.json`。写前底片必须是这次 import 改写之后的字节，后续 prewrite 用它看文件有没有被别人改过。详设动作是否写错只对照输入快照和基线，不拿重拍后的快照再判一遍。禁止在回归步重拍。

## 禁止

- 禁止手写 `*_protocol.ts`——proto 编译由脚本全自动生成
- 禁止修改 proto 编译产物
- 禁止修改基线模板目录。脚本拒绝一切落在模板内的写盘；扫描根不是本玩法 bundle 时直接失败
- 无 TBD / ??? / 待补充 / 待确认（TypeScript 可选属性 `?` 合法）

完成后打印：`✅ code-protocol 已完成`。
