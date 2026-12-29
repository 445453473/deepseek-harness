# 麻将基线细粒度规则契约

本契约是基线健康检查的第三层：验证最低流程能力存在之后，继续验证每项基础规则是否有明确承载卡。

- 一行是一条不可静默缺失的规则能力，不是实现细节清单。
- `卡 ID` 是当前麻将基线族的稳定能力 ID；差异基线可在自身或上层基线链承载它。
- 新增、改名或废弃基线规则时，必须同步维护本契约；未列入契约的业务规则不会被脚本猜测为缺失。

| 规则 ID | 阶段 | 卡 ID | 名称 | 说明 |
| --- | --- | --- | --- | --- |
| BR-START-WAIT | ST-001 | T-SYNC-01 | 开局同步等待 | 开局等待、超时继续定庄 |
| BR-BANK-FIRST | ST-003 | R-BANK-01 | 首局定庄 | 首局随机庄与门风 |
| BR-BANK-NEXT | ST-003 | R-BANK-02 | 胡牌换庄 | 胡牌后的下一局庄家 |
| BR-BANK-DRAW | ST-003 | R-BANK-03 | 流局连庄 | 流局后的庄家处理 |
| BR-WILD-MODE | ST-004 | R-WILD-01 | 财神方式 | 财神开关、白板或翻牌方式 |
| BR-WILD-SUBSTITUTE | ST-004 | R-WILD-02 | 财神替代 | 财神在胡牌拆牌中的替代范围 |
| BR-WALL | ST-005 | R-WALL-01 | 牌墙组成 | 牌张数、花牌与切牌规则 |
| BR-DEAL | ST-005 | T-DEAL-01 | 发牌顺序 | 发牌与庄家第十四张 |
| BR-DRAW-END | ST-006 | R-DRAW-01 | 摸牌与流局 | 摸牌条件、牌墙耗尽与流局 |
| BR-DISCARD | ST-006 | R-DISCARD-01 | 弃牌条件 | 哪些手牌可打出 |
| BR-CLAIM-PRIORITY | ST-006 | R-CLAIM-01 | 响应优先级 | 胡碰杠吃的优先级 |
| BR-MULTI-WIN | ST-006 | R-CLAIM-02 | 一炮多响 | 同一弃牌多家胡的处理 |
| BR-TURN | ST-006 | T-TURN-01 | 行牌主循环 | 摸牌、出牌、响应的循环 |
| BR-KONG-DRAW | ST-006 | T-TURN-06 | 杠后补牌 | 杠后补牌与限制 |
| BR-WIN-SELF | ST-007 | R-WIN-01 | 自摸胡 | 自摸的成立判定 |
| BR-WIN-DISCARD | ST-007 | R-WIN-02 | 点炮胡 | 点炮胡的成立判定 |
| BR-ROB-KONG | ST-007 | R-WIN-03 | 抢杠胡 | 补杠可被抢杠的判定 |
| BR-FAN | ST-007 | K-FAN-01 | 番型倍数 | 基础番和附加番的取档 |
| BR-SCORE | ST-008 | F-SCORE-01 | 胡牌算分 | 底分与番型的算分公式 |
| BR-SETTLE-PAY | ST-008 | P-SELF-01 | 自摸付分 | 自摸的各家付分 |
| BR-SETTLE-SHOOT | ST-008 | P-SHOOT-01 | 点炮付分 | 点炮的放铳付分 |
| BR-ROUND-UI | ST-009 | V-SETTLE-01 | 小结算展示 | 小结算结果展示 |
| BR-FINAL-UI | ST-010 | I-SETTLE-04 | 大结算入口 | 大结算按钮与打开入口 |
