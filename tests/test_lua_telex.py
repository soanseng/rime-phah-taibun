"""Behavior tests for the Telex input normalizer."""

import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
LUA_EXECUTABLE = shutil.which("lua") or shutil.which("lua5.4") or shutil.which("lua5.3")

TONE_KEYS = {"1": "x", "2": "v", "3": "y", "4": "x", "5": "d", "7": "w", "8": "v", "9": "q"}


def _run_lua(script: str) -> str:
    if LUA_EXECUTABLE is None:
        pytest.skip("lua not found")
    result = subprocess.run([LUA_EXECUTABLE, "-"], input=script, capture_output=True, text=True, cwd=ROOT, check=False)
    assert result.returncode == 0, result.stderr
    return result.stdout


def _dictionary_syllables() -> Counter:
    """(base, tone digit) -> number of dictionary tokens using it."""
    syllables: Counter = Counter()
    in_data = False
    with (ROOT / "schema" / "phah_taibun.dict.yaml").open(encoding="utf-8") as dictionary:
        for line in dictionary:
            if not in_data:
                in_data = line.strip() == "..."
                continue
            fields = line.rstrip("\n").split("\t")
            if len(fields) < 2:
                continue
            for code in fields[1].split():
                match = re.fullmatch(r"([a-z]+)([1-9])", code)
                if match:
                    syllables[match.groups()] += 1
    return syllables


def test_telex_round_trips_dictionary_syllables():
    """Every real dictionary syllable typed with its Telex tone key must be Taigi.

    A missing final (iann/uann) makes Space commit raw letters and tone keys do
    nothing (2.7 % of dictionary tokens). The few dozen junk codes in the
    dictionary (bb, trx, ...) are tolerated below 0.1 % of tokens.
    """
    syllables = _dictionary_syllables()
    assert syllables, "dictionary should contain numbered syllables"
    rows = ",".join(f'{{"{base + TONE_KEYS[tone]}","{base + tone}","{base}"}}' for base, tone in sorted(syllables))
    out = _run_lua(
        f"""
package.path = "lua/?.lua;" .. package.path
local telex = require("phah_taibun_telex")
for _, s in ipairs({{{rows}}}) do
  if not (telex.is_taigi(s[1]) and telex.normalize(s[1]) == s[2]) then print(s[3] .. " " .. s[2]) end
end
"""
    )
    failed = Counter()
    for line in out.splitlines():
        base, coded = line.split()
        failed[base] += syllables[(base, coded[len(base) :])]
    total = sum(syllables.values())
    assert sum(failed.values()) / total < 0.001, failed.most_common(10)
    for final in ("iann", "uann"):
        assert not [base for base in failed if base.endswith(final)], failed.most_common(10)


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("khuann", "khuann"),
        ("khuanny", "khuann3"),
        ("kiannv", "kiann2"),
        ("guakhuann", "guakhuann"),
        ("suann", "suann"),
    ],
)
def test_telex_recognises_iann_and_uann_finals(typed, expected):
    out = _run_lua(
        f"""
package.path = "lua/?.lua;" .. package.path
local telex = require("phah_taibun_telex")
print(telex.is_taigi("{typed}"), telex.normalize("{typed}"))
"""
    )
    assert out.strip() == f"true\t{expected}"
