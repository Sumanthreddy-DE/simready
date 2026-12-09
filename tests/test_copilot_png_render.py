"""Tests for the static colored-face PNG renderer (Day-11 option C).

Covers:
- ``color_for_score`` thresholds match the simready/ui/viz.py palette.
- ``_save_png`` writes a non-empty PNG given fake triangles (pure-mpl path,
  no OCC required).
- ``analyze_geometry`` attaches an ``image_path`` when the renderer returns a
  path (renderer monkeypatched so the test runs without OCC + mpl backends).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from simready.copilot import png_render, tools


def test_color_for_score_thresholds() -> None:
    assert png_render.color_for_score(0.0) == png_render._GREEN
    assert png_render.color_for_score(0.39) == png_render._GREEN
    assert png_render.color_for_score(0.4) == png_render._AMBER
    assert png_render.color_for_score(0.74) == png_render._AMBER
    assert png_render.color_for_score(0.75) == png_render._RED
    assert png_render.color_for_score(1.0) == png_render._RED


def test_save_png_writes_file(tmp_path: Path) -> None:
    pytest.importorskip("PIL")
    out = tmp_path / "render.png"
    tris = [
        [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.5, 1.0, 0.0)],
        [(0.0, 0.0, 1.0), (1.0, 0.0, 1.0), (0.5, 1.0, 1.0)],
    ]
    colors = [png_render._GREEN, png_render._RED]
    result = png_render._save_png(tris, colors, out, width=400, height=300)
    assert result == out
    assert out.exists()
    assert out.stat().st_size > 200  # nontrivial PNG (header + IDAT)


def test_save_png_returns_none_on_empty_tris(tmp_path: Path) -> None:
    pytest.importorskip("PIL")
    out = tmp_path / "empty.png"
    assert png_render._save_png([], [], out, width=400, height=300) is None
    assert not out.exists()


def test_project_isometric_is_deterministic() -> None:
    # Same input -> same output; different points -> distinct projections.
    p1 = png_render._project_isometric((1.0, 2.0, 3.0))
    p2 = png_render._project_isometric((1.0, 2.0, 3.0))
    p3 = png_render._project_isometric((1.0, 2.0, 4.0))
    assert p1 == p2
    assert p1 != p3
    # Depth must move when z moves.
    assert p1[2] != p3[2]


def test_analyze_geometry_attaches_image_path(monkeypatch, tmp_path: Path) -> None:
    """``analyze_geometry`` should expose ``image_path`` in the slim summary
    when the renderer returns a path. Pipeline is stubbed to avoid OCC."""
    step = tmp_path / "fake.step"
    step.write_text("dummy")
    fake_png = tmp_path / "fake.png"
    fake_png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)

    def _fake_analyze(path: str, timeout: int = 120) -> dict:
        return {
            "status": "ReviewRecommended",
            "complexity": "moderate",
            "score": {"overall": 70.0, "label": "Yellow"},
            "geometry": {"face_count": 5, "edge_count": 15, "solid_count": 1},
            "bodies": [{"face_count": 5}],
            "findings": [],
            "combined_per_face_scores": {0: 0.1, 1: 0.5, 2: 0.9},
            "ml": {"available": False},
            "elapsed_seconds": 0.0,
        }

    def _fake_render(step_path, per_face_scores, out_dir, **kwargs):
        assert per_face_scores == {0: 0.1, 1: 0.5, 2: 0.9}
        return fake_png

    monkeypatch.setattr(tools, "analyze_file_safe", _fake_analyze)
    monkeypatch.setattr(png_render, "render_face_score_png", _fake_render)
    # tools._maybe_render_png imports render lazily — patch the symbol it imports.
    monkeypatch.setattr(
        "simready.copilot.png_render.render_face_score_png", _fake_render
    )

    result = tools.analyze_geometry(str(step))
    assert result["image_path"] == str(fake_png)


def test_analyze_geometry_render_disabled(monkeypatch, tmp_path: Path) -> None:
    """When ``render_image=False`` the slim summary must not include ``image_path``."""
    step = tmp_path / "fake.step"
    step.write_text("dummy")

    def _fake_analyze(path: str, timeout: int = 120) -> dict:
        return {
            "status": "SimulationReady",
            "complexity": "simple",
            "score": {"overall": 95.0, "label": "Green"},
            "geometry": {"face_count": 1, "edge_count": 3, "solid_count": 1},
            "bodies": [{"face_count": 1}],
            "findings": [],
            "combined_per_face_scores": {0: 0.0},
            "ml": {"available": False},
            "elapsed_seconds": 0.0,
        }

    monkeypatch.setattr(tools, "analyze_file_safe", _fake_analyze)
    result = tools.analyze_geometry(str(step), render_image=False)
    assert "image_path" not in result


def test_analyze_geometry_render_missing_silently(monkeypatch, tmp_path: Path) -> None:
    """If the renderer returns None (no OCC or empty tess), ``image_path`` is omitted."""
    step = tmp_path / "fake.step"
    step.write_text("dummy")

    def _fake_analyze(path: str, timeout: int = 120) -> dict:
        return {
            "status": "SimulationReady",
            "complexity": "simple",
            "score": {"overall": 95.0, "label": "Green"},
            "geometry": {"face_count": 1, "edge_count": 3, "solid_count": 1},
            "bodies": [{"face_count": 1}],
            "findings": [],
            "combined_per_face_scores": {},
            "ml": {"available": False},
            "elapsed_seconds": 0.0,
        }

    monkeypatch.setattr(tools, "analyze_file_safe", _fake_analyze)
    monkeypatch.setattr(
        "simready.copilot.png_render.render_face_score_png",
        lambda **kw: None,
    )
    result = tools.analyze_geometry(str(step))
    assert "image_path" not in result


# --- site item simready-face-render-all-green ---
# A face flagged by a rule check must not render green: the UI caption reads
# "green=clean, amber=warn, red=critical". On small_feature_hole.step the
# flagged hole face fused to ~0.32 (rule 0.333, ML ~0.3), under the 0.4 amber cut.


def test_color_for_face_flagged_face_is_never_green() -> None:
    assert png_render.color_for_face(0.32, 0.333) == png_render._AMBER
    assert png_render.color_for_face(0.0, 0.1) == png_render._AMBER


def test_color_for_face_keeps_combined_colour_otherwise() -> None:
    assert png_render.color_for_face(0.32, 0.0) == png_render._GREEN
    assert png_render.color_for_face(0.5, 0.0) == png_render._AMBER
    assert png_render.color_for_face(0.8, 0.3) == png_render._RED


def test_extract_colours_use_rule_scores_for_flagged_faces() -> None:
    """Pure check of the per-face colour lookup used by ``_extract_triangles``."""
    combined = {0: 0.18, 6: 0.32}
    rule = {6: 0.333}
    assert png_render._face_colour(0, combined, rule) == png_render._GREEN
    assert png_render._face_colour(6, combined, rule) == png_render._AMBER
    # String keys (JSON round-trip) resolve too.
    assert png_render._face_colour(6, {"6": 0.32}, {"6": 0.333}) == png_render._AMBER


def test_analyze_geometry_passes_rule_scores_to_renderer(monkeypatch, tmp_path: Path) -> None:
    step = tmp_path / "fake.step"
    step.write_text("dummy")
    fake_png = tmp_path / "fake.png"
    fake_png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
    seen: dict = {}

    def _fake_analyze(path: str, timeout: int = 120) -> dict:
        return {
            "status": "ReviewRecommended",
            "score": {"overall": 84.3, "label": "ReviewRecommended"},
            "geometry": {"face_count": 7, "edge_count": 30, "solid_count": 1},
            "findings": [
                {"check": "SmallFeatures", "severity": "Minor"},
                {"check": "SmallFilletsOrHoles", "severity": "Minor"},
            ],
            "per_face_scores": {6: 0.333},
            "combined_per_face_scores": {i: 0.18 for i in range(6)} | {6: 0.32},
            "ml": {"available": True},
        }

    def _fake_render(step_path, per_face_scores, out_dir, **kwargs):
        seen.update(kwargs)
        return fake_png

    monkeypatch.setattr(tools, "analyze_file_safe", _fake_analyze)
    monkeypatch.setattr("simready.copilot.png_render.render_face_score_png", _fake_render)
    tools.analyze_geometry(str(step), heal_step=False)
    assert seen.get("rule_face_scores") == {6: 0.333}


def test_save_png_marks_tiny_flagged_faces(tmp_path: Path) -> None:
    """A flagged face too small to see gets a ring marker in its colour."""
    pytest.importorskip("PIL")
    from PIL import Image

    big = [[(0.0, 0.0, 0.0), (100.0, 0.0, 0.0), (0.0, 100.0, 0.0)]]
    tiny = [[(50.0, 20.0, 1.0), (50.2, 20.0, 1.0), (50.0, 20.2, 1.0)]]
    out = png_render._save_png(
        big + tiny,
        [png_render._GREEN, png_render._RED],
        tmp_path / "marker.png",
        width=400,
        height=300,
        face_ids=[0, 1],
    )
    red = (238, 68, 68)
    red_px = sum(1 for px in Image.open(out).convert("RGB").getdata() if px == red)
    assert red_px > 50  # the face itself is ~1 px; the inner ring is ~80 px


def test_save_png_no_marker_for_green_or_large_faces(tmp_path: Path) -> None:
    pytest.importorskip("PIL")
    from PIL import Image

    big = [[(0.0, 0.0, 0.0), (100.0, 0.0, 0.0), (0.0, 100.0, 0.0)]]
    tiny = [[(50.0, 20.0, 1.0), (50.2, 20.0, 1.0), (50.0, 20.2, 1.0)]]
    out = png_render._save_png(
        big + tiny,
        [png_render._RED, png_render._GREEN],
        tmp_path / "plain.png",
        width=400,
        height=300,
        face_ids=[0, 1],
    )
    green = (33, 197, 94)
    green_px = sum(1 for px in Image.open(out).convert("RGB").getdata() if px == green)
    assert green_px < 20


@pytest.mark.occ
def test_render_small_feature_hole_is_not_all_green(shim_check_names, tmp_path: Path) -> None:
    """End to end for the site item: checks -> fusion -> PNG pixels.

    ML is fixed at 0.285 per face, which reproduces the 2026-11-14 screenshot
    score of 84.3 (90 - 20 * 0.285) without torch.
    """
    pytest.importorskip("PIL")
    from PIL import Image

    from simready.checks import run_essential_checks_detailed
    from simready.ml.combiner import score_report
    from simready.parser import parse_geometry
    from simready.validator import validate_step_file

    step = "tests/data/small_feature_hole.step"
    shape = validate_step_file(step).shape
    checks = run_essential_checks_detailed(shape, parse_geometry(shape))
    fusion = score_report(checks.findings, checks.per_face, {i: 0.285 for i in range(7)}, ml_available=True)
    assert round(fusion.overall_score, 1) == 84.3

    out = png_render.render_face_score_png(
        step, fusion.combined_per_face, tmp_path, rule_face_scores=checks.per_face, width=400, height=300
    )
    assert out is not None
    pixels = list(Image.open(out).convert("RGB").getdata())
    amber = (245, 158, 10)
    amber_share = sum(1 for px in pixels if px == amber) / sum(1 for px in pixels if px != (255, 255, 255))
    assert amber_share > 0.2
    # The hole wall is tiny and flagged, so it gets a dark marker ring.
    assert sum(1 for px in pixels if px == png_render._MARKER_EDGE) > 50


@pytest.mark.occ
def test_render_uses_the_healed_shape_like_the_pipeline(monkeypatch, tmp_path: Path) -> None:
    """Face indices in the report come from the healed shape; the render must use it too."""
    from simready import occ_compat

    if not occ_compat.OCC_AVAILABLE:
        pytest.skip("OCC unavailable")
    calls = []
    real_heal = png_render.heal_shape

    def _spy(shape, *args, **kwargs):
        calls.append(shape)
        return real_heal(shape, *args, **kwargs)

    monkeypatch.setattr(png_render, "heal_shape", _spy)
    out = png_render.render_face_score_png("tests/data/small_feature_hole.step", {}, tmp_path, width=200, height=150)
    assert out is not None
    assert len(calls) == 1


def test_save_png_no_marker_for_hidden_flagged_face(tmp_path: Path) -> None:
    """A flagged face fully behind another face gets no ring pointing through the solid."""
    pytest.importorskip("PIL")
    from PIL import Image

    front = [[(0.0, 0.0, 10.0), (100.0, 0.0, 10.0), (0.0, 100.0, 10.0)]]
    hidden = [[(20.0, 20.0, -10.0), (20.2, 20.0, -10.0), (20.0, 20.2, -10.0)]]
    # Painter's order is by depth: confirm which one is drawn last.
    near = png_render._project_isometric(front[0][0])[2] > png_render._project_isometric(hidden[0][0])[2]
    assert near
    out = png_render._save_png(
        front + hidden,
        [png_render._GREEN, png_render._RED],
        tmp_path / "hidden.png",
        width=400,
        height=300,
        face_ids=[0, 1],
    )
    pixels = list(Image.open(out).convert("RGB").getdata())
    assert png_render._MARKER_EDGE not in pixels
