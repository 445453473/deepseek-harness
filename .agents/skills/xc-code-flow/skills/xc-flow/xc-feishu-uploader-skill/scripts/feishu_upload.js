#!/usr/bin/env node
// feishu_upload.js — Upload a local markdown file to Feishu as a docx document.
//
// Usage:
//   node feishu_upload.js --file <path/to/file.md> --name <DocumentTitle>
//
// Requirements:
//   - Windows or macOS
//     Windows: reads AES key from Windows Credential Manager via PowerShell
//     macOS:   reads AES key from macOS Keychain via `security` CLI
//   - lark-mcp previously authenticated via: npx @larksuiteoapi/lark-mcp mcp
//   - Node.js >= 16

"use strict";

const fs = require("fs");
const path = require("path");
const os = require("os");
const crypto = require("crypto");
const { Readable } = require("stream");
const { execSync, spawnSync } = require("child_process");

const PLATFORM = os.platform(); // 'win32' | 'darwin' | 'linux'

// ─── CLI Argument Parsing ─────────────────────────────────────────────────────

function parseArgs() {
  const args = process.argv.slice(2);
  const result = { file: null, name: null };
  for (let i = 0; i < args.length; i++) {
    if (args[i] === "--file" && args[i + 1]) result.file = args[++i];
    else if (args[i] === "--name" && args[i + 1]) result.name = args[++i];
  }
  if (!result.file) fatal("Missing --file argument");
  if (!result.name) {
    result.name = path
      .basename(result.file, path.extname(result.file))
      .slice(0, 27);
  } else if (result.name.length > 27) {
    result.name = result.name.slice(0, 27);
    console.warn(`[warn] --name truncated to 27 chars: "${result.name}"`);
  }
  return result;
}

function fatal(msg) {
  console.error("[error]", msg);
  process.exit(1);
}

// ─── Locate lark-mcp Node SDK ─────────────────────────────────────────────────

function findLarkNodeSdk() {
  const npmCache = execSync("npm config get cache", {
    encoding: "utf8",
  }).trim();
  const npxDir = path.join(npmCache, "_npx");
  if (!fs.existsSync(npxDir)) {
    fatal(
      `npx cache not found at ${npxDir}.\nFix: Run "npx @larksuiteoapi/lark-mcp mcp" once to install and authenticate.`
    );
  }
  for (const hash of fs.readdirSync(npxDir)) {
    const candidate = path.join(
      npxDir,
      hash,
      "node_modules",
      "@larksuiteoapi",
      "node-sdk",
      "lib",
      "index.js"
    );
    if (fs.existsSync(candidate)) {
      return require(candidate);
    }
  }
  fatal(
    'Could not find @larksuiteoapi/node-sdk in npx cache.\nFix: Run "npx @larksuiteoapi/lark-mcp mcp" once to install it.'
  );
}

// ─── Token Retrieval ──────────────────────────────────────────────────────────

/**
 * Windows: reads AES key bytes from Windows Credential Manager via PowerShell P/Invoke.
 * keytar on Windows stores the password as raw UTF-16 LE bytes; this script
 * reads them, converts to their ASCII hex representation, then decodes to the
 * actual key hex string.
 */
function getAesKeyHexWindows() {
  const psScript = [
    'Add-Type @"',
    "using System; using System.Runtime.InteropServices; using System.Text;",
    "public class CredMgr {",
    '    [DllImport("advapi32.dll",SetLastError=true,CharSet=CharSet.Unicode)]',
    "    public static extern bool CredRead(string t,int y,int r,out IntPtr p);",
    '    [DllImport("advapi32.dll")] public static extern void CredFree(IntPtr p);',
    "    [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)]",
    "    public struct CR { public int F,T; public string N,C;",
    "        public System.Runtime.InteropServices.ComTypes.FILETIME LW;",
    "        public int BS; public IntPtr B; public int P,AC; public IntPtr A; public string TA,U; }",
    "    public static byte[] Get(string t){ IntPtr p;",
    "        if(!CredRead(t,1,0,out p))return null;",
    "        try{ var c=(CR)Marshal.PtrToStructure(p,typeof(CR));",
    "             if(c.BS>0){var b=new byte[c.BS];Marshal.Copy(c.B,b,0,b.Length);return b;}}",
    "        finally{CredFree(p);} return null; }",
    "}",
    '"@',
    '$b=[CredMgr]::Get("lark-mcp/encryption-key")',
    'if($b){Write-Output(($b|ForEach-Object{$_.ToString("X2")})-join"")}else{Write-Output "NOTFOUND"}',
  ].join("\n");

  const result = spawnSync(
    "powershell",
    ["-NoProfile", "-NonInteractive", "-Command", psScript],
    { encoding: "utf8", timeout: 10000 }
  );
  const output = (result.stdout || "").trim().split("\n").pop().trim();
  if (!output || output === "NOTFOUND") {
    fatal(
      'AES key not found in Windows Credential Manager.\nFix: Re-run "npx @larksuiteoapi/lark-mcp mcp" and authenticate with Feishu.'
    );
  }
  // Each byte pair is the ASCII code of a hex digit → decode to the actual key hex string
  return Buffer.from(
    output.match(/.{2}/g).map((h) => parseInt(h, 16))
  ).toString("ascii");
}

/**
 * macOS: reads AES key from macOS Keychain via the `security` CLI.
 * keytar on macOS stores the password as a plain string, so the output is the
 * key hex string directly — no additional decoding needed.
 */
function getAesKeyHexMac() {
  const result = spawnSync(
    "security",
    ["find-generic-password", "-s", "lark-mcp/encryption-key", "-w"],
    { encoding: "utf8", timeout: 10000 }
  );
  const output = (result.stdout || "").trim();
  if (result.status !== 0 || !output) {
    fatal(
      'AES key not found in macOS Keychain.\n' +
        'Fix: Re-run "npx @larksuiteoapi/lark-mcp mcp" and authenticate with Feishu.\n' +
        `security error: ${(result.stderr || "").slice(0, 300)}`
    );
  }
  return output;
}

function getAesKeyHex() {
  if (PLATFORM === "win32") return getAesKeyHexWindows();
  if (PLATFORM === "darwin") return getAesKeyHexMac();
  fatal(`Unsupported platform: "${PLATFORM}". Only Windows and macOS are supported.`);
}

/**
 * Returns the platform-appropriate path to lark-mcp's storage.json.
 * lark-mcp uses electron-store which follows OS conventions:
 *   Windows : %LOCALAPPDATA%\lark-mcp-nodejs\Data\storage.json
 *   macOS   : ~/Library/Application Support/lark-mcp-nodejs/Data/storage.json
 */
function getStoragePath() {
  if (PLATFORM === "win32") {
    return path.join(os.homedir(), "AppData", "Local", "lark-mcp-nodejs", "Data", "storage.json");
  }
  if (PLATFORM === "darwin") {
    return path.join(os.homedir(), "Library", "Application Support", "lark-mcp-nodejs", "Data", "storage.json");
  }
  fatal(`Unsupported platform: "${PLATFORM}". Only Windows and macOS are supported.`);
}

function getUserAccessToken() {
  const storagePath = getStoragePath();
  if (!fs.existsSync(storagePath)) {
    fatal(
      `lark-mcp storage not found: ${storagePath}\nFix: Run "npx @larksuiteoapi/lark-mcp mcp" and authenticate with Feishu.`
    );
  }

  const aesKeyHex = getAesKeyHex();
  const encrypted = fs.readFileSync(storagePath, "utf8").trim();
  const colonIdx = encrypted.indexOf(":");
  if (colonIdx === -1) fatal("Invalid storage.json format.");

  const iv = Buffer.from(encrypted.slice(0, colonIdx), "hex");
  const encData = encrypted.slice(colonIdx + 1);
  const key = Buffer.from(aesKeyHex, "hex");

  let decrypted;
  try {
    const decipher = crypto.createDecipheriv("aes-256-cbc", key, iv);
    decrypted =
      decipher.update(encData, "hex", "utf8") + decipher.final("utf8");
  } catch (e) {
    fatal(
      `Token decryption failed: ${e.message}\nFix: Re-authenticate via "npx @larksuiteoapi/lark-mcp mcp".`
    );
  }

  const data = JSON.parse(decrypted);
  const entries = Object.values(data.tokens || {});
  if (entries.length === 0) {
    fatal(
      'No tokens found in lark-mcp storage.\nFix: Authenticate via "npx @larksuiteoapi/lark-mcp mcp".'
    );
  }

  const now = Date.now() / 1000;
  const valid = entries.filter((t) => (t.expiresAt || 0) > now);
  if (valid.length === 0) {
    fatal(
      'lark-mcp OAuth token has expired.\nFix: Re-authenticate via "npx @larksuiteoapi/lark-mcp mcp".'
    );
  }
  return valid.sort((a, b) => (b.expiresAt || 0) - (a.expiresAt || 0))[0].token;
}

// ─── App Credentials ──────────────────────────────────────────────────────────

function envFirst(...names) {
  for (const name of names) {
    const value = process.env[name];
    if (value && String(value).trim()) return String(value).trim();
  }
  return "";
}

function getAppCredentials() {
  const envAppId = envFirst("FEISHU_APP_ID", "LARK_APP_ID");
  const envAppSecret = envFirst("FEISHU_APP_SECRET", "LARK_APP_SECRET");
  if (envAppId && envAppSecret) return { appId: envAppId, appSecret: envAppSecret };

  const mcpJsonPath = path.join(process.cwd(), "opencode.json");
  if (fs.existsSync(mcpJsonPath)) {
    try {
      const mcpJson = JSON.parse(fs.readFileSync(mcpJsonPath, "utf8"));
      const larkArgs = mcpJson?.mcp?.["lark-feishu"]?.command || [];
      const aIdx = larkArgs.indexOf("-a");
      const sIdx = larkArgs.indexOf("-s");
      const appId = aIdx !== -1 ? larkArgs[aIdx + 1] : null;
      const appSecret = sIdx !== -1 ? larkArgs[sIdx + 1] : null;
      if (appId && appSecret) return { appId, appSecret };
    } catch (_) {
      /* ignore */
    }
  }
  fatal(
    "Missing Feishu app credentials. Set FEISHU_APP_ID and FEISHU_APP_SECRET, or configure opencode.json mcp.lark-feishu."
  );
}

// ─── Feishu Upload Flow ───────────────────────────────────────────────────────

async function uploadFile(client, lark, userToken, markdownContent) {
  console.log("[1/3] Uploading to Feishu Drive...");
  const resp = await client.drive.media.uploadAll(
    {
      data: {
        file_name: "docx.md",
        parent_type: "ccm_import_open",
        parent_node: "/",
        size: Buffer.byteLength(markdownContent),
        file: Readable.from(markdownContent),
        extra: JSON.stringify({ obj_type: "docx", file_extension: "md" }),
      },
    },
    lark.withUserAccessToken(userToken)
  );
  if (!resp?.file_token) {
    fatal(`Upload failed — no file_token. Response: ${JSON.stringify(resp)}`);
  }
  console.log(`    file_token: ${resp.file_token}`);
  return resp.file_token;
}

async function createImportTask(client, lark, userToken, fileToken, docName) {
  console.log("[2/3] Creating import task...");
  const resp = await client.drive.importTask.create(
    {
      data: {
        file_extension: "md",
        file_name: docName,
        file_token: fileToken,
        type: "docx",
        point: { mount_type: 1, mount_key: "" },
      },
    },
    lark.withUserAccessToken(userToken)
  );
  const ticket = resp.data?.ticket;
  if (!ticket)
    fatal(
      `Import task creation failed. Response: ${JSON.stringify(resp.data)}`
    );
  console.log(`    ticket: ${ticket}`);
  return ticket;
}

async function pollImportTask(
  client,
  lark,
  userToken,
  ticket,
  maxPolls = 30,
  intervalMs = 2000
) {
  console.log("[3/3] Waiting for import...");
  for (let i = 0; i < maxPolls; i++) {
    await new Promise((r) => setTimeout(r, intervalMs));
    const resp = await client.drive.importTask.get(
      { path: { ticket } },
      lark.withUserAccessToken(userToken)
    );
    const result = resp.data?.result || {};
    const status = result.job_status;
    process.stdout.write(
      `    poll ${String(i + 1).padStart(2)}: status=${status}   \r`
    );

    if (status === 0) {
      process.stdout.write("\n");
      return { url: result.url, token: result.token };
    }
    if (status === 3) {
      process.stdout.write("\n");
      fatal(
        `Import failed (status=3). job_error_msg: "${
          result.job_error_msg || "(empty)"
        }"`
      );
    }
    // status=1 (pending) or status=2 (processing): keep polling
  }
  process.stdout.write("\n");
  fatal(
    `Timed out after ${maxPolls} polls (${
      (maxPolls * intervalMs) / 1000
    }s). Check Feishu Drive manually.`
  );
}

// ─── File Reading ─────────────────────────────────────────────────────────────

/**
 * Read file content robustly with platform-specific handling.
 *
 * macOS / Linux:
 *   Node.js handles Unicode (incl. Chinese) file paths natively — direct read.
 *
 * Windows:
 *   PowerShell may receive Chinese filenames in GBK encoding, corrupting
 *   non-ASCII chars in process.argv.  Strategy:
 *     1. Try direct Node.js read (works for ASCII paths or correctly decoded Unicode).
 *     2. Fallback: pass path as hex to PowerShell, decode via .NET ReadAllText,
 *        then write to an ASCII-named temp file so the upload pipeline is clean.
 *
 * Returns { content: string, tempFile: string|null }
 * Caller must delete tempFile (if non-null) after upload.
 */
function readFileRobust(filePath) {
  // Direct read — works on macOS/Linux always, and on Windows for ASCII paths
  try {
    if (fs.existsSync(filePath)) {
      return { content: fs.readFileSync(filePath, "utf8"), tempFile: null };
    }
  } catch (_) {
    /* fall through to Windows PowerShell fallback */
  }

  if (PLATFORM !== "win32") {
    fatal(
      `Cannot read file: "${filePath}"\n` +
        `  Ensure the file exists and is readable.`
    );
  }

  // Windows fallback: pass path as hex to PowerShell to bypass GBK re-encoding
  const hexPath = Buffer.from(filePath, "utf8").toString("hex");
  const psScript = [
    `$h="${hexPath}"`,
    '$b=[byte[]]($h -split "(?<=\\G..)" | Where-Object{$_} | ForEach-Object{[Convert]::ToByte($_,16)})',
    "$p=[System.Text.Encoding]::UTF8.GetString($b)",
    'if(-not(Test-Path $p)){Write-Error "NOT_FOUND:$p"; exit 1}',
    "[System.IO.File]::ReadAllText($p,[System.Text.Encoding]::UTF8)",
  ].join("; ");

  const ps = spawnSync(
    "powershell",
    ["-NoProfile", "-NonInteractive", "-Command", psScript],
    { encoding: "utf8", timeout: 15000 }
  );

  if (ps.status !== 0 || !ps.stdout.trim()) {
    fatal(
      `Cannot read file: "${filePath}"\n` +
        `  If the filename contains Chinese characters, ensure the file exists and is UTF-8.\n` +
        `  PowerShell error: ${(ps.stderr || "").slice(0, 300)}`
    );
  }

  // Write to an ASCII temp file so the rest of the pipeline uses a safe path
  const tempFile = path.join(os.tmpdir(), `feishu_upload_${Date.now()}.md`);
  fs.writeFileSync(tempFile, ps.stdout, "utf8");
  console.log(`    [note] Chinese path → temp file: ${tempFile}`);
  return { content: ps.stdout, tempFile };
}

// ─── Main ─────────────────────────────────────────────────────────────────────

async function main() {
  const { file, name } = parseArgs();

  const { content, tempFile } = readFileRobust(file);
  const sizeKB = (Buffer.byteLength(content) / 1024).toFixed(1);
  console.log(`\nUploading: "${file}" (${sizeKB} KB) → Feishu docx "${name}"`);
  console.log("─".repeat(60));

  try {
    // 1. Get user token
    process.stdout.write("Getting user token from lark-mcp cache... ");
    const userToken = getUserAccessToken();
    console.log(`OK (${userToken.slice(0, 12)}...)`);

    // 2. Load SDK
    process.stdout.write("Loading @larksuiteoapi/node-sdk... ");
    const lark = findLarkNodeSdk();
    console.log("OK");

    // 3. Create client
    const { appId, appSecret } = getAppCredentials();
    const client = new lark.Client({
      appId,
      appSecret,
      disableTokenCache: false,
    });
    console.log("");

    // 4. Upload → Import → Poll
    const fileToken = await uploadFile(client, lark, userToken, content);
    const ticket = await createImportTask(
      client,
      lark,
      userToken,
      fileToken,
      name
    );
    const { url, token: docToken } = await pollImportTask(
      client,
      lark,
      userToken,
      ticket
    );

    console.log("\n" + "─".repeat(60));
    console.log("SUCCESS");
    console.log(`URL:   ${url}`);
    console.log(`Token: ${docToken}`);
  } finally {
    // Clean up temp file (if created for Chinese path handling)
    if (tempFile && fs.existsSync(tempFile)) {
      fs.unlinkSync(tempFile);
    }
  }
}

main().catch((err) => {
  console.error("\n[fatal]", err.message || String(err));
  if (err.response?.data)
    console.error("API:", JSON.stringify(err.response.data));
  process.exit(1);
});
