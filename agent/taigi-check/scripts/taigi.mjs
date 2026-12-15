#!/usr/bin/env node
// 寫台文 agent 工具：台文寫作檢查／修正／漢羅⇄羅馬字轉換（CLI＋程式庫；MCP 佇 mcp.mjs）。
// 檢查規則佮資料攏用網站「寫作檢查」仝一份（docs/check、docs/thak），毋另外維護：
// - 佇 repo checkout 內底跑 → 直接讀 docs/。
// - 單獨安裝（干焦這个資料夾）→ 對 taigi.anatomind.com 鏡像到快取目錄。
//   彼是 Cloudflare 免費方案的靜態檔（無 Worker、無計費），用 ETag 條件請求，一工上濟檢查一擺。
// 會使用 TAIGI_ROOT 指定（本機 docs 目錄抑是網址）。
import { existsSync, mkdirSync, readFileSync, realpathSync, writeFileSync, statSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { homedir } from "node:os";
import { fileURLToPath, pathToFileURL } from "node:url";

export const SITE = "https://taigi.anatomind.com/";
const MODULES = ["check/check-core.js", "thak/js/dict.js"];
const DATA = {
  dict: "thak/data-public/dict.json",
  hints: "thak/data-public/hints.json",
  iongji: "study/data/iongji.json",
  yongji: "study/data/yongji.json",
  hyphen: "check/data/hyphen-words.json",
  bigrams: "thak/data-public/bigrams.json",
};
const DAY_MS = 24 * 60 * 60 * 1000;

const here = dirname(fileURLToPath(import.meta.url));

function defaultRoot() {
  if (process.env.TAIGI_ROOT) return process.env.TAIGI_ROOT;
  const repoDocs = resolve(here, "../../../docs");
  return existsSync(join(repoDocs, "check/check-core.js")) ? repoDocs : SITE;
}

function cacheDir() {
  const base = process.env.XDG_CACHE_HOME || join(homedir(), ".cache");
  return join(base, "taigi-check");
}

// 網站 → 快取：模組照 import 關係（相對路徑）綴落去，資料檔逐个抓。
// 有快取 ETag 就送 If-None-Match（304 免重載）；網路失敗而且有舊檔 → 用舊檔。
async function mirror(site, dir, refresh) {
  const stamp = join(dir, ".synced");
  if (!refresh && existsSync(stamp) && Date.now() - statSync(stamp).mtimeMs < DAY_MS) return;
  const etagFile = join(dir, ".etags.json");
  const etags = existsSync(etagFile) ? JSON.parse(readFileSync(etagFile, "utf8")) : {};
  const get = async (path) => {
    const file = join(dir, path);
    const has = existsSync(file);
    let res;
    try {
      res = await fetch(new URL(path, site), {
        headers: has && etags[path] ? { "If-None-Match": etags[path] } : {},
      });
    } catch (err) {
      if (has) return readFileSync(file, "utf8");
      throw new Error(`下載 ${path} 失敗：${err.message}`);
    }
    if (res.status === 304) return readFileSync(file, "utf8");
    if (!res.ok) {
      if (has) return readFileSync(file, "utf8");
      throw new Error(`下載 ${path} 失敗：HTTP ${res.status}`);
    }
    const body = await res.text();
    mkdirSync(dirname(file), { recursive: true });
    writeFileSync(file, body);
    const tag = res.headers.get("etag");
    if (tag) etags[path] = tag;
    return body;
  };
  const seen = new Set();
  const walk = async (path) => {
    if (seen.has(path)) return;
    seen.add(path);
    const src = await get(path);
    const deps = [...src.matchAll(/(?:from|import)\s*["'](\.{1,2}\/[^"'?]+)/g)]
      .map((m) => new URL(m[1], new URL(path, "x:/")).pathname.slice(1));
    await Promise.all(deps.map(walk));
  };
  await Promise.all([...MODULES.map(walk), ...Object.values(DATA).map(get)]);
  writeFileSync(etagFile, JSON.stringify(etags));
  writeFileSync(stamp, "");
}

// → ctx：檢查佮轉換需要的模組、詞典佮索引（建一擺約 1 秒，ctx 重複用）。
export async function load({ root = defaultRoot(), refresh = false } = {}) {
  let dir = root;
  if (/^https?:\/\//.test(root)) {
    dir = cacheDir();
    await mirror(root.endsWith("/") ? root : `${root}/`, dir, refresh);
  }
  const mod = (p) => import(pathToFileURL(join(dir, p)).href);
  const [core, dictMod] = await Promise.all(MODULES.map(mod));
  const json = (k) => JSON.parse(readFileSync(join(dir, DATA[k]), "utf8"));
  const dict = json("dict");
  const iongji = json("iongji");
  const yongji = json("yongji");
  return {
    dir,
    core,
    dictMod,
    dict,
    rev: dictMod.buildReverseIndex(dict),
    lm: null,
    bigramsPath: join(dir, DATA.bigrams),
    opts: {
      syllableSet: core.buildSyllableSet(dict),
      multiReadings: core.buildMultiReadings(dict, new Set(json("hyphen").words)),
      altMap: core.buildAltMap(iongji.items),
      lkkMap: core.buildLkkMap(yongji.items),
      charMap: core.buildCharMap(yongji.items),
      wordReadings: core.buildWordReadings(yongji.items),
      recWords: new Set(yongji.items.map((it) => it.word)),
      glossIndex: core.buildGlossIndex(dict),
      dict,
      hints: json("hints"),
    },
  };
}

// Markdown 毋是台文的部分（程式碼、網址、連結目標、HTML 標籤、front matter）
// 換做仝長度空白（換逝保留），偏移量佮行號才會佮原文對齊。
export function maskMarkdown(text) {
  const blank = (s) => s.replace(/[^\n]/g, " ");
  return text
    .replace(/^---\n[\s\S]*?\n---(?=\n|$)/, blank)
    .replace(/^(```|~~~)[^\n]*\n[\s\S]*?(?:\n\1[^\n]*|$)/gm, blank)
    .replace(/`[^`\n]+`/g, blank)
    .replace(/\]\([^)\s]*(?:\s+"[^"]*")?\)/g, (m) => `]${blank(m.slice(1))}`)
    .replace(/<[^>\n]+>/g, blank)
    .replace(/https?:\/\/[^\s)>\]]+/g, blank);
}

const lineCol = (text, offset) => {
  const before = text.slice(0, offset);
  const line = before.split("\n").length;
  return { line, col: offset - before.lastIndexOf("\n") };
};

// text → { issues: [{ line, col, start, end, cat, catName, text, msg, fix? }] }
// mode：moe（教育部推薦用字，預設）｜lkk；target：tl｜poj｜無＝照文中多數；markdown：遮掉非台文部分。
export function check(ctx, text, { mode = "moe", target = null, markdown = false } = {}) {
  const src = String(text ?? "");
  const t = markdown ? maskMarkdown(src) : src;
  const catName = Object.fromEntries(ctx.core.CATS);
  const issues = ctx.core.runChecks(t, {
    ...ctx.opts,
    mode,
    target,
    segments: t.trim() ? ctx.dictMod.segment(t, ctx.dict, ctx.rev) : null,
  });
  return {
    issues: issues.map(({ start, end, cat, msg, fix }) => ({
      ...lineCol(src, start),
      start,
      end,
      cat,
      catName: catName[cat] ?? cat,
      text: src.slice(start, end),
      msg,
      ...(fix != null ? { fix } : {}),
    })),
  };
}

// 套用有 fix 的建議（cats 有指定就干焦遐的分類）。issues 已經無重疊，對尾仔倒轉換。
export function applyFixes(text, issues, cats = null) {
  let out = String(text ?? "");
  const picked = issues
    .filter((i) => i.fix != null && (!cats || cats.includes(i.cat)))
    .sort((a, b) => b.start - a.start);
  for (const i of picked) out = out.slice(0, i.start) + i.fix + out.slice(i.end);
  return { text: out, applied: picked.length };
}

// 漢羅 → { tl, poj }（詞典查無的字用 ⟨⟩ 框起來）。
export function toRoman(ctx, text) {
  return ctx.dictMod.render(ctx.dictMod.segment(String(text ?? ""), ctx.dict, ctx.rev));
}

// 台羅／白話字 → 漢羅（bigram 語言模型解碼；實驗性，同音詞可能揀毋著）。
export function toHan(ctx, text) {
  if (!ctx.lm) ctx.lm = ctx.dictMod.buildLM(JSON.parse(readFileSync(ctx.bigramsPath, "utf8")));
  return ctx.dictMod.decodeTlToHan(String(text ?? ""), ctx.rev, ctx.lm).han
    .replace(/(?<=\p{Script=Han}) +(?=\p{Script=Han})/gu, "");
}

// ---------- CLI ----------

const USAGE = `用法：taigi.mjs <指令> [選項] [檔案｜-]
指令：
  check   檢查台文，列出問題（file:行:欄 [分類] 說明 → 建議）
  fix     套用建議，輸出改好的全文（--write 直接寫回檔案）
  roman   漢羅 → 台羅（TL）佮白話字（POJ）
  han     台羅／白話字 → 漢羅（實驗性）
選項：
  --mode moe|lkk      用字標準（預設 moe＝教育部推薦用字）
  --target tl|poj     羅馬字統一做佗一套（預設照文中多數）
  --md                當做 Markdown（.md 檔自動）：略過程式碼、網址、HTML
  --cats a,b          fix 干焦套用遮的分類（spelling,syllable,hyphen,hanji,calque,hoabun,grammar,legacy）
  --json              check 輸出 JSON
  --write             fix 寫回原檔
  --refresh           重新對網站同步規則佮詞典
無檔案抑是 - ＝讀 stdin。`;

function parseArgs(argv) {
  const a = { _: [] };
  for (let i = 0; i < argv.length; i++) {
    const k = argv[i];
    if (["--mode", "--target", "--cats"].includes(k)) a[k.slice(2)] = argv[++i];
    else if (k.startsWith("--")) a[k.slice(2)] = true;
    else a._.push(k);
  }
  return a;
}

async function main(argv) {
  const a = parseArgs(argv);
  const [cmd, file = "-"] = a._;
  if (!cmd || a.help || !["check", "fix", "roman", "han"].includes(cmd)) {
    console.log(USAGE);
    return cmd && !a.help ? 2 : 0;
  }
  const text = readFileSync(file === "-" ? 0 : file, "utf8");
  const ctx = await load({ refresh: !!a.refresh });
  if (cmd === "roman") {
    const r = toRoman(ctx, text);
    console.log(`TL:  ${r.tl.trimEnd()}\nPOJ: ${r.poj.trimEnd()}`);
    return 0;
  }
  if (cmd === "han") {
    console.log(toHan(ctx, text).trimEnd());
    return 0;
  }
  const opts = { mode: a.mode, target: a.target ?? null, markdown: !!a.md || /\.md$/i.test(file) };
  const { issues } = check(ctx, text, opts);
  if (cmd === "check") {
    if (a.json) console.log(JSON.stringify(issues, null, 2));
    else {
      const name = file === "-" ? "<stdin>" : file;
      for (const i of issues) {
        console.log(`${name}:${i.line}:${i.col} [${i.catName}] ${i.msg}${i.fix != null ? ` → ${i.fix}` : ""}`);
      }
      console.error(`${issues.length} 條建議`);
    }
    return 0;
  }
  const r = applyFixes(text, issues, a.cats ? a.cats.split(",") : null);
  if (a.write && file !== "-") {
    writeFileSync(file, r.text);
    console.error(`${file}：套用 ${r.applied} 條`);
  } else {
    process.stdout.write(r.text);
    console.error(`套用 ${r.applied} 條`);
  }
  return 0;
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main(process.argv.slice(2)).then((code) => { process.exitCode = code; }, (err) => {
    console.error(err.message);
    process.exitCode = 1;
  });
}
