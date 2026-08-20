# fgui 创建规范

约束 `fgui/` 下 FGUI 资源文件的创建与修改，产物必须可被 UI 代码直接消费。

---

## 一、标准目录结构

```text
client/fgui/assets/lobby_xxx/
├── package.xml
├── XxxView.xml
├── components/
│   └── ComXxx.xml
├── atlas/
├── alone/
└── effect/
```

---

## 二、package.xml 资源声明

> `package.xml` 是包的索引，所有页面/组件必须在此注册，且与真实文件一一对应。

### 参考示例（`lobby_luckyTurnTable/package.xml` 节选）

```xml
<?xml version="1.0" encoding="utf-8"?>
<packageDescription id="hamnrauj">
  <resources>
    <component id="czwi0" name="LuckyTurnTableView.xml" path="/" exported="true"/>
    <image id="lqvs3" name="icon_lucky_02.png" path="/atlas/"/>
    <image id="lqvs4" name="icon_lucky_01.png" path="/atlas/"/>
    <component id="lqvsp" name="ComPropItem.xml" path="/components/"/>
    <component id="lqvsr" name="ComPropBig.xml" path="/components/" exported="true"/>
    <spine id="lqvsn" name="eff_xxx.json" path="/effect/" exported="true" .../>
  </resources>
  <publish name=""/>
</packageDescription>
```

### 约束规则

- `packageDescription id`：8 位小写字母+数字随机组合（如 `hamnrauj`、`wbxe8qzp`），新建包时随机生成，**禁止使用语义字符串或占位符**，且不得与项目中已有包 id 重复
- 资源 id 采用共同前缀 + 递增后缀风格（如 `lqvs2`、`lqvs3` … `lqvsa`、`lqvsb`），**前缀由 FairyGUI 分配，不能自造**；禁止使用语义序号（`wwsg01`、`wwsg02` 等）——后缀是十六进制递增（`2`、`3`…`a`、`b`…），不是十进制序号
- `name` 必须与真实文件名完全一致（含大小写）
- `path` 规则：主页面用 `/`，子组件用 `/components/`，图集用 `/atlas/`，特效用 `/effect/`，散图用 `/alone/`
- 需要被其他包或 UI 代码直接引用的页面/组件，必须加 `exported="true"`
- 禁止声明了资源但目录中不存在对应文件
- `src` 引用时必须指向 `package.xml` 中对应资源 `id`，禁止对不上

---

## 三、节点属性完整性

> 每种节点类型都有不可省略的属性，缺失会导致 FGUI 加载报错。

| 节点类型      | 必填属性                                           | 说明                                                                               |
| ------------- | -------------------------------------------------- | ---------------------------------------------------------------------------------- |
| `<image>`     | `src`                                              | 必须指向 `package.xml` 中已注册的资源 id；**禁止生成没有 `src` 的 `<image>` 节点** |
| `<component>` | `src` + `fileName`（同包）或 `src` + `pkg`（跨包） | 缺一不可                                                                           |
| `<list>`      | `defaultItem`                                      | 用于列表渲染时必须声明，值必须为完整 URL 格式 `ui://pkgId+resId`（如 `ui://nuf3k8p2nuf32`），禁止只写裸资源 id；否则 FairyGUI 内部 Substring 解析越界报错 |
| `<loader>`    | 无强制，但 `size` 和 `aspect` 通常需要             | —                                                                                  |

### 引用规范

```xml
<!-- 引用同包子组件 -->
<component src="<资源id>" fileName="components/ComXxx.xml" .../>

<!-- 引用跨包公共组件（如按钮/黑底层），必须带 pkg -->
<component pkg="5hwbh28j" src="<资源id>" .../>

<!-- 列表，defaultItem 必须使用完整 URL，格式为 ui://包id+资源id -->
<list name="KW_LIST_XXX" defaultItem="ui://<pkgId><resId>" .../>
<!-- ✅ 正确示例 -->
<list name="KW_LIST_DAY_REWARD" defaultItem="ui://nuf3k8p2nuf32" .../>
<!-- ❌ 禁止：只写裸资源 id，FairyGUI 解析时 Substring 越界 -->
<list name="KW_LIST_DAY_REWARD" defaultItem="nuf32" .../>
```

---

## 四、按钮节点

> `KW_BTN_*` 命名的节点必须是 `<component>` 类型，引用公共按钮组件；禁止用 `<text>`、`<image>` 或裸 `<button/>` 承担按钮职责。

```xml
<!-- ✅ 正确：KW_BTN_* 用 <component> 引用公共按钮 -->
<component id="n8_xxxx" name="KW_BTN_CONFIRM" src="pd1t4v" fileName="components/Button9Scale.xml" pkg="5hwbh28j" xy="..." size="...">
  <relation target="" sidePair="center-center"/>
</component>

<!-- ❌ 禁止：用 <text> 承担按钮职责 -->
<text name="KW_BTN_CONFIRM" .../>

<!-- ❌ 禁止：用 <image> 承担按钮职责 -->
<image name="KW_BTN_CLOSE" .../>

<!-- ❌ 禁止：裸按钮（除非该包历史明确采用且已验证） -->
<button .../>
```

> 如需在按钮上叠加文本，用独立 `<text>` 节点覆盖，不要把 text 节点命名为 `KW_BTN_*`。

---

## 五、节点命名

- 节点 `id` 格式为 `n<序号>_<包资源前缀>`，前缀取自 `package.xml` 中资源 id 的公共短串（如资源 id 为 `lqvs2`、`lqvs3`，则前缀为 `lqvs`，节点 id 为 `n1_lqvs`、`n2_lqvs`）
- **同一包内所有 XML 文件的节点 `id` 必须全局唯一**：序号在包范围内连续递增，不同 XML 文件不得复用相同 id（如 `n1_xxx` 在 `AView.xml` 中已占用，`BView.xml` 中就不能再出现 `n1_xxx`）；生成新 XML 前须确认已有 XML 的最大序号，从 max+1 开始分配
- 节点 `name` 字段：UI 代码绑定的节点使用 `KW_*` 命名；非绑定节点使用 `n<序号>` 或语义名
- UI 代码依赖的 `KW_*` 节点必须在 XML 中真实存在
- 禁止生成空 `displayList`，禁止 TODO 占位节点
- **生成新 XML 前，必须先读取同包已有 XML 确认实际使用的包资源前缀**

### 参考示例（`lobby_luckyTurnTable`）

页面 XML（`LuckyTurnTableView.xml`）：

```xml
<?xml version="1.0" encoding="utf-8"?>
<component size="1334,750">
  <displayList>
    <component id="n2_lqvs" name="KW_BLOCK_LAYER" src="pd1t49" fileName="components/BlackBottomUI.xml" pkg="5hwbh28j" xy="0,0">
      <relation target="" sidePair="width-width,height-height"/>
    </component>
    <component id="n1_lqvs" name="KW_MAIN_LAYER" src="lqvsv" fileName="LuckyTurnTableLayer.xml" xy="58,7">
      <relation target="" sidePair="center-center,middle-middle"/>
    </component>
  </displayList>
</component>
```

组件 XML（`components/ComPropItem.xml`）：

```xml
<?xml version="1.0" encoding="utf-8"?>
<component size="100,183" extention="Button">
  <controller name="C_RedPoint" pages="0,,1," selected="0"/>
  <controller name="C_Received" pages="0,,1," selected="0"/>
  <displayList>
    <loader id="n19_lqvs" name="KW_LDR_PROP" xy="5,50" size="90,90" .../>
    <text   id="n21_lqvs" name="KW_TEXT_NUM" xy="49,153" .../>
    <text   id="n23_lqvs" name="KW_TEXT_TIPS" xy="102,19" .../>
    <component id="n18_lqvs" name="KW_REDPOINT" src="fsf11uryxxn" fileName="components/ComRedPoint.xml" pkg="5hwbh28j" .../>
    <image  id="n20_lqvs" name="n20" src="lqvsh" fileName="atlas/img_lucky_bg_06.png" xy="0,141"/>
  </displayList>
  <Button/>
</component>
```

关键规律：

- `id` 均为 `n<序号>_lqvs`，前缀来自 `package.xml` 资源 id（`lqvs2`、`lqvs3` … → 前缀 `lqvs`）
- `KW_*` 节点的 `name` 与 `id` 无关，`id` 只是唯一标识符
- 非绑定节点 `name` 直接用 `n<序号>`（如 `name="n20"`）
- Controller 在 `<displayList>` 之前声明

---

## 六、XML 有效性

- 属性引号必须完整闭合
- 禁止乱码或编码截断导致的非法 XML
- 所有新增/修改 XML 必须能被解析器成功解析

---

## 七、生成后必检清单

| #   | 校验项                                                                  |
| --- | ----------------------------------------------------------------------- |
| 1   | 所有 XML 可被解析器成功解析                                             |
| 2   | `src` → `package.xml` 资源 id 全量可回溯                                |
| 3   | `fileName` 与真实文件路径一致                                           |
| 4   | `KW_BTN_*` 节点类型均为 `<component>`，未使用 `<text>` / `<image>` 替代 |
| 5   | 所有 `<image>` 节点都有 `src` 属性                                      |
| 6   | 所有 `<list>` 节点都声明了 `defaultItem`                                |
| 7   | `KW_*` 节点与 UI 代码绑定字段一致                                       |
| 8   | `package.xml` 资源 id 后缀为十六进制递增，未使用语义序号（`01`、`02`）  |
| 9   | 所有 `<list>` 的 `defaultItem` 使用完整 URL 格式 `ui://pkgId+resId`，禁止只写裸资源 id |
| 10  | 同一包内所有 XML 文件的节点 `id` 无重复（跨文件全局唯一，序号连续递增）  |

---

## 八、禁止写法

- 禁止只创建 `package.xml` 而不补齐对应页面/组件 XML
- 禁止使用随意字符串当资源 id（`wwg001`、`entry1` 等）
- 禁止 `src` 与 `package.xml` 不可回溯匹配
- 禁止 `defaultItem` 只写裸资源 id（如 `defaultItem="nuf32"`），必须使用完整 URL（如 `defaultItem="ui://nuf3k8p2nuf32"`）
- 禁止同一包内不同 XML 文件出现相同节点 `id`；新建 XML 时必须先扫描同包所有已有 XML 的最大 id 序号，从 max+1 开始分配

---

## 九、历史经验

<!-- 填写格式：
### [活动名 / 时间]
- 问题：xxx
- 根因：xxx
- 结论：xxx（已升级为第 N 节约束）
-->

### WelcomeWealthGod

- 问题：`package.xml` 资源 id 与页面 `src` 不一致，导致引用失败
- 根因：手写 id 时笔误，未做回溯校验
- 结论：已升级为第二节约束 + 必检清单第 2 项

- 问题：页面使用裸 `<button/>` 导致不符合仓库规范
- 根因：未参考公共按钮组件写法
- 结论：已升级为第四节约束

- 问题：文本属性引号/编码损坏导致 XML 解析失败
- 根因：复制粘贴时引入非标准字符
- 结论：已升级为第六节约束 + 必检清单第 1 项

- 问题：生成的 XML 中节点 `id` 格式与仓库现有 XML 不一致（如未遵循 `n<序号>_<后缀>` 风格）
- 根因：未参考同包或同类型的已有 XML 文件作为锚点
- 结论：已升级为第五节约束，生成前必须读取同包已有 XML 确认 id 命名风格

- 问题：`<image>` 节点缺少 `src` 属性，FGUI 加载时直接报错
- 根因：AI 生成节点时未为背景图声明对应资源 id
- 结论：已升级为第三节约束 + 必检清单第 5 项，所有 `<image>` 必须有 `src`

- 问题：`KW_BTN_CONFIRM` 用 `<text>` 类型声明，`KW_BTN_CLOSE` / `KW_BTN_RULE` 用 `<image>` 类型声明，导致按钮点击无效
- 根因：AI 误以为只要 `name` 是 `KW_BTN_*` 就能被 UI 代码当按钮使用，忽略了节点类型必须是 `<component>`
- 结论：已升级为第四节约束 + 必检清单第 4 项，`KW_BTN_*` 节点必须用 `<component>` 类型

- 问题：`<list>` 节点未声明 `defaultItem`，运行时列表无法渲染 item
- 根因：生成时未参考带 list 的已有 XML，忽略了 `defaultItem` 属性
- 结论：已升级为第三节约束 + 必检清单第 6 项

- 问题：同一包内多个 XML 文件的节点 `id` 出现重复，FairyGUI 编辑器打开包时直接报错
- 根因：生成新 XML 时未扫描同包已有 XML 的 id 序号，直接从 `n1` 开始，造成跨文件 id 冲突
- 结论：已升级为第五节约束 + 禁止写法 + 必检清单第 10 项，同包所有 XML 节点 id 必须全局唯一，新建 XML 前必须先读取同包全部 XML 确认最大序号

- 问题：`<list>` 的 `defaultItem` 只写了裸资源 id，FairyGUI 内部 `MissingInfo..ctor` 对该字符串做固定偏移 Substring 解析时越界，抛出 `Index and length must refer to a location within the string` 报错
- 根因：未理解 `defaultItem` 需要完整 URL 格式 `ui://pkgId+resId`，误以为只写资源 id 即可
- 结论：已升级为第三节约束（列表属性说明）+ 引用规范代码示例 + 禁止写法 + 必检清单第 9 项

- 问题：`package.xml` 资源 id 使用 `wwsg01`、`wwsg02` 语义序号，而非 FairyGUI 的十六进制递增风格
- 根因：AI 未理解 FairyGUI 资源 id 格式，自造了语义递增序号
- 结论：已升级为第二节约束 + 必检清单第 10 项，后缀必须是十六进制递增
