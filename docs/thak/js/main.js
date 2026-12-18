// 寫台文網頁工具入口（/convert/ 轉換、/vocab/ 詞彙、/grammar/ 文法）：
// 仝一支 JS，照頁面有的元素啟動對應功能；詞典只有轉換、詞彙頁需要才載。
// 資料路徑攏照模組位置算（頁面佇 /convert/ 等，資料佇 /thak/data-public/）。
// 預設載 data-public＝設定的公開包（來源已標示於頁脚；STTI 之開放運用/ARR
// 差異與 BY-SA 分發義務仍待最終授權複核，部署狀態以該複核為條件）。

// 頁面專用模組攏 import() 動態載：文法頁免載詞典、轉換程式（較緊出內容）。
import { buildReverseIndex } from "./dict.js?v=29";
import { loadDict } from "./dict.js?v=29";

const DATA = new URL("../data-public/", import.meta.url);
const has = (id) => Boolean(document.getElementById(id));

// 方向鈕：模組一執行就接手（毋等 jQuery、毋等下面的動態 import）。較早佇
// import 了才縛，網路較慢時，載入中點「羅→漢」會落空：鈕仔無變、結果照
// 漢→羅出（羅馬字原樣倒轉來）。載入中點的方向記佇 preDir＋鈕仔視覺，
// initConverter 了才交予伊（移除這个 listener，避免雙重處理）。
let preDir = null;
const onPreDir = (ev) => {
  const b = ev.target.closest?.(".seg-btn[data-dir]");
  if (!b) return;
  preDir = b.dataset.dir;
  for (const x of document.querySelectorAll(".seg-btn[data-dir]")) x.classList.toggle("is-active", x === b);
};
if (has("cv-in")) document.addEventListener("click", onPreDir);

// worker：fetch＋parse＋反查索引攏佇背景，閣分段傳——主線程逐段
// yield，無 half長 long task（fallback：直接載，較簡但會阻塞）
const loadViaWorker = () => new Promise((resolve, reject) => {
  const dict = {};
  const rev = new Map(); // 逐段 set，免收煞才一擺 new Map(20 萬筆) 變長任務
  const w = new Worker(new URL("./dict-worker.js?v=28", import.meta.url), { type: "module" });
  const raf = () => new Promise(requestAnimationFrame);
  let ready = Promise.resolve();
  w.onmessage = (ev) => {
    const d = ev.data;
    if (d.type === "chunk") {
      if (d.kind === "dict") for (const [k, v] of d.entries) dict[k] = v;
      else for (const [k, v] of d.entries) rev.set(k, v);
      ready = ready.then(raf).then(() => w.postMessage({ type: "ack" }));
    } else if (d.type === "done") {
      w.terminate();
      ready.then(() => resolve({ dict, rev }));
    } else {
      w.terminate();
      reject(new Error(d.message));
    }
  };
  w.onerror = () => { w.terminate(); reject(new Error("worker 失敗")); };
  w.postMessage({ url: new URL("dict.json", DATA).href });
});

const ready = async () => {
  if (typeof jQuery === "undefined") {
    const el = document.querySelector("#load-state");
    if (el) el.textContent = "jQuery 載入失敗（CDN 無法連線？）";
    return;
  }
  if (has("gr-notes")) (await import("./ui/grammar.js?v=27")).initGrammar();
  const convert = has("cv-in");
  const vocab = has("vb-in");
  if (!convert && !vocab) return;
  const [{ initConverter }, { initGrammarCheck }, { initVocab }, { initTTS }] = await Promise.all([
    convert ? import("./ui/converter.js?v=35") : {},
    convert ? import("./ui/grammarcheck.js?v=29") : {},
    vocab ? import("./ui/vocab.js?v=28") : {},
    // 語音 UI 佮轉換做伙載：詞典好就即時縛事件，免得使用者早勾、事件落空
    has("tts-enable") ? import("./ui/tts.js?v=11") : {},
  ]);

  try {
    const hints = convert
      ? await fetch(new URL("hints.json", DATA))
        .then((r) => (r.ok ? r.json() : { lighttone: [], calque: [] }))
        .catch(() => ({ lighttone: [], calque: [] }))
      : null;
    const { dict, rev } = await loadViaWorker()
      .catch(() => loadDict(new URL("dict.json", DATA)).then((dict) => ({
        dict, rev: buildReverseIndex(dict),
      })));
    $("#load-state").remove();
    if (convert) {
      document.removeEventListener("click", onPreDir);
      const conv = initConverter(dict, hints, initGrammarCheck(hints), rev, preDir);
      if (initTTS) initTTS(conv);
      // 例句卡：點了直接轉換、看變調讀音＋POJ
      $(".demo-card").on("click", (ev) => {
        $("#cv-in").val($(ev.currentTarget).data("han") ?? "");
        $("#cv-run").trigger("click");
        document.getElementById("cv-tl").scrollIntoView({ behavior: "smooth", block: "center" });
      });
    }
    if (vocab) initVocab(dict);
  } catch (err) {
    $("#load-state").text(`詞典載入失敗：${err.message}`);
  }
};

// jQuery 載袂著（被擋、離線）時 $ 無定義：直接行 ready，伊會共「載入中」改做錯誤訊息，毋是永遠轉圈仔
if (typeof jQuery === "undefined") ready();
else $(ready);
