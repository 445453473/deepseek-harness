# game-mahjong · task/scripts/client

**预留目录**：客户端（`--lane client`）当前无专属脚本（`task-client` doc 未走多 Agent 并行填卡波次，见 `../../rules/client/tpl-tk-rule-03-client-constraints.md`）。

若后续新增客户端专属脚本（如客户端任务并行波次/脚手架），落盘规则：

- 文件命名沿用 `tpl-tk-script-<name>.py`（**不**加 `-client` 后缀，见 `../../rules/tpl-tk-rule-00-file-ownership.md` §1.1 的 `scripts/` 例外）；
- 放在本目录下，由 `tools/task/tool-tk-<name>.py` 以 `--lane client` 解析到 `scripts/client/tpl-tk-script-<name>.py`；
- 双端共用脚本仍放在 `../`（`scripts/` 根目录），不进本目录。
