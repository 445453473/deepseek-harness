# 客户端音效配置（{PlayKey}GameSoundConfig + SoundController）

## 1. {PlayKey}GameSoundConfig.ts 内容

| 内容 | 说明 |
|------|------|
| `enum Dialect` | 方言/性别：`SichuanMan=0`/`SichuanWoman=1`/`NormalMan=2`/`NormalWoman=3` |
| `enum ActionSoundKey` | 动作音效 Key：`PLAY=1001`/`PENG`/`GANG`/`HU`/`ZIMO`/`XIA_YU` |
| `enum MahSoundKey` | 牌值音效 Key：万 17~25、条 33~41、筒 49~57（牌值→音效 key） |
| `const GameSoundConfig` | 含 `bundleName`(=ResBundle)、`bgMusic`、常用特效音路径（chuPai/start/countdown2/gangfen 等） |
| `const GameActionSoundConfig` | `ISoundInfoMap`：分方言×性别的动作音效路径表（Sichuan 系为数组可随机） |

## 2. 音效控制器（`script/control/{PlayKey}SoundController.ts`）

`@gf.bean()`，`extends gf.Bean`，音效播放统一走它（手牌控件音效方法置空）：

| 方法 | 职责 |
| --- | --- |
| `playBg()` | 停旧音乐，循环播 `GameSoundConfig.bgMusic` |
| `stopMusic()` | 停音乐 |
| `playActionSound(action, mahValue?, sex?)` | 配音开关检查（`sound.getDialectOpen()`）→ 方言×性别选表（四川/普通话×男/女，读 `GameActionSoundConfig[dialect]`）→ PLAY 按牌值取音、其余按 action 取 → 多候选随机 1 个 |
| `playEffectSound(name)` | 直接播特效音 |

> 性别来源 `TableData.inst.getPlayerSex(localSeat)`，1 男其余女，默认男。

## 3. 禁止

- 禁在 View 里直播音效：统一走 `{PlayKey}SoundController`
- 禁音效路径硬编码散落（集中在 `GameSoundConfig`/`GameActionSoundConfig`）
- 禁手牌控件播音效（`{PlayKey}PlayerHandCards` 音效方法置空）
