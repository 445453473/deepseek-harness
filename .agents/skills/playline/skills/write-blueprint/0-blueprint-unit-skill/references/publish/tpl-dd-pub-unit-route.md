# 单元路由分片模板

```yaml
version: 1
chunk: chunk_01
input_sha256: <分片中的input_sha256>
atoms:
  <原卡ID>: [<单元ID>]
no_code:
  <原卡ID>: <原因>
```

规则：

- 本片每个原子项要么进 `atoms`，要么进 `no_code`。
- 先按 `ref-design-route` 分到详设落点，步骤再按 `how-step-pick` 对焊环 Step。没有独立步骤的能力不另建单元。
- 不写详设，不写名册，不新起名字。
