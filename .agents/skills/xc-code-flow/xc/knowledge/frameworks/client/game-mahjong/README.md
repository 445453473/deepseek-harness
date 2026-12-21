# 客户端麻将知识库维护手册

> 目录：`xc/knowledge/frameworks/client/game-mahjong`
> 适用：`10001` / `42320`。扩展游戏的代码也维护在 `assets/42320` 内，知识库不再单独建玩法层。
> 原则：平级目录、固定域集、物理卡按需、**只写规范/方法/流程/功能说明/编码规范，不写代码**。

---

## 1. 目录

```text
game-mahjong/
├── frameworks.yaml
├── README.md
├── 10001/      # 通用基座：27 张基础卡（含 rules/fw-rules-coding.md、fgui/fw-fgui-mah-control.md）
├── 42320/      # 杭州基座：extends 10001；真实 override 卡 + client-delta.md（扩展内容）
```

- `10001`、`42320` 是同级目录；不要嵌套。
- 父子关系只由 `kb.yaml` 的 `extends` 表达。
- 扩展游戏不再建独立知识层；扩展能力/消息/View/缺口统一登记到 `42320/capability.yaml` 与 `42320/client-delta.md`。
- 因为 `assets/42320` 代码本身包含其他玩法扩展，知识库按“当前基座代码实际有什么”登记，不按“哪个游戏扩展”拆层。

---

## 2. 新增一个玩法（不新增知识层）

以 `<game_id>` 为例：

1. 在 `games/<game_id>.yaml` 配置：

   ```yaml
   project_info:
     baseline_game_id: "42320"
   ```

2. 在 `42320/capability.yaml` 追加本玩法涉及的能力：
   - 新消息/新 Cmd/新 View 用 `add` 或 `extend`；
   - 改基座方法用 `override` + `guard`；
   - 保留能力 ID，供 stage / change set 的 `证据` 引用。
3. 在 `42320/client-delta.md` 追加扩展内容：身份、协议、番型、Data、View、缺口。
4. 如生成新的协议 TS，在 `42320/kb.yaml` 的 `code_policy.generated_files` 登记；type shim 登记到 `code_policy.type_shims`。
5. 跑 kb-sync 的文档层检查（见 §5）：`resolve --strict` + `sync-check --strict`。
   知识库不再写代码快照；代码事实以 `3-design/runtime/client_baseline_index.json` 与 4-code 快照为准。

不再需要在 `frameworks.yaml` 注册新玩法层，也不新建 `<game_id>/kb.yaml` / `<game_id>/capability.yaml`。

## 3. 修改基座

1. 改 `10001` 或 `42320` 的卡 / `capability.yaml`。
2. 跑：

   ```bash
   py -3 <技能包根>/xc/tools/common/tool-common-kb-sync.py sync-check \
       --module-dir xtemp/<module> --strict
   ```

3. 处理报告：
   - `inherit_review`：子能力还没登记父哈希；复核后 `accept --all`。
   - `base_drift`：父能力已变；改子层 `capability.yaml` / 增量卡，再复核。
4. 代码事实以 `3-design/runtime/client_baseline_index.json` 与 4-code 快照为准；知识库不生成 `code_snapshot`。

**禁止**用 `accept --all` 直接盖掉 `base_drift`。`accept` 只登记“已复核”，不是修复。

---

## 4. `capability.yaml` 写法

```yaml
- id: CAP-<语义>
  relation: inherit | override | extend | add | unused
  parent: CAP-<父能力>
  name: <功能名>
  description: <功能能力，不写需求编号>
  baseline_card: <父层卡相对路径>
  baseline_section: "<章节>"
  baseline_code: "assets/<client_res_id>/<file>#<Class.method>"
  baseline_range: "<起>-<止>"
  local_card: <本层卡相对路径>
  delta_section: "<章节>"
  delta_code: "assets/<client_res_id>/<file>#<Class.method>"
  delta_members: [<新增成员>]
  delta_range: "<起>-<止>"
  guard: "GameID === <game_id>"
  code_action: no-change | edit | create | delete | none
```

规则：

- 能力主体是「功能 → 卡」映射；`baseline_code` / `delta_code` 只是可选对账线索，不是知识库内容主体。
- `inherit`：`local_card: null`，`code_action: no-change`。
- `override`：必须有 `local_card` + `guard`。
- `extend`：父能力保留；同名容器追加成员时必须有 `delta_members` / `delta_range`。
- `add`：父层没有的新能力。
- `unused`：明确不覆盖，`code_action: none`。
- 目标符号必须带文件；方法写 `文件#Class.method`，不能只写方法名。
- 生成文件（protobuf 产物）放 `kb.yaml` 的 `code_policy.generated_files`，仍要至少一个能力引用它。

### 4.1 隐式继承

子层 `capability.yaml` 不必列全部父能力。解析器会把未列出的父能力补齐为 `inherit` 视图。
所以一个新玩法层通常只需要 5–15 个增量能力，而不是 26+ 个。

### 4.2 父哈希

- `parent_hash` 可写在能力里；
- 更常用 `capability_accept.yaml` 侧车（`accept` 生成），避免改源文件；
- `sync-check` 用解析时的 `parent_hash_at_load` 对比侧车；不一致即 `base_drift`。

---

## 5. kb-sync 命令

**默认只跑文档层**（知识库不写代码）：

```bash
# 1. 结构解析（固定域集 / 能力目录 / 需求编号泄漏）
py -3 <技能包根>/xc/tools/common/tool-common-knowledge-resolve.py resolve \
    --module-dir xtemp/<module> --strict

# 2. 层间同步（父子能力链 / inherit_review / base_drift）
py -3 <技能包根>/xc/tools/common/tool-common-kb-sync.py sync-check \
    --module-dir xtemp/<module> --strict

# 3. 复核后登记父哈希
py -3 <技能包根>/xc/tools/common/tool-common-kb-sync.py accept \
    --module-dir xtemp/<module> --all
```

### 5.1 报告

| 文件 | 用途 |
| --- | --- |
| `3-design/runtime/knowledge/knowledge_check.md` | 结构/固定域集/能力/需求编号泄漏 |
| `3-design/runtime/kb_sync_check.md` | 父哈希漂移 |

### 5.2 常见缺口

- `kb_requirement_id_leak`：删除 `AT-ST-*` / `FP-ST-*` / `SPEC-*`。
- `domain_without_capability`：基础卡没有登记到 `capability.yaml`；补能力或删卡。
- `domain_count_mismatch`：基础卡数量与 `kb.yaml` 的 `expected_domains` 不一致；确认增删后同步该字段。
- `kb_code_heavy`（非阻断）：某张卡 fenced code 字符占比 ≥60%；把实现抄进知识库了，只保留最小正例/反例。

---

## 6. 查询代码归属（代码事实工具）

> 这是查代码事实，不是知识库内容；结果不要回写进知识库。

```bash
py -3 <技能包根>/xc/tools/common/tool-common-knowledge-resolve.py lookup \
    --module-dir xtemp/<module> \
    --file assets/<client_res_id>/script/...ts \
    --symbol <Class.method>
```

输出：

```json
{"ref": "...", "baseline": true, "current": true, "owner": "baseline"}
```

- `owner=baseline`：基座已有，设计里写 `no-change-baseline` 或 `override-baseline`。
- `owner=extension`：本玩法扩展已有，写 `no-change-extension` 或 `modify`。
- `owner=absent`：当前代码没有，写 `add`。

---

## 7. 禁止

- 禁止在知识库写需求编号；只写功能能力与落点。
- 禁止把源码、代码抄本、符号清单、文件哈希写进知识库；示例只允许最小正例/反例。
- 禁止把游戏专属 ID / 符号写进 `skills/3-design-detail` 与 `skills/4-code` 的客户端技能。
- 禁止用 `accept --all` 盖 `base_drift`。
- 禁止在扩展层复制未改写的通用卡。
- 禁止把 `client-delta.md` 写成详细设计正文；它只写“本层能力与落点”。
