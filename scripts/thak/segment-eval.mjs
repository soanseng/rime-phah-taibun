// 漢→羅分詞評測：教典例句（漢字＋連字號台羅）做金標，量 segment() 的
// 詞段 F1（起迄完全仝）佮預設讀音逐音節正確率（含調，輕聲音節無算）。
// 執行：bun scripts/thak/segment-eval.mjs [kautian.csv]
//       bun scripts/thak/segment-eval.mjs data/naer_gold.tsv   （國教院 held-out 句，漢字句<TAB>臺羅句；
//       由 uv run python scripts/naer_typing_bench.py --input data/naer/apply-template.xlsx --gold-out data/naer_gold.tsv 產生）
import { segment, isHan } from "../../docs/thak/js/dict.js?v=28";
import { toNumeric, addImplicitTone } from "../../docs/thak/js/roman.js?v=26";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

const repo = new URL("../../", import.meta.url).pathname;
const dict = JSON.parse(readFileSync(join(repo, "docs/thak/data-public/dict.json"), "utf8"));

function defaultKautian() {
  const base = join(repo, "data/KipSutianDataMirror/public");
  const snap = readdirSync(base).filter((d) => /^\d{8}-\d{4}$/.test(d)).sort().at(-1);
  return join(base, snap, "bunji/kautian.csv");
}

// 最簡 CSV 解析（教典欄位有雙引號包的換逝）
function parseCsv(text) {
  const rows = [];
  let row = [], field = "", q = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) {
      if (c === '"' && text[i + 1] === '"') { field += '"'; i++; }
      else if (c === '"') q = false;
      else field += c;
    } else if (c === '"') q = true;
    else if (c === ",") { row.push(field); field = ""; }
    else if (c === "\n") { row.push(field); rows.push(row); row = []; field = ""; }
    else if (c !== "\r") field += c;
  }
  if (field || row.length) { row.push(field); rows.push(row); }
  return rows;
}

// 金標：漢字逐字對音節；回傳 {han, spans:[[s,e]], syl:[{n, light}]} 或 null
export function goldOf(hanSent, tl) {
  const cps = [...hanSent];
  if (cps.some((c) => /[A-Za-z0-9]/.test(c))) return null;
  const han = cps.filter(isHan);
  const syl = [];
  const spans = [];
  for (const tok of tl.split(/[\s,.;:!?()"“”「」『』《》〈〉、，。；：！？]+/).filter(Boolean)) {
    const start = syl.length;
    for (const part of tok.split(/(?=--)|-(?!-)/)) {
      const light = part.startsWith("--");
      const s = addImplicitTone(toNumeric(part.replace(/^--/, "").normalize("NFC")).toLowerCase());
      if (!/^[a-z]+[0-9]?$/.test(s)) return null;
      syl.push({ n: s, light });
    }
    spans.push([start, syl.length]);
  }
  if (syl.length !== han.length || !han.length) return null;
  return { han: han.join(""), sent: hanSent, spans, syl };
}

// 預測：segment() → 漢字位置的詞段＋預設讀音
function predict(segFn, sent) {
  const spans = [];
  const syl = [];
  for (const sg of segFn(sent, dict)) {
    if (sg.t === "w") {
      const n = [...sg.han].filter(isHan).length;
      const r = (sg.readings[0] || "").split(" ").filter(Boolean);
      spans.push([syl.length, syl.length + n]);
      for (let k = 0; k < n; k++) syl.push(r.length === n ? r[k] : null);
    } else if (sg.t === "miss") {
      spans.push([syl.length, syl.length + 1]);
      syl.push(null);
    }
  }
  return { spans, syl };
}

export function evaluate(segFn, golds) {
  let tp = 0, np = 0, ng = 0, ok = 0, tot = 0;
  for (const g of golds) {
    const p = predict(segFn, g.sent);
    const gs = new Set(g.spans.map(([s, e]) => `${s},${e}`));
    for (const [s, e] of p.spans) if (gs.has(`${s},${e}`)) tp++;
    np += p.spans.length;
    ng += g.spans.length;
    g.syl.forEach((s, k) => {
      if (s.light) return;
      tot++;
      if (p.syl[k] === s.n) ok++;
    });
  }
  const P = tp / np, R = tp / ng;
  return { f1: (2 * P * R) / (P + R), P, R, reading: ok / tot, sentences: golds.length };
}

export function loadGolds(path = defaultKautian()) {
  const rows = parseCsv(readFileSync(path, "utf8"));
  const col = rows[0].indexOf("例句");
  const golds = [];
  for (const row of rows.slice(1)) {
    for (const line of (row[col] || "").split("\n")) {
      const m = line.match(/^\s*[\d-]+\.\s*(.+?)\s*\((.+)\)\s*$/);
      if (!m) continue;
      const g = goldOf(m[1], m[2]);
      if (g) golds.push(g);
    }
  }
  return golds;
}

// 國教院 TAT_MOE held-out 金標（原句毋入 repo，干焦佇 data/）
// 對袂齊的句毋評分；golds.total 記總句數，報表印覆蓋率
export function loadTsvGolds(path) {
  const golds = [];
  golds.total = 0;
  for (const line of readFileSync(path, "utf8").split("\n")) {
    const [han, tl] = line.split("\t");
    if (!han || !tl) continue;
    golds.total++;
    const g = goldOf(han, tl);
    if (g) golds.push(g);
  }
  return golds;
}

if (import.meta.main) {
  const arg = process.argv[2];
  const naer = arg?.endsWith(".tsv");
  const golds = naer ? loadTsvGolds(arg) : loadGolds(arg);
  const r = evaluate(segment, golds);
  console.log(
    `${naer ? "國教院 held-out" : "教典例句"} ${r.sentences}${golds.total ? `／${golds.total}` : ""} 句：詞段 F1 ${(r.f1 * 100).toFixed(2)}%（P ${(r.P * 100).toFixed(2)} R ${(r.R * 100).toFixed(2)}），` +
      `預設讀音逐音節 ${(r.reading * 100).toFixed(2)}%`,
  );
}
