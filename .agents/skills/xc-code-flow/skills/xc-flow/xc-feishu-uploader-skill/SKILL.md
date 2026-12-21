---
name: xc-feishu-uploader-skill
description: Upload a local markdown file to Feishu (Lark) as a new docx document. Reads the OAuth user token from the lark-mcp local cache (Windows or macOS), uploads via Feishu Drive API, creates an import task, and returns the Feishu document URL. Automatically re-authenticates when the token is expired. Use when (1) User says "上传到飞书", "上传飞书", "发布飞书", "生成飞书文档" (2) After xc-game-tech-doc, xc-activity-tech-plan, or any other skill generates a local .md file and needs to share it via Feishu link.
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# Feishu Uploader

Upload a local `.md` file to Feishu as a new `docx` document using the `lark-mcp` OAuth user token already cached on the developer's machine.

> For **reading** an existing Feishu document (including embedded tables), use `xc-feishu-reader-skill` instead.

## When to Use

- User says "上传到飞书" / "上传飞书" / "发布飞书" / "生成飞书文档"
- After generating a local markdown document that needs to be shared via a Feishu link

## Input

| Parameter | Description                        | Example                     |
| --------- | ---------------------------------- | --------------------------- |
| `--file`  | Local path to the `.md` file       | `docs/首充礼包_技术方案.md` |
| `--name`  | Feishu document title (≤ 27 chars) | `首充礼包_技术方案`         |

## Output

```
SUCCESS
URL:   https://xxx.feishu.cn/docx/XXXXX
Token: XXXXX
```

Return this URL to the user.

## Workflow

### Step 1: Run the Upload Script

**If the file path and `--name` are ASCII** (recommended):

```bash
node "skills/xc-flow/xc-feishu-uploader-skill/scripts/feishu_upload.js" \
  --file "docs/your_file.md" \
  --name "DocTitle"
```

**If the file path or `--name` contains Chinese characters**, the Cursor Shell tool's GBK encoding will corrupt them. Use the Write tool to create a wrapper script instead:

First, generate a unique timestamp suffix to avoid filename conflicts:

```bash
TS=$(date +%Y%m%d_%H%M%S)
```

```javascript
// docs/_upload_<TS>.js  (write with Write tool, delete after use)
process.argv = [
  process.argv[0],
  process.argv[1],
  "--file",
  "docs/_upload_<TS>.md", // unique ASCII path for temp copy
  "--name",
  "\u6587\u6863\u6807\u9898", // Chinese title as Unicode escapes
];
require("../skills/xc-flow/xc-feishu-uploader-skill/scripts/feishu_upload.js");
```

Steps for Chinese filenames:

1. Generate `TS` timestamp (e.g. `20260302_143052`)
2. Use Write tool to copy content into `docs/_upload_<TS>.md`
3. Use Write tool to create `docs/_upload_<TS>.js` with the wrapper above (title as `\uXXXX` escapes)
4. Run: `node docs/_upload_<TS>.js`
5. Delete only the two temp files (`_upload_<TS>.md` and `_upload_<TS>.js`) after upload
6. **Keep the original markdown file — do NOT delete it**

The script automatically:

1. Checks OAuth token validity; if expired → **auto re-authenticates** (see below)
2. Locates `@larksuiteoapi/node-sdk` from the `lark-mcp` npx cache
3. Uploads the file via `drive.media.uploadAll` (`parent_type: ccm_import_open`)
4. Creates a Feishu import task (`type: docx`)
5. Polls until `job_status === 0` (success) and prints the document URL

### Step 2: Return URL to User

The script prints:

```
SUCCESS
URL:   https://xxx.feishu.cn/docx/XXXXX
Token: XXXXX
```

Return this URL to the user.

## Token Expiry — Auto Re-authentication

**重要：检测到 OAuth 过期时，仅通过本脚本的 login 流程重新授权，不要改用 Feishu MCP 接口上传文档。**

When the OAuth token is expired (detected from missing/expired storage or Feishu API code 99991663), the script **directly** runs the login command — it does **not** use Feishu MCP to upload the document. Re-auth is always via CLI login:

When the script detects that the OAuth token is **expired or missing**, it automatically handles it without any manual command:

```
[auth] Token expired — running lark-mcp login...
[auth] App ID: <FEISHU_APP_ID>
  → browser opens → complete Feishu OAuth flow
[auth] Login completed, continuing...
  → upload proceeds automatically
```

**What happens internally:**

1. Script detects `expiresAt < now` in local `storage.json`
2. Runs: `npx -y @larksuiteoapi/lark-mcp login -a $FEISHU_APP_ID -s $FEISHU_APP_SECRET`
3. A browser window opens — user completes Feishu OAuth (scan QR code or log in)
4. Script retries `getUserAccessToken()` once more and continues

The App ID/Secret are read from `FEISHU_APP_ID` / `FEISHU_APP_SECRET` (or `LARK_APP_ID` / `LARK_APP_SECRET`) first, then from `opencode.json` (`lark-feishu` server args).

> **Timeout**: The login step waits up to **3 minutes** for the browser OAuth to complete.

If the script reports **login failed or timed out**, it prints the exact command to run. **Agent must not fallback to Feishu MCP.** Instead: run the printed command (or ask the user to complete the browser auth), then re-run the upload script.

## Error Handling

| Error                                | Cause                                  | Fix                                                                                                                                                                                                                |
| ------------------------------------ | -------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `lark-mcp login failed or timed out` | OAuth not completed in 3 min           | **Do not use Feishu MCP.** 脚本会打印完整 login 命令；手动执行该命令，在浏览器完成授权后重新运行上传脚本。命令：`npx -y @larksuiteoapi/lark-mcp login -a $FEISHU_APP_ID -s $FEISHU_APP_SECRET` |
| `Token still expired after login`    | Login incomplete                       | 同上，再次执行上述 login 命令完成授权后重新运行上传脚本                                                                                                                                                            |
| `Token decrypt failed`               | AES key mismatch in Credential Manager | Re-authenticate via `npx @larksuiteoapi/lark-mcp mcp`                                                                                                                                                              |
| `job_status=3`                       | Feishu import API rejected the file    | Check file encoding (UTF-8) and size (< 20MB)                                                                                                                                                                      |
| `lark-mcp not found`                 | npx cache doesn't have lark-mcp        | Run `npx @larksuiteoapi/lark-mcp mcp` once to cache it                                                                                                                                                             |

## Requirements

- Windows **or** macOS
  - **Windows**: reads AES key from Windows Credential Manager via PowerShell
  - **macOS**: reads AES key from macOS Keychain via `security` CLI
- Node.js ≥ 16
- `lark-mcp` previously run via `npx @larksuiteoapi/lark-mcp mcp` (creates token cache)

## Integration with Other Skills

```bash
# After writing docs/xxx.md, upload it:
node "skills/xc-flow/xc-feishu-uploader-skill/scripts/feishu_upload.js" \
  --file "docs/xxx.md" \
  --name "DocTitle"
```
