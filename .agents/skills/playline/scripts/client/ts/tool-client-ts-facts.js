#!/usr/bin/env node
/*
 * tool-client-ts-facts.js
 *
 * 用客户端仓库自带的 TypeScript Compiler API 抽取代码事实：
 *   - class / interface / enum / const / function / type alias / namespace
 *   - method / field / decorator / event
 *   - assignment / call / registration / dispatch
 *   - diagnostics（闭世界：不认识的结构显式记录）
 *
 * 用法：
 *   node tool-client-ts-facts.js --client-root <client> --out <facts.json> \
 *     --file assets/42320/script/a.ts --file base_mahjong/b.ts
 *   node tool-client-ts-facts.js --client-root <client> --out <facts.json> \
 *     --files-from <list.txt>
 *
 * 只做语法事实，不做类型检查；类型正确性由 tsc 负责。
 */
"use strict";

const fs = require("fs");
const path = require("path");
const crypto = require("crypto");

function parseArgs(argv) {
  const out = { files: [] };
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === "--client-root") out.clientRoot = argv[++i];
    else if (arg === "--out") out.out = argv[++i];
    else if (arg === "--file") out.files.push(argv[++i]);
    else if (arg === "--files-from") out.filesFrom = argv[++i];
    else if (arg === "--include-diagnostics") out.includeDiagnostics = true;
  }
  return out;
}

function sha256(text) {
  return crypto.createHash("sha256").update(text, "utf8").digest("hex");
}

function main() {
  const args = parseArgs(process.argv.slice(2));
  if (!args.clientRoot || !args.out) {
    console.error("usage: node tool-client-ts-facts.js --client-root <client> --out <facts.json> [--file <rel> ...] [--files-from <list>]");
    process.exit(2);
  }
  const clientRoot = path.resolve(args.clientRoot);
  const tsPath = path.join(clientRoot, "node_modules", "typescript");
  let ts;
  try {
    ts = require(tsPath);
  } catch (err) {
    console.error("TOOL_ERROR typescript_not_found: " + tsPath);
    process.exit(2);
  }

  let files = args.files.slice();
  if (args.filesFrom) {
    const text = fs.readFileSync(path.resolve(args.filesFrom), "utf8");
    for (const line of text.split(/\r?\n/)) {
      const value = line.trim();
      if (value && !value.startsWith("#")) files.push(value);
    }
  }
  files = [...new Set(files)].sort();

  const result = {
    version: 1,
    generator: "tool-client-ts-facts",
    typescript: ts.version,
    files: {},
    diagnostics: [],
  };

  for (const rel of files) {
    const normalized = rel.replace(/\\/g, "/").replace(/^\.\//, "");
    const abs = path.resolve(clientRoot, normalized);
    if (!abs.startsWith(clientRoot + path.sep)) {
      result.diagnostics.push({ code: "path_outside_client", file: normalized, detail: abs });
      continue;
    }
    if (!fs.existsSync(abs)) {
      result.files[normalized] = { missing: true, diagnostics: [{ code: "file_missing", file: normalized }] };
      continue;
    }
    let text;
    try {
      text = fs.readFileSync(abs, "utf8");
    } catch (err) {
      result.files[normalized] = { missing: true, diagnostics: [{ code: "file_read_error", file: normalized, detail: String(err) }] };
      continue;
    }
    try {
      result.files[normalized] = extractFile(ts, normalized, text);
    } catch (err) {
      result.files[normalized] = {
        missing: false,
        diagnostics: [{ code: "parse_error", file: normalized, detail: String(err && err.stack || err) }],
      };
    }
  }

  fs.mkdirSync(path.dirname(path.resolve(args.out)), { recursive: true });
  fs.writeFileSync(path.resolve(args.out), JSON.stringify(result, null, 2) + "\n", "utf8");
  console.log("READ facts=" + path.resolve(args.out));
  console.log("files=" + Object.keys(result.files).length + " diagnostics=" + result.diagnostics.length);
}

function extractFile(ts, rel, text) {
  const sf = ts.createSourceFile(rel, text, ts.ScriptTarget.Latest, true, ts.ScriptKind.TS);
  const facts = {
    file: rel,
    sha256: sha256(text),
    classes: {},
    interfaces: {},
    enums: {},
    consts: {},
    functions: {},
    typeAliases: {},
    namespaces: {},
    assignments: [],
    variables: [],
    calls: [],
    registrations: [],
    dispatches: [],
    diagnostics: [],
  };

  const aliases = new Map();
  collectAliases(sf, aliases);

  function lineOf(node) {
    return sf.getLineAndCharacterOfPosition(node.getStart(sf, false)).line + 1;
  }
  function endLineOf(node) {
    return sf.getLineAndCharacterOfPosition(node.getEnd()).line + 1;
  }
  function textOf(node) {
    return node ? node.getText(sf) : "";
  }
  function nameOf(node) {
    if (!node || !node.name) return "";
    return textOf(node.name).replace(/^['"`]|['"`]$/g, "");
  }
  function hasModifier(node, kind) {
    const mods = ts.canHaveModifiers && ts.canHaveModifiers(node) ? ts.getModifiers(node) : (node.modifiers || []);
    return (mods || []).some((m) => m.kind === kind);
  }
  function isExported(node) {
    return hasModifier(node, ts.SyntaxKind.ExportKeyword);
  }
  function isDefault(node) {
    return hasModifier(node, ts.SyntaxKind.DefaultKeyword);
  }
  function decoratorsOf(node) {
    if (typeof ts.getDecorators === "function" && (!ts.canHaveDecorators || ts.canHaveDecorators(node))) {
      return ts.getDecorators(node) || [];
    }
    return node.decorators || [];
  }
  function decoratorInfo(dec) {
    const expr = dec.expression;
    let name = "";
    let args = [];
    if (ts.isCallExpression(expr)) {
      name = textOf(expr.expression);
      args = expr.arguments.map((a) => textOf(a));
    } else {
      name = textOf(expr);
    }
    const unquoted = args.map((a) => a.replace(/^['"`]|['"`]$/g, "").trim()).filter(Boolean);
    const isListen = /listen/i.test(name);
    return {
      name,
      args,
      events: isListen ? unquoted : [],
      is_listen: isListen,
      line: lineOf(dec),
    };
  }
  function decoratorsFor(node) {
    const out = [];
    for (const dec of decoratorsOf(node)) {
      try {
        out.push(decoratorInfo(dec));
      } catch (err) {
        facts.diagnostics.push({ code: "decorator_parse_error", file: rel, line: lineOf(dec), detail: String(err) });
      }
    }
    return out;
  }
  function bodyHash(body) {
    return body ? sha256(textOf(body)) : "";
  }
  function paramsText(node) {
    return (node.parameters || []).map((p) => textOf(p)).join(", ");
  }
  function typeText(node) {
    return node && node.type ? textOf(node.type) : "";
  }
  function methodName(member) {
    if (ts.isConstructorDeclaration(member)) return "constructor";
    const name = nameOf(member);
    if (!name && member.name && ts.isComputedPropertyName(member.name)) {
      facts.diagnostics.push({ code: "computed_method_name", file: rel, line: lineOf(member), detail: textOf(member.name) });
    }
    return name;
  }
  function addMethod(cls, member, kind) {
    const name = methodName(member);
    if (!name) return;
    const decs = decoratorsFor(member);
    const events = [];
    for (const d of decs) {
      if (d.is_listen) {
        for (const event of d.events) {
          events.push(event);
        }
      }
    }
    cls.methods.push({
      name,
      kind,
      static: hasModifier(member, ts.SyntaxKind.StaticKeyword),
      async: !!(member.modifiers || []).some((m) => m.kind === ts.SyntaxKind.AsyncKeyword),
      getter: kind === "getter",
      setter: kind === "setter",
      optional: !!member.questionToken,
      params: paramsText(member),
      return_type: typeText(member),
      line: lineOf(member),
      end_line: endLineOf(member),
      body_start: member.body ? member.body.getStart(sf, false) : 0,
      body_end: member.body ? member.body.getEnd() : 0,
      body_hash: bodyHash(member.body),
      is_overload: !member.body,
      decorators: decs,
      events,
    });
  }
  function addField(cls, member) {
    const name = nameOf(member);
    if (!name) return;
    cls.fields.push({
      name,
      type: typeText(member),
      optional: !!member.questionToken,
      static: hasModifier(member, ts.SyntaxKind.StaticKeyword),
      readonly: hasModifier(member, ts.SyntaxKind.ReadonlyKeyword),
      private: hasModifier(member, ts.SyntaxKind.PrivateKeyword),
      initializer: member.initializer ? textOf(member.initializer) : "",
      line: lineOf(member),
      end_line: endLineOf(member),
    });
  }
  function enumValue(member, current) {
    if (member.initializer) {
      const raw = textOf(member.initializer);
      const str = raw.match(/^['"`](.*)['"`]$/);
      if (str) return { value: str[1], numeric: null, auto: false };
      const num = Number(raw);
      if (Number.isFinite(num)) return { value: String(num), numeric: num, auto: false };
      return { value: raw, numeric: null, auto: false };
    }
    if (current !== null) return { value: String(current), numeric: current, auto: true };
    return { value: null, numeric: null, auto: true };
  }

  function collectAliases(sf, map) {
    function visit(node) {
      if (ts.isVariableDeclaration(node) && node.initializer && ts.isIdentifier(node.name) && ts.isIdentifier(node.initializer)) {
        map.set(node.name.text, node.initializer.text);
      }
      ts.forEachChild(node, visit);
    }
    visit(sf);
  }

  function lhsInfo(expr) {
    let text = textOf(expr).replace(/\s+/g, "");
    const parts = [];
    let node = expr;
    while (ts.isPropertyAccessExpression(node)) {
      parts.unshift(node.name.text);
      node = node.expression;
    }
    if (ts.isIdentifier(node)) parts.unshift(node.text);
    if (parts.length && aliases.has(parts[0])) {
      parts[0] = aliases.get(parts[0]);
      text = parts.join(".");
    }
    return { text, path: parts };
  }

  function transformOf(rhs) {
    if (!rhs) return "";
    if (ts.isObjectLiteralExpression(rhs)) return "object";
    if (ts.isArrayLiteralExpression(rhs)) return "array";
    if (ts.isConditionalExpression(rhs)) return "conditional";
    if (ts.isCallExpression(rhs)) {
      const callee = textOf(rhs.expression);
      if (/\.map$/.test(callee)) return "map";
      if (/\.slice$/.test(callee)) return "slice";
      if (/\.(push|splice|unshift)$/.test(callee)) return "mutation";
      return "call";
    }
    const raw = textOf(rhs);
    if (raw.includes("...")) return "spread";
    if (raw.includes(".map(")) return "map";
    if (raw.includes(".slice(")) return "slice";
    return "";
  }

  function rhsSources(rhs) {
    const raw = textOf(rhs);
    const out = [];
    const re = /\b(data|msg|body|resp|response|proto)\s*\.\s*([A-Za-z_]\w*)/g;
    let m;
    while ((m = re.exec(raw))) {
      const value = m[1] + "." + m[2];
      if (!out.includes(value)) out.push(value);
    }
    return out;
  }

  function nearestFunction(node) {
    let cur = node.parent;
    while (cur) {
      if (ts.isMethodDeclaration(cur) || ts.isGetAccessor(cur) || ts.isSetAccessor(cur) || ts.isConstructorDeclaration(cur)) {
        const cls = cur.parent && ts.isClassLike(cur.parent) ? nameOf(cur.parent) : "";
        const name = ts.isConstructorDeclaration(cur) ? "constructor" : methodName(cur);
        return cls ? cls + "." + name : name;
      }
      if (ts.isFunctionDeclaration(cur)) return nameOf(cur) || "function";
      if (ts.isArrowFunction(cur) || ts.isFunctionExpression(cur)) {
        const parent = cur.parent;
        if (parent && ts.isPropertyDeclaration(parent)) {
          const cls = parent.parent && ts.isClassLike(parent.parent) ? nameOf(parent.parent) : "";
          return cls ? cls + "." + nameOf(parent) : nameOf(parent);
        }
        return nearestFunction(cur) || "function";
      }
      cur = cur.parent;
    }
    return "";
  }

  function addAssignment(node, op, lhsExpr, rhsExpr, transform) {
    const lhs = lhsInfo(lhsExpr);
    if (!lhs.text) return;
    if (ts.isArrayLiteralExpression(lhsExpr) || ts.isObjectLiteralExpression(lhsExpr)) {
      facts.diagnostics.push({ code: "destructuring_assignment", file: rel, line: lineOf(node), detail: lhs.text });
      return;
    }
    if (ts.isElementAccessExpression(lhsExpr)) {
      facts.diagnostics.push({ code: "dynamic_assignment", file: rel, line: lineOf(node), detail: lhs.text });
    }
    facts.assignments.push({
      lhs: lhs.text,
      lhs_path: lhs.path,
      op,
      rhs: textOf(rhsExpr),
      rhs_sources: rhsSources(rhsExpr),
      transform: transform || transformOf(rhsExpr),
      is_write: true,
      container: nearestFunction(node),
      line: lineOf(node),
      start: node.getStart(sf, false),
      end: node.getEnd(),
    });
  }

  function isTopLevel(node) {
    return !!(node && node.parent && (ts.isSourceFile(node.parent) || ts.isModuleBlock(node.parent)));
  }

  function visit(node) {
    if (ts.isClassDeclaration(node) && isTopLevel(node)) {
      const name = nameOf(node) || (isDefault(node) ? "default" : "");
      if (!name) {
        facts.diagnostics.push({ code: "anonymous_class", file: rel, line: lineOf(node) });
      } else {
        const cls = {
          name,
          exported: isExported(node),
          default: isDefault(node),
          abstract: hasModifier(node, ts.SyntaxKind.AbstractKeyword),
          extends: node.heritageClauses && node.heritageClauses.length
            ? textOf(node.heritageClauses[0].types[0] || node.heritageClauses[0])
            : "",
          implements: [],
          line: lineOf(node),
          end_line: endLineOf(node),
          fields: [],
          methods: [],
        };
        if (node.heritageClauses) {
          for (const clause of node.heritageClauses) {
            if (clause.token === ts.SyntaxKind.ImplementsKeyword) {
              cls.implements = clause.types.map((t) => textOf(t));
            }
          }
        }
        for (const member of node.members) {
          if (ts.isMethodDeclaration(member)) addMethod(cls, member, "method");
          else if (ts.isGetAccessor(member)) addMethod(cls, member, "getter");
          else if (ts.isSetAccessor(member)) addMethod(cls, member, "setter");
          else if (ts.isConstructorDeclaration(member)) addMethod(cls, member, "constructor");
          else if (ts.isPropertyDeclaration(member)) {
            if (member.initializer && (ts.isArrowFunction(member.initializer) || ts.isFunctionExpression(member.initializer))) {
              const name = nameOf(member);
              if (name) {
                const decs = decoratorsFor(member);
                const events = [];
                for (const d of decs) if (d.is_listen) for (const e of d.events) events.push(e);
                cls.methods.push({
                  name,
                  kind: "arrow",
                  static: hasModifier(member, ts.SyntaxKind.StaticKeyword),
                  async: false,
                  getter: false,
                  setter: false,
                  optional: !!member.questionToken,
                  params: paramsText(member.initializer),
                  return_type: typeText(member.initializer),
                  line: lineOf(member),
                  end_line: endLineOf(member),
                  body_start: member.initializer.body ? member.initializer.body.getStart(sf, false) : 0,
                  body_end: member.initializer.body ? member.initializer.body.getEnd() : 0,
                  body_hash: bodyHash(member.initializer.body),
                  is_overload: false,
                  decorators: decs,
                  events,
                });
              }
            } else {
              addField(cls, member);
            }
          } else if (ts.isSemicolonClassElement(member)) {
            // ignore
          } else {
            facts.diagnostics.push({ code: "unmodeled_class_member", file: rel, line: lineOf(member), detail: ts.SyntaxKind[member.kind] });
          }
        }
        facts.classes[name] = cls;
      }
    } else if (ts.isInterfaceDeclaration(node) && isTopLevel(node)) {
      const name = nameOf(node);
      const iface = {
        name,
        exported: isExported(node),
        line: lineOf(node),
        end_line: endLineOf(node),
        extends: [],
        members: [],
      };
      if (node.heritageClauses) {
        for (const clause of node.heritageClauses) {
          if (clause.token === ts.SyntaxKind.ExtendsKeyword) {
            iface.extends = clause.types.map((t) => textOf(t));
          }
        }
      }
      for (const member of node.members) {
        if (ts.isPropertySignature(member)) {
          iface.members.push({
            name: nameOf(member),
            kind: "field",
            type: typeText(member),
            optional: !!member.questionToken,
            readonly: hasModifier(member, ts.SyntaxKind.ReadonlyKeyword),
            line: lineOf(member),
          });
        } else if (ts.isMethodSignature(member)) {
          iface.members.push({
            name: nameOf(member),
            kind: "method",
            params: paramsText(member),
            return_type: typeText(member),
            optional: !!member.questionToken,
            line: lineOf(member),
          });
        } else if (ts.isIndexSignatureDeclaration(member)) {
          iface.members.push({ name: "[index]", kind: "index", type: typeText(member), line: lineOf(member) });
        } else {
          facts.diagnostics.push({ code: "unmodeled_interface_member", file: rel, line: lineOf(member), detail: ts.SyntaxKind[member.kind] });
        }
      }
      facts.interfaces[name] = iface;
    } else if (ts.isEnumDeclaration(node) && isTopLevel(node)) {
      const name = nameOf(node);
      let current = 0;
      const members = [];
      for (const member of node.members) {
        const val = enumValue(member, current);
        current = val.numeric;
        members.push({ name: nameOf(member), value: val.value, auto: val.auto, line: lineOf(member) });
      }
      facts.enums[name] = {
        name,
        exported: isExported(node),
        const: hasModifier(node, ts.SyntaxKind.ConstKeyword),
        line: lineOf(node),
        end_line: endLineOf(node),
        members,
      };
    } else if (ts.isVariableStatement(node) && isTopLevel(node)) {
      const isConst = !!(node.declarationList.flags & ts.NodeFlags.Const);
      for (const decl of node.declarationList.declarations) {
        if (!ts.isIdentifier(decl.name)) {
          facts.diagnostics.push({ code: "destructuring_variable", file: rel, line: lineOf(decl), detail: textOf(decl.name) });
          continue;
        }
        const name = decl.name.text;
        const info = {
          name,
          exported: isExported(node),
          const: isConst,
          type: typeText(decl),
          initializer: decl.initializer ? textOf(decl.initializer) : "",
          line: lineOf(decl),
          end_line: endLineOf(decl),
          members: [],
          values: [],
        };
        if (decl.initializer && ts.isObjectLiteralExpression(decl.initializer)) {
          for (const prop of decl.initializer.properties) {
            if (ts.isPropertyAssignment(prop)) {
              let key = textOf(prop.name).replace(/^['"`]|['"`]$/g, "");
              if (/^\[.*\]$/.test(key)) key = key.slice(1, -1);
              const val = textOf(prop.initializer).replace(/^['"`]|['"`]$/g, "");
              info.members.push(key);
              info.values.push(val);
            } else if (ts.isShorthandPropertyAssignment(prop)) {
              info.members.push(prop.name.text);
            } else if (ts.isSpreadAssignment(prop)) {
              info.members.push("...");
            }
          }
        }
        if (decl.initializer && ts.isArrayLiteralExpression(decl.initializer)) {
          for (const elem of decl.initializer.elements) {
            info.values.push(textOf(elem).replace(/^['"`]|['"`]$/g, ""));
          }
        }
        facts.consts[name] = info;
      }
    } else if (ts.isFunctionDeclaration(node) && isTopLevel(node)) {
      const name = nameOf(node);
      if (name) {
        facts.functions[name] = {
          name,
          exported: isExported(node),
          async: (node.modifiers || []).some((m) => m.kind === ts.SyntaxKind.AsyncKeyword),
          params: paramsText(node),
          return_type: typeText(node),
          line: lineOf(node),
          end_line: endLineOf(node),
          body_hash: bodyHash(node.body),
        };
      }
    } else if (ts.isTypeAliasDeclaration(node) && isTopLevel(node)) {
      const name = nameOf(node);
      if (name) {
        facts.typeAliases[name] = {
          name,
          exported: isExported(node),
          type: typeText(node),
          line: lineOf(node),
          end_line: endLineOf(node),
        };
      }
    } else if (ts.isModuleDeclaration(node) && isTopLevel(node)) {
      const name = nameOf(node);
      if (name) {
        facts.namespaces[name] = {
          name,
          exported: isExported(node),
          line: lineOf(node),
          end_line: endLineOf(node),
        };
      }
    } else if (ts.isBinaryExpression(node)) {
      const op = node.operatorToken.getText(sf);
      if (["=", "+=", "-=", "*=", "/=", "??=", "||=", "&&="].includes(op)) {
        addAssignment(node, op, node.left, node.right, "");
      }
    } else if (ts.isCallExpression(node)) {
      const callee = textOf(node.expression);
      const caller = nearestFunction(node);
      const args = node.arguments.map((a) => textOf(a));
      facts.calls.push({ caller, callee, args, line: lineOf(node) });
      if (/\.(push|splice|unshift)$/.test(callee)) {
        const obj = ts.isPropertyAccessExpression(node.expression) ? node.expression.expression : null;
        if (obj) {
          addAssignment(node, "mutation", obj, node.arguments[0] || node, "mutation");
        }
      }
      if (/dispatch/i.test(callee)) {
        facts.dispatches.push({ caller, callee, args, line: lineOf(node) });
      }
      const regMatch = callee.match(/(addXYCmd|addRecoverCmd|addListener|initOtherXYListen|initRecoverListen)\s*$/);
      if (regMatch) {
        facts.registrations.push({
          kind: regMatch[1],
          call: callee,
          class: caller.split(".")[0] || "",
          method: caller,
          args,
          line: lineOf(node),
        });
      }
      if (callee === "Object.assign" && node.arguments.length >= 2) {
        addAssignment(node, "Object.assign", node.arguments[0], node.arguments[1], "object");
      }
    }
    if (ts.isVariableDeclaration(node) && node.initializer && ts.isIdentifier(node.name)) {
      facts.variables.push({
        name: node.name.text,
        initializer: textOf(node.initializer),
        rhs_sources: rhsSources(node.initializer),
        transform: transformOf(node.initializer),
        container: nearestFunction(node),
        line: lineOf(node),
      });
    }
    ts.forEachChild(node, visit);
  }

  visit(sf);
  return facts;
}

if (require.main === module) {
  main();
}

module.exports = { extractFile };
