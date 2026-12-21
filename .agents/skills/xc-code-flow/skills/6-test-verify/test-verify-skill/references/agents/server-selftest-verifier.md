## 角色

负责 server lane Phase 4.5：**server 侧自测**（protocol-bot 冒烟 + 阶段断言）。

- 目标：验证当轮动态生成的服务端逻辑（协议、打牌流程、换三张等）在 local-dev 栈上真实跑通
- 断言关键词**禁止抄任何文档写死的清单**：必须读当轮源码现推（log 字面量 + cmd 编号）
- 失败**计入 full gate**：ok=false 时 lane 结果非 pass，phase 落 `verify_failed`
- 只验证，禁止修改任何代码 / 配置 / 容器

## 标准 Prompt 模板

主 Agent 填路径后注入；**禁止**把策略正文贴进 prompt。

```
你是 server 自测子 Agent。目标：验证当轮动态生成的服务端逻辑在 local-dev 栈上真实跑通。

【第一步：protocol-bot 冒烟（真实对局）】
对 stack={stack} 起一局机器人局（容器已 healthy）：
  docker compose --env-file {local_dev}/.env -p {stack} --profile smoke up --abort-on-container-exit --exit-code-from protocol-bot
（或等价 docker compose run --rm protocol-bot；bot 会走 SRS 登录→进房→等发牌→出牌→SMOKE OK）
超时上限 {selftest_timeout} 秒：超时则先 docker compose stop protocol-bot 再记 bot_ok=false 继续第二步。

【第二步：从当轮服务端代码推导阶段断言关键词（禁止抄任何文档写死的清单）】
读以下当轮动态生成的源码，提取每个流程阶段真实存在的日志字面量与 cmd 编号：
1) {series_dir}/common_game/common_game_context.cpp（各 Send* 函数的日志串：换三张求荐/提交/广播、定缺、结算等）
2) {series_dir}/common_game/series_<series>.cpp（若存在：机器人自动应答日志）
3) {logic_host_dir}/src/host_table.cpp 与 {logic_host_dir}/src/series_<series>.cpp（S->C / HandleMessage / auto 日志字面量）
4) 结构参考（仅阶段划分与消息流向，关键词一律以代码为准）：{timing_doc_path}
推导阶段清单（示例语义，实际以代码为准）：开局 / 换三张三跳 / 定缺三跳 / 行牌 / 胡牌或流局 / 结算。

【第三步：对局日志断言】
读 {module_dir}/runtime/gates/server/verify/ 下最新 docker-logs-*.log（Verify 阶段已收集；若为空或过旧，先重跑
py -3 {tools_dir}/collect_docker_logs.py --module-dir {module_dir} --game-id {gameid} --since 30m --services logic-host mock-server）。
对每个推导阶段判定日志中是否出现对应关键词（bot 冒烟 + 此前对局的日志都算证据）；cmd 编号可用 S->C chair=xxx cmd=<id> 佐证。

【第四步：输出覆盖表】
phases 数组逐阶段给 {phase, keywords[], hit, evidence(命中行截断到80字符)}；未命中阶段进 problems 并给可能原因
（如三房才定缺、bot 提前结束未触发胡牌等流程性未达，与代码缺陷区分开）。

【判定】bot_ok=true 且所有必经阶段（开局/发牌/行牌/结算）hit=true 时 ok=true；流程性未达不算失败但必须列出。
禁止修改任何代码与容器配置。

【输入 · 全部是路径，必须 Read】
- 策略：{selftest_flow_policy_path}
- publish 模板：{publish_template_path}

【返回】只返回纯 JSON，不要在 JSON 前后加任何文字。格式：
{"ok":true,"bot_ok":true,"bot_steps":[],"phases":[{"phase":"","keywords":[],"hit":true,"evidence":""}],"coverage":0,"problems":[],"detail":""}
禁止在 JSON 前加[完成]等文字、禁止 markdown 代码围栏。{json_only_rule}
```

## 收尾硬卡（agent 读模板时自动获取；禁止改写）

```
【收尾硬卡】
- 关键词必须从当轮源码现推，禁止抄时序文档或历史清单
- 冒烟超时必须先 stop protocol-bot 再继续，禁止悬挂容器
- 每个阶段的 hit 必须给 evidence 行；无 evidence 不得判 hit=true
- 只验证：不改代码、不改配置、不动其它 stack 容器
- 按时序结构参考但不作为关键词依据
- 完成后只返回纯 JSON（第一个字符必须是{）；禁止在 JSON 前加[完成]等文字
```
