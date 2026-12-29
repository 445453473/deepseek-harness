# 需求番型组合样本（草稿）

> Agent 从 `contract/hld_fan.md` 行 → 原卡 ID → `brief` 条件 / 否则 原文抽取；组合按 `vocab.md` 统一写法。落地为 `3-req/requirements.md` 的 `家族`、`组合`、`关系` 列。
> 模块上下文：42324、42272 无财神（比较时双方 `cai=0`）。

| 模块 | 键 | 来源卡 | 番型名 | 家族 | 组合 | 关系 | 证据 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 42355 | Q01 | R-FAN-01 | 平胡 | FB | shape=3n2; shun>=1; src={self,discard} | 叠加:门清,无鸡 | 四组面子和一对将，其中至少一组不是刻子（小胡需自摸 → HUP） |
| 42355 | Q02 | R-FAN-02 | 大对子 | FD | shape=3n2; shun=0; src={self,discard} | — | 四组均为刻，余两张成将；各类杠作一刻 |
| 42355 | Q03 | R-FAN-03 | 七对 | FQ | shape=7pair; src={self,discard}; cai_use={natural,sub} | — | 未开杠；14 张七对；自摸癞子可替牌，别人打出的癞子按本张 |
| 42355 | Q04 | R-FAN-06 | 清七对 | FS | shape=7pair; suit=1; honor=none; src={self,discard}; cai_use={natural,sub} | 合成:七对+清一色; 替代:清一色,七对 | 合法七对且全一门数牌；替代清一色和普通七对 |
| 42355 | Q05 | R-FAN-08 | 清大对 | FS | shape=3n2; shun=0; suit=1; honor=none; src={self,discard} | 合成:大对子+清一色; 替代:清一色,大对子 | 四刻一将同一门；清一色和大对子不再另计 |
| 42355 | Q06 | R-FAN-13 | 字一色 | FT | shape={3n2,7pair}; shun=0; suit=0; src={self,discard}; cai_use={natural,sub} | — | 所有成牌和已亮出的牌组都是字牌 |
| 42355 | Q07 | R-FAN-15 | 全求人 | FM | shape=3n2; meld=4; meld_kind={chi,peng,ming,bu}; wait=dandiao; src=discard; cai_use=natural | — | 吃碰明杠共四组，暗杠不计；接别人打出的牌成对；需癞子替作他牌不算 |
| 42355 | Q08 | R-FAN-25 | 十风 | FR | meld=0; src=none; run=honor10 | 独占 | 首张起连续 10 张字牌，期间未吃碰杠，第 10 张打出即胡 |
| 42355 | Q09 | K-FLOW-01 | 杠上开花@C-DGANG-01=on | FK | shape=3n2; meld>=1; src=self; kong_win=yes; kong_total=1 | — | 成功开杠并用本次补牌自摸；档按本小局第几杠，不分明暗 |
| 42332 | X01 | K-FAN-01 | 清七对 | FS | shape=7pair; quad=0; suit=1; honor=none; src={self,discard}; cai=0 | 叠加:清一色 | 七对，手里没有财神；用户澄清：= 无财 + 清一色 + 七对；豪华清七对 16 × 清一色 8 |
| 42332 | X02 | R-DADIAOCHE-01 | 大吊车 | FM | shape=3n2; meld=4; wait=dandiao; src={self,discard} | — | 已完成四组吃碰杠（暗杠也计），手里一张，胡入成对 |
| 42332 | X03 | K-FAN-01 | 三财飘 | FP | shape={3n2,7pair}; src=self; cai>=1; cai_use=jiang; ting=yes; piao>=3 | 叠加:平胡 | 连续不少于 3 张 |
| 42324 | K01 | FP-FAN-001 | 碰碰胡 | FD | shape=3n2; shun=0; src={self,discard}; cai=0 | — | 4 副面子 + 1 将结构上判碰碰胡 |
| 42324 | K02 | FP-FAN-002 | 龙七对 | FQ | shape=7pair; quad=1; src={self,discard}; cai=0 | — | 七对按四张种数取龙档；碰杠拒判七对 |
| 42272 | B01 | CFG-038 | 对对胡 | FD | shape=3n2; shun=0; src={self,discard}; cai=0 | — | 刻子/杠 + 1 对将牌 |
| 42272 | B02 | FP-FAN-006 | 清七对 | FS | shape=7pair; quad=0; suit=1; honor=none; src={self,discard}; cai=0 | 合成:七对+清一色 | 叠加番型名，名称不参与倍数 |
