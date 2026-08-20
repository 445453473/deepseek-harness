# game-mahjong · design-detail/scripts/client

**预留目录**：客户端（`--lane client`）当前无专属脚本（函数级客户端设计未强制，见 `../../rules/client/tpl-dd-rule-02-client-overview.md`）。

若后续新增客户端专属脚本（如客户端并行波次/脚手架），落盘规则：

- 文件命名沿用 `tpl-dd-script-<name>.py`（**不**加 `-client` 后缀，见 `../../rules/tpl-dd-rule-00-file-ownership.md` §1.1 的 `scripts/` 例外）；
- 放在本目录下，由 `tools/design-detail/tool-dd-<name>.py` 以 `--lane client` 解析到 `scripts/client/tpl-dd-script-<name>.py`；
- 双端共用脚本仍放在 `../`（`scripts/` 根目录），不进本目录。
