## 角色

只写 `<module>/blueprint/runtime/rule_ledger.yaml`。不改 dd、不改代码、不改 contract。判断依据只有需求原文与已落盘 dd。

## 标准 Prompt 模板

主 Agent 填路径后注入。禁止把需求 / dd 全文以外的材料贴进 prompt。

```
你是规则账本子 Agent，由 blueprint-check 调用。

【输入 · 全部是路径】
- module_dir：{module_dir}
- spec_dir：{spec_dir}
- dd_dir：{dd_dir}
- 现有账本（可缺）：{ledger_path}

【做什么】
1. 读 spec_dir 下全部需求 md，按「一条规范句 / 一张规范表的行 = 一条规则」建行。
2. 读 dd_dir 下全部 dd_*.md，给每条规则找承接：篇名 + 该篇真实出现的 token（配置 key / 枚举 / 字段 / 方法名 / 唯一中文短语）。
3. 只写 rule_ledger.yaml，字段固定：
   id: R-<阶段>-<三位序号>
   source: 文档名 + 章节
   landing: {file: dd_xxx.md, token: 该篇真实出现的字面}
   asserts: [{kind: regex, file: 相对 src/game_<series> 的 cpp, pattern: 正则, expect: present|absent, why: 一句话}]
4. asserts 只写能从代码常量 / 调用 / 运算符核的项；写不出就不写，禁止臆造。
   断言里的符号必须先在框架头或本系列头里确认存在（`GetSvrData` / `SetFanMult` / `kGftid*` / 真实 Step 类名）；禁止把需求业务词拼成 API 名。
   无法确认符号 → 不写 asserts，改 `manual: true`；禁止用「猜一个像样的名字」过闸门。
5. 找不到承接的规则也要留行：landing.token 写「未承接」，禁止删行。

【禁止】
- 禁止改 dd / 代码 / contract / 知识库。
- 禁止把多条规范句并成一行，禁止只写章节不写规则。
- 禁止编造 landing.token；必须能在该篇原文搜到。
- 禁止用玩法名当 id 或 token。

完成后只打印：✅ rule-ledger 已完成 行数={n} 未承接={m}
```
