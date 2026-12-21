# 番型家族目录

> **生成索引，勿当教材。** 由 `xc-test kb --write` 生成，禁止手改。
> 学习请读：`fan/composition-vocab.md` + 各基座 `fan/composition.md`（语义键，无番型 ID）。脊柱入口：`_common/README.md`。
> **区分**：每族有判别谓词 + 优先级；组合归入「判别成立的最高优先家族」（与兄弟族互斥，非包含）。成员数=0 = 现有基座 composition 未覆盖该判别，不是漏挂阶。

## 总览

| 优先级 | 家族ID | 家族 | 判别 | 例 | 成员数 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | FS | 清一色类（一门数牌、不带字牌） | suit=1; honor=none | qingyise、qingqidui | 6 | — |
| 2 | FR | 出牌序列类 | run={honor10,yaojiu13} | shifeng-zimo | 3 | — |
| 3 | FX | 时机类 | timing={tian,di,haidi} | tianhu、dihu | 2 | — |
| 4 | FO | 来源类 | only={src} | zimo、dianpao、qianggang | 3 | — |
| 5 | FZ | 杠×财飘复合类 | @FP; @FK | gangpiao、haogangbao-1 | 0 | 无成员（现有基座 composition 尚无命中该判别的语义键；非漏挂阶） |
| 6 | FP | 财飘类 | cai_use=jiang 或 piao>=1 | baotou、caipiao-1 | 0 | 无成员（现有基座 composition 尚无命中该判别的语义键；非漏挂阶） |
| 7 | FK | 杠类 | kong_win=yes 或 kong_kind={all_ming,has_an} 或 kong_total>=1 或 after_kong_discard=yes | gangkai-ming-1、gangkai-an-1 | 12 | — |
| 8 | FC | 财神状态类 | only={cai,cai_use} | — | 0 | 无成员（现有基座 composition 尚无命中该判别的语义键；非漏挂阶） |
| 9 | FW | 胡张类 | wait={kan,bian,fourth} | — | 1 | — |
| 10 | FQ | 七对类 | shape=7pair | qidui、qidui-cai | 2 | — |
| 11 | FY | 幺九类 | shape=13yao 或 tiles=yaojiu_all | — | 1 | — |
| 12 | FL | 烂牌类 | shape=lan | — | 3 | — |
| 13 | FT | 牌集类（限定用牌范围） | tiles={dragon_ke3,dragon_ke2_pair1,wind_ke4,long19,win_5tong,cai4_in_hand} 或 suit<=1; !@FS | luanfeng、zhengfeng、sixiaoji | 9 | — |
| 14 | FM | 副露类 | meld=4; wait=dandiao 或 meld=0; only={meld,meld_kind,src} 或 open_meld=0; only={open_meld,meld_kind,src} | dadiao、menqing、menqing-an-ok | 2 | — |
| 15 | FD | 碰碰类 | shape=3n2; shun=0 | duidui | 2 | — |
| 16 | FB | 基本胡型 | shape=3n2 | pinghu | 1 | — |
| 17 | FI | 局规标记类 | only={mode_mark} | wuji、youxiaoji、jiguiwei | 3 | — |

## FS 清一色类（一门数牌、不带字牌）

| 项 | 内容 |
| --- | --- |
| 优先级 | 1 |
| 判别 | suit=1; honor=none |
| 例 | qingyise、qingqidui |
| 上压 | 无（最高优先） |
| 兄弟边界 | 同时满足更高优先家族判别时归他族；本族为最高成立者独占候选（互斥，非包含） |

| 语义键 | 基座 | 番型名 | 组合 | 案例 |
| --- | --- | --- | --- | --- |
| qingdadui | 42355 | 清大对 | shape=3n2; shun=0; suit=1; honor=none | [YN-FAN-QINGDADUI](../../../42355/fan/data/YN-FAN-QINGDADUI.md) |
| qingqidui | 10001 | 清七对 | shape=7pair; quad=0; suit=1; honor=none; cai=0 | [NJ-FAN-QINGQIDUI](../../../10001/fan/data/NJ-FAN-QINGQIDUI.md) |
| qingqidui-h1 | 42332 | 豪华清七对 | shape=7pair; quad=1; suit=1; honor=none; cai=0 | [GD-FAN-QINGQIDUI_H1](../../../42332/fan/data/GD-FAN-QINGQIDUI_H1.md) |
| qingqidui-h2 | 42332 | 双豪华清七对 | shape=7pair; quad=2; suit=1; honor=none; cai=0 | [GD-FAN-QINGQIDUI_H2](../../../42332/fan/data/GD-FAN-QINGQIDUI_H2.md) |
| qingqidui-h3 | 42332 | 三豪华清七对 | shape=7pair; quad=3; suit=1; honor=none; cai=0 | [GD-FAN-QINGQIDUI_H3](../../../42332/fan/data/GD-FAN-QINGQIDUI_H3.md) |
| qingyise | 10001 | 清一色 | shape={3n2,7pair}; suit=1; honor=none | [NJ-FAN-QINGYISE](../../../10001/fan/data/NJ-FAN-QINGYISE.md) |

## FR 出牌序列类

| 项 | 内容 |
| --- | --- |
| 优先级 | 2 |
| 判别 | run={honor10,yaojiu13} |
| 例 | shifeng-zimo |
| 上压 | 优先于本族：FS |
| 兄弟边界 | 同时满足更高优先家族判别时归他族；本族为最高成立者独占候选（互斥，非包含） |

| 语义键 | 基座 | 番型名 | 组合 | 案例 |
| --- | --- | --- | --- | --- |
| shifeng-zimo | 42332 | 十风 | shape=3n2; run=honor10 | [GD-FAN-SHIFENG_ZIMO](../../../42332/fan/data/GD-FAN-SHIFENG_ZIMO.md) |
| shifeng_chupai | 10001 | 十风 | meld=0; src=none; run=honor10 | [NJ-FAN-SHIFENG_CHUPAI](../../../10001/fan/data/NJ-FAN-SHIFENG_CHUPAI.md) |
| shisanyao_chupai | 42355 | 出牌十三幺 | meld=0; src=none; run=yaojiu13 | [YN-FAN-SHISANYAO_CHUPAI](../../../42355/fan/data/YN-FAN-SHISANYAO_CHUPAI.md) |

## FX 时机类

| 项 | 内容 |
| --- | --- |
| 优先级 | 3 |
| 判别 | timing={tian,di,haidi} |
| 例 | tianhu、dihu |
| 上压 | 优先于本族：FS、FR |
| 兄弟边界 | 同时满足更高优先家族判别时归他族；本族为最高成立者独占候选（互斥，非包含） |

| 语义键 | 基座 | 番型名 | 组合 | 案例 |
| --- | --- | --- | --- | --- |
| dihu | 42332 | 地胡 | shape={3n2,7pair}; meld=0; timing=di | [GD-FAN-DIHU](../../../42332/fan/data/GD-FAN-DIHU.md) |
| tianhu | 42332 | 天胡 | shape={3n2,7pair}; meld=0; timing=tian | [GD-FAN-TIANHU](../../../42332/fan/data/GD-FAN-TIANHU.md) |

## FO 来源类

| 项 | 内容 |
| --- | --- |
| 优先级 | 4 |
| 判别 | only={src} |
| 例 | zimo、dianpao、qianggang |
| 上压 | 优先于本族：FS、FR、FX |
| 兄弟边界 | 同时满足更高优先家族判别时归他族；本族为最高成立者独占候选（互斥，非包含） |

| 语义键 | 基座 | 番型名 | 组合 | 案例 |
| --- | --- | --- | --- | --- |
| dianpao | 10001 | 点炮 | src=discard | — |
| qianggang | 10001 | 抢杠胡 | src=rob | [NJ-FAN-QIANGGANG](../../../10001/fan/data/NJ-FAN-QIANGGANG.md) |
| zimo | 10001 | 自摸 | src=self | — |

## FZ 杠×财飘复合类

| 项 | 内容 |
| --- | --- |
| 优先级 | 5 |
| 判别 | @FP; @FK |
| 例 | gangpiao、haogangbao-1 |
| 上压 | 优先于本族：FS、FR、FX、FO |
| 兄弟边界 | 同时满足更高优先家族判别时归他族；本族为最高成立者独占候选（互斥，非包含） |
| 成员 | 无成员（现有基座 composition 尚无命中该判别的语义键；非漏挂阶） |

## FP 财飘类

| 项 | 内容 |
| --- | --- |
| 优先级 | 6 |
| 判别 | cai_use=jiang 或 piao>=1 |
| 例 | baotou、caipiao-1 |
| 上压 | 优先于本族：FS、FR、FX、FO、FZ |
| 兄弟边界 | 同时满足更高优先家族判别时归他族；本族为最高成立者独占候选（互斥，非包含） |
| 成员 | 无成员（现有基座 composition 尚无命中该判别的语义键；非漏挂阶） |

## FK 杠类

| 项 | 内容 |
| --- | --- |
| 优先级 | 7 |
| 判别 | kong_win=yes 或 kong_kind={all_ming,has_an} 或 kong_total>=1 或 after_kong_discard=yes |
| 例 | gangkai-ming-1、gangkai-an-1 |
| 上压 | 优先于本族：FS、FR、FX、FO、FZ、FP |
| 兄弟边界 | 同时满足更高优先家族判别时归他族；本族为最高成立者独占候选（互斥，非包含） |

| 语义键 | 基座 | 番型名 | 组合 | 案例 |
| --- | --- | --- | --- | --- |
| gang-wumeihua | 42355 | 杠上五梅花 | tiles=win_5tong; src=self; kong_win=yes | [YN-FAN-GANG_WUMEIHUA](../../../42355/fan/data/YN-FAN-GANG_WUMEIHUA.md) |
| gangkai-an-1 | 42332 | 豪杠开 | shape=3n2; meld>=1; src=self; kong_win=yes; kong_seq=1; kong_kind=has_an | [GD-FAN-GANGKAI_AN_1](../../../42332/fan/data/GD-FAN-GANGKAI_AN_1.md) |
| gangkai-an-2 | 42332 | 双豪杠开 | shape=3n2; meld>=2; src=self; kong_win=yes; kong_seq=2; kong_kind=has_an | [GD-FAN-GANGKAI_AN_2](../../../42332/fan/data/GD-FAN-GANGKAI_AN_2.md) |
| gangkai-an-3 | 42332 | 三豪杠开 | shape=3n2; meld>=3; src=self; kong_win=yes; kong_seq=3; kong_kind=has_an | [GD-FAN-GANGKAI_AN_3](../../../42332/fan/data/GD-FAN-GANGKAI_AN_3.md) |
| gangkai-an-4 | 42332 | 四豪杠开 | shape=3n2; meld=4; src=self; kong_win=yes; kong_seq=4; kong_kind=has_an | [GD-FAN-GANGKAI_AN_4](../../../42332/fan/data/GD-FAN-GANGKAI_AN_4.md) |
| gangkai-ming-1 | 42355 | 杠上开花 | shape=3n2; meld>=1; src=self; kong_win=yes; kong_seq=1; kong_kind=all_ming | [YN-FAN-GANGKAI_MING_1](../../../42355/fan/data/YN-FAN-GANGKAI_MING_1.md) |
| gangkai-ming-2 | 42355 | 双杠上花 | shape=3n2; meld>=2; src=self; kong_win=yes; kong_seq=2; kong_kind=all_ming | [YN-FAN-GANGKAI_MING_2](../../../42355/fan/data/YN-FAN-GANGKAI_MING_2.md) |
| gangkai-ming-3 | 42355 | 三杠上开花 | shape=3n2; meld>=3; src=self; kong_win=yes; kong_seq=3; kong_kind=all_ming | [YN-FAN-GANGKAI_MING_3](../../../42355/fan/data/YN-FAN-GANGKAI_MING_3.md) |
| gangkai-ming-4 | 42332 | 四连杠 | shape=3n2; meld=4; src=self; kong_win=yes; kong_seq=4; kong_kind=all_ming | [GD-FAN-GANGKAI_MING_4](../../../42332/fan/data/GD-FAN-GANGKAI_MING_4.md) |
| gangshanghua | 10001 | 杠上花 | meld>=1; src=self; kong_win=yes | [NJ-FAN-GANGSHANGHUA](../../../10001/fan/data/NJ-FAN-GANGSHANGHUA.md) |
| gangshangpao | 10001 | 杠上炮 | src=discard; after_kong_discard=yes | [NJ-FAN-GANGSHANGPAO](../../../10001/fan/data/NJ-FAN-GANGSHANGPAO.md) |
| shuanggang | 42355 | 双杠 | src=self; kong_win=yes; kong_seq>=2 | [YN-FAN-SHUANGGANG](../../../42355/fan/data/YN-FAN-SHUANGGANG.md) |

## FC 财神状态类

| 项 | 内容 |
| --- | --- |
| 优先级 | 8 |
| 判别 | only={cai,cai_use} |
| 例 | — |
| 上压 | 优先于本族：FS、FR、FX、FO、FZ、FP、FK |
| 兄弟边界 | 同时满足更高优先家族判别时归他族；本族为最高成立者独占候选（互斥，非包含） |
| 成员 | 无成员（现有基座 composition 尚无命中该判别的语义键；非漏挂阶） |

## FW 胡张类

| 项 | 内容 |
| --- | --- |
| 优先级 | 9 |
| 判别 | wait={kan,bian,fourth} |
| 例 | — |
| 上压 | 优先于本族：FS、FR、FX、FO、FZ、FP、FK、FC |
| 兄弟边界 | 同时满足更高优先家族判别时归他族；本族为最高成立者独占候选（互斥，非包含） |

| 语义键 | 基座 | 番型名 | 组合 | 案例 |
| --- | --- | --- | --- | --- |
| longbeizhua | 42355 | 龙背爪 | shape=7pair; quad>=1; wait=fourth | [YN-FAN-LONGBEIZHUA](../../../42355/fan/data/YN-FAN-LONGBEIZHUA.md) |

## FQ 七对类

| 项 | 内容 |
| --- | --- |
| 优先级 | 10 |
| 判别 | shape=7pair |
| 例 | qidui、qidui-cai |
| 上压 | 优先于本族：FS、FR、FX、FO、FZ、FP、FK、FC、FW |
| 兄弟边界 | 同时满足更高优先家族判别时归他族；本族为最高成立者独占候选（互斥，非包含） |

| 语义键 | 基座 | 番型名 | 组合 | 案例 |
| --- | --- | --- | --- | --- |
| hunqidui | 42355 | 混七对 | shape=7pair; honor=some | [YN-FAN-HUNQIDUI](../../../42355/fan/data/YN-FAN-HUNQIDUI.md) |
| qidui | 10001 | 七对 | shape=7pair; src={self,discard} | [NJ-FAN-QIDUI](../../../10001/fan/data/NJ-FAN-QIDUI.md) |

## FY 幺九类

| 项 | 内容 |
| --- | --- |
| 优先级 | 11 |
| 判别 | shape=13yao 或 tiles=yaojiu_all |
| 例 | — |
| 上压 | 优先于本族：FS、FR、FX、FO、FZ、FP、FK、FC、FW、FQ |
| 兄弟边界 | 同时满足更高优先家族判别时归他族；本族为最高成立者独占候选（互斥，非包含） |

| 语义键 | 基座 | 番型名 | 组合 | 案例 |
| --- | --- | --- | --- | --- |
| shisanyao | 42355 | 十三幺 | shape=13yao; tiles=yaojiu_all; meld=0; src=self | [YN-FAN-SHISANYAO](../../../42355/fan/data/YN-FAN-SHISANYAO.md) |

## FL 烂牌类

| 项 | 内容 |
| --- | --- |
| 优先级 | 12 |
| 判别 | shape=lan |
| 例 | — |
| 上压 | 优先于本族：FS、FR、FX、FO、FZ、FP、FK、FC、FW、FQ、FY |
| 兄弟边界 | 同时满足更高优先家族判别时归他族；本族为最高成立者独占候选（互斥，非包含） |

| 语义键 | 基座 | 番型名 | 组合 | 案例 |
| --- | --- | --- | --- | --- |
| xinglan5 | 42355 | 五星烂牌 | shape=lan; star=5; meld=0 | [YN-FAN-XINGLAN5](../../../42355/fan/data/YN-FAN-XINGLAN5.md) |
| xinglan6 | 42355 | 六星烂牌 | shape=lan; star=6; meld=0 | [YN-FAN-XINGLAN6](../../../42355/fan/data/YN-FAN-XINGLAN6.md) |
| xinglan7 | 42355 | 七星烂牌 | shape=lan; star=7; meld=0 | [YN-FAN-XINGLAN7](../../../42355/fan/data/YN-FAN-XINGLAN7.md) |

## FT 牌集类（限定用牌范围）

| 项 | 内容 |
| --- | --- |
| 优先级 | 13 |
| 判别 | tiles={dragon_ke3,dragon_ke2_pair1,wind_ke4,long19,win_5tong,cai4_in_hand} 或 suit<=1; !@FS |
| 例 | luanfeng、zhengfeng、sixiaoji |
| 上压 | 优先于本族：FS、FR、FX、FO、FZ、FP、FK、FC、FW、FQ、FY、FL |
| 兄弟边界 | 同时满足更高优先家族判别时归他族；本族为最高成立者独占候选（互斥，非包含） |

| 语义键 | 基座 | 番型名 | 组合 | 案例 |
| --- | --- | --- | --- | --- |
| dasanyuan | 42355 | 大三元 | shape=3n2; tiles=dragon_ke3 | [YN-FAN-DASANYUAN](../../../42355/fan/data/YN-FAN-DASANYUAN.md) |
| dasixi | 42355 | 大四喜 | shape=3n2; tiles=wind_ke4 | [YN-FAN-DASIXI](../../../42355/fan/data/YN-FAN-DASIXI.md) |
| hunsanyuan | 42355 | 混三元 | shape=3n2; suit=1; honor=some; tiles=dragon_ke3 | [YN-FAN-HUNSANYUAN](../../../42355/fan/data/YN-FAN-HUNSANYUAN.md) |
| hunyise | 42355 | 混一色 | suit=1; honor=some | [YN-FAN-HUNYISE](../../../42355/fan/data/YN-FAN-HUNYISE.md) |
| luanfeng | 42332 | 乱风 | shun=0; suit=0; meld=0; cai_use={natural,sub} | [GD-FAN-LUANFENG](../../../42332/fan/data/GD-FAN-LUANFENG.md) |
| sixiaoji | 42355 | 四小鸡 | tiles=cai4_in_hand | [YN-FAN-SIXIAOJI](../../../42355/fan/data/YN-FAN-SIXIAOJI.md) |
| yitiaolong | 42355 | 一条龙 | shape=3n2; tiles=long19 | [YN-FAN-YITIAOLONG](../../../42355/fan/data/YN-FAN-YITIAOLONG.md) |
| zhengfeng | 42332 | 正风 | shape=3n2; shun=0; suit=0; meld=0 | [GD-FAN-ZHENGFENG](../../../42332/fan/data/GD-FAN-ZHENGFENG.md) |
| ziyise | 42355 | 字一色 | shape=3n2; shun=0; suit=0 | [YN-FAN-ZIYISE](../../../42355/fan/data/YN-FAN-ZIYISE.md) |

## FM 副露类

| 项 | 内容 |
| --- | --- |
| 优先级 | 14 |
| 判别 | meld=4; wait=dandiao 或 meld=0; only={meld,meld_kind,src} 或 open_meld=0; only={open_meld,meld_kind,src} |
| 例 | dadiao、menqing、menqing-an-ok |
| 上压 | 优先于本族：FS、FR、FX、FO、FZ、FP、FK、FC、FW、FQ、FY、FL、FT |
| 兄弟边界 | 同时满足更高优先家族判别时归他族；本族为最高成立者独占候选（互斥，非包含） |

| 语义键 | 基座 | 番型名 | 组合 | 案例 |
| --- | --- | --- | --- | --- |
| dadiao | 10001 | 全求人 | shape=3n2; meld=4; wait=dandiao | [NJ-FAN-DADIAO](../../../10001/fan/data/NJ-FAN-DADIAO.md) |
| menqing-an-ok | 42355 | 门清 | open_meld=0 | [YN-FAN-MENQING](../../../42355/fan/data/YN-FAN-MENQING.md) |

## FD 碰碰类

| 项 | 内容 |
| --- | --- |
| 优先级 | 15 |
| 判别 | shape=3n2; shun=0 |
| 例 | duidui |
| 上压 | 优先于本族：FS、FR、FX、FO、FZ、FP、FK、FC、FW、FQ、FY、FL、FT、FM |
| 兄弟边界 | 同时满足更高优先家族判别时归他族；本族为最高成立者独占候选（互斥，非包含） |

| 语义键 | 基座 | 番型名 | 组合 | 案例 |
| --- | --- | --- | --- | --- |
| duidui | 10001 | 对对胡 | shape=3n2; shun=0; src={self,discard} | [NJ-FAN-DUIDUI](../../../10001/fan/data/NJ-FAN-DUIDUI.md) |
| duidui | 42355 | 大对子 | shape=3n2; shun=0; src={self,discard} | [YN-FAN-DUIDUI](../../../42355/fan/data/YN-FAN-DUIDUI.md) |

## FB 基本胡型

| 项 | 内容 |
| --- | --- |
| 优先级 | 16 |
| 判别 | shape=3n2 |
| 例 | pinghu |
| 上压 | 优先于本族：FS、FR、FX、FO、FZ、FP、FK、FC、FW、FQ、FY、FL、FT、FM、FD |
| 兄弟边界 | 同时满足更高优先家族判别时归他族；本族为最高成立者独占候选（互斥，非包含） |

| 语义键 | 基座 | 番型名 | 组合 | 案例 |
| --- | --- | --- | --- | --- |
| pinghu | 10001 | 平胡 | shape=3n2; shun>=1; src={self,discard} | [NJ-FAN-PINGHU](../../../10001/fan/data/NJ-FAN-PINGHU.md) |

## FI 局规标记类

| 项 | 内容 |
| --- | --- |
| 优先级 | 17 |
| 判别 | only={mode_mark} |
| 例 | wuji、youxiaoji、jiguiwei |
| 上压 | 优先于本族：FS、FR、FX、FO、FZ、FP、FK、FC、FW、FQ、FY、FL、FT、FM、FD、FB |
| 兄弟边界 | 同时满足更高优先家族判别时归他族；本族为最高成立者独占候选（互斥，非包含） |

| 语义键 | 基座 | 番型名 | 组合 | 案例 |
| --- | --- | --- | --- | --- |
| jiguiwei | 42355 | 鸡归位 | mode_mark=win_natural | [YN-FAN-JIGUIWEI](../../../42355/fan/data/YN-FAN-JIGUIWEI.md) |
| wuji | 42355 | 无鸡 | mode_mark=none | [YN-FAN-WUJI](../../../42355/fan/data/YN-FAN-WUJI.md) |
| youxiaoji | 42355 | 有小鸡 | mode_mark=some | [YN-FAN-YOUXIAOJI](../../../42355/fan/data/YN-FAN-YOUXIAOJI.md) |
