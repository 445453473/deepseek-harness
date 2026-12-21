# 42355 番型组合表（飞小鸡 overlay）

> 基础番复用基座 10001 composition / `NJ-FAN-*` 卡。本表登记鸡标记 overlay 与云南引擎独有番型（星烂、十三幺、三元、四喜、字一色、混一色、清大对、一条龙、龙背爪、混七对、杠链差分），关系可引用 10001 语义键。
> `mode_mark` 家族 FI；四小鸡用牌集 FT。

## 组合
| 语义键 | 番型ID | 番型名 | 家族 | 组合 | 关系 | 描述 | 案例 | 来源 | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| wuji | 1028 | 无鸡 | FI | mode_mark=none | — | 无本模式小鸡标记物加番 | YN-FAN-WUJI | 42355 overlay | — |
| youxiaoji | 1032 | 有小鸡 | FI | mode_mark=some | 减番:dahufen | 有小鸡标记物减番 | YN-FAN-YOUXIAOJI | 42355 overlay | — |
| jiguiwei | 1029 | 鸡归位 | FI | mode_mark=win_natural | — | 白板本张归位 | YN-FAN-JIGUIWEI | 42355 overlay | — |
| sixiaoji | 1000 | 四小鸡 | FT | tiles=cai4_in_hand | — | 手持四张模式标记牌成胡 | YN-FAN-SIXIAOJI | ladder FAN-NJ-SIXIAOJI | — |
| menqing-an-ok | 1023 | 门清 | FM | open_meld=0 | 叠加:pinghu | 自摸、无吃碰明杠的平胡（暗杠不破） | YN-FAN-MENQING | 本表 | — |
| qingdadui | 1002 | 清大对 | FS | shape=3n2; shun=0; suit=1; honor=none | 合成:duidui+qingyise | 同一门数牌四刻一将 | YN-FAN-QINGDADUI | 本表 | — |
| hunyise | 1017 | 混一色 | FT | suit=1; honor=some | — | 一门数牌 + 字牌 | YN-FAN-HUNYISE | 本表 | — |
| yitiaolong | 1024 | 一条龙 | FT | shape=3n2; tiles=long19 | 叠加:pinghu | 同门 123+456+789 | YN-FAN-YITIAOLONG | 本表 | — |
| longbeizhua | 1003 | 龙背爪 | FW | shape=7pair; quad>=1; wait=fourth | 替代:qidui | 胡第 4 张成龙七对档 | YN-FAN-LONGBEIZHUA | 本表 | — |
| hunqidui | 1004 | 混七对 | FQ | shape=7pair; honor=some | 替代:hunyise,qidui | 一门数牌加字牌七对 | YN-FAN-HUNQIDUI | 本表 | — |
| dasanyuan | 1012 | 大三元 | FT | shape=3n2; tiles=dragon_ke3 | — | 中发白各一刻 | YN-FAN-DASANYUAN | 本表 | — |
| hunsanyuan | 1005 | 混三元 | FT | shape=3n2; suit=1; honor=some; tiles=dragon_ke3 | 替代:dasanyuan,hunyise | 中发白三刻 + 其余同一门 | YN-FAN-HUNSANYUAN | 本表 | — |
| dasixi | 1008 | 大四喜 | FT | shape=3n2; tiles=wind_ke4 | — | 四风各一刻 | YN-FAN-DASIXI | 本表 | — |
| ziyise | 1014 | 字一色 | FT | shape=3n2; shun=0; suit=0 | — | 全字成牌 | YN-FAN-ZIYISE | 本表 | — |
| shisanyao | 1009 | 十三幺 | FY | shape=13yao; tiles=yaojiu_all; meld=0; src=self | 独占 | 手提十三幺 | — | 牌面校验待 face 解析支持；卡 YN-FAN-SHISANYAO | — |
| xinglan5 | 1019 | 五星烂牌 | FL | shape=lan; star=5; meld=0 | — | 五星烂牌 | — | 过程牌面待 face；卡 YN-FAN-XINGLAN5 | 待人工确认 |
| xinglan6 | 1018 | 六星烂牌 | FL | shape=lan; star=6; meld=0 | — | 六星烂牌；期望最高星档 | YN-FAN-XINGLAN6 | 过程牌面待 face；卡 YN-FAN-XINGLAN6 | 待人工确认 |
| xinglan7 | 1013 | 七星烂牌 | FL | shape=lan; star=7; meld=0 | — | 七星烂牌；期望最高星档 | — | 过程牌面待 face；卡 YN-FAN-XINGLAN7 | 待人工确认 |
| shisanyao_chupai | 1007 | 出牌十三幺 | FR | meld=0; src=none; run=yaojiu13 | 独占 | 连续 13 幺九打出即胡 | — | 过程牌面待 face；卡 YN-FAN-SHISANYAO_CHUPAI | — |
| gang-wumeihua | 1021 | 杠上五梅花 | FK | tiles=win_5tong; src=self; kong_win=yes | — | 杠后补五筒自摸加五梅花 | YN-FAN-GANG_WUMEIHUA | 本表 | — |
| gangkai-ming-3 | 1015 | 三杠上开花 | FK | shape=3n2; meld>=3; src=self; kong_win=yes; kong_seq=3; kong_kind=all_ming | — | 连杠 3 次后开花 | YN-FAN-GANGKAI_MING_3 | 本表 | — |
| duidui | 1016 | 大对子 | FD | shape=3n2; shun=0; src={self,discard} | 替代:pinghu | 四组刻子加一对将且没有顺子 | YN-FAN-DUIDUI | 本表 | — |
| gangkai-ming-1 | 1025 | 杠上开花 | FK | shape=3n2; meld>=1; src=self; kong_win=yes; kong_seq=1; kong_kind=all_ming | 叠加:zimo | 明杠补牌自摸（第 1 杠） | YN-FAN-GANGKAI_MING_1 | 本表 | — |
| gangkai-ming-2 | 1022 | 双杠上花 | FK | shape=3n2; meld>=2; src=self; kong_win=yes; kong_seq=2; kong_kind=all_ming | 替代:gangkai-ming-1 | 明杠补牌自摸（第 2 杠，shuang_gang_shang_hua=2） | YN-FAN-GANGKAI_MING_2 | 本表 | — |
| shuanggang | 1027 | 双杠 | FK | src=self; kong_win=yes; kong_seq>=2 | — | 第 2+ 次杠后补牌胡另计双杠 | YN-FAN-SHUANGGANG | 本表 | — |
