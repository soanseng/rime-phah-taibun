// 網頁試拍「練習／聽寫／考試／記錄」畫面。引擎頁（index.html）送出的文字逐擺交予 update()，
// 遮負責出題、逐格標對錯、記錄。外部文字（維基、自訂）一律用 textContent，無 innerHTML。
// 拍毋著的字（練習中途紅過、聽寫無拍著、考試錯的）會加入檢定練習的弱點複習卡。
import { grade, readingOf, sampleWithoutReplacement } from "./practice-core.js?v=5";
import { createRecords } from "./practice-records.js?v=3";
import {
  loadBank, loadWords, loadDictBundle, refHanFor, fromCustom, CUSTOM_KEY, randomWikipediaFeatured, wikiArticle,
  wikisourceBooks, wikisourceChildren, wikisourcePage, wikisourceChapter, loadListen,
  loadArticleData, articleSource, articleVocabSource,
} from "./practice-sources.js?v=6";
import { createStudy } from "../study/study-store.js?v=2";
import { pojToTl, addImplicitTones } from "../thak/js/roman.js?v=26";

// 例句庫、詞語：隨機出題、無進度；其他來源照順序、記讀到佗
const isRandom = (s) => s.kind === "bank" || s.kind === "words";

const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
};
const VIEWS = ["free", "practice", "listen", "exam", "records"];
const TYPING_VIEWS = ["practice", "listen", "exam"];
const EXAM_SIZE = 10;
const FLASH_MS = 700;
const fmtTime = (ms) => {
  const s = Math.round(ms / 1000);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};
const pct = (x) => `${Math.round(x * 100)}%`;

export function initPractice({ out, clearOut, isPoj, focusEditor }) {
  const records = createRecords();
  const study = createStudy();
  let view = "free";
  let src = null; // 目前題目來源 {kind, key, title, url, license, items}
  let idx = 0;
  let charKeys = null; // 羅馬字／自訂來源：漢字同音接受
  let sessionId = null;
  let tStart = null;
  let last = null; // 上尾一擺 grade 結果
  let locked = false; // 完成閃爍中
  let exam = null; // {items, i, answers: [{g, ms}], t0}
  let loadToken = 0;
  let everBad = new Set(); // 這句捌拍毋著的格（弱點卡）
  let revealed = false; // 聽寫：答案已經揭曉

  const item = () => (view === "exam" ? exam?.items[exam.i] : src?.items[idx]) ?? null;
  // 羅馬字來源佮自動標音的格，漢字照讀音接受同音字；例句庫愛仝字（練選字）
  const keysFor = (it) => (it && (it.roman || it.autoReading) ? charKeys : null);
  const typing = () => TYPING_VIEWS.includes(view);

  // 漢字格（有讀音的）→ 弱點複習卡；卡 id 用詞身份（漢字＋正規化讀音）
  function addCards(it, indexes) {
    for (const i of indexes) {
      const s = it.slots[i];
      if (!s?.h || s.k == null) continue;
      const numeric = addImplicitTones(pojToTl(s.src.normalize("NFC").replace(/ı/g, "i").replace(/·/g, "\u0358")).replace(/-/g, " "));
      study.addCard({
        id: `reading:${s.h}|${numeric}`, kind: "reading", src: view,
        front: { h: s.h, ctx: it.text, ...(it.gloss ? { hoa: it.gloss } : {}) },
        back: { tl: readingOf(s, false), numeric },
      });
    }
  }

  // ---- 畫面切換 ----
  const typingEls = ["modes", "editor", "panel", "editor-actions", "hint"];
  function setView(v) {
    if (!VIEWS.includes(v)) v = "free";
    view = v;
    for (const b of document.querySelectorAll("#try-tabs [data-view]")) {
      const on = b.dataset.view === v;
      b.classList.toggle("on", on);
      b.setAttribute("aria-selected", String(on));
    }
    $("practice").classList.toggle("hidden", !typing());
    $("records").classList.toggle("hidden", v !== "records");
    for (const id of typingEls) $(id).classList.toggle("hidden", v === "records");
    $("pr-src-row").classList.toggle("hidden", v !== "practice");
    $("pr-listen-bar").classList.toggle("hidden", v !== "listen");
    $("pr-exam-start").classList.toggle("hidden", v !== "exam" || Boolean(exam && exam.i < EXAM_SIZE));
    $("practice").classList.toggle("exam", v === "exam");
    $("practice").classList.toggle("listen", v === "listen");
    if (v !== "listen") $("pr-audio").pause();
    clearOut();
    tStart = null;
    last = null; // 切畫面了，頂一个畫面的對錯標記毋通留咧
    if (v === "practice" && (!src || src.kind === "listen")) chooseSource($("pr-source").value);
    if (v === "listen" && src?.kind !== "listen") loadListenSelected();
    if (v === "exam") paintExamIdle();
    if (v === "records") paintRecords();
    paint();
    if (v !== "records") focusEditor();
  }
  window.addEventListener("hashchange", () => setView(location.hash.slice(1) || "free"));
  for (const b of document.querySelectorAll("#try-tabs [data-view]")) {
    b.onclick = () => {
      const v = b.dataset.view;
      history.replaceState(null, "", v === "free" ? location.pathname : `#${v}`);
      setView(v);
    };
  }

  // ---- 題目卡 ----
  function paint() {
    const target = $("pr-target");
    const it = item();
    if (!typing() || !it) {
      target.replaceChildren();
      $("pr-gloss").textContent = "";
      $("pr-ref").textContent = "";
      paintMeta();
      return;
    }
    const poj = isPoj();
    const g = last ?? { marks: [] };
    const curAt = g.marks.length;
    const listen = view === "listen";
    target.replaceChildren(...it.slots.map((s, i) => {
      const reading = readingOf(s, poj);
      const c = el("span", "cell");
      if (view === "exam") {
        if (i < curAt) c.classList.add("filled");
      } else if (g.marks[i]) c.classList.add(g.marks[i]);
      else if (i === curAt && !revealed) c.classList.add("cur");
      const shown = s.h ?? (view === "exam" ? s.src : reading ?? s.src);
      // 聽寫：拍著的格才現字，揭曉了後全部現
      c.append(el("b", null, !listen || revealed || g.marks[i] === "ok" ? shown : "＿"));
      if (s.h != null && (view === "practice" || (listen && revealed))) c.append(el("i", null, reading ?? "　"));
      return c;
    }));
    if (g.extra) target.append(el("span", "cell bad extra", `＋${g.extra}`));
    const showGloss = !listen || revealed || $("pr-hint-hoa").checked;
    $("pr-gloss").textContent = it.gloss && showGloss ? `華語：${it.gloss}` : it.roman ? `原文：${it.text}` : "";
    $("pr-ref").textContent = it.autoReading && view === "practice" ? "讀音是自動標音，可能有誤。" : "";
    if (listen) {
      $("pr-ref").textContent = revealed
        ? `${g.done ? "全對！" : `拍著 ${g.correct ?? 0}／${it.slots.length} 字。`}Enter 下一句。`
        : "聽音檔，拍你聽著的句（漢羅抑是羅馬字攏會使）；Enter 揭曉答案。";
    }
    if (it.roman && view === "practice") showRefHan(it);
    paintMeta();
  }

  function showRefHan(it) {
    if (it.refHan) {
      $("pr-ref").textContent = `參考漢羅（自動轉寫，可能有誤）：${it.refHan}`;
      return;
    }
    $("pr-ref").textContent = "參考漢羅轉寫中…";
    refHanFor(it.text).then((h) => {
      it.refHan = h;
      if (item() === it) $("pr-ref").textContent = `參考漢羅（自動轉寫，可能有誤）：${h}`;
    }, () => { if (item() === it) $("pr-ref").textContent = ""; });
  }

  function paintMeta() {
    const title = $("pr-title");
    title.replaceChildren();
    if (view === "exam") {
      if (exam && exam.i < EXAM_SIZE) $("pr-pos").textContent = `考試 第 ${exam.i + 1}／${EXAM_SIZE} 題・干焦看漢羅，Enter 交這題`;
      else $("pr-pos").textContent = "";
      return;
    }
    if (!src) {
      $("pr-pos").textContent = "";
      return;
    }
    if (src.url) {
      const a = el("a", null, src.title);
      a.href = src.url;
      a.target = "_blank";
      a.rel = "noopener";
      title.append(a);
    } else title.append(el("span", null, src.title));
    title.append(el("small", null, `（${src.license}）`));
    $("pr-pos").textContent = `第 ${idx + 1}／${src.items.length} 句`;
  }

  const msg = (text, retry) => {
    const m = $("pr-msg");
    m.replaceChildren(el("span", null, text ?? ""));
    if (retry) {
      const b = el("button", "mode", "重試");
      b.type = "button";
      b.onclick = retry;
      m.append(b);
    }
  };

  // ---- 練習流程 ----
  function startSource(s, { resume = true } = {}) {
    src = s;
    sessionId = null;
    idx = 0;
    if (isRandom(s)) idx = Math.floor(Math.random() * s.items.length);
    else if (resume && s.key) {
      const p = records.getProgress(s.key);
      if (p && p.i < s.items.length) idx = p.i;
    }
    $("pr-restart").classList.toggle("hidden", !(!isRandom(s) && idx > 0));
    if (!s.items.length) msg("這篇揣無通練習的句。");
    else msg("");
    goTo(idx);
  }

  function goTo(i) {
    if (!src?.items.length) return;
    idx = Math.max(0, Math.min(i, src.items.length - 1));
    last = null;
    tStart = null;
    everBad = new Set();
    revealed = false;
    clearOut();
    paint();
    focusEditor();
    if (view === "listen") play();
  }

  // 聽寫音檔：換句自動播（瀏覽器擋自動播放就請伊家己按）
  function play(rate = 1) {
    const it = item();
    if (view !== "listen" || !it?.audio) return;
    const a = $("pr-audio");
    if (a.dataset.src !== it.audio) {
      a.src = it.audio;
      a.dataset.src = it.audio;
    }
    a.playbackRate = rate;
    a.currentTime = 0;
    a.play().then(() => msg(""), () => msg("按「▶ 播放」聽音檔。"));
  }
  $("pr-play").onclick = () => { play(1); focusEditor(); };
  $("pr-slow").onclick = () => { play(0.75); focusEditor(); };
  $("pr-hint-hoa").onchange = () => { paint(); focusEditor(); };

  // 聽寫題庫：教典例句（listen.json）抑是《讀文章蓋趣味》的文章詞彙（/read/ 原音）
  function loadListenSelected() {
    const sel = $("pr-listen-src");
    if (sel.value !== "articles") return withLoading("聽寫題庫載入中…", loadListen);
    return withLoading("文章詞彙載入中…", () => articleVocabSource(sel.dataset.article || null));
  }
  $("pr-listen-src").onchange = () => {
    $("pr-listen-src").dataset.article = "";
    loadListenSelected();
  };

  function nextItem() {
    if (!src) return;
    if (isRandom(src)) goTo(Math.floor(Math.random() * src.items.length));
    else if (idx + 1 < src.items.length) goTo(idx + 1);
    else {
      msg("這篇練了矣！揀別篇抑是「從頭開始」。");
      $("pr-restart").classList.remove("hidden");
    }
  }

  // cardIdx：這句愛加入弱點複習的格
  function record(g, cardIdx = everBad) {
    const it = item();
    if (!it) return;
    if (!sessionId) sessionId = records.startSession(view, { kind: src.kind, title: src.title, url: src.url });
    records.addSentence(sessionId, { slots: it.slots.length, correct: g.correct, ms: tStart ? Date.now() - tStart : 0 });
    if (src.key && !isRandom(src)) records.setProgress(src.key, idx + 1, src.items.length);
    addCards(it, cardIdx);
  }

  function reveal(g) {
    const it = item();
    revealed = true;
    last = g;
    const missed = new Set(everBad);
    it.slots.forEach((_, i) => { if (g.marks[i] !== "ok") missed.add(i); });
    record(g, missed);
    study.record("listen", { n: 1, correct: g.done ? 1 : 0 });
    if (g.done) {
      $("pr-card").classList.add("flash");
      setTimeout(() => $("pr-card").classList.remove("flash"), FLASH_MS);
    }
    paint();
  }

  function update(text) {
    if (!typing() || locked || !item() || (view === "listen" && revealed)) return;
    if (!tStart && text) tStart = Date.now();
    if (view === "exam" && !tStart) return;
    if (view === "exam" && exam?.t0 == null && text) exam.t0 = Date.now();
    last = grade(item().slots, text, keysFor(item()));
    if (view !== "exam") last.marks.forEach((m, i) => { if (m === "bad") everBad.add(i); });
    if (view === "listen" && last.done) return reveal(last);
    paint();
    if (view === "practice" && last.done) {
      record(last);
      locked = true;
      $("pr-card").classList.add("flash");
      const flashView = view;
      setTimeout(() => {
        $("pr-card").classList.remove("flash");
        locked = false;
        if (view === flashView) nextItem(); // 閃爍當中切去別个畫面就莫跳題
      }, FLASH_MS);
    }
  }

  function submit() {
    if (view === "practice") {
      if (!item() || locked) return;
      const g = last ?? grade(item().slots, out.textContent, keysFor(item()));
      if (out.textContent.trim()) record(g);
      nextItem();
    } else if (view === "listen") {
      if (!item()) return;
      if (revealed) nextItem();
      else reveal(grade(item().slots, out.textContent, keysFor(item())));
    } else if (view === "exam" && exam && exam.i < EXAM_SIZE) {
      const it = item();
      const g = grade(it.slots, out.textContent);
      exam.answers.push({ g, ms: tStart ? Date.now() - tStart : 0 });
      exam.i++;
      last = null;
      tStart = null;
      clearOut();
      if (exam.i >= EXAM_SIZE) finishExam();
      else paint();
    }
  }

  // ---- 來源揀選 ----
  async function withLoading(text, fn) {
    const token = ++loadToken;
    msg(text);
    try {
      const s = await fn();
      if (token === loadToken && s) startSource(s);
    } catch (e) {
      if (token === loadToken) msg(e.message || String(e), () => withLoading(text, fn));
    }
  }
  const needDict = async () => {
    if (charKeys) return;
    msg("詞典載入中…（第一擺約 8 MB）");
    try {
      ({ charKeys } = await loadDictBundle());
    } catch {
      throw new Error("詞典載入失敗，請重新整理");
    }
  };

  function chooseSource(kind) {
    for (const id of ["pr-wiki-box", "pr-book-box", "pr-custom-box", "pr-article-box", "pr-again"]) $(id).classList.add("hidden");
    if (kind === "bank") withLoading("例句庫載入中…", loadBank);
    else if (kind === "words") withLoading("詞典載入中…（第一擺約 8 MB）", loadWords);
    else if (kind === "wp-random") {
      $("pr-again").classList.remove("hidden");
      withLoading("維基百科揣文章中…", async () => { await needDict(); return randomWikipediaFeatured(); });
    } else if (kind === "wp-article") {
      $("pr-wiki-box").classList.remove("hidden");
      $("pr-wiki").focus();
    } else if (kind === "ws-book") {
      $("pr-book-box").classList.remove("hidden");
      loadBooks();
    } else if (kind === "article") {
      $("pr-article-box").classList.remove("hidden");
      initArticlePicker();
    } else if (kind === "custom") {
      $("pr-custom-box").classList.remove("hidden");
      if (!$("pr-custom").value) $("pr-custom").value = localStorage.getItem(CUSTOM_KEY) ?? "";
      $("pr-custom").focus();
    }
  }
  $("pr-source").onchange = () => chooseSource($("pr-source").value);
  $("pr-again").onclick = () => chooseSource("wp-random");
  $("pr-wiki-go").onclick = () => {
    const v = $("pr-wiki").value;
    withLoading("維基載入中…", async () => { await needDict(); return wikiArticle(v); });
  };
  $("pr-wiki").onkeydown = (e) => { if (e.key === "Enter") $("pr-wiki-go").click(); };
  $("pr-custom-go").onclick = () => {
    const v = $("pr-custom").value;
    if (!v.trim()) return msg("請先貼一篇文章。");
    withLoading("分析文章中…", async () => { await needDict(); return fromCustom(v); });
  };

  // 《讀文章蓋趣味》（教育部 59 篇）：揀篇練習；文章的原音會當聽全文
  async function initArticlePicker() {
    const sel = $("pr-article");
    if (sel.options.length > 1) return;
    msg("文章清單載入中…");
    try {
      const [{ articles }] = await loadArticleData();
      const groups = new Map();
      for (const a of articles ?? []) {
        const g = `第 ${a.book} 冊・${a.category}`;
        if (!groups.has(g)) groups.set(g, []);
        groups.get(g).push(a);
      }
      sel.replaceChildren(el("option", null, "— 揀一篇 —"), ...[...groups].map(([label, as]) => {
        const g = el("optgroup");
        g.label = label;
        for (const a of as) {
          const o = el("option", null, a.title);
          o.value = a.id;
          g.append(o);
        }
        return g;
      }));
      sel.options[0].value = "";
      msg("");
    } catch (e) {
      msg(e.message || String(e), initArticlePicker);
    }
  }
  $("pr-article").onchange = () => {
    const id = $("pr-article").value;
    if (id) openArticle(id);
  };
  function openArticle(id) {
    $("pr-article").value = id;
    return withLoading("文章載入中…", async () => {
      await needDict();
      return articleSource(id);
    }).finally(() => { $("pr-article-play").classList.toggle("hidden", !src?.audio); });
  }
  $("pr-article-play").onclick = () => {
    if (!src?.audio) return;
    const a = $("pr-audio");
    if (a.dataset.src !== src.audio) {
      a.src = src.audio;
      a.dataset.src = src.audio;
    }
    a.currentTime = 0;
    a.play().then(() => msg(""), () => msg("按「▶ 聽全文」播音檔。"));
  };

  // 維基文庫：冊 → （子頁 → …）→ 章
  async function loadBooks() {
    const sel = $("pr-book");
    if (sel.options.length > 1) return;
    msg("維基文庫冊單載入中…");
    const books = await wikisourceBooks();
    sel.replaceChildren(el("option", null, "— 揀一本冊 —"), ...books.map((b) => {
      const o = el("option", null, b);
      o.value = b;
      return o;
    }));
    sel.options[0].value = "";
    msg("");
  }
  $("pr-book").onchange = () => { if ($("pr-book").value) openWsPage($("pr-book").value, []); };

  function crumbs(trail) {
    const c = $("pr-crumbs");
    c.replaceChildren(...trail.map((t, i) => {
      const b = el("button", "crumb", t.split("/").pop());
      b.type = "button";
      b.onclick = () => openWsPage(t, trail.slice(0, i));
      return b;
    }));
  }

  async function openWsPage(title, trail) {
    const token = ++loadToken;
    msg("維基文庫載入中…");
    try {
      const { canonical, children } = await wikisourceChildren(title);
      if (token !== loadToken) return;
      const here = [...trail, canonical];
      crumbs(here);
      const list = $("pr-chapters");
      if (children.length) {
        list.replaceChildren(...children.map((t) => {
          const b = el("button", "chap", t.slice(canonical.length + 1));
          b.type = "button";
          b.onclick = () => openWsPage(t, here);
          return b;
        }));
        msg("揀一章：");
        return;
      }
      await needDict();
      const page = await wikisourcePage(canonical);
      if (token !== loadToken) return;
      if (page.chapters.length === 1) {
        list.replaceChildren();
        startSource(wikisourceChapter(page, page.chapters[0]));
        return;
      }
      list.replaceChildren(...page.chapters.map((ch) => {
        const b = el("button", "chap", ch.name);
        b.type = "button";
        b.onclick = () => { startSource(wikisourceChapter(page, ch)); };
        return b;
      }));
      msg("揀一章：");
    } catch (e) {
      if (token === loadToken) msg(e.message || String(e), () => openWsPage(title, trail));
    }
  }

  $("pr-prev").onclick = () => { goTo(idx - 1); };
  $("pr-next").onclick = () => { nextItem(); };
  $("pr-restart").onclick = () => {
    if (!src) return;
    if (src.key) records.setProgress(src.key, 0, src.items.length);
    $("pr-restart").classList.add("hidden");
    msg("");
    goTo(0);
  };

  // ---- 考試 ----
  function paintExamIdle() {
    if (!exam || exam.i >= EXAM_SIZE) {
      $("pr-exam-start").classList.remove("hidden");
      if (!exam) $("pr-result").replaceChildren();
    }
  }
  $("pr-exam-go").onclick = async () => {
    msg("例句庫載入中…");
    try {
      const bank = await loadBank();
      const pool = bank.items.filter((it) => it.slots.length >= 4 && it.slots.length <= 16);
      const items = sampleWithoutReplacement(pool, EXAM_SIZE);
      exam = { items, i: 0, answers: [], t0: null };
      msg("");
      $("pr-exam-start").classList.add("hidden");
      $("pr-result").replaceChildren();
      last = null;
      tStart = null;
      clearOut();
      paint();
      focusEditor();
    } catch (e) {
      msg(e.message, () => $("pr-exam-go").click());
    }
  };

  function finishExam() {
    const total = exam.items.reduce((a, it) => a + it.slots.length, 0);
    const correct = exam.answers.reduce((a, x) => a + x.g.correct, 0);
    const full = exam.answers.filter((x) => x.g.done).length;
    const ms = exam.answers.reduce((a, x) => a + x.ms, 0);
    const id = records.startSession("exam", { kind: "bank", title: "考試 10 句", url: null });
    exam.items.forEach((it, i) => records.addSentence(id, { slots: it.slots.length, correct: exam.answers[i].g.correct, ms: exam.answers[i].ms }));
    exam.items.forEach((it, i) => addCards(it, it.slots.map((_, k) => k).filter((k) => exam.answers[i].g.marks[k] !== "ok")));

    const box = $("pr-result");
    const head = el("div", "res-head");
    head.append(
      el("strong", null, `正確率 ${pct(total ? correct / total : 0)}`),
      el("span", null, `　${correct}／${total} 字・全對 ${full}／${EXAM_SIZE} 句・用時 ${fmtTime(ms)}`),
    );
    const rows = exam.items.map((it, i) => {
      const g = exam.answers[i].g;
      const row = el("div", "res-row");
      const cells = el("div", "res-cells");
      it.slots.forEach((s, k) => cells.append(el("span", `cell ${g.marks[k] === "ok" ? "ok" : "bad"}`, s.h ?? s.src)));
      const reading = it.slots.map((s) => readingOf(s, isPoj()) ?? s.src).join(" ");
      row.append(cells, el("div", "res-reading", reading), el("div", "res-gloss", it.gloss ? `華語：${it.gloss}` : ""));
      return row;
    });
    const again = el("button", "mode", "閣考一擺");
    again.type = "button";
    again.onclick = () => $("pr-exam-go").click();
    const toPractice = el("button", "mode", "轉去練習");
    toPractice.type = "button";
    toPractice.onclick = () => document.querySelector('#try-tabs [data-view="practice"]').click();
    const actions = el("div", "res-actions");
    actions.append(again, toPractice);
    box.replaceChildren(head, ...rows, actions);
    paint();
  }

  // ---- 記錄 ----
  const KIND = { bank: "例句庫", words: "詞語", article: "讀文章", wikipedia: "維基百科", wikisource: "維基文庫", custom: "自訂", listen: "聽寫" };
  const MODE = { practice: "練習", listen: "聽寫", exam: "考試" };
  function paintRecords() {
    const s = records.summary();
    $("rec-summary").textContent = s.sessions
      ? `共 ${s.sessions} 場、${s.sentences} 句・正確率 ${pct(s.accuracy)}・平均 ${Math.round(s.cpm)} 字／分`
      : "猶無練習記錄。記錄干焦存佇你這台瀏覽器。";
    const body = $("rec-rows");
    body.replaceChildren(...records.list().slice(0, 50).map((x) => {
      const tr = el("tr");
      const when = new Date(x.at);
      const srcCell = el("td");
      const label = `${KIND[x.source?.kind] ?? ""}${x.source?.title ? `・${x.source.title}` : ""}`;
      if (x.source?.url) {
        const a = el("a", null, label);
        a.href = x.source.url;
        a.target = "_blank";
        a.rel = "noopener";
        srcCell.append(a);
      } else srcCell.textContent = label;
      tr.append(
        el("td", null, when.toLocaleString("zh-TW", { hour12: false })),
        el("td", null, MODE[x.mode] ?? "練習"),
        srcCell,
        el("td", null, String(x.sentences)),
        el("td", null, x.slots ? pct(x.correct / x.slots) : "—"),
        el("td", null, x.ms ? String(Math.round(x.correct / (x.ms / 60000))) : "—"),
      );
      return tr;
    }));
  }
  $("rec-export").onclick = () => {
    const blob = new Blob([records.exportJson()], { type: "application/json" });
    const a = el("a");
    a.href = URL.createObjectURL(blob);
    a.download = `phahtaibun-practice-${new Date().toISOString().slice(0, 10).replace(/-/g, "")}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  $("rec-clear").onclick = () => {
    if (!confirm("確定欲清除所有練習記錄？")) return;
    records.clear();
    paintRecords();
  };

  // 規頁連結：?article=<id> 直接練彼篇；?listen=articles／article:<id> 聽文章詞彙
  const params = new URLSearchParams(location.search);
  const listenParam = params.get("listen");
  if (listenParam === "articles" || listenParam?.startsWith("article:")) {
    const sel = $("pr-listen-src");
    sel.value = "articles";
    sel.dataset.article = listenParam === "articles" ? "" : listenParam.slice("article:".length);
  }
  const articleParam = params.get("article");
  if (articleParam) {
    $("pr-source").value = "article";
    initArticlePicker().then(() => openArticle(articleParam))
      .finally(() => { if (view === "free") setView("practice"); });
  }

  setView(location.hash.slice(1) || "free");

  return {
    update,
    submit,
    active: typing,
    refresh: paint,
  };
}
