# ruff: noqa: RUF001
"""台語台「台語新詞辭庫」(CC BY 4.0) snapshot + dictionary source rows.

The committed snapshot (scripts/taigitv_words.tsv) is the reviewable copy of
the site; `check` must flag any site change so a release never ships a stale
copy, and `entries` must turn every reading into its own 詞身份 (漢字, TL).
"""

import pytest

from scripts import taigitv_words as tw

ENTRY_TMPL = """
<div class="col-lg-4 mb-20">
  <div href="" class="btngaa w-100 h-100" style="background: #ffffff" >
    <div class="h3">
      <a href="https://www.taigitv.org.tw/taigi-words/{id}" title="{han}">{han}</a>
    </div>
    <div class="row">
      <div class="col-4 pr-0">音讀：</div>
      <div class="col-8 pl-0">
        {readings}
      </div>
    </div>
    <div class="row">
      <div class="col-4 pr-0">對應華語：</div>
      <div class="col-8 pl-0">
        <span class="">{hua}</span>
      </div>
    </div>
    <div class="pop-tag">{tags}</div>
  </div>
</div>
"""

READING_TMPL = """
<p class="eng mb-1">
  <span class="">{r} </span>
  <a class="taigi-words-voice-player" data-content="x.wav" href="" title="播放讀音"></a>
</p>
"""

TAG_TMPL = '<b><a href=" https://www.taigitv.org.tw/taigi-words/tag/52" title="#{t}">#{t}</a></b>'


def entry_html(id_, han, readings, hua, tags=()):
    return ENTRY_TMPL.format(
        id=id_,
        han=han,
        readings="".join(READING_TMPL.format(r=r) for r in readings),
        hua=hua,
        tags="".join(TAG_TMPL.format(t=t) for t in tags),
    )


def page_html(*entries):
    return '<html><div class="doc-con"><div class="s4-btng">' + "".join(entries) + "</div></div></html>"


class TestParsePage:
    def test_extracts_word_with_every_reading_and_tag(self):
        html = page_html(
            entry_html(2275, "趨過頭", ["tshu-kuè-thâu", "tshu-kè-thâu"], "滑離壘位", ["體育", "球類運動"]),
            entry_html(2388, "盜本壘", ["tō-pún-luí"], "盜本壘"),
        )
        words = tw.parse_page(html)
        assert words == [
            tw.Word(2275, "趨過頭", ("tshu-kuè-thâu", "tshu-kè-thâu"), "滑離壘位", ("體育", "球類運動")),
            tw.Word(2388, "盜本壘", ("tō-pún-luí",), "盜本壘", ()),
        ]

    def test_unescapes_html_entities(self):
        words = tw.parse_page(page_html(entry_html(1, "A&amp;B", ["a"], "甲&amp;乙")))
        assert words[0].han == "A&B"
        assert words[0].hua == "甲&乙"

    def test_page_past_the_end_has_no_words(self):
        assert tw.parse_page(page_html()) == []

    def test_unparseable_entry_block_fails_loudly(self):
        """A site redesign must stop the crawl, not silently drop words."""
        broken = '<div class="btngaa w-100"><div class="h3">no link</div></div>'
        with pytest.raises(ValueError):
            tw.parse_page(page_html(broken))


class TestFetchAll:
    def test_walks_pages_until_an_empty_one_and_dedups_by_id(self):
        pages = {
            1: page_html(entry_html(3, "新", ["sin"], "新")),
            # a word added mid-crawl shifts 3 onto page 2 as well
            2: page_html(entry_html(3, "新", ["sin"], "新"), entry_html(2, "舊", ["kū"], "舊")),
            3: page_html(),
        }
        requested = []

        def get(url):
            page = int(url.rsplit("=", 1)[1])
            requested.append(page)
            return pages[page]

        words = tw.fetch_all(get=get, delay=0)
        assert requested == [1, 2, 3]
        assert [w.id for w in words] == [2, 3]


class TestSnapshot:
    def test_round_trip_keeps_multi_readings_and_tags(self, tmp_path):
        words = [
            tw.Word(2, "粿仔", ("kué/ké-á",), "粿", ("飲食",)),
            tw.Word(1, "趨過頭", ("tshu-kuè-thâu", "tshu-kè-thâu"), "滑離壘位", ("體育", "球類運動")),
        ]
        path = tmp_path / "s.tsv"
        tw.write_snapshot(words, path)
        assert tw.read_snapshot(path) == sorted(words, key=lambda w: w.id)

    def test_diff_reports_added_removed_and_changed(self):
        old = [tw.Word(1, "a", ("a",), "甲", ()), tw.Word(2, "b", ("b",), "乙", ())]
        new = [tw.Word(1, "a", ("á",), "甲", ()), tw.Word(3, "c", ("c",), "丙", ())]
        added, removed, changed = tw.diff_snapshots(old, new)
        assert [w.id for w in added] == [3]
        assert [w.id for w in removed] == [2]
        assert [(o.id, n.readings) for o, n in changed] == [(1, ("á",))]


class TestCheckCommand:
    def snapshot(self, tmp_path, words):
        path = tmp_path / "s.tsv"
        tw.write_snapshot(words, path)
        return path

    def test_unchanged_site_passes(self, tmp_path, monkeypatch):
        words = [tw.Word(1, "a", ("a",), "甲", ())]
        path = self.snapshot(tmp_path, words)
        monkeypatch.setattr(tw, "fetch_all", lambda **_: list(words))
        assert tw.main(["check", "--snapshot", str(path)]) == 0

    def test_new_site_word_fails_the_check(self, tmp_path, monkeypatch, capsys):
        path = self.snapshot(tmp_path, [tw.Word(1, "a", ("a",), "甲", ())])
        site = [tw.Word(1, "a", ("a",), "甲", ()), tw.Word(2, "新詞", ("sin-sû",), "新詞", ())]
        monkeypatch.setattr(tw, "fetch_all", lambda **_: site)
        assert tw.main(["check", "--snapshot", str(path)]) == tw.EXIT_CHANGED
        assert "新詞" in capsys.readouterr().out

    def test_unreachable_site_is_distinct_from_a_change(self, tmp_path, monkeypatch):
        path = self.snapshot(tmp_path, [tw.Word(1, "a", ("a",), "甲", ())])

        def boom(**_):
            raise OSError("network down")

        monkeypatch.setattr(tw, "fetch_all", boom)
        assert tw.main(["check", "--snapshot", str(path)]) == tw.EXIT_UNREACHABLE


class TestBuildEntries:
    def test_each_reading_is_its_own_identity(self):
        entries, _ = tw.build_entries([tw.Word(1, "趨過頭", ("tshu-kuè-thâu", "tshu-kè-thâu"), "滑離壘位", ())])
        assert entries == [
            ("滑離壘位", "趨過頭", "tshu1 kue3 thau5"),
            ("滑離壘位", "趨過頭", "tshu1 ke3 thau5"),
        ]

    def test_hanlo_text_with_tone_nine_is_kept(self):
        entries, _ = tw.build_entries([tw.Word(1, "不死sa̋n-sín", ("put-sí sa̋n-sín",), "不死三振", ())])
        assert entries == [("不死三振", "不死sa̋n-sín", "put4 si2 san9 sin2")]

    def test_mandarin_parenthetical_note_is_dropped(self):
        entries, _ = tw.build_entries([tw.Word(1, "投手犯規", ("tâu-tshiú huān-kui",), "投手犯規（BK）", ())])
        assert entries[0][0] == "投手犯規"

    def test_unconvertible_readings_are_skipped_and_counted(self):
        words = [
            tw.Word(1, "粿仔", ("kué/ké-á",), "粿", ()),
            tw.Word(2, "救援勝", ("kiù-uān-sìng + kiù-uān-sòo",), "救援", ()),
            tw.Word(3, "盜本壘", ("tō-pún-luí",), "盜本壘", ()),
        ]
        entries, stats = tw.build_entries(words)
        assert [e[1] for e in entries] == ["盜本壘"]
        assert stats["skipped_invalid"] == 2

    def test_pure_romanisation_title_is_not_a_hanlo_candidate(self):
        entries, stats = tw.build_entries([tw.Word(1, "hí-tooh", ("hí-tooh",), "安打", ())])
        assert entries == []
        assert stats["skipped_title"] == 1

    def test_same_identity_from_two_words_is_written_once(self):
        words = [
            tw.Word(1, "曲球", ("khiok-kiû",), "曲球", ()),
            tw.Word(2, "曲球", ("khiok-kiû",), "彎曲球", ()),
        ]
        entries, _ = tw.build_entries(words)
        assert len(entries) == 1
