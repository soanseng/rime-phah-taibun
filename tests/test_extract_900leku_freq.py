"""900例句 TL → 數字調: 詞頻 key 愛佮字典 key 仝款, 詞頻才算會著。"""

from __future__ import annotations

import pytest

from scripts.extract_900leku_freq import unicode_tl_to_numeric


@pytest.mark.parametrize(
    ("tl", "expected"),
    [
        # 無調符的入聲 (-p/-t/-k/-h) 是第 4 調; 補 1 會變 kip1, 佮字典 kip4 對袂著
        ("ko-kip", "ko1-kip4"),
        ("beh", "beh4"),
        ("tsit-tiap-á", "tsit4-tiap4-a2"),
        ("tńg--khì--ah", "tng2--khi3--ah4"),
        # 無調符的舒聲是第 1 調
        ("ka-kī", "ka1-ki7"),
        ("i", "i1"),
        # 有調符照調符, 大寫、句讀保留
        ("Tsia̍h", "tsiah8"),
        ("lâng.", "lang5."),
    ],
)
def test_unicode_tl_to_numeric_tones(tl, expected):
    assert unicode_tl_to_numeric(tl) == expected
