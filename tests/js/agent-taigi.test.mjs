// agent 工具（agent/taigi-check）：檢查結果對得著原文位置、Markdown 程式碼毋誤報、
// 修正套用正確、單獨安裝時對網站鏡像（ETag 304）、MCP stdio 協定。
import { test, before } from "node:test";
import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import { createServer } from "node:http";
import { mkdtempSync, readFileSync, statSync, existsSync, writeFileSync } from "node:fs";
import { join, normalize } from "node:path";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";
import {
  load, check, applyFixes, maskMarkdown, toRoman, toHan, bundle, makeQuiz, scoreQuiz,
} from "../../agent/taigi-check/scripts/taigi.mjs";

const repo = fileURLToPath(new URL("../../", import.meta.url));
const docs = join(repo, "docs");
let ctx;
before(async () => { ctx = await load({ root: docs }); });

test("華語寫法有建議，行欄對著原文", () => {
  const text = "第一逝。\n我今天要去學校，你不會嗎？";
  const { issues } = check(ctx, text);
  const today = issues.find((i) => i.text === "今天");
  assert.equal(today.fix, "今仔日");
  assert.deepEqual([today.line, today.col], [2, 2]);
  assert.equal(text.slice(today.start, today.end), "今天");
  assert.ok(issues.some((i) => i.text === "嗎" && i.cat === "grammar"));
});

test("Markdown：程式碼、網址、連結目標毋檢查，正文照檢查", () => {
  const md = "---\ntitle: 不會\n---\n你不會\n\n```\n不會 tsit8\n```\n`tsit8` [看](https://x.tw/不會) <b title=\"不會\">\n";
  const { issues } = check(ctx, md, { markdown: true });
  assert.deepEqual(issues.map((i) => [i.line, i.text]), [[4, "不"]]);
  assert.equal(maskMarkdown(md).length, md.length);
  assert.equal(maskMarkdown(md).split("\n").length, md.split("\n").length);
});

test("社群發文：網址、email、@帳號毋檢查，#hashtag 照檢查", () => {
  const post = "你不會 @soanseng_tw a.b@mail.tw https://t.co/tsit8 #不會";
  const { issues } = check(ctx, post);
  assert.deepEqual(issues.map((i) => i.start), [1, post.indexOf("#不") + 1]);
});

test("寫法：全羅台羅／白話字共漢字段換做羅馬字，句首大寫、佮羅馬字中間補空白", () => {
  const text = "我欲去食飯，你 beh 去無？";
  const fixed = (style) => applyFixes(text, check(ctx, text, { style }).issues, ["style"]).text.normalize("NFC");
  assert.equal(fixed("tl"), "Guá-beh khì tsia̍h-pn̄g，lí beh khì bô？".normalize("NFC"));
  assert.equal(fixed("poj"), "Góa-beh khì chia̍h-pn̄g，lí beh khì bô？".normalize("NFC"));
  // 全羅段內毋閣報用字建議（「要」整段換掉）
  assert.ok(!check(ctx, "你要去", { style: "tl" }).issues.some((i) => i.cat === "hanji"));
  assert.throws(() => check(ctx, "x", { style: "zh" }));
});

test("寫法：漢羅混寫用 LKK 用字，漢字為主用教育部", () => {
  const hanlo = check(ctx, "我欲去", { style: "hanlo" }).issues;
  assert.ok(hanlo.some((i) => i.text === "欲" && i.fix === "beh"));
  assert.ok(!check(ctx, "我欲去").issues.some((i) => i.text === "欲"));
});

test("applyFixes 照分類套用，位置無走精", () => {
  const text = "我今天要去，tsit8 ê";
  const { issues } = check(ctx, text);
  const all = applyFixes(text, issues);
  assert.equal(all.text, "我今仔日欲去，tsi̍t ê");
  const only = applyFixes(text, issues, ["spelling"]);
  assert.equal(only.text, "我今天要去，tsi̍t ê");
  assert.equal(only.applied, 1);
});

test("漢羅⇄羅馬字", () => {
  const r = toRoman(ctx, "食飯");
  assert.equal(r.tl, "Tsia̍h-pn̄g");
  assert.equal(r.poj, "Chia̍h-pn̄g");
  assert.equal(toHan(ctx, "tsia̍h-pn̄g"), "食飯");
});

test("能力小考：仝 seed 仝題目，題目無洩漏答案", () => {
  const a = makeQuiz(ctx, { n: 3, seed: "t" });
  assert.deepEqual(makeQuiz(ctx, { n: 3, seed: "t" }), a);
  assert.deepEqual(a.items.map((i) => i.id), ["h1", "h2", "h3", "r1", "r2", "r3", "c1", "c2", "c3"]);
  assert.ok(a.items.every((i) => !("gold" in i)));
  assert.equal(new Set(a.items.map((i) => i.prompt)).size, 9, "三種題毋通用仝一句");
  assert.notDeepEqual(makeQuiz(ctx, { n: 3, seed: "u" }).items, a.items);
});

test("能力小考改分：教典答案滿分，無調抑是漏答扣分；華語→台語毋評分", () => {
  const { quiz_id: id } = makeQuiz(ctx, { n: 10, seed: "score" });
  const items = scoreQuiz(ctx, id, {}).items;
  const pick = (f) => Object.fromEntries(items.map((i) => [i.id, f(i)]));
  const gold = scoreQuiz(ctx, id, pick((i) => i.gold));
  assert.equal(gold.tasks.han2tl.score, 1);
  assert.equal(gold.tasks.tl2han.score, 1);
  assert.equal(gold.overall, 1);
  assert.deepEqual(gold.advice, []);

  // 華語→台語：規則看袂出語意，無關的台語句嘛無華語痕跡，所以毋通算分、毋通影響總分。
  const unrelated = scoreQuiz(ctx, id, pick((i) => (i.task === "hoa2tai" ? "我欲去食飯。" : i.gold)));
  assert.equal(unrelated.tasks.hoa2tai.scored, false);
  assert.ok(!("score" in unrelated.tasks.hoa2tai));
  assert.equal(unrelated.overall, 1);
  assert.match(unrelated.review, /無自動評分/);
  const echo = scoreQuiz(ctx, id, pick((i) => (i.task === "hoa2tai" ? i.prompt : i.gold)));
  assert.ok(echo.tasks.hoa2tai.traces > gold.tasks.hoa2tai.traces, "照抄華語愛列出華語痕跡提示");
  assert.ok(echo.items.find((i) => i.id === "h1").gold, "逐題愛附參考答案予人判讀");

  const bare = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  const noTone = scoreQuiz(ctx, id, pick((i) => (i.task === "han2tl" ? bare(i.gold) : i.gold)));
  assert.ok(noTone.tasks.han2tl.score < 0.8);
  assert.equal(noTone.tasks.han2tl.toneless, 1);
  assert.ok(noTone.advice.some((a) => a.includes("roman")));

  assert.equal(scoreQuiz(ctx, id, {}).overall, 0);
  assert.throws(() => scoreQuiz(ctx, "bad", {}), /quiz_id/);
});

test("單獨安裝：對網站鏡像到快取，第二擺用 ETag 304", async () => {
  const hits = [];
  const server = createServer((req, res) => {
    const path = decodeURIComponent(new URL(req.url, "http://x").pathname);
    const file = normalize(join(docs, path));
    if (!file.startsWith(docs) || !existsSync(file)) { res.writeHead(404).end(); return; }
    const etag = `"${statSync(file).mtimeMs}"`;
    const hit = req.headers["if-none-match"] === etag ? 304 : 200;
    hits.push([path, hit]);
    if (hit === 304) { res.writeHead(304).end(); return; }
    res.writeHead(200, { etag }).end(readFileSync(file));
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const site = `http://127.0.0.1:${server.address().port}/`;
  const prevCache = process.env.XDG_CACHE_HOME;
  process.env.XDG_CACHE_HOME = mkdtempSync(join(tmpdir(), "taigi-cache-"));
  try {
    const c1 = await load({ root: site });
    assert.ok(check(c1, "你不會").issues.some((i) => i.fix === "毋"));
    assert.ok(hits.some(([p]) => p === "/thak/js/roman.js"), "相對 import 的模組嘛愛抓");
    const first = hits.length;
    await load({ root: site }); // 一工內：免閣請求
    assert.equal(hits.length, first);
    await load({ root: site, refresh: true });
    assert.ok(hits.slice(first).length > 0);
    assert.ok(hits.slice(first).every(([, s]) => s === 304));
  } finally {
    server.close();
    if (prevCache === undefined) delete process.env.XDG_CACHE_HOME;
    else process.env.XDG_CACHE_HOME = prevCache;
  }
});

test("離線包：免網路、免 repo，用包內 site/ 檢查", async () => {
  const out = join(mkdtempSync(join(tmpdir(), "taigi-bundle-")), "taigi-check");
  await bundle(out, docs);
  const env = { ...process.env, XDG_CACHE_HOME: join(out, "no-cache") };
  delete env.TAIGI_ROOT;
  const r = spawnSync(process.execPath, [join(out, "scripts/taigi.mjs"), "check", "--json"], {
    input: "你不會", env, cwd: tmpdir(), encoding: "utf8",
  });
  assert.equal(r.status, 0, r.stderr);
  assert.equal(JSON.parse(r.stdout)[0].fix, "毋");
  assert.ok(!existsSync(join(out, "no-cache")), "離線包毋通去網路抓");
  assert.match(readFileSync(join(out, "LICENSE"), "utf8"), /CC BY-NC-SA/, "愛附逐來源授權（含非商用）");
});

test("離線包：輸出目錄已經存在就拒絕，原有檔案無去動著", async () => {
  const dir = mkdtempSync(join(tmpdir(), "taigi-exist-"));
  writeFileSync(join(dir, "keep.txt"), "keep");
  await assert.rejects(() => bundle(dir, docs), /已經存在/);
  assert.equal(readFileSync(join(dir, "keep.txt"), "utf8"), "keep");
});

test("MCP stdio：initialize、tools/list、tools/call", async () => {
  const proc = spawn(process.execPath, [join(repo, "agent/taigi-check/scripts/mcp.mjs")], {
    env: { ...process.env, TAIGI_ROOT: docs },
  });
  const pending = new Map();
  let buf = "";
  proc.stdout.on("data", (d) => {
    buf += d;
    let nl;
    while ((nl = buf.indexOf("\n")) >= 0) {
      const msg = JSON.parse(buf.slice(0, nl));
      buf = buf.slice(nl + 1);
      pending.get(msg.id)?.(msg);
    }
  });
  let id = 0;
  const rpc = (method, params) => new Promise((res) => {
    id += 1;
    pending.set(id, res);
    proc.stdin.write(`${JSON.stringify({ jsonrpc: "2.0", id, method, params })}\n`);
  });
  try {
    const init = await rpc("initialize", { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "t", version: "0" } });
    assert.equal(init.result.protocolVersion, "2025-06-18");
    proc.stdin.write(`${JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" })}\n`);
    const list = await rpc("tools/list", {});
    assert.deepEqual(list.result.tools.map((t) => t.name),
      ["taigi_check", "taigi_convert", "taigi_quiz", "taigi_quiz_score"]);
    const call = await rpc("tools/call", { name: "taigi_check", arguments: { text: "你不會", apply_fixes: true } });
    assert.equal(JSON.parse(call.result.content[0].text).fixed_text, "你毋會");
    const quiz = JSON.parse((await rpc("tools/call", { name: "taigi_quiz", arguments: { n: 1, seed: "m" } }))
      .result.content[0].text);
    const scored = JSON.parse((await rpc("tools/call", {
      name: "taigi_quiz_score", arguments: { quiz_id: quiz.quiz_id, answers: {} },
    })).result.content[0].text);
    assert.equal(scored.items.length, 3);
    const bad = await rpc("tools/call", { name: "taigi_convert", arguments: { text: "x", to: "zh" } });
    assert.equal(bad.result.isError, true);
    const unknown = await rpc("nope", {});
    assert.equal(unknown.error.code, -32601);
  } finally {
    proc.kill();
  }
});
