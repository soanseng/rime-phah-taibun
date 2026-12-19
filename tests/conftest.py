"""Shared test fixtures for rime-phah-taibun tests."""

import pytest

# 真引擎測試會使平行跑 (pytest-xdist: -n auto --dist loadgroup): 用仝一个部署 fixture 的測試
# 排做仝一組, 逐組佇一个 worker 部署、重放一擺。重的排頭前: 一个測試用著幾若个就照頭一个分組。
_REAL_RIME_FIXTURES = (
    "real_rime_articles",
    "real_rime_written",
    "real_rime_corpus",
    "real_rime_grammar",
    "naer_results",
    "real_rime_taigi_compounds",
    "predict_states",
    "real_rime_states",
)


def pytest_collection_modifyitems(config, items):
    if not config.pluginmanager.hasplugin("xdist"):
        return
    for item in items:
        if item.get_closest_marker("real_rime") is None:
            continue
        names = getattr(item, "fixturenames", ())
        group = next((name for name in _REAL_RIME_FIXTURES if name in names), item.nodeid)
        item.add_marker(pytest.mark.xdist_group(group))


@pytest.fixture
def taihoa_csv_content():
    """Sample 台華線頂 CSV content."""
    return (
        '\ufeff"DictWordID","PojUnicode","PojUnicodeOthers","PojInput","PojInputOthers",'
        '"HanLoTaibunPoj","KipUnicode","KipUnicodeOthers","KipInput","KipInputOthers",'
        '"HanLoTaibunKip","HoaBun"\n'
        '"1","á-bô","","a2-bo5","","á無","á-bô","","a2-bo5","","á無","不然"\n'
        '"5","à-lêng","","a3-leng5","","啞鈴","à-lîng","","a3-ling5","","啞鈴","小鎮"\n'
        '"6","ā-hó","","a7-ho2","","ā好","ā-hó","","a7-ho2","","ā好","怎好"\n'
    )


@pytest.fixture
def kip_with_alternates_csv():
    """CSV with (替) markers and slash-separated variants."""
    return (
        '\ufeff"DictWordID","PojUnicode","PojUnicodeOthers","PojInput","PojInputOthers",'
        '"HanLoTaibunPoj","KipUnicode","KipUnicodeOthers","KipInput","KipInputOthers",'
        '"HanLoTaibunKip","HoaBun"\n'
        '"100","chi̍t(替)","it","chit8(替)","it",'
        '"一","tsi̍t(替)","it","tsit8(替)","it","一","一"\n'
        '"200","chia̍h/si̍t","","chiah8/sit8","","食","tsia̍h/si̍t","","tsiah8/sit8","","食","吃"\n'
        '"300","kóng--ê","","kong2--e5","","講--ê","kóng--ê","","kong2--e5","","講--ê","所說的"\n'
    )
