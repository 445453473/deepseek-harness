// 注册 workflow 工具。脚本路径和参数由调用方传入，引擎在 ./engine.mjs。
// agent(prompt, opts) 通过 ctx.session 创建子会话并取回结果。
import fs from "node:fs";
import path from "node:path";
import { runWorkflow } from "./engine.mjs";

function messageText(messages) {
  let last = "";
  for (const message of Array.isArray(messages) ? messages : []) {
    const parts = message?.parts || message?.content || [];
    const role = message?.role || message?.info?.role;
    let buffer = "";
    if (Array.isArray(parts)) {
      for (const part of parts) {
        if (part && part.type === "text" && typeof part.text === "string") buffer += part.text;
        else if (part && typeof part.text === "string") buffer += part.text;
      }
    }
    if ((role === "assistant" || role === undefined) && buffer.trim()) last = buffer;
  }
  return last;
}

function makeDispatch(ctx) {
  return async (prompt, opts = {}) => {
    const label = String(opts.label || "workflow-agent").slice(0, 120);
    const retries = Math.max(0, Math.min(3, Number(opts.retries) || 0));
    const attempt = async () => {
      const created = await ctx.session.create({ title: label });
      const sessionID = created?.id || created?.sessionID || created?.session?.id || created?.info?.id;
      if (!sessionID) throw new Error("workflow: session.create 未返回 id");
      try {
        if (opts.agentType && ctx.session.switchAgent) {
          await ctx.session.switchAgent({ sessionID, agent: String(opts.agentType) }).catch(() => {});
        }
        if (opts.model && typeof opts.model === "string" && opts.model.includes("/") && ctx.session.switchModel) {
          const [providerID, id] = opts.model.split("/");
          await ctx.session.switchModel({ sessionID, model: { providerID, id } }).catch(() => {});
        }
        await ctx.session.prompt({ sessionID, text: String(prompt == null ? "" : prompt) });
        await ctx.session.wait({ sessionID });
        const messages = await ctx.session.context({ sessionID });
        const text = messageText(messages);
        if (!text.trim()) throw new Error("workflow: 子会话未返回文本");
        return text;
      } finally {
        try { await ctx.session.remove?.({ sessionID }); } catch { /* 保留会话失败不影响结果 */ }
      }
    };
    let lastError;
    for (let i = 0; i <= retries; i += 1) {
      try { return await attempt(); } catch (error) { lastError = error; }
    }
    throw lastError || new Error("workflow: agent 失败");
  };
}

const WORKFLOW_INPUT = {
  type: "object",
  properties: {
    script: { type: "string", description: "Inline workflow JS source (export const meta + DSL + return)." },
    scriptPath: { type: "string", description: "Path to a workflow .js file. The caller supplies the path; this tool does not choose a script." },
    args: { type: "object", description: "Arguments exposed to the script as `args`." },
    background: { type: "boolean", description: "Accepted for compatibility; runs foreground and returns the result." },
    concurrency: { type: "integer", description: "Max concurrent agents (1-16)." },
  },
  additionalProperties: false,
};

export default {
  id: "xflow.workflow",
  async setup(ctx) {
    const root = ctx?.location?.directory || process.cwd();
    if (!ctx?.tool?.transform) return () => {};
    const dispatch = makeDispatch(ctx);
    await ctx.tool.transform((editor) => {
      editor.add({
        name: "workflow",
        description:
          "Run a JavaScript workflow that dispatches sub-agents. Provide `script` or `scriptPath` (caller chooses the file) plus `args`. DSL globals: agent/parallel/pipeline/sequence/race/fallback/phase/log/setConcurrency/check/sleep/args. Returns the script's returned value as JSON.",
        input: WORKFLOW_INPUT,
        async execute(input, context) {
          let script = input.script;
          if (!script && input.scriptPath) {
            const file = path.isAbsolute(input.scriptPath) ? input.scriptPath : path.resolve(root, input.scriptPath);
            script = fs.readFileSync(file, "utf8");
          }
          if (!script) return { content: "workflow: 缺少 script 或 scriptPath" };
          try {
            const result = await runWorkflow({
              script,
              args: input.args || {},
              concurrency: Number(input.concurrency) || 8,
              dispatch,
              onLog: (message) => { try { context?.progress?.({ status: String(message).slice(0, 200) }); } catch { /* ignore */ } },
            });
            return { content: typeof result === "string" ? result : JSON.stringify(result) };
          } catch (error) {
            return { content: "workflow failed: " + String(error && error.message ? error.message : error) };
          }
        },
      });
    });
    return () => {};
  },
};
