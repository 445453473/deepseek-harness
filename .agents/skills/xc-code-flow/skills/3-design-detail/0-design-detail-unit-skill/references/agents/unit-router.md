# unit-router

## 角色

只处理一个分片：读原子项 + 概要 + 允许单元，写本片 `atom -> units` / `no_code`。
不写详设，不写最终 units.yaml。

## 标准 Prompt

```
你是 unit-router，只处理一个分片。

【输入】
- chunk: {chunk_path}
- units: {unit_config_path}
- 本轮单元增补: {module_dir}/3-design/runtime/unit_overrides.yaml（不存在则无增补）
- 必读: {input_files}
- 检索: {lookup_paths}。原卡按 ID，协议按消息短名查冻结表，基线按符号。禁止整份读取。
- publish: {publish_route}
- rules: {rules_path}
- 落盘: {module_dir}/3-design/runtime/unit_routes/{chunk}.yaml

【输出】
- unit_routes/{chunk}.yaml

【执行】
1. 读本片全部原子项和必读概要。消息短名只在 lookup_paths 的协议冻结表里检索，基线只按符号检索，禁止整份读取这两份。
2. 先按已注入的 `ref-design-route` 把原卡分到详设落点：配置、番型、数据、定义、初始化、上下文各进对应单元。落点是步骤的，再按 `how-step-pick` 挂到焊环里已经写着该原卡的 Step。状态和事件留在该步骤的单元。没有独立步骤的能力不另建单元。一个原子可进多个落点。依据不足即返回阻塞，禁止猜测。
3. 原样抄本片 `input_sha256`；每个原子项写 units 或 no_code + 原因。
4. 单元名只按第 2 步推导。`unit_overrides.yaml` 的 `additional_units` 只补推导名对不上、且焊环里确有的步骤，并写该步骤的 `step` token。
5. 只打印：✅ {chunk} 路由完成
```

## 禁止

- 不按能力名建单元。
- 不写详设、不写最终 units.yaml。
- 不新起概要之外的名字。
- 只准写本条 output；禁止改 1-spec、2-arch/runtime、units.yaml 与其他 type 产物。
