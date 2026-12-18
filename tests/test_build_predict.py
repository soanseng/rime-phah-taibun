"""預測下一个詞 (librime-predict) 的對照表: 詞→後一个詞次數, 句首 `$`, 剪枝佮輸出格式。"""

from scripts.build_predict import predict_counts, predict_lines


def test_counts_pair_each_word_with_the_word_that_follows_it():
    counts = predict_counts([["今仔日", "暗時", "欲"], ["暗時", "欲"]])
    assert counts["暗時"]["欲"] == 2
    assert counts["今仔日"]["暗時"] == 1
    assert "欲" not in counts  # a run's last word has no follower


def test_counts_use_dollar_for_what_starts_a_run():
    """Predictor 佇空白 (無 commit 歷史) 問 `$`; 一个 run 是無標點的一段, 頭一个詞就是起頭。"""
    counts = predict_counts([["我", "欲"], ["我", "去"], ["伊", "去"]])
    assert counts["$"] == {"我": 2, "伊": 1}


def test_counts_do_not_cross_runs():
    assert "伊" not in predict_counts([["我"], ["伊", "好"]]).get("我", {})


def test_lines_prune_rare_followers_and_cap_candidates_by_weight():
    counts = {"我": {"欲": 5, "去": 3, "來": 2, "有": 1}}
    lines = predict_lines(counts, min_count=2, max_candidates=2)
    assert lines == ["我\t欲\t5", "我\t去\t3"]


def test_lines_drop_keys_whose_followers_are_all_pruned():
    assert predict_lines({"我": {"欲": 1}}, min_count=2, max_candidates=5) == []
