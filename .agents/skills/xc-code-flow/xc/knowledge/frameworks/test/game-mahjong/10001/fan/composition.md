# 10001 番型组合表

> 用途：番型 ID ↔ 语义键唯一映射与组合；本基座 index 卡；已人工确认；`kb --check` 校验。
> 案例列 = KB `case_id`（语义主键）。阶 ID ≠ 语义键（见 `_common/ladder/README.md`）。

## 组合
| 语义键 | 番型ID | 番型名 | 家族 | 组合 | 关系 | 描述 | 案例 | 来源 | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| pinghu | 1000 | 平胡 | FB | shape=3n2; shun>=1; src={self,discard} | 叠加:zimo,gangshanghua,qianggang; 替代:duidui,qidui | 有顺的四面子一对（无顺即对对胡） | NJ-FAN-PINGHU | 本表 | — |
| duidui | 1001 | 对对胡 | FD | shape=3n2; shun=0; src={self,discard} | 替代:pinghu | 四面子一对且没有顺子 | NJ-FAN-DUIDUI | 本表 | — |
| qidui | 1002 | 七对 | FQ | shape=7pair; src={self,discard} | 替代:pinghu | 七对，财神可替 | NJ-FAN-QIDUI | 本表 | — |
| zimo | 1100 | 自摸 | FO | src=self | 叠加:pinghu,duidui,qidui | 最后一张自摸 | — | 本表 | — |
| dianpao | 1101 | 点炮 | FO | src=discard | 标记 | 只标记方式 | — | 本表 | — |
| gangshanghua | 1102 | 杠上花 | FK | meld>=1; src=self; kong_win=yes | 叠加:zimo | 直 / 暗 / 补杠后补牌自摸 | NJ-FAN-GANGSHANGHUA | 本表 | — |
| qianggang | 1103 | 抢杠胡 | FO | src=rob | 替代:dianpao | 胡别人补杠那张 | NJ-FAN-QIANGGANG | 本表 | — |
| gangshangpao | 1104 | 杠上炮 | FK | src=discard; after_kong_discard=yes | — | 杠后首弃被接炮 | NJ-FAN-GANGSHANGPAO | 本表 | — |
| qingyise | 1010 | 清一色 | FS | shape={3n2,7pair}; suit=1; honor=none | — | 同一门数牌成胡 | NJ-FAN-QINGYISE | 本表 | — |
| qingqidui | 1005 | 清七对 | FS | shape=7pair; quad=0; suit=1; honor=none; cai=0 | 合成:qidui+qingyise | 七对∧清一色∧无财 | NJ-FAN-QINGQIDUI | 本表 | — |
| dadiao | 1020 | 全求人 | FM | shape=3n2; meld=4; wait=dandiao | — | 满四副露 + 单吊 | — | 牌面校验待 face；卡 NJ-FAN-DADIAO | — |
| shifeng_chupai | 2022 | 十风 | FR | meld=0; src=none; run=honor10 | 独占 | 连续 10 字牌打出即胡 | — | 过程牌面待 face；卡 NJ-FAN-SHIFENG_CHUPAI | — |
