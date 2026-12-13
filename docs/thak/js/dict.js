import {
  formatRomanization, tlToPoj, pojFixDiacritics, toNumeric, pojToTl,
  addImplicitTones, stripTones, sandhiNumeric, sandhiWordAll,
} from "./roman.js?v=26";

const MAX_WORD = 8; // longest dictionary key (chars) considered per match

export const isHan = (ch) => {
  const o = ch.codePointAt(0);
  return (o >= 0x3400 && o <= 0x9FFF) || (o >= 0x20000 && o <= 0x3FFFF);
};

export async function loadDict(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`詞典載入失敗 HTTP ${res.status}`);
  return res.json();
}

// 漢字段用最短路徑分詞（逐字碼位：𤆬/𨑨 這款 astral 字算一字）：每詞成本 1，
// 「毋是詞」的延伸詞（f：輸入法語料片語「的上」「嘛無」、「袂+動詞」組合「袂落」）
// 加 FRAG_COST，干焦會減兩詞以上才揀，袂閣切破本典詞（的上元 → 的|上元、
// 放袂落心 → 放|袂|落心）；成本仝款揀頭一个較長的詞（無衝突時佮最長匹配仝款：初七|的）。
// 教典例句金標（scripts/thak/segment-eval.mjs）：詞段 F1 64.96→78.08%、預設讀音 93.74→93.88%。
// Returns segments: {t:"w",han,readings,gloss,si} | {t:"r",s} | {t:"miss",s}
// rev（反查索引）有傳入時：羅馬字尾直接黏漢字（混寫、無空白）當做仝一个
// 詞——羅馬字去調音節反查起頭漢字，佮後壁漢字組詞典最長匹配，讀音前綴
// 去調著合才算（「Pháiⁿ命人」→ 歹命人 → pháinn-miā-lâng）。組袂起——
// 親像 to̍h是（就是 讀 tsiū-sī，前綴無合）——就照原本規則隔空白分詞。
export function segment(text, dict, rev = null) {
  const cps = [...text];
  const segs = [];
  let i = 0;
  let si = 0; // word index for pick cycling
  const tonelessSyl = (r) => r.split(" ").filter(Boolean).map((x) => x.replace(/[0-9]/g, ""));
  // rom（羅馬字尾）＋ cps[from] 起的漢字 → {han,readings,gloss,skip} | null
  const mergeMixed = (rom, from) => {
    if (!rev) return null;
    const { bare } = romToSylls(rom);
    if (!bare.length || !bare.every((s) => /^[a-z]+$/.test(s))) return null;
    const cands = rev.get(bare.join(" "));
    if (!cands) return null;
    const ahead = [];
    while (from + ahead.length < cps.length && ahead.length < MAX_WORD
           && isHan(cps[from + ahead.length])) ahead.push(cps[from + ahead.length]);
    for (const cand of cands) {
      const cw = [...cand.word];
      if (!cw.length || !cw.every((c) => isHan(c)) || cand.rime) continue; // 只綴純漢字本典詞（延伸詞未驗證，毋合混寫）
      for (let L = Math.min(MAX_WORD - cw.length, ahead.length); L > 0; L--) {
        const combined = cand.word + ahead.slice(0, L).join("");
        const e = dict[combined];
        if (!e || e.src) continue; // 合出來的詞嘛愛是本典層（延伸詞袂用來綴混寫）
        const readings = e.r.filter((r) => {
          const s = tonelessSyl(r);
          return bare.length <= s.length && bare.every((b, k) => s[k] === b);
        });
        if (readings.length) {
          return { han: combined, readings, gloss: e.h || "", skip: L, src: e.src };
        }
      }
    }
    return null;
  };
  while (i < cps.length) {
    if (!isHan(cps[i])) {
      let j = i;
      while (j < cps.length && !isHan(cps[j])) j++;
      const s = cps.slice(i, j).join("");
      // 尾羅馬字（無空白/標點隔）直接黏漢字 → 試合做一个詞；charset 佮 tlRuns 仝款
      const m = j < cps.length
        ? s.match(/[A-Za-z0-9\u00C0-\u024F\u0300-\u036f\u0358\u207F\u2013\u2014-]+$/) : null;
      const hit = m ? mergeMixed(m[0], j) : null;
      if (hit) {
        if (m.index > 0) segs.push({ t: "r", s: s.slice(0, m.index) });
        segs.push({ t: "w", han: hit.han, readings: hit.readings, gloss: hit.gloss, si, src: hit.src });
        si++;
        i = j + hit.skip;
        continue;
      }
      segs.push({ t: "r", s });
      i = j;
      continue;
    }
    let j = i;
    while (j < cps.length && isHan(cps[j])) j++;
    for (const w of hanRunWords(cps.slice(i, j), dict)) {
      const e = dict[w];
      if (e) {
        segs.push({ t: "w", han: w, readings: e.r, gloss: e.h || "", si, src: e.src });
        si++;
      } else {
        segs.push({ t: "miss", s: w });
      }
    }
    i = j;
  }
  return segs;
}

const FRAG_COST = 1.5;

// 一段純漢字 → 詞（詞典無的字單獨一个）；由尾倒算最低成本，L 由長到短、
// 嚴格較細才換，所以成本仝款的時頭一个詞揀較長的。
function hanRunWords(run, dict) {
  const n = run.length;
  const best = new Array(n + 1).fill(Infinity);
  const len = new Array(n + 1).fill(1);
  best[n] = 0;
  for (let p = n - 1; p >= 0; p--) {
    for (let L = Math.min(MAX_WORD, n - p); L >= 1; L--) {
      const e = dict[run.slice(p, p + L).join("")];
      if (!e && L > 1) continue;
      const cost = 1 + (e?.f ? FRAG_COST : 0) + best[p + L];
      if (cost < best[p]) {
        best[p] = cost;
        len[p] = L;
      }
    }
  }
  const words = [];
  for (let p = 0; p < n; p += len[p]) words.push(run.slice(p, p + len[p]).join(""));
  return words;
}

// Segments → {tl, poj} lines. picks: Map(wordIndex → reading offset).
// Spacing: space between latin-ending and latin-starting tokens only;
// CJK punctuation binds tight. Tests ignore combining tone marks.
export function render(segs, picks = new Map(), opts = {}) {
  const { sandhi = false, lighttone = null } = opts;
  const base = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").normalize("NFC");
  const startLatin = (s) => /^[a-z0-9⟨]/i.test(base(s));
  const endLatin = (s) => /[a-z0-9⟩\u207F]/i.test(base(s).slice(-1)); // \u207F＝POJ 上標 ⁿ

  const tlParts = [];
  const pojParts = [];
  const push = (tl, poj) => {
    const lastTl = tlParts[tlParts.length - 1];
    const lastPoj = pojParts[pojParts.length - 1];
    // 連紲 r 段（「字 羅 字」）尾空白＋頭空白 → 塌做一个，避免雙空白
    if (lastTl && lastTl.endsWith(" ") && tl.startsWith(" ")) tl = tl.replace(/^ +/, "");
    if (lastPoj && lastPoj.endsWith(" ") && poj.startsWith(" ")) poj = poj.replace(/^ +/, "");
    tlParts.push(lastTl && endLatin(lastTl) && startLatin(tl) ? ` ${tl}` : tl);
    pojParts.push(lastPoj && endLatin(lastPoj) && startLatin(poj) ? ` ${poj}` : poj);
  };

  // 句界：。！？；切句；換行視為停頓（flush）。非句尾詞全音節變調
  // （sandhiWordAll），句尾詞用詞內變調（尾音節本調）。輕聰 "--" 不變調。
  const SENT_END = /[。！？；!?;]/;
  const pendWords = [];   // (seg) 待句界決定後輸出
  const flush = () => {
    for (let k = 0; k < pendWords.length; k++) {
      const { seg } = pendWords[k];
      let numeric = seg.readings[Math.min(picks.get(seg.si) ?? 0, seg.readings.length - 1)];
      if (lighttone?.has(seg.han)) numeric = lighttone.get(seg.han);
      const isLast = k === pendWords.length - 1;
      const outNum = !sandhi ? numeric
        : isLast ? sandhiNumeric(numeric)
        : sandhiWordAll(numeric);
      push(
        formatRomanization(outNum),
        pojFixDiacritics(formatRomanization(tlToPoj(outNum))),
      );
    }
    pendWords.length = 0;
  };
  for (const seg of segs) {
    if (seg.t === "r") {
      if (SENT_END.test(seg.s) || /\n|\r/.test(seg.s) || seg.s.trim()) flush();
      push(seg.s, seg.s);
      continue;
    }
    if (seg.t === "miss") {
      flush();
      push(`⟨${seg.s}⟩`, `⟨${seg.s}⟩`);
      continue;
    }
    pendWords.push({ seg });
  }
  flush();
  return { tl: cap(tlParts.join("")), poj: cap(pojParts.join("")) };
}

// 句首大寫：干焦大寫頭一字（原版揣頭一个 a-z 會共「Pháiⁿ」變「PHáiⁿ」）
const cap = (s) => s.replace(/^[a-z]/, (c) => c.toUpperCase());

// All romanization renderings of one word for the annotation view.
export function wordVariants(seg, picks) {
  const n = picks.get(seg.si) ?? 0;
  return seg.readings.map((numeric, k) => ({
    numeric,
    tl: formatRomanization(numeric),
    poj: pojFixDiacritics(formatRomanization(tlToPoj(numeric))),
    active: k === Math.min(n, seg.readings.length - 1),
  }));
}

// User romanization input (toneless / numeric / POJ / diacritics) →
// { numeric, toneless, hasTones } for practice checking.
export function normalizeAnswer(input) {
  const numeric = addImplicitTones(toNumeric(String(input || "").trim()).replace(/-/g, " "))
    .split(/\s+/).filter(Boolean).join(" ");
  return {
    numeric,
    toneless: stripTones(numeric),
    hasTones: /[1-9]/.test(String(input || "")),
  };
}

export const readingToneless = (numeric) => stripTones(numeric.replace(/-/g, " "));

// 教育部臺灣台語常用詞辭典（漢字查詢）
export const sutianUrl = (word) =>
  `https://sutian.moe.edu.tw/und-hani/tshiau/?tsha=${encodeURIComponent(word)}&lui=tai_su`;

// ---------- TL → 漢字（實驗功能）----------
// 反向索引：去調音節序列 → 詞。同音詞歧義無詞頻/LM 時靠 sane+gloss 排序，
// 準度有限（真實文章字元相似度約 6 成）；輸出僅供輔助閱讀。
export function buildReverseIndex(dict) {
  const rev = new Map();
  for (const [w, e] of Object.entries(dict)) {
    const nHan = [...w].filter(isHan).length;
    const mixed = /[A-Za-z]/.test(w);
    const seen = new Set();
    for (const r of e.r) {
      if (seen.has(r)) continue; // 同詞重複讀音去重
      seen.add(r);
      const syl = r.split(" ").filter(Boolean);
      const key = syl.map((s) => s.replace(/[0-9]/g, "")).join(" ");
      const sane = mixed || syl.length === nHan;
      const cand = { word: w, sane, gloss: e.h ? 1 : 0,
                     toned: syl.map((s) => s.match(/[1-9]$/)?.[0] ?? "0").join(""),
                     rime: e.src ? 1 : 0, pref: e.p?.includes(r) ? 1 : 0 };
      const list = rev.get(key);
      if (list) list.push(cand);
      else rev.set(key, [cand]);
    }
  }
  for (const list of rev.values())
    list.sort((a, b) => b.sane - a.sane || b.pref - a.pref || b.gloss - a.gloss || a.rime - b.rime);
  return rev;
}

// 免 LM 的貪婪反查 baseline：LM 載入前／失敗時嘛有詞卡（words 格式佮
// decodeTlToHan 仝款：word＋數字調 reading，chip 才會當掠著 rev 同音候選）。
export function tlToHan(tlText, rev) {
  const parts = [];
  const words = [];
  let matched = 0, total = 0;
  for (const run of splitLiterals(tlText, tlRuns)) {
    if (run.type === "sep" || run.type === "lit") { parts.push(run.s); continue; }
    const { bare, raws, tones } = romToSylls(run.s);
    if (!bare.length) { parts.push(run.s); continue; }
    total += bare.length;
    const out = [];
    let i = 0;
    while (i < bare.length) {
      let hit = null, hitLen = 0;
      for (let L = Math.min(8, bare.length - i); L >= 1; L--) {
        const list = rev.get(bare.slice(i, i + L).join(" "));
        if (list) { hit = list[0].word; hitLen = L; break; }
      }
      if (hit) {
        out.push(hit);
        words.push({
          word: hit,
          reading: bare.slice(i, i + hitLen)
            .map((s, k) => s + (tones[i + k] === "0" ? "" : tones[i + k])).join(" "),
        });
        matched += hitLen; i += hitLen;
      } else { out.push(raws[i]); i++; }
    }
    parts.push(out.join(""));
  }
  return { han: parts.join(""), matched, total, words };
}

// ---------- bigram LM（identity 語料漢字詞）→ 羅→漢 beam 解碼 ----------
export function buildLM(lmJson) {
  const uni = new Map(Object.entries(lmJson.uni));
  let total = 0;
  for (const v of uni.values()) total += v;
  return {
    uni, total,
    bigrams: new Map(Object.entries(lmJson.bigrams)),
    trigrams: new Map(Object.entries(lmJson.trigrams ?? {})),
    runi: new Map(Object.entries(lmJson.runi ?? {})),
    tonefreq: lmJson.tonefreq ?? {},
  };
}

// `...` 反引號內容＝原樣保留（英文專名等，不進解碼）
function splitLiterals(text, runs) {
  const re = /`([^`]*)`/g;
  let last = 0, m;
  const out = [];
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(...runs(text.slice(last, m.index)));
    out.push({ type: "lit", s: m[1] });
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push(...runs(text.slice(last)));
  return out;
}

// 輸入切做 [羅馬字段] × [分隔符]（標點、空白、斷行原樣保留）
function tlRuns(tlText) {
  // 羅馬字段含字母/數字/結合調符/o͘/連字號（-、-- 輕聲、– — dash）；
  // 舊式 o·（U+00B7）佮 o͘ 仝款是 oo 音——入羅馬字段，toNumeric 正規化；
  // 分隔符只有標點、空白、斷行——原樣保留。
  const re = /[A-Za-z0-9\u00C0-\u024F\u0300-\u036f\u0358\u00B7\u207F\u2013\u2014-]+/g;
  const runs = [];
  let last = 0, m;
  while ((m = re.exec(tlText))) {
    if (m.index > last) runs.push({ type: "sep", s: tlText.slice(last, m.index) });
    runs.push({ type: "rom", s: m[0] });
    last = m.index + m[0].length;
  }
  if (last < tlText.length) runs.push({ type: "sep", s: tlText.slice(last) });
  return runs;
}

const isHanTok = (tok) => [...tok].some((ch) => {
  const o = ch.codePointAt(0);
  return (o >= 0x3400 && o <= 0x9FFF) || (o >= 0x20000 && o <= 0x3FFFF);
});

// 羅馬字段 → { bare: 去調 TL 音節鍵, raws: 原字音節, tones: 每音節調號,
//              neutral: `--` 後壁的輕聲音節 }
function romToSylls(rom) {
  const raws = rom.split(/[-\s]+/).filter(Boolean);
  const nums = toNumeric(rom).split(/[-\s]+/).filter(Boolean);
  if (raws.length !== nums.length) return { bare: [rom], raws: [rom], tones: ["0"], neutral: [true] };
  return {
    bare: nums.map((s) => pojToTl(s).replace(/[0-9]/g, "")),
    raws,
    tones: nums.map((s) => s.match(/[1-9]$/)?.[0] ?? "0"),
    neutral: [...rom.matchAll(/(-*)[^-\s]+/g)].map((m) => m[1].length >= 2),
  };
}

// 羅→漢解碼：整句 log-prob lattice＋backpointer。
// P(w|prev) = interp·min(C12/C(prev),1) + (1−interp)·Puni(w)
// 每詞分數 = log P（≤0，無長度紅利）＋gloss 小紅利−insane 罰。
export function decodeTlToHan(tlText, rev, lm, opts = {}) {
  const words = [];   // 解碼詞序（詞對照卡用）
  const {
    beamWidth = 8, interp = 0.65, unknownCost = 10,
    insaneCost = 3.0, glossBonus = 1.0, pFloor = 1e-5, prefBonus = 0.05,
    toneBonus = 2.0, tonePenalty = 3.0,
  } = opts;
  const Z = lm.total || 1;
  const pUni = (u) => Math.max((u + 1) / Z, pFloor);
  // 調號完全吻合加分；不合時按語料調形分布減罰（per-key 調號 prior）：
  // 仝鍵內佗一个調形較常出現（親像變調輸入），罰較輕。
  const toneScore = (c, tones, i, L, key, hasExact) => {
    const inT = tones.slice(i, i + L).join("");
    if (inT.includes("0")) return 0; // 使用者免調：不判
    if (c.toned === inT) return toneBonus;
    // 有別个候選全對（本調輸入）→ 保持平罰，鑑別毋通減。
    // 歸鍵無半個全對（變調形輸入）→ 按語料調形分布減罰（per-key 調號 prior）。
    if (!hasExact && key) {
      const dist = lm.tonefreq[key];
      // 愛有 ≥2 个調形記錄才用分布：單一調形鍵 share=1 會變做全面減罰、
      // 無鑑別性（known-vs-unknown 判斷煞來振動）。
      if (dist && dist[c.toned] && Object.keys(dist).length > 1) {
        const total = Object.values(dist).reduce((a, b) => a + b, 0);
        const share = dist[c.toned] / total;
        return -tonePenalty * (1 - 0.7 * share);
      }
    }
    return -tonePenalty;
  };
  // bigram→trigram backoff：有 (a,b,w) 就用 P(w|a,b)，無就退 P(w|b)
  const wordScore = (prev2, prev, c, tones, i, L, key, hasExact) => {
    // 讀音條件化：runi＝(字,去調音節) 實計數，佮 uni 平滑（runi 稀讀
    // 袂當歸零——強 uni 詞猶保有基本質量，unknown 袂偷走）。
    const w_uni = (lm.runi.get(`${c.word}\t${key}`) || 0) + 0.1 * (lm.uni.get(c.word) || 0);
    let pCtx = 0;
    if (prev) {
      const c123 = prev2 ? (lm.trigrams.get(`${prev2}\t${prev}\t${c.word}`) ?? 0) : 0;
      if (c123 > 0) {
        const denom = lm.bigrams.get(`${prev2}\t${prev}`) ?? 0;
        pCtx = denom > 0 ? Math.min(c123 / denom, 1) : Math.min(c123, 1);
      } else {
        const c12 = lm.bigrams.get(`${prev}\t${c.word}`) ?? 0;
        const cL = lm.uni.get(prev) ?? 0;
        pCtx = Math.min(c12 / (cL || 1), 1);
      }
    }
    const p = interp * pCtx + (1 - interp) * pUni(w_uni);
    // 紅利＝主詞典域詞（有釋義抑非 rime 延伸）。注：!src 毋是「教典收錄」
    // 的證明（build.py 干焦共 rime 延伸詞標 src）——是「非延伸詞」訊號；
    // gloss 是教典釋義覆蓋率的偏誤代理（𪜶/抑 無 h），合用實測 +0.4～0.7。
    // 教典推薦寫法（build.py 由 rime 正規化配對標 p）：享主詞典紅利，閣加
    // 小 prefBonus 定平分（合房／敆房 語料攏無 → 敆房）；語料有明確差距照語料。
    return Math.log(p + 1e-12) + (c.gloss || !c.rime || c.pref ? glossBonus : 0)
      + (c.pref ? prefBonus : 0)
      - (c.sane ? 0 : insaneCost) + toneScore(c, tones, i, L, key, hasExact);
  };
  const parts = [];
  let matched = 0, total = 0;
  const runs = splitLiterals(tlText, tlRuns);

  const decodeSentence = (items) => {

    const bare = [], raws = [], tones = [], neutral = [], runEnd = [];
    const sepAt = new Map(); // 音節 index → 該欄位前的分隔符（空白）
    let pendingSep = "";
    let started = false;
    for (const it of items) {
      if (it.sep !== undefined) { pendingSep += it.sep; continue; }
      const { bare: b, raws: r, tones: tn, neutral: nt } = romToSylls(it.rom);
      if (!b.length) { pendingSep += it.rom; continue; }
      if (started) sepAt.set(bare.length, pendingSep);
      pendingSep = "";
      started = true;
      for (let k = 0; k < b.length; k++) {
        bare.push(b[k]); raws.push(r[k]); tones.push(tn[k]); neutral.push(nt[k]);
        runEnd.push(k === b.length - 1);
      }
    }
    const tailSep = pendingSep;
    // 正字法：有標調的句，無調符音節是 1 聲（舒聲）抑是 4 聲（-p/-t/-k/-h 入聲）。
    // 教典例句驗證：可判定的無調符音節 98.2% 是 1/4 聲。規句無調＝免調輸入，
    // 維持 "0"；`--` 後輕聲維持 "0"；mih 除外（啥物 siánn-mih 正字法特例，
    // 教典 103 擺無調符、本調 mih8）。
    if (tones.some((t) => t !== "0")) {
      for (let k = 0; k < tones.length; k++)
        if (tones[k] === "0" && !neutral[k] && bare[k] !== "mih")
          tones[k] = /[ptkh]$/i.test(bare[k]) ? "4" : "1";
    }
    const N = bare.length;
    total += N;
    if (!N) { parts.push(tailSep); return; }
    const beams = Array.from({ length: N + 1 }, () => []);
    beams[0] = [{ score: 0, last: null, last2: null, node: null }];
    for (let i = 0; i < N; i++) {
      if (!beams[i].length) continue;
      const maxL = runEnd[i] ? 1 : (() => { let j = i; while (j < N && !runEnd[j]) j++; return j - i + 1; })();
      for (const st of beams[i]) {
        for (let L = Math.min(8, maxL, N - i); L >= 1; L--) {
          if (L > 1 && !runEnd[i + L - 1]) continue; // 詞尾須在欄位尾
          const list = rev.get(bare.slice(i, i + L).join(" "));
          if (!list) continue;
          const inT = tones.slice(i, i + L).join("");
          const hasExact = inT.includes("0") || list.some((c) => c.toned === inT);
          for (const c of list.slice(0, 24)) {
            const ws = wordScore(st.last2, st.last, c, tones, i, L, bare.slice(i, i + L).join(" "), hasExact);
            beams[i + L].push({
              // 使用者明寫 `--X` 輕聲的單音節：句尾語氣詞（乎 honnh 等）語料罕見，
              // 分數會輸 unknownCost 煞留羅馬字；有字典詞條就不輸 unknown。
              score: st.score + (L === 1 && neutral[i]
                ? Math.max(ws, 1 - unknownCost)
                : ws),
              last: c.word, last2: st.last,
              node: { pos: i, tok: c.word, prev: st.node, syl: L },
            });
          }
        }
        // 未音節：上下文歸零——trigram/bigram 毋通橋過 unknown
        beams[i + 1].push({
          score: st.score - unknownCost,
          last: null, last2: null,
          node: { pos: i, tok: raws[i], prev: st.node, syl: 1 },
        });
      }
      for (let j = i + 1; j <= Math.min(N, i + 8); j++) {
        if (beams[j].length > beamWidth) {
          beams[j].sort((a, b) => b.score - a.score);
          beams[j].length = beamWidth;
        }
      }
    }
    const best = beams[N][0] ?? { node: null };
    // backtrace
    const toks = [];
    for (let n = best.node; n; n = n.prev) toks.unshift(n);
    // 逐字文讀 fallback：≥2 連續未知音節（外來／華語域詞，親像 抗原、
    // 腸內）若逐音節攏有單漢字詞候選，就選一字（教典域優先、uni 次之，
    // 有調號優先全對）組起來；組袂完整就照原樣留羅馬字。
    for (let a = 0; a < toks.length; ) {
      if (isHanTok(toks[a].tok) || toks[a].syl !== 1) { a++; continue; }
      let b = a;
      while (b < toks.length && !isHanTok(toks[b].tok) && toks[b].syl === 1) b++;
      if (b - a >= 2) {
        const chars = [];
        let ok = true;
        for (let k = a; k < b && ok; k++) {
          const key = bare[toks[k].pos];
          const list = (rev.get(key) ?? []).filter((c) =>
            [...c.word].length === 1 && isHan(c.word));
          if (!list.length) { ok = false; break; }
          const inT = tones[toks[k].pos];
          list.sort((x, y) => ((y.toned === inT) - (x.toned === inT))
            || ((y.gloss || !y.rime) - (x.gloss || !x.rime))
            || (lm.uni.get(y.word) ?? 0) - (lm.uni.get(x.word) ?? 0));
          chars.push(list[0].word);
        }
        if (ok) for (let k = a; k < b; k++) {
          toks[k].tok = chars[k - a];
          toks[k].charFallback = true;
        }
      }
      a = b;
    }
    let out = "";
    for (const t of toks) {
      const s = sepAt.get(t.pos);
      if (s !== undefined) out += s;
      out += t.tok;
      if (isHanTok(t.tok)) {
        matched += t.syl;
        const num = bare.slice(t.pos, t.pos + t.syl)
          .map((b2, k) => b2 + (tones[t.pos + k] === "0" ? "" : tones[t.pos + k])).join(" ");
        words.push({ word: t.tok, reading: num });
      }
    }
    parts.push(out + tailSep);
  };

  let sent = [];
  for (const run of runs) {
    if (run.type === "rom") { sent.push({ rom: run.s }); continue; }
    if (run.type === "lit") { sent.push({ sep: run.s }); continue; }
    if (run.type === "sep" && /[^\s]/.test(run.s)) {
      decodeSentence(sent);              // 句界：先解句內
      parts.push(run.s);                 // 標點原樣
      sent = [];                         // 上下文重置
      continue;
    }
    sent.push({ sep: run.s });           // 空白：句內保留
  }
  decodeSentence(sent);
  return { han: parts.join(""), matched, total, words };
}

// Candidate pool for practice: words with a gloss and 2–4 Han characters,
// keeping only readings whose syllable count matches the Han char count
// (mixed-script words exempt). Words with no qualifying reading are excluded;
// the quiz must never present a truncated reading as the answer.
export function practicePool(dict) {
  const pool = [];
  for (const [han, e] of Object.entries(dict)) {
    const n = [...han].length;
    if (!e.h || n < 2 || n > 4 || !e.r.length) continue;
    if (/[A-Za-z]/.test(han)) {
      pool.push({ han, r: e.r, h: e.h });
      continue;
    }
    const safe = e.r.filter(
      (r) => r.split(" ").filter(Boolean).length === n,
    );
    if (safe.length) pool.push({ han, r: safe, h: e.h });
  }
  return pool;
}

// Vocab lookup: word prefix → word substring → gloss substring. Capped.
export function lookup(dict, query, limit = 100) {
  const q = query.trim();
  if (!q) return [];
  const ql = q.toLowerCase();
  const byWord = [];
  const byGloss = [];
  for (const [han, e] of Object.entries(dict)) {
    if (han.startsWith(q)) byWord.push({ han, ...e });
    else if (han.includes(q)) byWord.push({ han, ...e });
    else if (e.h && e.h.toLowerCase().includes(ql)) byGloss.push({ han, ...e });
    if (byWord.length >= limit) break;
  }
  const out = byWord.slice(0, limit);
  for (const row of byGloss) {
    if (out.length >= limit) break;
    out.push(row);
  }
  return out;
}

