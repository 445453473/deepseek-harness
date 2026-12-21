<!--
@xc.asset id: fw-config-sound
@layer: fw
@stage: 3-design,4-code
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/config/fw-config-sound.md
@delta: override
@source: assets/42320/script/config/HangzhouMahjongGameSoundConfig.ts, assets/42320/script/control/HangzhouMahjongSoundController.ts
@purpose: 杭州麻将音效配置、四档方言、动作/牌值音效与播放规则
@consumers: client 3-design/4-code
-->

# 客户端音效（杭州麻将 42320）

> 当前 42320 使用 `HangzhouMahjongGameSoundConfig` + `HangzhouMahjongSoundController`（`@gf.bean`，`extends gf.Bean`）。
> 资源包 `bundleName = ResBundle = "42320"`，但路径沿用 `scmj_sound/*` 共享音频命名。

## 1. 配置结构

| 结构 | 内容 |
|---|---|
| `enum Dialect` | `SichuanMan=0` / `SichuanWoman=1` / `NormalMan=2` / `NormalWoman=3` |
| `enum ActionSoundKey` | `PLAY=1001` / `PENG=1002` / `GANG=1003` / `HU=1004` / `ZIMO=1005` / `XIA_YU=1006` |
| `enum MahSoundKey` | 万 17–25、筒 49–57、条 33–41 |
| `GameSoundConfig` | `bundleName`、`bgMusic`、`changecard/points/wincoin/wind/rain/misscard/paihuadong/countdown2/start/chuPai/graspcards/gangfen` |
| `GameActionSoundConfig` | 4 档方言 × 动作 / 牌面路径表 |
| `SoundPath` / `ColorPath` / `ActSoundPath` | 男女声牌面 / 花色 / 动作资源根 |

## 2. 方言与资源

| 值 | 成员 | 资源根 |
|---:|---|---|
| 0 | `SichuanMan` | `scmj_sound/mencard`、`scmj_sound/act/men` |
| 1 | `SichuanWoman` | `scmj_sound/womencard`、`scmj_sound/act/women` |
| 2 | `NormalMan` | `scmj_sound/mencard`、`scmj_sound/act/men` |
| 3 | `NormalWoman` | `scmj_sound/womencard`、`scmj_sound/act/women` |

方言选择（`playActionSound` 内联逻辑，没有独立 `resolveDialect` 方法）：

1. `sex === 0` → `NormalWoman`；其余 → `NormalMan`。
2. `CommonGameData.inst.getBoxDialectOpen()` 为真 → 覆盖为 `SichuanMan` / `SichuanWoman`。

> 注释写“1 男 其余女”，实际实现是 0 女、非 0 男；以代码为准。

## 3. 播放规则

`HangzhouMahjongSoundController`：

| 方法 | 规则 |
|---|---|
| `playBg()` | 停当前 BGM → 循环播 `GameSoundConfig.bgMusic` |
| `stopMusic()` | 停 BGM |
| `playActionSound(action, mahValue?, sex?)` | 1) `sound.getDialectOpen()` 为 false 直接 return；2) 计算方言；3) `PLAY` 用 `mahValue` 索引牌面音；4) 其它动作按 `ActionSoundKey`；5) 多候选随机 1 个；6) 空表 / 空路径静默 |
| `playEffectSound(name)` | 直接播特效音 |

调用点：

| 场景 | 调用 |
|---|---|
| 进游戏 | `Game42320.loadFinishAll` → `playBg()` |
| 出牌 | `HangzhouMahjongMah2DView` / `HangzhouMahjongMahMainView` → `playActionSound(PLAY, mah, sex)` |
| 碰 / 杠 | `HangzhouMahjongMahTipAniView` → `playActionSound(PENG/GANG, ...)` |
| 胡 / 自摸 | 同 View → `playActionSound(HU/ZIMO, ...)` |
| 倒计时 | `HangzhouMahjongMah2DView` → `playEffectSound(countdown2)` |
| 聊天 | `HangzhouMahjongMahPlayerView` → `playTalkSound` |

## 4. 落点与步骤

1. **新增动作音**：`ActionSoundKey` + `GameActionSoundConfig` + `playActionSound` 分支。
2. **新增方言**：`Dialect` + 资源根 + `playActionSound` 的方言选择分支。
3. **新增特效音**：`GameSoundConfig` + `playEffectSound`。
4. **新增牌值音**：`MahSoundKey` / `GameActionSoundConfig`，保持牌值索引。
5. **改播放规则**：改 `HangzhouMahjongSoundController`；不要在 View 里直播。

## 5. 真相源

- `assets/42320/script/config/HangzhouMahjongGameSoundConfig.ts`
- `assets/42320/script/control/HangzhouMahjongSoundController.ts`
- `assets/42320/script/layer/HangzhouMahjongMahAniView.ts`（类 `HangzhouMahjongMahTipAniView`）
- `assets/42320/script/layer/comp/HangzhouMahjongPlayerHandCards.ts`（音效空实现）
