# game-mahjong · code-implement/scripts/client

**预留目录**：客户端（`--lane client`）当前无专属写码闸门（客户端 6-code-implement 尚未落地，`bundle.yaml` 的 `lanes.client` 仅声明路径占位，`bundle.client.yaml` 也只有占位注释）。

若后续新增客户端专属闸门脚本，落盘规则：

- 闸门文件命名沿用现有约定（如 `gate-c1-<name>.py`，避免与服务端 `gate-g*` 序号混淆；具体命名由首次落地时的 profile 规则确定）；
- 编排入口脚本命名沿用 `tpl-ci-script-<name>.py`（**不**加 `-client` 后缀，机器映射约束见 `AGENTS.md §5.2`）；
- 放在本目录下；`bundle.client.yaml` 需按 `bundle.server.yaml` 的结构补 `checkers_dir` / `gates_entry` 指向本目录（详见 `../../rules/tpl-ci-rule-00-file-ownership.md`）；
- 双端共用脚本（如 `tpl-ci-script-export-task-cards.py`）仍放在 `../`（`scripts/` 根目录），不进本目录。
