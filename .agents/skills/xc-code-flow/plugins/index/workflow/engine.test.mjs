// 引擎只验证 DSL。脚本正文由测试传入，不读取某个技能文件。
import { runWorkflow } from "./engine.mjs";

const dispatch = async (prompt, opts) => "done:" + String(prompt) + (opts && opts.label ? "@" + opts.label : "");

let failures = 0;
const assert = (cond, msg) => { if (!cond) { failures += 1; console.error("ASSERT FAIL:", msg); } };

try {
  const result = await runWorkflow({
    script: `return await parallel([
      () => agent("a", { label: "A" }),
      () => agent("b", { label: "B" }),
    ]);`,
    dispatch,
  });
  assert(JSON.stringify(result) === JSON.stringify(["done:a@A", "done:b@B"]), "parallel agent");
} catch (error) {
  failures += 1; console.error("parallel THREW:", error && error.message);
}

try {
  const logs = [];
  const result = await runWorkflow({
    script: `log(args.note); phase(args.phase); check(args.ok, "nope"); return await sequence([() => agent("one"), () => agent("two")]);`,
    args: { note: "n", phase: "p", ok: true },
    concurrency: 2,
    dispatch,
    onLog: (message) => logs.push(message),
  });
  assert(JSON.stringify(result) === JSON.stringify(["done:one", "done:two"]), "sequence agent");
  assert(JSON.stringify(logs) === JSON.stringify(["n", "phase p"]), "log and phase");
} catch (error) {
  failures += 1; console.error("sequence THREW:", error && error.message);
}

try {
  await runWorkflow({ script: `check(false, "bad");`, dispatch });
  failures += 1; console.error("ASSERT FAIL: check 应抛错");
} catch (error) {
  assert(String(error && error.message).includes("bad"), "check message");
}

console.log(failures === 0 ? "ALL PASS" : ("FAILURES=" + failures));
process.exit(failures === 0 ? 0 : 1);
