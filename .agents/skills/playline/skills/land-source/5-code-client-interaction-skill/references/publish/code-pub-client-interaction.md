<!--
@xc.asset id: code-pub-client-interaction
@layer: tpl
@stage: code
@profile: game-mahjong
@purpose: 从 M-client-interaction.md 按 UI 有序步骤把赋值写进已有 View
@consumers: code-skill, code-client-interaction-skill
-->

# 交互调用落码

> 输入：`M-client-interaction.md` 的每个步骤卡 + `client_spec.interaction.md` 里对应原卡 + 控件名按需用 `tool-fgui-find.py` 检索
> 落点：步骤 `监听类` 对应的 `assets/{client_res_id}/script/layer/` 下 View；`监听类=Controller` 时落 `script/control/` 的 Controller 业务方法
> `client_res_id` 取 `run/change.yaml game_info.client_res_id`（客户端 bundle=ResBundle），禁止用服务端 `game_id`。
> 规则：`fw-rules-view-bind.md`、`fw-step-class-map.md`

## 生成规则（Agent 执行指引，不写入产物）

1. 每个可赋值原子一个步骤卡；步骤按 `1..N` 顺序写，同一卡的步骤号不得跳号/重排。
2. 每步先读 `原文id`，到 `client_spec.interaction.md` 取这张原卡，再读 `条件`、`动作`、`赋值`、`事件 → 监听`、`控件`、`参数`、`分支`。`赋值` 是落码依据，节点名/方法名/参数都抄该步。原卡补步骤卡没写上的条件、否则、不出现、禁止、结果、验收、文案格式。原卡和步骤卡冲突时按原卡把行为写进代码，记缺口，不停本步。同一控件多步的排序或每行个数不一致时按原卡落码，记缺口。分支要打开面板但赋值没有另一个 `Class.method` 时按原卡补调用，面板排布不写进按钮方法。`类型=解除` 写入关闭方法，不写入显示方法。文件里没有这张卡时用 `show-spec --atom <原文id>`。
3. 「监听类」对 `fw-step-class-map.md` 的已有文件。`监听类=View` 写 View；`监听类=Controller` 只写 Controller 业务编排，不写 FGUI 控件。字段里的类名和文件里的类名不一致时，写文件里已有的类；仅 scope `create` 行允许新建 View，也不改写到另一层。同一新文件只 create 一次，`initUI` 和业务方法写在同一个类里。`initUI` 只绑设计行里的节点。计划里没有 `initUI` 就停手，不自造 init。文件已在磁盘上时，新符号按 edit 写。
3.1 写前读 `symbol_plans`，按 `anchor/how_union/merge_mode` 写；`edit` 只允许 Edit，禁止整文件 Write。`stacked-listen` 单实现 + 完整事件集，同一事件不得重复叠加；`@gf.listen` 不写基类。
4. 事件是短名时，`@gf.listen` 用 `{PlayKey}GameEvent` 里对得上的枚举；事件写「本端」时不新建协议事件，写在该监听类里由 `条件`/`动作` 触发的方法。
5. `赋值` 里的控制器页写 `selectedIndex`；文本取该步 `参数` 对应的 GameData 驼峰字段，不追加 `赋值` 没要求的字；动画名、皮肤 id 以 `赋值` 和它指向的交付文件为准。
6. 某步 `条件` 写明等另一原子的某步时，按该顺序写；分支写在 `分支` 子 bullet 的，按分支条件分别落码，不合并成一条无条件的赋值。
7. 先读 FGUI XML，收齐元素 `name`、`<controller name>`、`package.xml` 资源 `name`。`赋值` 里对得上这三类的名字必须在清单中；交付文件标明的皮肤 id 不要求出现在元素 `name` 里。对不上则停。
8. 有 `baseline_label` / `game_label` 时只写本玩法；没有可赋值 `FGUI交付` 的原子不写代码，不为它造节点，但记 `skipped`。
9. `类型=继续` 的步写进该 View 已有 `resetUI`；`类型=退出` 的步调用与继续步同一段归零；`类型=解除` 的步写关闭方法并恢复默认值，不写入同卡的显示方法。设计未声明且 XML 不存在的节点跳过并记 `skipped`；设计已声明但资产缺失则停。
10. `赋值` 写「打开方关闭」的，在 `ResetUI` 与退出时关闭该页，不逐项改行内控制器。
