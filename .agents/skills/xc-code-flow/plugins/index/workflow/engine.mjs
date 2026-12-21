// 执行调用方传入的 workflow 脚本（export const meta + 顶层 return + DSL 全局）。
// dispatch(prompt, opts)->string 由插件提供。引擎不预设脚本路径、阶段名或参数。纯 JS。
// 支持的 DSL：agent / parallel / sequence / pipeline / race / fallback / phase / log /
//             setConcurrency / check / sleep / args（以及被剥离的 export const meta）。

function clamp(n, min, max, fallback) {
  const v = Number(n);
  if (!Number.isFinite(v)) return fallback;
  return Math.max(min, Math.min(max, Math.trunc(v)));
}

function makeSemaphore(limit) {
  let active = 0;
  const queue = [];
  let cap = limit;
  const release = () => {
    active -= 1;
    if (queue.length && active < cap) {
      const next = queue.shift();
      active += 1;
      next();
    }
  };
  const acquire = () => new Promise((resolve) => {
    if (active < cap) { active += 1; resolve(); }
    else queue.push(resolve);
  });
  return {
    set(n) { cap = n; while (queue.length && active < cap) { const next = queue.shift(); active += 1; next(); } },
    run(fn) { return acquire().then(() => Promise.resolve().then(fn).finally(release)); },
  };
}

function stripExports(source) {
  return String(source)
    .replace(/\bexport\s+default\s+/g, "const __default__ = ")
    .replace(/\bexport\s+(?=(const|let|var|function|async|class)\b)/g, "");
}

export async function runWorkflow({ script, args = {}, concurrency = 8, dispatch, onLog = () => {} }) {
  if (typeof script !== "string" || !script.trim()) throw new Error("workflow: 空脚本");
  if (typeof dispatch !== "function") throw new Error("workflow: 缺少 dispatch(agent 分发实现)");

  const startCap = clamp(concurrency, 1, 16, 8);
  const sem = makeSemaphore(startCap);

  const dsl = {
    agent: (prompt, opts) => sem.run(() => dispatch(String(prompt == null ? "" : prompt), opts || {})),
    parallel: async (fns) => Promise.all((Array.isArray(fns) ? fns : []).map((fn) => Promise.resolve().then(() => (typeof fn === "function" ? fn() : fn)))),
    sequence: async (nodes) => {
      const out = [];
      for (const node of Array.isArray(nodes) ? nodes : []) out.push(await (typeof node === "function" ? node() : node));
      return out;
    },
    pipeline: async (items, ...stages) => {
      const out = [];
      for (const item of Array.isArray(items) ? items : []) {
        let value = item;
        for (const stage of stages) value = await (typeof stage === "function" ? stage(value) : stage);
        out.push(value);
      }
      return out;
    },
    race: async (nodes) => Promise.race((Array.isArray(nodes) ? nodes : []).map((node) => Promise.resolve().then(() => (typeof node === "function" ? node() : node)))),
    fallback: async (nodes) => {
      let lastError;
      for (const node of Array.isArray(nodes) ? nodes : []) {
        try { return await (typeof node === "function" ? node() : node); } catch (error) { lastError = error; }
      }
      throw lastError || new Error("workflow: fallback 全部失败");
    },
    phase: (name) => { onLog("phase " + String(name)); },
    log: (message) => { onLog(String(message)); },
    setConcurrency: (n) => { sem.set(clamp(n, 1, 16, startCap)); },
    check: (condition, message) => { if (!condition) throw new Error(message ? String(message) : "workflow: check 失败"); },
    sleep: (ms) => new Promise((resolve) => setTimeout(resolve, Math.max(0, Number(ms) || 0))),
    workflow: async () => { throw new Error("workflow: 兼容引擎暂不支持嵌套 workflow"); },
  };

  const names = Object.keys(dsl);
  // eslint-disable-next-line no-new-func
  const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
  const fn = new AsyncFunction(...names, "args", stripExports(script));
  return await fn(...names.map((name) => dsl[name]), args || {});
}
