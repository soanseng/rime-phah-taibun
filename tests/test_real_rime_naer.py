# ruff: noqa: RUF002
"""國教院 TAT_MOE 打字回歸基準 (真 librime): TL／POJ 免調連打, 第一候選棘輪。

基準句是 held-out 的國教院例句 (ID 雜湊 1/10, 無入詞頻), 每句拍兩擺:
TL 免調 (tsit-e-lang) 佮 POJ 免調 (chit-e-lang)。四个分數 (見
scripts/naer_typing_bench.py): tl_han / poj_han 第一候選漢字著,
tl_roman / poj_roman 全羅送出的讀音 (含聲調) 著。逐句攏送出,
所以基準方案關掉使用者詞典佮學習 filter (結果袂受句序影響)。逐个分數攏袂使比
tests/fixtures/naer_typing_baseline.json 低; 失敗訊息列出變差的句 ID。

原始句干焦佇 data/naer/ (申請條款毋予散布): 無檔案就 skip; 基線干焦存
ID、對錯佮命中率。刣掉基線檔就會照這擺結果重起基。
"""

from __future__ import annotations

import json

import pytest

from scripts.naer_typing_bench import corpus_tsv_lines, learning_off_patch, load_bench, rates, score, source_digest
from tests.test_real_rime import ROOT, _build_and_run, _find_runtime

pytestmark = pytest.mark.real_rime

NAER_XLSX = ROOT / "data" / "naer" / "apply-template.xlsx"
BASELINE_JSON = ROOT / "tests" / "fixtures" / "naer_typing_baseline.json"


@pytest.fixture(scope="module")
def naer_results(tmp_path_factory):
    if not NAER_XLSX.exists():
        pytest.skip(f"國教院語料無佇 {NAER_XLSX} (申請取得, 毋入 repo)")
    rows, coverage = load_bench(NAER_XLSX)
    corpus = tmp_path_factory.mktemp("naer") / "naer_bench.tsv"
    corpus.write_text("\n".join(corpus_tsv_lines(rows)) + "\n", encoding="utf-8")
    patch = learning_off_patch((ROOT / "schema" / "phah_taibun.schema.yaml").read_text(encoding="utf-8"))
    states = _build_and_run(_find_runtime(), tmp_path_factory, smoke_args=(str(corpus),), custom_patch=patch)
    return score(rows, states), coverage


def test_naer_typing_ratchet(naer_results):
    naer_results, coverage = naer_results
    current = rates(naer_results)
    share = round(coverage["eligible"] / coverage["held_out"], 4)
    covered = f"{coverage['eligible']}/{coverage['held_out']} held-out"
    print(f"\n國教院打字基準 {len(naer_results)} 句 (覆蓋 {covered}): {current}")
    digest = source_digest(NAER_XLSX)
    if not BASELINE_JSON.exists():
        BASELINE_JSON.write_text(
            json.dumps(
                {
                    "source_sha256": digest,
                    "rows": len(naer_results),
                    "coverage": coverage,
                    "rates": current,
                    "results": naer_results,
                },
                ensure_ascii=False,
                indent=1,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
        return
    baseline = json.loads(BASELINE_JSON.read_text(encoding="utf-8"))
    if baseline["source_sha256"] != digest:
        pytest.skip("data/naer 檔案佮基線無仝版 (刣掉基線檔重起基)")
    base_cov = baseline["coverage"]
    assert share >= round(base_cov["eligible"] / base_cov["held_out"], 4), f"覆蓋率降低: {coverage} < {base_cov}"
    assert set(baseline["results"]) == set(naer_results), "基準句變動: 抽樣規則抑語料改過"
    regressed = {k: (current[k], v) for k, v in baseline["rates"].items() if current[k] < v}
    flipped = {
        k: sorted(i for i, r in naer_results.items() if baseline["results"][i][k] and not r[k]) for k in regressed
    }
    assert not regressed, f"命中率退步 (現此, 基線): {regressed}; 變差的句: {flipped}"
