import pytest

from simready.checks import (
    CheckResult,
    THIN_SOLID_ASPECT_RATIO,
    check_short_edges,
    check_thin_solid,
    run_essential_checks,
    run_essential_checks_detailed,
    summarize_findings,
)
from simready.parser import parse_geometry
from simready.validator import validate_step_file


def test_essential_checks_clean_box(valid_step_file):
    validation = validate_step_file(valid_step_file)
    assert validation.is_valid is True

    geometry = parse_geometry(validation.shape)
    findings = run_essential_checks(validation.shape, geometry)
    check_names = {finding["check"] for finding in findings}

    assert "DegenerateGeometry" not in check_names
    assert "NonManifoldEdges" not in check_names
    assert "OpenBoundaries" not in check_names
    assert "ShortEdges" not in check_names


def test_short_edge_check_on_fake_summary():
    class FakeShape:
        pass

    class FakeSummary:
        bounding_box = {
            "xmin": 0.0,
            "ymin": 0.0,
            "zmin": 0.0,
            "xmax": 100.0,
            "ymax": 1.0,
            "zmax": 1.0,
        }

    result = check_short_edges(FakeShape(), FakeSummary())
    assert isinstance(result, CheckResult)
    assert result.findings == []
    assert result.per_face == {}


@pytest.mark.occ
def test_thin_plate_flags_thin_walls():
    validation = validate_step_file("tests/data/thin_plate.step")
    geometry = parse_geometry(validation.shape)
    findings = run_essential_checks(validation.shape, geometry)
    check_names = {finding["check"] for finding in findings}
    assert "ThinWalls" in check_names


@pytest.mark.occ
def test_small_feature_fixture_flags_small_geometry():
    validation = validate_step_file("tests/data/small_feature_hole.step")
    geometry = parse_geometry(validation.shape)
    findings = run_essential_checks(validation.shape, geometry)
    check_names = {finding["check"] for finding in findings}
    assert "SmallFilletsOrHoles" in check_names or "SmallFeatures" in check_names


@pytest.mark.occ
def test_open_face_flags_orientation_nuance():
    validation = validate_step_file("tests/data/open_face.step")
    geometry = parse_geometry(validation.shape)
    findings = run_essential_checks(validation.shape, geometry)
    check_names = {finding["check"] for finding in findings}
    assert "OrientationNuance" in check_names


@pytest.mark.occ
def test_duplicate_body_fixture_flags_duplicate_body_heuristic():
    validation = validate_step_file("tests/data/duplicate_body.step")
    geometry = parse_geometry(validation.shape)
    findings = run_essential_checks(validation.shape, geometry)
    check_names = {finding["check"] for finding in findings}
    assert "DuplicateBodyHeuristic" in check_names


@pytest.mark.occ
def test_duplicate_face_fixture_flags_duplicate_face_heuristic():
    validation = validate_step_file("tests/data/duplicate_face_compound.step")
    geometry = parse_geometry(validation.shape)
    findings = run_essential_checks(validation.shape, geometry)
    check_names = {finding["check"] for finding in findings}
    assert "DuplicateFaceHeuristic" in check_names


def test_run_essential_checks_detailed_returns_per_face_scores(valid_step_file):
    validation = validate_step_file(valid_step_file)
    geometry = parse_geometry(validation.shape)
    result = run_essential_checks_detailed(validation.shape, geometry)
    assert isinstance(result, CheckResult)
    assert isinstance(result.findings, list)
    assert isinstance(result.per_face, dict)


def test_thin_solid_clean_box_returns_no_finding(valid_step_file):
    """A normal box solid (aspect ratio ~1:1) must not trigger ThinSolid."""
    validation = validate_step_file(valid_step_file)
    geometry = parse_geometry(validation.shape)
    result = check_thin_solid(validation.shape, geometry)
    assert result.findings == []


def test_thin_solid_no_solids_returns_no_finding():
    """No solids -> short-circuit, no exception, empty result."""
    class FakeShape:
        pass

    class FakeSummary:
        solid_count = 0
        bounding_box = None

    result = check_thin_solid(FakeShape(), FakeSummary())
    assert result.findings == []


@pytest.mark.occ
def test_thin_solid_fires_on_sliver_compound():
    """The synth sliver_face generator yields a Compound with a 0.001-thick
    sliver solid; ThinSolid must flag at Major and report the worst ratio."""
    import pytest
    from pathlib import Path

    fixture = Path("data/parametric_degraded/bracket_with_hole_0000__sliver_face.step")
    if not fixture.exists():
        pytest.skip("regen via scripts/generate_degraded_steps.py --max-inputs 1")

    validation = validate_step_file(str(fixture))
    geometry = parse_geometry(validation.shape)
    result = check_thin_solid(validation.shape, geometry)
    thin_findings = [f for f in result.findings if f["check"] == "ThinSolid"]
    assert len(thin_findings) == 1
    finding = thin_findings[0]
    assert finding["severity"] == "Major"
    assert "sliver" in finding["detail"].lower()
    # Generator uses 0.1*diag x 0.1*diag x 1e-3 -> ratio >> threshold.
    assert f"{THIN_SOLID_ASPECT_RATIO:.0f}" in finding["detail"]


def test_summarize_findings_counts_by_severity():
    summary = summarize_findings(
        [
            {"check": "A", "severity": "Major"},
            {"check": "B", "severity": "Minor"},
            {"check": "C", "severity": "Minor"},
        ]
    )
    assert summary["total"] == 3
    assert summary["by_severity"]["Major"] == 1
    assert summary["by_severity"]["Minor"] == 2
    assert summary["major_checks"] == ["A"]


# --- face attribution for small_feature_hole.step (site item simready-face-render-all-green) ---
# The part is a 40 x 40 x 20 block with an r = 0.8 through hole. Face 2 (z = 20)
# and face 4 (z = 0) carry the hole's two circular edges; face 6 is the hole wall.

SMALL_HOLE_STEP = "tests/data/small_feature_hole.step"


@pytest.mark.occ
def test_edge_to_face_indices_attaches_faces_to_every_edge():
    from simready import occ_compat
    from simready.checks import _edge_to_face_indices
    from simready.occ_utils import build_edge_face_map

    if not occ_compat.OCC_AVAILABLE:
        pytest.skip("OCC unavailable")
    shape = validate_step_file(SMALL_HOLE_STEP).shape
    edge_face_map = build_edge_face_map(shape)
    mapping = _edge_to_face_indices(shape)
    assert sorted(mapping) == list(range(1, edge_face_map.Size() + 1))
    assert all(mapping.values()), f"edges with no attached face: {[k for k, v in mapping.items() if not v]}"


@pytest.mark.occ
def test_small_features_scores_faces_next_to_short_edges(shim_check_names):
    from simready import occ_compat
    from simready.checks import check_small_features

    if not occ_compat.OCC_AVAILABLE:
        pytest.skip("OCC unavailable")
    shape = validate_step_file(SMALL_HOLE_STEP).shape
    result = check_small_features(shape, parse_geometry(shape))
    assert [f["check"] for f in result.findings] == ["SmallFeatures"]
    # The short edges are the two hole circles: they bound the top face, the
    # bottom face and the hole wall.
    assert set(result.per_face) == {2, 4, 6}

    # Each hole circle is one edge, counted once (the face walk visits it twice).
    assert "0 small faces and 2 short local edges" in result.findings[0]["detail"]


# --- test shapes built in memory, under whichever binding is installed ---


def _occ_module(name):
    import importlib

    from simready import occ_compat

    if not occ_compat.OCC_AVAILABLE:
        pytest.skip("OCC unavailable")
    prefix = "OCP" if occ_compat.BACKEND == "ocp" else "OCC.Core"
    return importlib.import_module(f"{prefix}.{name}")


def _wedge_5_7_degrees():
    """Triangular prism: (0,0), (10,0), (0,100) in XY, 10 deep in Z.

    The apex edge at (0, 100) has a 5.7 degree interior angle; the other two
    are 90 and 84.3 degrees.
    """
    return _occ_module("BRepPrimAPI").BRepPrimAPI_MakeWedge(10.0, 100.0, 10.0, 0.0).Shape()


def _box_with_one_fillet():
    """20 mm cube with one edge filleted (r = 3): the fillet is tangent to both planes."""
    from simready import occ_compat as occ

    box = occ.BRepPrimAPI_MakeBox(20.0, 20.0, 20.0).Shape()
    fillet = _occ_module("BRepFilletAPI").BRepFilletAPI_MakeFillet(box)
    explorer = occ.TopExp_Explorer(box, occ.TopAbs_EDGE)
    fillet.Add(3.0, occ.topods.Edge(explorer.Current()))
    return fillet.Shape()


@pytest.mark.occ
def test_sharp_edges_flags_knife_edge(shim_check_names):
    from simready.checks import check_sharp_edges

    result = check_sharp_edges(_wedge_5_7_degrees())
    assert [f["check"] for f in result.findings] == ["SharpEdges"]
    assert "Detected 1 " in result.findings[0]["detail"]
    assert len(result.per_face) == 2


@pytest.mark.occ
def test_sharp_edges_ignores_right_angles_and_tangent_fillets(shim_check_names):
    from simready import occ_compat as occ
    from simready.checks import check_sharp_edges

    assert check_sharp_edges(occ.BRepPrimAPI_MakeBox(20.0, 20.0, 20.0).Shape()).findings == []
    assert check_sharp_edges(_box_with_one_fillet()).findings == []
    assert check_sharp_edges(validate_step_file(SMALL_HOLE_STEP).shape).findings == []


@pytest.mark.occ
def test_short_edges_scores_faces_and_counts_each_edge_once(shim_check_names):
    from simready import occ_compat as occ
    from simready.checks import check_short_edges

    # 100 x 10 x 0.3 plate: the threshold is 0.5, so only the four 0.3 mm
    # vertical edges are short; they bound the four side faces.
    shape = occ.BRepPrimAPI_MakeBox(100.0, 10.0, 0.3).Shape()
    result = check_short_edges(shape, parse_geometry(shape))
    assert [(f["check"], f["severity"]) for f in result.findings] == [("ShortEdges", "Minor")]
    assert result.findings[0]["detail"].startswith("Detected 4 edges")
    assert len(result.per_face) == 4


@pytest.mark.occ
def test_open_boundaries_scores_faces_on_open_edges(shim_check_names):
    from simready.checks import check_open_boundaries

    shape = validate_step_file("tests/data/open_face.step").shape
    result = check_open_boundaries(shape, parse_geometry(shape))
    assert "Detected 4 open boundary edges." in [f["detail"] for f in result.findings]
    # 0.8 comes from "no closed solid"; 1.0 needs the open edges attributed to the face.
    assert result.per_face == {0: 1.0}


@pytest.mark.occ
def test_non_manifold_edges_scores_the_four_faces_on_the_shared_edge(shim_check_names):
    from simready import occ_compat as occ
    from simready.checks import check_non_manifold_edges

    # Two cubes touching only along the vertical edge at x = y = 10.
    first = occ.BRepPrimAPI_MakeBox(10.0, 10.0, 10.0).Shape()
    second = occ.BRepPrimAPI_MakeBox(occ.gp_Pnt(10.0, 10.0, 0.0), 10.0, 10.0, 10.0).Shape()
    result = check_non_manifold_edges(occ.BRepAlgoAPI_Fuse(first, second).Shape())
    assert [f["check"] for f in result.findings] == ["NonManifoldEdges"]
    assert len(result.per_face) == 4
    assert set(result.per_face.values()) == {1.0}
