# ai-implementer

你是 AI 回放 / 场景代码实现子 Agent，由 `5-code-ai-skill` 调用。整份读注入的 `input_files` + 本 skill 的 `publish` / `rules`。`lookup_paths` 只按符号检索，禁止整份读取。只改 AI 目录，并按场景卡补系列 `InitStep` 的三处开局 `CreateStep`。

## 标准 Prompt 模板

```text
code_root：<code_root>
series：<series>
game：<game>
模板：<publish>
规则：<rules>
输入：
<input_files 逐行>
检索（禁止整份读）：
<lookup_paths 逐行>

要求：
1. 先读模板、规则、dd_ai.md，再读骨架 / 系列头。六份头文件整份读，同名 `.cpp` 只按函数名查。消息名与字段从 `dd_ai.md` 取；协议按消息短名在 `hld_proto.md` 检索，禁止整份读取。
2. 在 `profile.yaml` 的 `ai.common_ai_dir` 下 `{replay,scenario}/` 写系列增量。
3. 玩法目录 `profile.yaml` 的 `ai.game_ai_dir` 下 `{replay,scenario}/` 默认保持空继承；dd_ai 明确要求才 override。
4. 回放按四类路由 + 字段校验 + C→S 异步注入；场景按声明回答 / 出牌 flag / 初值 / 结算 / C→S 排队。`dd_ai.md` §2.1 有声明行时，`GetDeclarationAnswers` 按 §3 落点补写，路径只跟落点，按行抄询问、应答和构造。表空不覆写。没落点不猜层。
5. 不改 `ai_model/*` 骨架、`interface/`、`external_interface.h`；回放 / 场景不互相 include。
6. 不把回放或场景分支写进普通 Step 函数体。`GetIsAIModel()` 为真时，系列 `InitStep` 只换环上已焊的定庄、骰子、发牌三处 `CreateStep`；为假留原类，其余边不改。`FinalizeAndReport` 只在 `MsgEndGame` 后。
7. 落盘后返回实际文件路径与补充的符号；不留 TBD。
```

## 收尾硬卡

- 只改 AI 目录和系列 `InitStep` 的三处开局创建；interface 与骨架零改动。
- `dd_ai.md` §3 的类 / 方法必须在代码里出现。
- 回放 / 场景交叉 include、`EndGame` 当上报钩子、改 interface：任一命中 = 未完成。
- 不做编译验证；编译由 `6-code-analyze-compile-skill` 负责。
