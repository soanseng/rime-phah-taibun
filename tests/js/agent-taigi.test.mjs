// agent 工具（agent/taigi-check）：檢查結果對得著原文位置、Markdown 程式碼毋誤報、
// 修正套用正確、單獨安裝時對網站鏡像（ETag 304）、MCP stdio 協定。
import { test, before } from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createServer } from "node:http";
import { mkdtempSync, readFileSync, statSync, existsSync } from "node:fs";
import { join, normalize } from "node:path";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";
import {
  load, check, applyFixes, maskMarkdown, toRoman, toHan,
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
    assert.deepEqual(list.result.tools.map((t) => t.name), ["taigi_check", "taigi_convert"]);
    const call = await rpc("tools/call", { name: "taigi_check", arguments: { text: "你不會", apply_fixes: true } });
    assert.equal(JSON.parse(call.result.content[0].text).fixed_text, "你毋會");
    const bad = await rpc("tools/call", { name: "taigi_convert", arguments: { text: "x", to: "zh" } });
    assert.equal(bad.result.isError, true);
    const unknown = await rpc("nope", {});
    assert.equal(unknown.error.code, -32601);
  } finally {
    proc.kill();
  }
});
