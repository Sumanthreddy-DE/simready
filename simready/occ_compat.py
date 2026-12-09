"""Pythonocc-first compatibility surface for geometry analysis and generation.

Names retain pythonocc spelling; OCP static methods are adapted here only.
Missing bindings leave every exported geometry name as None.
"""

from importlib import import_module
from types import SimpleNamespace

# Canonical pythonocc module -> public names (also the laptop verification map).
_MODULE_NAMES = {
    "BOPAlgo": ("BOPAlgo_ArgumentAnalyzer",),
    "Bnd": ("Bnd_Box",),
    "BRep": ("BRep_Builder",),
    "BRepAdaptor": ("BRepAdaptor_Curve", "BRepAdaptor_Curve2d", "BRepAdaptor_Surface"),
    "BRepAlgoAPI": ("BRepAlgoAPI_Cut", "BRepAlgoAPI_Fuse"),
    "BRepCheck": ("BRepCheck_Analyzer",),
    "BRepClass3d": ("BRepClass3d_SolidClassifier",),
    "BRepExtrema": ("BRepExtrema_DistShapeShape",),
    "BRepGProp": ("BRepGProp_Face",),
    "BRepLProp": ("BRepLProp_SLProps",),
    "BRepMesh": ("BRepMesh_IncrementalMesh",),
    "BRepPrimAPI": ("BRepPrimAPI_MakeBox", "BRepPrimAPI_MakeCylinder"),
    "GCPnts": ("GCPnts_AbscissaPoint",),
    "GeomAbs": ("GeomAbs_Cylinder", "GeomAbs_Plane", "GeomAbs_Cone", "GeomAbs_Sphere",
                "GeomAbs_Torus", "GeomAbs_BSplineSurface", "GeomAbs_BezierSurface"),
    "GeomLProp": ("GeomLProp_SLProps",),
    "GProp": ("GProp_GProps",),
    "IFSelect": ("IFSelect_RetDone",),
    "ShapeAnalysis": ("ShapeAnalysis_FreeBounds", "ShapeAnalysis_Shell"),
    "ShapeFix": ("ShapeFix_Shape",),
    "STEPControl": ("STEPControl_AsIs", "STEPControl_Reader", "STEPControl_Writer"),
    "TopAbs": ("TopAbs_EDGE", "TopAbs_FACE", "TopAbs_SOLID", "TopAbs_OUT", "TopAbs_REVERSED",
               "TopAbs_FORWARD", "TopAbs_WIRE"),
    "TopLoc": ("TopLoc_Location",),
    "TopExp": ("TopExp_Explorer",),
    "TopoDS": ("TopoDS_Shell",),
    "TopTools": ("TopTools_IndexedDataMapOfShapeListOfShape", "TopTools_IndexedMapOfShape"),
    "gp": ("gp_Ax2", "gp_Dir", "gp_Pnt", "gp_Vec"),
}
_ADAPTER_NAMES = ("brepbndlib", "brepgprop", "breptools", "topexp", "topods")
_TOPOLOGY_NAMES = ("TopologyExplorer", "WireExplorer")
# BRep_Tool keeps its class name; under OCP its statics are adapted (``_s``).
_BREP_TOOL_METHODS = ("Degenerated", "Triangulation")
__all__ = [name for names in _MODULE_NAMES.values() for name in names] + list(_ADAPTER_NAMES) + list(_TOPOLOGY_NAMES) + ["breptools_UVBounds", "BRep_Tool", "TopTools_ListIteratorOfListOfShape"]


class _OCPShapeListIterator:
    """Pythonocc's More/Value/Next interface over OCP's iterable shape list."""

    def __init__(self, shapes):
        self._iterator = iter(shapes)
        self.Next()

    def More(self):
        return self._current is not None

    def Value(self):
        return self._current

    def Next(self):
        self._current = next(self._iterator, None)


def _ocp_name(module, name):
    if module == "TopTools":
        if name == "TopTools_ListIteratorOfListOfShape":
            return _OCPShapeListIterator
        collection = {
            "TopTools_IndexedDataMapOfShapeListOfShape":
                "IndexedDataMap_TopoDS_Shape_List_TopoDS_Shape_TopTools_ShapeMapHasher",
            "TopTools_IndexedMapOfShape": "IndexedMap_TopoDS_Shape_TopTools_ShapeMapHasher",
        }[name]
        return getattr(import_module("OCP.collections"), collection)
    source = import_module(f"OCP.{module}")
    # OCP 8 exports both aliases and the scoped enum; use the scoped value
    # explicitly so adaptor.GetType() and our surface labels share one enum.
    if module == "GeomAbs":
        return getattr(source.GeomAbs_SurfaceType, name)
    return getattr(source, name)


def _load(prefix):
    return {
        name: (
            _ocp_name(module, name)
            if prefix == "OCP"
            else getattr(import_module(f"{prefix}.{module}"), name)
        )
        for module, names in _MODULE_NAMES.items()
        for name in names
    }


def _pythonocc():
    names = _load("OCC.Core")
    for module, name in zip(
        ("BRepBndLib", "BRepGProp", "BRepTools", "TopExp", "TopoDS"), _ADAPTER_NAMES
    ):
        names[name] = getattr(import_module(f"OCC.Core.{module}"), name)
    names["breptools_UVBounds"] = getattr(
        import_module("OCC.Core.BRepTools"), "breptools_UVBounds", None
    )
    names["BRep_Tool"] = import_module("OCC.Core.BRep").BRep_Tool
    names["TopTools_ListIteratorOfListOfShape"] = getattr(
        import_module("OCC.Core.TopTools"), "TopTools_ListIteratorOfListOfShape", None
    )
    try:
        topology = import_module("OCC.Extend.TopologyUtils")
        names.update({name: getattr(topology, name) for name in _TOPOLOGY_NAMES})
    except (ImportError, AttributeError):
        names.update(dict.fromkeys(_TOPOLOGY_NAMES))
    return names


def _ocp_topology_helpers(names):
    """Only the topology helper operations used by graph_extractor."""
    class TopologyExplorer:
        def __init__(self, shape, ignore_orientation=True):
            self.shape = shape
            self.ignore_orientation = ignore_orientation

        def edges(self):
            explorer = names["TopExp_Explorer"](self.shape, names["TopAbs_EDGE"])
            seen = names["TopTools_IndexedMapOfShape"]()
            while explorer.More():
                edge = names["topods"].Edge(explorer.Current())
                if not self.ignore_orientation or not seen.Contains(edge):
                    seen.Add(edge)
                    yield edge
                explorer.Next()

        def faces_from_edge(self, edge):
            mapping = names["TopTools_IndexedDataMapOfShapeListOfShape"]()
            names["topexp"].MapShapesAndAncestors(
                self.shape, names["TopAbs_EDGE"], names["TopAbs_FACE"], mapping
            )
            index = mapping.FindIndex(edge)
            if index:
                yield from mapping.FindFromIndex(index)

    class WireExplorer:
        def __init__(self, wire):
            self.wire = wire

        def ordered_edges(self):
            explorer = import_module("OCP.BRepTools").BRepTools_WireExplorer(self.wire)
            while explorer.More():
                yield explorer.Current()
                explorer.Next()

    return {"TopologyExplorer": TopologyExplorer, "WireExplorer": WireExplorer}


def _ocp_argument_analyzer(source):
    # pythonocc supplies Set*Mode methods; OCP exposes writable bool properties.
    class ArgumentAnalyzer(source):
        pass

    def setter(mode):
        def set_mode(self, value):
            setattr(self, mode, value)
        return set_mode

    for mode in ("SelfInter", "ArgumentType", "SmallEdge", "RebuildFace", "Tangent",
                 "MergeVertex", "MergeEdge", "Continuity", "CurveOnSurface"):
        setattr(ArgumentAnalyzer, f"Set{mode}Mode", setter(f"{mode}Mode"))
    return ArgumentAnalyzer


def _ocp():
    names = _load("OCP")
    names["TopTools_ListIteratorOfListOfShape"] = _OCPShapeListIterator
    class BndBox(names["Bnd_Box"]):
        def Get(self):
            # OCP 8's Get() returns an unregistered Bnd_Box::Limits type.
            # CornerMin/Max include the same gap as pythonocc's six-tuple.
            low, high = self.CornerMin(), self.CornerMax()
            return (low.X(), low.Y(), low.Z(), high.X(), high.Y(), high.Z())

    names["Bnd_Box"] = BndBox
    for module, cls, public, methods in (
        ("BRepBndLib", "BRepBndLib", "brepbndlib", ("Add", "AddOptimal")),
        ("BRepGProp", "BRepGProp", "brepgprop", ("VolumeProperties", "SurfaceProperties")),
        ("BRepTools", "BRepTools", "breptools", ("UVBounds",)),
        ("TopExp", "TopExp", "topexp", ("MapShapesAndAncestors",)),
    ):
        source = getattr(import_module(f"OCP.{module}"), cls)
        names[public] = SimpleNamespace(**{m: getattr(source, m + "_s") for m in methods})
    source = import_module("OCP.TopoDS").TopoDS
    names["topods"] = SimpleNamespace(**{m: getattr(source, m) for m in ("Face", "Solid", "Edge", "Wire")})
    # OCP exposes Length_s, whereas pythonocc callers use Length.
    source = names["GCPnts_AbscissaPoint"]
    names["GCPnts_AbscissaPoint"] = SimpleNamespace(Length=source.Length_s)
    names["breptools_UVBounds"] = names["breptools"].UVBounds
    source = import_module("OCP.BRep").BRep_Tool
    names["BRep_Tool"] = SimpleNamespace(**{m: getattr(source, m + "_s") for m in _BREP_TOOL_METHODS})
    names["BOPAlgo_ArgumentAnalyzer"] = _ocp_argument_analyzer(names["BOPAlgo_ArgumentAnalyzer"])
    names.update(_ocp_topology_helpers(names))
    return names


BACKEND = None
try:
    _names = _pythonocc()
    BACKEND = "pythonocc"
except (ImportError, AttributeError):
    try:
        _names = _ocp()
        BACKEND = "ocp"
    except (ImportError, AttributeError):
        _names = dict.fromkeys(__all__)
globals().update(_names)
OCC_AVAILABLE = BACKEND is not None
