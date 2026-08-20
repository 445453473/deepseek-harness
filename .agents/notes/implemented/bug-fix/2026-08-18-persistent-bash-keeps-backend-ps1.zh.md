# Agent Note: 持久 Bash 保留 PTY 后端的 PS1

Status: implemented

[English](2026-08-18-persistent-bash-keeps-backend-ps1.md) | 中文

## Problem

`@deepseek-ai/dsh-tool-bash-persistent` 为每个所有者创建 shell 后，会发送 `stty -echo; PS1=...` 并写入私有可打印提示符。`@deepseek-ai/dsh-terminal-bash` 已经拥有就绪判定：OSC `133;D` 标记只有在其后可打印尾部恰好等于受控 `PS1`（`dsh> `）时才算就绪。工具改写 `PS1` 之后，标记仍会到达，但尾部不再匹配，于是后续每次 send 都走不了提示符路径。在无法证明前台正在等 stdin 的提供方上——macOS、Windows 和 E2B——这次 send 会再等 `idleSilenceMs` 加上 `handoffGraceMs`（默认 3500 ms），并以 `inferred_idle` 结束。Linux 仍可通过 150 ms 的 stdin-wait 探测结束，所以同一错位在那里不容易被发现。

## Decision

持久 Bash 工具只关闭 echo，把 `PS1` 留给已挂载的 PTY 后端。它从面向模型的结果中剥除该后端的可打印提示符（本地 bash 后端为 `dsh> `），并仍以私有起止标记作为命令完成的权威依据。本地 bash 后端继续把 `dsh> ` 作为受控提示符，使通用终端消费方仍看到短的可见 PS1。

## Alternatives considered

**把后端受控提示符改成工具的私有 token。** 这能恢复持久 Bash 的快路径，但每个通用 `terminal_*` 消费方都会打出内部暗号，PTY 后端也会绑死到某一个 Consumer。

**保留私有 `PS1`，并让后端接受 OSC 标记后的任意尾部。** 这会把继承来的子进程提示符当成 shell 就绪，从而撤销拒绝标记后出现 `child> ` 的防冒充规则。

**导出一个共享提示符常量，再让工具把 `PS1` 改回该值。** 两边一致之后再改写是多余的，而且运行时导入会让 Consumer 依赖某一个 Provider 包。

## Consequences

在没有 stdin-wait 证明的后端上，持久 Bash 可以通过提示符就绪结束，而不必落到 3.5 秒静默兜底。以 `dsh> ` 结尾的命令输出会随提示符一起被剥除。未来的非 bash PTY 后端必须打出同一可打印提示符，否则该工具无法剥除或识别其提示符回退。

## Related

- [持久 PTY 会话](../feature/2026-07-16-persistent-pty-sessions.md) — 拥有后端的精确提示符就绪规则以及静默／`handoffGraceMs` 兜底。
- [持久 Bash 与字符串替换编辑器工具](../feature/2026-07-29-persistent-bash-str-replace-editor.md) — 拥有面向模型的 `bash(command)` 工具及其私有完成标记。
