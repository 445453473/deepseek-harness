# 父类优先

见对照。

## 1. 对照

- 对照：先判功能有没有、满不满足，再按落点决定写哪一层；这一行标 ① ② 还是 ③；能不能跳层；空 overlay（只调父类 / 只 `return true` / 只 LOG / 只复述父类注释 / 只调本类另一口）算不算差异。
- 不对照：stub 文件叫什么；焊环下一跳填谁；某个 API 几个参数。

## 2. 做法

**硬卡**：先断定这段需求的功能有没有、满不满足，再谈落点写在哪。禁止先定 ②/③ 再整段重写。

```
1. 功能（对表基类 → common，按能力问，不是有同名类）
   有且满足 → 不新建、不重写（①）
   没有 / 不够 → 才写
2. 落点（功能不够才走到这里）
   落点 common：基类没有或不满足 → 写在 common（② overlay 缺口 / ③ 真没有）
   落点玩法：基类或 common 有且满足 → 不写；
            基类满足但 common 改过导致不满足 → 玩法 ②，禁止改 common；
            两层都没有 → 写在玩法（已有系列）
```

禁止同一行同时写「基线复用」和策略 ②。禁止先自建全家桶，再空继承交差。首款共性落系列；已有系列缺对应类时按实际基线找框架基类，不为补齐层级新增空类。

1. 先查真实继承链：系列有对应类则玩法继承该系列类；已有系列没有对应类而框架有可用基类时，玩法可直接继承该基类，禁止绕过已有系列差异。
2. 已有系列（第一款已上线，本轮是同系列下一款）：**禁止**改 common。只在 `<game>_server` 做 ②；禁止 ③ 再造一套 common。
   **硬卡**：默认用父类；派生必须有 reason + evidence（本局需求 / 参考行为），禁止无理由重写。参考能力直接读 `--reference-root` 的同类实现，不维护能力表；报告只列类 / 基类 / override / 字段差异，是否复用由本局需求判定，KB 不写死具体行为；`reuse_map` 只记录 reason/evidence。
   **硬卡**：`logic_game` 目录与 `version/<game_id>.cpp` 已存在 = 存量玩法，不是首款；禁止按首款整段重写。先对现有 `<game>_server` 与 `common_game` 派生类逐项对表，只改缺口；替换或删除现有类要先有本轮授权。
3. 新建系列首款：③ 写在 `common_game`；`<game>_server` 默认 ① 空 stub；差异才 ②。
   **硬卡**：详设**落点列** ② = 系列对应头，不是本卡策略 ②（玩法 overlay）。Data ② 写 `CommonGameServerData`，Config ② 写 `CommonGameServerConfig`，Step ② 写系列 Step，禁止把所有 ② 都写进 Data。仅首款 / 空 common 未定型；脚手架已有块不算「已有实质改动」。禁止因「不改 common」把 Data / Config 落点 ② 只挂玩法头。已有系列下一款仍禁止改已定型 common。
4. 在源码边界白名单里对照本系列 `common_game/` 和 `game_simple/common_game/`：零差异（或只差 include / 类名）就是脚手架，不是父类。目录在不在不算已有系列。脚手架不能标 ①，也不受「不改旧值」保护。父类是框架基类；系列只补基类没有的差量，禁止按脚手架整表另起。真正能当 ① 的只有 `mah_frame/**`，以及本系列已有实质改动的 `common_game/**`。
    **硬卡**：脚手架 / 空 common 不算已有系列，也不是兼容基线。已有系列 = 本系列已上线且 common 有实质改动。系列差量写 common，无差异不要造玩法 Step。
    **硬卡**：从 `game_simple` 拷来的类、出口、协议不能标复用，要改造。新增系列（首款）改造进 `common_game` 与系列协议。子游戏（已有系列的下一款）只改造相对本系列已有实现的差量；系列已有且满足则沿用系列，禁止再把 `game_simple` 那份标复用，禁止改已定型 common。
5. 系列类 `CommonGame`+主题，玩法类 `Game`+主题。判 ①②③ 用这张卡；空壳文件叫什么、哪几个模块必须留空类，不在这儿写。**Step** 没差异：连玩法 Step 文件都别造。其它模块没差异：玩法仍留空类，不要为了「没差异」把该留的头删掉。
6. 没有本轮明确授权，禁止改 `src/mah_frame/**`，禁止把 `mah_frame` 当抄本通读交差。
7. 找父类：先找本系列对应类，再找框架基类；按首款 / 已有系列与实际差异决定落层。谁用字段，字段就写哪一层。禁止 common/server 双实装，系列别倒挂玩法头。
8. 头源同步：无差异时 `.h` 用空类，不要为对称写空 ctor/dtor `.cpp`。`.cpp` 勿写未声明成员。`.cpp` 有 `Xxx::Foo` ⇒ `.h` 必须声明。`override` 仅当父类确有同名虚函数。清单落点 ② / ③ 不是这个关键字。父类没有同名虚的新口，声明不要写 `override`。父 ctor/dtor `= delete` / 非虚时禁子类 `override`。
9. 写码前自问：这段功能基类 / common 有没有、满不满足？满足 → 按照父类实现。不够 → 只补缺口。脚手架零差不是整表另起的理由。改的是别人系列 / `mah_frame` / **已定型 common**？→ 停手。
   **硬卡**：逐步清单点名了父类已满足的虚函数，不是「必须写」的许可；该函数仍不出现在系列 `.h/.cpp`（`RC-INHERIT-P123`）。父类 `Execute` 已交环 / 已选出口 / 已扫全桌发权 = 满足。父类已发的那只包不够本层还要发的袋时，不算满足，必须 overlay。胡后续选路口是 `CheckIsEndGame`：清单把 `Execute` 标 ② 也不许写 `Execute` / `DoActionEnd` 选路。
   **硬卡**：`ChipStep::Execute` 已 `MixMah` + `SendThrowChip`。禁止 `RandomChip` 里 `SetFirstAsc` / `SendThrowChip`（`RC-CHIP-HOOK`）。
   **硬卡**：空 overlay 不是差异。函数体只有调父类 / 只 `return true` / 只 LOG / 只复述父类的注释 / 只调本类另一口（`DoActionEnd` 只调 `Execute`，或反过来）/ 只把 Relink 出口改成同义另一只 `SendSceneOnRelink*` → 该函数禁止出现在系列 `.h/.cpp`（`RC-INHERIT-P123`）。口包括 `Init` / `InitData` / `InitStep` / `InitSuits` / `Execute` / `End` / `DoActionEnd` / `HandleMessage` / `OnRelink` / `DealTimeOutAction` / `GetStateEnum` / `GetStateName` / `Judge` / `JudgeSelf` / `JudgeDiscard` / `JudgeRobKong` / `Check*` / `MakePower` / `GetPowerAndCombs` / 无差异 ctor/dtor `.cpp`。

**硬卡（上游继承）**：玩法类只补系列类没有的，系列类只补基类没有的。父类已有且满足 → 按照父类实现，不在本层另声明。

- 系列类已有该功能 → 玩法只补系列没有的差量；禁止改系列，禁止按首款重写；
- 系列类没有、基类有 → 按照父类实现；禁止把基类功能再声明成系列或玩法的新存在；
- 两层都没有 → 只在缺口那一层补差量。脚手架和模板不是父类，禁止按模板整份另起一套。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| ① / ② / ③ | 先功能后落点。满足→①；缺口按落点 ② overlay / ③ 新建。② / ③ 不是 `override` 关键字 |
| `CommonGameXxx` | 系列类；首款 ③ 写这里 |
| `GameXxx` | 玩法类；默认空派生 |
| 存量玩法 | `logic_game` 目录与 `version/<game_id>.cpp` 已存在；按缺口改，禁止按首款重写 |
| `BaseXxx` / `Step` | 框架基类；系列有对应类时不得绕过该类 |
| `mah_frame/**` | 默认只读，不能标本系列 ① 以外的改 |
| 空 overlay | 只调父类 / 只 `return true` / 只 LOG / 只复述父类注释 / 只调本类另一口 / 只换 Relink 出口名；不是差异，删 |

## 4. 反例

1. 系列为了读一个开关或状态，去碰玩法头再倒挂回来。
2. 玩法没差异还生成空 Step。
3. 玩法再声明一套系列已有的字段。
4. 系列已有对应差异，玩法仍绕过系列类直接继承框架。
5. 基类 / common 已满足仍重写；或基类满足但 common 改坏了，却去改 common / 仍标 ①；或把存量玩法当首款整段重写。
6. 同一行既写「基线复用」又标策略 ②。
7. 拿「目录里已有 common」当成已有系列，把 ②③ 标成玩法；详设落点列已是 ②，写码却把字段只挂玩法头。
8. 首款把 ③ 整片标「玩法」，系列层一个字段 / 一个类都没有。
9. 把 `game_simple` 拷来的脚手架标复用；或不分新增系列 / 子游戏，整份按同一种落层改造。
10. 脚手架零差仍整表另起，不按基类已有功能按照父类实现。
11. 函数体只调父类、只 `return true`、只 LOG、只复述父类注释，或只调本类另一口，仍 override；或父类没有同名虚还标 `override`。

## 5. RC-*

一类：`RC-INHERIT-P123`。一类：`RC-HDR-CPP`。
