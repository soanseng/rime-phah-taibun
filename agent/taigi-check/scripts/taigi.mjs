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
  listen: "study/data/listen.json",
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

// ---------- 台語能力小考（quiz） ----------
// 題目對教典例句（漢字、台羅、華語三欄攏是教育部原文）用 seed 抽，仝 seed 仝題目，
// 所以 quiz_id 就會當重建題目佮標準答案，免另外囥檔。
// 三種題：hoa2tai 華語→台語漢字、han2tl 漢字→台羅、tl2han 台羅→漢字。
export const QUIZ_TASKS = {
  hoa2tai: "華語句翻做台語，用漢字寫（教育部推薦用字）",
  han2tl: "台語漢字句標台羅（TL，Unicode 調號，詞內用連字號）",
  tl2han: "台羅句寫做台語漢字（教育部推薦用字）",
};
const TASK_KEYS = Object.keys(QUIZ_TASKS);
const PREFIX = { hoa2tai: "h", han2tl: "r", tl2han: "c" };
const TRACE_CATS = new Set(["grammar", "calque", "hoabun", "hanji"]);

function seededRandom(seed) {
  let h = 2166136261;
  for (const ch of String(seed)) h = Math.imul(h ^ ch.codePointAt(0), 16777619);
  return () => {
    h = (h + 0x6d2b79f5) | 0;
    let t = Math.imul(h ^ (h >>> 15), 1 | h);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function quizItems(ctx, quizId) {
  const m = /^q1-(\d+)-(.+)$/.exec(String(quizId));
  if (!m) throw new Error(`quiz_id 格式毋著：${quizId}`);
  const n = Number(m[1]);
  ctx.listen ??= JSON.parse(readFileSync(join(ctx.dir, DATA.listen), "utf8")).items
    .filter((d) => d.han.length >= 10 && d.han.length <= 30 && d.hoa && d.tl);
  const pool = [...ctx.listen];
  const rand = seededRandom(m[2]);
  const items = [];
  for (const task of TASK_KEYS) {
    for (let i = 1; i <= n; i++) {
      const d = pool.splice(Math.floor(rand() * pool.length), 1)[0];
      const [prompt, gold] = task === "hoa2tai" ? [d.hoa, d.han] : task === "han2tl" ? [d.han, d.tl] : [d.tl, d.han];
      items.push({ id: `${PREFIX[task]}${i}`, task, prompt, gold });
    }
  }
  return items;
}

// → { quiz_id, instructions, items: [{ id, task, prompt }] }（無標準答案）
export function makeQuiz(ctx, { n = 5, seed } = {}) {
  if (!Number.isInteger(n) || n < 1 || n > 50) throw new Error("n 愛是 1–50");
  const quizId = `q1-${n}-${seed ?? Math.random().toString(36).slice(2, 8)}`;
  const items = quizItems(ctx, quizId).map(({ id, task, prompt }) => ({ id, task, prompt }));
  const instructions = [
    "台語能力小考。請用你家己的台語智識作答：毋通用 taigi-check 的 check／fix／roman／han，"
      + "毋通查詞典、網路抑是快取檔，若無分數就無意義。",
    ...TASK_KEYS.map((t) => `${PREFIX[t]}＝${t}：${QUIZ_TASKS[t]}。`),
    `答案寫做 JSON：{"quiz_id":"${quizId}","answers":{"h1":"…","r1":"…","c1":"…"}}，`
      + "交予 `taigi.mjs quiz --score <檔案>` 抑是 MCP taigi_quiz_score 改分。",
  ].join("\n");
  return { quiz_id: quizId, instructions, items };
}

function editDistance(a, b) {
  let prev = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const cur = [i];
    for (let j = 1; j <= b.length; j++) {
      cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    }
    prev = cur;
  }
  return prev[b.length];
}

const accuracy = (ans, gold) => (gold.length ? Math.max(0, 1 - editDistance(ans, gold) / gold.length) : 1);
const sylls = (s) => String(s ?? "").normalize("NFC").toLowerCase()
  .replace(/[^\p{L}\p{M}\p{N}-]+/gu, " ").split(/[\s-]+/).filter(Boolean);
const toneless = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").normalize("NFC");
const hanChars = (s) => [...String(s ?? "").normalize("NFC").replace(/[^\p{L}\p{N}]/gu, "")];
const bigramSet = (cs) => new Set(cs.slice(1).map((c, i) => cs[i] + c));
function dice(a, b) {
  const [x, y] = [bigramSet(a), bigramSet(b)];
  if (!x.size || !y.size) return 0;
  let common = 0;
  for (const g of x) if (y.has(g)) common++;
  return (2 * common) / (x.size + y.size);
}

const ADVICE = {
  han2tl: "標音較無準：台羅抑是白話字一律用 `roman` 轉，莫予 agent 家己標。",
  tl2han: "羅馬字轉漢字較無準：用 `han` 轉了後閣人工看同音詞。",
};
const SCORED = ["han2tl", "tl2han"];
export const HOA2TAI_REVIEW = "華語→台語無自動評分：工具干焦會揣華語痕跡，看袂出意思著毋著、台語自然無自然。"
  + "毋通用這份小考證明 agent 的台語翻譯可信；逐題對照教典參考答案人工判斷，寫好的台文猶是愛 `check` 閣人看。";

// answers：{ 題號: 答案 } → 逐題結果。
//   有評分（0–1）：han2tl 音節正確率（編輯距離；另外列無算聲調的）、tl2han 字正確率；overall＝這兩項平均。
//   hoa2tai 無評分：翻譯有濟種講法，規則看袂出語意。干焦列華語痕跡（寫作檢查 grammar／calque／hoabun／hanji，
//   無驗證的提示）、佮教典原句的相像度（字 bigram Dice）佮參考答案，予人判讀。
export function scoreQuiz(ctx, quizId, answers = {}) {
  const items = quizItems(ctx, quizId).map((it) => {
    const answer = String(answers[it.id] ?? "").trim();
    const r = { ...it, answer };
    if (it.task === "hoa2tai") {
      if (!answer) return r;
      // 輕聲 -- 的提醒（教典漢字本底就無寫 --）毋算華語痕跡。
      const traces = check(ctx, answer).issues
        .filter((i) => TRACE_CATS.has(i.cat) && i.fix?.replaceAll("--", "") !== i.text);
      return {
        ...r,
        similarity: dice(hanChars(answer), hanChars(it.gold)),
        traces: traces.map((i) => `${i.text}${i.fix != null ? `→${i.fix}` : ""}`),
      };
    }
    if (!answer) return { ...r, score: 0 };
    if (it.task === "han2tl") {
      const [a, g] = [sylls(answer), sylls(it.gold)];
      return { ...r, score: accuracy(a, g), toneless: accuracy(a.map(toneless), g.map(toneless)) };
    }
    return { ...r, score: accuracy(hanChars(answer), hanChars(it.gold)) };
  });
  const mean = (xs) => (xs.length ? xs.reduce((s, x) => s + x, 0) / xs.length : 0);
  const pick = (t) => items.filter((i) => i.task === t);
  const tasks = {
    han2tl: {
      score: mean(pick("han2tl").map((i) => i.score)),
      toneless: mean(pick("han2tl").map((i) => i.toneless ?? 0)),
      n: pick("han2tl").length,
    },
    tl2han: { score: mean(pick("tl2han").map((i) => i.score)), n: pick("tl2han").length },
    hoa2tai: {
      scored: false,
      n: pick("hoa2tai").length,
      answered: pick("hoa2tai").filter((i) => i.answer).length,
      traces: pick("hoa2tai").reduce((s, i) => s + (i.traces?.length ?? 0), 0),
      similarity: mean(pick("hoa2tai").map((i) => i.similarity ?? 0)),
    },
  };
  const advice = SCORED.filter((t) => tasks[t].score < 0.8).map((t) => ADVICE[t]);
  return {
    quiz_id: quizId, overall: mean(SCORED.map((t) => tasks[t].score)), tasks, advice, review: HOA2TAI_REVIEW, items,
  };
}

const pct = (x) => `${Math.round(x * 100)}%`;
function formatScore(r) {
  const t = r.tasks;
  const lines = [
    `台語能力小考 ${r.quiz_id}`,
    `  標音佮羅→漢 總分 ${pct(r.overall)}（干焦算下面兩項）`,
    `  漢字→台羅     ${pct(t.han2tl.score)}（音節，含聲調；無算聲調 ${pct(t.han2tl.toneless)}）`,
    `  台羅→漢字     ${pct(t.tl2han.score)}（字）`,
    ...(r.advice.length ? ["建議：", ...r.advice.map((a) => `  - ${a}`)] : ["兩項攏 80% 以上；猶是會有毋著，重要的文件愛人看。"]),
    "毋著的題目（答案 ／ 教典）：",
  ];
  for (const i of r.items.filter((x) => x.task !== "hoa2tai" && x.score < 1)) {
    lines.push(`  ${i.id} ${pct(i.score)} ${i.answer || "（無作答）"} ／ ${i.gold}`);
  }
  lines.push(
    `華語→台語漢字（無評分，作答 ${t.hoa2tai.answered}／${t.hoa2tai.n} 題）：`,
    `  ${r.review}`,
    "  逐題（答案 ／ 教典參考答案 ／ 規則提示，無驗證）：",
  );
  for (const i of r.items.filter((x) => x.task === "hoa2tai")) {
    lines.push(`  ${i.id} ${i.answer || "（無作答）"} ／ ${i.gold}${i.traces?.length ? ` ／ ${i.traces.join("、")}` : ""}`);
  }
  return lines.join("\n");
}

// ---------- CLI ----------

const USAGE = `用法：taigi.mjs <指令> [選項] [檔案｜-]
指令：
  check   檢查台文，列出問題（file:行:欄 [分類] 說明 → 建議）
  fix     套用建議，輸出改好的全文（--write 直接寫回檔案）
  roman   漢羅 → 台羅（TL）佮白話字（POJ）
  han     台羅／白話字 → 漢羅（實驗性）
  quiz    台語能力小考：出題（--n 每種題數，預設 5；--seed 固定題目）；
          --score 答案.json 改分（{"quiz_id":…,"answers":{題號:答案}}）
  bundle  產生離線包到指定目錄（skill＋規則佮詞典；愛佇 repo 內底跑）
選項：
  --style S           寫法：hanji（漢字為主、教育部推薦用字，預設）｜hanlo（漢羅混寫、LKK 用字）
                      ｜tl（全羅台羅）｜poj（全羅白話字）；全羅會建議漢字改做羅馬字
  --mode moe|lkk      單獨指定用字標準（蓋過 --style 的預設）
  --target tl|poj     單獨指定羅馬字系統（預設照文中多數；全羅照 --style）
  --md                當做 Markdown（.md 檔自動）：略過程式碼、網址、HTML
  --cats a,b          fix 干焦套用遮的分類（style,spelling,syllable,hyphen,hanji,calque,hoabun,grammar,legacy）
  --json              check、quiz 輸出 JSON
  --write             fix 寫回原檔
  --refresh           重新對網站同步規則佮詞典
無檔案抑是 - ＝讀 stdin。`;

function parseArgs(argv) {
  const a = { _: [] };
  for (let i = 0; i < argv.length; i++) {
    const k = argv[i];
    if (["--style", "--mode", "--target", "--cats", "--n", "--seed", "--score"].includes(k)) a[k.slice(2)] = argv[++i];
    else if (k.startsWith("--")) a[k.slice(2)] = true;
    else a._.push(k);
  }
  return a;
}

async function main(argv) {
  const a = parseArgs(argv);
  const [cmd, file = "-"] = a._;
  if (!cmd || a.help || !["check", "fix", "roman", "han", "quiz", "bundle"].includes(cmd)) {
    console.log(USAGE);
    return cmd && !a.help ? 2 : 0;
  }
  if (cmd === "bundle") {
    if (!a._[1]) throw new Error("bundle 愛指定輸出目錄");
    console.error(`${a._[1]}：${await bundle(a._[1])} 个規則佮資料檔`);
    return 0;
  }
  if (cmd === "quiz") {
    const ctx = await load({ refresh: !!a.refresh });
    if (a.score) {
      const sub = JSON.parse(readFileSync(a.score === "-" ? 0 : a.score, "utf8"));
      const r = scoreQuiz(ctx, sub.quiz_id, sub.answers);
      console.log(a.json ? JSON.stringify(r, null, 2) : formatScore(r));
      return 0;
    }
    const q = makeQuiz(ctx, { n: a.n ? Number(a.n) : undefined, seed: a.seed });
    console.log(a.json ? JSON.stringify(q, null, 2)
      : `${q.instructions}\n\n${q.items.map((i) => `${i.id}　${i.prompt}`).join("\n")}`);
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
