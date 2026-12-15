#!/usr/bin/env node
// 寫台文 agent 工具：台文寫作檢查／修正／漢羅⇄羅馬字轉換（CLI＋程式庫；MCP 佇 mcp.mjs）。
// 檢查規則佮資料攏用網站「寫作檢查」仝一份（docs/check、docs/thak），毋另外維護：
// - 佇 repo checkout 內底跑 → 直接讀 docs/。
// - 離線包（`bundle` 指令產生，資料囥佇 site/）→ 讀 site/，免網路（ChatGPT、claude.ai 沙盒用）。
// - 單獨安裝（干焦這个資料夾）→ 對 taigi.anatomind.com 鏡像到快取目錄。
//   彼是 Cloudflare 免費方案的靜態檔（無 Worker、無計費），用 ETag 條件請求，一工上濟檢查一擺。
// 會使用 TAIGI_ROOT 指定（本機 docs 目錄抑是網址）。
import {
  cpSync, existsSync, mkdirSync, readFileSync, realpathSync, writeFileSync, statSync,
} from "node:fs";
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
  for (const dir of [resolve(here, "../site"), resolve(here, "../../../docs")]) {
    if (existsSync(join(dir, "check/check-core.js"))) return dir;
  }
  return SITE;
}

// 需要的檔：模組照 import 關係（相對路徑）綴落去＋資料檔。get(path) → 檔案內容。
async function collect(get) {
  const seen = new Set();
  const walk = async (path) => {
    if (seen.has(path)) return;
    seen.add(path);
    const src = await get(path);
    const deps = [...src.matchAll(/(?:from|import)\s*["'](\.{1,2}\/[^"'?]+)/g)]
      .map((m) => new URL(m[1], new URL(path, "x:/")).pathname.slice(1));
    await Promise.all(deps.map(walk));
  };
  await Promise.all(MODULES.map(walk));
  for (const path of Object.values(DATA)) seen.add(path);
  await Promise.all(Object.values(DATA).map(get));
  return [...seen];
}

// 離線包：skill 資料夾（SKILL.md、scripts/）＋ site/（規則佮詞典）＋ LICENSE（逐來源授權，含非商用），
// 另外免網路就會使用。輸出目錄愛是新的：已經有的毋蓋、毋刪。
export async function bundle(outDir, root = defaultRoot()) {
  if (/^https?:\/\//.test(root)) throw new Error("bundle 愛佇 repo 內底跑（讀本機 docs/）");
  if (existsSync(outDir)) throw new Error(`輸出目錄已經存在，請指定新的目錄：${outDir}`);
  const skillDir = resolve(here, "..");
  for (const f of ["SKILL.md", "scripts/taigi.mjs", "scripts/mcp.mjs"]) {
    cpSync(join(skillDir, f), join(outDir, f));
  }
  cpSync(resolve(root, "../LICENSE"), join(outDir, "LICENSE"));
  const files = await collect(async (path) => readFileSync(join(root, path), "utf8"));
  for (const f of files) cpSync(join(root, f), join(outDir, "site", f));
  return files.length;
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
  await collect(get);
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
  const [core, dictMod, roman] = await Promise.all([...MODULES, "thak/js/roman.js"].map(mod));
  const json = (k) => JSON.parse(readFileSync(join(dir, DATA[k]), "utf8"));
  const dict = json("dict");
  const iongji = json("iongji");
  const yongji = json("yongji");
  return {
    dir,
    core,
    dictMod,
    roman,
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

// 毋是台文的部分換做仝長度空白（換逝保留），偏移量佮行號才會佮原文對齊。
const blank = (s) => s.replace(/[^\n]/g, " ");

// 任何文本：網址、email、@帳號（社群發文常見）。
export function maskPlain(text) {
  return text
    .replace(/https?:\/\/[^\s)>\]]+/g, blank)
    .replace(/[\w.+-]+@[\w-]+(?:\.[\w-]+)+/g, blank)
    .replace(/(?<![\w@])@[\w.]+/g, blank);
}

// Markdown：閣加程式碼、連結目標、HTML 標籤、front matter。
export function maskMarkdown(text) {
  return maskPlain(text
    .replace(/^---\n[\s\S]*?\n---(?=\n|$)/, blank)
    .replace(/^(```|~~~)[^\n]*\n[\s\S]*?(?:\n\1[^\n]*|$)/gm, blank)
    .replace(/`[^`\n]+`/g, blank)
    .replace(/\]\([^)\s]*(?:\s+"[^"]*")?\)/g, (m) => `]${blank(m.slice(1))}`)
    .replace(/<[^>\n]+>/g, blank));
}

const lineCol = (text, offset) => {
  const before = text.slice(0, offset);
  const line = before.split("\n").length;
  return { line, col: offset - before.lastIndexOf("\n") };
};

// 寫法（style）：使用者指定的書寫標準。
//   hanji＝漢字為主、教育部推薦用字（預設）；hanlo＝漢羅混寫、LKK 用字；
//   tl／poj＝全羅：羅馬字統一做彼套，漢字攏建議改做羅馬字（分類 style）。
export const STYLES = ["hanji", "hanlo", "tl", "poj"];
const STYLE_NAME = { tl: "全羅（台羅）", poj: "全羅（白話字）" };
const LATIN_EDGE = /[A-Za-z0-9\u00C0-\u024F\u0300-\u036f\u207F]/;

// 全羅：連紲的漢字詞合做一段，fix＝預設讀音（詞間空白；佮外口羅馬字黏做伙就補空白）。
// 段內有詞典查無的字 → 無 fix，愛人工標。
function romanizeIssues(ctx, t, segs, sys) {
  const { formatRomanization, tlToPoj, pojFixDiacritics } = ctx.roman;
  const fmt = (n) => (sys === "poj"
    ? pojFixDiacritics(formatRomanization(tlToPoj(n))) : formatRomanization(n));
  const runs = [];
  let cursor = 0;
  for (const seg of segs) {
    const piece = seg.t === "w" ? seg.han : seg.s;
    if (!piece) continue;
    const at = t.indexOf(piece, cursor);
    if (at < 0) continue;
    cursor = at + piece.length;
    if (seg.t === "r" || !ctx.dictMod.isHan([...piece][0])) continue;
    const last = runs[runs.length - 1];
    if (!last || last.end !== at) runs.push({ start: at, end: cursor, words: [], miss: [] });
    const run = runs[runs.length - 1];
    run.end = cursor;
    if (seg.t === "miss") run.miss.push(piece);
    else run.words.push({ han: piece, readings: seg.readings });
  }
  return runs.map(({ start, end, words, miss }) => {
    const base = { start, end, cat: "style" };
    if (miss.length) {
      return { ...base, msg: `${STYLE_NAME[sys]}：「${miss.join("、")}」詞典查無讀音，愛人工改做羅馬字。` };
    }
    let fix = words.map((w) => fmt(w.readings[0])).join(" ");
    let k = start - 1;
    while (k >= 0 && (t[k] === " " || t[k] === "\t")) k--;
    if (k < 0 || /[。！？.!?\n]/.test(t[k])) fix = fix[0].toUpperCase() + fix.slice(1);
    const alts = words.filter((w) => w.readings.length > 1)
      .map((w) => `${w.han}：${w.readings.map(fmt).join("／")}`);
    return {
      ...base,
      msg: `${STYLE_NAME[sys]}：漢字改做羅馬字（預設讀音${alts.length ? `；多音 ${alts.join("，")}` : ""}）。`,
      fix: (LATIN_EDGE.test(t[start - 1] ?? "") ? " " : "") + fix
        + (LATIN_EDGE.test(t[end] ?? "") ? " " : ""),
    };
  });
}

// text → { issues: [{ line, col, start, end, cat, catName, text, msg, fix? }] }
// style：見 STYLES；mode（moe｜lkk）、target（tl｜poj）會使單獨蓋過 style 的預設；
// 網址、email、@帳號一律略過；markdown 閣略過程式碼等。
export function check(ctx, text, { style = "hanji", mode, target, markdown = false } = {}) {
  if (!STYLES.includes(style)) throw new Error(`style 愛是 ${STYLES.join("｜")}：${style}`);
  const roman = style === "tl" || style === "poj";
  const src = String(text ?? "");
  const t = markdown ? maskMarkdown(src) : maskPlain(src);
  const catName = { ...Object.fromEntries(ctx.core.CATS), style: "寫法（全羅）" };
  const segments = t.trim() ? ctx.dictMod.segment(t, ctx.dict, ctx.rev) : null;
  let issues = ctx.core.runChecks(t, {
    ...ctx.opts,
    mode: mode ?? (style === "hanlo" ? "lkk" : "moe"),
    target: roman ? style : (target ?? null),
    segments,
  });
  if (roman && segments) {
    // 全羅：漢字段整段換掉，段內的用字／文法建議就無意義
    const styleIssues = romanizeIssues(ctx, t, segments, style);
    issues = [
      ...issues.filter((i) => !styleIssues.some((s) => i.start < s.end && s.start < i.end)),
      ...styleIssues,
    ].sort((a, b) => a.start - b.start);
  }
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
  bundle  產生離線包到指定目錄（skill＋規則佮詞典；愛佇 repo 內底跑）
選項：
  --style S           寫法：hanji（漢字為主、教育部推薦用字，預設）｜hanlo（漢羅混寫、LKK 用字）
                      ｜tl（全羅台羅）｜poj（全羅白話字）；全羅會建議漢字改做羅馬字
  --mode moe|lkk      單獨指定用字標準（蓋過 --style 的預設）
  --target tl|poj     單獨指定羅馬字系統（預設照文中多數；全羅照 --style）
  --md                當做 Markdown（.md 檔自動）：略過程式碼、網址、HTML
  --cats a,b          fix 干焦套用遮的分類（style,spelling,syllable,hyphen,hanji,calque,hoabun,grammar,legacy）
  --json              check 輸出 JSON
  --write             fix 寫回原檔
  --refresh           重新對網站同步規則佮詞典
無檔案抑是 - ＝讀 stdin。`;

function parseArgs(argv) {
  const a = { _: [] };
  for (let i = 0; i < argv.length; i++) {
    const k = argv[i];
    if (["--style", "--mode", "--target", "--cats"].includes(k)) a[k.slice(2)] = argv[++i];
    else if (k.startsWith("--")) a[k.slice(2)] = true;
    else a._.push(k);
  }
  return a;
}

async function main(argv) {
  const a = parseArgs(argv);
  const [cmd, file = "-"] = a._;
  if (!cmd || a.help || !["check", "fix", "roman", "han", "bundle"].includes(cmd)) {
    console.log(USAGE);
    return cmd && !a.help ? 2 : 0;
  }
  if (cmd === "bundle") {
    if (!a._[1]) throw new Error("bundle 愛指定輸出目錄");
    console.error(`${a._[1]}：${await bundle(a._[1])} 个規則佮資料檔`);
    return 0;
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
  const opts = {
    style: a.style ?? "hanji", mode: a.mode, target: a.target, markdown: !!a.md || /\.md$/i.test(file),
  };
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
