# 过手 / 起胡（fact-special）

见对照。

## 1. 对照

- 对照：过手 / `XunLimit*` 有没有、起胡 / `min_fan` 有没有、Init 默认是什么。
- 不对照：巡切边怎么写；`TestHu` 签名。

## 2. 做法

1. 开关在 `BaseConfig`，能不能胡在对应 Step 的 `Judge` / `TestHu` 里查。代码在 `mah_frame/`，不在本目录。路径相对 `{code_root}/src/`。

| 规则 | 开关 | 口径 |
| --- | --- | --- |
| 过手 / `XunLimit*` | `base/base_config.h` 的 `IsXunLimitHu` / `IsXunLimitHuAddFan` / `IsXunLimitPung` / `IsXunLimitChowPlay` / `IsXunLimitPungTKong` | `com_basic` 里 `HuStep::TestHu` 等 |
| 起胡 / `min_fan` | `BaseConfig::SetMinFan` / `GetMinFan` | `HuStep::TestHu` |

2. Init 默认：过手全关；`min_fan=1`。没冻的开关就保持默认。加番胡开了，过手胡**必须**一起开。
3. 底分、封顶、花色数、轮庄、自摸加分、托管这些同样在 `mah_frame/base/base_config.h` 的 `SetXxx` / `GetXxx`，**别另开文件**。JSON key 不写死。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `IsXunLimitHu` / `IsXunLimitHuAddFan` / `IsXunLimitPung` / `IsXunLimitChowPlay` / `IsXunLimitPungTKong` | 过手开关；默认全关 |
| `SetMinFan` / `GetMinFan` | 起胡；默认 `1` |

## 4. 反例

1. 没冻过手却当已开。
2. 加番胡开了、过手胡仍关。
3. 底分 / 封顶另开一份 Config 文件。
