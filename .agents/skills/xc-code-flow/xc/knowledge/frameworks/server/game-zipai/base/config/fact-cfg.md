# 配置事实（fact-cfg）

见对照。

## 1. 对照

- 对照：配置分几层、字段在哪、默认值何时写、初始化顺序。
- 不对照：某个玩法该选哪个值、创房面板怎么排。

## 2. 做法

1. **三层**：`BaseConfig`（框架字段）→ `CommGameServerConfig`（公共玩法字段 + `InitConfigByMode` 分发）→ `ServerConfig`（玩法默认值）。
2. **初始化顺序**：`BaseConfig::Reset()` → `ServerConfig::Reset()` → `InitConfigByMode(game_mode, player_count)` → `InitConfigByBox` / `InitConfigByGold` → JSON 覆盖。
3. **字段读写**：`AutoProperty(Type, name, Name)` 生成 `SetName/GetName`；访问统一走 `GetSvrCfg()`。
4. **主要分组**（字段名以 `base_config.h` 为准）：
   - 时钟：`start_wait_time`、`take_first_time`、`power_time`、`bot_wait_time`、`auto_play_wait_time`、`wait_time`。
   - 发牌：`first_count`(20)、`four_player_first_count`(14)、`banker_extra_count`(1)、`enable_liang_card`、`enable_liang_auto_ti`。
   - 起胡：`qi_hu`(10)、`qi_hu_alt`、`qi_hu_menzi`、`enable_maohu`、`enable_ka_hu`。
   - 胡牌：`allow_hu_on_discard`、`hu_play_type`、`enable_must_hu`、`enable_force_*`、`enable_liang_hu_all`。
   - 醒：`enable_xing`、`enable_double_xing`、`enable_xing_shang/xia/zhong`、`continuous_xing_threshold`。
   - 番/结算：`enable_fan`、`fan_calc_mode`、`enable_bao_fu`、`max_mult`、`capping_score`、`result_capping_score`。
   - 囤：`tun_base_huxi`(9)、`tun_base_tun`(1)、`tun_divisor`(3)、`ka_hu_tun_huxi`、`settle_by_huxi`。
   - 庄：`zhuang_type`、`first_zhuang_type`、`enable_no_lian_zhuang`、`lian_zhuang_max`、`huang_zhuang_switch_count`。
   - 番开关：`enable_hong_hei_dian`、`enable_tian_di_hai_di_hu`、`enable_qi_shou_jiao_hu`、`xiao_hong_mode`、`dian_pao_mode`。
5. **番倍表**：`SetFanMult(fan_id, mult)` / `GetFanMult(fan_id)`；先 `ClearFanMult()` 再设。`FanExtraType` 决定加囤/加胡息/算胡息/加醒。
6. **默认值只写在 `InitConfigByBox/Gold`**，Step 与 `GameInit` 不得写默认。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `BaseConfig` / `CommGameServerConfig` / `ServerConfig` | 配置三层 |
| `InitConfigByMode` | Box/Gold 分发 |
| `InitConfigByBox/Gold` | 默认值入口 |
| `AutoProperty` | 生成 Set/Get |
| `SetFanMult` / `GetFanMult` | 番倍 |
| `FanCalcMode` / `FanExtraType` | 番型计算 |

## 4. 反例

1. Step 里写死 `qi_hu = 10`。
2. 在 `Reset()` 里写玩法默认值。
3. 新增配置不写 `InitConfigByBox/Gold`。
4. 番倍表不 `Clear` 就追加。

## 5. RC-*

一类：`RC-ZIPAI-CFG-DEFAULT`。一类：`RC-ZIPAI-CFG-FAN`。
