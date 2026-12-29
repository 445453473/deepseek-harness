# 实现单元详设规则

## 归属硬卡（生成前）

- 读 `blueprint/runtime/code_ownership.yaml`：`writable` 才允许落实现，`readonly` 禁止设计成要改的落点。
- `series_state=existing` 时系列公共层只读：落点 ② 只允许「复用」；「调整 / 新增」必须落 ③（玩法目录）。`series_state=new` 时 ② 才可调整/新增。
- 框架或只读层没有这段行为：在 writable 的玩法目录继承重写，不停。玩法目录也没有可覆写的钩子：才停这一条并写缺口 / `upstream_blocked`，禁止在 blueprint 临场扩权，禁止询问。

## 分片

- router 每片只处理本片原子项；不读其他分片。
- 每个原子项要么进 `atoms`，要么进 `no_code`。
- 合并后 `bindings.yaml` 是 `atom -> units` 的唯一出处。

## 单元

- 先按已注入的 `ref-design-route` 把原卡分到详设落点。落点是步骤的，再按 `how-step-pick` 对到焊环里已有的 Step。没有独立步骤的能力不另建单元。`additional_units` 只补焊环里确有、推导名对不上的步骤，并写 `step` / `reason` / `evidence`。`step` 对不上焊环，或单元名不是由该步骤推导出来的，闸门拒绝。
- 消息名只取 `hld_proto.md`「协议冻结」表的短名。角色原样保留 `request` / `success` / `error` / `no_response` / `state`，不改写成中文回包词。不采用「协议清单」里的全限定名。

## 归属

- 每条原子项在 `bindings.yaml` 有 `units`，或 `no_code` 且写原因。
- no_code 理由必须写明责任域词之一：客户端 / 房间层 / 框架 / 基类 / 服务端；只写「纯展示」「无协议」等泛词会被判理由不足并进人工确认。
- 一条原子项可落多个单元；一个单元可服务多条原子项。
- 能落到已有步骤单元的，不新建单元。
- 本步只写路由。`atom_refs` / `registry_refs` / `phase_refs` 记在 `units.yaml`，与 `bindings.yaml` 一致。不写 `unit_<type>.md`。
