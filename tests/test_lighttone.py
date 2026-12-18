"""Tests for light-tone (輕聲) rules extraction."""

import io

from scripts.parse_lighttone import parse_lighttone_csv


class TestParseLighttone:
    """Parse khin1siann1 light-tone CSV."""

    @staticmethod
    def sample_csv():
        return "臺羅,漢字,分連不處理\n--guá,我,分寫\n--mah,媽,連寫\n--ê,的,不處理\n--khí-lâi,起來,補語\n"

    def test_parse_returns_list(self):
        rules = parse_lighttone_csv(io.StringIO(self.sample_csv()))
        assert len(rules) == 4

    def test_rule_fields(self):
        rules = parse_lighttone_csv(io.StringIO(self.sample_csv()))
        first = rules[0]
        assert first["tl"] == "--guá"
        assert first["hanzi"] == "我"
        assert first["rule"] == "分寫"

    def test_complement_type(self):
        rules = parse_lighttone_csv(io.StringIO(self.sample_csv()))
        complement = next(r for r in rules if r["hanzi"] == "起來")
        assert complement["rule"] == "補語"


class TestSourceCorrections:
    """The upstream sheet lists `--tshut-lâi` as 出去 and `--tshut-khì` as 出來."""

    SWAPPED = "臺羅,漢字,分連不處理\n--tshut-lâi,出去,補語\n--tshut-khì,出來,補語\n"

    def test_parser_swaps_the_two_wrong_rows(self):
        rules = {r["tl"]: r["hanzi"] for r in parse_lighttone_csv(io.StringIO(self.SWAPPED))}
        assert rules == {"--tshut-lâi": "出來", "--tshut-khì": "出去"}

    def test_correct_rows_are_left_alone(self):
        text = "臺羅,漢字,分連不處理\n--tshut-lâi,出來,補語\n--lâi,來,補語\n"
        rules = {r["tl"]: r["hanzi"] for r in parse_lighttone_csv(io.StringIO(text))}
        assert rules == {"--tshut-lâi": "出來", "--lâi": "來"}

    def test_shipped_rules_agree(self):
        import json
        from pathlib import Path

        shipped = json.loads(
            (Path(__file__).parent.parent / "schema" / "lighttone_rules.json").read_text(encoding="utf-8")
        )
        rules = {r["tl"]: r["hanzi"] for r in shipped}
        assert rules["--tshut-lâi"] == "出來"
        assert rules["--tshut-khì"] == "出去"
