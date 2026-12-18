// 寫作檢查頁 UI：貼台文 → 即時檢查（拼寫先；詞典載好了後規尾 10 條），
// 逐條建議會當一鍵「採用」，拼寫類閣有「全部採用」。改了隨時閣檢查。
// 用字規範會當揀「教育部 700（全漢字）」抑是「LKK 漢羅」（揀了記佇瀏覽器，選單下跤有規則說明）。
// 檢查邏輯攏佇 check-core.js（純函式，有 node 測試）。
import { runChecks, CATS, applyFixesIfUnchanged } from "./check-core.js?v=8";

const SAMPLES = [
  "Goá beh khì ha̍k-hāu, tsia̍h png7.",
  "伊𣍐曉泅水。你為什麼欲轉來？",
  "gua2 ai3 khì Tâi-pak, tsiah8 tsit8-e7 png7.",
];

const el = (tag, attrs = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k === "text") n.textContent = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v);
  }
  for (const kid of kids) if (kid != null) n.append(kid);
  return n;
};

const app = document.getElementById("app");
if (app) init();

function init() {
  const input = document.getElementById("chk-input");
  const status = document.getElementById("chk-status");
  const summary = document.getElementById("chk-summary");
  const fixAll = document.getElementById("chk-fix-all");
  const preview = document.getElementById("chk-preview");
  const issuesBox = document.getElementById("chk-issues");
  const sel = document.getElementById("chk-target");
  const yongjiSel = document.getElementById("chk-yongji");
  if (!input || !status || !summary || !fixAll || !preview || !issuesBox || !sel || !yongjiSel) return;
  const YONGJI_KEY = "phahtaibun.check.yongji";
  if (yongjiSel.value !== "lkk") {
    let saved = null;
    try { saved = localStorage.getItem(YONGJI_KEY); } catch { /* localStorage 被擋：用預設 */ }
    yongjiSel.value = saved === "lkk" ? "lkk" : "moe";
  }

  let issues = [];
  let checkedText = null; // issues 對應的文字；null＝結果猶未轉來（「採用」的位置袂使信）
  let sentText = "";
  let ready = false; // worker 詞典載好未；未好進前主線程干焦做拼寫檢查（免詞典、真緊）
  let lastId = 0;
  let timer = 0;
  const worker = new Worker(new URL("./check-worker.js?v=7", import.meta.url), { type: "module" });

  const checkNow = () => {
    const text = input.value;
    const target = sel.value === "auto" ? null : sel.value;
    const mode = yongjiSel.value === "lkk" ? "lkk" : "moe";
    lastId += 1;
    if (ready) {
      checkedText = null;
      sentText = text;
      worker.postMessage({ type: "check", id: lastId, text, target, mode });
      return;
    }
    issues = runChecks(text, { target, mode });
    checkedText = text;
    render();
  };

  const schedule = () => {
    clearTimeout(timer);
    timer = setTimeout(checkNow, 300);
  };

  const applyFixes = (list) => {
    const t = applyFixesIfUnchanged(checkedText, input.value, list);
    if (t === null) return; // 文字已經變，建議的位置過期矣：等新結果
    input.value = t;
    checkNow();
  };

  // 預覽：照 start 切段，問題的字串包 <mark>（title 有說明、點了跳去彼條）。
  const renderPreview = () => {
    const text = input.value;
    preview.replaceChildren();
    let pos = 0;
    issues.forEach((i, idx) => {
      if (i.start > pos) preview.append(text.slice(pos, i.start));
      preview.append(el("mark", {
        class: "chk-mark",
        "data-idx": String(idx),
        "data-cat": i.cat,
        title: i.msg,
        text: text.slice(i.start, i.end),
        onclick: () => {
          const li = issuesBox.querySelector(`[data-idx="${idx}"]`);
          if (!li) return;
          li.scrollIntoView({ block: "nearest", behavior: "smooth" });
          li.classList.add("flash");
          setTimeout(() => li.classList.remove("flash"), 900);
        },
      }));
      pos = i.end;
    });
    if (pos < text.length) preview.append(text.slice(pos));
  };

  const renderIssues = () => {
    issuesBox.replaceChildren();
    if (!issues.length) {
      summary.textContent = input.value ? "無揣著問題" : "佇頂懸貼台文，就開始檢查。";
      fixAll.hidden = true;
      return;
    }
    summary.textContent = `揣著 ${issues.length} 項建議`;
    for (const [key, label] of CATS) {
      const group = issues.map((i, idx) => ({ i, idx })).filter((x) => x.i.cat === key);
      if (!group.length) continue;
      const ul = el("ul");
      for (const { i, idx } of group) {
        const li = el("li", { class: "chk-issue", "data-idx": String(idx) },
          el("span", { class: "chk-msg", text: i.msg }));
        if (i.fix) li.append(el("button", {
          class: "btn", type: "button", text: "採用",
          onclick: () => applyFixes([i]),
        }));
        if (i.note) li.append(el("a", {
          class: "btn btn-ghost", href: `../grammar/#note-${encodeURIComponent(i.note)}`,
          target: "_blank", rel: "noopener", text: "看文法",
        }));
        ul.append(li);
      }
      issuesBox.append(el("p", { class: "chk-cat", text: `${label}（${group.length}）` }), ul);
    }
    const spellFixes = issues.filter((i) => i.cat === "spelling" && i.fix);
    fixAll.hidden = !spellFixes.length;
    fixAll.onclick = () => applyFixes(spellFixes);
  };

  const render = () => {
    renderPreview();
    renderIssues();
  };

  input.addEventListener("input", schedule);
  sel.addEventListener("change", checkNow);
  const MODE_NOTE = {
    moe: "教育部 700（全漢字）：全漢字書寫，「的（ê）」「个（ê）」攏是推薦字；阿嬤 寫 阿媽、華語字（嗎）會標出來。",
    lkk: "LKK 漢羅：教育部 700 的字若 LKK 表建議寫羅馬字（ê、bē）就照 LKK——所以 我的 建議寫 我 ê。",
  };
  const modeNote = document.getElementById("chk-mode-note");
  const setModeNote = () => {
    if (modeNote) modeNote.textContent = MODE_NOTE[yongjiSel.value] ?? "";
  };
  yongjiSel.addEventListener("change", () => {
    try { localStorage.setItem(YONGJI_KEY, yongjiSel.value); } catch { /* 無 localStorage 嘛無妨 */ }
    setModeNote();
    checkNow();
  });
  setModeNote();
  for (const btn of document.querySelectorAll(".chk-sample")) {
    btn.addEventListener("click", () => {
      input.value = SAMPLES[Number(btn.dataset.i)] ?? "";
      checkNow();
      input.focus();
    });
  }
  checkNow();

  // 詞典（檢查 5–9 愛）佇 worker 載、建索引、跑檢查：載好了隨閣檢查一擺。載敗猶會用拼寫檢查。
  const failed = () => {
    status.textContent = "詞典載入失敗，請重新整理（拼寫檢查猶會用）。";
  };
  worker.onmessage = ({ data: msg }) => {
    if (msg.type === "ready") {
      ready = true;
      status.textContent = "詞典載入好矣：音節、連字符、推薦用字／LKK 漢羅、華語直譯／輕聲、華語用字檢查攏開矣。";
      checkNow();
    } else if (msg.type === "result") {
      if (msg.id !== lastId) return; // 舊的結果（後來閣有拍字）毋畫
      issues = msg.issues;
      checkedText = sentText;
      render();
    } else if (msg.type === "error") {
      worker.terminate();
      failed();
    }
  };
  worker.onerror = () => { worker.terminate(); failed(); };
  const url = (p) => new URL(p, import.meta.url).href;
  worker.postMessage({
    type: "init",
    urls: {
      dict: url("../thak/data-public/dict.json"),
      iongji: url("../study/data/iongji.json"),
      hints: url("../thak/data-public/hints.json"),
      yongji: url("../study/data/yongji.json"),
      hyphen: url("./data/hyphen-words.json"),
    },
  });
}
