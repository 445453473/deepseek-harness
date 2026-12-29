# vendored game_format

来源：https://git.bianfeng.com/x-lab/x-one/tf-replay/game_format.git

固定 commit：

```text
961a240b1acfb46d8234888a7268e4bba2717238
```

只包含测试管线需要的协议：

- `mahjong/scenario.proto`
- `mahjong/scenario_enums.proto`
- `mahjong/tiles.yaml`
- 其余 `scenario_*_enums.proto`

默认由 `adapters/format.py` 直接使用，无需额外凭据。需要更新协议时，显式指定新 commit 或使用 format sync 拉取远端。
