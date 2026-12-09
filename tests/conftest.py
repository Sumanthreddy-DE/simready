from __future__ import annotations

import pytest


def pytest_collection_modifyitems(items):
    for item in items:
        if "valid_step_file" in item.fixturenames:
            item.add_marker(pytest.mark.occ)


try:
    from OCC.Core.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCC.Core.IFSelect import IFSelect_RetDone
    from OCC.Core.STEPControl import STEPControl_AsIs, STEPControl_Writer
except ImportError:  # pragma: no cover
    BRepPrimAPI_MakeBox = None
    IFSelect_RetDone = None
    STEPControl_AsIs = None
    STEPControl_Writer = None


@pytest.fixture
def shim_check_names(monkeypatch):
    """Point simready.checks' OCC names at the occ_compat shim.

    checks.py imports ``OCC.Core`` directly, so under an OCP-only env these
    names are None and those checks are inert. Under pythonocc the shim returns
    the same objects, so this is a no-op there.
    """
    import simready.checks as checks_module
    from simready import occ_compat

    if not occ_compat.OCC_AVAILABLE:
        pytest.skip("OCC unavailable")
    for name in ("brepgprop", "GProp_GProps", "BRepAdaptor_Surface", "TopExp_Explorer", "TopAbs_EDGE", "TopAbs_FACE", "topods", "BRep_Tool"):
        monkeypatch.setattr(checks_module, name, getattr(occ_compat, name))


@pytest.fixture
def missing_step_file() -> str:
    return "/nonexistent/path/missing.step"


@pytest.fixture
def invalid_step_file(tmp_path) -> str:
    path = tmp_path / "invalid.step"
    path.write_text("not a real step file", encoding="utf-8")
    return str(path)


@pytest.fixture
def valid_step_file(tmp_path) -> str:
    if BRepPrimAPI_MakeBox is None:
        pytest.skip("pythonocc-core not available")

    box = BRepPrimAPI_MakeBox(10.0, 20.0, 30.0).Shape()
    path = tmp_path / "valid_box.step"
    writer = STEPControl_Writer()
    writer.Transfer(box, STEPControl_AsIs)
    status = writer.Write(str(path))
    assert status == IFSelect_RetDone
    return str(path)
