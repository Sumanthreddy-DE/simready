"""Exercise the pythonocc-style API against whichever binding is installed."""

import pytest
import importlib
from types import SimpleNamespace

from simready import occ_compat as occ
from simready.occ_utils import edge_length, iter_faces, shape_bounding_box

pytestmark = pytest.mark.skipif(not occ.OCC_AVAILABLE, reason="OCC unavailable")


def test_backend():
    assert occ.BACKEND in {"pythonocc", "ocp"}


def test_available_binding_has_backend():
    if occ.OCC_AVAILABLE:
        assert occ.BACKEND is not None


@pytest.mark.parametrize("missing", ["iterator", "topology"])
def test_pythonocc_loader_keeps_backend_without_optional_helpers(monkeypatch, missing):
    """A missing optional helper must not discard the usable core binding."""
    modules = {}
    for module, names in occ._MODULE_NAMES.items():
        modules[f"OCC.Core.{module}"] = SimpleNamespace(
            **{name: object() for name in names}
        )
    for module, name in zip(
        ("BRepBndLib", "BRepGProp", "BRepTools", "TopExp", "TopoDS"),
        occ._ADAPTER_NAMES,
    ):
        source = modules.setdefault(f"OCC.Core.{module}", SimpleNamespace())
        setattr(source, name, object())
    modules["OCC.Core.BRep"].BRep_Tool = object()
    modules["OCC.Core.TopTools"].TopTools_ListIteratorOfListOfShape = object()
    modules["OCC.Extend.TopologyUtils"] = SimpleNamespace(
        TopologyExplorer=object(), WireExplorer=object()
    )
    if missing == "iterator":
        del modules["OCC.Core.TopTools"].TopTools_ListIteratorOfListOfShape
    else:
        del modules["OCC.Extend.TopologyUtils"]

    def pythonocc_import(name):
        if name not in modules:
            raise ImportError(name)
        return modules[name]

    try:
        with monkeypatch.context() as patch:
            patch.setattr(importlib, "import_module", pythonocc_import)
            importlib.reload(occ)
            assert occ.BACKEND == "pythonocc"
            assert occ.OCC_AVAILABLE
            assert occ.Bnd_Box is modules["OCC.Core.Bnd"].Bnd_Box
            if missing == "iterator":
                assert occ.TopTools_ListIteratorOfListOfShape is None
            else:
                assert occ.TopologyExplorer is None and occ.WireExplorer is None
    finally:
        importlib.reload(occ)


@pytest.mark.parametrize("name", [
    "BOPAlgo_ArgumentAnalyzer", "BRepExtrema_DistShapeShape", "ShapeAnalysis_Shell",
    "ShapeFix_Shape", "GeomLProp_SLProps", "GeomAbs_Plane", "GeomAbs_Cone",
    "GeomAbs_Sphere", "GeomAbs_Torus", "GeomAbs_BSplineSurface",
    "GeomAbs_BezierSurface", "TopAbs_FORWARD", "TopAbs_WIRE",
    "TopTools_IndexedMapOfShape",
])
def test_analysis_names_available(name):
    assert getattr(occ, name, None) is not None


def test_analyzer_modes_and_distance_on_clean_box():
    shape = occ.BRepPrimAPI_MakeBox(2.0, 3.0, 4.0).Shape()
    analyzer = occ.BOPAlgo_ArgumentAnalyzer()
    analyzer.SetShape1(shape)
    analyzer.SetSelfInterMode(True)
    for mode in ("ArgumentType", "SmallEdge", "RebuildFace", "Tangent",
                 "MergeVertex", "MergeEdge", "Continuity", "CurveOnSurface"):
        getattr(analyzer, f"Set{mode}Mode")(False)
    analyzer.Perform()
    assert not analyzer.HasFaulty()
    distance = occ.BRepExtrema_DistShapeShape(shape, shape)
    distance.Perform()
    assert distance.IsDone()
    assert distance.Value() == pytest.approx(0.0)


def test_analyzer_detects_duplicate_solid_interference():
    from simready.checks import check_self_intersection
    from simready.validator import validate_step_file

    shape = validate_step_file("tests/data/duplicate_body.step").shape
    assert {finding["check"] for finding in check_self_intersection(shape).findings} == {
        "SelfIntersection"
    }


def test_brep_tool_statics_on_meshed_box():
    shape = occ.BRepPrimAPI_MakeBox(2.0, 3.0, 4.0).Shape()
    edge = occ.topods.Edge(occ.TopExp_Explorer(shape, occ.TopAbs_EDGE).Current())
    assert not occ.BRep_Tool.Degenerated(edge)
    occ.BRepMesh_IncrementalMesh(shape, 0.1)
    face = iter_faces(shape)[0][1]
    triangulation = occ.BRep_Tool.Triangulation(face, occ.TopLoc_Location())
    assert triangulation.NbTriangles() == 2


def test_pythonocc_exports_preserve_identity():
    if occ.BACKEND != "pythonocc":
        pytest.skip("pythonocc binding not installed")
    for module, names in occ._MODULE_NAMES.items():
        source = importlib.import_module(f"OCC.Core.{module}")
        for name in names:
            assert getattr(occ, name) is getattr(source, name)
    for module, name in zip(
        ("BRepBndLib", "BRepGProp", "BRepTools", "TopExp", "TopoDS"),
        occ._ADAPTER_NAMES,
    ):
        assert getattr(occ, name) is getattr(importlib.import_module(f"OCC.Core.{module}"), name)
    assert occ.BRep_Tool is importlib.import_module("OCC.Core.BRep").BRep_Tool
    assert occ.TopTools_ListIteratorOfListOfShape is getattr(
        importlib.import_module("OCC.Core.TopTools"), "TopTools_ListIteratorOfListOfShape", None
    )
    try:
        topology = importlib.import_module("OCC.Extend.TopologyUtils")
    except ImportError:
        assert occ.TopologyExplorer is None and occ.WireExplorer is None
    else:
        assert occ.TopologyExplorer is topology.TopologyExplorer
        assert occ.WireExplorer is topology.WireExplorer


def test_missing_bindings_leave_all_names_none(monkeypatch):
    def missing_import(name):
        raise ImportError(name)

    try:
        with monkeypatch.context() as patch:
            patch.setattr(importlib, "import_module", missing_import)
            importlib.reload(occ)
            assert not occ.OCC_AVAILABLE
            assert all(getattr(occ, name) is None for name in occ.__all__)
    finally:
        importlib.reload(occ)


def test_topology_helpers_preserve_unique_edges_and_wire_order():
    if occ.TopologyExplorer is None or occ.WireExplorer is None:
        pytest.skip("optional pythonocc topology helpers unavailable")
    shape = occ.BRepPrimAPI_MakeBox(2.0, 3.0, 4.0).Shape()
    topology = occ.TopologyExplorer(shape, ignore_orientation=True)
    edges = list(topology.edges())
    assert len(edges) == 12
    assert len(list(topology.faces_from_edge(edges[0]))) == 2
    face = iter_faces(shape)[0][1]
    wire = occ.topods.Wire(occ.TopExp_Explorer(face, occ.TopAbs_WIRE).Current())
    ordered = list(occ.WireExplorer(wire).ordered_edges())
    assert len(ordered) == 4
    assert all(edge_length(edge) > 0 for edge in ordered)
    mapping = occ.TopTools_IndexedMapOfShape()
    for edge in edges:
        mapping.Add(edge)
    assert mapping.FindIndex(ordered[0]) > 0


def test_shape_list_iterator_visits_attached_faces():
    if occ.TopTools_ListIteratorOfListOfShape is None:
        pytest.skip("optional pythonocc list iterator unavailable")
    shape = occ.BRepPrimAPI_MakeBox(2.0, 3.0, 4.0).Shape()
    mapping = occ.TopTools_IndexedDataMapOfShapeListOfShape()
    occ.topexp.MapShapesAndAncestors(shape, occ.TopAbs_EDGE, occ.TopAbs_FACE, mapping)
    # Keep the list in a name: under pythonocc a temporary list is freed while
    # the iterator still points into it (segfault in CI, 2026-12-09).
    face_list = mapping.FindFromIndex(1)
    iterator = occ.TopTools_ListIteratorOfListOfShape(face_list)
    faces = []
    while iterator.More():
        faces.append(iterator.Value())
        iterator.Next()
    assert len(faces) == 2
    assert not faces[0].IsSame(faces[1])


def test_copilot_heals_and_exports_step(tmp_path, monkeypatch):
    from simready.copilot import tools
    from simready.validator import validate_step_file

    monkeypatch.setattr(tools, "HEALED_STEP_DIR", tmp_path)
    output = tools._maybe_heal_step("tests/data/smoke_box.step", "box")
    assert output is not None and output.is_file()
    assert validate_step_file(str(output)).is_valid


def test_missing_pythonocc_attribute_falls_back_to_ocp(monkeypatch):
    pytest.importorskip("OCP")  # the fallback target; absent in the pythonocc-only sr env
    real_import = importlib.import_module

    def import_with_missing_attribute(name, *args, **kwargs):
        if name == "OCC.Core.Bnd":
            # An installed module lacking Bnd_Box makes getattr raise AttributeError.
            return object()
        return real_import(name, *args, **kwargs)

    try:
        with monkeypatch.context() as patch:
            patch.setattr(importlib, "import_module", import_with_missing_attribute)
            importlib.reload(occ)
            assert occ.BACKEND == "ocp"
    finally:
        importlib.reload(occ)


def test_bounding_adapters_preserve_gap_and_optimal_extents():
    shape = occ.BRepPrimAPI_MakeBox(2.0, 3.0, 4.0).Shape()
    box = occ.Bnd_Box()
    occ.brepbndlib.Add(shape, box)
    assert box.CornerMax().X() - box.CornerMin().X() > 2.0
    optimal = occ.Bnd_Box()
    occ.brepbndlib.AddOptimal(shape, optimal, False, False)
    assert optimal.CornerMax().X() - optimal.CornerMin().X() == 2.0
    bb = shape_bounding_box(shape)
    assert bb["xmax"] - bb["xmin"] > 2.0


def test_box_get_returns_pythonocc_six_coordinate_tuple():
    shape = occ.BRepPrimAPI_MakeBox(2.0, 3.0, 4.0).Shape()
    box = occ.Bnd_Box()
    occ.brepbndlib.AddOptimal(shape, box, False, False)
    assert box.Get() == pytest.approx((0.0, 0.0, 0.0, 2.0, 3.0, 4.0))


def test_mass_properties_adapters():
    shape = occ.BRepPrimAPI_MakeBox(2.0, 3.0, 4.0).Shape()
    props = occ.GProp_GProps()
    occ.brepgprop.VolumeProperties(shape, props)
    assert props.Mass() == pytest.approx(24.0)
    occ.brepgprop.SurfaceProperties(shape, props)
    assert props.Mass() == pytest.approx(52.0)


def test_topology_uv_and_curve_adapters():
    shape = occ.BRepPrimAPI_MakeBox(2.0, 3.0, 4.0).Shape()
    solid = occ.topods.Solid(shape)
    _, face = iter_faces(solid)[0]
    face = occ.topods.Face(face)
    u0, u1, v0, v1 = occ.breptools.UVBounds(face)
    assert u1 > u0 and v1 > v0
    mapping = occ.TopTools_IndexedDataMapOfShapeListOfShape()
    occ.topexp.MapShapesAndAncestors(shape, occ.TopAbs_EDGE, occ.TopAbs_FACE, mapping)
    # Size()/FindFromIndex() are what checks.py uses; pythonocc 7.9 has no Extent().
    assert mapping.Size() == 12 and mapping.FindFromIndex(1).Size() == 2
    edge = occ.topods.Edge(occ.TopExp_Explorer(shape, occ.TopAbs_EDGE).Current())
    assert edge_length(edge) > 0
