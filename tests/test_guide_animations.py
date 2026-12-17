# ruff: noqa: RUF001, RUF002
"""使用手冊的操作動畫（docs/assets/img/guide/*.svg）：跟產生器同步、手冊有引用、減少動態時有靜態畫面。"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_guide_animations as anim  # noqa: E402


def test_animation_files_match_generator():
    """改了場景卻沒重跑產生器，手冊上的畫面就跟實測結果脫節。"""
    stale = [
        s.slug for s in anim.SCENES if (anim.OUT_DIR / f"{s.slug}.svg").read_text(encoding="utf-8") != anim.render(s)
    ]
    assert not stale, f"重跑 scripts/build_guide_animations.py：{stale}"


def test_every_animation_is_used_in_the_guide_with_alt_text():
    guide = (ROOT / "docs" / "user-guide.md").read_text(encoding="utf-8")
    for scene in anim.SCENES:
        match = re.search(rf"!\[([^\]]+)\]\(assets/img/guide/{scene.slug}\.svg\)", guide)
        assert match, f"user-guide.md 沒用到 {scene.slug}.svg（或沒有 alt 文字）"


def test_android_steps_animation_is_embedded_and_regenerated():
    scene = anim.STEP_SCENES[0]
    assert (anim.OUT_DIR / f"{scene.slug}.svg").read_text(encoding="utf-8") == anim.render_steps(scene)
    android = (ROOT / "docs" / "android.md").read_text(encoding="utf-8")
    assert re.search(rf"!\[[^\]]+\]\(assets/img/guide/{scene.slug}\.svg\)", android)


def test_reduced_motion_shows_the_final_frame_only():
    for scene in anim.SCENES:
        svg = anim.render(scene)
        assert "prefers-reduced-motion: reduce" in svg
        assert svg.count("a s") >= len(scene.states)
        assert svg.count(" fin") == 1, scene.slug
