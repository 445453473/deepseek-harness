# tool/local_tool

本目录放本机日常 Git 操作脚本。它们只服务当前工作区，不属于 pnpm workspace，也不进入 CI。

当前仓库是浅克隆，并且 `origin` 默认只跟踪 `master`。所以这里的脚本都按这个前提编写：只拉需要的分支，失败会重试，不改全局 Git 配置。

## 文件

| 文件 | 作用 |
|---|---|
| `sync-master.bat` / `sync-master.ps1` | 拉取最新 `origin/master`，并把当前分支 rebase 上去 |
| `push.bat` / `push.ps1` | 把当前分支推到 `origin`，失败会重试 |

日常直接跑 `.bat` 即可。`.ps1` 是实际执行逻辑。

## 同步到最新 master

先保证工作区干净，再在仓库根目录执行：

```bat
tool\local_tool\sync-master.bat
```

脚本会按这个顺序执行：

1. 检查工作区是否干净，以及当前是否在某个分支上。
2. 用显式 refspec 拉取 `origin/master`，最多重试 3 次。
3. 如果当前就在 `master`，执行 fast-forward。
4. 如果当前在其他分支，rebase 到最新 `origin/master`。
5. 浅克隆找不到 merge-base 时，改用 `git rebase --onto origin/master <更新前的 master>`。

成功后，当前分支会停在最新 master 之上，并保留本分支自己的提交。

## 推送到远程

普通推送：

```bat
tool\local_tool\push.bat
```

rebase 改写了本地提交之后，使用：

```bat
tool\local_tool\push.bat --force-with-lease
```

`--force-with-lease` 只会在远程分支仍是你上次看到的状态时覆盖远程，避免误推掉别人刚推上去的提交。

## 失败时怎么处理

- 工作区有未提交改动：先 commit 或 stash，再重新同步。
- 当前是 detached HEAD：先 `git switch` 到目标分支。
- rebase 冲突：按提示改文件，然后执行 `git add <files>` 和 `git rebase --continue`。不想继续就执行 `git rebase --abort`。
- 拉取或推送连续失败：先确认能访问 `https://github.com/445453473/deepseek-harness.git`，再重跑脚本。

## 使用注意

- 在仓库根目录执行上述命令。
- 同步前不要留未提交改动。
- 这个浅克隆不要直接 `git fetch origin` 去拉全部远程分支，否则容易又慢又容易中断。
- 这些脚本不会自动提交，也不会在未加 `--force-with-lease` 时强制推送。
