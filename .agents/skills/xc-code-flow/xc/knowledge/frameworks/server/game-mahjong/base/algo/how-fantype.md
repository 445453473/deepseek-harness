# 番型

见对照。

## 1. 对照

- 对照：番 ID 落哪、怎么占段；冻结表收哪些行（含结算加倍项，不因划归胡资格漏收）；`kGftid*` / `IsFanType*` ident 怎么抄（含禁止脚手架旧拼）；`IsFanType*` 怎么写真假；谓词读口只许 `params` 已填字段；冻结表倍率列（含结算 / 配置里该番已写的数字）；多档是「一局可并存」还是「一局只取一倍」；一个"加倍项"到底占番型（`IsFanType`）还是走专门结算口，看是否绑定这一次胡牌事件本身。
- 不对照：`AddFan` / `InitFanType` / `TestFan` / `SetFanMult` 源码怎么写；`MakeFanFuncParams` 怎么从桌面抄字段；`Recommend*`；`GameStateEx`；起胡倍数；创房 JSON key 名、开关开/关默认；互斥表怎么登。

## 2. 做法

### 谓词写法

1. 本文件交冻结清单整表完整枚举、清单每个番一条 `IsFanType*`。谓词入参固定 `const TFanFuncParams*`。不声明派生 Params：过程证据读基类已填字段。**禁止**声明系列扩展 Params 再 `static_cast`（`HuStep` 栈上基类，会越界）。禁止在 FanType 写 `AddFan` / `AddFanType` / `InitFanType` / `AddFanFanRep` / `AddFanFanCon` / `SetFanMult` / `TestFan`（`RC-INIT-FAN`）。
   **硬卡**：清单与 `IsFanType*` 禁止写互斥政策句，禁止写「不与任何番叠加」。
2. 纯静态 `static bool IsFanTypeXxx(const TFanFuncParams*)`。不发包、不读写 ServerData。别在 fan_type 里再搞一张全局注册表。点数不进谓词。各 `IsFanType*` 不要贴 `CanCon`。
   **硬卡**：谓词只读 `params` 已填字段名。禁止写创房 JSON key / `snake_case` key。开关由 `MakeFanFuncParams` 填进基类字段，禁止谓词自己点名 key。调整 / 新增的 `IsFanType*` 必须写成立真假：入参、空指针、读哪路 Params、真 / 假。禁止只写「读挂番入口」。点名邻篇不算写真假。
   **硬卡**：`CommonGameFanType` / `IsFanType*` 没有 `GetSvrCfg` / `GetSvrData`。禁止在谓词或番型辅助函数里写 `GetSvrCfg()`。禁止 include 玩法 `game_define.h`。玩法模式、创房开关不进谓词。系列首款里公共番型要分支的模式枚举进 `common_game_define.h`，`game_define.h` 保持空 stub。`TFanFuncParams` 没有玩法模式字段：禁止改 `mah_frame` 加字段，禁止派生 Params，禁止把配置标记塞进 `all_states_`。模式分支留在已经有 `GetSvrCfg` 的调用方；谓词只认 `params` 里已有的牌和过程。
3. `kGftid*` 与 `IsFanType*` **必须**逐字抄冻结表，同一番的枚举名和判定名都要抄对；详设每行枚举列与谓词标题写完整名，禁止只写族名 `kGftid*` / `IsFanType*` 交差。禁止沿用脚手架旧拼、禁止按汉字重拼（`kGftidZimo` ≠ `kGftidZiMo`，`IsFanTypePengPengHu` ≠ `IsFanTypePengpengHu`）。需求汉字是「对对胡」→ `DuiDuiHu`，禁止抄脚手架 `PengPengHu` / `PengpengHu`（`RC-FAN-IDENT`）。

### 冻结表收行

1. **番 ID 不进 define.h**。番号跟落点走，只扫本系列已落盘 `*_fan_type.h`，不另维护总表。番号不是 XYID，禁止抄 proto 号当番号。
   **硬卡：和 `game_simple` 同名零差 = 不是本系列资产。共享番整表覆盖进 `common_game_fan_type.h` 的 `1000–1999`，从 `1000` 按冻结清单行序连续排满：号 = `1000` + 清单行序 − 1，禁止按自家分类重排清单顺序。脚手架枚举是示例：清单没有的番不要、号也不要；禁止按脚手架基础 / 叠加段留空号。禁止把清单整表编进 `2000` 或玩法头。玩法头保持空 stub：只写 `Begin`/`End`，中间不写业务枚举。`2000` 只给 common 已是真实系列资产之后、本玩法独有的番。**
   **硬卡（脚手架整表替换）**：新增系列的 `common_game_fan_type.h` 若是从 `game_simple` 拷来的，其中 `GameBaseFanTypeId` / `GameExtraFanTypeId` 不能标复用，也不能和冻结表叠在同一个头里。整表替换 = 删掉这两段旧枚举，只留冻结清单一张表，名和号在这个头里唯一。禁止同名不同值并存，禁止新枚举占旧号还留着旧枚举。枚举前缀仍抄冻结表，禁止改成另一套前缀来躲重名。头换了，同目录 `.cpp` 里旧 `kGftid*` / `IsFanType*` / `*FanLast` 一起改。子游戏只改相对本系列已有番表的差量，不整表重铺。
2. 冻结清单只收需求已有独立编号的行。独立编号不限番类词头，结算类、胡类原子号也算。结构基础、组合展示名、加倍项（含结算加倍项表里的胡方式加倍项），只要有独立编号且客户端要展示，都必须进表、都占一条完整枚举。结构分类、副露计入、判定流水线、人数无关、房数边界这类总则不是展示番：不占完整枚举、不写 `IsFanType*`。冻结表只收客户端要展示的番名行。
   **硬卡**：禁止只收结构基础番。禁止因番类写了「归胡资格 / 不包含」就把结算加倍项拿掉。禁止按创房开关、创房 JSON、没有独立编号的「可叠加」名补行。冻结表已收、番类需求无该行独立号时，判定清单编号列抄结算类或胡类原子号（倍率认结算已写数字，判定口径认胡类成立条件）。禁止为凑番类词头复用无关番类号。番类写「不包含 / 归胡资格」只表示番类需求不写条件，不表示去顶替其它番类号。
   **硬卡（胡牌事件判据，`RC-FAN-EVENT`）**：占 `kGftid*` + `IsFanType*` 的项必须描述这一次胡牌事件本身（结构 / 构成 / 完成方式 / 时机），如自摸、点炮、杠上花、杠上炮、抢杠胡、海底捞、海底炮。该番效果走 Config 专门口（如 `SetSelfTakeMultType`）不构成排除理由——专门口只管效果怎么套结算公式，不管算不算番。局级倍数（跟哪个座位胡牌无关）、逐参与者才计算的效果（输赢都算、按各自状态逐行套用）不描述胡牌事件本身，即使有独立编号也不进 `IsFanType` / `TestFan`，走专门结算口，不占冻结番枚举。
3. 多档分两种，分界看**一局里能不能同时成立**，禁止混。
   - **一局只取一倍**（创房下拉 / 勾选 / 高分换档只改同一番的倍率，×2 或 ×4 或 ×8，同时只有一个）：一条完整枚举、**只占一行**。已写数字收进同一格倍率列（`×n / ×m / ×k`）。禁止按档拆成多行同名同枚举，禁止为此另造枚举。换哪一档由配置 `SetFanMult`，不进冻结表拆行。
   - **一局可并存**（按份计倍，或写「×n / 份」；各档是不同展示项、可同时成立）：番名按份标档，每档一行、每档一个完整枚举（词根加档位）。从 1 展到需求写到的最大份。0 份不占。禁止收成一行单名。
   **硬卡**：禁止把「只取一倍」按「可并存」拆行。禁止把「可并存」收成一行换档。禁止收成一行「创房可配」。
4. 倍率列只认已写数字，不认「可配」二字。番类、结算类、配置类需求里该番出现的 `×n`、「固定 ×n」、「默认 ×n」、「×n / ×m」都算已写。结算倍数表、加倍项表必须拆开**逐番**填（每个番一行，不是每个倍率档一行）。「创房可配」仅当番类、结算类、配置类都找不到该番的任何数字。仅展示、不独立计倍 → 「按构成」。按份计倍不是创房可配。`SetFanMult` / `InitFanType` 源码仍不进本文件。
    **硬卡**：禁止看见「可配」就把整表收成创房可配。禁止已有数字却写成创房可配。禁止已有数字的换档番按档拆行。
    叠加项的倍率列必须同时写叠加增量与叠加后结果（如 `×2 / ×8`），禁止只写其中一档。
5. 冻结表每一行必须写清番名；有番编号的还要能搜到该编号。`AddFan` / `InitFanType` / `SetFanMult` / `TestFan` 禁止当冻结表行。需求已有番编号行必须进表，不因增量表标这些函数而删。策略标调整、落点标 ② / 系列，也一样零差必须整表覆盖。
   **硬卡**：禁止只写单字简称。禁止只改脚手架已有那几个枚举 / 谓词。

### 番号和文件

1. 空 stub 必须写 `Begin`/`End`，中间不写业务枚举。玩法段宽 `100`，`End = Begin + 99`。需求里的基础 / 叠加是分类，不是番号分段。有实质差异才按下面当既有段、不改旧值：
   - **common**：预留 `1000–1999`。仅 common 已有实质改动且已拆段时，新共享番进对应段，写在该段哨兵前，不改旧值。脚手架两段不是已拆段。
   - **玩法（非首款）**：每款一段，宽 `100`。本玩法已有业务枚举 → 只在这段里、`End` 前追加。还没有业务枚举 → stub 的 `Begin` = 本系列已占玩法段最大 `End` 的下一整百；本系列还没有任何玩法段 → stub `Begin = 2000`。`End = Begin + 99`。stub 只写 `Begin`/`End` 窗。共享番写在 common 段，禁止因为 stub 有窗就把共享番写进这段。
   - **空 stub**：也要写下 `Begin`/`End`，中间不写业务枚举。
   **硬卡**：禁止抄 proto 号当番号；禁止把玩法号接到 common 哨兵后面。禁止把玩法号接到 common `1999` 后面或基础 / 叠加哨兵后面；不要把表行 `0` 当框架号。
   **硬卡（脚手架未落段）**：非首款且 `game_fan_type.h` 脚手架没有 `Begin`/`End`，按玩法段未落处理，玩法独有番仍从 `2000` 起；禁止为「连续排」并进 common `1000–1999`。系列首款（`src/game_<series>/` 下除 `common_game` 外无其它玩法目录）→ 冻结整表落 `common_game_fan_type.h`，按上文硬卡从 `1000` 按清单行序连续排满，不沿用脚手架原号，不留基础段与叠加段空号。`game_fan_type.h` 保持空 stub，不适用「玩法独有→2000」。

2. 文件：系列共享的番在 `common_game_fan_type.h`（`enum` 在类前，与 `IsFanType*` 同文件）。玩法独有的番在 `<game>_server/game_fan_type.h`。玩法默认空 stub。父类 ctor/dtor `= delete` 时不要写子类可构造。
    **硬卡**：`.h` 已 `= default` 时 `.cpp` 禁止再写空构造。父类 `= delete` 时禁止写子类可构造 / 析构。
3. 写码：长得像的番可以凑一组实现，只列差别（结构 / 花色 / 杠数门清 / 根 / 看过程 / 叠加），不要一个番写一篇函数散文。凑一组只限函数体写法，禁止多个冻结番并进一个 `IsFanType*`，禁止详设把多番并进一个 `###`。已冻结番清单有几行，就要有几条 `IsFanType*`、几组标题。用 Params 里的结构证据。结构口径看需求，禁止在通例卡写死某一把。证据分三路，含糊按这三行写，禁止再 Grep：本座拆牌结构 + 副露 → `combs_`（按 `comb.flag` / 张数，不看 size）；本座自己做过什么 → `all_states_`；跨座过程 → 读基类已填过程字段。`IsFanType*` 只读 Params，不读写 ServerData，不用 `all_states_` 还原别人。『不要只比一个等级字段』= 禁止另造等级枚举交差，不是谓词自己拼动作链。档位番用精确 `==`，不要 `>=` 导致同组多档同时命中。先判 `params==nullptr`。胡资格不进 `IsFanType*`，走 `TestHu`。客户端要展示且需求已有独立番编号的叠乘才占 `enum` + `IsFanType*`。没有独立番编号的叠乘名不占行。挂判定 / `SetFanMult` 源码不在本文件。结构证据只认 `combs_` 的 `comb.flag` 与张数；`combs_` 是拆牌结果（3N2 = 5 条 / 2N = 7 对），禁止用 size / empty 当门槛。
    **硬卡**：不要先给 `all_states_` 选「按座或全局」再让所有谓词共用。禁止改 `mah_frame`，禁止让 Algorithm 定义番专用字段，禁止谓词 `static_cast` 派生 Params。`all_states_` 只记本座过程，禁止当全局日志。禁止既写 `IsFanType*` 又在 `TestFan` 手搓同名。`all_outs_` 是 `TMahs`，元素是牌值 `TMah`，直接 `==` 牌值。禁止当 `TOutMahs` 取 `.stay` / `.mah`。`combs_` 是 `CountFan` 的拆牌结果（3N2 = 4 面子 + 1 将 = 5 条；2N = 7 对），禁止用 `combs_.size() > 4` / `> 3` / `!= 4` / `empty()` 当结构门槛；结构只认 `comb.flag` 与张数分布。禁止往 `all_states_` 追加配置标记（任何业务标记），过程位按末尾判的谓词会失效。谓词不读配置，禁止写 `GetSvrCfg()`。注册顺序就是互斥优先级（先到先得），同维高倍先注册；`default_mult` 只在配置未开时作回落，禁止 `<=0` 一律关番。负值是取套之后按需求减点数，谓词仍判成立。创房倍率开关只改倍率（按需求定义的基础/升档档位），不是关番；具体倍率看冻结表，禁止写死档位值；hld_config 说明列写清基础倍与勾选档。
    **硬卡**：结构番的成立条件只认需求；「须 ≥2 花色」这类限制需求未写时，谓词不得自行加，否则会与可叠加番冲突。结算类强制触发的展示项，谓词认基类已填过程标记，不能只抄胡类「最后一张」。

### 番型倍率来源

- 每个番型写清倍率来源：`固定:<n>` 或 `配置`。写「配置」时不写 JSON key 字面。
- 配置驱动的番型，初始化与配置加载两处都要同步进番表，否则换档无效。谓词只读 `TFanFuncParams` 已填字段，不写 JSON key，不写 `GetSvrCfg()` / `GetCfg()->GetXxx()`。
- 高低分换档属于配置取值，不是判定分支；判定只决定成立与否。
- 冻结表倍数是基准，运行期以配置同步后的值为准。


## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `IsFanTypeXxx` | 只看牌和过程，不算分；本文件必交 |
| `kGftid*` / `*FanTypeId` / `kFT*` | 只进 `*_fan_type.h`，不进 define.h；ident 逐字抄冻结表；`Zimo` ≠ `ZiMo`；需求「对对胡」→ `DuiDuiHu`，≠ 脚手架 `PengPengHu` / `PengpengHu` |
| `AddFan` / `InitFanType` / `SetFanMult` / `TestFan` | 函数 ident 不进表行；已有番编号不因标了它们而删 |
| `common_game_fan_type.h` | 系列共享；零差从 `1000` 连续排满；段 `1000–1999` |
| `game_fan_type.h` | 仅独有番；空 stub 只写 `Begin`/`End`；真实 common 之后才从 `2000` 起整百发业务号 |
| `TFanFuncParams` | 谓词唯一入参；读口只许已填字段名；没有玩法模式字段；禁止 JSON key；禁止派生 `static_cast`；禁止改 `mah_frame` 加字段；禁止 `GetSvrCfg()` |
| `combs_` | **`CountFan` 的拆牌结果 + 副露**：3N2 = 4 面子 + 1 将 = 5 条，2N = 7 对；不是「只有副露」。结构只认 `comb.flag` 与张数，禁止 `size()>4 / >3 / !=4 / empty()` 当门槛 |
| `hands_` | `GetHands(seat)`：自摸含刚摸张；点炮 / 抢杠不含胡张。含胡张的统计用 `hu_df_` 补，禁止一律 `hands_` 或一律补 |
| `joker_data_` | 财神定义 / 翻出列表（通常只 1 条牌面），**不是手持财神张数**；统计手里财神必须读 `hands_` 中的财神张，禁止用 `joker_data_.size()` 代替 |
| `hu_df_` | 本次待胡张；点炮 / 抢杠就是这张 |
| `hu_type_` | 只 `kHtSelf` / `kHtDiscard` / `kHtRobKong`；框架不写 `kHtDianGangHua`，杠上炮看过程位 |
| `sep_type_` | `kSepType3N2` = 4 面子 + 1 将；`kSepType2N` = 7 对 |
| `is_wait_` | 查听为 true；杠上花 / 炮 / 抢杠 / 海底先排除 `is_wait_` |
| `all_states_` | 本座过程位，末尾 = 当前过程；杠后补牌 `[size-2]` 杠态 / `[size-1]` 摸牌态；禁止追加配置标记或派生计数（谓词不读配置；杠数/飘次/财神张数等派生计数必须独立字段）；≠ 全局日志 |
| `all_outs_` | `TMahs`；元素是 `TMah`，禁止 `.mah` |
| `GetMinFan` | 起胡，不进本文件 |
| `SetSelfTakeMultType` | 自摸效果套用方式的 Config 专门口；不构成排除 `IsFanType` 的理由（`RC-FAN-EVENT`） |

## 4. 反例

1. fan_type 里自建取高替代 `TestFan`。
2. 胡资格写进 `IsFanType*`。
3. 用 `HuTypeEx` 承载番名。
4. 已写 `×n` / `×n/×m` 仍填创房可配；或看见「可配」把整表收成创房可配；或一局只取一倍的换档番按档拆成多行同名同枚举；或按份可并存收成一行「根」；或结算加倍项因番类划归胡资格而漏收；或有结算 / 胡类独立号却复用无关番类号；或把「≥2 花色」写进可与清一色叠的结构谓词；或龙七对套普通七对「不含四张」；或强制海底只认最后一张。
5. 把番 ID 整表塞进 `*_define.h`。
6. 多个冻结番并进一个 `IsFanType*`；`kGftid*` / `IsFanType*` 与冻结表旧拼不一致（对对胡抄成 `PengPengHu` / `PengpengHu`）。
7. 声明系列扩展 Params 再 `static_cast`；番专用字段写进 Algorithm / `mah_frame`。
8. 把某番因为效果走 Config 专门口（如 `SetSelfTakeMultType`）就排除出 `IsFanType`；或反过来把局级倍数、输赢都算 / 按参与者各自状态逐行套用的效果塞进单座 `IsFanType` 走 `TestFan` 单点计算。
9. 脚手架番枚举留在同一个头里，再按冻结表新增一套同名或占旧号的枚举；或为躲重名改冻结表前缀。
10. `IsFanType*` 或番型辅助函数里写 `GetSvrCfg()`；或 include 玩法 `game_define.h`；或为玩法模式改 `TFanFuncParams` / 派生 Params。

## 5. RC-*

一类：`RC-FAN-EVIDENCE`。一类：`RC-FAN-IDENT`。一类：`RC-FAN-EVENT`。
