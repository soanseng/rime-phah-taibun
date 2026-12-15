#!/usr/bin/env node
// 寫台文 MCP server（stdio，一逝一个 JSON-RPC 訊息；無外部相依）。
// 工具：taigi_check（檢查，會使順紲套用建議）、taigi_convert（漢羅⇄羅馬字）、
//       taigi_quiz／taigi_quiz_score（台語能力小考：出題、改分）。
// 詞典頭一擺用著才載（約 1–2 秒），了後重複用。
import { createInterface } from "node:readline";
import {
  load, check, applyFixes, toRoman, toHan, makeQuiz, scoreQuiz, STYLES,
} from "./taigi.mjs";

const PROTOCOL = "2025-06-18";
const CATS = ["style", "spelling", "syllable", "hyphen", "hanji", "calque", "hoabun", "grammar", "legacy"];

const TOOLS = [
  {
    name: "taigi_check",
    description:
      "檢查台語文（漢羅、台羅 TL、白話字 POJ）：拼寫、音節、連字符、教育部推薦用字／LKK 用字、華語直譯、華語用字、華語句式。"
      + "回傳每條問題的行、欄、原文、說明佮建議（fix）。apply_fixes=true 時順紲回傳套用建議了後的全文。"
      + "Check Taiwanese Hokkien text and suggest corrections.",
    inputSchema: {
      type: "object",
      properties: {
        text: { type: "string", description: "要檢查的台文" },
        style: {
          type: "string",
          enum: STYLES,
          description: "使用者指定的寫法：hanji＝漢字為主、教育部推薦用字（預設）；hanlo＝漢羅混寫、LKK 用字；"
            + "tl＝全羅台羅；poj＝全羅白話字（全羅會建議漢字改做羅馬字，分類 style）",
        },
        mode: { type: "string", enum: ["moe", "lkk"], description: "單獨指定用字標準，蓋過 style 的預設" },
        target: { type: "string", enum: ["tl", "poj"], description: "單獨指定羅馬字系統；省略＝照文中多數（全羅照 style）" },
        markdown: { type: "boolean", description: "Markdown：略過程式碼、網址、HTML" },
        apply_fixes: { type: "boolean", description: "回傳套用建議了後的全文" },
        cats: { type: "array", items: { type: "string", enum: CATS }, description: "apply_fixes 干焦套用遮的分類" },
      },
      required: ["text"],
    },
  },
  {
    name: "taigi_convert",
    description:
      "台文轉換：to=roman 漢羅→台羅（TL）＋白話字（POJ），查無的字用 ⟨⟩ 框；to=han 台羅／白話字→漢羅（實驗性，同音詞愛檢查）。",
    inputSchema: {
      type: "object",
      properties: {
        text: { type: "string" },
        to: { type: "string", enum: ["roman", "han"] },
      },
      required: ["text", "to"],
    },
  },
  {
    name: "taigi_quiz",
    description:
      "台語能力小考出題（教典例句）：華語→台語漢字、漢字→台羅、台羅→漢字三種題。"
      + "作答愛用模型家己的智識，毋通呼叫 taigi_check／taigi_convert；答了交予 taigi_quiz_score。"
      + "Quiz the agent's own Taiwanese Hokkien ability before relying on it.",
    inputSchema: {
      type: "object",
      properties: {
        n: { type: "integer", minimum: 1, maximum: 50, description: "每種題的題數（預設 5）" },
        seed: { type: "string", description: "固定題目（仝 seed 仝題目，會當佮別个 agent 比）" },
      },
    },
  },
  {
    name: "taigi_quiz_score",
    description: "台語能力小考改分：漢字→台羅、台羅→漢字的分數（0–1）佮總分、逐題教典答案、建議（哪一種工作愛靠工具）。"
      + "華語→台語無評分（review 欄）：共答案佮參考答案列予使用者判斷，毋通講翻譯可信。",
    inputSchema: {
      type: "object",
      properties: {
        quiz_id: { type: "string" },
        answers: { type: "object", additionalProperties: { type: "string" }, description: "{ 題號: 答案 }" },
      },
      required: ["quiz_id", "answers"],
    },
  },
];

let ctxPromise = null;
const ctx = () => (ctxPromise ??= load());

async function callTool(name, args = {}) {
  if (name === "taigi_check") {
    const c = await ctx();
    const { issues } = check(c, args.text, {
      style: args.style ?? "hanji", mode: args.mode, target: args.target, markdown: !!args.markdown,
    });
    const out = { count: issues.length, issues };
    if (args.apply_fixes) {
      const r = applyFixes(args.text, issues, args.cats ?? null);
      out.applied = r.applied;
      out.fixed_text = r.text;
    }
    return out;
  }
  if (name === "taigi_convert") {
    const c = await ctx();
    if (args.to === "roman") return toRoman(c, args.text);
    if (args.to === "han") return { han: toHan(c, args.text) };
    throw new Error(`to 愛是 roman 抑是 han：${args.to}`);
  }
  if (name === "taigi_quiz") return makeQuiz(await ctx(), { n: args.n, seed: args.seed });
  if (name === "taigi_quiz_score") return scoreQuiz(await ctx(), args.quiz_id, args.answers);
  throw new Error(`無這个工具：${name}`);
}

async function handle(msg) {
  const { id, method, params } = msg;
  switch (method) {
    case "initialize":
      return {
        protocolVersion: params?.protocolVersion ?? PROTOCOL,
        capabilities: { tools: {} },
        serverInfo: { name: "taigi-check", version: "0.1.0" },
      };
    case "ping":
      return {};
    case "tools/list":
      return { tools: TOOLS };
    case "tools/call":
      try {
        const result = await callTool(params?.name, params?.arguments);
        return { content: [{ type: "text", text: JSON.stringify(result, null, 2) }] };
      } catch (err) {
        return { content: [{ type: "text", text: String(err?.message ?? err) }], isError: true };
      }
    default:
      if (id === undefined) return undefined; // 通知（notifications/*）免回
      throw Object.assign(new Error(`Method not found: ${method}`), { code: -32601 });
  }
}

const send = (obj) => process.stdout.write(`${JSON.stringify(obj)}\n`);

createInterface({ input: process.stdin }).on("line", async (line) => {
  if (!line.trim()) return;
  let msg;
  try {
    msg = JSON.parse(line);
  } catch {
    send({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "Parse error" } });
    return;
  }
  try {
    const result = await handle(msg);
    if (msg.id !== undefined && result !== undefined) send({ jsonrpc: "2.0", id: msg.id, result });
  } catch (err) {
    send({ jsonrpc: "2.0", id: msg.id ?? null, error: { code: err.code ?? -32603, message: err.message } });
  }
});
