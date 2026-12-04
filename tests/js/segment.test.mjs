// 漢字分詞 segment()：最短路徑；語料片語延伸詞（f）加成本，袂使切破本典詞。
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { segment } from "../../docs/thak/js/dict.js?v=28";

const words = (segs) => segs.map((s) => s.han ?? s.s);
const core = (r) => ({ r: [r] });
const ext = (r) => ({ r: [r], src: "rime" });
const frag = (r) => ({ r: [r], src: "rime", f: 1 });

test("語料片語延伸詞袂使切破後壁的本典詞：嘛無人 → 嘛|無人", () => {
  const dict = { 嘛: core("ma7"), 嘛無: frag("ma7 bo5"), 無人: core("bo5 lang5"), 人: core("lang5") };
  assert.deepEqual(words(segment("嘛無人", dict)), ["嘛", "無人"]);
});

test("語料片語袂搶走本典詞的字：正月的上元 → 正月|的|上元", () => {
  const dict = { 正月: core("tsiann1 gueh8"), 的: core("e5"), 的上: frag("e5 siong7"), 上元: core("siong7 guan5"), 元: core("guan5") };
  assert.deepEqual(words(segment("正月的上元", dict)), ["正月", "的", "上元"]);
});

test("字典來的延伸詞無加成本，同詞數照舊揀頭前較長的：初七的、不同的", () => {
  const dict = { 初: core("tshe1"), 七: core("tshit4"), 初七: ext("tshe1 tshit4"), 七的: core("tshit4 e5"), 的: core("e5"),
    不: core("put4"), 同: core("tong5"), 不同: ext("put4 tong5"), 同的: core("tong5 e5") };
  assert.deepEqual(words(segment("初七的", dict)), ["初七", "的"]);
  assert.deepEqual(words(segment("不同的", dict)), ["不同", "的"]);
});

test("語料片語若會減兩詞以上猶原會用：的民眾（民、眾 詞典無）", () => {
  const dict = { 的: core("e5"), 的民眾: frag("e5 bin5 tsiong3") };
  assert.deepEqual(words(segment("的民眾", dict)), ["的民眾"]);
});

test("本典詞無衝突照舊揀上長的詞，讀音原樣", () => {
  const dict = { 食: core("tsiah8"), 飯: core("png7"), 食飯: core("tsiah8 png7") };
  const segs = segment("食飯", dict);
  assert.deepEqual(words(segs), ["食飯"]);
  assert.deepEqual(segs[0].readings, ["tsiah8 png7"]);
});

test("詞典無的字猶原切做單字 miss，前後的詞無受影響", () => {
  const segs = segment("食飯𠀾", { 食飯: core("tsiah8 png7") });
  assert.deepEqual(segs.map((s) => s.t), ["w", "miss"]);
  assert.deepEqual(words(segs), ["食飯", "𠀾"]);
});

test("公開轉換詞典實切：放袂落心、初七的、歸屬佇、展現出、不同的、的上元", () => {
  const dict = JSON.parse(readFileSync(new URL("../../docs/thak/data-public/dict.json", import.meta.url), "utf8"));
  const cut = (t) => words(segment(t, dict)).join("|");
  assert.equal(cut("放袂落心"), "放|袂|落心");
  assert.match(cut("六月初七的欲暗仔"), /初七\|的/);
  assert.match(cut("予人歸屬佇泰雅族"), /歸屬\|佇/);
  assert.match(cut("伊閣展現出當年的"), /展現\|出/);
  assert.match(cut("代表不同的字義"), /不同\|的/);
  assert.match(cut("正月十五的上元"), /的\|上元/);
});
